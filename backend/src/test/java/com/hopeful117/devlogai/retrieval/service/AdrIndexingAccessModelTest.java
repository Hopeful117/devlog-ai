package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.ProjectMembershipRepository;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.web.server.ResponseStatusException;

import java.time.Duration;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * Story 0270 A3b-D4: ADR activation access against the REAL authorization model
 * (configured MCP agent, owner and reader memberships) — the gap the mocked A3 tests missed.
 */
class AdrIndexingAccessModelTest {

    private static final String AGENT_ID = "opencode-agent";
    private static final String REVISION = "c".repeat(40);
    private static final UUID GENERATION = UUID.randomUUID();

    private final ProjectRepository projects = mock(ProjectRepository.class);
    private final ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
    private final SourceRepository sources = mock(SourceRepository.class);
    private final ProjectFreshnessService freshness = mock(ProjectFreshnessService.class);
    private final CorpusIndexingRunService runs = mock(CorpusIndexingRunService.class);
    private final DocumentGitObjectReader gitReader = mock(DocumentGitObjectReader.class);

    private final Project devlog = project("devlog-ai");
    private final Project other = project("private-project");
    private final UUID devlogSource = UUID.randomUUID();
    private final UUID otherSource = UUID.randomUUID();

    private static final AuthenticatedPrincipal OWNER = new AuthenticatedPrincipal("owner-1", PrincipalKind.HUMAN, "kc");
    private static final AuthenticatedPrincipal READER = new AuthenticatedPrincipal("reader-1", PrincipalKind.HUMAN, "kc");
    private static final AuthenticatedPrincipal STRANGER = new AuthenticatedPrincipal("stranger", PrincipalKind.HUMAN, "kc");
    private static final AuthenticatedPrincipal AGENT = new AuthenticatedPrincipal(AGENT_ID, PrincipalKind.AI_AGENT, "kc");
    private static final AuthenticatedPrincipal UNKNOWN_AGENT =
            new AuthenticatedPrincipal("rogue-agent", PrincipalKind.AI_AGENT, "kc");

    private static Project project(String slug) {
        return Project.builder().id(UUID.randomUUID()).name(slug).slug(slug).status(ProjectStatus.ACTIVE).build();
    }

    private AdrIndexingAdminService service(boolean adminTrigger) {
        var authorization = new CoreProjectAuthorizationService(projects, memberships, AGENT_ID, "devlog-ai");
        return new AdrIndexingAdminService(authorization, sources, freshness, runs,
                new AdrIndexingTriggerProperties(true, adminTrigger), gitReader);
    }

