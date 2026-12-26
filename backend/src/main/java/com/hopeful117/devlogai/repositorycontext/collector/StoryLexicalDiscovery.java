package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.repositorycontext.DocumentCandidate;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentReference;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.StoryDocumentDiscoveryIndex;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Story 0311 (ADR-080 D15, D16, D19): question-driven lexical discovery of Engineering Story
 * documents. It nominates candidates and states what the registry says about them; it never
 * calls a provider and never treats a Story as proof of implementation.
 */
@Component
public class StoryLexicalDiscovery {
    private static final Logger log = LoggerFactory.getLogger(StoryLexicalDiscovery.class);

    static final String WARNING_LEXICAL_OMITTED = "STORY_LEXICAL_DISCOVERY_OMITTED";
    static final String WARNING_REGISTRY_UNAVAILABLE = "STORY_REGISTRY_UNAVAILABLE";
    static final String REGISTRY_PATH_MISMATCH = "REGISTRY_PATH_MISMATCH";
    static final String NOT_ESTABLISHED = "NOT_ESTABLISHED";
    /** ADR-080 D19 ceiling. The default is one: two cost three ADR questions in the Story 0311 measurement. */
    static final int MAX_DISCOVERED_STORIES = 2;
    /** Share of the question's distinct terms a Story must contain (same rule as Story 0275 D1). */
    private static final double MIN_TERM_COVERAGE = 0.5;

    private final StoryDocumentDiscoveryIndex index;
    private final EngineeringStoryRepository stories;
    private final boolean enabled;
    private final int maxDiscovered;

    public StoryLexicalDiscovery(
            StoryDocumentDiscoveryIndex index,
            EngineeringStoryRepository stories,
            @Value("${devlog.retrieval.story-lexical.enabled:false}") boolean enabled,
            @Value("${devlog.retrieval.story-lexical.max-discovered:1}") int maxDiscovered
    ) {
        if (maxDiscovered < 1 || maxDiscovered > MAX_DISCOVERED_STORIES) {
            throw new IllegalArgumentException("devlog.retrieval.story-lexical.max-discovered must be 1 or 2");
        }
        this.index = index;
        this.stories = stories;
        this.enabled = enabled;
        this.maxDiscovered = maxDiscovered;
    }

    boolean enabled() {
        return enabled;
    }

    /** One slot at most when the request names a main Story. */
    int slots(boolean mainStory) {
        return mainStory ? 1 : maxDiscovered;
    }

    /**
     * @param candidates eligible Stories, best first
     * @param registry   registry facts per candidate path
     */
    record Discovery(List<DocumentCandidate> candidates, List<String> lexicalPaths,
                     Map<String, Double> termWeights, Map<String, RegistryLink> registry) {
        static final Discovery NONE = new Discovery(List.of(), List.of(), Map.of(), Map.of());
    }

    record RegistryLink(String status, String storyId, boolean pathMismatch) { }

    Discovery discover(RepositoryRevisionScope scope, SynchronizedWorkspace workspace, String question,
                       Set<String> excludedReferences, Instant occurredAt, List<String> warnings) {
        StoryDocumentDiscoveryIndex.SearchResult result = index.search(scope, workspace, question);
        if (!result.complete()) {
            warnings.add(WARNING_LEXICAL_OMITTED + ":" + DocumentBodyCollector.warningCode(result.omissionReason()));
            return Discovery.NONE;
        }
        List<String> lexicalPaths = new ArrayList<>();
        List<DocumentCandidate> candidates = new ArrayList<>();
        for (StoryDocumentDiscoveryIndex.Hit hit : result.hits()) {
            lexicalPaths.add(hit.path());
            if (hit.matchedTerms() < MIN_TERM_COVERAGE * result.questionTerms()) continue;
            String reference = new DocumentReference(scope.sourceId(), hit.path(), scope.resolvedRevision())
                    .toEvidenceReference();
            if (excludedReferences.contains(reference)) continue;
            candidates.add(new DocumentCandidate(DocumentCorpus.ENGINEERING_STORY.evidenceKind(), hit.path(),
                    "Story " + hit.storyNumber(), RepositoryContextLayer.PROJECT_DOCUMENTATION, reference,
                    occurredAt, scope.sourceId().toString(), hit.path(), null,
                    Integer.parseInt(hit.storyNumber()), false, hit.relevance(), false, true));
        }
        return new Discovery(List.copyOf(candidates), List.copyOf(lexicalPaths), result.termWeights(),
                candidates.isEmpty() ? Map.of() : registryLinks(scope, candidates, warnings));
    }

