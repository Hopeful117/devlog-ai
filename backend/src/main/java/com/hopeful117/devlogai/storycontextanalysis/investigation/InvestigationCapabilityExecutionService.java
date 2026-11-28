package com.hopeful117.devlogai.storycontextanalysis.investigation;

import com.hopeful117.devlogai.contracts.engineeringcontext.TrustTier;
import com.hopeful117.devlogai.evidence.resolution.DocumentResolutionPayload;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionFacade;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionException;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionMode;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionRequest;
import com.hopeful117.devlogai.engineeringcontext.mapper.TrustTierClassifier;
import com.hopeful117.devlogai.projectcontext.ProjectContextProvider;
import com.hopeful117.devlogai.projectcontext.ProjectContextSnapshot;
import com.hopeful117.devlogai.projectcontext.RepositoryContextAdapter;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;

/** Executes the small, Core-owned retrieval capability set for the v2 protocol. */
@Service
@RequiredArgsConstructor
public class InvestigationCapabilityExecutionService {
    private final ProjectContextProvider projectContextProvider;
    private final RepositoryContextAdapter repositoryContextAdapter;
    private final EvidenceResolutionFacade evidenceResolutionFacade;

    public InvestigationCapabilityResult execute(
            UUID projectId,
            UUID storyId,
            InvestigationAction action,
            InvestigationScope scope,
            InvestigationBudget budget,
            InvestigationUsage usage,
            Set<String> actionIds) {
        if (projectId == null) {
            return InvestigationCapabilityResult.rejected(
                    projectId, storyId, action, "INVALID_INPUT", "Project identifier is required");
        }
        var validation = InvestigationCapabilityActionValidator.validate(
                action, scope, budget, usage, actionIds,
                InvestigationCapabilityRegistry.phaseOne());
        if (!validation.accepted()) {
            return InvestigationCapabilityResult.rejected(
                    projectId, storyId, action, validation.code(), validation.message());
        }

        try {
            ProjectContextSnapshot snapshot = projectContextProvider.build(projectId);
            RepositoryContext context = repositoryContextAdapter.buildRepositoryContext(
                    projectId,
                    action.purpose(),
                    snapshot,
                    requestedFiles(action, scope),
                    storyId,
                    searchQuestion(action),
                    // Story 0242: every action reads the task's pinned revision.
                    scope.revision());
            return projectResult(projectId, storyId, action, scope, context);
        } catch (RuntimeException exception) {
            return InvestigationCapabilityResult.rejected(
                    projectId, storyId, action, "RETRIEVAL_FAILED", "Core retrieval was unavailable");
        }
    }

