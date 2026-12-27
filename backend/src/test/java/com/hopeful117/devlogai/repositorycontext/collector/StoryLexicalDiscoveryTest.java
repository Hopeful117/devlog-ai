package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.repositorycontext.DocumentCandidate;
import com.hopeful117.devlogai.repositorycontext.DocumentReference;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.StoryDocumentDiscoveryIndex;
import com.hopeful117.devlogai.repositorycontext.StoryDocumentDiscoveryIndex.Hit;
import com.hopeful117.devlogai.repositorycontext.StoryDocumentDiscoveryIndex.SearchResult;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrCandidate;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrCandidateDiscovery;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrOmission;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;

import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class StoryLexicalDiscoveryTest {
    private final UUID projectId = UUID.randomUUID();
    private final UUID sourceId = UUID.randomUUID();
    private final RepositoryRevisionScope scope = new RepositoryRevisionScope(
            projectId, sourceId, "rev", Path.of("/w"), RepositoryRevisionScope.SOURCE_REQUESTED);
    private final StoryDocumentDiscoveryIndex index = mock(StoryDocumentDiscoveryIndex.class);
    private final EngineeringStoryRepository registry = mock(EngineeringStoryRepository.class);

    @Test
    void linksEachDocumentToTheRegistryWithoutGuessing() {
        hits(hit(1, 4), hit(2, 4), hit(3, 4));
        when(registry.findByProject_Id(projectId)).thenReturn(List.of(
                StoryDiscoveryPipeline.story(1, path(1), StoryStatus.COMPLETED, Instant.EPOCH),
                StoryDiscoveryPipeline.story(2, "docs/stories/0002-old-name/story.md", StoryStatus.IN_PROGRESS, Instant.EPOCH),
                // Registered, but absent at this revision: it must not become a document.
                StoryDiscoveryPipeline.story(9, path(9), StoryStatus.REGISTERED, Instant.EPOCH)));

        var result = discover(Set.of(), new ArrayList<>());

        assertThat(result.registry().keySet()).containsExactly(path(1), path(2), path(3));
        assertThat(result.registry().get(path(1)).status()).isEqualTo("COMPLETED");
        assertThat(result.registry().get(path(1)).pathMismatch()).isFalse();
        assertThat(result.registry().get(path(2)).status()).isEqualTo("IN_PROGRESS");
        assertThat(result.registry().get(path(2)).pathMismatch()).isTrue();
        assertThat(StoryLexicalDiscovery.metadata(result.registry().get(path(2)), false))
                .containsEntry("storyRegistryDivergence", "REGISTRY_PATH_MISMATCH")
                .containsEntry("storyFileStatus", "NOT_STATED");
        assertThat(result.registry().get(path(3)).status()).isEqualTo("UNREGISTERED");
        assertThat(StoryLexicalDiscovery.metadata(result.registry().get(path(3)), true)).doesNotContainKey("storyId");
    }

    @Test
    void requiresHalfOfTheQuestionTermsAndSkipsExcludedDocuments() {
        hits(hit(1, 4), hit(2, 3), hit(3, 2));  // 6 question terms: 3 are needed

        var result = discover(Set.of(new DocumentReference(sourceId, path(1), "rev").toEvidenceReference()),
                new ArrayList<>());

        assertThat(result.lexicalPaths()).containsExactly(path(1), path(2), path(3));
        assertThat(result.candidates()).extracting(DocumentCandidate::path).containsExactly(path(2));
        assertThat(result.candidates().getFirst().isDiscoveredStory()).isTrue();
    }

    @Test
    void reportsAnIncompleteIndex() {
        when(index.search(any(), any(), any())).thenReturn(
                new SearchResult(List.of(), false, "STORY_INDEX_BYTE_LIMIT", false, 0, Map.of()));
        List<String> warnings = new ArrayList<>();

        assertThat(discover(Set.of(), warnings).candidates()).isEmpty();
        assertThat(warnings).containsExactly("STORY_LEXICAL_DISCOVERY_OMITTED:STORY_INDEX_BYTE_LIMIT");
    }

    @ParameterizedTest
    @ValueSource(ints = {0, 3})
    void theMaximumCannotLeaveTheAcceptedRange(int value) {
        assertThatThrownBy(() -> new StoryLexicalDiscovery(index, registry, true, value))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @ParameterizedTest(name = "main={0} adr={1} related={2} discovered={3} slots={4}")
    @CsvSource({
            "false, 6, 0, 3, 2, A1 A2 A3 D1 D2 A4 A5 A6",
            "false, 6, 0, 1, 2, A1 A2 A3 D1 A4 A5 A6",
            "false, 1, 0, 3, 2, A1 D1 D2",
            "false, 0, 0, 3, 1, D1",
            "true, 6, 1, 3, 1, M A1 A2 A3 D1 A4 A5 A6 R1",
            "true, 1, 2, 2, 1, M A1 D1 R1 R2",
            "false, 6, 0, 0, 2, A1 A2 A3 A4 A5 A6"
    })
    void slotsFollowTheAcceptedOrder(boolean main, int adrs, int related, int discovered, int slots, String expected) {
        List<DocumentCandidate> ordered = new ArrayList<>();
        if (main) ordered.add(candidate("M", "STORY_DOCUMENT", true, true));
        for (int i = 1; i <= adrs; i++) ordered.add(candidate("A" + i, "ADR_DOCUMENT", false, false));
        for (int i = 1; i <= related; i++) ordered.add(candidate("R" + i, "STORY_DOCUMENT", false, true));
        List<DocumentCandidate> found = new ArrayList<>();
        for (int i = 1; i <= discovered; i++) found.add(candidate("D" + i, "STORY_DOCUMENT", false, false));

        assertThat(StoryLexicalDiscovery.composeSlots(ordered, found, slots))
                .extracting(DocumentCandidate::path).containsExactly(expected.split(" "));
    }

    // --- Story 0313: fusion with the semantic channel ---

    @Test
    void bestSemanticStoryGoesFirstWithinTheThreshold() {
        // 1 is found by both channels, 7 by meaning only: rank fusion alone prefers 1.
        hits(hit(1, 6), hit(2, 5), hit(3, 4), hit(4, 4));
        var semantic = semantic(semanticHit(7, 0.31), semanticHit(1, 0.35));

        var discovery = discover(0.40, semantic, Set.of(), new ArrayList<>());
        assertThat(discovery.candidates()).extracting(DocumentCandidate::path)
                .containsExactly(path(7), path(1), path(2), path(3), path(4));
        assertThat(discovery.semanticFirst()).isTrue();
        assertThat(discovery.channels(path(7))).isEqualTo("QUESTION_SEMANTIC");
        assertThat(discovery.channels(path(1))).isEqualTo("QUESTION_LEXICAL,QUESTION_SEMANTIC");
        assertThat(discovery.channels(path(2))).isEqualTo("QUESTION_LEXICAL");
        assertThat(discovery.chunkHits(path(7))).hasSize(1);
        assertThat(discovery.chunkHits(path(2))).isEmpty();

        for (double distance : new double[] {0, 0.30}) {
            var fused = discover(distance, semantic, Set.of(), new ArrayList<>());
            assertThat(fused.candidates()).extracting(DocumentCandidate::path)
                    .containsExactly(path(1), path(7), path(2), path(3), path(4));
            assertThat(fused.semanticFirst()).isFalse();
        }
    }

    @Test
    void excludedAndForeignSemanticResultsAreIgnored() {
        hits(hit(1, 6));
        String main = new com.hopeful117.devlogai.repositorycontext.DocumentReference(
                sourceId, path(7), scope.resolvedRevision()).toEvidenceReference();
        var semantic = semantic(semanticHit(7, 0.10),
                new AdrCandidate(UUID.randomUUID(), path(8), 0.11),
                new AdrCandidate(id("docs/decisions/ADR-001.md"), "docs/decisions/ADR-001.md", 0.12),
                semanticHit(9, 0.20));

        assertThat(discover(0.40, semantic, Set.of(main), new ArrayList<>()).candidates())
                .extracting(DocumentCandidate::path).containsExactly(path(9), path(1));
    }

    /** AC-3: whatever stops the semantic channel, the lexical outcome is untouched and the reason is typed. */
    @ParameterizedTest
    @org.junit.jupiter.params.provider.EnumSource(AdrOmission.class)
    void omittedSemanticChannelLeavesTheLexicalResult(AdrOmission reason) {
        hits(hit(3, 6), hit(1, 5), hit(2, 3), hit(5, 1));
        List<String> reference = new ArrayList<>();
        var lexicalOnly = discover(Set.of(), reference);
        List<String> warnings = new ArrayList<>();
        var omitted = discover(0.40, new AdrCandidateDiscovery(List.of(), reason, null, null), Set.of(), warnings);

        assertThat(omitted.candidates()).isEqualTo(lexicalOnly.candidates());
        assertThat(omitted.termWeights()).isEqualTo(lexicalOnly.termWeights());
        assertThat(omitted.registry()).isEqualTo(lexicalOnly.registry());
        if (reason == AdrOmission.DISABLED) {
            assertThat(warnings).isEqualTo(reference);
            assertThat(omitted.semanticHits()).isNull();
        } else {
            assertThat(warnings).anyMatch(warning -> warning.startsWith("STORY_SEMANTIC_DISCOVERY_OMITTED:" + reason));
        }
    }

    @Test
    void semanticChannelWorksWhenTheLexicalIndexIsOmitted() {
        when(index.search(any(), any(), any())).thenReturn(
                new SearchResult(List.of(), false, "STORY_INDEX_BUILD_TIMEOUT", true, 0, Map.of()));
        List<String> warnings = new ArrayList<>();
        assertThat(discover(0.40, semantic(semanticHit(7, 0.2)), Set.of(), warnings).candidates())
                .extracting(DocumentCandidate::path).containsExactly(path(7));
        assertThat(warnings).contains("STORY_LEXICAL_DISCOVERY_OMITTED:STORY_INDEX_BUILD_TIMEOUT");
    }

    /** Story 0315 AC-2 and AC-3, with a value of 0.01 and a search limit of 0.40. */
    @ParameterizedTest
    @CsvSource({
            "0.30,   0.3099, false",  // too close to the second
            "0.34,   0.35,   true",   // equal, although 0.35 - 0.34 is slightly below 0.01 in floating point
            "0.30,   0.32,   true",
            "0.38,   ,       true",   // alone: the second is at 0.40 at best
            "0.395,  ,       false",
            ",       ,       false"}) // nothing near enough
    void aStoryIsDeliveredOnlyWhenItIsClearlyTheClosest(Double best, Double second, boolean delivered) {
        hits(hit(1, 6), hit(3, 6));  // words match in every case
        List<AdrCandidate> found = new ArrayList<>();
        if (best != null) found.add(semanticHit(3, best));
        if (second != null) found.add(semanticHit(4, second));
        List<String> warnings = new ArrayList<>();

        var result = discoverWithGap(0.01, semantic(found.toArray(AdrCandidate[]::new)), Set.of(), warnings);

        assertThat(result.withheld()).isEqualTo(!delivered);
        assertThat(result.semanticHits()).hasSameSizeAs(found);
        if (delivered) {
            assertThat(result.candidates().getFirst().path()).isEqualTo(path(3));
            assertThat(warnings).isEmpty();
        } else {
            assertThat(result.candidates()).isEmpty();
            assertThat(result.lexicalPaths()).containsExactly(path(1), path(3));
            assertThat(warnings).containsExactly("STORY_DISCOVERY_NO_CLEAR_MATCH");
        }
        // Off: the same results as before this Story, whatever the gap.
        var off = discoverWithGap(0, semantic(found.toArray(AdrCandidate[]::new)), Set.of(), warnings);
        assertThat(off.candidates()).isNotEmpty();
        assertThat(off.distanceGap()).isNull();
        assertThat(off.withheld()).isNull();
    }

    /** Story 0315 AC-4: words alone answer when semantic search did not run. */
    @ParameterizedTest
    @org.junit.jupiter.params.provider.EnumSource(AdrOmission.class)
    void theGapRuleNeedsACompleteSemanticSearch(AdrOmission reason) {
        hits(hit(1, 6));
        List<String> warnings = new ArrayList<>();
        var omitted = discoverWithGap(0.01, new AdrCandidateDiscovery(List.of(), reason, null, null), Set.of(), warnings);

        assertThat(omitted).isEqualTo(discover(0.40, new AdrCandidateDiscovery(List.of(), reason, null, null),
                Set.of(), new ArrayList<>()));
        assertThat(omitted.candidates()).hasSize(1);
        assertThat(discoverWithGap(0.01, null, Set.of(), warnings).candidates()).hasSize(1);
        assertThat(warnings).doesNotContain("STORY_DISCOVERY_NO_CLEAR_MATCH");
    }

    @Test
    void aStoryAlreadyInTheContextDoesNotCountInTheGap() {
        hits();
        String main = new DocumentReference(sourceId, path(7), scope.resolvedRevision()).toEvidenceReference();
        var close = semantic(semanticHit(7, 0.200), semanticHit(8, 0.201), semanticHit(9, 0.250));

        assertThat(discoverWithGap(0.01, close, Set.of(main), new ArrayList<>()).candidates())
                .extracting(DocumentCandidate::path).startsWith(path(8));
        assertThat(discoverWithGap(0.01, close, Set.of(), new ArrayList<>()).candidates()).isEmpty();
    }

    @ParameterizedTest
    @ValueSource(doubles = {-0.01, 2.1, Double.NaN})
    void refusesAnImpossibleGap(double gap) {
        var discovery = new StoryLexicalDiscovery(index, registry, true, 1);
        assertThatThrownBy(() -> discovery.setMinDistanceGap(gap)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void equalFusedScoresPreferTheBetterSemanticRank() {
        assertThat(StoryLexicalDiscovery.fuse(List.of("a", "b"), List.of())).containsExactly("a", "b");
        // Lexical ranks beyond three do not count, so "d" scores as a semantic-only result.
        assertThat(StoryLexicalDiscovery.fuse(List.of("a", "b", "c", "d"), List.of("s", "d")))
                .containsExactly("s", "d", "a", "b", "c");
    }

    private StoryLexicalDiscovery.Discovery discoverWithGap(double gap, AdrCandidateDiscovery semantic,
            Set<String> excluded, List<String> warnings) {
        var discovery = new StoryLexicalDiscovery(index, registry, true, 2);
        discovery.setMinDistanceGap(gap);
        return discovery.discover(scope, new SynchronizedWorkspace(sourceId, Path.of("/w"), "rev"),
                "question", excluded, Instant.EPOCH, warnings, semantic);
    }

    private StoryLexicalDiscovery.Discovery discover(Set<String> excluded, List<String> warnings) {
        return discover(0.40, null, excluded, warnings);
    }

    private StoryLexicalDiscovery.Discovery discover(double semanticFirstDistance, AdrCandidateDiscovery semantic,
            Set<String> excluded, List<String> warnings) {
        var discovery = new StoryLexicalDiscovery(index, registry, true, 2);
        discovery.setSemanticFirstDistance(semanticFirstDistance);
        return discovery.discover(scope, new SynchronizedWorkspace(sourceId, Path.of("/w"), "rev"),
                "question", excluded, Instant.EPOCH, warnings, semantic);
    }

    private static AdrCandidateDiscovery semantic(AdrCandidate... hits) {
        return new AdrCandidateDiscovery(List.of(hits), null, null, null);
    }

    private AdrCandidate semanticHit(int number, double distance) {
        return new AdrCandidate(id(path(number)), path(number), distance,
                List.of(new com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.ChunkHit(
                        0, "h", distance)));
    }

    private UUID id(String path) {
        return com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory.canonicalSourceId(
                scope.projectId(), sourceId, path);
    }

    private void hits(Hit... hits) {
        when(index.search(any(), any(), any())).thenReturn(
                new SearchResult(List.of(hits), true, null, true, 6, Map.of("term", 1.0)));
    }

    private static Hit hit(int number, int matched) {
        return new Hit(path(number), "%04d".formatted(number), 100 - number, matched);
    }

    private static String path(int number) {
        return "docs/stories/%04d-story/story.md".formatted(number);
    }

    private static DocumentCandidate candidate(String name, String kind, boolean main, boolean related) {
        return new DocumentCandidate(kind, name, name, RepositoryContextLayer.ADR, name, Instant.EPOCH, "s", name,
                null, 0, main, 0, related, !related);
    }
}
