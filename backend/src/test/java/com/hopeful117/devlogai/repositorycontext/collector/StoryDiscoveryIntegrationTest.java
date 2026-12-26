package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

import static com.hopeful117.devlogai.repositorycontext.collector.StoryDiscoveryPipeline.delivered;
import static com.hopeful117.devlogai.repositorycontext.collector.StoryDiscoveryPipeline.paths;
import static com.hopeful117.devlogai.repositorycontext.collector.StoryDiscoveryPipeline.story;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/** Story 0311: from a question to the final context, through the real collectors, ranking and selection. */
class StoryDiscoveryIntegrationTest {
    private static final String QUESTION = "How does the courier ledger reconcile parcel weights?";
    private static final String OLD = "docs/stories/0001-courier-ledger/story.md";
    private static final String TEXT =
            "# Story 0001 — Courier ledger\n\n## Status\n\nACCEPTED by the owner.\n\n## Objective\n\n"
                    + "The courier ledger must reconcile parcel weights every night.\n";

    @TempDir Path root;
    private final List<EngineeringStory> registered = new ArrayList<>();

    @BeforeEach
    void corpus() throws IOException {
        write(OLD, TEXT);
        registered.add(story(1, OLD, StoryStatus.REGISTERED, Instant.EPOCH));
        for (int number = 2; number <= 31; number++) {
            String path = "docs/stories/%04d-filler/story.md".formatted(number);
            write(path, "# Story %04d — Filler\n\n## Objective\n\nTopic number %d.\n".formatted(number, number));
            registered.add(story(number, path, StoryStatus.COMPLETED, Instant.EPOCH.plusSeconds(number)));
        }
        for (int number = 1; number <= 6; number++) adr(number, "Unrelated topic " + number + ".");
    }

    @Test
    void aStoryOlderThanTheTwentyMostRecentIsDeliveredWithItsMarkers() {
        StoryDiscoveryPipeline pipeline = pipeline(2);

        RepositoryContext context = pipeline.ask(QUESTION);

        RepositoryEvidence evidence = delivered(context, "STORY_DOCUMENT").getFirst();
        assertThat(paths(delivered(context, "STORY_DOCUMENT"))).containsExactly(OLD);
        assertThat(evidence.content().text()).isEqualTo(TEXT);
        assertThat(evidence.content().revision()).isEqualTo(StoryDiscoveryPipeline.REVISION);
        assertThat(evidence.extractionMetadata())
                .containsEntry("storyRegistryStatus", "REGISTERED")
                .containsEntry("storyRegistryStatusBasis", "CURRENT_REGISTRY")
                .containsEntry("storyId", registered.getFirst().getId().toString())
                .containsEntry("storyFileStatus", "STATED")
                .containsEntry("implementationEvidence", "NOT_ESTABLISHED")
                .containsEntry("applicability", "NOT_ESTABLISHED")
                .containsEntry("deliveredCharacterRanges", "0-" + TEXT.length())
                .containsEntry("discoveryChannels", "QUESTION_LEXICAL");
        assertThat(evidence.summary()).contains("current registry status: REGISTERED",
                "implementation evidence: NOT_ESTABLISHED", "applicability to this revision: NOT_ESTABLISHED");
        assertThat(context.evidence()).noneMatch(item -> "ENGINEERING_STORY".equals(item.kind())
                && item.reference().equals(evidence.reference()));
        verify(pipeline.registry, times(1)).findByProject_Id(pipeline.projectId);
    }

    @Test
    void theChannelIsOffWithoutItsFlagOrWithoutAQuestion() {
        StoryDiscoveryPipeline off = pipeline(0);
        RepositoryContext first = off.ask(QUESTION);

        assertThat(delivered(first, "STORY_DOCUMENT")).isEmpty();
        assertThat(first.warnings()).noneMatch(value -> value.startsWith("STORY_"));
        // Without a question the first Story of the context stays the only document, as before.
        assertThat(paths(delivered(pipeline(2).ask(null), "STORY_DOCUMENT")))
                .containsExactly("docs/stories/0031-filler/story.md");
    }

    @Test
    void theContextIsIdenticalWhenNoStoryIsEligible() {
        StoryDiscoveryPipeline pipeline = pipeline(2);
        String question = "Unrelated zebra quartz nebula violin?";
        RepositoryContext on = pipeline.ask(question);
        pipeline.documents.setStoryDiscovery(null);
        RepositoryContext off = pipeline.ask(question);

        assertThat(on.contextDigest()).isEqualTo(off.contextDigest());
    }

    @Test
    void strictLookupDeliversAStoryWithoutTheSemanticCollector() {
        StoryDiscoveryPipeline pipeline = pipeline(2);

        assertThat(paths(delivered(pipeline.askStrict(QUESTION), "STORY_DOCUMENT"))).containsExactly(OLD);
        verifyNoInteractions(pipeline.semantic);
    }

