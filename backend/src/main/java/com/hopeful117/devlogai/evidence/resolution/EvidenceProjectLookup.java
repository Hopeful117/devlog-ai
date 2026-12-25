package com.hopeful117.devlogai.evidence.resolution;

import com.hopeful117.devlogai.analysis.repository.AnalysisRepository;
import com.hopeful117.devlogai.artifact.repository.ArtifactRepository;
import com.hopeful117.devlogai.challenge.repository.ChallengeRepository;
import com.hopeful117.devlogai.decision.repository.DecisionRepository;
import com.hopeful117.devlogai.engineeringevent.EngineeringEventRepository;
import com.hopeful117.devlogai.fact.repository.FactRepository;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.util.Optional;
import java.util.UUID;

/** Story 0307: names the project that owns a canonical reference, without resolving its content. */
@Component
@RequiredArgsConstructor
public class EvidenceProjectLookup {
    private final CanonicalEvidenceReferenceParser parser;
    private final SourceRepository sources;
    private final FactRepository facts;
    private final AnalysisRepository analyses;
    private final DecisionRepository decisions;
    private final EngineeringEventRepository events;
    private final EngineeringStoryRepository stories;
    private final ArtifactRepository artifacts;
    private final ChallengeRepository challenges;

    /** Empty when nothing carries this identity; a malformed reference fails as in the resolution itself. */
    public Optional<UUID> projectOf(String reference) {
        ParsedEvidenceReference parsed = parser.parse(reference);
        return switch (parsed.family()) {
            case GIT_COMMIT, DIFF, DOCUMENT -> id(sources.findWithProjectById(parsed.sourceId())
                    .map(source -> source.getProject()));
            case FACT -> facts.findWithAnalysisById(identity(parsed))
                    .flatMap(fact -> analysisProject(fact.getAnalysis().getId()));
            case ANALYSIS -> analysisProject(identity(parsed));
            case DECISION -> id(decisions.findDetailedById(identity(parsed)).map(value -> value.getProject()));
            case ENGINEERING_EVENT -> id(events.findDetailedById(identity(parsed)).map(value -> value.getProject()));
            case STORY -> id(stories.findDetailedById(identity(parsed)).map(value -> value.getProject()));
            case ARTIFACT -> id(artifacts.findDetailedById(identity(parsed)).map(value -> value.getProject()));
            case CHALLENGE -> id(challenges.findDetailedById(identity(parsed)).map(value -> value.getProject()));
        };
    }

    private Optional<UUID> analysisProject(UUID analysisId) {
        return id(analyses.findWithProjectById(analysisId).map(value -> value.getProject()));
    }

    private static UUID identity(ParsedEvidenceReference parsed) {
        return UUID.fromString(parsed.pathOrIdentity());
    }

    private static Optional<UUID> id(Optional<Project> project) {
        return project.map(Project::getId);
    }
}
