package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.ai.reference.AiReference;
import com.hopeful117.devlogai.ai.reference.AiReferenceResolver;
import com.hopeful117.devlogai.ai.reference.AiReferenceMappingSnapshot;
import com.hopeful117.devlogai.ai.reference.AiReferenceScope;
import com.hopeful117.devlogai.ai.reference.AiReferenceType;
import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.CausalAssessment;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.EvidenceAssertion;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult.EvidenceLocator;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Resolves model-selected locators only against the immutable task snapshot. */
final class TaskSnapshotEvidenceResolver {
    private static final Pattern HEADING = Pattern.compile("^(#{1,6})\\s+(.+?)\\s*$");

    CausalAssessment bind(CausalAssessment assessment, AiTask task) {
        if (assessment == null) throw failure("causalAssessment is required");
        if (task.getAiReferenceMappingSnapshot() == null) {
            throw failure("AI reference mapping snapshot is missing");
        }
        AiReferenceResolver references = AiReferenceResolver.fromMap(task.getAiReferenceMappingSnapshot());
        Map<String, Map<String, Object>> evidenceByReference = evidenceIndex(task);
        Set<String> seenReferences = new HashSet<>();
        Set<String> seenDigests = new HashSet<>();
        List<EvidenceAssertion> resolved = new ArrayList<>();
        for (EvidenceAssertion assertion : assessment.evidenceAssertions()) {
            EvidenceRef evidenceReference = assertion.evidenceReference();
            if (evidenceReference == null || evidenceReference.reference() == null) {
                throw failure("Evidence assertion reference is missing");
            }
            String reference = evidenceReference.reference();
            try {
                var binding = resolveEvidenceReference(references, reference);
            } catch (RuntimeException exception) {
                throw failure("Reference is not authorized: " + reference);
            }
            if (!seenReferences.add(reference + "\u0000" + assertion.locator())) {
                throw failure("Duplicate evidence assertion: " + reference);
            }
            Map<String, Object> evidence = evidenceByReference.get(reference);
            if (evidence == null) throw failure("Evidence reference is not present in the selected snapshot: " + reference);
            validateSnapshotBinding(task, reference, evidence);
            validateReferenceIdentity(task, evidenceReference, evidence);
            String content = contentText(evidence);
            String status = contentValue(evidence, "status");
            String resolvedContent;
            if (content != null && "COMPLETE".equals(status)) {
                validateRevision(reference, contentMap(evidence));
                resolvedContent = resolveLocator(content, assertion.locator());
            } else {
                resolvedContent = resolveInvestigationRange(task, reference, evidence, assertion.locator());
            }
            String digest = sha256(resolvedContent);
            if (!seenDigests.add(digest)) {
                throw failure("Duplicate resolved evidence content digest: " + digest);
            }
            if (assertion.resolvedContentDigest() != null
                    && !digest.equals(assertion.resolvedContentDigest())) {
                throw failure("Model-authored evidence digest does not match resolved content");
            }
            if (assertion.excerpt() != null && !assertion.excerpt().equals(resolvedContent)) {
                throw failure("Generated evidence excerpt does not match resolved content");
            }
            resolved.add(assertion.withResolvedContent(resolvedContent, digest));
        }
        return new CausalAssessment(assessment.question(), assessment.classification(), resolved,
                assessment.explanation());
    }

