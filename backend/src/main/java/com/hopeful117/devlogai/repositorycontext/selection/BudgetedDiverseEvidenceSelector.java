package com.hopeful117.devlogai.repositorycontext.selection;

import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidencePrecisionPolicy;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

@Component
public class BudgetedDiverseEvidenceSelector implements EvidenceSelector {

    private static final Set<String> KNOWLEDGE_KINDS = Set.of(
            "INSIGHT", "ENGINEERING_STORY", "DECISION", "ARTIFACT",
            "MILESTONE", "CHALLENGE", "ENGINEERING_EVENT", "FACT",
            "OBSERVATION");

    private static final Set<String> CORE_KNOWLEDGE_GUARANTEED_KINDS =
            Set.of("INSIGHT", "DECISION", "ENGINEERING_EVENT", "ENGINEERING_STORY");

    private static final int CORE_KNOWLEDGE_MINIMUM_FLOOR = 10;

    private static final String ADR_DOCUMENT = "ADR_DOCUMENT";
    private static final String STORY_DOCUMENT = "STORY_DOCUMENT";
    /** Story 0330: admission order of the document floor, one entry per guaranteed place. */
    private static final List<String> DOCUMENT_FLOOR =
            List.of(ADR_DOCUMENT, STORY_DOCUMENT, ADR_DOCUMENT);
    /** Story 0330: documents reserved by the floor use at most this fraction of the token budget. */
    private static final int DOCUMENT_FLOOR_TOKEN_DIVISOR = 3;

    @Override
    public SelectionResult select(List<RepositoryEvidence> ranked, ContextRequest request) {
        Deduplication deduplication = deduplicate(ranked, request);
        List<RepositoryEvidence> candidates = deduplication.unique();
        EvidencePrecisionPolicy policy = request.contextPlan().precisionPolicy();
        SelectionState state = new SelectionState(
                kindAllowance(candidates, request, policy),
                maximumCategoryItems(request, policy));

        selectExplicitDocumentaryStory(candidates, request, state);
        boolean questionAware = request.question() != null && !request.question().isBlank();
        if (questionAware) selectCoreKnowledgeFloor(candidates, request, state);
        selectRequestedFiles(candidates, request, state, questionAware);
        if (questionAware) selectDocumentFloor(candidates, request, policy, state);
        selectDiverseEvidence(candidates, request, policy, state);
        if (!questionAware) selectCoreKnowledgeFloor(candidates, request, state);
        selectKnowledgeFloor(candidates, request, policy, state);
        selectRelevantTechnicalFiles(candidates, request, policy, state);
        for (RepositoryEvidence candidate : candidates)
            if (!state.selectedReferences.contains(candidate.reference()))
                selectOrdinary(candidate, request, policy, state);

        List<RepositoryContext.SelectionDecision> decisions = new ArrayList<>();
        candidates.forEach(candidate -> decisions.add(decision(candidate, state)));
        deduplication.duplicates().forEach(candidate -> decisions.add(
                new RepositoryContext.SelectionDecision(candidate.reference(), false,
                        "DUPLICATE_REFERENCE", candidate.relevanceScore(),
                        candidate.estimatedTokens())));
        return new SelectionResult(state.selected, decisions, state.usedTokens);
    }

    private void selectExplicitDocumentaryStory(List<RepositoryEvidence> candidates,
            ContextRequest request, SelectionState state) {
        if (!request.documentaryStrict() || request.revisionScope() == null
                || request.revisionScope().storyId() == null) return;
        String id = request.revisionScope().storyId().toString();
        RepositoryEvidence canonical = candidates.stream()
                .filter(value -> isExplicitCanonicalStory(value, id))
                .findFirst().orElse(null);
        if (canonical != null && !categoryCeilingReached(canonical, state)
                && fits(canonical, state, request)) {
            add(canonical, "SELECTED_BY_EXPLICIT_DOCUMENTARY_STORY", state);
        }
    }

