package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult;

import java.util.Map;
import java.util.LinkedHashMap;
import java.util.HashSet;
import java.util.Set;
import java.util.Objects;

/** Coordinates authoritative validation of the structured Story Context result. */
public final class StoryContextResultValidator {
    private StoryContextResultValidator() { }

    public static StoryContextAnalysisResult validate(StoryContextAnalysisResult result, AiTask task) {
        @SuppressWarnings("unchecked")
        Map<String, Object> groundingContract = effectiveGroundingContract(task);

        Set<String> allowedRefSet = AnalyzeStoryContextUseCase.allowedGroundingReferences(groundingContract, task);
        Map<String, String> resourceByReference = groundingResources(groundingContract);
        String expectedDigest = task.getContextDigest();
        String actualDigest = result.provenance().contextDigest();
        if (expectedDigest != null && !expectedDigest.equals(actualDigest)) {
            throw new IllegalStateException("Context digest mismatch: expected " + expectedDigest + ", got " + actualDigest);
        }

        boolean hasFindings = !result.architectureFindings().isEmpty()
                || !result.decisionFindings().isEmpty()
                || !result.evidenceFindings().isEmpty()
                || !result.historicalContext().isEmpty()
                || !result.constraintFindings().isEmpty()
                || !result.impactedComponentFindings().isEmpty();
        boolean hasObjective = result.objectiveUnderstanding() != null
                && !result.objectiveUnderstanding().summary().isBlank();
        boolean hasGrounding = result.objectiveUnderstanding() != null
                && result.objectiveUnderstanding().grounding() != null;
        if (!hasFindings && !hasObjective && !hasGrounding) {
            throw new IllegalStateException(
                    "Analysis result is fully empty: no findings, no objective summary, "
                    + "and no grounding metadata. "
                    + "The AI engine could not produce a substantive response.");
        }

        validateObjectiveUnderstanding(result.objectiveUnderstanding(), allowedRefSet);
        validateClaimSupport(
                result.objectiveUnderstanding().grounding(),
                allowedRefSet,
                "objectiveUnderstanding");
        AnalyzeStoryContextUseCase.validateGroundedFindings(result.architectureFindings(), allowedRefSet, true);
        AnalyzeStoryContextUseCase.validateGroundedFindings(result.decisionFindings(), allowedRefSet, true);
        AnalyzeStoryContextUseCase.validateGroundedFindings(result.evidenceFindings(), allowedRefSet, false);
        AnalyzeStoryContextUseCase.validateGroundedFindings(result.historicalContext(), allowedRefSet, true);
        AnalyzeStoryContextUseCase.validateGroundedFindings(result.constraintFindings(), allowedRefSet, false);
        AnalyzeStoryContextUseCase.validateGroundedFindings(result.impactedComponentFindings(), allowedRefSet, true);
        validateFindingClaimSupport(result.architectureFindings(), allowedRefSet, "architectureFindings");
        validateFindingClaimSupport(result.decisionFindings(), allowedRefSet, "decisionFindings");
        validateFindingClaimSupport(result.evidenceFindings(), allowedRefSet, "evidenceFindings");
        validateFindingClaimSupport(result.historicalContext(), allowedRefSet, "historicalContext");
        validateFindingClaimSupport(result.constraintFindings(), allowedRefSet, "constraintFindings");
        validateFindingClaimSupport(result.impactedComponentFindings(), allowedRefSet, "impactedComponentFindings");
        validateImplementationPreparation(result.implementationPreparation(), allowedRefSet, resourceByReference);

        if ("V2".equals(groundingContract.get("causalContractVersion"))) {
            result = AnalyzeStoryContextUseCase.validateV2CausalAssessment(result, task, groundingContract);
        } else {
            AnalyzeStoryContextUseCase.validateCausalClaims(result.causalClaims(), allowedRefSet, groundingContract);
        }

        for (StoryContextAnalysisResult.Uncertainty uncertainty : result.uncertainties()) {
            for (EvidenceRef evidenceRef : uncertainty.relatedEvidence()) {
                if (!allowedRefSet.contains(evidenceRef.reference())) {
                    throw new IllegalStateException(
                            "Uncertainty references unauthorized evidence: " + evidenceRef.reference());
                }
            }
        }
        validateOutputClassification(result);
        for (StoryContextAnalysisResult.OutputClassification.ClassificationEntry entry
                : result.outputClassification().entries()) {
            if (!Set.of("FACTUAL_EXTRACTION", "AI_INTERPRETATION", "RECOMMENDATION")
                    .contains(entry.classification().name())) {
                throw new IllegalStateException("Invalid output classification: " + entry.classification());
            }
        }
            if (!Set.of("HIGH", "MEDIUM", "LOW").contains(result.confidence().name())) {
            throw new IllegalStateException("Invalid confidence level: " + result.confidence());
        }
        return result;
    }

