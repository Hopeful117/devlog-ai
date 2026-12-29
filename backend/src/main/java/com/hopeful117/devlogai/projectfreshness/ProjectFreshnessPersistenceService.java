package com.hopeful117.devlogai.projectfreshness;

import com.hopeful117.devlogai.analysis.entity.Analysis;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.profile.entity.ProjectProfileSnapshot;
import com.hopeful117.devlogai.profile.repository.ProjectProfileSnapshotRepository;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.projectfreshness.RepositoryRevisionIngestedEvent;
import com.hopeful117.devlogai.proposal.entity.ProposalStatus;
import com.hopeful117.devlogai.proposal.repository.ValidatableProposalRepository;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.springframework.data.domain.PageRequest;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

@Service
class ProjectFreshnessPersistenceService {
    private final ProjectRepository projects;
    private final SourceRepository sources;
    private final ProjectProfileSnapshotRepository profiles;
    private final ValidatableProposalRepository proposals;
    private final ProjectSourceFreshnessRepository freshness;
    private final ProjectFreshnessClassifier classifier;
    private final ApplicationEventPublisher eventPublisher;

    @Autowired
    ProjectFreshnessPersistenceService(ProjectRepository projects, SourceRepository sources,
            ProjectProfileSnapshotRepository profiles, ValidatableProposalRepository proposals,
            ProjectSourceFreshnessRepository freshness, ProjectFreshnessClassifier classifier,
            ApplicationEventPublisher eventPublisher) {
        this.projects = projects;
        this.sources = sources;
        this.profiles = profiles;
        this.proposals = proposals;
        this.freshness = freshness;
        this.classifier = classifier;
        this.eventPublisher = eventPublisher;
    }

    ProjectFreshnessPersistenceService(ProjectRepository projects, SourceRepository sources,
            ProjectProfileSnapshotRepository profiles, ValidatableProposalRepository proposals,
            ProjectSourceFreshnessRepository freshness, ProjectFreshnessClassifier classifier) {
        this(projects, sources, profiles, proposals, freshness, classifier, event -> { });
    }

    @Transactional
    ProjectFreshnessResponse save(UUID projectId, UUID sourceId, String requestedRevision,
            String currentRevision, Instant checkedAt) {
        var project = projects.findById(projectId)
                .orElseThrow(() -> new EntityNotFoundException("Project", projectId));
        Source source = activeSource(projectId, sourceId);
        Optional<ProjectProfileSnapshot> baseline = profiles.findLatestComparable(
                projectId, sourceId, PageRequest.of(0, 1)).stream().findFirst();
        String rawBaseline = baseline.map(value -> value.getResolvedRevisions()
                        .get(sourceId.toString())).map(String::valueOf).orElse(null);
        String normalizedCurrent = GitCommitIdentity.normalize(currentRevision)
                .orElseThrow(() -> new IllegalStateException("Git returned an invalid commit identity"));
        String normalizedBaseline = GitCommitIdentity.normalize(rawBaseline).orElse(null);
        Analysis analysis = baseline.map(ProjectProfileSnapshot::getAnalysis).orElse(null);
        ProjectSourceFreshness entity = freshness.findByProjectIdAndSourceId(projectId, sourceId)
                .orElseGet(() -> ProjectSourceFreshness.builder().id(UUID.randomUUID()).build());
        // Observations never mutate ingestion state: only a completed deterministic
        // synchronization may advance ingestedRevision.
        String ingested = entity.getIngestedRevision();
        var classification = classifier.classify(baseline.isPresent(),
                currentRevision, rawBaseline, ingested);
        entity.setProject(project);
        entity.setSource(source);
        entity.setBaselineAnalysis(analysis);
        entity.setStatus(classification.status());
        entity.setGuidance(classification.guidance());
        entity.setRequestedRevision(requestedRevision);
        entity.setCurrentRevision(normalizedCurrent);
        entity.setBaselineRevision(normalizedBaseline);
        entity.setIngestedRevision(ingested);
        entity.setCheckedAt(checkedAt);
        return response(freshness.save(entity));
    }