    private void source(Project project, UUID sourceId) {
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, project.getId())).thenReturn(Optional.of(
                Source.builder().id(sourceId).type(SourceType.GIT_REPOSITORY).active(true).build()));
        when(freshness.latest(project.getId(), sourceId)).thenReturn(Optional.of(new ProjectFreshnessResponse(
                ProjectFreshnessResponse.PROJECTION_VERSION, UUID.randomUUID(), project.getId(),
                new ProjectFreshnessResponse.Source(sourceId, "repo", "main", "main", "head", REVISION),
                null, null, null, null, null)));
        when(gitReader.resolve(sourceId, REVISION, Duration.ofSeconds(5))).thenReturn(
                new DocumentGitObjectReader.Commit(sourceId, java.nio.file.Path.of("/tmp/repo"), REVISION));
        when(runs.schedule(DocumentCorpus.ADR, project.getId(), sourceId, REVISION, true)).thenReturn(GENERATION);
    }

    @BeforeEach
    void setUp() {
        for (Project project : List.of(devlog, other)) {
            when(projects.findById(project.getId())).thenReturn(Optional.of(project));
            when(projects.existsById(project.getId())).thenReturn(true);
        }
        when(memberships.existsByPrincipalIdAndProjectIdAndRole("owner-1", devlog.getId(), ProjectRole.PROJECT_OWNER))
                .thenReturn(true);
        when(memberships.existsByPrincipalIdAndProjectIdAndRoleIn(eq("owner-1"), eq(devlog.getId()), any()))
                .thenReturn(true);
        when(memberships.existsByPrincipalIdAndProjectIdAndRoleIn(eq("reader-1"), eq(devlog.getId()), any()))
                .thenReturn(true);
        source(devlog, devlogSource);
        source(other, otherSource);
    }

    @Test
    void readAccessAdmitsOwnerConfiguredAgentAndReader() {  // AC1
        var service = service(true);
        for (AuthenticatedPrincipal principal : List.of(OWNER, AGENT, READER)) {
            assertThat(service.resolveTarget(principal, devlog.getId(), devlogSource, false,
                    AdrIndexingAdminService.Access.READ).revision()).as(principal.principalId()).isEqualTo(REVISION);
            assertThat(service.requireOwnedSource(principal, devlog.getId(), devlogSource).getId()).isEqualTo(devlogSource);
        }
    }

    @Test
    void readAccessRefusesAgentOutsideItsProjectsUnknownAgentAndStranger() {  // AC1
        var service = service(true);
        assertThatThrownBy(() -> service.requireOwnedSource(AGENT, other.getId(), otherSource))
                .isInstanceOf(EntityNotFoundException.class);
        assertThatThrownBy(() -> service.requireOwnedSource(UNKNOWN_AGENT, devlog.getId(), devlogSource))
                .isInstanceOf(EntityNotFoundException.class);
        assertThatThrownBy(() -> service.requireOwnedSource(STRANGER, devlog.getId(), devlogSource))
                .isInstanceOf(EntityNotFoundException.class);
    }

    @Test
    void triggerAdmitsOwnerAndConfiguredAgentOnly() {  // AC2
        var service = service(true);
        assertThat(service.schedule(OWNER, devlog.getId(), devlogSource).generationId()).isEqualTo(GENERATION);
        assertThat(service.schedule(AGENT, devlog.getId(), devlogSource).generationId()).isEqualTo(GENERATION);

        assertThatThrownBy(() -> service.schedule(READER, devlog.getId(), devlogSource))
                .isInstanceOf(EntityNotFoundException.class);
        assertThatThrownBy(() -> service.schedule(AGENT, other.getId(), otherSource))
                .isInstanceOf(EntityNotFoundException.class);
        assertThatThrownBy(() -> service.schedule(UNKNOWN_AGENT, devlog.getId(), devlogSource))
                .isInstanceOf(EntityNotFoundException.class);
    }

    @Test
    void delegatedNonOwnerCannotTrigger() {  // AC2
        var delegated = new AuthenticatedPrincipal("reader-1", PrincipalKind.HUMAN, "kc", AGENT_ID,
                "grant", devlog.getId().toString(), AdrIndexingAdminService.READ_SCOPE);
        assertThatThrownBy(() -> service(true).schedule(delegated, devlog.getId(), devlogSource))
                .isInstanceOf(EntityNotFoundException.class);
    }

    // --- Story 0313 AC-13 ---

    @Test
    void storyIndexingIsRefusedWhileDisabledAndNeverFollowsTheAdrFlags() {
        assertThatThrownBy(() -> service(true).schedule(
                DocumentCorpus.ENGINEERING_STORY, OWNER, devlog.getId(), devlogSource))
                .isInstanceOf(ResponseStatusException.class).hasMessageContaining("Story indexing is disabled");

        when(runs.indexable(DocumentCorpus.ENGINEERING_STORY)).thenReturn(true);
        when(runs.schedule(DocumentCorpus.ENGINEERING_STORY, devlog.getId(), devlogSource, REVISION, true))
                .thenReturn(GENERATION);
        for (AuthenticatedPrincipal principal : List.of(OWNER, AGENT)) {
            assertThat(service(false).schedule(DocumentCorpus.ENGINEERING_STORY, principal, devlog.getId(),
                    devlogSource).generationId()).isEqualTo(GENERATION);
        }
        for (AuthenticatedPrincipal principal : List.of(READER, STRANGER, UNKNOWN_AGENT)) {
            assertThatThrownBy(() -> service(true).schedule(
                    DocumentCorpus.ENGINEERING_STORY, principal, devlog.getId(), devlogSource))
                    .isInstanceOf(EntityNotFoundException.class);
        }
        assertThatThrownBy(() -> service(true).schedule(
                DocumentCorpus.ENGINEERING_STORY, AGENT, other.getId(), otherSource))
                .isInstanceOf(EntityNotFoundException.class);
    }

    @Test
    void aDelegationForOneCorpusDoesNotReadOrStartTheOther() {
        when(runs.indexable(DocumentCorpus.ENGINEERING_STORY)).thenReturn(true);
        var service = service(true);
        for (DocumentCorpus granted : DocumentCorpus.values()) {
            var delegated = new AuthenticatedPrincipal("reader-1", PrincipalKind.HUMAN, "kc", AGENT_ID, "grant",
                    devlog.getId().toString(), granted == DocumentCorpus.ADR
                    ? AdrIndexingAdminService.READ_SCOPE : AdrIndexingAdminService.STORY_READ_SCOPE);
            for (DocumentCorpus read : DocumentCorpus.values()) {
                if (read == granted) {
                    assertThat(service.requireOwnedSource(read, delegated, devlog.getId(), devlogSource).getId())
                            .isEqualTo(devlogSource);
                } else {
                    assertThatThrownBy(() -> service.requireOwnedSource(read, delegated, devlog.getId(), devlogSource))
                            .isInstanceOf(EntityNotFoundException.class);
                }
                assertThatThrownBy(() -> service.schedule(read, delegated, devlog.getId(), devlogSource))
                        .isInstanceOf(EntityNotFoundException.class);
            }
        }
    }

    @Test
    void adminTriggerGateStillAppliesToTheAgent() {  // AC2
        var service = service(false);
        assertThatThrownBy(() -> service.schedule(AGENT, devlog.getId(), devlogSource))
                .isInstanceOf(ResponseStatusException.class)
                .hasMessageContaining("disabled");
        assertThatThrownBy(() -> service.resolveTarget(AGENT, devlog.getId(), devlogSource, true,
                AdrIndexingAdminService.Access.READ)).isInstanceOf(ResponseStatusException.class);
        // Readiness (no admin gate) remains readable by the agent.
        assertThat(service.resolveTarget(AGENT, devlog.getId(), devlogSource, false,
                AdrIndexingAdminService.Access.READ).revision()).isEqualTo(REVISION);
    }
}
