package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;

import java.util.List;

/**
 * Extensible deterministic collector contract from ADR-038.
 */
public interface RepositoryContextCollector {
    String collectorId();

    String collectorVersion();

    List<RepositoryEvidence> collect(ContextRequest request);

    /**
     * Story 0271 D2: evidence plus bounded, content-free diagnostic warnings for this request.
     * The default reports none; collectors with observable omissions override it.
     */
    default CollectionResult collectWithDiagnostics(ContextRequest request) {
        return new CollectionResult(collect(request), List.of());
    }

    /**
     * @param adrDiscovery Story 0272 D2: optional text-free ADR discovery trace (null when not question-driven)
     * @param storyDiscovery Story 0311: optional text-free Story discovery trace (null when the channel is off)
     */
    record CollectionResult(
            List<RepositoryEvidence> evidence, List<String> warnings,
            com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace adrDiscovery,
            com.hopeful117.devlogai.repositorycontext.StoryDiscoveryTrace storyDiscovery) {
        public CollectionResult {
            evidence = List.copyOf(evidence);
            warnings = List.copyOf(warnings);
        }

        public CollectionResult(List<RepositoryEvidence> evidence, List<String> warnings,
                                com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace adrDiscovery) {
            this(evidence, warnings, adrDiscovery, null);
        }

        public CollectionResult(List<RepositoryEvidence> evidence, List<String> warnings) {
            this(evidence, warnings, null, null);
        }
    }
}