    /**
     * Advances the deterministic ingestion checkpoint after a completed
     * repository synchronization. Never called speculatively: only the sync
     * pipeline and explicit imports may lead here (Story 0318), and only after all
     * deterministic SYNC stages have been persisted successfully.
     */
    @Transactional
    ProjectFreshnessResponse recordIngestedRevision(UUID projectId, UUID sourceId,
            String ingestedRevision, Instant checkedAt) {
        if (!projects.existsById(projectId)) {
            throw new EntityNotFoundException("Project", projectId);
        }
        Source source = activeSource(projectId, sourceId);
        String normalizedIngested = GitCommitIdentity.normalize(ingestedRevision)
                .orElseThrow(() -> new IllegalStateException(
                        "Ingested revision is not a valid commit identity"));
        ProjectSourceFreshness entity = freshness.findByProjectIdAndSourceId(projectId, sourceId)
                .orElseThrow(() -> new EntityNotFoundException(
                        "Freshness checkpoint for Source", sourceId));
        Optional<ProjectProfileSnapshot> baseline = profiles.findLatestComparable(
                projectId, sourceId, PageRequest.of(0, 1)).stream().findFirst();
        String rawBaseline = baseline.map(value -> value.getResolvedRevisions()
                        .get(sourceId.toString())).map(String::valueOf).orElse(null);
        var classification = classifier.classify(baseline.isPresent(),
                entity.getCurrentRevision(), rawBaseline, normalizedIngested);
        entity.setStatus(classification.status());
        entity.setGuidance(classification.guidance());
        entity.setIngestedRevision(normalizedIngested);
        entity.setCheckedAt(checkedAt);
        ProjectFreshnessResponse saved = response(freshness.save(entity));
        freshness.flush();
        eventPublisher.publishEvent(new RepositoryRevisionIngestedEvent(
                projectId, sourceId, normalizedIngested));
        return saved;
    }

    @Transactional
    ProjectFreshnessResponse recordObservation(UUID projectId, UUID sourceId,
            Analysis baselineAnalysis, String observedRevision, Instant checkedAt) {
        var project = projects.findById(projectId)
                .orElseThrow(() -> new EntityNotFoundException("Project", projectId));
        Source source = activeSource(projectId, sourceId);
        String normalizedCurrent = GitCommitIdentity.normalize(observedRevision)
                .orElseThrow(() -> new IllegalStateException(
                        "Observed revision is not a valid commit identity"));
        ProjectSourceFreshness entity = freshness.findByProjectIdAndSourceId(projectId, sourceId)
                .orElseGet(() -> ProjectSourceFreshness.builder().id(UUID.randomUUID()).build());
        if (isFailed(baselineAnalysis)) {
            // Story 0241: a failed analysis represents no knowledge; classify
            // from the latest comparable (non-failed) baseline instead.
            return save(projectId, sourceId, requestedRevisionLabel(source), normalizedCurrent, checkedAt);
        }
        entity.setProject(project);
        entity.setSource(source);
        entity.setBaselineAnalysis(baselineAnalysis);
        var classification = classifier.classify(true, normalizedCurrent, normalizedCurrent,
                entity.getIngestedRevision());
        entity.setStatus(classification.status());
        entity.setGuidance(classification.guidance());
        entity.setRequestedRevision(requestedRevisionLabel(source));
        entity.setCurrentRevision(normalizedCurrent);
        entity.setBaselineRevision(normalizedCurrent);
        // Ingestion state is owned by the sync pipeline and intentionally untouched here.
        entity.setCheckedAt(checkedAt);
        return response(freshness.save(entity));
    }

    private String requestedRevisionLabel(Source source) {
        return source.getDefaultBranch() == null || source.getDefaultBranch().isBlank()
                ? "origin/HEAD"
                : "origin/" + source.getDefaultBranch();
    }

