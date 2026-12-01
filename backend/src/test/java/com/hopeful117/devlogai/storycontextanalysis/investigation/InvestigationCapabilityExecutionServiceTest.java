package com.hopeful117.devlogai.storycontextanalysis.investigation;

import com.hopeful117.devlogai.evidence.resolution.DocumentResolutionPayload;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionFacade;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionException;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionFailureCode;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionResult;
import com.hopeful117.devlogai.projectcontext.ProjectContextProvider;
import com.hopeful117.devlogai.projectcontext.ProjectContextSnapshot;
import com.hopeful117.devlogai.projectcontext.RepositoryContextAdapter;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.time.Instant;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class InvestigationCapabilityExecutionServiceTest {
    private static final UUID PROJECT_ID = UUID.randomUUID();
    private static final UUID STORY_ID = UUID.randomUUID();
    private static final String REVISION = "revision-1";
    private static final InvestigationScope SCOPE =
            new InvestigationScope("devlog", REVISION, List.of("backend", "docs"));
    private static final InvestigationBudget BUDGET =
            new InvestigationBudget(4, 3, 10, 100_000, 10_000, 60_000, 4_000);

    @Mock ProjectContextProvider projectContextProvider;
    @Mock RepositoryContextAdapter repositoryContextAdapter;
    @Mock EvidenceResolutionFacade evidenceResolutionFacade;
    @Mock EvidenceResolutionResult evidenceResolutionResult;
    @Mock ProjectContextSnapshot snapshot;

    private InvestigationCapabilityExecutionService service;

    @BeforeEach
    void setUp() {
        service = new InvestigationCapabilityExecutionService(
                projectContextProvider, repositoryContextAdapter, evidenceResolutionFacade);
    }

    @Test
    void searchReturnsBoundedCanonicalMetadata() {
        var action = search("action-1", 2);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), any(), eq(STORY_ID), eq(action.query()), eq(REVISION)))
                .thenReturn(context(evidence("backend/Main.java", REVISION, "match")));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.RESULTS);
        assertThat(result.evidence()).singleElement().satisfies(value -> {
            assertThat(value.path()).isEqualTo("backend/Main.java");
            assertThat(value.revision()).isEqualTo(REVISION);
            assertThat(value.content()).isNull();
            assertThat(value.citable()).isTrue();
        });
    }

    @Test
    void readReturnsOnlyRequestedLineRange() {
        var action = new ReadEvidenceRangeRequest("action-2", "devlog", REVISION,
                "inspect source", "backend/Main.java", 2, 3, 1, 10_000, 2_000);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of(action.path())), eq(STORY_ID), eq((String) null), eq(REVISION)))
                .thenReturn(context(evidence("backend/Main.java", REVISION, "one\ntwo\nthree\nfour")));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.evidence()).singleElement().satisfies(value -> {
            assertThat(value.content()).isEqualTo("two\nthree");
            assertThat(value.startLine()).isEqualTo(2);
            assertThat(value.endLine()).isEqualTo(3);
        });
    }

    @Test
    void readRangeRecoversLinesDiscardedByDocumentEnrichmentAtPinnedRevision() {
        var action = new ReadEvidenceRangeRequest("action-truncated-range", "devlog", REVISION,
                "inspect later source lines", "backend/Main.java", 200, 200,
                1, 10_000, 2_000);
        String completeFile = java.util.stream.IntStream.rangeClosed(1, 500)
                .mapToObj(line -> "L" + line + "-" + "x".repeat(24))
                .collect(java.util.stream.Collectors.joining("\n"));
        String enrichedPrefix = completeFile.substring(0, 4_000);
        UUID sourceId = UUID.randomUUID();
        var truncated = evidence("backend/Main.java", REVISION, enrichedPrefix, sourceId)
                .withContent(new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.TRUNCATED,
                        enrichedPrefix, "CONTENT_TRUNCATED", null, null, REVISION));
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of(action.path())), eq(STORY_ID), eq((String) null), eq(REVISION)))
                .thenReturn(contextWithRevisionScope(sourceId, truncated));
        when(evidenceResolutionFacade.resolve(any())).thenReturn(evidenceResolutionResult);
        when(evidenceResolutionResult.payload())
                .thenReturn(new DocumentResolutionPayload(action.path(), REVISION, completeFile));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.RESULTS);
        assertThat(result.evidence()).singleElement().satisfies(value -> {
            assertThat(value.content()).isEqualTo("L200-" + "x".repeat(24));
            assertThat(value.startLine()).isEqualTo(200);
            assertThat(value.endLine()).isEqualTo(200);
        });
        verify(evidenceResolutionFacade).resolve(any());
    }

    @Test
    void testFileRangeUsesThePinnedDocumentResolver() {
        var action = new ReadEvidenceRangeRequest("action-test-range", "devlog", REVISION,
                "inspect test", "backend/ExampleTest.java", 3, 4, 1, 10_000, 2_000);
        UUID sourceId = UUID.randomUUID();
        RepositoryEvidence testFile = new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE,
                "TEST_FILE", "file:" + action.path(), "test summary", Instant.EPOCH,
                EvidenceScore.unscored(), List.of(),
                new RepositoryEvidence.EvidenceProvenance(
                        "GIT", sourceId.toString(), action.path(), action.path()),
                Map.of("resolvedRevision", REVISION, "sourceId", sourceId.toString()), 1, List.of(),
                new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.TRUNCATED,
                        "prefix", "CONTENT_TRUNCATED", null, null, REVISION));
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(contextWithRevisionScope(sourceId, testFile));
        when(evidenceResolutionFacade.resolve(any())).thenReturn(evidenceResolutionResult);
        when(evidenceResolutionResult.payload())
                .thenReturn(new DocumentResolutionPayload(action.path(), REVISION, "one\ntwo\nthree\nfour"));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.evidence()).singleElement().satisfies(value -> {
            assertThat(value.kind()).isEqualTo("TEST_FILE");
            assertThat(value.content()).isEqualTo("three\nfour");
            assertThat(value.startLine()).isEqualTo(3);
            assertThat(value.endLine()).isEqualTo(4);
        });
        org.mockito.ArgumentCaptor<com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionRequest> request =
                org.mockito.ArgumentCaptor.forClass(com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionRequest.class);
        verify(evidenceResolutionFacade).resolve(request.capture());
        assertThat(request.getValue().reference())
                .isEqualTo("document:" + sourceId + ":" + action.path() + "@" + REVISION);
    }

    @Test
    void requestedRangePastEndOfPinnedFileIsUnavailableRatherThanEmptySuccess() {
        var action = new ReadEvidenceRangeRequest("action-eof", "devlog", REVISION,
                "inspect absent lines", "backend/Main.java", 9, 10, 1, 10_000, 2_000);
        UUID sourceId = UUID.randomUUID();
        var truncated = evidence(action.path(), REVISION, "prefix", sourceId).withContent(
                new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.TRUNCATED,
                        "prefix", "CONTENT_TRUNCATED", null, null, REVISION));
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(contextWithRevisionScope(sourceId, truncated));
        when(evidenceResolutionFacade.resolve(any())).thenReturn(evidenceResolutionResult);
        when(evidenceResolutionResult.payload())
                .thenReturn(new DocumentResolutionPayload(action.path(), REVISION, "one\ntwo"));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.UNAVAILABLE);
        assertThat(result.evidence()).isEmpty();
    }

    @Test
    void partialEndOfFileRangeReportsOnlyTheLinesActuallyReturned() {
        var action = new ReadEvidenceRangeRequest("action-partial-eof", "devlog", REVISION,
                "inspect final lines", "backend/Main.java", 2, 5, 1, 10_000, 2_000);
        UUID sourceId = UUID.randomUUID();
        var truncated = evidence(action.path(), REVISION, "prefix", sourceId).withContent(
                new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.TRUNCATED,
                        "prefix", "CONTENT_TRUNCATED", null, null, REVISION));
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(contextWithRevisionScope(sourceId, truncated));
        when(evidenceResolutionFacade.resolve(any())).thenReturn(evidenceResolutionResult);
        when(evidenceResolutionResult.payload())
                .thenReturn(new DocumentResolutionPayload(action.path(), REVISION, "one\n\ntail"));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.evidence()).singleElement().satisfies(value -> {
            assertThat(value.content()).isEqualTo("\ntail");
            assertThat(value.startLine()).isEqualTo(2);
            assertThat(value.endLine()).isEqualTo(3);
        });
    }

    @Test
    void emptyFileHasNoReadableLineRange() {
        var action = new ReadEvidenceRangeRequest("action-empty-file", "devlog", REVISION,
                "inspect empty file", "backend/Empty.java", 1, 1, 1, 10_000, 2_000);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(context(evidence(action.path(), REVISION, "")));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.UNAVAILABLE);
        assertThat(result.evidence()).isEmpty();
        verifyNoInteractions(evidenceResolutionFacade);
    }

    @Test
    void pinnedResolverRevisionMismatchFailsClosed() {
        var action = new ReadEvidenceRangeRequest("action-revision-mismatch", "devlog", REVISION,
                "inspect source", "backend/Main.java", 2, 2, 1, 10_000, 2_000);
        UUID sourceId = UUID.randomUUID();
        var truncated = evidence(action.path(), REVISION, "prefix", sourceId).withContent(
                new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.TRUNCATED,
                        "prefix", "CONTENT_TRUNCATED", null, null, REVISION));
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(contextWithRevisionScope(sourceId, truncated));
        when(evidenceResolutionFacade.resolve(any())).thenReturn(evidenceResolutionResult);
        when(evidenceResolutionResult.payload())
                .thenReturn(new DocumentResolutionPayload(action.path(), "revision-2", "one\ntwo"));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.UNAVAILABLE);
        assertThat(result.evidence()).isEmpty();
    }

    @Test
    void mismatchedEvidenceSourceIsRejectedBeforePinnedDocumentRead() {
        var action = new ReadEvidenceRangeRequest("action-source-mismatch", "devlog", REVISION,
                "inspect source", "backend/Main.java", 2, 2, 1, 10_000, 2_000);
        UUID authorizedSourceId = UUID.randomUUID();
        UUID evidenceSourceId = UUID.randomUUID();
        var truncated = evidence(action.path(), REVISION, "prefix", evidenceSourceId).withContent(
                new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.TRUNCATED,
                        "prefix", "CONTENT_TRUNCATED", null, null, REVISION));
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(contextWithRevisionScope(authorizedSourceId, truncated));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.UNAVAILABLE);
        assertThat(result.evidence()).isEmpty();
        verifyNoInteractions(evidenceResolutionFacade);
    }

    @Test
    void readResolvesAuthorizedStoryDocumentWhenContextEvidenceHasNoContent() {
        var action = new ReadEvidenceRangeRequest("action-story", "devlog", REVISION,
                "inspect Story", "docs/stories/0230/story.md", 2, 3, 1, 10_000, 2_000);
        var sourceId = UUID.randomUUID();
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of(action.path())), eq(STORY_ID), eq((String) null), eq(REVISION)))
                .thenReturn(contextWithRevisionScope(sourceId, storyEvidence(action.path())));
        when(evidenceResolutionFacade.resolve(any())).thenReturn(evidenceResolutionResult);
        when(evidenceResolutionResult.payload())
                .thenReturn(new DocumentResolutionPayload(
                        action.path(), REVISION, "one\ntwo\nthree\nfour"));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.RESULTS);
        assertThat(result.evidence()).singleElement().satisfies(value -> {
            assertThat(value.reference()).isEqualTo("story:" + STORY_ID);
            assertThat(value.content()).isEqualTo("two\nthree");
            assertThat(value.citable()).isTrue();
        });
    }

    @Test
    void searchResolvesAuthorizedStoryRevisionWithoutMaterializingContent() {
        var action = new SearchEvidenceRequest("action-story-search", "devlog", REVISION,
                "find Story", "Core", "docs", 2, 10_000, 2_000);
        var sourceId = UUID.randomUUID();
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of("docs")), eq(STORY_ID), eq(action.query()), eq(REVISION)))
                .thenReturn(contextWithRevisionScope(sourceId, storyEvidence("docs/q1.md")));
        when(evidenceResolutionFacade.resolve(any())).thenReturn(evidenceResolutionResult);
        when(evidenceResolutionResult.payload())
                .thenReturn(new DocumentResolutionPayload("docs/q1.md", REVISION, "unbounded content"));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.RESULTS);
        assertThat(result.evidence()).singleElement().satisfies(value -> {
            assertThat(value.reference()).isEqualTo("story:" + STORY_ID);
            assertThat(value.revision()).isEqualTo(REVISION);
            assertThat(value.content()).isNull();
            assertThat(value.citable()).isTrue();
        });
        verify(evidenceResolutionFacade).resolve(any());
    }

    @Test
    void missingStoryRevisionScopeIsExplicitlyUnavailable() {
        var action = new ReadEvidenceRangeRequest("action-story-no-scope", "devlog", REVISION,
                "inspect Story", "docs/stories/0230/story.md", 1, 2, 1, 10_000, 2_000);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of(action.path())), eq(STORY_ID), eq((String) null), eq(REVISION)))
                .thenReturn(context(storyEvidence(action.path())));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.UNAVAILABLE);
        assertThat(result.rejectionCode()).isEqualTo("EVIDENCE_UNAVAILABLE");
        verifyNoInteractions(evidenceResolutionFacade);
    }

    @Test
    void evidenceWithoutResolvedRevisionIsExplicitlyUnavailable() {
        var action = new ReadEvidenceRangeRequest("action-no-revision", "devlog", REVISION,
                "inspect source", "backend/Main.java", 1, 2, 1, 10_000, 2_000);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of(action.path())), eq(STORY_ID), eq((String) null), eq(REVISION)))
                .thenReturn(contextWithRevisionScope(UUID.randomUUID(),
                        evidenceWithoutRevision(action.path())));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.UNAVAILABLE);
        assertThat(result.rejectionCode()).isEqualTo("EVIDENCE_UNAVAILABLE");
    }

    @Test
    void unavailableStoryDocumentRemainsExplicitlyUnavailable() {
        var action = new ReadEvidenceRangeRequest("action-story-missing", "devlog", REVISION,
                "inspect Story", "docs/stories/0230/story.md", 1, 2, 1, 10_000, 2_000);
        var sourceId = UUID.randomUUID();
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of(action.path())), eq(STORY_ID), eq((String) null), eq(REVISION)))
                .thenReturn(contextWithRevisionScope(sourceId, storyEvidence(action.path())));
        when(evidenceResolutionFacade.resolve(any())).thenThrow(new EvidenceResolutionException(
                EvidenceResolutionFailureCode.EVIDENCE_NO_LONGER_RESOLVABLE,
                "document:" + sourceId + ":" + action.path() + "@" + REVISION,
                sourceId, "unavailable"));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.UNAVAILABLE);
        assertThat(result.rejectionCode()).isEqualTo("EVIDENCE_UNAVAILABLE");
        assertThat(result.evidence()).isEmpty();
    }

    @Test
    void rejectsRevisionMismatchBeforeRepositoryAccess() {
        var action = search("action-3", 1);
        var result = service.execute(PROJECT_ID, STORY_ID, action,
                new InvestigationScope("devlog", "revision-2", List.of("backend")), BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.REJECTED);
        assertThat(result.rejectionCode()).isEqualTo("REVISION_MISMATCH");
        verifyNoInteractions(projectContextProvider, repositoryContextAdapter);
    }

    @Test
    void rejectsOutOfScopeReadPathBeforeRepositoryAccess() {
        var action = new ReadEvidenceRangeRequest("action-out-of-scope-read", "devlog", REVISION,
                "inspect unauthorized file", "outside/Secret.java", 1, 1, 1, 10_000, 2_000);

        var result = service.execute(PROJECT_ID, STORY_ID, action,
                new InvestigationScope("devlog", REVISION, List.of("backend")), BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.REJECTED);
        assertThat(result.rejectionCode()).isEqualTo("PATH_OUT_OF_SCOPE");
        verifyNoInteractions(projectContextProvider, repositoryContextAdapter, evidenceResolutionFacade);
    }

    @Test
    void emptyResultsAreExplicitAndDoNotInventEvidence() {
        var action = search("action-4", 1);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(context());

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.EMPTY);
        assertThat(result.evidence()).isEmpty();
        assertThat(result.rejectionCode()).isEqualTo("NO_AUTHORIZED_EVIDENCE_MATCH");
        assertThat(result.rejectionMessage())
                .contains("authorized path and revision")
                .contains("candidates=")
                .contains("pathMatches=")
                .contains("revisionMatches=");
    }

    @Test
    void duplicateEvidenceIsDeduplicatedAndResultLimitIsApplied() {
        var action = search("action-5", 1);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        var item = evidence("backend/Main.java", REVISION, "match");
        when(repositoryContextAdapter.buildRepositoryContext(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(context(item, item, evidence("backend/Other.java", REVISION, "match")));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.evidence()).hasSize(1);
        verify(repositoryContextAdapter).buildRepositoryContext(any(), any(), any(), any(), any(), any(), any());
    }

    @Test
    void searchBoundsTheAggregateEvidencePayloadNotEachItemIndependently() {
        var action = new SearchEvidenceRequest("action-6", "devlog", REVISION,
                "find source", "match", "backend", 10, 10, 10);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(any(), any(), any(), any(), any(), any(), any()))
                .thenReturn(context(evidence("backend/One.java", REVISION, "match"),
                        evidence("backend/Two.java", REVISION, "match")));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        long bytes = result.evidence().stream()
                .mapToLong(value -> value.summary().getBytes(java.nio.charset.StandardCharsets.UTF_8).length
                        + (value.content() == null ? 0 : value.content().getBytes(java.nio.charset.StandardCharsets.UTF_8).length))
                .sum();
        assertThat(bytes).isLessThanOrEqualTo(10);
    }

    @Test
    void searchIsScopedToItsPathPrefix() {
        var action = search("action-scoped", 2);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of("backend")), eq(STORY_ID), eq(action.query()), eq(REVISION)))
                .thenReturn(context(evidence("backend/Main.java", REVISION, "match")));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.RESULTS);
    }

    @Test
    void searchWithoutPathPrefixIsScopedToAuthorizedPrefixes() {
        var action = new SearchEvidenceRequest("action-unprefixed", "devlog", REVISION, "find source",
                "match", null, 2, 10_000, 2_000);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of("backend", "docs")), eq(STORY_ID), eq(action.query()), eq(REVISION)))
                .thenReturn(context(evidence("docs/adr.md", REVISION, "match")));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.evidence()).singleElement()
                .satisfies(value -> assertThat(value.path()).isEqualTo("docs/adr.md"));
    }

    @Test
    void unrevisionedItemDoesNotHideRevisionedEvidenceForTheSamePath() {
        var action = new ReadEvidenceRangeRequest("action-mixed", "devlog", REVISION,
                "inspect source", "backend/Main.java", 1, 2, 1, 10_000, 2_000);
        when(projectContextProvider.build(PROJECT_ID)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(eq(PROJECT_ID), eq(action.purpose()),
                eq(snapshot), eq(List.of(action.path())), eq(STORY_ID), eq((String) null), eq(REVISION)))
                .thenReturn(context(
                        diffEvidenceWithoutRevision(action.path()),
                        evidence(action.path(), REVISION, "one\ntwo\nthree")));

        var result = service.execute(PROJECT_ID, STORY_ID, action, SCOPE, BUDGET,
                InvestigationUsage.empty(), Set.of());

        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.RESULTS);
        assertThat(result.evidence()).singleElement().satisfies(value -> {
            assertThat(value.revision()).isEqualTo(REVISION);
            assertThat(value.content()).isEqualTo("one\ntwo");
        });
    }

    private static RepositoryEvidence diffEvidenceWithoutRevision(String path) {
        return new RepositoryEvidence(RepositoryContextLayer.COMMIT_DIFF, "COMMIT_DIFF",
                "diff:" + path, "Diff", Instant.EPOCH, EvidenceScore.unscored(), List.of(),
                new RepositoryEvidence.EvidenceProvenance("GIT", "commit", path, "abc123:" + path),
                Map.of(), 1, List.of());
    }

    private static SearchEvidenceRequest search(String id, int resultLimit) {
        return new SearchEvidenceRequest(id, "devlog", REVISION, "find source", "match",
                "backend", resultLimit, 10_000, 2_000);
    }

    private static RepositoryContext context(RepositoryEvidence... evidence) {
        return new RepositoryContext("v1", null, List.of(), "v1", List.of(), List.of(evidence),
                Map.of(), com.hopeful117.devlogai.repositorycontext.RepositoryContextDiagnostics.empty(),
                new RepositoryContext.ContextBudget(10, 2_000, 10, 10_000),
                0, 0, 0, false, List.of(), List.of(), "digest");
    }

    private static RepositoryContext contextWithRevisionScope(
            UUID sourceId, RepositoryEvidence... evidence) {
        return new RepositoryContext("v1", null, List.of(), "v1", List.of(), List.of(evidence),
                Map.of(), com.hopeful117.devlogai.repositorycontext.RepositoryContextDiagnostics.empty(),
                new RepositoryContext.ContextBudget(10, 2_000, 10, 10_000),
                0, 0, 0, false, List.of(), List.of(), "digest", List.of(),
                new com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope(
                        PROJECT_ID, sourceId, REVISION, Path.of("/workspace"), "TEST"));
    }

    private static RepositoryEvidence evidence(String path, String revision, String text) {
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE, "SOURCE_FILE",
                "file:" + path, "summary", Instant.EPOCH,
                EvidenceScore.unscored(), List.of(),
                new RepositoryEvidence.EvidenceProvenance("GIT", "source", path, path),
                Map.of("resolvedRevision", revision), 1, List.of(),
                new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.COMPLETE,
                        text, null, null, null, revision));
    }

    private static RepositoryEvidence evidence(String path, String revision, String text, UUID sourceId) {
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE, "SOURCE_FILE",
                "file:" + path, "summary", Instant.EPOCH, EvidenceScore.unscored(), List.of(),
                new RepositoryEvidence.EvidenceProvenance("GIT", sourceId.toString(), path, path),
                Map.of("resolvedRevision", revision, "sourceId", sourceId.toString()), 1, List.of(),
                new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.COMPLETE,
                        text, null, null, null, revision));
    }

    private static RepositoryEvidence storyEvidence(String path) {
        return new RepositoryEvidence(RepositoryContextLayer.ROADMAP, "ENGINEERING_STORY",
                "story:" + STORY_ID, "Story 0230", Instant.EPOCH,
                EvidenceScore.unscored(), List.of(),
                new RepositoryEvidence.EvidenceProvenance(
                        "ENGINEERING_STORY", path, path, STORY_ID.toString()),
                Map.of(), 1, List.of());
    }

    private static RepositoryEvidence evidenceWithoutRevision(String path) {
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE, "SOURCE_FILE",
                "file:" + path, "Source", Instant.EPOCH, EvidenceScore.unscored(), List.of(),
                new RepositoryEvidence.EvidenceProvenance("GIT", "source", path, path),
                Map.of(), 1, List.of(),
                new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.COMPLETE,
                        "one\ntwo", null, null, null, null));
    }
}