    /**
     * Story 0330: repository documents have no other reserved place. Their
     * collector already admits a few of them for the question, then every
     * reserved pass fills the item budget before the ordinary rank pass reaches
     * them. Guarantees up to two ADR documents and one Story document that clear
     * the relevance, category, item and token gates. Documents already selected
     * count towards these places and towards the token bound.
     */
    private void selectDocumentFloor(List<RepositoryEvidence> candidates,
            ContextRequest request, EvidencePrecisionPolicy policy, SelectionState state) {
        int tokenBound = request.budget().maximumTokens() / DOCUMENT_FLOOR_TOKEN_DIVISOR;
        int documentTokens = state.selected.stream()
                .filter(value -> DOCUMENT_FLOOR.contains(value.kind()))
                .mapToInt(RepositoryEvidence::estimatedTokens).sum();
        Map<String, Integer> places = new HashMap<>();
        for (String kind : DOCUMENT_FLOOR) {
            int place = places.merge(kind, 1, Integer::sum);
            if (state.kindCounts.getOrDefault(kind, 0) >= place) continue;
            int remaining = tokenBound - documentTokens;
            RepositoryEvidence candidate = candidates.stream()
                    .filter(value -> value.kind().equals(kind))
                    .filter(value -> !state.selectedReferences.contains(value.reference()))
                    .filter(value -> value.relevanceScore() >= policy.minimumRelevanceScore())
                    .filter(value -> value.estimatedTokens() <= remaining)
                    .filter(value -> !categoryCeilingReached(value, state))
                    .filter(value -> fits(value, state, request))
                    .findFirst().orElse(null);
            if (candidate == null) continue;
            add(candidate, "SELECTED_BY_DOCUMENT_FLOOR", state);
            documentTokens += candidate.estimatedTokens();
        }
    }

    private void selectRequestedFiles(List<RepositoryEvidence> candidates,
            ContextRequest request, SelectionState state, boolean questionAware) {
        if (request.guidance() == null || request.guidance().priorities().isEmpty()) return;
        List<String> requested = request.guidance().priorities();
        List<RepositoryEvidence> requestedCandidates = candidates.stream()
                .filter(candidate -> matchesRequestedFile(candidate, requested)).toList();
        if (questionAware) {
            Set<String> normalized = requested.stream().map(value -> value.replace('\\', '/'))
                    .collect(java.util.stream.Collectors.toSet());
            requestedCandidates = requestedCandidates.stream()
                    .sorted(Comparator.comparing((RepositoryEvidence value) ->
                            !normalized.contains(value.provenance().originatingFile().replace('\\', '/')))
                            .thenComparing((left, right) -> {
                                if (!normalized.contains(left.provenance().originatingFile().replace('\\', '/'))) return 0;
                                int relevance = Integer.compare(right.relevanceScore(), left.relevanceScore());
                                return relevance != 0 ? relevance : left.reference().compareTo(right.reference());
                            }))
                    .toList();
        }
        for (RepositoryEvidence candidate : requestedCandidates) {
            if (state.selectedReferences.contains(candidate.reference())) continue;
            if (categoryCeilingReached(candidate, state)
                    || !fits(candidate, state, request)) continue;
            add(candidate, "SELECTED_BY_REQUESTED_FILE", state);
        }
    }

    private boolean matchesRequestedFile(RepositoryEvidence candidate,
            List<String> requestedFiles) {
        if (candidate.provenance() == null
                || candidate.provenance().originatingFile() == null) return false;
        String originatingFile = candidate.provenance().originatingFile().replace('\\', '/');
        return requestedFiles.stream().map(value -> value.replace('\\', '/'))
                .anyMatch(requested -> originatingFile.equals(requested)
                        || originatingFile.startsWith(requested + "/"));
    }

