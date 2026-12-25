package com.hopeful117.devlogai.repositorycontext.enrichment;

import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceSymbols;
import com.hopeful117.devlogai.repositorycontext.intelligence.IntentTerms;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.stream.Collectors;

@Component
public class SelectedContentAllocationPolicy {
    public static final String POLICY_ID = "selected-content-allocation";
    public static final String POLICY_VERSION = "v2";

    public List<Allocation> allocate(List<RepositoryEvidence> eligible) {
        return allocate(eligible, List.of());
    }

    public List<Allocation> allocate(List<RepositoryEvidence> eligible,
            List<String> requestedFiles) {
        return allocate(eligible, requestedFiles, Set.of(), 100, List.of());
    }

    /**
     * Allocates content using the same intent, guidance, and composed profile
     * signals that produced the selected evidence. It only examines bounded
     * metadata and already-extracted symbols; repository content is not read
     * until after this ordering is fixed.
     */
    public List<Allocation> allocate(
            List<RepositoryEvidence> eligible,
            ContextRequest request
    ) {
        if (request == null) return allocate(eligible);

        List<String> requestedFiles = request.guidance() == null
                ? List.of() : request.guidance().priorities();
        Set<String> queryTerms = queryTerms(request);
        int commonTermPercentage = request.contextPlan() == null
                ? 100
                : request.contextPlan().precisionPolicy().maximumCommonTermPercentage();
        List<com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer> preferredLayers =
                request.contextPlan() == null ? List.of()
                        : request.contextPlan().preferredLayers();

        List<QueryCandidate> candidates = eligible.stream()
                .map(evidence -> new QueryCandidate(evidence,
                        searchableText(evidence), Set.of()))
                .toList();
        Map<String, Integer> termFrequency = new HashMap<>();
        for (String term : queryTerms) {
            int frequency = (int) candidates.stream()
                    .filter(candidate -> candidate.searchableText().contains(term))
                    .count();
            termFrequency.put(term, frequency);
        }

        List<QueryCandidate> scored = candidates.stream()
                .map(candidate -> new QueryCandidate(candidate.evidence(),
                        candidate.searchableText(),
                        discriminatingMatches(candidate.searchableText(), queryTerms,
                                termFrequency, candidates.size(), commonTermPercentage)))
                .toList();
        return allocateByCoverage(scored, requestedFiles, preferredLayers,
                commonTermPercentage, !queryTerms.isEmpty());
    }

    private List<Allocation> allocate(
            List<RepositoryEvidence> eligible,
            List<String> requestedFiles,
            Set<String> queryTerms,
            int commonTermPercentage,
            List<RepositoryContextLayer> preferredLayers
    ) {
        List<QueryCandidate> candidates = eligible.stream()
                .map(evidence -> new QueryCandidate(evidence, searchableText(evidence), Set.of()))
                .toList();
        Map<String, Integer> frequencies = new HashMap<>();
        for (String term : queryTerms) {
            frequencies.put(term, (int) candidates.stream()
                    .filter(candidate -> candidate.searchableText().contains(term)).count());
        }
        List<QueryCandidate> scored = candidates.stream()
                .map(candidate -> new QueryCandidate(candidate.evidence(),
                        candidate.searchableText(),
                        discriminatingMatches(candidate.searchableText(), queryTerms,
                                frequencies, candidates.size(), commonTermPercentage)))
                .toList();
        return allocateByCoverage(scored, requestedFiles, preferredLayers,
                commonTermPercentage, !queryTerms.isEmpty());
    }

    private List<Allocation> allocateByCoverage(
            List<QueryCandidate> candidates,
            List<String> requestedFiles,
            List<RepositoryContextLayer> preferredLayers,
            int commonTermPercentage,
            boolean questionAware
    ) {
        List<QueryCandidate> remaining = new ArrayList<>(candidates);
        Set<String> coveredTerms = new HashSet<>();
        List<Allocation> allocations = new ArrayList<>();

        while (!remaining.isEmpty()) {
            QueryCandidate next = remaining.stream()
                    .max(Comparator.comparing((QueryCandidate candidate) ->
                                    matchesRequestedFile(candidate.evidence(), requestedFiles))
                            // Measured on content, unlike the path and symbol terms below.
                            .thenComparingInt(candidate ->
                                    candidate.evidence().questionDiscoveryScore())
                            .thenComparingInt(candidate ->
                                    marginalTerms(candidate, coveredTerms).size())
                            .thenComparingInt(candidate -> layerPreference(
                                    candidate.evidence(), preferredLayers))
                            .thenComparingInt(candidate ->
                                    candidate.evidence().relevanceScore())
                            .thenComparingInt(candidate ->
                                    candidate.evidence().score().matchStrength().semantic())
                            .thenComparingInt(candidate ->
                                    candidate.evidence().score().matchStrength().guidance())
                            // max() is used above; reverse the final tie-break so
                            // the lexicographically smallest reference wins.
                            .thenComparing(candidate -> candidate.evidence().reference(),
                                    Comparator.reverseOrder()))
                    .orElseThrow();
            Set<String> marginal = marginalTerms(next, coveredTerms);
            RepositoryEvidence evidence = next.evidence();
            List<String> reasons = new ArrayList<>(List.of(
                    "FINAL_SCORE=" + evidence.relevanceScore(),
                    "SEMANTIC_MATCH_STRENGTH="
                            + evidence.score().matchStrength().semantic(),
                    "GUIDANCE_MATCH_STRENGTH="
                            + evidence.score().matchStrength().guidance()));
            if (questionAware) {
                reasons.add("PROFILE_MAX_COMMON_TERM_PERCENTAGE=" + commonTermPercentage);
            }
            if (!marginal.isEmpty()) {
                reasons.add("MARGINAL_QUERY_TERMS="
                        + marginal.stream().sorted().collect(Collectors.joining(",")));
            }
            allocations.add(new Allocation(evidence, allocations.size() + 1, reasons));
            coveredTerms.addAll(next.matchedTerms());
            remaining.remove(next);
        }
        return List.copyOf(allocations);
    }