    @SuppressWarnings("unchecked")
    static Map<String, Object> effectiveGroundingContract(AiTask task) {
        Map<String, Object> initial = task.getContextSnapshot() != null
                && task.getContextSnapshot().get("groundingContract") instanceof Map<?, ?> contract
                ? new LinkedHashMap<>((Map<String, Object>) contract) : new LinkedHashMap<>();
        Object rawInitialEntries = initial.get("allowedGroundingReferences");
        if (!(rawInitialEntries instanceof java.util.List<?> initialEntries)) return initial;
        Map<String, Map<String, Object>> byReference = new LinkedHashMap<>();
        for (Object raw : initialEntries) {
            if (raw instanceof Map<?, ?> item && item.get("ref") instanceof String ref) {
                byReference.put(ref, new LinkedHashMap<>((Map<String, Object>) item));
            }
        }
        if (task.getInvestigationState() == null
                || !(task.getInvestigationState().get("actions") instanceof java.util.List<?> actions)) {
            return initial;
        }
        Object scopeValue = task.getContextSnapshot().get("scope");
        Map<?, ?> scope = scopeValue instanceof Map<?, ?> value ? value : Map.of();
        String expectedProject = scope.get("projectSlug") instanceof String value ? value : null;
        String revisionValue = scope.get("revision") instanceof String value ? value : null;
        if (revisionValue == null && task.getSelectedKnowledgeSnapshot() != null
                && task.getSelectedKnowledgeSnapshot().get("freshness") instanceof Map<?, ?> freshness
                && freshness.get("sourceRevision") instanceof Map<?, ?> source
                && source.get("revision") instanceof String revision) {
            revisionValue = revision;
        }
        final String expectedRevision = revisionValue;
        for (Object rawAction : actions) {
            if (!(rawAction instanceof Map<?, ?> action)
                    || !"RESULTS".equals(action.get("outcome"))
                    || !Objects.equals(expectedProject, action.get("projectSlug"))
                    || !Objects.equals(expectedRevision, action.get("revision"))
                    || !(action.get("result") instanceof Map<?, ?> result)
                    || !"RESULTS".equals(result.get("outcome"))
                    || !Objects.equals(expectedProject, result.get("projectSlug"))
                    || !Objects.equals(expectedRevision, result.get("revision"))
                    || !Objects.equals(action.get("actionId"), result.get("actionId"))
                    || !(result.get("groundingContract") instanceof Map<?, ?> dynamicContract)
                    || !(dynamicContract.get("allowedGroundingReferences") instanceof java.util.List<?> additions)
                    || !(result.get("evidence") instanceof java.util.List<?> evidenceItems)) continue;
            for (Object rawEntry : additions) {
                if (!(rawEntry instanceof Map<?, ?> entry)
                        || !(entry.get("ref") instanceof String ref)
                        || byReference.containsKey(ref)
                        || !"REPOSITORY_EVIDENCE".equals(entry.get("type"))
                        || !"PROJECT_REVISION".equals(entry.get("scope"))
                        || !Objects.equals(expectedProject, entry.get("project"))
                        || !Objects.equals(expectedRevision, entry.get("revision"))
                        || !Boolean.TRUE.equals(entry.get("citable"))) continue;
                boolean backedByActionEvidence = evidenceItems.stream().anyMatch(rawEvidence -> {
                    if (!(rawEvidence instanceof Map<?, ?> evidence)) return false;
                    Object provenance = entry.get("provenance");
                    return Objects.equals(ref, evidence.get("reference"))
                            && Boolean.TRUE.equals(evidence.get("citable"))
                            && Objects.equals(expectedRevision, evidence.get("revision"))
                            && Objects.equals(entry.get("resource"), evidence.get("path"))
                            && Objects.equals(ref, entry.get("coreReference"))
                            && Objects.equals(ref, entry.get("taskReference"))
                            && Objects.equals(entry.get("trust"), evidence.get("trustTier"))
                            && provenance instanceof Map<?, ?> source
                            && Objects.equals(source.get("sourceType"), evidence.get("sourceType"))
                            && Objects.equals(source.get("originatingFile"), evidence.get("path"))
                            && Objects.equals(source.get("identifier"), evidence.get("identifier"));
                });
                if (backedByActionEvidence) byReference.put(ref, new LinkedHashMap<>((Map<String, Object>) entry));
            }
        }
        if (byReference.size() > 100) throw new IllegalStateException("Dynamic grounding reference capacity exceeded");
        initial.put("allowedGroundingReferences", new java.util.ArrayList<>(byReference.values()));
        return initial;
    }