    private void selectDiverseEvidence(List<RepositoryEvidence> candidates,
            ContextRequest request, EvidencePrecisionPolicy policy, SelectionState state) {
        Set<RepositoryContextLayer> represented = new HashSet<>();
        for (RepositoryContextLayer preferred : request.contextPlan().preferredLayers()) {
            if (represented.size() >= request.contextPlan().minimumDiverseLayers()) break;
            RepositoryEvidence candidate = candidates.stream()
                    .filter(value -> value.layer() == preferred)
                    .filter(value -> !state.selectedReferences.contains(value.reference()))
                    .filter(value -> value.relevanceScore() >= policy.minimumRelevanceScore())
                    .filter(value -> categoryEligible(value, policy, state))
                    .filter(value -> fits(value, state, request))
                    .findFirst().orElse(null);
            if (candidate != null) {
                add(candidate, "SELECTED_BY_DIVERSITY", state);
                represented.add(candidate.layer());
            }
        }
    }

    /**
     * Unconditional CORE_KNOWLEDGE floor: guarantees a minimum of
     * {@value #CORE_KNOWLEDGE_MINIMUM_FLOOR} CORE_KNOWLEDGE-sourced Insights,
     * Decisions, EngineeringEvents and Stories are admitted regardless of
     * relevance score. A focused file scope lowers relevance scores for
     * knowledge items below the precision-policy gate, starving them from the
     * ordinary floor. This pass runs before that gate to prevent cascading
     * grounding failures (F1 / F2 from qualitative evaluation 2026-11-24).
     */
    private void selectCoreKnowledgeFloor(List<RepositoryEvidence> candidates,
            ContextRequest request, SelectionState state) {
        int reserved = 0;
        for (RepositoryEvidence candidate : candidates) {
            if (reserved >= CORE_KNOWLEDGE_MINIMUM_FLOOR) return;
            if (candidate.provenance() == null) continue;
            if (!"CORE_KNOWLEDGE".equals(candidate.provenance().sourceType())) continue;
            if (!CORE_KNOWLEDGE_GUARANTEED_KINDS.contains(candidate.kind())) continue;
            if (state.selectedReferences.contains(candidate.reference())) continue;
            if (!fits(candidate, state, request)) return;
            add(candidate, "SELECTED_BY_CORE_KNOWLEDGE_FLOOR", state);
            reserved++;
        }
    }

    /**
     * Availability-aware knowledge floors (ADR-063 category-aware
     * composition): abundant Git evidence must not starve trusted/project
     * knowledge. Reserves at most ~10% of the item budget (clamped to
     * [2,8]) for knowledge-kind candidates that clear every existing gate
     * (relevance, kind share, item and token budgets). Fewer eligible
     * candidates leave the unused capacity to the ordinary rank pass;
     * irrelevant knowledge is never selected merely to satisfy a floor.
     */
    private void selectKnowledgeFloor(List<RepositoryEvidence> candidates,
            ContextRequest request, EvidencePrecisionPolicy policy,
            SelectionState state) {
        int floor = Math.max(2, Math.min(8,
                request.budget().maximumEvidenceItems() / 10));
        int reserved = 0;
        for (RepositoryEvidence candidate : candidates) {
            if (reserved >= floor) return;
            if (!KNOWLEDGE_KINDS.contains(candidate.kind())) continue;
            if (state.selectedReferences.contains(candidate.reference())) continue;
            if (candidate.relevanceScore() < policy.minimumRelevanceScore()) continue;
            if (!categoryEligible(candidate, policy, state))
                continue;
            if (categoryCeilingReached(candidate, state))
                continue;
            if (state.selected.size() >= request.budget().maximumEvidenceItems())
                return;
            if (state.usedTokens + candidate.estimatedTokens()
                    > request.budget().maximumTokens()) return;
            add(candidate, "SELECTED_BY_CATEGORY_FLOOR", state);
            reserved++;
        }
    }