    private Set<String> marginalTerms(
            QueryCandidate candidate,
            Set<String> coveredTerms
    ) {
        Set<String> marginal = new HashSet<>(candidate.matchedTerms());
        marginal.removeAll(coveredTerms);
        return marginal;
    }

    private int layerPreference(
            RepositoryEvidence evidence,
            List<RepositoryContextLayer> preferredLayers
    ) {
        int index = preferredLayers.indexOf(evidence.layer());
        return index < 0 ? -preferredLayers.size() : -index;
    }

    private Set<String> discriminatingMatches(
            String candidateText,
            Set<String> queryTerms,
            Map<String, Integer> frequencies,
            int candidateCount,
            int maximumCommonPercentage
    ) {
        if (candidateCount == 0 || queryTerms.isEmpty()) return Set.of();
        return queryTerms.stream()
                .filter(term -> maximumCommonPercentage >= 100
                        || frequencies.getOrDefault(term, candidateCount) * 100
                        < maximumCommonPercentage * candidateCount)
                .filter(candidateText::contains)
                .collect(Collectors.toCollection(TreeSet::new));
    }

    private Set<String> queryTerms(ContextRequest request) {
        List<String> inputs = new ArrayList<>();
        addIfPresent(inputs, request.question());
        if (request.intent() != null) {
            addIfPresent(inputs, request.intent().id());
            addIfPresent(inputs, request.intent().objective());
            request.intent().constraints().forEach(value -> addIfPresent(inputs, value));
        }
        if (request.guidance() != null) {
            addIfPresent(inputs, request.guidance().focus());
            addIfPresent(inputs, request.guidance().outputContext());
            request.guidance().priorities().forEach(value -> addIfPresent(inputs, value));
        }
        return Set.copyOf(IntentTerms.extract(String.join(" ", inputs)));
    }

    private void addIfPresent(List<String> inputs, String value) {
        if (value != null && !value.isBlank()) inputs.add(value);
    }

    private String searchableText(RepositoryEvidence evidence) {
        StringBuilder text = new StringBuilder()
                .append(evidence.kind()).append(' ')
                .append(evidence.summary()).append(' ')
                .append(evidence.provenance() == null ? ""
                        : evidence.provenance().originatingFile()).append(' ');
        RepositoryEvidenceSymbols symbols = evidence.symbols();
        if (symbols != null) {
            symbols.declarations().forEach(declaration -> {
                text.append(declaration.kind()).append(' ')
                        .append(declaration.name()).append(' ')
                        .append(declaration.owningType()).append(' ')
                        .append(declaration.returnType()).append(' ');
                declaration.modifiers().forEach(value -> text.append(value).append(' '));
                declaration.annotations().forEach(value -> text.append(value).append(' '));
                declaration.parameters().forEach(parameter ->
                        text.append(parameter.name()).append(' ')
                                .append(parameter.type()).append(' '));
            });
        }
        return text.toString().replaceAll("([a-z0-9])([A-Z])", "$1 $2")
                .replaceAll("([A-Z]+)([A-Z][a-z])", "$1 $2")
                .toLowerCase(Locale.ROOT);
    }

    private boolean matchesRequestedFile(RepositoryEvidence evidence,
            List<String> requestedFiles) {
        if (evidence.provenance() == null
                || evidence.provenance().originatingFile() == null) return false;
        String originatingFile = evidence.provenance().originatingFile().replace('\\', '/');
        return requestedFiles.stream().map(value -> value.replace('\\', '/'))
                .anyMatch(requested -> originatingFile.equals(requested)
                        || originatingFile.startsWith(requested + "/"));
    }

    private record QueryCandidate(
            RepositoryEvidence evidence,
            String searchableText,
            Set<String> matchedTerms
    ) {
    }

    public record Allocation(
            RepositoryEvidence evidence,
            int rank,
            List<String> reasons
    ) {
        public Allocation {
            reasons = List.copyOf(reasons);
        }
    }
}
