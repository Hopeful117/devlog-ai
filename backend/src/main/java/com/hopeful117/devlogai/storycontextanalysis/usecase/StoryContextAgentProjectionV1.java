package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.engineeringcontext.CanonicalContextDigest;
import com.hopeful117.devlogai.engineeringcontext.CanonicalEngineeringContext;
import com.hopeful117.devlogai.contracts.storycontextagent.StoryContextAgentProtocolV1;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContextFreshness;
import com.hopeful117.devlogai.repositorycontext.DocumentReference;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessSummary;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import tools.jackson.databind.ObjectMapper;
import java.util.*;

public final class StoryContextAgentProjectionV1 {
    public static final String CONTRACT_VERSION = "story-context-agent-projection/v1";
    public static final String PROJECTION_VERSION = "sca/v1";
    public static final String V2_CONTRACT_VERSION = "story-context-agent-projection/v2";
    public static final String V2_PROJECTION_VERSION = "sca/v2";
    public static final String V3_CONTRACT_VERSION = "story-context-agent-projection/v3";
    public static final String V3_PROJECTION_VERSION = "sca/v3";
    private static final Set<String> PASSAGE_KINDS = Set.of("SOURCE_FILE", "TEST_FILE",
            "CONFIG_FILE", "ADR_DOCUMENT", "STORY_DOCUMENT", "ROADMAP_DOCUMENT");

    private StoryContextAgentProjectionV1() { }

    @SuppressWarnings("unchecked")
    public static Map<String,Object> build(CanonicalEngineeringContext canonical,
            String projectSlug, UUID storyId, String intent, List<String> files,
            EngineeringStory story, ObjectMapper mapper) {
        return build(canonical, projectSlug, storyId, intent, files, story, null, mapper);
    }

    public static Map<String,Object> build(CanonicalEngineeringContext canonical,
            String projectSlug, UUID storyId, String intent, List<String> files,
            EngineeringStory story, String question, ObjectMapper mapper) {
        Objects.requireNonNull(canonical, "canonical context");
        if (projectSlug == null || projectSlug.isBlank() || intent == null || intent.isBlank()) {
            throw new IllegalArgumentException("projectSlug and intent are required");
        }
        if (files != null && files.stream().anyMatch(Objects::isNull)) {
            throw new IllegalArgumentException("files must not contain null");
        }
        if (story != null && story.getProject() != null && story.getProject().getSlug() != null
                && !projectSlug.equals(story.getProject().getSlug())) {
            throw new IllegalArgumentException("story does not belong to project");
        }
        List<String> canonicalFiles = files == null ? List.of() : List.copyOf(files);
        Map<String,Object> request = new LinkedHashMap<>();
        request.put("projectSlug", projectSlug);
        request.put("storyId", storyId == null ? null : storyId.toString());
        request.put("intent", intent);
        request.put("files", canonicalFiles);
        if (question != null) {
            if (question.isBlank() || question.length() > 2000) {
                throw new IllegalArgumentException("question must be between 1 and 2000 characters");
            }
            request.put("question", question.trim());
        }
        if (canonical.requestEcho() != null) {
            if (!Objects.equals(projectSlug, canonical.requestEcho().projectSlug())
                    || !Objects.equals(intent, canonical.requestEcho().intent())
                    || !Objects.equals(storyId, canonical.requestEcho().storyId())
                    || !Objects.equals(canonicalFiles, canonical.requestEcho().files())) {
                throw new IllegalArgumentException("projection request does not match canonical request echo");
            }
        }
        Map<String,Object> result = new LinkedHashMap<>();
        result.put("protocolVersion", StoryContextAgentProtocolV1.PROTOCOL_VERSION);
        boolean passageAware = hasPassage(canonical);
        boolean questionAware = question != null;
        String contractVersion = passageAware ? V3_CONTRACT_VERSION
                : questionAware ? V2_CONTRACT_VERSION : CONTRACT_VERSION;
        String projectionVersion = passageAware ? V3_PROJECTION_VERSION
                : questionAware ? V2_PROJECTION_VERSION : PROJECTION_VERSION;
        result.put("contractVersion", contractVersion);
        result.put("projectionVersion", projectionVersion);
        result.put("contextDigest", requireDigest(canonical.contextDigest(), "contextDigest"));
        result.put("request", request);
        result.put("requestEcho", new LinkedHashMap<>(request));
        result.put("scope", new LinkedHashMap<>(request));
        String revision = canonicalRevisionOrUnknown(canonical);
        validateScopeRevision(canonical, revision);
        result.put("executionScope", executionScope(canonical, projectSlug, revision));
        result.put("freshness", freshness(canonical, projectSlug, mapper));
        result.put("context", context(canonical, mapper));
        result.put("groundingCandidates", grounding(canonical));
        result.put("accounting", accounting(canonical));
        result.put("policy", Map.of("compositionVersion",
                canonical.contextVersion() == null ? "unknown" : canonical.contextVersion(),
                "projectionVersion", projectionVersion));
        result.put("projectionDigest", projectionDigest(result, mapper));
        return Collections.unmodifiableMap(result);
    }