    /**
     * In profiles that prefer repository source ahead of history, admit the
     * relevant direct files before the ordinary rank pass can exhaust the item
     * budget on summaries. This is candidate-driven, not a fixed quota: every
     * file must clear the existing relevance, kind/category concentration,
     * item and token gates. Historical-first profiles retain the ordinary
     * ranking order.
     */
    private void selectRelevantTechnicalFiles(List<RepositoryEvidence> candidates,
            ContextRequest request, EvidencePrecisionPolicy policy, SelectionState state) {
        if (candidates.size() <= request.budget().maximumEvidenceItems()) return;
        List<RepositoryContextLayer> preferred = request.contextPlan().preferredLayers();
        int sourcePosition = preferred.indexOf(RepositoryContextLayer.RELATED_SOURCE_CODE);
        if (sourcePosition < 0 || !preferred.stream()
                .filter(layer -> layer == RepositoryContextLayer.GIT_HISTORY
                        || layer == RepositoryContextLayer.COMMIT_DIFF)
                .allMatch(layer -> sourcePosition < preferred.indexOf(layer))) return;

        for (RepositoryEvidence candidate : candidates) {
            if (candidate.layer() != RepositoryContextLayer.RELATED_SOURCE_CODE
                    || !Set.of("SOURCE_FILE", "TEST_FILE").contains(candidate.kind())
                    || state.selectedReferences.contains(candidate.reference())
                    || candidate.relevanceScore() < policy.minimumRelevanceScore()
                    || !categoryEligible(candidate, policy, state)
                    || categoryCeilingReached(candidate, state)
                    || !fits(candidate, state, request)) continue;
            add(candidate, "SELECTED_BY_RELEVANT_TECHNICAL_EVIDENCE", state);
        }
    }

    private void selectOrdinary(RepositoryEvidence candidate, ContextRequest request,
            EvidencePrecisionPolicy policy, SelectionState state) {
        if (candidate.relevanceScore() < policy.minimumRelevanceScore()) {
            state.reasons.put(candidate.reference(), "INSUFFICIENT_RELEVANCE");
            return;
        }
        if (!categoryEligible(candidate, policy, state)) {
            state.reasons.put(candidate.reference(), "CATEGORY_CONCENTRATION_LIMIT");
            return;
        }
        if (categoryCeilingReached(candidate, state)) {
            state.reasons.put(candidate.reference(), "CATEGORY_CONCENTRATION_LIMIT");
            return;
        }
        if (state.selected.size() >= request.budget().maximumEvidenceItems()) {
            state.reasons.put(candidate.reference(), "EVIDENCE_ITEM_BUDGET_EXCEEDED");
            return;
        }
        if (state.usedTokens + candidate.estimatedTokens()
                > request.budget().maximumTokens()) {
            state.reasons.put(candidate.reference(), "TOKEN_BUDGET_EXCEEDED");
            return;
        }
        boolean overflow = state.kindCounts.getOrDefault(candidate.kind(), 0)
                >= state.kindAllowance;
        add(candidate, overflow ? "SELECTED_BY_STRONG_RELEVANCE"
                : "SELECTED_BY_RANK", state);
    }

    private boolean categoryEligible(RepositoryEvidence candidate,
            EvidencePrecisionPolicy policy, SelectionState state) {
        return state.kindCounts.getOrDefault(candidate.kind(), 0) < state.kindAllowance
                || candidate.relevanceScore() >= policy.strongRelevanceScore();
    }

    private boolean categoryCeilingReached(RepositoryEvidence candidate,
            SelectionState state) {
        return state.kindCounts.getOrDefault(candidate.kind(), 0)
                >= state.maximumCategoryItems;
    }

    private boolean fits(RepositoryEvidence candidate, SelectionState state,
            ContextRequest request) {
        return state.selected.size() < request.budget().maximumEvidenceItems()
                && state.usedTokens + candidate.estimatedTokens()
                <= request.budget().maximumTokens();
    }