    private static void validateOutputClassification(StoryContextAnalysisResult result) {
        Map<String, StoryContextAnalysisResult.GroundingMetadata> groundingByReference = new LinkedHashMap<>();
        if (result.objectiveUnderstanding() != null
                && result.objectiveUnderstanding().grounding() != null) {
            groundingByReference.put("objectiveUnderstanding", result.objectiveUnderstanding().grounding());
        }
        addGroundings(groundingByReference, "architectureFindings", result.architectureFindings());
        addGroundings(groundingByReference, "decisionFindings", result.decisionFindings());
        addGroundings(groundingByReference, "evidenceFindings", result.evidenceFindings());
        addGroundings(groundingByReference, "historicalContext", result.historicalContext());
        addGroundings(groundingByReference, "constraintFindings", result.constraintFindings());
        addGroundings(groundingByReference, "impactedComponentFindings", result.impactedComponentFindings());

        Set<String> classifiedReferences = new HashSet<>();
        for (StoryContextAnalysisResult.OutputClassification.ClassificationEntry entry
                : result.outputClassification().entries()) {
            if (!classifiedReferences.add(entry.findingReference())) {
                throw new IllegalStateException(
                        "Output classification contains duplicate item: " + entry.findingReference());
            }
            StoryContextAnalysisResult.GroundingMetadata grounding = groundingByReference.get(entry.findingReference());
            if (grounding == null) {
                throw new IllegalStateException(
                        "Output classification references unknown item: " + entry.findingReference());
            }
            if (!entry.classification().name().equals(grounding.classification())
                    || entry.grounded() != grounding.grounded()) {
                throw new IllegalStateException(
                        "Output classification disagrees with grounding: " + entry.findingReference());
            }
        }
        if (!classifiedReferences.containsAll(groundingByReference.keySet())) {
            Set<String> missing = new HashSet<>(groundingByReference.keySet());
            missing.removeAll(classifiedReferences);
            throw new IllegalStateException("Output classification omits items: " + missing);
        }
    }