    @SuppressWarnings("unchecked")
    private String resolveInvestigationRange(AiTask task, String reference,
                                             Map<String, Object> snapshotEvidence,
                                             EvidenceLocator locator) {
        if (locator.kind() != EvidenceLocator.LocatorKind.LINE_RANGE) {
            throw failure("Evidence content is not resolvable for " + reference);
        }
        if (task.getInvestigationState() == null
                || !(task.getInvestigationState().get("actions") instanceof List<?> actions)) {
            throw failure("No persisted successful investigation range resolves " + reference);
        }
        for (Object rawAction : actions) {
            if (!(rawAction instanceof Map<?, ?> action)
                    || !"READ_EVIDENCE_RANGE".equals(action.get("kind"))
                    || !"RESULTS".equals(action.get("outcome"))
                    || !Objects.equals(action.get("projectSlug"), contextSnapshotProject(task))
                    || !Objects.equals(action.get("revision"), contextSnapshotRevision(task))
                    || !(action.get("result") instanceof Map<?, ?> result)
                    || !"RESULTS".equals(result.get("outcome"))
                    || !Objects.equals(action.get("projectSlug"), result.get("projectSlug"))
                    || !Objects.equals(action.get("revision"), result.get("revision"))
                    || !Objects.equals(action.get("actionId"), result.get("actionId"))
                    || !(result.get("evidence") instanceof List<?> evidenceItems)) continue;
            for (Object rawEvidence : evidenceItems) {
                if (!(rawEvidence instanceof Map<?, ?> dynamic)
                        || !(dynamic.get("kind") instanceof String kind)
                        || !Set.of("SOURCE_FILE", "TEST_FILE", "ENGINEERING_STORY").contains(kind)
                        || !Objects.equals(kind, snapshotEvidence.get("kind"))
                        || !Objects.equals(dynamic.get("reference"), reference)
                        || !Boolean.TRUE.equals(dynamic.get("citable"))
                        || !Objects.equals(dynamic.get("path"), provenancePath(snapshotEvidence))
                        || !Objects.equals(dynamic.get("sourceType"), provenanceValue(snapshotEvidence, "sourceType"))
                        || !Objects.equals(dynamic.get("identifier"), provenanceValue(snapshotEvidence, "identifier"))
                        || !Objects.equals(dynamic.get("revision"), contextSnapshotRevision(task))
                        || !(dynamic.get("startLine") instanceof Number start)
                        || !(dynamic.get("endLine") instanceof Number end)
                        || locator.startLine() < start.intValue()
                        || locator.endLine() > end.intValue()
                        || !(dynamic.get("content") instanceof String text)) continue;
                List<String> lines = Arrays.asList(text.split("\\R", -1));
                int from = locator.startLine() - start.intValue();
                int to = locator.endLine() - start.intValue() + 1;
                if (from < 0 || to > lines.size()
                        || lines.size() != end.intValue() - start.intValue() + 1) continue;
                return String.join("\n", lines.subList(from, to));
            }
        }
        throw failure("No persisted successful investigation range resolves " + reference);
    }

    private Object provenancePath(Map<String, Object> evidence) {
        Object raw = evidence.get("provenance");
        return raw instanceof Map<?, ?> provenance ? provenance.get("originatingFile") : null;
    }

    private Object provenanceValue(Map<String, Object> evidence, String key) {
        Object raw = evidence.get("provenance");
        return raw instanceof Map<?, ?> provenance ? provenance.get(key) : null;
    }

    private Object contextSnapshotRevision(AiTask task) {
        Object raw = task.getContextSnapshot() == null ? null : task.getContextSnapshot().get("scope");
        if (raw instanceof Map<?, ?> scope && scope.get("revision") != null) return scope.get("revision");
        Object freshness = task.getSelectedKnowledgeSnapshot() == null
                ? null : task.getSelectedKnowledgeSnapshot().get("freshness");
        return freshness instanceof Map<?, ?> f && f.get("sourceRevision") instanceof Map<?, ?> source
                ? source.get("revision") : null;
    }