    @Test
    void aMainStoryIsNotDuplicatedAndLeavesOneDiscoverySlot() throws IOException {
        second("courier ledger reconcile parcel weights again");
        third("courier ledger reconcile parcel weights once more");
        StoryDiscoveryPipeline pipeline = pipeline(2);

        RepositoryContext context = pipeline.ask(QUESTION, registered.getFirst(), List.of(), List.of());

        List<String> stories = paths(delivered(context, "STORY_DOCUMENT"));
        assertThat(stories).hasSize(2).doesNotHaveDuplicates().contains(OLD);
    }

    @Test
    void discoveredStoriesTakeTwoSlotsAndLeaveThreeToAdrs() throws IOException {
        second("courier ledger reconcile parcel weights again");
        third("courier ledger reconcile parcel weights once more");
        for (int number = 1; number <= 6; number++) adr(number, "The courier ledger reconcile parcel weights " + number);

        RepositoryContext two = pipeline(2).ask(QUESTION);
        RepositoryContext one = pipeline(1).ask(QUESTION);
        RepositoryContext off = pipeline(0).ask(QUESTION);

        assertThat(delivered(two, "STORY_DOCUMENT")).hasSize(2);
        assertThat(delivered(two, "ADR_DOCUMENT")).hasSize(3);
        assertThat(delivered(one, "STORY_DOCUMENT")).hasSize(1);
        assertThat(delivered(one, "ADR_DOCUMENT")).hasSize(4);
        assertThat(delivered(off, "ADR_DOCUMENT")).hasSize(5);
        assertThat(two.evidence().stream().filter(item -> item.kind().endsWith("_DOCUMENT"))
                .mapToInt(item -> item.content().text().length()).sum()).isLessThanOrEqualTo(12_000);
        assertThat(two.usedTokens()).isLessThanOrEqualTo(6_000);
    }

    @Test
    void anExplicitlyRequestedFileKeepsItsBody() throws IOException {
        second("courier ledger reconcile parcel weights again");
        String file = "src/main/java/Ledger.java";
        write(file, "class Ledger {\n    void reconcile() { }\n}\n");

        RepositoryContext context = pipeline(2).ask(QUESTION, null, List.of(file), List.of());

        RepositoryEvidence requested = context.evidence().stream()
                .filter(item -> file.equals(item.provenance().originatingFile())).findFirst().orElseThrow();
        assertThat(requested.content().text()).contains("void reconcile()");
        assertThat(delivered(context, "STORY_DOCUMENT")).isNotEmpty();
    }

    @Test
    void aLongStoryIsDeliveredAsStatusAndMatchingPassageWithExactRanges() throws IOException {
        String filler = "Neutral paragraph about nothing in particular.\n\n".repeat(400);
        String text = "# Story 0001 — Courier ledger\n\n## Statut\n\nCLOS.\n\n## Contexte\n\n" + filler
                + "## Decision\n\nThe courier ledger reconcile parcel weights with a nightly job.\n\n## Suite\n\n" + filler;
        write(OLD, text);

        RepositoryEvidence evidence = delivered(pipeline(2).ask(QUESTION), "STORY_DOCUMENT").getFirst();

        assertThat(evidence.content().text()).hasSizeLessThanOrEqualTo(4000)
                .contains("## Statut\n\nCLOS.", "with a nightly job", "[… excerpt: lines omitted …]");
        assertRangesMatch(evidence, text);
    }

    @Test
    void rangesStayExactWhenExplicitFilesLeaveLittleRoom() throws IOException {
        String text = "# Story 0001\n\n## Status\n\nCLOSED.\n\n## Topic\n\nThe courier ledger reconcile parcel weights.\n\n"
                + "Neutral paragraph about nothing in particular.\n\n".repeat(400);
        write(OLD, text);
        List<String> files = new ArrayList<>();
        for (int number = 1; number <= 3; number++) {
            String file = "src/main/java/Ledger" + number + ".java";
            write(file, "class Ledger" + number + " {\n    void courierLedgerReconcileParcelWeights() {\n"
                    + "        call(\"value\");\n".repeat(140) + "    }\n}\n");
            files.add(file);
        }

        RepositoryContext context = pipeline(2).ask(QUESTION, null, files, List.of());

        assertThat(context.usedTokens()).isLessThanOrEqualTo(6_000);
        RepositoryEvidence story = delivered(context, "STORY_DOCUMENT").getFirst();
        assertThat(story.content().reason()).isEqualTo("CONTENT_REALLOCATED_FOR_PASSAGE_BUDGET");
        assertThat(story.content().text()).contains("CLOSED.");
        assertRangesMatch(story, text);
        assertThat(context.evidence().stream().filter(item -> files.contains(item.provenance().originatingFile()))
                .filter(item -> item.content() != null && item.content().text() != null)).isNotEmpty();
    }