    private InvestigationCapabilityResult projectResult(
            UUID projectId,
            UUID storyId,
            InvestigationAction action,
            InvestigationScope scope,
            RepositoryContext context) {
        if (context == null || context.evidence() == null) {
            return InvestigationCapabilityResult.rejected(
                    projectId, storyId, action, "UNSUPPORTED_RESULT", "Core returned no supported evidence result");
        }

        List<InvestigationCapabilityResult.Evidence> projected = new ArrayList<>();
        Set<String> references = new HashSet<>();
        long remainingBytes = action.maximumBytes();
        long remainingTokens = action.maximumTokens();
        int evidenceCount = 0;
        int authorizedPathMatches = 0;
        int revisionMatches = 0;
        int unrevisionedPathMatches = 0;
        for (RepositoryEvidence evidence : context.evidence()) {
            if (evidence == null || !references.add(evidence.reference())) {
                continue;
            }
            evidenceCount++;
            String path = evidence.provenance() == null ? null : evidence.provenance().originatingFile();
            String revision = resolvedRevision(evidence);
            if (!authorizedPath(path, action, scope)) {
                continue;
            }
            authorizedPathMatches++;
            ResolvedEvidence resolved = resolveEvidence(projectId, evidence, action, context);
            if (resolved.unavailable()) {
                return unavailable(projectId, storyId, action, resolved.message());
            }
            if (resolved.evidence() != null) {
                evidence = resolved.evidence();
                path = evidence.provenance() == null ? path : evidence.provenance().originatingFile();
                revision = resolvedRevision(evidence);
            }
            if (revision == null || revision.isBlank()) {
                // Story 0244 (D-2): an unrevisioned item (for example commit or
                // diff evidence touching the same file) is never projected, but
                // it must not hide revisioned evidence for the same path.
                unrevisionedPathMatches++;
                continue;
            }
            if (!action.revision().equals(revision)) {
                continue;
            }
            revisionMatches++;
            String evidenceReference = resolved.reference();
            if (action instanceof ReadEvidenceRangeRequest read
                    && !("SOURCE_FILE".equals(evidence.kind())
                    || "TEST_FILE".equals(evidence.kind())
                    || "ENGINEERING_STORY".equals(evidence.kind()))) {
                continue;
            }
            TrustTier trustTier = TrustTierClassifier.publicTrustTier(
                    evidence.kind(), evidence.provenance().sourceType());
            if (trustTier == null || evidence.reference() == null || evidence.reference().isBlank()) {
                return InvestigationCapabilityResult.rejected(
                        projectId, storyId, action, "UNSUPPORTED_RESULT", "Core returned unsupported evidence metadata");
            }
            String content = null;
            String requestedRangeContent = null;
            Integer startLine = null;
            Integer endLine = null;
            if (action instanceof ReadEvidenceRangeRequest read) {
                if (("SOURCE_FILE".equals(evidence.kind()) || "TEST_FILE".equals(evidence.kind()))
                        && (evidence.content() == null || evidence.content().text() == null
                        || evidence.content().status() != com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.COMPLETE)) {
                    ResolvedEvidence full = resolvePinnedDocument(projectId, evidence, read.path(), action.revision(), context);
                    if (full.unavailable()) return unavailable(projectId, storyId, action, full.message());
                    if (full.evidence() == null) continue;
                    evidence = full.evidence();
                    evidenceReference = full.reference();
                    path = evidence.provenance().originatingFile();
                }
                if (evidence.content() == null || evidence.content().text() == null) {
                    return InvestigationCapabilityResult.rejected(
                            projectId, storyId, action, "UNSUPPORTED_RESULT", "Core returned no readable evidence content");
                }
                Range range = slice(evidence.content().text(), read.startLine(), read.endLine());
                if (range == null) {
                    return unavailable(projectId, storyId, action,
                            "Requested evidence range is outside the resolved file");
                }
                content = boundedContent(range.content(), remainingBytes, remainingTokens);
                if (!range.content().equals(content)) {
                    return unavailable(projectId, storyId, action,
                            "Requested evidence range exceeds the action result budget");
                }
                requestedRangeContent = range.content();
                startLine = range.startLine();
                endLine = range.endLine();
            }
            String summary = boundedContent(evidence.summary(), remainingBytes, remainingTokens);
            long summaryBytes = utf8Bytes(summary);
            long summaryTokens = estimateTokens(summaryBytes);
            remainingBytes -= summaryBytes;
            remainingTokens -= summaryTokens;
            if (content != null) {
                content = boundedContent(content, remainingBytes, remainingTokens);
                if (!requestedRangeContent.equals(content)) {
                    return unavailable(projectId, storyId, action,
                            "Requested evidence range exceeds the action result budget");
                }
            }
            long payloadBytes = summaryBytes + utf8Bytes(content);
            long payloadTokens = estimateTokens(payloadBytes);
            if (payloadBytes == 0 && projected.size() > 0) break;
            projected.add(new InvestigationCapabilityResult.Evidence(
                    evidenceReference, evidence.kind(), path, revision,
                    evidence.provenance().sourceType(), evidence.provenance().identifier(),
                    summary, trustTier,
                    path != null && evidence.reference() != null, content, startLine, endLine));
            remainingBytes -= utf8Bytes(content);
            remainingTokens -= estimateTokens(utf8Bytes(content));
            if (projected.size() == action.resultLimit()) break;
        }
        if (projected.isEmpty() && revisionMatches == 0 && unrevisionedPathMatches > 0) {
            return unavailable(projectId, storyId, action,
                    "Authorized evidence has no resolved revision");
        }
        InvestigationCapabilityResult.Outcome outcome = projected.isEmpty()
                ? InvestigationCapabilityResult.Outcome.EMPTY
                : InvestigationCapabilityResult.Outcome.RESULTS;
        String emptyReason = outcome == InvestigationCapabilityResult.Outcome.EMPTY
                ? "NO_AUTHORIZED_EVIDENCE_MATCH"
                : null;
        String emptyMessage = outcome == InvestigationCapabilityResult.Outcome.EMPTY
                ? "No evidence matched the authorized path and revision"
                + " (candidates=" + evidenceCount
                + ", pathMatches=" + authorizedPathMatches
                + ", revisionMatches=" + revisionMatches + ")"
                : null;
        return new InvestigationCapabilityResult(projectId, storyId, action.actionId(), action.kind(),
                action.projectSlug(), action.revision(), outcome, projected, emptyReason,
                emptyMessage);
    }