    /**
     * Comparative Baseline evidence-only resolution. This deliberately does not
     * construct or validate a causal assessment.
     */
    Map<String, Object> resolveComparativeCitation(
            Map<String, Object> citation,
            AiTask task,
            String repositoryId,
            String repositoryRevision,
            String providerVisibleSourceIdentity
    ) {
        String reference = text(citation, "reference");
        AiReferenceResolver references = AiReferenceResolver.fromMap(task.getAiReferenceMappingSnapshot());
        resolveEvidenceReference(references, reference);

        Map<String, Object> evidence = evidenceIndex(task).get(reference);
        if (evidence == null) throw failure("Evidence reference is not present in the selected snapshot: " + reference);
        validateSnapshotBinding(task, reference, evidence);
        String content = contentText(evidence);
        String status = contentValue(evidence, "status");
        if (content == null || !"COMPLETE".equals(status)) {
            throw failure("Evidence content is not resolvable for " + reference);
        }
        Map<String, Object> contentMap = contentMap(evidence);
        validateRevision(reference, contentMap);
        if (!repositoryRevision.equals(contentMap.get("revision"))) {
            throw failure("Evidence revision does not match the comparative repository revision: " + reference);
        }

        Map<String, Object> locator = citation.get("locator") instanceof Map<?, ?> value
                ? castMap(value) : null;
        String resolvedContent = locator == null ? content : resolveComparativeLocator(content, locator);
        String resolvedDigest = sha256(resolvedContent);
        List<Map<String, Object>> matches = new ArrayList<>();
        String excerpt = citation.get("excerpt") instanceof String value ? value : null;
        if (locator != null || excerpt != null) {
            if (excerpt == null || excerpt.isEmpty()) {
                throw failure("Comparative evidence excerpt must be non-empty");
            }
            int offset = resolvedContent.indexOf(excerpt);
            while (offset >= 0) {
                int startByte = resolvedContent.substring(0, offset).getBytes(StandardCharsets.UTF_8).length;
                int endByte = startByte + excerpt.getBytes(StandardCharsets.UTF_8).length;
                matches.add(Map.of("startByte", startByte, "endByte", endByte));
                offset = resolvedContent.indexOf(excerpt, offset + 1);
            }
            if (matches.isEmpty()) {
                throw failure("Comparative evidence excerpt does not match resolved content");
            }
        }

        Map<String, Object> canonicalIdentity = new LinkedHashMap<>();
        canonicalIdentity.put("repositoryId", repositoryId);
        canonicalIdentity.put("repositoryRevision", repositoryRevision);
        canonicalIdentity.put("typedReferenceKind", typedReferenceKind(reference, locator));
        canonicalIdentity.put("canonicalReference", reference);
        if (locator != null) {
            if (locator.get("path") != null) canonicalIdentity.put("path", locator.get("path"));
            if (locator.get("commit") != null) canonicalIdentity.put("commit", locator.get("commit"));
            if (locator.get("header") != null) canonicalIdentity.put("hunkIdentity", locator.get("header"));
        } else if (!reference.startsWith("commit:")) {
            canonicalIdentity.put("path", reference);
        } else {
            canonicalIdentity.put("commit", reference.substring("commit:".length()));
        }
        canonicalIdentity.put("normalizedLocator", locator == null ? Map.of() : locator);
        canonicalIdentity.put("resolvedContentDigest", resolvedDigest);
        canonicalIdentity.put("providerVisibleSourceIdentity", providerVisibleSourceIdentity);

        return Map.of(
                "reference", reference,
                "resolvedContentDigest", resolvedDigest,
                "excerptMatchOffsets", matches,
                "canonicalEvidenceIdentity", canonicalIdentity
        );
    }

    private AiReferenceMappingSnapshot.BindingSnapshot resolveEvidenceReference(AiReferenceResolver references, String reference) {
        // Story Agent V1 is revision-bound; repository-wide scope is fail-closed.
        return references.resolve(new AiReference(AiReferenceType.REPOSITORY_EVIDENCE, reference, AiReferenceScope.PROJECT_REVISION), "EVIDENCE_REFERENCE");
    }

    private String resolveComparativeLocator(String content, Map<String, Object> locator) {
        String kind = text(locator, "kind");
        return switch (kind) {
            case "LINE_RANGE" -> {
                int start = integer(locator, "startLine");
                int end = integer(locator, "endLine");
                yield resolveLocator(content, new EvidenceLocator(
                        EvidenceLocator.LocatorKind.LINE_RANGE, start, end, null));
            }
            case "SECTION" -> resolveLocator(content, new EvidenceLocator(
                    EvidenceLocator.LocatorKind.SECTION, null, null, text(locator, "heading")));
            case "COMMIT_HUNK" -> resolveCommitHunk(content, locator);
            default -> throw failure("Unsupported comparative locator kind: " + kind);
        };
    }

