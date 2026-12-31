package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.insight.entity.Insight;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import com.hopeful117.devlogai.repositorycontext.capture.RetrievalCaptureService;
import com.hopeful117.devlogai.repositorycontext.collector.RepositoryContextCollector;
import com.hopeful117.devlogai.repositorycontext.collector.CommitDiffEvidenceCollector;
import com.hopeful117.devlogai.repositorycontext.collector.CurrentAnalysisContextCollector;
import com.hopeful117.devlogai.repositorycontext.collector.DeterministicKnowledgeContextCollector;
import com.hopeful117.devlogai.repositorycontext.collector.DocumentBodyCollector;
import com.hopeful117.devlogai.repositorycontext.collector.GitHistoryContextCollector;
import com.hopeful117.devlogai.repositorycontext.collector.ProjectKnowledgeContextCollector;
import com.hopeful117.devlogai.repositorycontext.collector.RepositoryStructureCollector;
import com.hopeful117.devlogai.retrieval.collector.LexicalKnowledgeSearchCollector;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedFileContentEnricher;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedJavaSymbolEnricher;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextIntelligence;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;
import com.hopeful117.devlogai.repositorycontext.ranking.EvidenceRanker;
import com.hopeful117.devlogai.repositorycontext.ranking.QueryUnderstandingLexicalFusionService;
import com.hopeful117.devlogai.repositorycontext.selection.EvidenceSelector;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import tools.jackson.databind.ObjectMapper;

import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.EnumMap;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.TimeUnit;

@Service
public class RepositoryContextEngine implements RepositoryContextService {
    static final String VERSION = "repository-context-engine-v1";
    /** Story 0271 D2: upper bound on collector diagnostic warnings per request. */
    static final int MAX_COLLECTOR_DIAGNOSTICS = 8;
    /** Story 0325 D2: absent requested files named one by one; the rest are counted. */
    static final int MAX_NAMED_MISSING_FILES = 32;
    // Exact types: a new collector or replacement has to be audited before admission.
    private static final Set<Class<?>> DOCUMENTARY_COLLECTORS = Set.of(
            CurrentAnalysisContextCollector.class, DeterministicKnowledgeContextCollector.class,
            ProjectKnowledgeContextCollector.class, RepositoryStructureCollector.class, DocumentBodyCollector.class,
            GitHistoryContextCollector.class, CommitDiffEvidenceCollector.class, LexicalKnowledgeSearchCollector.class);
    private final List<RepositoryContextCollector> collectors;
    private final ContextIntelligence contextIntelligence;
    private final EvidenceRanker ranker;
    private final EvidenceSelector selector;
    private final SelectedJavaSymbolEnricher symbolEnricher;
    private final SelectedFileContentEnricher contentEnricher;
    private final ObjectMapper objectMapper;
    private final RetrievalCaptureService captureService;
    private final RepositoryContext.ContextBudget budget;
    private final QueryUnderstandingLexicalFusionService queryUnderstandingFusion;

    public RepositoryContextEngine(
            List<RepositoryContextCollector> collectors,
            ContextIntelligence contextIntelligence,
            EvidenceRanker ranker,
            EvidenceSelector selector,
            SelectedJavaSymbolEnricher symbolEnricher,
            SelectedFileContentEnricher contentEnricher,
            ObjectMapper objectMapper,
            RetrievalCaptureService captureService,
            @Value("${devlog.repository-context.max-evidence-items:60}") int maximumEvidenceItems,
            @Value("${devlog.repository-context.max-summary-characters:500}") int maximumSummaryCharacters,
            @Value("${devlog.repository-context.max-history-items:20}") int maximumHistoryItems,
            @Value("${devlog.repository-context.max-tokens:6000}") int maximumTokens
    ) {
        if (maximumEvidenceItems < 1 || maximumSummaryCharacters < 50
                || maximumHistoryItems < 0 || maximumTokens < 1)
            throw new IllegalArgumentException("Repository context limits are invalid");
        this.collectors = List.copyOf(collectors);
        this.contextIntelligence = contextIntelligence;
        this.ranker = ranker;
        this.selector = selector;
        this.symbolEnricher = symbolEnricher;
        this.contentEnricher = contentEnricher;
        this.objectMapper = objectMapper;
        this.captureService = captureService;
        this.queryUnderstandingFusion = new QueryUnderstandingLexicalFusionService();
        this.budget = new RepositoryContext.ContextBudget(maximumEvidenceItems,
                maximumSummaryCharacters, maximumHistoryItems, maximumTokens);
    }