    /** Every range is a piece of the file, in order, and the pieces rebuild the delivered text. */
    private static void assertRangesMatch(RepositoryEvidence evidence, String file) {
        String text = evidence.content().text();
        StringBuilder rebuilt = new StringBuilder();
        int cursor = 0;
        for (String range : evidence.extractionMetadata().get("deliveredCharacterRanges").split(",")) {
            int start = Integer.parseInt(range.substring(0, range.indexOf('-')));
            int end = Integer.parseInt(range.substring(range.indexOf('-') + 1));
            if (start > cursor) rebuilt.append(AdrExcerptBuilder.SEPARATOR);
            rebuilt.append(file, start, end);
            cursor = end;
        }
        assertThat(text).startsWith(rebuilt.toString());
        assertThat(AdrExcerptBuilder.SEPARATOR).startsWith(text.substring(rebuilt.length()));
    }

    @Test
    void aFailedStoryIndexKeepsAdrResultsAndReportsAnOmission() throws IOException {
        adr(1, "The courier ledger reconcile parcel weights.");
        Files.createSymbolicLink(Files.createDirectories(root.resolve("docs/stories/0040-link")).resolve("story.md"),
                root.resolve("docs/decisions/ADR-001.md"));

        RepositoryContext context = pipeline(2).ask(QUESTION);

        assertThat(context.warnings()).contains("STORY_LEXICAL_DISCOVERY_OMITTED:STORY_DOCUMENT_UNSAFE_PATH");
        assertThat(delivered(context, "STORY_DOCUMENT")).isEmpty();
        assertThat(paths(delivered(context, "ADR_DOCUMENT"))).contains("docs/decisions/ADR-001.md");
    }

    @Test
    void anUnreadableRegistryIsReportedAndNeverGuessed() {
        StoryDiscoveryPipeline pipeline = pipeline(2);
        when(pipeline.registry.findByProject_Id(pipeline.projectId)).thenThrow(new IllegalStateException("down"));

        RepositoryContext context = pipeline.ask(QUESTION);

        assertThat(context.warnings()).contains("STORY_REGISTRY_UNAVAILABLE");
        assertThat(delivered(context, "STORY_DOCUMENT").getFirst().extractionMetadata())
                .containsEntry("storyRegistryStatus", "UNAVAILABLE");
    }

    @Test
    void theTraceNamesOutcomesWithoutText() throws IOException {
        second("courier ledger reconcile parcel weights again");
        third("courier ledger reconcile parcel weights once more");
        StoryDiscoveryPipeline pipeline = pipeline(1);
        var result = pipeline.collect(QUESTION);

        var trace = result.storyDiscovery();
        assertThat(trace.eligible()).hasSize(3);
        assertThat(trace.admissions().values()).containsExactlyInAnyOrder(
                "ADMITTED", "CORPUS_SLOT_LIMIT", "CORPUS_SLOT_LIMIT");
        assertThat(trace.toString()).doesNotContain("reconcile");
        assertThat(result.adrDiscovery().excerpts()).isEmpty();
    }

    @Test
    void bothCorporaShareOneQuestionVector() {
        StoryDiscoveryPipeline pipeline = pipeline(2);
        pipeline.ask(null);
        verifyNoInteractions(pipeline.semantic);
        pipeline.ask(QUESTION);
        // Story 0313: one vector for the request, then one search per corpus.
        verify(pipeline.semantic, times(1)).questionVector(org.mockito.ArgumentMatchers.any());
        for (var corpus : com.hopeful117.devlogai.repositorycontext.DocumentCorpus.values()) {
            verify(pipeline.semantic, times(1)).discoverCandidates(org.mockito.ArgumentMatchers.eq(corpus),
                    org.mockito.ArgumentMatchers.any(), org.mockito.ArgumentMatchers.any());
        }
        org.mockito.Mockito.verifyNoMoreInteractions(pipeline.semantic);
    }

    private StoryDiscoveryPipeline pipeline(int maxDiscovered) {
        return new StoryDiscoveryPipeline(root, maxDiscovered).registered(registered);
    }

    private void second(String body) throws IOException {
        write("docs/stories/0002-filler/story.md", "# Story 0002\n\n" + body + "\n");
    }

    private void third(String body) throws IOException {
        write("docs/stories/0003-filler/story.md", "# Story 0003\n\n" + body + "\n");
    }

    private void adr(int number, String body) throws IOException {
        write("docs/decisions/ADR-%03d.md".formatted(number), "# ADR-%03d\n\n## Status\n\nACCEPTED\n\n%s\n".formatted(number, body));
    }

    private void write(String relative, String text) throws IOException {
        Path path = root.resolve(relative);
        Files.createDirectories(path.getParent());
        Files.writeString(path, text);
    }
}
