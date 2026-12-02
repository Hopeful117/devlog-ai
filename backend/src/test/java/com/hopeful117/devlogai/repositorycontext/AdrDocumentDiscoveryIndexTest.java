package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.spy;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;

class AdrDocumentDiscoveryIndexTest {
    @TempDir
    Path tempDir;

    @Test
    void discoversFromDocumentBodyAndReusesWarmRevisionIndex() throws Exception {
        Path workspacePath = tempDir.resolve("revision-a");
        writeAdr(workspacePath, "ADR-001.md",
                "# Proposal governance\n\nUnvalidated proposal output must not be promoted "
                        + "to trusted knowledge without human acceptance.");
        writeAdr(workspacePath, "ADR-002.md",
                "# Database schema\n\nThe persistence schema stores project authorization "
                        + "and index metadata.");

        SecureRepositoryContentReader reader = spy(new SecureRepositoryContentReader(new CollectorLimits()));
        AdrDocumentDiscoveryIndex index = new AdrDocumentDiscoveryIndex(reader);
        SynchronizedWorkspace workspace = workspace(workspacePath, "revision-a");

        AdrDocumentDiscoveryIndex.SearchResult proposal =
                index.search(scope(workspace, "revision-a"), workspace,
                        "How are unvalidated proposals prevented from becoming trusted knowledge?");
        AdrDocumentDiscoveryIndex.SearchResult database =
                index.search(scope(workspace, "revision-a"), workspace,
                        "Where is project authorization stored in the database schema?");

        assertTrue(proposal.complete());
        assertTrue(proposal.indexBuilt());
        assertEquals("docs/decisions/ADR-001.md", proposal.hits().getFirst().path());
        assertTrue(database.complete());
        assertFalse(database.indexBuilt());
        assertEquals("docs/decisions/ADR-002.md", database.hits().getFirst().path());
        assertNotEquals(proposal.hits().getFirst().path(), database.hits().getFirst().path());
        verify(reader, times(2)).readComplete(org.mockito.ArgumentMatchers.eq(workspace),
                org.mockito.ArgumentMatchers.anyString(), org.mockito.ArgumentMatchers.anyInt());
    }

    @Test
    void separatesIndexEntriesAcrossPinnedRevisions() throws Exception {
        Path firstPath = tempDir.resolve("first");
        Path secondPath = tempDir.resolve("second");
        writeAdr(firstPath, "ADR-010.md", "# Payment authorization\n\nToken delegation rules.");
        writeAdr(secondPath, "ADR-010.md", "# Database authorization\n\nSchema ownership rules.");
        SynchronizedWorkspace first = workspace(firstPath, "revision-one");
        SynchronizedWorkspace second = workspace(secondPath, "revision-two");
        AdrDocumentDiscoveryIndex index =
                new AdrDocumentDiscoveryIndex(new SecureRepositoryContentReader(new CollectorLimits()));

        var firstResult = index.search(scope(first, "revision-one"), first, "token delegation");
        var secondResult = index.search(scope(second, "revision-two"), second, "schema ownership");

        assertEquals("docs/decisions/ADR-010.md", firstResult.hits().getFirst().path());
        assertEquals("docs/decisions/ADR-010.md", secondResult.hits().getFirst().path());
        assertTrue(firstResult.indexBuilt());
        assertTrue(secondResult.indexBuilt());
    }

    @Test
    void omitsRatherThanPublishingAnIndexWhenInventoryExceedsBound() throws Exception {
        Path workspacePath = tempDir.resolve("large");
        Path decisions = workspacePath.resolve("docs/decisions");
        Files.createDirectories(decisions);
        for (int number = 1; number <= 513; number++) {
            Files.createFile(decisions.resolve("ADR-%03d.md".formatted(number)));
        }
        SynchronizedWorkspace workspace = workspace(workspacePath, "revision-large");
        AdrDocumentDiscoveryIndex index =
                new AdrDocumentDiscoveryIndex(new SecureRepositoryContentReader(new CollectorLimits()));

        var result = index.search(scope(workspace, "revision-large"), workspace, "architecture decision");

        assertFalse(result.complete());
        assertEquals("ADR_DOCUMENT_COUNT_LIMIT", result.omissionReason());
        assertTrue(result.hits().isEmpty());
    }

    @Test
    void rejectsAdrSymlinksInsteadOfIndexingExternalContent() throws Exception {
        Path workspacePath = tempDir.resolve("symlinked");
        Path decisions = workspacePath.resolve("docs/decisions");
        Files.createDirectories(decisions);
        Path externalAdr = tempDir.resolve("outside-adr.md");
        Files.writeString(externalAdr, "# External\n\nSecret authorization rules.");
        Files.createSymbolicLink(decisions.resolve("ADR-099.md"), externalAdr);
        SynchronizedWorkspace workspace = workspace(workspacePath, "revision-symlink");
        AdrDocumentDiscoveryIndex index =
                new AdrDocumentDiscoveryIndex(new SecureRepositoryContentReader(new CollectorLimits()));

        var result = index.search(scope(workspace, "revision-symlink"),
                workspace, "secret authorization rules");

        assertFalse(result.complete());
        assertEquals("ADR_DOCUMENT_UNSAFE_PATH", result.omissionReason());
        assertTrue(result.hits().isEmpty());
    }

    @Test
    void reportsDistinctMatchedQuestionTermsPerHitWithoutChangingTheOrder() throws Exception {  // Story 0275 D1
        Path path = tempDir.resolve("coverage");
        writeAdr(path, "ADR-001.md", "# Token rotation\n\nToken delegation and rotation of the token.");
        writeAdr(path, "ADR-002.md", "# Schema\n\nRotation of database schemas.");
        SynchronizedWorkspace workspace = workspace(path, "revision-coverage");
        AdrDocumentDiscoveryIndex index =
                new AdrDocumentDiscoveryIndex(new SecureRepositoryContentReader(new CollectorLimits()));

        var result = index.search(scope(workspace, "revision-coverage"), workspace,
                "How is the token delegation rotation done?");

        assertEquals(4, result.questionTerms());  // token, delegation, rotation, done
        assertEquals("docs/decisions/ADR-001.md", result.hits().get(0).path());
        assertEquals(3, result.hits().get(0).matchedTerms());
        assertEquals("docs/decisions/ADR-002.md", result.hits().get(1).path());
        assertEquals(1, result.hits().get(1).matchedTerms());
    }

    private void writeAdr(Path workspace, String fileName, String body) throws Exception {
        Path decisions = workspace.resolve("docs/decisions");
        Files.createDirectories(decisions);
        Files.writeString(decisions.resolve(fileName), body);
    }

    private SynchronizedWorkspace workspace(Path path, String revision) throws Exception {
        Files.createDirectories(path);
        return new SynchronizedWorkspace(SOURCE_ID, path, revision);
    }

    private RepositoryRevisionScope scope(SynchronizedWorkspace workspace, String revision) {
        return new RepositoryRevisionScope(
                PROJECT_ID, workspace.sourceId(), revision, workspace.path(),
                RepositoryRevisionScope.SOURCE_REQUESTED);
    }

    private static final UUID PROJECT_ID = UUID.randomUUID();
    private static final UUID SOURCE_ID = UUID.randomUUID();
}