    @Override
    public List<RepositoryEvidence> retrieveCandidates(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights
    ) {
        ContextPlan contextPlan = contextIntelligence.plan(context, intent);
        ContextRequest request = new ContextRequest(
                context, intent, guidance, validatedInsights, contextPlan, budget);
        return collectCandidates(request);
    }

    /**
     * Internal candidate collection primitive that accepts an already-built
     * ContextRequest. This preserves ContextRequest continuity through the
     * entire pipeline (collection -> ranking -> selection -> enrichment).
     * The public retrieveCandidates() builds its unscoped request and delegates here.
     * The scoped build(...) uses its scoped request and calls here directly.
     */
    private List<RepositoryEvidence> collectCandidates(ContextRequest request) {
        return collectCandidates(request, new ArrayList<>(), new ArrayList<>());
    }

    /**
     * Story 0271 D2: collector diagnostics are appended to {@code diagnostics}, de-duplicated.
     * Story 0272 D2, Story 0311: discovery traces are appended to {@code traces} (capture only).
     */
    private List<RepositoryEvidence> collectCandidates(
            ContextRequest request, List<String> diagnostics, List<DiscoveryTraces> traces) {
        List<RepositoryEvidence> candidates = new ArrayList<>();
        for (RepositoryContextCollector collector : collectors) {
            if (request.documentaryStrict() && !DOCUMENTARY_COLLECTORS.contains(collector.getClass())) {
                if (!diagnostics.contains("DOCUMENTARY_COLLECTORS_OMITTED")) {
                    diagnostics.add("DOCUMENTARY_COLLECTORS_OMITTED");
                }
                continue;
            }
            RepositoryContextCollector.CollectionResult result = collector.collectWithDiagnostics(request);
            if (result == null) {
                // Test doubles may not implement the default method; fall back to plain collection.
                candidates.addAll(collector.collect(request));
                continue;
            }
            candidates.addAll(result.evidence());
            if (result.adrDiscovery() != null) {
                traces.add(new DiscoveryTraces(result.adrDiscovery(), result.storyDiscovery()));
            }
            for (String warning : result.warnings()) {
                if (!diagnostics.contains(warning) && diagnostics.size() < MAX_COLLECTOR_DIAGNOSTICS) {
                    diagnostics.add(warning);
                }
            }
        }
        return candidates;
    }

    @Override
    public RepositoryContext build(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights
    ) {
        return build(context, intent, guidance, validatedInsights, List.of());
    }

    @Override
    public RepositoryContext build(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights,
            List<RepositoryEvidence> additionalCandidates
    ) {
        return build(context, intent, guidance, validatedInsights, additionalCandidates, null);
    }

    @Override
    public RepositoryContext build(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights,
            List<RepositoryEvidence> additionalCandidates,
            RepositoryRevisionScope revisionScope
    ) {
        return build(context, intent, guidance, validatedInsights, additionalCandidates, revisionScope, null);
    }

    @Override
    public RepositoryContext build(
            AnalysisContext context,
            IntentDefinition intent,
            UserGuidance guidance,
            List<Insight> validatedInsights,
            List<RepositoryEvidence> additionalCandidates,
            RepositoryRevisionScope revisionScope,
            String question
    ) {
        return buildContext(context, intent, guidance, validatedInsights, additionalCandidates, revisionScope, question, null);
    }