    private ResolvedEvidence resolveEvidence(
            UUID projectId,
            RepositoryEvidence evidence,
            InvestigationAction action,
            RepositoryContext context) {
        if (!"ENGINEERING_STORY".equals(evidence.kind())
                || evidence.provenance() == null) {
            if (action instanceof ReadEvidenceRangeRequest read
                    && ("SOURCE_FILE".equals(evidence.kind()) || "TEST_FILE".equals(evidence.kind()))
                    && (evidence.content() == null || evidence.content().text() == null
                    || evidence.content().status() != com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.COMPLETE)) {
                return resolvePinnedDocument(projectId, evidence, read.path(), action.revision(), context);
            }
            return ResolvedEvidence.available(evidence, evidence.reference());
        }
        String path = evidence.provenance().originatingFile();
        boolean readRequiresContent = action instanceof ReadEvidenceRangeRequest read
                && (evidence.content() == null || evidence.content().text() == null)
                && read.path().equals(path);
        boolean searchRequiresRevision = action instanceof SearchEvidenceRequest
                && (resolvedRevision(evidence) == null || resolvedRevision(evidence).isBlank());
        if (!readRequiresContent && !searchRequiresRevision) {
            return ResolvedEvidence.available(evidence, evidence.reference());
        }
        if (context.revisionScope() == null
                || context.revisionScope().sourceId() == null
                || !action.revision().equals(context.revisionScope().resolvedRevision())) {
            return ResolvedEvidence.unavailable(
                    "Authorized Story document has no matching source revision scope");
        }

        String documentReference = "document:" + context.revisionScope().sourceId()
                + ":" + path + "@" + action.revision();
        try {
            var result = evidenceResolutionFacade.resolve(new EvidenceResolutionRequest(
                    documentReference, EvidenceResolutionMode.CURRENT));
            if (!(result.payload() instanceof DocumentResolutionPayload payload)
                    || !action.revision().equals(payload.revision())
                    || !path.equals(payload.path())) {
                return ResolvedEvidence.unavailable(
                        "Resolved Story document did not match the authorized path and revision");
            }
            if (readRequiresContent) {
                var content = new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.COMPLETE,
                        payload.content(), null, null, null, payload.revision());
                return ResolvedEvidence.available(evidence.withContent(content), evidence.reference());
            }
            var metadata = new java.util.HashMap<>(evidence.extractionMetadata());
            metadata.put("resolvedRevision", payload.revision());
            return ResolvedEvidence.available(evidence.withExtractionMetadata(metadata), evidence.reference());
        } catch (EvidenceResolutionException exception) {
            return ResolvedEvidence.unavailable("Authorized Story document is unavailable");
        }
    }

    private ResolvedEvidence resolvePinnedDocument(UUID projectId, RepositoryEvidence evidence, String path,
                                                   String revision, RepositoryContext context) {
        var scope = context.revisionScope();
        if (evidence.provenance() == null || !path.equals(evidence.provenance().originatingFile())
                || scope == null || scope.sourceId() == null
                || projectId == null || !projectId.equals(scope.projectId())
                || !scope.sourceId().toString().equals(evidence.extractionMetadata().get("sourceId"))
                || !scope.sourceId().toString().equals(evidence.provenance().repositoryLocation())
                || !revision.equals(scope.resolvedRevision())
                || !revision.equals(resolvedRevision(evidence))) {
            return ResolvedEvidence.unavailable("Authorized source evidence has no matching pinned revision scope");
        }
        String reference = "document:" + scope.sourceId() + ":" + path + "@" + revision;
        try {
            var result = evidenceResolutionFacade.resolve(new EvidenceResolutionRequest(
                    reference, EvidenceResolutionMode.CURRENT));
            if (!(result.payload() instanceof DocumentResolutionPayload payload)
                    || !revision.equals(payload.revision()) || !path.equals(payload.path())) {
                return ResolvedEvidence.unavailable(
                        "Resolved source document did not match the authorized path and revision");
            }
            var content = new com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent(
                    com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent.Status.COMPLETE,
                    payload.content(), null, null, null, payload.revision());
            return ResolvedEvidence.available(evidence.withContent(content), evidence.reference());
        } catch (EvidenceResolutionException exception) {
            return ResolvedEvidence.unavailable("Authorized source document is unavailable");
        }
    }

    private InvestigationCapabilityResult unavailable(
            UUID projectId, UUID storyId, InvestigationAction action, String message) {
        return new InvestigationCapabilityResult(projectId, storyId, action.actionId(), action.kind(),
                action.projectSlug(), action.revision(), InvestigationCapabilityResult.Outcome.UNAVAILABLE,
                List.of(), "EVIDENCE_UNAVAILABLE", message);
    }

    private boolean authorizedPath(String path, InvestigationAction action, InvestigationScope scope) {
        if (path == null || path.isBlank()) return false;
        if (action instanceof ReadEvidenceRangeRequest read && !path.equals(read.path())) return false;
        if (action instanceof SearchEvidenceRequest search && search.pathPrefix() != null
                && !(path.equals(search.pathPrefix()) || path.startsWith(search.pathPrefix() + "/"))) return false;
        return scope.allowedPathPrefixes().stream().anyMatch(prefix ->
                path.equals(prefix) || path.startsWith(prefix + "/"));
    }

    private String resolvedRevision(RepositoryEvidence evidence) {
        if (evidence.extractionMetadata() != null) {
            String revision = evidence.extractionMetadata().get("resolvedRevision");
            if (revision != null && !revision.isBlank()) return revision;
        }
        return evidence.content() == null ? null : evidence.content().revision();
    }

    /**
     * Story 0244 (D-1): a search is scoped to its path prefix, or else to the
     * authorized prefixes, so retrieval ranks in-scope candidates instead of
     * selecting project-wide evidence that the path filter then discards.
     */
    private List<String> requestedFiles(InvestigationAction action, InvestigationScope scope) {
        if (action instanceof ReadEvidenceRangeRequest read) return List.of(read.path());
        if (action instanceof SearchEvidenceRequest search) {
            if (search.pathPrefix() != null && !search.pathPrefix().isBlank()) {
                return List.of(search.pathPrefix());
            }
            return scope.allowedPathPrefixes();
        }
        return List.of();
    }

    private String searchQuestion(InvestigationAction action) {
        return action instanceof SearchEvidenceRequest search ? search.query() : null;
    }

    private Range slice(String text, int startLine, int endLine) {
        if (text.isEmpty()) return null;
        String[] lines = text.split("\\R", -1);
        int from = startLine - 1;
        if (from >= lines.length) return null;
        int to = Math.min(endLine, lines.length);
        if (to <= from) return null;
        return new Range(String.join("\n", java.util.Arrays.copyOfRange(lines, from, to)),
                startLine, to);
    }

    private String boundedContent(String value, long maximumBytes, long maximumTokens) {
        if (value == null || maximumBytes <= 0 || maximumTokens <= 0) return value == null ? null : "";
        long maximumCharacters = Math.min(maximumBytes, maximumTokens * 4L);
        if (value.length() <= maximumCharacters
                && value.getBytes(java.nio.charset.StandardCharsets.UTF_8).length <= maximumBytes) {
            return value;
        }
        int end = (int) Math.min(value.length(), maximumCharacters);
        while (end > 0 && value.substring(0, end)
                .getBytes(java.nio.charset.StandardCharsets.UTF_8).length > maximumBytes) {
            end--;
        }
        return value.substring(0, end);
    }

    private long utf8Bytes(String value) {
        return value == null ? 0 : value.getBytes(java.nio.charset.StandardCharsets.UTF_8).length;
    }

    private long estimateTokens(long bytes) {
        return bytes == 0 ? 0 : (bytes + 3) / 4;
    }

    private record ResolvedEvidence(
            RepositoryEvidence evidence, String reference, boolean unavailable, String message) {
        static ResolvedEvidence available(RepositoryEvidence evidence, String reference) {
            return new ResolvedEvidence(evidence, reference, false, null);
        }

        static ResolvedEvidence unavailable(String message) {
            return new ResolvedEvidence(null, null, true, message);
        }
    }

    private record Range(String content, int startLine, int endLine) { }
}
