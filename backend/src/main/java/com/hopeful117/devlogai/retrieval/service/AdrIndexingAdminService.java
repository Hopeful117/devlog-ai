package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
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
    private final AdrIndexingRunService runService;
    private final AdrIndexingTriggerProperties properties;
    private final AdrGitObjectReader gitReader;

    public AdrIndexingScheduleResponse schedule(
            AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        Target target = resolveTarget(principal, projectId, sourceId);
        Source source = target.source();
        String revision = target.revision();
        UUID generationId = runService.schedule(projectId, source.getId(), revision, false);
        if (generationId == null && !runService.vectorSpaceConfigured()) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "Embedding vector space is not configured");
        }
        if (generationId == null) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "Source revision changed before ADR indexing could be scheduled");
        }
        return new AdrIndexingScheduleResponse(
                generationId, source.getId(), revision, "ACCEPTED");
    }

    /**
     * Shared guard of the targeted ADR operations (schedule and Story 0269 dry-run
     * plan): authenticated owner, enabled admin trigger, eligible active Git source,
     * authoritative ingested revision resolvable in the local mirror.
     */
    public Target resolveTarget(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        return resolveTarget(principal, projectId, sourceId, true);
    }

    /**
     * Story 0270 D5: activation readiness must explain a disabled admin trigger
     * instead of failing on it, so it resolves the target without that gate.
     * Ownership, source eligibility and the authoritative revision stay mandatory.
     */
    public Target resolveTarget(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId,
            boolean requireAdminTrigger) {
        if (principal == null) throw new UnauthenticatedPrincipalException();
        if (!authorization.isProjectOwner(principal, projectId)) {
            throw new EntityNotFoundException("Project", projectId);
        }
        if (requireAdminTrigger && (!properties.enabled() || !properties.adminTriggerEnabled())) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "Targeted ADR indexing is disabled");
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
        if (principal == null) throw new UnauthenticatedPrincipalException();
        if (!authorization.isProjectOwner(principal, projectId)) {
            throw new EntityNotFoundException("Project", projectId);
        }
        return eligibleSource(projectId, sourceId);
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