    private static boolean hasPassage(CanonicalEngineeringContext canonical) {
        Set<String> authorizedReferences = canonical.authorizedReferences().stream()
                .map(com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef::reference)
                .collect(java.util.stream.Collectors.toSet());
        return canonical.repositoryContext() != null
                && canonical.repositoryContext().evidence().stream()
                .anyMatch(item -> passageAuthorized(canonical, item, authorizedReferences));
    }

    private static boolean passageAuthorized(CanonicalEngineeringContext canonical,
            RepositoryEvidence item, Set<String> authorizedReferences) {
        if (item == null || item.content() == null || item.content().passage() == null
                || !"PASSAGE_ADMITTED".equals(item.content().passage().state())
                || item.content().text() == null || item.content().text().isBlank()
                || !authorizedReferences.contains(item.reference())
                || !PASSAGE_KINDS.contains(item.kind())
                || item.provenance() == null
                || item.provenance().originatingFile() == null
                || item.provenance().originatingFile().isBlank()
                || !withinRequestedFiles(canonical, item.provenance().originatingFile())
                || !referenceMatchesPassageSource(item)) return false;
        String trust = canonical.trustByReference().get(item.reference());
        if (!Set.of("TRUSTED", "HUMAN_AUTHORED", "TECHNICAL_EVIDENCE").contains(trust)) {
            return false;
        }
        String revision = canonicalRevisionOrUnknown(canonical);
        return revision.equals(item.content().revision())
                && revision.equals(item.content().passage().revision());
    }

    private static boolean withinRequestedFiles(CanonicalEngineeringContext canonical, String path) {
        if (canonical.requestEcho() == null || canonical.requestEcho().files() == null
                || canonical.requestEcho().files().isEmpty()) return true;
        String normalized = path.replace('\\', '/');
        return canonical.requestEcho().files().stream()
                .filter(Objects::nonNull)
                .map(file -> file.replace('\\', '/'))
                .anyMatch(file -> normalized.equals(file) || normalized.startsWith(file + "/"));
    }

    private static boolean referenceMatchesPassageSource(RepositoryEvidence item) {
        String reference = item.reference();
        String path;
        String sourceId = null;
        String referenceRevision;
        if (reference != null && reference.startsWith("document:")) {
            DocumentReference parsed = DocumentReference.parse(reference);
            if (parsed == null) return false;
            path = parsed.normalizedPath();
            sourceId = parsed.sourceId().toString();
            referenceRevision = parsed.revision();
        } else if (reference != null && reference.startsWith("file:")) {
            int revisionSeparator = reference.lastIndexOf('@');
            if (revisionSeparator <= "file:".length()) return false;
            String identity = reference.substring("file:".length(), revisionSeparator);
            referenceRevision = reference.substring(revisionSeparator + 1);
            int sourceSeparator = identity.indexOf(':');
            if (sourceSeparator > 0) {
                String possibleSourceId = identity.substring(0, sourceSeparator);
                try {
                    sourceId = java.util.UUID.fromString(possibleSourceId).toString();
                    path = identity.substring(sourceSeparator + 1);
                } catch (IllegalArgumentException notSourceQualified) {
                    path = identity;
                }
            } else {
                path = identity;
            }
        } else {
            return false;
        }
        String provenancePath = item.provenance().originatingFile().replace('\\', '/');
        if (!path.replace('\\', '/').equals(provenancePath)
                || !referenceRevision.equals(item.content().revision())) return false;
        return sourceId == null || sourceId.equals(item.provenance().repositoryLocation());
    }