    private static void addGroundings(
            Map<String, StoryContextAnalysisResult.GroundingMetadata> target,
            String field,
            java.util.List<? extends Object> findings) {
        for (int index = 0; index < findings.size(); index++) {
            Object finding = findings.get(index);
            try {
                Object grounding = finding.getClass().getMethod("grounding").invoke(finding);
                target.put(field + "[" + index + "]",
                        (StoryContextAnalysisResult.GroundingMetadata) grounding);
            } catch (ReflectiveOperationException exception) {
                throw new IllegalStateException("Unable to inspect output classification target", exception);
            }
        }
    }

    private static void validateFindingClaimSupport(
            java.util.List<? extends Record> findings,
            Set<String> allowedRefSet,
            String field) {
        for (int index = 0; index < findings.size(); index++) {
            try {
                Object grounding = findings.get(index).getClass().getMethod("grounding").invoke(findings.get(index));
                validateClaimSupport(
                        (StoryContextAnalysisResult.GroundingMetadata) grounding,
                        allowedRefSet,
                        field + "[" + index + "]");
            } catch (ReflectiveOperationException exception) {
                throw new IllegalStateException("Unable to validate claim support for " + field, exception);
            }
        }
    }

    static void validateClaimSupport(
            StoryContextAnalysisResult.GroundingMetadata grounding,
            Set<String> allowedRefSet,
            String owner) {
        if (grounding == null) return;
        for (StoryContextAnalysisResult.ClaimSupport claimSupport : grounding.claimSupport()) {
            if (claimSupport == null
                    || claimSupport.claim() == null
                    || claimSupport.claim().isBlank()
                    || claimSupport.claim().length() > 2000) {
                throw new IllegalStateException("Claim support for " + owner + " requires a bounded non-empty claim");
            }
            if (claimSupport.classification() == null
                    || !Set.of("FACTUAL_EXTRACTION", "AI_INTERPRETATION", "RECOMMENDATION")
                    .contains(claimSupport.classification())) {
                throw new IllegalStateException("Claim support for " + owner + " has invalid classification");
            }
            if (claimSupport.status() == null) {
                throw new IllegalStateException("Claim support for " + owner + " requires a status");
            }
            boolean requiresReferences = claimSupport.status() != StoryContextAnalysisResult.ClaimSupportStatus.NOT_ESTABLISHED;
            boolean requiresQualification = claimSupport.status() != StoryContextAnalysisResult.ClaimSupportStatus.SUPPORTED;
            if (requiresReferences && claimSupport.evidenceReferences().isEmpty()) {
                throw new IllegalStateException(
                        claimSupport.status() + " claim support for " + owner + " requires evidence references");
            }
            if (requiresQualification
                    && (claimSupport.qualification() == null
                    || claimSupport.qualification().isBlank()
                    || claimSupport.qualification().length() > 2000)) {
                throw new IllegalStateException(
                        claimSupport.status() + " claim support for " + owner
                                + " requires a bounded non-empty qualification");
            }
            if (!requiresQualification && claimSupport.qualification() != null
                    && claimSupport.qualification().length() > 2000) {
                throw new IllegalStateException("Claim support qualification for " + owner + " exceeds 2000 characters");
            }
            for (EvidenceRef evidenceRef : claimSupport.evidenceReferences()) {
                if (evidenceRef == null || !allowedRefSet.contains(evidenceRef.reference())) {
                    throw new IllegalStateException(
                            "Claim support for " + owner + " references unauthorized evidence: "
                                    + (evidenceRef == null ? "null" : evidenceRef.reference()));
                }
            }
        }
    }

