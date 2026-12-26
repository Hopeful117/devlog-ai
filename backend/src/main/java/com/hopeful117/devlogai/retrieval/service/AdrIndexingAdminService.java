package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import java.time.Duration;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class AdrIndexingAdminService {

    private final CoreProjectAuthorizationService authorization;
    private final SourceRepository sources;
    private final ProjectFreshnessService freshness;
    private final CorpusIndexingRunService runService;
    private final AdrIndexingTriggerProperties properties;
    private final DocumentGitObjectReader gitReader;

    public AdrIndexingScheduleResponse schedule(
            AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        return schedule(DocumentCorpus.ADR, principal, projectId, sourceId);
    }

    /** Story 0313: an explicit start of a Story index also retries a failed one. */
    public AdrIndexingScheduleResponse schedule(
            DocumentCorpus corpus, AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        Target target = resolveTarget(corpus, principal, projectId, sourceId, true, Access.TRIGGER);
        Source source = target.source();
        String revision = target.revision();
        UUID generationId = corpus == DocumentCorpus.ADR
                ? runService.schedule(projectId, source.getId(), revision, false)
                : runService.schedule(corpus, projectId, source.getId(), revision, true);
        if (generationId == null && !runService.vectorSpaceConfigured()) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "Embedding vector space is not configured");
        }
        if (generationId == null) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "Source revision changed before " + label(corpus) + " indexing could be scheduled");
        }
        return new AdrIndexingScheduleResponse(
                generationId, source.getId(), revision, "ACCEPTED");
    }

    /**
     * Shared guard of the targeted ADR operations (schedule and Story 0269 dry-run
     * plan): authenticated owner, enabled admin trigger, eligible active Git source,
     * authoritative ingested revision resolvable in the local mirror.
     */
    /**
     * Story 0270 A3b: who may use the targeted ADR operations.
     * READ (readiness, plan, status): owner, or any principal {@code isAuthorized} for the project
     * (readers, the configured MCP agent on its projects, delegated principals by scope).
     * TRIGGER (backfill): owner, or the configured MCP agent on its projects; never plain readers.
     */
    public enum Access { READ, TRIGGER }

    public static final String READ_SCOPE = "ADR_INDEXING_READ";
    /** Story 0313: a delegation given for ADR indexing does not extend to Stories. */
    public static final String STORY_READ_SCOPE = "STORY_INDEXING_READ";

    public Target resolveTarget(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        return resolveTarget(principal, projectId, sourceId, true, Access.TRIGGER);
    }

    /**
     * Story 0270 D5: activation readiness must explain a disabled admin trigger
     * instead of failing on it, so it resolves the target without that gate.
     * Ownership, source eligibility and the authoritative revision stay mandatory.
     */
    public Target resolveTarget(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId,
            boolean requireAdminTrigger) {
        return resolveTarget(principal, projectId, sourceId, requireAdminTrigger, Access.READ);
    }

    public Target resolveTarget(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId,
            boolean requireAdminTrigger, Access access) {
        return resolveTarget(DocumentCorpus.ADR, principal, projectId, sourceId, requireAdminTrigger, access);
    }

    public Target resolveTarget(DocumentCorpus corpus, AuthenticatedPrincipal principal, UUID projectId,
            UUID sourceId, boolean requireEnabled, Access access) {
        requireAccess(corpus, principal, projectId, access);
        boolean enabled = corpus == DocumentCorpus.ADR
                ? properties.enabled() && properties.adminTriggerEnabled() : runService.indexable(corpus);
        if (requireEnabled && !enabled) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "Targeted " + label(corpus) + " indexing is disabled");
        }

        Source source = eligibleSource(projectId, sourceId);

        String revision = freshness.latest(projectId, source.getId())
                .map(value -> value.source().ingestedRevision())
                .filter(value -> value != null && !value.isBlank())
                .orElseThrow(() -> new ResponseStatusException(
                        HttpStatus.CONFLICT, "Source has no authoritative ingested revision"));
        gitReader.resolve(source.getId(), revision, Duration.ofSeconds(5));
        return new Target(source, revision);
    }

    /**
     * Story 0270 A3: lighter guard for read-only status — owner plus eligible active Git source,
     * without requiring the admin trigger, an ingested revision or a mirror lookup.
     */
    public Source requireOwnedSource(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        return requireOwnedSource(DocumentCorpus.ADR, principal, projectId, sourceId);
    }

    public Source requireOwnedSource(
            DocumentCorpus corpus, AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        requireAccess(corpus, principal, projectId, Access.READ);
        return eligibleSource(projectId, sourceId);
    }

    private static String label(DocumentCorpus corpus) {
        return corpus == DocumentCorpus.ADR ? "ADR" : "Story";
    }

    private void requireAccess(DocumentCorpus corpus, AuthenticatedPrincipal principal, UUID projectId, Access access) {
        if (principal == null) throw new UnauthenticatedPrincipalException();
        boolean allowed = authorization.isProjectOwner(principal, projectId) || switch (access) {
            case READ -> authorization.isAuthorized(principal, projectId,
                    corpus == DocumentCorpus.ADR ? READ_SCOPE : STORY_READ_SCOPE);
            case TRIGGER -> authorization.isConfiguredAgentFor(principal, projectId);
        };
        if (!allowed) {
            throw new EntityNotFoundException("Project", projectId);
        }
    }

    private Source eligibleSource(UUID projectId, UUID sourceId) {
        return sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId)
                .filter(value -> value.getType() == SourceType.GIT_REPOSITORY)
                .orElseThrow(() -> new EntityNotFoundException("Eligible project repository source", sourceId));
    }

    public record Target(Source source, String revision) {}

    public AdrIndexingTriggerProperties triggerProperties() {
        return properties;
    }
}
