package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunkPlanner;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunkRepository;
import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingBudgetProperties;
import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingPlanService;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.retrieval.service.DocumentGitObjectReader;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceProperties;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;

import java.lang.reflect.Field;
import java.time.Duration;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyCollection;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Story 0269 AC11: owner-only, admin-gated dry run that queues nothing and calls no provider. */
class AdrIndexingPlanControllerWebMvcTest extends ControllerWebMvcTestSupport {

    private static final UUID PROJECT_ID = UUID.randomUUID();
    private static final UUID SOURCE_ID = UUID.randomUUID();
    private static final String REVISION = "a".repeat(40);
    private static final AuthenticatedPrincipal OWNER = new AuthenticatedPrincipal("owner-1", PrincipalKind.HUMAN, "test");
    private static final AuthenticatedPrincipal READER = new AuthenticatedPrincipal("reader-1", PrincipalKind.HUMAN, "test");

    private final AuthenticatedPrincipalResolver principalResolver = mock(AuthenticatedPrincipalResolver.class);
    private final CoreProjectAuthorizationService authorization = mock(CoreProjectAuthorizationService.class);
    private final SourceRepository sources = mock(SourceRepository.class);
    private final ProjectFreshnessService freshness = mock(ProjectFreshnessService.class);
    private final CorpusIndexingRunService runs = mock(CorpusIndexingRunService.class);
    private final DocumentGitObjectReader gitReader = mock(DocumentGitObjectReader.class);
    private final RepositoryDocumentInventory inventory = mock(RepositoryDocumentInventory.class);
    private final DocumentChunkRepository chunkRepository = mock(DocumentChunkRepository.class);
    private MockMvc mvc;

    private MockMvc mvc(boolean adminTrigger) {
        var admin = new AdrIndexingAdminService(authorization, sources, freshness, runs,
                new AdrIndexingTriggerProperties(true, adminTrigger), gitReader);
        var service = new AdrIndexingPlanService(admin, inventory,
                new DocumentChunkPlanner(chunkRepository, new AdrIndexingBudgetProperties(32, 400, 400)),
                new VectorSpaceIdentityResolver(new VectorSpaceProperties("legacy", "m", "default-v1")));
        return mockMvc(new AdrIndexingPlanController(principalResolver, service));
    }

    @BeforeEach
    void setUp() {
        mvc = mvc(true);
        when(sources.findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID)).thenReturn(Optional.of(
                Source.builder().id(SOURCE_ID).type(SourceType.GIT_REPOSITORY).active(true).build()));
        when(freshness.latest(PROJECT_ID, SOURCE_ID)).thenReturn(Optional.of(new ProjectFreshnessResponse(
                ProjectFreshnessResponse.PROJECTION_VERSION, UUID.randomUUID(), PROJECT_ID,
                new ProjectFreshnessResponse.Source(SOURCE_ID, "repo", "main", "main", "head", REVISION),
                null, null, null, null, null)));
        var commit = new DocumentGitObjectReader.Commit(SOURCE_ID, java.nio.file.Path.of("/tmp/test-repo"), REVISION);
        when(gitReader.resolve(SOURCE_ID, REVISION, Duration.ofSeconds(5))).thenReturn(commit);
        String path = "docs/decisions/ADR-001.md";
        UUID adr = RepositoryDocumentInventory.canonicalSourceId(PROJECT_ID, SOURCE_ID, path);
        var chunks = AdrMarkdownChunker.chunk("001", "# One\n\n## A\n\n" + "a".repeat(4000) + "\n\n## B\n\n" + "b".repeat(4000));
        when(inventory.inventory(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION)).thenReturn(new RepositoryDocumentInventory.Inventory(
                commit, List.of(new RepositoryDocumentInventory.DocumentFile(path, "001", "c".repeat(64), adr)),
                "d".repeat(64), 8000, Map.of(adr, chunks)));
        when(chunkRepository.reusableHashes(any(), any(), any(), any(), any(), anyCollection()))
                .thenReturn(Set.of(chunks.getFirst().chunkHash()));
    }

    private String path() {
        return "/api/v1/projects/" + PROJECT_ID + "/sources/" + SOURCE_ID + "/retrieval/adr/plan";
    }

    @Test
    void ownerReceivesPlanWithoutAnySchedulingOrWrite() throws Exception {
        when(principalResolver.resolve(any())).thenReturn(Optional.of(OWNER));
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(true);

        mvc.perform(get(path()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.revision").value(REVISION))
                .andExpect(jsonPath("$.chunkerVersion").value("adr-markdown-v1"))
                .andExpect(jsonPath("$.documents").value(1))
                .andExpect(jsonPath("$.totalChunks").value(2))
                .andExpect(jsonPath("$.reusableChunks").value(1))
                .andExpect(jsonPath("$.providerCalls").value(1))
                .andExpect(jsonPath("$.vectorSpaceConfigured").value(true))
                .andExpect(jsonPath("$.budgetVerdict").value("WITHIN_BUDGET"));

        verifyNoInteractions(runs);
        verify(chunkRepository, never()).insert(any(), any(), any(), any(), any(), any(), any(), any(), any());
    }

    @Test
    void unauthenticatedAndNonOwnerRequestsAreRejectedBeforeInventory() throws Exception {
        when(principalResolver.resolve(any())).thenReturn(Optional.empty());
        mvc.perform(get(path())).andExpect(status().isUnauthorized());

        when(principalResolver.resolve(any())).thenReturn(Optional.of(READER));
        when(authorization.isProjectOwner(READER, PROJECT_ID)).thenReturn(false);
        mvc.perform(get(path())).andExpect(status().isNotFound());

        verifyNoInteractions(inventory);
    }

    @Test
    void disabledAdminTriggerRejectsDryRun() throws Exception {
        mvc = mvc(false);
        when(principalResolver.resolve(any())).thenReturn(Optional.of(OWNER));
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(true);

        mvc.perform(get(path())).andExpect(status().isConflict());
        verifyNoInteractions(inventory);
    }

    @Test
    void planServiceHasNoEmbeddingClientDependency() {
        assertThat(Arrays.stream(AdrIndexingPlanService.class.getDeclaredFields()).map(Field::getType))
                .noneMatch(type -> type.getName().contains("EmbeddingClient")
                        || type.getName().contains("Queue"));
    }
}