    @SuppressWarnings("unchecked")
    private static Map<String,Object> context(CanonicalEngineeringContext c, ObjectMapper m) {
        Map<String,Object> x = new LinkedHashMap<>();
        x.put("project", m.convertValue(c.projection().project(), Map.class));
        String revision = canonicalRevisionOrUnknown(c);
        Set<String> authorizedReferences = c.authorizedReferences().stream()
                .map(com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef::reference)
                .collect(java.util.stream.Collectors.toSet());
        Set<String> passageReferences = c.repositoryContext() == null ? Set.of()
                : c.repositoryContext().evidence().stream()
                .filter(item -> passageAuthorized(c, item, authorizedReferences))
                .map(RepositoryEvidence::reference)
                .collect(java.util.stream.Collectors.toSet());
        List<Map<String, Object>> sections = c.projection().sections() == null ? List.of()
                : c.projection().sections().stream()
                .map(section -> scrubDuplicatePassageText(
                        (Map<String, Object>) m.convertValue(section, Map.class),
                        passageReferences))
                .toList();
        x.put("sections", sections);
        x.put("repositoryEvidence", c.repositoryContext() == null || c.repositoryContext().evidence() == null
                ? List.of() : c.repositoryContext().evidence().stream()
                .map(evidence -> evidenceSnapshot(evidence, revision, passageReferences, m)).toList());
        x.put("relations", c.relationsByReference());
        return x;
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> scrubDuplicatePassageText(
            Map<String, Object> section,
            Set<String> passageReferences
    ) {
        Object rawEvidence = section.get("evidence");
        if (!(rawEvidence instanceof List<?> evidence)) return section;
        List<Map<String, Object>> compacted = new ArrayList<>();
        for (Object value : evidence) {
            if (!(value instanceof Map<?, ?> map)) continue;
            Map<String, Object> item = new LinkedHashMap<>();
            map.forEach((key, field) -> {
                if (key instanceof String stringKey) item.put(stringKey, field);
            });
            if (passageReferences.contains(item.get("reference"))
                    && item.get("content") instanceof Map<?, ?> rawContent) {
                Map<String, Object> content = new LinkedHashMap<>();
                rawContent.forEach((key, field) -> {
                    if (key instanceof String stringKey && !"text".equals(stringKey)) {
                        content.put(stringKey, field);
                    }
                });
                item.put("content", content);
            }
            compacted.add(item);
        }
        Map<String, Object> result = new LinkedHashMap<>(section);
        result.put("evidence", List.copyOf(compacted));
        return result;
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> evidenceSnapshot(RepositoryEvidence evidence, String revision,
            Set<String> authorizedReferences, ObjectMapper mapper) {
        Map<String, Object> snapshot = new LinkedHashMap<>(mapper.convertValue(evidence, Map.class));
        Object rawContent = snapshot.get("content");
        Map<?, ?> content = rawContent instanceof Map<?, ?> map ? map : null;
        if (content == null || !(content.get("revision") instanceof String)) {
            Map<String, Object> preservedContent = new LinkedHashMap<>();
            if (content != null) {
                content.forEach((key, value) -> {
                    if (key instanceof String stringKey) preservedContent.put(stringKey, value);
                });
            }
            preservedContent.put("revision", revision);
            snapshot.put("content", preservedContent);
        }
        Object rawPassage = content == null ? null : content.get("passage");
        if (rawPassage instanceof Map<?, ?> passage) {
            Map<String, Object> projectedContent = new LinkedHashMap<>();
            content.forEach((key, value) -> {
                if (key instanceof String stringKey) projectedContent.put(stringKey, value);
            });
            boolean admitted = "PASSAGE_ADMITTED".equals(passage.get("state"))
                    && content.get("text") instanceof String text && !text.isBlank();
            if (!admitted || !authorizedReferences.contains(evidence.reference())) {
                projectedContent.put("text", null);
                projectedContent.remove("passage");
                if (admitted) projectedContent.put("reason", "GROUNDING_NOT_AUTHORIZED");
                snapshot.put("content", projectedContent);
                return snapshot;
            }
            String passageRevision = passage.get("revision") instanceof String value
                    ? value : null;
            Object rawProvenance = snapshot.get("provenance");
            Object sourcePath = rawProvenance instanceof Map<?, ?> provenance
                    ? provenance.get("originatingFile") : null;
            if (!revision.equals(passageRevision) || !revision.equals(snapshotContentRevision(snapshot))
                    || !(sourcePath instanceof String path) || path.isBlank()) {
                throw new IllegalArgumentException("Passage source identity is inconsistent");
            }
            Map<String, Object> projectedPassage = new LinkedHashMap<>();
            passage.forEach((key, value) -> {
                if (key instanceof String stringKey) projectedPassage.put(stringKey, value);
            });
            projectedPassage.put("state", "PASSAGE_PROJECTED");
            Object rawStages = projectedPassage.get("stages");
            List<String> stages = rawStages instanceof List<?> list
                    ? list.stream().filter(String.class::isInstance)
                    .map(String.class::cast).collect(java.util.stream.Collectors.toCollection(ArrayList::new))
                    : new ArrayList<>();
            if (!stages.contains("PASSAGE_PROJECTED")) stages.add("PASSAGE_PROJECTED");
            projectedPassage.put("stages", List.copyOf(stages));
            projectedContent.put("passage", projectedPassage);
            snapshot.put("content", projectedContent);
        }
        return snapshot;
    }

    private static String snapshotContentRevision(Map<String, Object> snapshot) {
        Object content = snapshot.get("content");
        return content instanceof Map<?, ?> map && map.get("revision") instanceof String value
                ? value : null;
    }

    private static Map<String,Object> freshness(CanonicalEngineeringContext c, String project,
                                                 ObjectMapper mapper) {
        String revision = canonicalRevisionOrUnknown(c);
        Map<String, Object> result = new LinkedHashMap<>();
        Object rawSummary = c.freshness().get("summary");
        if (rawSummary instanceof Map<?, ?> summary) {
            summary.forEach((key, value) -> {
                if (key instanceof String stringKey) result.put(stringKey, value);
            });
        } else if (rawSummary != null) {
            result.putAll(mapper.convertValue(rawSummary, Map.class));
        }
        // Story 0238: guidance is part of the Core summary, not of the
        // projection contract, which rejects unknown freshness fields.
        result.remove("guidance");
        Object rawState = null;
        if (rawSummary instanceof ProjectFreshnessSummary summary) {
            // The Core aggregation is authoritative; never re-derive it here.
            rawState = summary.status().name();
            result.put("status", rawState);
        }
        if (rawState == null) rawState = result.get("state");
        if (rawState == null) rawState = result.get("status");
        if (rawState == null) rawState = c.freshness().get("status");
        if (rawState == null) {
            if (rawSummary instanceof EngineeringContextFreshness freshness) {
                rawState = freshness.status();
            }
        }
        String status = String.valueOf(rawState == null ? "UNKNOWN" : rawState)
                .toUpperCase(Locale.ROOT);
        if (!Set.of("CURRENT", "FRESH", "STALE", "PARTIALLY_FRESH", "NO_BASELINE",
                "UNKNOWN", "NOT_ESTABLISHED").contains(status)) status = "UNKNOWN";
        result.put("status", result.getOrDefault("status", status));
        result.put("state", contractState(status));
        result.put("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                "project", project, "revision", revision));
        String freshnessRevision = freshnessRevisionOrUnknown(c);
        if (!"UNKNOWN".equals(revision) && !"UNKNOWN".equals(freshnessRevision)
                && !revision.equals(freshnessRevision)) {
            result.put("revisionConsistency", "MISMATCH");
            result.put("revisionMismatch", Map.of("evidenceRevision", revision,
                    "freshnessRevision", freshnessRevision));
        } else {
            result.put("revisionConsistency", "CONSISTENT");
        }
        Object warnings = c.freshness().get("warnings");
        if (warnings != null) result.put("warnings", warnings);
        return result;
    }

    /**
     * Maps a Core freshness status onto the projection contract vocabulary
     * ({@code FRESH, STALE, UNKNOWN, NOT_ESTABLISHED}); {@code status} keeps the
     * precise Core value. PARTIALLY_FRESH means the knowledge baseline is behind
     * the repository, so the knowledge is STALE for an agent.
     */
    static String contractState(String status) {
        return switch (status) {
            case "CURRENT", "FRESH" -> "FRESH";
            case "PARTIALLY_FRESH", "STALE" -> "STALE";
            case "NO_BASELINE", "NOT_ESTABLISHED" -> "NOT_ESTABLISHED";
            default -> "UNKNOWN";
        };
    }

    private static Map<String, Object> executionScope(CanonicalEngineeringContext c, String project,
                                                       String revision) {
        Map<String, Object> scope = new LinkedHashMap<>();
        scope.put("project", project);
        if (c.repositoryContext() != null && c.repositoryContext().revisionScope() != null) {
            var revisionScope = c.repositoryContext().revisionScope();
            scope.put("projectId", revisionScope.projectId());
            scope.put("sourceId", revisionScope.sourceId());
            scope.put("resolvedRevision", revisionScope.resolvedRevision());
            scope.put("revisionSource", revisionScope.revisionSource());
            scope.put("resolutionState", "RESOLVED");
        } else {
            scope.put("resolutionState", "UNKNOWN");
            scope.put("resolvedRevision", "UNKNOWN".equals(revision) ? null : revision);
        }
        return scope;
    }

    private static void validateScopeRevision(CanonicalEngineeringContext c, String revision) {
        if (c.repositoryContext() == null || c.repositoryContext().revisionScope() == null
                || "UNKNOWN".equals(revision)) return;
        String scopedRevision = c.repositoryContext().revisionScope().resolvedRevision();
        if (!revision.equals(scopedRevision)) {
            throw new IllegalArgumentException("Execution scope revision does not match evidence revision");
        }
    }

    /** Returns the sole revision owning the complete evidence snapshot. */
    static String canonicalRevision(CanonicalEngineeringContext c) {
        Set<String> evidenceRevisions = new LinkedHashSet<>();
        if (c.repositoryContext() != null) for (var evidence : c.repositoryContext().evidence()) {
            DocumentReference documentReference = DocumentReference.parse(evidence.reference());
            if (documentReference != null) addRevision(evidenceRevisions, documentReference.revision());
            if (evidence.extractionMetadata() != null) {
                addRevision(evidenceRevisions, evidence.extractionMetadata().get("resolvedRevision"));
            }
            if (evidence.content() != null) addRevision(evidenceRevisions, evidence.content().revision());
            if (evidence.symbols() != null) addRevision(evidenceRevisions, evidence.symbols().revision());
        }
        if (evidenceRevisions.size() > 1) {
            throw new IllegalArgumentException("Evidence snapshot contains mixed project revisions");
        }
        Set<String> freshnessRevisions = new LinkedHashSet<>();
        Object rawFreshness = c.freshness().get("sourceRevision");
        if (rawFreshness == null) {
            Object summary = c.freshness().get("summary");
            if (summary instanceof EngineeringContextFreshness freshness) {
                rawFreshness = freshness.repositoryRevision();
            } else if (summary instanceof ProjectFreshnessSummary freshness) {
                for (var source : freshness.checkedSources()) {
                    if (source.source() != null) {
                        addRevision(freshnessRevisions, source.source().currentRevision());
                    }
                }
            } else if (summary instanceof Map<?, ?> freshness) {
                rawFreshness = freshness.get("repositoryRevision");
            }
        }
        if (rawFreshness instanceof Map<?, ?> source) {
            Object revision = source.get("revision");
            if (revision != null && !(revision instanceof String)) {
                throw new IllegalArgumentException("PROJECT_REVISION identity is invalid");
            }
            addRevision(freshnessRevisions, (String) revision);
        } else if (rawFreshness != null && !(rawFreshness instanceof String)) {
            throw new IllegalArgumentException("PROJECT_REVISION identity is invalid");
        } else {
            addRevision(freshnessRevisions, (String) rawFreshness);
        }
        if (evidenceRevisions.size() == 1) return evidenceRevisions.iterator().next();
        // Freshness is a repository checkpoint, not an evidence revision. When
        // selected evidence has no revision of its own, use the immutable
        // revision already resolved for this execution instead.
        if (c.repositoryContext() != null && c.repositoryContext().revisionScope() != null) {
            return c.repositoryContext().revisionScope().resolvedRevision();
        }
        if (freshnessRevisions.isEmpty()) throw new IllegalArgumentException("PROJECT_REVISION identity is missing");
        if (freshnessRevisions.size() != 1) throw new IllegalArgumentException("Evidence snapshot contains mixed project revisions");
        return freshnessRevisions.iterator().next();
    }

    static String canonicalRevisionOrUnknown(CanonicalEngineeringContext c) {
        try {
            return canonicalRevision(c);
        } catch (IllegalArgumentException exception) {
            String message = exception.getMessage();
            if (message != null && (message.contains("identity is missing")
                    || message.contains("not resolvable"))) {
                return "UNKNOWN";
            }
            throw exception;
        }
    }

    private static String freshnessRevisionOrUnknown(CanonicalEngineeringContext c) {
        Object raw = c.freshness().get("sourceRevision");
        if (raw == null) raw = c.freshness().get("summary");
        if (raw instanceof EngineeringContextFreshness freshness) return valueOrUnknown(freshness.repositoryRevision());
        if (raw instanceof ProjectFreshnessSummary summary) {
            Set<String> revisions = summary.checkedSources().stream()
                    .map(source -> source.source() == null ? null : source.source().currentRevision())
                    .filter(Objects::nonNull).filter(value -> !value.isBlank()).collect(java.util.stream.Collectors.toSet());
            return revisions.size() == 1 ? revisions.iterator().next() : "UNKNOWN";
        }
        if (raw instanceof Map<?, ?> map) {
            Object revision = map.get("revision");
            if (revision == null) revision = map.get("repositoryRevision");
            return revision instanceof String value ? valueOrUnknown(value) : "UNKNOWN";
        }
        return raw instanceof String value ? valueOrUnknown(value) : "UNKNOWN";
    }

    private static String valueOrUnknown(String value) {
        return value == null || value.isBlank() || Set.of("UNKNOWN", "UNSPECIFIED").contains(value)
                ? "UNKNOWN" : value;
    }

    private static void addRevision(Set<String> revisions, String revision) {
        if (revision == null || revision.isBlank()) return;
        if (Set.of("UNKNOWN", "UNSPECIFIED").contains(revision)) {
            throw new IllegalArgumentException("PROJECT_REVISION identity is not resolvable");
        }
        revisions.add(revision);
    }

    private static Map<String,Object> grounding(CanonicalEngineeringContext c) {
        if (c.repositoryContext() == null) throw new IllegalArgumentException("grounding evidence snapshot is required");
        Map<String, com.hopeful117.devlogai.repositorycontext.RepositoryEvidence> evidence = c.repositoryContext().evidence().stream()
                .filter(e -> e.reference() != null).collect(java.util.stream.Collectors.toMap(
                        com.hopeful117.devlogai.repositorycontext.RepositoryEvidence::reference, e -> e, (a,b) -> a));
        List<Map<String,Object>> values = c.authorizedReferences().stream().map(ref -> {
            var item = evidence.get(ref.reference());
            if (item == null || item.provenance() == null || c.provenanceByReference().get(ref.reference()) == null
                    || !Objects.equals(item.provenance(), c.provenanceByReference().get(ref.reference())))
                throw new IllegalArgumentException("grounding reference is not present in the evidence snapshot");
            String trust = c.trustByReference().get(ref.reference());
            if (c.provenanceByReference().get(ref.reference()) == null || trust == null || trust.isBlank()) {
                throw new IllegalArgumentException("grounding provenance and trust are required");
            }
            // ADR-068: typed references contain exactly type/ref/scope.
            // Project and revision identify freshness.sourceRevision only.
            Map<String,Object> typed = Map.of("type", "REPOSITORY_EVIDENCE",
                    "ref", ref.reference(), "scope", "PROJECT_REVISION");
            Map<String,Object> source = new LinkedHashMap<>();
            source.put("resource", ref.resource() == null ? ref.reference() : ref.resource());
                source.put("provenance", c.provenanceByReference().get(ref.reference()));
                source.put("revision", canonicalRevisionOrUnknown(c));
            return Map.of("reference", typed, "source", source,
                    "trust", trust);
        }).toList();
        return Map.of("repositoryEvidence", values);
    }

    private static Map<String,Object> accounting(CanonicalEngineeringContext c) {
        Map<String,Object> a = new LinkedHashMap<>();
        Map<String,Object> raw = c.accounting();
        int candidates = number(raw, "candidateCount");
        int selected = number(raw, "selectedCount");
        int discarded = number(raw, "discardedCount");
        int used = number(raw, "usedTokens");
        int budget = number(raw, "budget");
        a.put("candidateCount", candidates); a.put("selectedCount", selected);
        a.put("discardedCount", discarded); a.put("usedTokens", used);
        if (candidates < 0 || selected < 0 || discarded < 0 || used < 0 || budget < 0) throw new IllegalArgumentException("Accounting values must be non-negative");
        if (used > budget) throw new IllegalArgumentException("Accounting usedTokens exceeds budget");
        a.put("budget", budget); a.put("truncated",
                c.repositoryContext() != null && c.repositoryContext().truncated());
        a.put("measurementUnit", "tokens");
        a.put("measurementStatus", "EXACT");
        Object projectionSize = raw == null ? null : raw.get("serializedProjectionSize");
        if (projectionSize instanceof Number size && size.longValue() >= 0) {
            a.put("serializedProjectionSize", size.longValue());
            a.put("serializedProjectionMeasurementStatus", "EXACT");
        }
        List<Map<String, String>> warnings = c.repositoryContext() == null ? List.of() : c.repositoryContext().warnings().stream().map(value -> Map.of("code", "CONTEXT_WARNING", "message", value)).sorted(Comparator.comparing((Map<String, String> value) -> value.get("code")).thenComparing(value -> value.get("message"))).toList();
        a.put("warnings", warnings);
        return a;
    }

    private static int number(Map<String,Object> raw, String key) {
        if (raw == null || !raw.containsKey(key) || raw.get(key) == null) throw new IllegalArgumentException("Accounting value is required: " + key);
        Object value = raw.get(key);
        if (!(value instanceof Number n) || value instanceof Float || value instanceof Double)
            throw new IllegalArgumentException("Accounting value must be a non-negative representable integer: " + key);
        try {
            java.math.BigInteger integer = new java.math.BigDecimal(n.toString()).toBigIntegerExact();
            if (integer.signum() < 0 || integer.compareTo(java.math.BigInteger.valueOf(Integer.MAX_VALUE)) > 0)
                throw new IllegalArgumentException("Accounting value must be a non-negative representable integer: " + key);
            return integer.intValueExact();
        } catch (NumberFormatException | ArithmeticException ex) {
            throw new IllegalArgumentException("Accounting value must be a non-negative representable integer: " + key);
        }
    }

    private static String requireDigest(String value, String name) {
        if (value == null || !value.matches("[0-9a-f]{64}")) throw new IllegalArgumentException(name + " must be lowercase SHA-256");
        return value;
    }

    private static String projectionDigest(Map<String,Object> result, ObjectMapper mapper) {
        Map<String,Object> identity = new LinkedHashMap<>(result);
        identity.remove("projectionDigest");
        return CanonicalContextDigest.calculate(identity);
    }
}