    @Override
    public RepositoryContext buildDocumentary(
            AnalysisContext context, IntentDefinition intent, UserGuidance guidance, List<Insight> validatedInsights,
            RepositoryRevisionScope scope, String question, SynchronizedWorkspace checkout
    ) {
        Set<Class<?>> installed = new java.util.HashSet<>();
        collectors.forEach(collector -> installed.add(collector.getClass()));
        if (!installed.containsAll(Set.of(ProjectKnowledgeContextCollector.class, RepositoryStructureCollector.class,
                DocumentBodyCollector.class))) {
            throw new UnsupportedOperationException("Required documentary collectors are unavailable");
        }
        return buildContext(context, intent, guidance, validatedInsights, List.of(),
                Objects.requireNonNull(scope), question, Objects.requireNonNull(checkout));
    }

    private RepositoryContext buildContext(
            AnalysisContext context, IntentDefinition intent, UserGuidance guidance, List<Insight> validatedInsights,
            List<RepositoryEvidence> additionalCandidates, RepositoryRevisionScope revisionScope, String question,
            SynchronizedWorkspace checkout
    ) {
        ContextPlan contextPlan = contextIntelligence.plan(context, intent);
        ContextRequest request = new ContextRequest(
                context, intent, guidance, validatedInsights, contextPlan, budget, revisionScope, question, checkout);
        List<String> collectorDiagnostics = new ArrayList<>();
        List<DiscoveryTraces> traces = new ArrayList<>();
        List<RepositoryEvidence> candidates = new ArrayList<>(
                collectCandidates(request, collectorDiagnostics, traces));
        candidates.addAll(additionalCandidates);
        List<RepositoryEvidence> ranked = ranker.rank(candidates, request);
        return compose(request, candidates, ranked, collectorDiagnostics,
                traces.isEmpty() ? DiscoveryTraces.NONE : traces.getFirst());
    }

    private RepositoryContext compose(
            ContextRequest request,
            List<RepositoryEvidence> candidates,
            List<RepositoryEvidence> ranked
    ) {
        return compose(request, candidates, ranked, List.of(), DiscoveryTraces.NONE);
    }

