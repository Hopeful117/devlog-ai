package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class AdrRepositoryDocumentInventoryTest {

    @TempDir
    Path root;

    @Test
    void inventoryUsesOnlyTheResolvedPinnedRepositoryRevision() throws Exception {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        String revision = "a".repeat(40);
        Path adr = root.resolve("docs/decisions/ADR-123.md");
        Files.createDirectories(adr.getParent());
        Files.writeString(adr, "# ADR-123\nPinned body");

        Source source = Source.builder().id(sourceId).type(SourceType.GIT_REPOSITORY).build();
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        SynchronizedWorkspace workspace = new SynchronizedWorkspace(sourceId, root, revision);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, revision)).thenReturn(workspace);

        AdrRepositoryDocumentInventory inventory = new AdrRepositoryDocumentInventory(
                sources, workspaces, new SecureRepositoryContentReader(new CollectorLimits()));

        var result = inventory.inventory(projectId, sourceId, revision);

        assertThat(result.workspace().resolvedRevision()).isEqualTo(revision);
        assertThat(result.documents()).hasSize(1);
        assertThat(result.documents().getFirst().path()).isEqualTo("docs/decisions/ADR-123.md");
        assertThat(result.documents().getFirst().contentHash()).hasSize(64);
    }

    @Test
    void rejectsCheckoutThatDoesNotResolveToTheRequestedRevision() throws Exception {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        String requestedRevision = "a".repeat(40);
        Source source = Source.builder().id(sourceId).type(SourceType.GIT_REPOSITORY).build();
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, requestedRevision)).thenReturn(
                new SynchronizedWorkspace(sourceId, root, "b".repeat(40)));

        AdrRepositoryDocumentInventory inventory = new AdrRepositoryDocumentInventory(
                sources, workspaces, new SecureRepositoryContentReader(new CollectorLimits()));

        assertThatThrownBy(() -> inventory.inventory(projectId, sourceId, requestedRevision))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("revision mismatch");
    }

    @Test
    void rejectsDocumentChangedAfterItsPinnedInventoryWasCreated() throws Exception {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        String revision = "c".repeat(40);
        Path adr = root.resolve("docs/decisions/ADR-007.md");
        Files.createDirectories(adr.getParent());
        Files.writeString(adr, "original content");

        Source source = Source.builder().id(sourceId).type(SourceType.GIT_REPOSITORY).build();
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, revision)).thenReturn(
                new SynchronizedWorkspace(sourceId, root, revision));
        AdrRepositoryDocumentInventory inventory = new AdrRepositoryDocumentInventory(
                sources, workspaces, new SecureRepositoryContentReader(new CollectorLimits()));
        var file = inventory.inventory(projectId, sourceId, revision).documents().getFirst();

        Files.writeString(adr, "changed content");

        assertThatThrownBy(() -> inventory.readDocument(projectId, sourceId, revision, file))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("changed");
    }
}