    @Transactional(readOnly = true)
    Optional<ProjectFreshnessResponse> latest(UUID projectId, UUID sourceId) {
        if (!projects.existsById(projectId)) {
            throw new EntityNotFoundException("Project", projectId);
        }
        activeSource(projectId, sourceId);
        return freshness.findByProjectIdAndSourceId(projectId, sourceId).map(this::reconciled);
    }

    /**
     * Story 0241: a checkpoint whose baseline analysis failed after it was
     * recorded is reported from the latest comparable (non-failed) baseline,
     * never as the failed analysis. Read-only: the stored row is corrected by
     * the next freshness check.
     */
    private ProjectFreshnessResponse reconciled(ProjectSourceFreshness value) {
        if (!isFailed(value.getBaselineAnalysis())) {
            return response(value);
        }
        UUID projectId = value.getProject().getId();
        UUID sourceId = value.getSource().getId();
        Optional<ProjectProfileSnapshot> baseline = profiles.findLatestComparable(
                projectId, sourceId, PageRequest.of(0, 1)).stream().findFirst();
        String rawBaseline = baseline.map(snapshot -> snapshot.getResolvedRevisions()
                .get(sourceId.toString())).map(String::valueOf).orElse(null);
        ProjectSourceFreshness corrected = ProjectSourceFreshness.builder()
                .id(value.getId())
                .project(value.getProject())
                .source(value.getSource())
                .baselineAnalysis(baseline.map(ProjectProfileSnapshot::getAnalysis).orElse(null))
                .requestedRevision(value.getRequestedRevision())
                .currentRevision(value.getCurrentRevision())
                .baselineRevision(GitCommitIdentity.normalize(rawBaseline).orElse(null))
                .ingestedRevision(value.getIngestedRevision())
                .checkedAt(value.getCheckedAt())
                .build();
        return response(corrected);
    }

    private static boolean isFailed(Analysis analysis) {
        return analysis != null && analysis.getStatus() == AnalysisStatus.FAILED;
    }

    private Source activeSource(UUID projectId, UUID sourceId) {
        Source source = sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId)
                .orElseThrow(() -> new EntityNotFoundException("Active project Source", sourceId));
        if (source.getType() != SourceType.GIT_REPOSITORY) {
            throw new IllegalArgumentException("Project freshness requires an active Git Source");
        }
        return source;
    }

    private ProjectFreshnessResponse response(ProjectSourceFreshness value) {
        Analysis analysis = value.getBaselineAnalysis();
        var baseline = analysis == null ? null : new ProjectFreshnessResponse.Baseline(
                analysis.getId(), analysis.getCompletedAt(), value.getBaselineRevision());
        UUID analysisId = analysis == null ? null : analysis.getId();
        var counts = analysisId == null ? new ProjectFreshnessResponse.ReviewCounts(0, 0, 0, 0)
                : new ProjectFreshnessResponse.ReviewCounts(
                        proposals.countByAnalysisId(analysisId),
                        proposals.countByAnalysisIdAndStatus(analysisId, ProposalStatus.PROPOSED),
                        proposals.countByAnalysisIdAndStatus(analysisId, ProposalStatus.ACCEPTED),
                        proposals.countByAnalysisIdAndStatus(analysisId, ProposalStatus.REJECTED));
        Source source = value.getSource();
        // Computed at each read: the stored status may predate the current rules (Story 0320).
        var classification = classifier.classify(analysis != null, value.getCurrentRevision(),
                value.getBaselineRevision(), value.getIngestedRevision());
        return new ProjectFreshnessResponse(ProjectFreshnessResponse.PROJECTION_VERSION,
                value.getId(), value.getProject().getId(),
                new ProjectFreshnessResponse.Source(source.getId(), source.getName(),
                        source.getDefaultBranch(), value.getRequestedRevision(),
                        value.getCurrentRevision(), value.getIngestedRevision()), value.getCheckedAt(),
                classification.status(), classification.guidance(), baseline, counts, classification.behind());
    }
}