    private String resolveCommitHunk(String content, Map<String, Object> locator) {
        String header = text(locator, "header");
        List<String> lines = Arrays.asList(content.split("\\R", -1));
        int start = lines.indexOf(header);
        if (start < 0) throw failure("Commit hunk header is not present: " + header);
        int end = lines.size();
        for (int index = start + 1; index < lines.size(); index++) {
            if (lines.get(index).startsWith("@@")) {
                end = index;
                break;
            }
        }
        return String.join("\n", lines.subList(start, end));
    }

    private String typedReferenceKind(String reference, Map<String, Object> locator) {
        if (locator != null && "COMMIT_HUNK".equals(locator.get("kind"))) return "COMMIT_HUNK";
        return reference.startsWith("commit:") ? "COMMIT" : "DOCUMENT";
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> castMap(Map<?, ?> value) {
        return (Map<String, Object>) value;
    }

    private String text(Map<String, Object> value, String key) {
        Object raw = value.get(key);
        if (!(raw instanceof String text) || text.isBlank()) {
            throw failure("Comparative citation field is invalid: " + key);
        }
        return text;
    }

    private int integer(Map<String, Object> value, String key) {
        Object raw = value.get(key);
        if (!(raw instanceof Number number) || number.intValue() < 1) {
            throw failure("Comparative citation line field is invalid: " + key);
        }
        return number.intValue();
    }

    @SuppressWarnings("unchecked")
    private Map<String, Map<String, Object>> evidenceIndex(AiTask task) {
        Map<String, Map<String, Object>> result = new LinkedHashMap<>();
        String canonicalRevision = null;
        Map<String, Object> snapshot = task.getSelectedKnowledgeSnapshot();
        if (snapshot == null) throw failure("Selected knowledge snapshot is missing");
        Object rawContext = snapshot.get("context");
        Object rawEvidence = rawContext instanceof Map<?, ?> context ? context.get("repositoryEvidence") : null;
        // Legacy task snapshots used the internal RepositoryContext envelope.
        if (!(rawEvidence instanceof List<?>)) {
            rawContext = snapshot.get("repositoryContext");
            rawEvidence = rawContext instanceof Map<?, ?> context ? context.get("evidence") : null;
        }
        if (!(rawEvidence instanceof List<?> evidenceItems)) throw failure("Repository evidence snapshot is missing");
        for (Object raw : evidenceItems) {
            if (!(raw instanceof Map<?, ?> value) || !(value.get("reference") instanceof String reference) || reference.isBlank())
                throw failure("Snapshot evidence reference is invalid");
            Object rawContent = value.get("content");
            if (!(rawContent instanceof Map<?, ?> content) || !(content.get("revision") instanceof String revision) || revision.isBlank()) throw failure("Snapshot evidence revision is invalid");
            if (canonicalRevision == null) canonicalRevision = revision;
            else if (!canonicalRevision.equals(revision)) throw failure("Snapshot contains mixed project revisions");
            if (result.put(reference, (Map<String, Object>) value) != null)
                throw failure("Snapshot contains duplicate evidence reference: " + reference);
        }
        return result;
    }

    @SuppressWarnings("unchecked")
    private void validateSnapshotBinding(AiTask task, String reference, Map<String, Object> evidence) {
        Map<String, Object> content = contentMap(evidence);
        Object revision = content.get("revision");
        Object snapshot = task.getContextSnapshot();
        if (snapshot instanceof Map<?, ?> context && context.get("scope") instanceof Map<?, ?> scope
                && scope.get("revision") instanceof String expected && !expected.equals(revision))
            throw failure("Evidence revision does not match PROJECT_REVISION snapshot: " + reference);
        Object contract = contextSnapshotContract(task);
        if (contract instanceof Map<?, ?> c && c.get("allowedGroundingReferences") instanceof List<?> entries) {
            for (Object entry : entries) if (entry instanceof Map<?, ?> e && reference.equals(e.get("ref"))) {
                if (contextSnapshotProject(task) != null && !Objects.equals(e.get("project"), contextSnapshotProject(task)))
                    throw failure("Evidence project does not match PROJECT_REVISION snapshot: " + reference);
                if (!Objects.equals(e.get("revision"), revision) || !Objects.equals(e.get("provenance"), evidence.get("provenance")))
                    throw failure("Evidence project, revision, or provenance does not match snapshot: " + reference);
            }
        }
    }

    private void validateReferenceIdentity(AiTask task, EvidenceRef requested, Map<String,Object> evidence) {
        Object raw = contextSnapshotContract(task);
        if (!(raw instanceof Map<?, ?> contract) || !(contract.get("allowedGroundingReferences") instanceof List<?> entries)) throw failure("Typed grounding contract is missing");
        Map<?, ?> matched = null;
        for (Object entry : entries) if (entry instanceof Map<?, ?> e && Objects.equals(e.get("ref"), requested.reference())) matched = e;
        if (matched == null || !"REPOSITORY_EVIDENCE".equals(matched.get("type")) || !"PROJECT_REVISION".equals(matched.get("scope"))) throw failure("EvidenceRef namespace or scope is not authorized: " + requested.reference());
        if (!Objects.equals(matched.get("provenance"), evidence.get("provenance"))) throw failure("EvidenceRef provenance does not match source: " + requested.reference());
        Object resource = matched.get("resource");
        if (resource != null && !Objects.equals(resource, requested.resource())) throw failure("EvidenceRef resource does not match source: " + requested.reference());
    }

    private Object contextSnapshotProject(AiTask task) {
        Map<String, Object> snapshot = task.getContextSnapshot();
        if (snapshot == null || !(snapshot.get("scope") instanceof Map<?, ?> scope)) return null;
        return scope.get("projectSlug");
    }

    private Object contextSnapshotContract(AiTask task) {
        Map<String, Object> snapshot = task.getContextSnapshot();
        return snapshot == null ? null : snapshot.get("groundingContract");
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> contentMap(Map<String, Object> evidence) {
        Object raw = evidence.get("content");
        if (!(raw instanceof Map<?, ?> content)) throw failure("Evidence content is missing");
        return (Map<String, Object>) content;
    }

    private String contentText(Map<String, Object> evidence) {
        Object rawContent = evidence.get("content");
        if (!(rawContent instanceof Map<?, ?> content)) return null;
        Object text = content.get("text");
        return text instanceof String value ? value : null;
    }

    private String contentValue(Map<String, Object> evidence, String key) {
        Object rawContent = evidence.get("content");
        if (!(rawContent instanceof Map<?, ?> content)) return null;
        Object value = content.get(key);
        return value == null ? null : value.toString();
    }

    private void validateRevision(String reference, Map<String, Object> content) {
        Object revision = content.get("revision");
        if (!(revision instanceof String value) || value.isBlank()) {
            throw failure("Evidence revision is missing: " + reference);
        }
        if (reference.startsWith("document:")) {
            int at = reference.lastIndexOf('@');
            if (at < 0 || !value.equals(reference.substring(at + 1))) {
                throw failure("Evidence revision does not match reference: " + reference);
            }
        }
    }

    private String resolveLocator(String content, EvidenceLocator locator) {
        List<String> lines = Arrays.asList(content.split("\\R", -1));
        return switch (locator.kind()) {
            case LINE_RANGE -> {
                if (locator.endLine() > lines.size()) throw failure("Line locator exceeds content bounds");
                yield String.join("\n", lines.subList(locator.startLine() - 1, locator.endLine()));
            }
            case SECTION -> resolveSection(lines, locator.heading());
        };
    }

    private String resolveSection(List<String> lines, String heading) {
        int start = -1;
        int level = -1;
        for (int i = 0; i < lines.size(); i++) {
            Matcher matcher = HEADING.matcher(lines.get(i));
            if (matcher.matches() && matcher.group(2).equals(heading)) {
                start = i;
                level = matcher.group(1).length();
                break;
            }
        }
        if (start < 0) throw failure("Section heading is not present: " + heading);
        int end = lines.size();
        for (int i = start + 1; i < lines.size(); i++) {
            Matcher matcher = HEADING.matcher(lines.get(i));
            if (matcher.matches() && matcher.group(1).length() <= level) {
                end = i;
                break;
            }
        }
        return String.join("\n", lines.subList(start, end));
    }

    private String sha256(String content) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(content.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is unavailable", exception);
        }
    }

    private IllegalStateException failure(String message) {
        return new IllegalStateException("Invalid authoritative evidence assertion: " + message);
    }
}
