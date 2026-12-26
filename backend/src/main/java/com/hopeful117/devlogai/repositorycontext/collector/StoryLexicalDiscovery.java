package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.repositorycontext.DocumentCandidate;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentReference;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.StoryDocumentDiscoveryIndex;
import com.hopeful117.devlogai.repositorycontext.ranking.RetrievalFusionService;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrCandidate;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrCandidateDiscovery;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrOmission;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.ChunkHit;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Story 0311 (ADR-080 D15, D16, D19): question-driven discovery of Engineering Story documents. It
 * nominates candidates and states what the registry says about them; it never calls a provider and
 * never treats a Story as proof of implementation. Story 0313 fuses the lexical channel with the
 * semantic results it is given; without them the outcome is that of the lexical channel alone.
 */
@Component
public class StoryLexicalDiscovery {
    private static final Logger log = LoggerFactory.getLogger(StoryLexicalDiscovery.class);

    static final String WARNING_LEXICAL_OMITTED = "STORY_LEXICAL_DISCOVERY_OMITTED";
    static final String WARNING_SEMANTIC_OMITTED = "STORY_SEMANTIC_DISCOVERY_OMITTED";
    static final String WARNING_REGISTRY_UNAVAILABLE = "STORY_REGISTRY_UNAVAILABLE";
    static final String REGISTRY_PATH_MISMATCH = "REGISTRY_PATH_MISMATCH";
    static final String NOT_ESTABLISHED = "NOT_ESTABLISHED";
    /** ADR-080 D19 ceiling. The default is one: two cost three ADR questions in the Story 0311 measurement. */
    static final int MAX_DISCOVERED_STORIES = 2;
    /** Share of the question's distinct terms a Story must contain (same rule as Story 0275 D1). */
    private static final double MIN_TERM_COVERAGE = 0.5;

    /** Fusion settings validated for ADRs (Stories 0273 and 0278), used unchanged. */
    private static final int LEXICAL_FUSION_DEPTH = 3;
    private static final int RRF_K = 60;
    private static final double LEXICAL_WEIGHT = 1.0;
    private static final double SEMANTIC_WEIGHT = 1.5;
    private static final RetrievalFusionService FUSION = new RetrievalFusionService(LEXICAL_WEIGHT, SEMANTIC_WEIGHT);

    /**
     * Story 0313: the best semantic Story goes first when its distance is at most this (0 = off).
     * One slot leaves no room for the usual rank fusion to place it second.
     */
    private double semanticFirstDistance = 0.40;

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