    private RepositoryContext compose(
            ContextRequest request,
            List<RepositoryEvidence> candidates,
            List<RepositoryEvidence> ranked,
            List<String> collectorDiagnostics,
            DiscoveryTraces traces
    ) {
        long startNano = System.nanoTime();
        ContextPlan contextPlan = request.contextPlan();
        List<RepositoryContext.CandidateMetadata> candidateMetadata = ranked.stream()
                .map(value -> new RepositoryContext.CandidateMetadata(value.reference(), value.kind(),
                        value.provenance() == null ? null : value.provenance().originatingFile(),
                        value.relevanceScore(),
                        value.provenance() == null ? null : value.provenance().sourceType(),
                        value.relatedReferences()))
                .toList();
        EvidenceSelector.SelectionResult pathSelection = selector.select(ranked, request);
        SelectedJavaSymbolEnricher.EnrichmentResult symbolEnrichment =
                symbolEnricher.enrich(request, pathSelection);
        SelectedFileContentEnricher.EnrichmentResult contentEnrichment =
                contentEnricher.enrich(request, symbolEnrichment.selection());
        EvidenceSelector.SelectionResult selection = contentEnrichment.selection();
        List<RepositoryEvidence> selected = selection.selected().stream()
                .sorted(Comparator.comparingInt(RepositoryEvidence::relevanceScore)
                        .reversed()
                        .thenComparing(value -> value.layer().ordinal())
                        .thenComparing(RepositoryEvidence::reference))
                .toList();
        Map<RepositoryContextLayer, Integer> byLayer =
                new EnumMap<>(RepositoryContextLayer.class);
        selected.forEach(value -> byLayer.merge(value.layer(), 1, Integer::sum));
        RepositoryContextDiagnostics diagnostics = diagnostics(
                candidates, selected, contextPlan);
        int discarded = candidates.size() - selected.size();
        boolean truncated = discarded > 0;
        List<String> warnings = new ArrayList<>();
        if (selection.decisions().stream().anyMatch(value ->
                value.reason().equals("EVIDENCE_ITEM_BUDGET_EXCEEDED")
                        || value.reason().equals("TOKEN_BUDGET_EXCEEDED")))
            warnings.add("REPOSITORY_CONTEXT_BUDGET_APPLIED");
        if (candidates.stream().anyMatch(value -> value.summary().endsWith("...")))
            warnings.add("EVIDENCE_SUMMARY_TRUNCATED");
        warnings.addAll(symbolEnrichment.warnings());
        warnings.addAll(contentEnrichment.warnings());
        warnings.addAll(collectorDiagnostics);
        addMissingFileWarnings(request.revisionScope(), warnings);
        String digest = digest(contextPlan, selected, byLayer, diagnostics,
                selection, warnings);
        RepositoryContext repositoryContext = new RepositoryContext(VERSION, contextPlan.primaryProfile(),
                contextPlan.profileKeys(), contextPlan.planVersion(),
                contextPlan.explanations(), selected, byLayer, diagnostics, budget,
                selection.usedTokens(), candidates.size(), discarded, truncated,
                selection.decisions(), warnings, digest, candidateMetadata, request.revisionScope());
        long latencyMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startNano);
        String revision = request.revisionScope() != null ? request.revisionScope().resolvedRevision() : "";
        String projectSlug = request.analysisContext().project() != null
                ? request.analysisContext().project().slug() : "";
        // Story 0272 D2: capture the request question when present (the intent objective otherwise).
        String captureQuestion = request.question() != null && !request.question().isBlank()
                ? request.question() : request.intent().objective();
        if (!request.documentaryStrict()) {
            if (traces.story() == null) {
                captureService.capture(captureQuestion, projectSlug, revision,
                        repositoryContext, ranked, latencyMs, traces.adr());
            } else {
                captureService.capture(captureQuestion, projectSlug, revision,
                        repositoryContext, ranked, latencyMs, traces.adr(), traces.story());
            }
        }
        return repositoryContext;
    }

    @Override
    public RepositoryContext buildQueryUnderstanding(
            AnalysisContext originalContext,
            IntentDefinition originalIntent,
            UserGuidance originalGuidance,
            AnalysisContext enrichedContext,
            IntentDefinition enrichedIntent,
            UserGuidance enrichedGuidance,
            List<Insight> validatedInsights,
            RepositoryRevisionScope revisionScope
    ) {
        ContextRequest originalRequest = new ContextRequest(
                originalContext, originalIntent, originalGuidance, validatedInsights,
                contextIntelligence.plan(originalContext, originalIntent), budget, revisionScope);
        ContextRequest enrichedRequest = new ContextRequest(
                enrichedContext, enrichedIntent, enrichedGuidance, validatedInsights,
                contextIntelligence.plan(enrichedContext, enrichedIntent), budget, revisionScope);
        List<String> collectorDiagnostics = new ArrayList<>();
        List<DiscoveryTraces> traces = new ArrayList<>();
        List<RepositoryEvidence> originalCandidates =
                lexicalOnly(collectCandidates(originalRequest, collectorDiagnostics, traces));
        List<RepositoryEvidence> enrichedCandidates = lexicalOnly(collectCandidates(enrichedRequest));
        List<RepositoryEvidence> originalRanked = ranker.rank(originalCandidates, originalRequest);
        List<RepositoryEvidence> enrichedRanked = ranker.rank(enrichedCandidates, enrichedRequest);
        List<RepositoryEvidence> fused = queryUnderstandingFusion.fuse(originalRanked, enrichedRanked);
        return compose(originalRequest, fused, fused, collectorDiagnostics,
                traces.isEmpty() ? DiscoveryTraces.NONE : traces.getFirst());
    }

    /** Not a collector diagnostic: it must never compete for the bounded diagnostic slots. */
    private void addMissingFileWarnings(RepositoryRevisionScope scope, List<String> warnings) {
        if (scope == null) return;
        List<String> missing = scope.missingRequestedFiles();
        missing.stream().limit(MAX_NAMED_MISSING_FILES)
                .forEach(path -> warnings.add("REQUESTED_FILE_NOT_FOUND:" + path));
        if (missing.size() > MAX_NAMED_MISSING_FILES) {
            warnings.add("REQUESTED_FILES_NOT_FOUND_OMITTED=" + (missing.size() - MAX_NAMED_MISSING_FILES));
        }
    }

    private record DiscoveryTraces(AdrDiscoveryTrace adr, StoryDiscoveryTrace story) {
        private static final DiscoveryTraces NONE = new DiscoveryTraces(null, null);
    }

    private List<RepositoryEvidence> lexicalOnly(List<RepositoryEvidence> candidates) {
        return candidates.stream()
                .filter(value -> value.provenance() == null
                        || !"SEMANTIC_RETRIEVAL".equals(value.provenance().sourceType()))
                .toList();
    }

    private String digest(
            ContextPlan contextPlan,
            List<RepositoryEvidence> selected,
            Map<RepositoryContextLayer, Integer> byLayer,
            RepositoryContextDiagnostics diagnostics,
            EvidenceSelector.SelectionResult selection,
            List<String> warnings
    ) {
        byte[] input = objectMapper.writeValueAsBytes(Map.ofEntries(
                Map.entry("version", VERSION),
                Map.entry("profiles", contextPlan.profileKeys()),
                Map.entry("contextPlanVersion", contextPlan.planVersion()),
                Map.entry("evidence", selected), Map.entry("layers", byLayer),
                Map.entry("budget", budget),
                Map.entry("precisionPolicy", contextPlan.precisionPolicy()),
                Map.entry("diagnostics", diagnostics),
                Map.entry("usedTokens", selection.usedTokens()),
                Map.entry("selectionDecisions", selection.decisions()),
                Map.entry("warnings", warnings)));
        try {
            return HexFormat.of().formatHex(
                    MessageDigest.getInstance("SHA-256").digest(input));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException("SHA-256 is unavailable", impossible);
        }
    }

    private RepositoryContextDiagnostics diagnostics(
            List<RepositoryEvidence> candidates,
            List<RepositoryEvidence> selected,
            ContextPlan contextPlan
    ) {
        Map<RepositoryContextLayer, Integer> candidatesByLayer =
                new EnumMap<>(RepositoryContextLayer.class);
        Map<String, Integer> candidatesByKind = new java.util.TreeMap<>();
        Map<String, Integer> selectedByKind = new java.util.TreeMap<>();
        candidates.forEach(value -> {
            candidatesByLayer.merge(value.layer(), 1, Integer::sum);
            candidatesByKind.merge(value.kind(), 1, Integer::sum);
        });
        selected.forEach(value -> selectedByKind.merge(value.kind(), 1, Integer::sum));
        List<RepositoryContextDiagnostics.PreferredLayerAvailability> availability =
                contextPlan.preferredLayers().stream().map(layer -> {
                    boolean available = candidatesByLayer.containsKey(layer);
                    return new RepositoryContextDiagnostics.PreferredLayerAvailability(
                            layer, available,
                            available ? null : "NO_CANDIDATE_FOR_PREFERRED_LAYER");
                }).toList();
        int unique = (int) candidates.stream().map(RepositoryEvidence::reference)
                .distinct().count();
        return new RepositoryContextDiagnostics(candidatesByLayer, candidatesByKind,
                selectedByKind, availability, unique, candidates.size() - unique);
    }
}