    static void validateObjectiveUnderstanding(
            StoryContextAnalysisResult.ObjectiveUnderstanding objective,
            Set<String> allowedRefSet) {
        if (objective == null) {
            throw new IllegalStateException("Objective understanding is required");
        }
        if (objective.grounding() == null) {
            if (!objective.summary().isBlank()) {
                throw new IllegalStateException(
                        "Objective understanding summary requires grounding metadata");
            }
            return;
        }
        String classification = objective.grounding().classification();
        if (!Set.of("FACTUAL_EXTRACTION", "AI_INTERPRETATION", "RECOMMENDATION")
                .contains(classification)) {
            throw new IllegalStateException("Invalid objective understanding classification: " + classification);
        }
        for (EvidenceRef evidenceRef : objective.grounding().evidenceReferences()) {
            if (!allowedRefSet.contains(evidenceRef.reference())) {
                throw new IllegalStateException(
                        "Objective understanding references unauthorized evidence: " + evidenceRef.reference());
            }
        }
        if (objective.summary().isBlank()) return;
        boolean requiresEvidence = Set.of("FACTUAL_EXTRACTION", "AI_INTERPRETATION")
                .contains(classification);
        if (requiresEvidence && (!objective.grounding().grounded()
                || objective.grounding().evidenceReferences().isEmpty())) {
            throw new IllegalStateException(
                    "Objective understanding factual or interpretative summary must be grounded");
        }
        if (objective.grounding().grounded()
                && objective.grounding().evidenceReferences().isEmpty()) {
            throw new IllegalStateException(
                    "Grounded objective understanding requires evidence references");
        }
    }

    static void validateImplementationPreparation(
            StoryContextAnalysisResult.ImplementationPreparation preparation,
            Set<String> allowedRefSet) {
        validateImplementationPreparation(preparation, allowedRefSet, Map.of());
    }

    static void validateImplementationPreparation(
            StoryContextAnalysisResult.ImplementationPreparation preparation,
            Set<String> allowedRefSet,
            Map<String, String> resourceByReference) {
        for (StoryContextAnalysisResult.ImplementationFile item : preparation.affectedFiles()) {
            validatePreparationEvidence(item.evidenceReferences(), allowedRefSet, "affected file " + item.path());
            boolean supported = item.evidenceReferences().stream().anyMatch(reference ->
                    item.path().equals(reference.reference())
                            || item.path().equals(reference.resource())
                            || (reference.resource() != null && reference.resource().endsWith("/" + item.path()))
                            || item.path().equals(resourceByReference.get(reference.reference()))
                            || (resourceByReference.get(reference.reference()) != null
                            && resourceByReference.get(reference.reference()).endsWith("/" + item.path())));
            if (!supported) {
                throw new IllegalStateException("Affected file is not supported by cited evidence: " + item.path());
            }
        }
        for (StoryContextAnalysisResult.ImplementationConstraint item : preparation.constraints()) {
            validatePreparationEvidence(item.evidenceReferences(), allowedRefSet, "constraint");
        }
        for (StoryContextAnalysisResult.ImplementationTestPlanItem item : preparation.testPlan()) {
            validatePreparationEvidence(item.evidenceReferences(), allowedRefSet, "test plan " + item.target());
        }
    }

    private static Map<String, String> groundingResources(Map<String, Object> groundingContract) {
        Map<String, String> resources = new LinkedHashMap<>();
        Object raw = groundingContract.get("allowedGroundingReferences");
        if (!(raw instanceof Iterable<?> entries)) return resources;
        for (Object entry : entries) {
            if (!(entry instanceof Map<?, ?> map)) continue;
            Object reference = map.get("ref");
            Object resource = map.get("resource");
            if (reference instanceof String ref && resource instanceof String path && !path.isBlank()) {
                resources.put(ref, path);
            }
        }
        return resources;
    }

    private static void validatePreparationEvidence(
            java.util.List<EvidenceRef> references,
            Set<String> allowedRefSet,
            String itemDescription) {
        if (references.isEmpty()) {
            throw new IllegalStateException("Implementation preparation item is ungrounded: " + itemDescription);
        }
        for (EvidenceRef evidenceRef : references) {
            if (!allowedRefSet.contains(evidenceRef.reference())) {
                throw new IllegalStateException(
                        "Implementation preparation references unauthorized evidence: " + evidenceRef.reference());
            }
        }
    }
}