    private void add(RepositoryEvidence candidate, String reason, SelectionState state) {
        state.selected.add(candidate);
        state.selectedReferences.add(candidate.reference());
        state.kindCounts.merge(candidate.kind(), 1, Integer::sum);
        state.usedTokens += candidate.estimatedTokens();
        state.reasons.put(candidate.reference(), reason);
    }

    private RepositoryContext.SelectionDecision decision(
            RepositoryEvidence candidate, SelectionState state) {
        return new RepositoryContext.SelectionDecision(candidate.reference(),
                state.selectedReferences.contains(candidate.reference()),
                state.reasons.getOrDefault(candidate.reference(), "NOT_SELECTED"),
                candidate.relevanceScore(), candidate.estimatedTokens());
    }

    private int kindAllowance(List<RepositoryEvidence> candidates, ContextRequest request,
            EvidencePrecisionPolicy policy) {
        int capacity = Math.min(candidates.size(), request.budget().maximumEvidenceItems());
        if (capacity == 0) return 0;
        return Math.max(1, (int) Math.ceil(
                capacity * policy.maximumKindSharePercentage() / 100.0));
    }

    private int maximumCategoryItems(ContextRequest request, EvidencePrecisionPolicy policy) {
        int budget = request.budget().maximumEvidenceItems();
        if (budget == 0) return 0;
        return Math.max(1, (int) Math.ceil(
                budget * policy.maximumCategorySharePercentage() / 100.0));
    }

    private Deduplication deduplicate(List<RepositoryEvidence> ranked, ContextRequest request) {
        Map<String, RepositoryEvidence> unique = new LinkedHashMap<>();
        List<RepositoryEvidence> duplicates = new ArrayList<>();
        ranked.forEach(value -> {
            if (unique.putIfAbsent(value.reference(), value) != null)
                duplicates.add(value);
        });
        if (request.documentaryStrict() && request.revisionScope() != null
                && request.revisionScope().storyId() != null) {
            String id = request.revisionScope().storyId().toString();
            ranked.stream()
                    .filter(value -> isExplicitCanonicalStory(value, id))
                    .findFirst()
                    .ifPresent(canonical -> {
                        RepositoryEvidence displaced = unique.put(canonical.reference(), canonical);
                        if (displaced != null && displaced != canonical) duplicates.add(displaced);
                        duplicates.remove(canonical);
                    });
        }
        return new Deduplication(List.copyOf(unique.values()), List.copyOf(duplicates));
    }

    private boolean isExplicitCanonicalStory(RepositoryEvidence value, String id) {
        return "ENGINEERING_STORY".equals(value.kind())
                && ("story:" + id).equals(value.reference())
                && value.provenance() != null
                && "CORE_KNOWLEDGE".equals(value.provenance().sourceType())
                && id.equals(value.provenance().identifier())
                && value.extractionMetadata() != null
                && "project-knowledge".equals(value.extractionMetadata().get("collectorId"))
                && "v2".equals(value.extractionMetadata().get("collectorVersion"))
                && value.extractionMetadata().get("status") != null
                && Set.of("REGISTERED", "IN_PROGRESS", "COMPLETED")
                        .contains(value.extractionMetadata().get("status"));
    }

    private record Deduplication(
            List<RepositoryEvidence> unique,
            List<RepositoryEvidence> duplicates
    ) {
    }

    private static final class SelectionState {
        private final int kindAllowance;
        private final int maximumCategoryItems;
        private final List<RepositoryEvidence> selected = new ArrayList<>();
        private final Set<String> selectedReferences = new HashSet<>();
        private final Map<String, Integer> kindCounts = new HashMap<>();
        private final Map<String, String> reasons = new HashMap<>();
        private int usedTokens;

        private SelectionState(int kindAllowance, int maximumCategoryItems) {
            this.kindAllowance = kindAllowance;
            this.maximumCategoryItems = maximumCategoryItems;
        }
    }
}
