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

    private StoryLexicalDiscovery.Discovery discover(Set<String> excluded, List<String> warnings) {
        return new StoryLexicalDiscovery(index, registry, true, 2).discover(scope,
                new SynchronizedWorkspace(sourceId, Path.of("/w"), "rev"), "question", excluded, Instant.EPOCH, warnings);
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