    private Map<String, RegistryLink> registryLinks(
            RepositoryRevisionScope scope, List<DocumentCandidate> candidates, List<String> warnings) {
        Map<String, RegistryLink> links = new LinkedHashMap<>();
        Map<String, EngineeringStory> byPath = new LinkedHashMap<>();
        Map<Integer, EngineeringStory> byNumber = new LinkedHashMap<>();
        try {
            for (EngineeringStory story : stories.findByProject_Id(scope.projectId())) {
                if (story.getStoryPath() != null) byPath.put(story.getStoryPath(), story);
                if (story.getStoryNumber() != null) byNumber.put(story.getStoryNumber(), story);
            }
        } catch (RuntimeException unavailable) {
            log.warn("Story registry could not be read for project {}: {}", scope.projectId(),
                    unavailable.getClass().getSimpleName());
            warnings.add(WARNING_REGISTRY_UNAVAILABLE);
            candidates.forEach(candidate ->
                    links.put(candidate.path(), new RegistryLink("UNAVAILABLE", null, false)));
            return links;
        }
        for (DocumentCandidate candidate : candidates) {
            EngineeringStory exact = byPath.get(candidate.path());
            EngineeringStory story = exact != null ? exact : byNumber.get(candidate.storyNumber());
            links.put(candidate.path(), story == null
                    ? new RegistryLink("UNREGISTERED", null, false)
                    : new RegistryLink(story.getStatus() == null ? "UNKNOWN" : story.getStatus().name(),
                            story.getId() == null ? null : story.getId().toString(), exact == null));
        }
        return links;
    }

    /**
     * ADR-080 D19: main Story, up to three ADRs, discovered Stories within their slots, then the
     * other candidates in their existing order. Without discovered Stories the order is unchanged.
     */
    static List<DocumentCandidate> composeSlots(
            List<DocumentCandidate> ordered, List<DocumentCandidate> discovered, int storySlots) {
        if (discovered.isEmpty() || storySlots < 1) return ordered;
        List<DocumentCandidate> head = new ArrayList<>();
        List<DocumentCandidate> tail = new ArrayList<>();
        int adrs = 0;
        for (DocumentCandidate candidate : ordered) {
            boolean adr = DocumentCorpus.ADR.evidenceKind().equals(candidate.kind());
            if (candidate.isMainStory() || adr && adrs < 3) {
                head.add(candidate);
                if (adr) adrs++;
            } else {
                tail.add(candidate);
            }
        }
        head.addAll(discovered.subList(0, Math.min(storySlots, discovered.size())));
        head.addAll(tail);
        return head;
    }

    /** Markers the agent must see whatever happens to the metadata, so they are also in the summary. */
    static String summary(DocumentCandidate candidate, RegistryLink link, boolean fileStatesStatus) {
        return candidate.label() + " — current registry status: " + link.status()
                + (link.pathMismatch() ? " (" + REGISTRY_PATH_MISMATCH + ")" : "")
                + "; status in file: " + (fileStatesStatus ? "see text" : "NOT_STATED")
                + "; implementation evidence: " + NOT_ESTABLISHED
                + "; applicability to this revision: " + NOT_ESTABLISHED;
    }

    static Map<String, String> metadata(RegistryLink link, boolean fileStatesStatus) {
        Map<String, String> metadata = new LinkedHashMap<>();
        metadata.put("storyRegistryStatus", link.status());
        metadata.put("storyRegistryStatusBasis", "CURRENT_REGISTRY");
        if (link.storyId() != null) metadata.put("storyId", link.storyId());
        if (link.pathMismatch()) metadata.put("storyRegistryDivergence", REGISTRY_PATH_MISMATCH);
        metadata.put("storyFileStatus", fileStatesStatus ? "STATED" : "NOT_STATED");
        metadata.put("implementationEvidence", NOT_ESTABLISHED);
        metadata.put("applicability", NOT_ESTABLISHED);
        return metadata;
    }
}