    @Value("${devlog.retrieval.story-fusion.semantic-first-distance:0.40}")
    void setSemanticFirstDistance(double distance) {
        if (!(distance >= 0 && distance <= 2)) {
            throw new IllegalArgumentException(
                    "devlog.retrieval.story-fusion.semantic-first-distance must be a cosine distance");
        }
        this.semanticFirstDistance = distance;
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
     * @param lexicallyEligible paths nominated by the lexical channel
     * @param semanticHits accepted semantic results, best first; null when that channel is off
     * @param semanticFirst whether the first-place rule changed the first candidate
     */
    record Discovery(List<DocumentCandidate> candidates, List<String> lexicalPaths,
                     Map<String, Double> termWeights, Map<String, RegistryLink> registry,
                     Set<String> lexicallyEligible, List<AdrCandidate> semanticHits, boolean semanticFirst) {

        List<ChunkHit> chunkHits(String path) {
            return semanticHits == null ? List.of() : semanticHits.stream()
                    .filter(hit -> hit.path().equals(path)).findFirst().map(AdrCandidate::chunks).orElse(List.of());
        }

        String channels(String path) {
            boolean semantic = semanticHits != null && semanticHits.stream().anyMatch(hit -> hit.path().equals(path));
            if (!semantic) return DocumentBodyCollector.CHANNEL_QUESTION_LEXICAL;
            return lexicallyEligible.contains(path)
                    ? DocumentBodyCollector.CHANNEL_QUESTION_LEXICAL + "," + DocumentBodyCollector.CHANNEL_QUESTION_SEMANTIC
                    : DocumentBodyCollector.CHANNEL_QUESTION_SEMANTIC;
        }
    }

    record RegistryLink(String status, String storyId, boolean pathMismatch) { }

    /** @param semantic outcome of the semantic channel for Stories, or null when it was not consulted */
    Discovery discover(RepositoryRevisionScope scope, SynchronizedWorkspace workspace, String question,
                       Set<String> excludedReferences, Instant occurredAt, List<String> warnings,
                       AdrCandidateDiscovery semantic) {
        StoryDocumentDiscoveryIndex.SearchResult result = index.search(scope, workspace, question);
        List<String> lexicalPaths = new ArrayList<>();
        Map<String, DocumentCandidate> candidates = new LinkedHashMap<>();
        if (!result.complete()) {
            warnings.add(WARNING_LEXICAL_OMITTED + ":" + DocumentBodyCollector.warningCode(result.omissionReason()));
        } else {
            for (StoryDocumentDiscoveryIndex.Hit hit : result.hits()) {
                lexicalPaths.add(hit.path());
                if (hit.matchedTerms() < MIN_TERM_COVERAGE * result.questionTerms()) continue;
                DocumentCandidate candidate = candidate(scope, hit.path(), hit.storyNumber(), hit.relevance(), occurredAt);
                if (!excludedReferences.contains(candidate.evidenceRef())) candidates.put(hit.path(), candidate);
            }
        }
        List<String> lexical = List.copyOf(candidates.keySet());

        String semanticWarning = DocumentBodyCollector.semanticOmissionWarning(WARNING_SEMANTIC_OMITTED, semantic);
        if (semanticWarning != null) warnings.add(semanticWarning);
        List<AdrCandidate> semanticHits = new ArrayList<>();
        for (AdrCandidate hit : semantic == null ? List.<AdrCandidate>of() : semantic.candidates()) {
            var number = DocumentCorpus.ENGINEERING_STORY.documentNumber(hit.path());
            if (number.isEmpty() || !RepositoryDocumentInventory.canonicalSourceId(
                    scope.projectId(), scope.sourceId(), hit.path()).equals(hit.sourceId())) continue;
            DocumentCandidate candidate = candidate(scope, hit.path(), number.get(), 0, occurredAt);
            if (excludedReferences.contains(candidate.evidenceRef())) continue;
            candidates.putIfAbsent(hit.path(), candidate);
            semanticHits.add(hit);
        }

        List<String> fused = fuse(lexical, semanticHits.stream().map(AdrCandidate::path).toList());
        boolean semanticFirst = false;
        if (semanticFirstDistance > 0 && !semanticHits.isEmpty()
                && semanticHits.getFirst().distance() <= semanticFirstDistance) {
            String best = semanticHits.getFirst().path();
            semanticFirst = !best.equals(fused.getFirst());
            fused.remove(best);
            fused.addFirst(best);
        }
        List<DocumentCandidate> ordered = fused.stream().map(candidates::get).toList();
        boolean semanticOff = semantic == null || semantic.omission() == AdrOmission.DISABLED;
        return new Discovery(ordered, List.copyOf(lexicalPaths), result.complete() ? result.termWeights() : Map.of(),
                ordered.isEmpty() ? Map.of() : registryLinks(scope, ordered, warnings),
                new HashSet<>(lexical), semanticOff ? null : List.copyOf(semanticHits), semanticFirst);
    }

    private static DocumentCandidate candidate(
            RepositoryRevisionScope scope, String path, String number, int relevance, Instant occurredAt) {
        String reference = new DocumentReference(scope.sourceId(), path, scope.resolvedRevision()).toEvidenceReference();
        return new DocumentCandidate(DocumentCorpus.ENGINEERING_STORY.evidenceKind(), path,
                "Story " + number, RepositoryContextLayer.PROJECT_DOCUMENTATION, reference,
                occurredAt, scope.sourceId().toString(), path, null,
                Integer.parseInt(number), false, relevance, false, true);
    }

    /** RRF order; ties go to the better semantic rank, then to the lexical order. Lexical order without semantic results. */
    static List<String> fuse(List<String> lexical, List<String> semantic) {
        List<String> all = new ArrayList<>(semantic);
        lexical.stream().filter(path -> !semantic.contains(path)).forEach(all::add);
        if (semantic.isEmpty()) return all;
        Map<String, Integer> scores = FUSION.fuseReferences(
                lexical.subList(0, Math.min(LEXICAL_FUSION_DEPTH, lexical.size())), semantic,
                RRF_K, LEXICAL_WEIGHT, SEMANTIC_WEIGHT);
        all.sort(Comparator.comparingInt((String path) -> scores.getOrDefault(path, 0)).reversed());
        return all;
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
