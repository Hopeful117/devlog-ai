package com.hopeful117.devlogai.projectcontext;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.history.entity.CommitParent;
import com.hopeful117.devlogai.history.entity.ProjectCommit;
import com.hopeful117.devlogai.history.repository.ProjectCommitRepository;
import com.hopeful117.devlogai.insight.entity.Insight;
import com.hopeful117.devlogai.insight.entity.InsightStatus;
import com.hopeful117.devlogai.insight.repository.InsightRepository;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import com.hopeful117.devlogai.fact.entity.Fact;
import com.hopeful117.devlogai.fact.repository.FactRepository;
import com.hopeful117.devlogai.observation.entity.Observation;
import com.hopeful117.devlogai.observation.repository.ObservationRepository;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessSummary;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.intelligence.IntentTerms;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextService;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.exception.SourceSelectionException;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.EnumMap;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.LinkedList;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Queue;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Bridges {@link ProjectContextProvider} to {@link RepositoryContextEngine} for
 * Engineering Story preparation without requiring a persisted Analysis.
 *
 * <p>This adapter synthesizes an {@link AnalysisContext} from a
 * {@link ProjectContextSnapshot}, creates a local {@link IntentDefinition}
 * for the {@code engineering-story-v1} context profile, and calls
 * {@link RepositoryContextService#build} directly — bypassing
 * {@code KnowledgeSelectionServiceImpl} which requires a persisted Analysis.</p>
 */
@Service
@RequiredArgsConstructor
public class RepositoryContextAdapter {

    private static final String ENGINEERING_STORY_PREPARATION =
            "engineering-story-preparation";

    private static final int FACT_WINDOW = 200;
    private static final int OBSERVATION_WINDOW = 200;
    private static final int MAXIMUM_FACT_CANDIDATES = 8;
    private static final int MAXIMUM_OBSERVATION_CANDIDATES = 6;

    private static final Pattern GIT_COMMIT_REFERENCE =
            Pattern.compile("^git:[0-9a-fA-F\\-]+:([0-9a-fA-F]{40}|[0-9a-fA-F]{64})$");
    private static final Pattern DIFF_REFERENCE =
            Pattern.compile("^diff:([0-9a-fA-F]{40}|[0-9a-fA-F]{64}):");
    private static final Pattern GIT_OBJECT_ID =
            Pattern.compile("^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})$");

    private final ProjectContextProvider projectContextProvider;
    private final RepositoryContextService repositoryContextService;
    private final InsightRepository insightRepository;
    private final FactRepository factRepository;
    private final ObservationRepository observationRepository;
    private final ProjectCommitRepository commitRepository;
    private final ProjectFreshnessService freshnessService;
    private final SourceRepository sourceRepository;
    private final WorkspaceManager workspaceManager;

    public RepositoryContext buildRepositoryContext(
            UUID projectId, String storyDescription) {
        ProjectContextSnapshot snapshot = projectContextProvider.build(projectId);

        return buildRepositoryContext(projectId, storyDescription, snapshot, List.of(), null);
    }

    public RepositoryContext buildRepositoryContext(
            UUID projectId,
            String storyDescription,
            ProjectContextSnapshot snapshot
    ) {
        return buildRepositoryContext(projectId, storyDescription, snapshot, List.of(), null);
    }

    public RepositoryContext buildRepositoryContext(
            UUID projectId,
            String storyDescription,
            ProjectContextSnapshot snapshot,
            List<String> files,
            UUID storyId
    ) {
        return buildRepositoryContext(projectId, storyDescription, snapshot, files, storyId, null, (String) null);
    }

    public RepositoryContext buildRepositoryContext(
            UUID projectId,
            String storyDescription,
            ProjectContextSnapshot snapshot,
            List<String> files,
            UUID storyId,
            String question
    ) {
        return buildRepositoryContext(projectId, storyDescription, snapshot, files, storyId, question, (String) null);
    }

    /**
     * Story 0242: {@code requestedRevision}, when present, pins the repository
     * revision of this execution; the workspace must resolve exactly to it.
     */
    public RepositoryContext buildRepositoryContext(
            UUID projectId,
            String storyDescription,
            ProjectContextSnapshot snapshot,
            List<String> files,
            UUID storyId,
            String question,
            Object revisionOrQueryTerms
    ) {
        String requestedRevision = revisionOrQueryTerms instanceof String value ? value : null;
        List<String> queryTerms = revisionOrQueryTerms instanceof List<?> values
                ? values.stream().filter(String.class::isInstance).map(String.class::cast).toList()
                : List.of();
        return buildRepositoryContext(projectId, storyDescription, snapshot, files, storyId,
                question, requestedRevision, queryTerms);
    }

    public RepositoryContext buildRepositoryContext(
            UUID projectId,
            String storyDescription,
            ProjectContextSnapshot snapshot,
            List<String> files,
            UUID storyId,
            String question,
            String requestedRevision,
            List<String> queryTerms
    ) {
        return buildRepositoryContext(projectId, storyDescription, snapshot, files, storyId, question,
                requestedRevision, queryTerms, false);
    }

    public RepositoryContext buildDocumentaryContext(
            UUID projectId, String intent, ProjectContextSnapshot snapshot, List<String> files,
            UUID storyId, String question, String revision
    ) {
        return buildRepositoryContext(projectId, intent, snapshot, files, storyId, question, revision, List.of(), true);
    }

    private RepositoryContext buildRepositoryContext(
            UUID projectId, String storyDescription, ProjectContextSnapshot snapshot, List<String> files,
            UUID storyId, String question, String requestedRevision, List<String> queryTerms, boolean documentary
    ) {
        var currentStory = resolveStory(snapshot, storyId);
        if (documentary && storyId != null && currentStory == null) {
            throw new com.hopeful117.devlogai.shared.exception.EntityNotFoundException("Engineering Story", storyId);
        }
        List<String> terms = queryTerms == null ? List.of() : List.copyOf(queryTerms);
        String selectionText = selectionText(storyDescription, question, currentStory, files);
        String enrichedSelectionText = selectionText(storyDescription, question, currentStory, files, terms);
        BoundedKnowledge boundedKnowledge = boundedKnowledge(
                snapshot, selectionText, currentStory, files);
        AnalysisContext syntheticContext =
                synthesizeAnalysisContext(projectId, snapshot, boundedKnowledge, currentStory);

        String contextObjective = selectionText(storyDescription, null, currentStory, files);
        IntentDefinition intent = createIntentDefinition(contextObjective);

        List<Insight> validatedInsights =
                insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                        projectId, List.of(InsightStatus.ACTIVE));

        UserGuidance guidance = createGuidance(
                terms.isEmpty() ? contextObjective : selectionText, files);
        UserGuidance enrichedGuidance = createGuidance(enrichedSelectionText, files);

        RepositoryContext context;
        if (documentary) {
            Source source = singleSource(projectId);
            String target = firstNonBlank(requestedRevision, currentStory == null ? null : currentStory.targetCommit());
            SynchronizedWorkspace checkout = workspaceManager.openDocumentaryCheckout(source, target);
            var scope = new RepositoryRevisionScope(projectId, source.getId(), checkout.resolvedRevision(),
                    checkout.path(), requestedRevision != null ? RepositoryRevisionScope.SOURCE_REQUESTED
                    : target != null ? RepositoryRevisionScope.SOURCE_STORY_TARGET
                    : RepositoryRevisionScope.SOURCE_CURRENT_REVISION, storyId,
                    missingRequestedFiles(checkout, files));
            context = checkout.readPinned(
                    () -> repositoryContextService.buildDocumentary(
                            syntheticContext, intent, guidance, validatedInsights, scope, question, checkout),
                    () -> { throw new com.hopeful117.devlogai.projectfreshness.SourceRevisionUnavailableException(
                            source.getId(), null); });
        } else {
            context = buildHistoricalContext(projectId, currentStory, snapshot, requestedRevision, terms, question,
                    syntheticContext, intent, guidance, validatedInsights, enrichedSelectionText, enrichedGuidance, files);
        }

        if (storyId != null) {
            context = filterByStoryScope(context, projectId, snapshot, storyId,
                    files == null ? List.of() : files);
        }

        return context;
    }

    private RepositoryContext buildHistoricalContext(
            UUID projectId, ProjectContextSnapshot.EngineeringStorySnapshot currentStory, ProjectContextSnapshot snapshot,
            String requestedRevision, List<String> terms, String question, AnalysisContext syntheticContext,
            IntentDefinition intent, UserGuidance guidance, List<Insight> validatedInsights,
            String enrichedSelectionText, UserGuidance enrichedGuidance, List<String> files
    ) {
        RepositoryRevisionScope revisionScope = resolveRevisionScope(
                projectId, currentStory, requestedRevision,
                terms.isEmpty() && question != null && !question.isBlank(), files);
        if (terms.isEmpty() && (question == null || question.isBlank())) {
            return revisionScope == null
                    ? repositoryContextService.build(
                            syntheticContext, intent, guidance, validatedInsights)
                    : repositoryContextService.build(
                            syntheticContext, intent, guidance, validatedInsights,
                            List.of(), revisionScope);
        }
        if (terms.isEmpty()) {
            return repositoryContextService.build(
                    syntheticContext, intent, guidance, validatedInsights,
                    List.of(), revisionScope, question);
        }
        IntentDefinition enrichedIntent = createIntentDefinition(enrichedSelectionText);
        return repositoryContextService.buildQueryUnderstanding(
                syntheticContext, intent, guidance, syntheticContext, enrichedIntent, enrichedGuidance,
                validatedInsights, revisionScope);
    }

    private RepositoryRevisionScope resolveRevisionScope(
            UUID projectId, ProjectContextSnapshot.EngineeringStorySnapshot story,
            String pinnedRevision, boolean questionDriven, List<String> files) {
        boolean pinned = pinnedRevision != null && !pinnedRevision.isBlank();
        if (story == null && !pinned && !questionDriven) return null;

        Source source = singleSource(projectId);
        if (pinned) {
            String requested = pinnedRevision.strip();
            SynchronizedWorkspace workspace = workspaceManager.synchronize(source, requested);
            String revision = workspace.resolvedRevision();
            if (revision == null || !revision.equalsIgnoreCase(requested)) {
                throw new IllegalArgumentException(
                        "Requested revision is not an exact commit of the active source: " + requested);
            }
            return new RepositoryRevisionScope(projectId, source.getId(), revision,
                    workspace.path(), RepositoryRevisionScope.SOURCE_REQUESTED, storyId(story),
                    missingRequestedFiles(workspace, files));
        }
        // Story 0325 D1: without a Story target commit, answer at the current revision of the source.
        String storyTarget = story == null || story.targetCommit() == null || story.targetCommit().isBlank()
                ? null : story.targetCommit();
        SynchronizedWorkspace workspace = workspaceManager.synchronize(source, storyTarget);
        return new RepositoryRevisionScope(projectId, source.getId(), workspace.resolvedRevision(),
                workspace.path(), storyTarget != null
                        ? RepositoryRevisionScope.SOURCE_STORY_TARGET
                        : RepositoryRevisionScope.SOURCE_CURRENT_REVISION,
                storyId(story), missingRequestedFiles(workspace, files));
    }

    private Source singleSource(UUID projectId) {
        List<Source> sources = sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId);
        if (sources == null || sources.isEmpty()) {
            throw new SourceSelectionException(SourceSelectionException.Reason.SOURCE_UNAVAILABLE, projectId,
                    "No active repository source found for Story Context");
        }
        if (sources.size() > 1) {
            throw new SourceSelectionException(SourceSelectionException.Reason.AMBIGUOUS_SOURCE, projectId,
                    "Story Context requires exactly one active repository source");
        }
        return sources.getFirst();
    }

    /** Story 0274 D1: the scope names the requested Story explicitly, never a project-list default. */
    private static UUID storyId(ProjectContextSnapshot.EngineeringStorySnapshot story) {
        return story == null ? null : story.id();
    }

    /**
     * Story 0325 D2: the requested paths that the checked-out revision does not hold, in request order.
     * The working tree is cleaned and reset to that revision, so it is the file list of the revision.
     */
    private static List<String> missingRequestedFiles(SynchronizedWorkspace workspace, List<String> files) {
        if (files == null || files.isEmpty()) return List.of();
        return workspace.readPinned(
                () -> files.stream()
                        .filter(Objects::nonNull)
                        .map(String::strip)
                        .filter(value -> !value.isBlank())
                        .distinct()
                        .filter(value -> !existsInRevision(workspace.path(), value))
                        .toList(),
                () -> {
                    throw new com.hopeful117.devlogai.projectfreshness.SourceRevisionUnavailableException(
                            workspace.sourceId(), null);
                });
    }

    /** Never follows a symbolic link and never looks outside the workspace. */
    private static boolean existsInRevision(Path workspace, String requested) {
        try {
            Path root = workspace.toAbsolutePath().normalize();
            Path target = root.resolve(requested.replace('\\', '/')).normalize();
            if (!target.startsWith(root)) return false;
            if (target.equals(root)) return true;
            Path current = root;
            for (Path part : root.relativize(target)) {
                if (Files.isSymbolicLink(current) && !current.equals(root)) return false;
                if (current.equals(root) && ".git".equals(part.toString())) return false;
                current = current.resolve(part);
            }
            return Files.exists(current, LinkOption.NOFOLLOW_LINKS);
        } catch (InvalidPathException exception) {
            return false;
        }
    }

    private String firstNonBlank(String first, String second) {
        if (first != null && !first.isBlank()) return first;
        if (second != null && !second.isBlank()) return second;
        return null;
    }

    private AnalysisContext synthesizeAnalysisContext(
            UUID projectId,
            ProjectContextSnapshot snapshot,
            BoundedKnowledge boundedKnowledge,
            ProjectContextSnapshot.EngineeringStorySnapshot currentStory) {

        AnalysisContext.ProjectSnapshot projectSnapshot =
                new AnalysisContext.ProjectSnapshot(
                        projectId,
                        snapshot.project().name(),
                        snapshot.project().slug(),
                        null,
                        ProjectStatus.ACTIVE);

        UUID syntheticAnalysisId = UUID.nameUUIDFromBytes(
                projectId.toString().getBytes());

        AnalysisContext.AnalysisSnapshot analysisSnapshot =
                new AnalysisContext.AnalysisSnapshot(
                        syntheticAnalysisId,
                        AnalysisType.ARCHITECTURE_REVIEW,
                        ENGINEERING_STORY_PREPARATION,
                        "v1",
                        AnalysisStatus.COMPLETED,
                        Instant.now(),
                        null,
                        Instant.now());

        return new AnalysisContext(
                projectSnapshot,
                analysisSnapshot,
                snapshot.latestProjectProfile(),
                boundedKnowledge.facts(),
                boundedKnowledge.observations(),
                snapshot.recentKnowledgeEvents(),
                snapshot.recentAnalyses(),
                snapshot.architectureArtifacts(),
                snapshot.relatedDecisions(),
                snapshot.recentMilestones(),
                snapshot.validatedProposals(),
                null,
                snapshot.validatedEngineeringEvents(),
                snapshot.openChallenges(),
                snapshot.knowledgeRelations(),
                currentStory == null ? snapshot.engineeringStories() : List.of(currentStory),
                snapshot.humanContextInputs(),
                snapshot.engineeringRelationships());
    }

    private ProjectContextSnapshot.EngineeringStorySnapshot resolveStory(
            ProjectContextSnapshot snapshot,
            UUID storyId
    ) {
        if (storyId == null) return null;
        return snapshot.engineeringStories().stream()
                .filter(story -> storyId.equals(story.id()))
                .findFirst()
                .orElse(null);
    }

    private String selectionText(
            String storyDescription,
            String question,
            ProjectContextSnapshot.EngineeringStorySnapshot currentStory,
            List<String> files
    ) {
        List<String> parts = new ArrayList<>();
        addIfPresent(parts, storyDescription);
        addIfPresent(parts, question);
        if (currentStory != null) {
            addIfPresent(parts, currentStory.title());
            addIfPresent(parts, currentStory.storyPath());
        }
        if (files != null) {
            files.forEach(file -> addIfPresent(parts, file));
        }
        return String.join(" ", parts);
    }

    private String selectionText(
            String storyDescription,
            String question,
            ProjectContextSnapshot.EngineeringStorySnapshot currentStory,
            List<String> files,
            List<String> queryTerms
    ) {
        List<String> parts = new ArrayList<>();
        String base = selectionText(storyDescription, question, currentStory, files);
        addIfPresent(parts, base);
        if (queryTerms != null) queryTerms.forEach(term -> addIfPresent(parts, term));
        return String.join(" ", parts);
    }

    private void addIfPresent(List<String> parts, String value) {
        if (value != null && !value.isBlank()) parts.add(value);
    }

    /**
     * Bounded deterministic retrieval of recent Facts from the latest
     * comparable baseline Analysis (ADR-063: large persisted collections are
     * bounded BEFORE the candidate pool). Relevant items are chosen by intent-
     * term overlap over a fixed recent window; identity, provenance and time
     * are preserved verbatim. No baseline profile means no candidates.
     */
    List<AnalysisContext.FactSnapshot> boundedFacts(
            ProjectContextSnapshot snapshot, String storyDescription) {
        if (snapshot.latestProjectProfile() == null
                || snapshot.latestProjectProfile().analysisId() == null) {
            return List.of();
        }
        UUID analysisId = snapshot.latestProjectProfile().analysisId();
        List<ScoredFact> scored = rankedFacts(
                analysisId, List.of(), IntentTerms.extract(storyDescription));
        return scored.stream()
                .filter(ScoredFact::relevant)
                .limit(MAXIMUM_FACT_CANDIDATES)
                .map(value -> toFactSnapshot(value.fact()))
                .toList();
    }

    /** Bounded Observation counterpart of {@link #boundedFacts}. */
    List<AnalysisContext.ObservationSnapshot> boundedObservations(
            ProjectContextSnapshot snapshot, String storyDescription) {
        if (snapshot.latestProjectProfile() == null
                || snapshot.latestProjectProfile().analysisId() == null) {
            return List.of();
        }
        UUID analysisId = snapshot.latestProjectProfile().analysisId();
        List<ScoredObservation> scored = rankedObservations(
                analysisId, List.of(), IntentTerms.extract(storyDescription));
        return scored.stream()
                .filter(ScoredObservation::relevant)
                .limit(MAXIMUM_OBSERVATION_CANDIDATES)
                .map(value -> toObservationSnapshot(value.observation()))
                .toList();
    }

    private BoundedKnowledge boundedKnowledge(
            ProjectContextSnapshot snapshot,
            String intentText,
            ProjectContextSnapshot.EngineeringStorySnapshot currentStory,
            List<String> files
    ) {
        if (snapshot.latestProjectProfile() == null
                || snapshot.latestProjectProfile().analysisId() == null) {
            return new BoundedKnowledge(List.of(), List.of());
        }
        UUID analysisId = snapshot.latestProjectProfile().analysisId();
        List<String> storyTerms = IntentTerms.extract(selectionText(null, null, currentStory, files));
        List<String> intentTerms = IntentTerms.extract(intentText);
        List<ScoredFact> facts = rankedFacts(analysisId, storyTerms, intentTerms);
        List<ScoredObservation> observations = rankedObservations(
                analysisId, storyTerms, intentTerms);
        Map<UUID, ScoredFact> factsById = new HashMap<>();
        facts.forEach(value -> factsById.putIfAbsent(value.fact().getId(), value));

        List<ScoredObservation> selectedObservations = new ArrayList<>();
        LinkedHashSet<UUID> requiredFactIds = new LinkedHashSet<>();
        for (ScoredObservation candidate : observations) {
            if (!candidate.relevant()
                    || selectedObservations.size() >= MAXIMUM_OBSERVATION_CANDIDATES) {
                continue;
            }
            List<UUID> supportingIds = supportingFactIds(candidate.observation());
            if (!factsById.keySet().containsAll(supportingIds)) continue;
            LinkedHashSet<UUID> expanded = new LinkedHashSet<>(requiredFactIds);
            expanded.addAll(supportingIds);
            if (expanded.size() > MAXIMUM_FACT_CANDIDATES) continue;
            requiredFactIds = expanded;
            selectedObservations.add(candidate);
        }

        List<ScoredFact> selectedFacts = requiredFactIds.stream()
                .map(factsById::get)
                .filter(Objects::nonNull)
                .sorted(factOrder())
                .collect(java.util.stream.Collectors.toCollection(ArrayList::new));
        Set<UUID> selectedFactIds = new HashSet<>(requiredFactIds);
        for (ScoredFact candidate : facts) {
            if (selectedFacts.size() >= MAXIMUM_FACT_CANDIDATES) break;
            if (candidate.relevant() && selectedFactIds.add(candidate.fact().getId())) {
                selectedFacts.add(candidate);
            }
        }
        return new BoundedKnowledge(
                selectedFacts.stream().map(value -> toFactSnapshot(value.fact())).toList(),
                selectedObservations.stream()
                        .map(value -> toObservationSnapshot(value.observation())).toList());
    }

    private List<ScoredFact> rankedFacts(
            UUID analysisId,
            List<String> storyTerms,
            List<String> intentTerms
    ) {
        return factRepository.findByAnalysisIdOrderByDetectedAtDescIdDesc(
                        analysisId, org.springframework.data.domain.PageRequest.of(0, FACT_WINDOW))
                .stream()
                .map(fact -> new ScoredFact(fact,
                        IntentTerms.matches(storyTerms, factSearchText(fact)),
                        IntentTerms.matches(intentTerms, factSearchText(fact))))
                .sorted(factOrder())
                .toList();
    }

    private List<ScoredObservation> rankedObservations(
            UUID analysisId,
            List<String> storyTerms,
            List<String> intentTerms
    ) {
        return observationRepository.findByAnalysisIdOrderByCreatedAtDescIdDesc(
                        analysisId, org.springframework.data.domain.PageRequest.of(
                                0, OBSERVATION_WINDOW))
                .stream()
                .map(observation -> new ScoredObservation(observation,
                        IntentTerms.matches(storyTerms, observationSearchText(observation)),
                        IntentTerms.matches(intentTerms, observationSearchText(observation))))
                .sorted(observationOrder())
                .toList();
    }

    private String factSearchText(Fact fact) {
        return String.join(" ",
                Objects.toString(fact.getType(), ""),
                Objects.toString(fact.getContent(), ""),
                Objects.toString(fact.getSource(), ""),
                joinValues(fact.getEvidenceReferences()));
    }

    private String observationSearchText(Observation observation) {
        return Objects.toString(observation.getType(), "") + " "
                + Objects.toString(observation.getContent(), "");
    }

    private String joinValues(Iterable<?> values) {
        if (values == null) return "";
        List<String> normalized = new ArrayList<>();
        values.forEach(value -> {
            if (value != null) normalized.add(value.toString());
        });
        normalized.sort(String::compareTo);
        return String.join(" ", normalized);
    }

    private Comparator<ScoredFact> factOrder() {
        return Comparator.comparingLong(ScoredFact::storyMatches).reversed()
                .thenComparing(Comparator.comparingLong(ScoredFact::intentMatches).reversed())
                .thenComparing(value -> value.fact().getDetectedAt(),
                        Comparator.nullsLast(Comparator.reverseOrder()))
                .thenComparing(value -> value.fact().getId());
    }

    private Comparator<ScoredObservation> observationOrder() {
        return Comparator.comparingLong(ScoredObservation::storyMatches).reversed()
                .thenComparing(Comparator.comparingLong(
                        ScoredObservation::intentMatches).reversed())
                .thenComparing(value -> value.observation().getCreatedAt(),
                        Comparator.nullsLast(Comparator.reverseOrder()))
                .thenComparing(value -> value.observation().getId());
    }

    private List<UUID> supportingFactIds(Observation observation) {
        if (observation.getSupportingFacts() == null) return List.of();
        return observation.getSupportingFacts().stream()
                .map(Fact::getId)
                .filter(Objects::nonNull)
                .sorted(Comparator.comparing(UUID::toString))
                .toList();
    }

    private AnalysisContext.FactSnapshot toFactSnapshot(Fact fact) {
        List<String> references = fact.getEvidenceReferences() == null ? List.of()
                : fact.getEvidenceReferences().stream().sorted().toList();
        return new AnalysisContext.FactSnapshot(fact.getId(), fact.getType(), fact.getContent(),
                fact.getSource(), references, fact.getDetectedAt());
    }

    private AnalysisContext.ObservationSnapshot toObservationSnapshot(Observation observation) {
        return new AnalysisContext.ObservationSnapshot(
                observation.getId(), observation.getType(), observation.getContent(),
                observation.getRuleId(), observation.getRuleVersion(),
                supportingFactIds(observation), observation.getCreatedAt());
    }

    private record ScoredFact(Fact fact, long storyMatches, long intentMatches) {
        boolean relevant() {
            return storyMatches > 0 || intentMatches > 0;
        }
    }

    private record ScoredObservation(
            Observation observation,
            long storyMatches,
            long intentMatches
    ) {
        boolean relevant() {
            return storyMatches > 0 || intentMatches > 0;
        }
    }

    private record BoundedKnowledge(
            List<AnalysisContext.FactSnapshot> facts,
            List<AnalysisContext.ObservationSnapshot> observations
    ) { }

    private IntentDefinition createIntentDefinition(String storyDescription) {
        String objective = (storyDescription != null && !storyDescription.isBlank())
                ? storyDescription
                : "Engineering Story preparation";

        return new IntentDefinition(
                ENGINEERING_STORY_PREPARATION,
                "v1",
                objective,
                List.of(),
                List.of("deterministic evidence only"),
                Map.of(),
                "engineering-story-context-v1",
                List.of("engineering-story-v1"));
    }

    private UserGuidance createGuidance(String storyDescription) {
        return createGuidance(storyDescription, List.of());
    }

    private UserGuidance createGuidance(String storyDescription, List<String> requestedFiles) {
        if ((storyDescription == null || storyDescription.isBlank())
                && (requestedFiles == null || requestedFiles.stream()
                .noneMatch(value -> value != null && !value.isBlank()))) {
            return null;
        }
        return new UserGuidance(
                storyDescription == null ? "" : storyDescription,
                "kiko",
                "focused",
                "analytical",
                ENGINEERING_STORY_PREPARATION,
                requestedFiles == null ? List.of() : requestedFiles.stream()
                        .filter(Objects::nonNull)
                        .map(String::trim)
                        .filter(value -> !value.isBlank())
                        .limit(10)
                        .toList());
    }

    /**
     * Filters RepositoryContext by story commit window using authoritative
     * repository history. Implements all Story 0111 scoping rules.
     */
    RepositoryContext filterByStoryScope(
            RepositoryContext context,
            UUID projectId,
            ProjectContextSnapshot snapshot,
            UUID storyId
    ) {
        return filterByStoryScope(context, projectId, snapshot, storyId, List.of());
    }

    /**
     * Story 0243: explicitly requested files survive the Story technical
     * filter; only Git history (commits, diffs) outside the Story window is removed.
     */
    RepositoryContext filterByStoryScope(
            RepositoryContext context,
            UUID projectId,
            ProjectContextSnapshot snapshot,
            UUID storyId,
            List<String> requestedFiles
    ) {
        var story = snapshot.engineeringStories().stream()
                .filter(s -> storyId.equals(s.id()))
                .findFirst()
                .orElse(null);

        if (story == null) {
            return filterToNonTechnical(context, requestedFiles);
        }

        String baseCommit = story.baseCommit();
        String targetCommit = story.targetCommit();

        if (baseCommit == null || targetCommit == null) {
            return filterToNonTechnical(context, requestedFiles);
        }

        Set<String> window = findCommitsInWindow(projectId, baseCommit, targetCommit);
        if (window.isEmpty()) {
            return filterToNonTechnical(context, requestedFiles);
        }

        return filterContextByCommitSet(context, window, requestedFiles);
    }

    private RepositoryContext filterBaseOnly(
            RepositoryContext context,
            UUID projectId,
            String baseCommit,
            String targetCommit
    ) {
        String snapshotRevision = resolveDeterministicSnapshotRevision(projectId);
        if (snapshotRevision == null) {
            return filterToNonTechnical(context);
        }
        String upperBound = targetCommit != null ? targetCommit : snapshotRevision;
        Set<String> window = findCommitsInWindow(projectId, baseCommit, upperBound);
        if (window.isEmpty()) {
            return filterToNonTechnical(context);
        }
        return filterContextByCommitSet(context, window);
    }

    private String resolveDeterministicSnapshotRevision(UUID projectId) {
        ProjectFreshnessSummary summary = freshnessService.summary(projectId);
        for (var row : summary.checkedSources()) {
            if (row.baseline() != null && row.baseline().analyzedRevision() != null) {
                return row.baseline().analyzedRevision();
            }
        }
        for (var row : summary.checkedSources()) {
            if (row.source().ingestedRevision() != null) {
                return row.source().ingestedRevision();
            }
        }
        return null;
    }

    private RepositoryContext filterToNonTechnical(RepositoryContext context) {
        return filterToNonTechnical(context, List.of());
    }

    private RepositoryContext filterToNonTechnical(RepositoryContext context, List<String> requestedFiles) {
        List<RepositoryEvidence> nonTechnical = context.evidence().stream()
                .filter(e -> !isTechnicalEvidence(e) || isRequestedFileEvidence(e, requestedFiles))
                .toList();
        return withFilteredEvidence(context, nonTechnical,
                candidate -> !isTechnicalCandidate(candidate)
                        || isRequestedFile(candidate.kind(), candidate.originatingFile(), requestedFiles));
    }

    private RepositoryContext filterContextByCommitSet(
            RepositoryContext context,
            Set<String> commitHashesInWindow
    ) {
        return filterContextByCommitSet(context, commitHashesInWindow, List.of());
    }

    private RepositoryContext filterContextByCommitSet(
            RepositoryContext context,
            Set<String> commitHashesInWindow,
            List<String> requestedFiles
    ) {
        List<RepositoryEvidence> filtered = context.evidence().stream()
                .filter(e -> {
                    if (!isTechnicalEvidence(e) || isRequestedFileEvidence(e, requestedFiles)) return true;
                    return evidenceRefersToCommitsInWindow(e, commitHashesInWindow);
                })
                .toList();
        return withFilteredEvidence(context, filtered,
                candidate -> !isTechnicalCandidate(candidate)
                        || isRequestedFile(candidate.kind(), candidate.originatingFile(), requestedFiles)
                        || candidate.relatedReferences().stream().map(this::extractCommitSha)
                        .anyMatch(sha -> sha != null && commitHashesInWindow.contains(sha))
                        || commitHashesInWindow.contains(extractCommitSha(candidate.reference())));
    }

    private static final Set<String> FILE_EVIDENCE_KINDS = Set.of("SOURCE_FILE", "TEST_FILE", "CONFIG_FILE");

    private boolean isRequestedFileEvidence(RepositoryEvidence evidence, List<String> requestedFiles) {
        return evidence.provenance() != null
                && isRequestedFile(evidence.kind(), evidence.provenance().originatingFile(), requestedFiles);
    }

    private boolean isRequestedFile(String kind, String path, List<String> requestedFiles) {
        if (requestedFiles == null || requestedFiles.isEmpty() || !FILE_EVIDENCE_KINDS.contains(kind)
                || path == null) {
            return false;
        }
        String file = path.replace('\\', '/');
        return requestedFiles.stream().filter(java.util.Objects::nonNull).map(value -> value.replace('\\', '/'))
                .anyMatch(requested -> file.equals(requested) || file.startsWith(requested + "/"));
    }

    private boolean isTechnicalEvidence(RepositoryEvidence evidence) {
        String sourceType = evidence.provenance() != null
                ? evidence.provenance().sourceType() : null;
        return isTechnicalKind(evidence.kind(), sourceType);
    }

    private boolean isTechnicalCandidate(RepositoryContext.CandidateMetadata candidate) {
        return isTechnicalKind(candidate.kind(), candidate.sourceType());
    }

    private boolean isTechnicalKind(String kind, String sourceType) {
        if ("CORE_KNOWLEDGE".equals(sourceType)
                && (kind.equals("INSIGHT") || kind.equals("DECISION")
                    || kind.equals("ENGINEERING_EVENT"))) {
            return false;
        }
        if (kind.equals("PROJECT_NOTE") || kind.equals("MILESTONE")
                || kind.equals("ARTIFACT") || kind.equals("ENGINEERING_STORY")
                || kind.equals("CHALLENGE") || kind.equals("STORY_DOCUMENT")
                || kind.equals("ADR_DOCUMENT") || kind.equals("ROADMAP_DOCUMENT")) {
            return false;
        }
        if (kind.equals("ANALYSIS") || kind.equals("FRESHNESS")
                || kind.equals("DIAGNOSTIC") || kind.equals("SELECTION_METADATA")) {
            return false;
        }
        return true;
    }

    private boolean evidenceRefersToCommitsInWindow(
            RepositoryEvidence evidence,
            Set<String> commitHashesInWindow
    ) {
        String sha = extractCommitSha(evidence.reference());
        if (sha != null && commitHashesInWindow.contains(sha)) return true;

        for (String ref : evidence.relatedReferences()) {
            sha = extractCommitSha(ref);
            if (sha != null && commitHashesInWindow.contains(sha)) return true;
        }

        return false;
    }

    private String extractCommitSha(String reference) {
        if (reference == null) return null;
        Matcher gitMatcher = GIT_COMMIT_REFERENCE.matcher(reference);
        if (gitMatcher.matches()) return gitMatcher.group(1).toLowerCase();
        Matcher diffMatcher = DIFF_REFERENCE.matcher(reference);
        if (diffMatcher.matches()) return diffMatcher.group(1).toLowerCase();
        for (String token : reference.split(":")) {
            if (GIT_OBJECT_ID.matcher(token).matches()) return token.toLowerCase();
        }
        return null;
    }

    /**
     * Finds all commits in (baseCommit, targetCommit] using BFS graph
     * traversal on persisted commit-parent relationships.
     */
    private Set<String> findCommitsInWindow(
            UUID projectId,
            String baseCommitSha,
            String targetCommitSha
    ) {
        List<ProjectCommit> allCommits =
                commitRepository.findByProjectIdOrderByCommittedAtAscCommitHashAsc(projectId);
        if (allCommits == null) return Set.of();

        Map<String, ProjectCommit> commitBySha = new HashMap<>();
        for (ProjectCommit commit : allCommits) {
            if (commit == null || commit.getCommitHash() == null || commit.getParents() == null) return Set.of();
            if (!isValidGitObjectId(commit.getCommitHash())) return Set.of();
            String hash = commit.getCommitHash().toLowerCase();
            if (commitBySha.putIfAbsent(hash, commit) != null) return Set.of();
        }

        String baseLower = baseCommitSha.toLowerCase();
        String targetLower = targetCommitSha.toLowerCase();

        if (!commitBySha.containsKey(targetLower)) return Set.of();
        if (!commitBySha.containsKey(baseLower)) return Set.of();

        Set<String> ancestorsOfTarget = findAllAncestors(targetLower, commitBySha);
        if (ancestorsOfTarget == null || !ancestorsOfTarget.contains(baseLower)) return Set.of();

        Set<String> ancestorsOfBase = findAllAncestors(baseLower, commitBySha);
        if (ancestorsOfBase == null) return Set.of();

        Set<String> window = new HashSet<>(ancestorsOfTarget);
        window.removeAll(ancestorsOfBase);
        return window;
    }

    private Set<String> findAllAncestors(
            String startSha,
            Map<String, ProjectCommit> commitBySha
    ) {
        Set<String> visited = new HashSet<>();
        Queue<String> queue = new LinkedList<>();
        queue.add(startSha);
        visited.add(startSha);

        while (!queue.isEmpty()) {
            String currentSha = queue.poll();
            ProjectCommit current = commitBySha.get(currentSha);
            if (current == null || current.getParents() == null) return null;

            for (CommitParent parent : current.getParents()) {
                if (parent == null || parent.getParentHash() == null || parent.getParentHash().isBlank()) return null;
                if (!isValidGitObjectId(parent.getParentHash())) return null;
                String parentSha = parent.getParentHash().toLowerCase();
                if (!commitBySha.containsKey(parentSha)) return null;
                if (visited.add(parentSha)) {
                    queue.add(parentSha);
                }
            }
        }

        return visited;
    }

    private boolean isValidGitObjectId(String value) {
        return value != null && GIT_OBJECT_ID.matcher(value).matches();
    }

    private RepositoryContext withFilteredEvidence(
            RepositoryContext context,
            List<RepositoryEvidence> filteredEvidence,
            java.util.function.Predicate<RepositoryContext.CandidateMetadata> candidateScope
    ) {
        Map<com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer, Integer> selectedByLayer =
                new EnumMap<>(com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer.class);
        Map<String, Integer> selectedByKind = new HashMap<>();
        filteredEvidence.forEach(evidence -> {
            selectedByLayer.merge(evidence.layer(), 1, Integer::sum);
            selectedByKind.merge(evidence.kind(), 1, Integer::sum);
        });
        var diagnostics = context.diagnostics();
        var filteredDiagnostics = new com.hopeful117.devlogai.repositorycontext.RepositoryContextDiagnostics(
                diagnostics.candidatesByLayer(), diagnostics.candidatesByKind(), selectedByKind,
                diagnostics.preferredLayerAvailability(), diagnostics.uniqueCandidateCount(),
                diagnostics.duplicateCandidateCount());
        Set<String> filteredReferences = filteredEvidence.stream()
                .map(RepositoryEvidence::reference).collect(java.util.stream.Collectors.toSet());
        List<RepositoryContext.CandidateMetadata> filteredCandidates = context.candidates().stream()
                .filter(candidate -> filteredReferences.contains(candidate.reference())
                        || candidateScope.test(candidate))
                .toList();
        Set<String> candidateReferences = filteredCandidates.stream()
                .map(RepositoryContext.CandidateMetadata::reference)
                .collect(java.util.stream.Collectors.toSet());
        return new RepositoryContext(
                context.contextVersion(),
                context.profile(),
                context.activeProfileKeys(),
                context.contextPlanVersion(),
                context.contextIntelligenceExplanations(),
                filteredEvidence,
                selectedByLayer,
                filteredDiagnostics,
                context.budget(),
                context.usedTokens(),
                context.candidateCount(),
                Math.max(0, context.candidateCount() - filteredEvidence.size()),
                context.truncated(),
                context.selectionDecisions().stream()
                        .filter(decision -> filteredReferences.contains(decision.evidenceReference())
                                || (!decision.selected() && candidateReferences.contains(decision.evidenceReference())))
                        .toList(),
                context.warnings(),
                context.contextDigest(),
                filteredCandidates,
                context.revisionScope()
        );
    }
}
