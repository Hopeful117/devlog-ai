package com.hopeful117.devlogai.repositorycontext.enrichment;

import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.repositorycontext.DeliveredRanges;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent;
import com.hopeful117.devlogai.repositorycontext.RequestedFilesOnly;
import com.hopeful117.devlogai.repositorycontext.selection.EvidenceSelector;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

@Component
public class SelectedFileContentEnricher {
    private static final Set<String> ELIGIBLE_KINDS =
            Set.of("SOURCE_FILE", "TEST_FILE", "CONFIG_FILE", "ADR_DOCUMENT",
                    "STORY_DOCUMENT", "ROADMAP_DOCUMENT");
    private static final String LIMIT_WARNING =
            "CONTENT_ENRICHMENT_LIMIT_APPLIED";
    private static final String BUDGET_EXHAUSTED =
            "CONTENT_BUDGET_EXHAUSTED";

    private final RepositoryContentPolicy policy;
    private final SelectedContentAllocationPolicy allocationPolicy;
    private final SecureRepositoryContentReader reader;
    private final SourceRepository sourceRepository;
    private final WorkspaceManager workspaceManager;
    private final QuestionAwarePassageLocator passageLocator =
            new QuestionAwarePassageLocator();
    private final RepositoryPassageUnits passageUnits = new RepositoryPassageUnits();

    public SelectedFileContentEnricher(
            RepositoryContentPolicy policy,
            SelectedContentAllocationPolicy allocationPolicy,
            SecureRepositoryContentReader reader,
            SourceRepository sourceRepository,
            WorkspaceManager workspaceManager
    ) {
        this.policy = policy;
        this.allocationPolicy = allocationPolicy;
        this.reader = reader;
        this.sourceRepository = sourceRepository;
        this.workspaceManager = workspaceManager;
    }

    public EnrichmentResult enrich(
            ContextRequest request,
            EvidenceSelector.SelectionResult selection
    ) {
        Map<String, RepositoryEvidence> enriched = new HashMap<>();
        Map<String, Optional<SynchronizedWorkspace>> workspaces = new HashMap<>();
        LinkedHashSet<String> warnings = new LinkedHashSet<>();

        boolean questionAware = request.question() != null && !request.question().isBlank();
        // Story 0328: the agent projection removes this text; it takes no slot, character or token.
        boolean requestedOnly = questionAware && RequestedFilesOnly.active()
                && request.guidance() != null && !request.guidance().priorities().isEmpty();
        if (requestedOnly) {
            selection.selected().stream()
                    .filter(value -> ELIGIBLE_KINDS.contains(value.kind()) && !requestedFile(value, request))
                    .filter(this::hasBody)
                    .forEach(value -> enriched.put(value.reference(), value.withContent(null)));
        }
        List<RepositoryEvidence> eligible = selection.selected().stream()
                .filter(value -> ELIGIBLE_KINDS.contains(value.kind()))
                .filter(value -> !requestedOnly || requestedFile(value, request))
                .filter(value -> !"CONFIG_FILE".equals(value.kind())
                        || requestedInObjective(value, request)
                        || requestedFile(value, request))
                .toList();
        if (questionAware) eligible = suppressDuplicateFileBodies(eligible, enriched, warnings);
        List<SelectedContentAllocationPolicy.Allocation> allocations =
                allocationPolicy.allocate(eligible.stream().filter(value -> !locatedStory(value, request)).toList(),
                        request);
        List<SelectedContentAllocationPolicy.Allocation> exact = questionAware
                ? allocations.stream().filter(value -> exactTarget(value.evidence(), request))
                        // A file named itself precedes the files of a named directory.
                        .sorted(Comparator.comparing((SelectedContentAllocationPolicy.Allocation value) ->
                                        !namedFile(value.evidence(), request))
                                .thenComparing(value -> value.evidence().relevanceScore(), Comparator.reverseOrder())
                                .thenComparing(value -> value.evidence().reference()))
                        .toList()
                : List.of();
        Map<String, RepositoryEvidence> postponed = new java.util.LinkedHashMap<>();
        if (!exact.isEmpty()) {
            for (RepositoryEvidence item : eligible) {
                if (hasBody(item) && !admitted(item)) {
                    // A requested body is read again below; any other one gets what is left.
                    if (!exactTarget(item, request)) postponed.put(item.reference(), item);
                    enriched.put(item.reference(), item.withContent(null));
                }
            }
            exact = exact.stream().map(value -> withEvidence(value,
                    enriched.getOrDefault(value.evidence().reference(), value.evidence()))).toList();
        }
        List<RepositoryEvidence> initial = selection.selected().stream()
                .map(item -> enriched.getOrDefault(item.reference(), item)).toList();
        int reservedMetadataTokens = (exact.isEmpty() ? allocations : exact).stream()
                .mapToInt(this::metadataTokenDelta).sum();
        int initialTokens = enriched.isEmpty() ? selection.usedTokens()
                : initial.stream().mapToInt(RepositoryEvidence::estimatedTokens).sum();
        BudgetState state = new BudgetState(
                initial, initialTokens, reservedMetadataTokens,
                request.budget().maximumTokens(), questionAware,
                policy.getMaxTotalCharacters());
        deliverRequestedFiles(exact, request, state, workspaces, enriched, warnings);
        List<SelectedContentAllocationPolicy.Allocation> other = allocations.stream()
                .filter(value -> !questionAware || !exactTarget(value.evidence(), request))
                .sorted(Comparator.comparing(value ->
                        !value.evidence().extractionMetadata().containsKey("questionDiscovery")))
                .toList();
        List<SelectedContentAllocationPolicy.Allocation> deferredGeneralContent = new ArrayList<>();
        for (int index = 0; index < other.size(); index++) {
            SelectedContentAllocationPolicy.Allocation allocation = other.get(index);
            RepositoryEvidence evidence = allocation.evidence();
            state.releaseMetadata(metadataTokenDelta(allocation));
            if (postponed.containsKey(evidence.reference())) continue;
            RepositoryEvidence updated = enrichEvidence(
                    allocation, request, state, workspaces,
                    other.size() - index, null, false);
            if (questionAware && updated.content() != null
                    && "PASSAGE_NOT_LOCALIZED".equals(updated.content().reason())) {
                // Generic prefixes are deliberately deferred. This keeps the
                // initial 25% passage reserve available to every targeted
                // candidate, independent of evidence ordering.
                deferredGeneralContent.add(allocation);
                continue;
            }
            replaceContent(evidence, updated, request, state, enriched, warnings);
        }

        if (questionAware && exact.isEmpty()) {
            retryDiscoveredFiles(other, enriched, state, request, workspaces, warnings);
        }
        restoreOptionalBodies(List.copyOf(postponed.values()), enriched, state, request, warnings);
        if (questionAware) {
            reallocatePreloadedContent(selection.selected(), enriched,
                    state, request.budget().maximumTokens(), warnings);
        }
        state.releaseUnusedPassageReservation();
        ContextRequest generalRequest = withoutQuestion(request);
        for (int index = 0; index < deferredGeneralContent.size(); index++) {
            SelectedContentAllocationPolicy.Allocation originalAllocation =
                    deferredGeneralContent.get(index);
            RepositoryEvidence evidence = enriched.getOrDefault(
                    originalAllocation.evidence().reference(),
                    originalAllocation.evidence());
            List<String> allocationReasons = new java.util.ArrayList<>(
                    originalAllocation.reasons());
            if (evidence.content() != null
                    && evidence.content().allocationReasons()
                            .contains("PASSAGE_RESERVE_REALLOCATION")
                    && !allocationReasons.contains("PASSAGE_RESERVE_REALLOCATION")) {
                allocationReasons.add("PASSAGE_RESERVE_REALLOCATION");
            }
            SelectedContentAllocationPolicy.Allocation allocation =
                    new SelectedContentAllocationPolicy.Allocation(
                            evidence, originalAllocation.rank(), allocationReasons);
            RepositoryEvidence updated = enrichEvidence(
                    allocation, generalRequest, state, workspaces,
                    deferredGeneralContent.size() - index, null, false);
            if (!state.fits(evidence, updated, request.budget().maximumTokens())) {
                updated = evidence.withContent(content(
                        RepositoryEvidenceContent.Status.SKIPPED, null,
                        BUDGET_EXHAUSTED, evidence.extractionMetadata().get("resolvedRevision"),
                        allocation));
                warnings.add("CONTENT_ALLOCATION_METADATA_BUDGET_EXHAUSTED");
            }
            enriched.put(evidence.reference(), updated);
            state.accountFor(evidence, updated, false);
            if (updated.content() != null) addWarning(updated.content(), warnings);
        }
        state.addAccountingWarnings(warnings);

        List<RepositoryEvidence> selected = selection.selected().stream()
                .map(value -> DeliveredRanges.reconcile(
                        enriched.getOrDefault(value.reference(), value), value.content()))
                .toList();
        Map<String, Integer> estimates = new HashMap<>();
        selected.forEach(value -> estimates.put(value.reference(), value.estimatedTokens()));
        List<RepositoryContext.SelectionDecision> decisions = selection.decisions().stream()
                .map(value -> new RepositoryContext.SelectionDecision(
                        value.evidenceReference(), value.selected(), value.reason(),
                        value.relevanceScore(), estimates.getOrDefault(
                                value.evidenceReference(), value.estimatedTokens())))
                .toList();
        int finalUsedTokens = selected.stream()
                .mapToInt(RepositoryEvidence::estimatedTokens).sum();
        return new EnrichmentResult(new EvidenceSelector.SelectionResult(
                selected, decisions, finalUsedTokens), List.copyOf(warnings));
    }

    /**
     * Story 0328: requested files are served before anything else. They share the passage ceiling
     * equally, the smallest first so that what it leaves goes to the others; the per-file ceiling
     * does not apply to them.
     */
    private void deliverRequestedFiles(
            List<SelectedContentAllocationPolicy.Allocation> requested, ContextRequest request,
            BudgetState state, Map<String, Optional<SynchronizedWorkspace>> workspaces,
            Map<String, RepositoryEvidence> enriched, LinkedHashSet<String> warnings
    ) {
        List<RequestedSource> sources = new ArrayList<>();
        int slots = policy.getMaxEnrichedFiles() - state.enrichedFiles;
        for (var allocation : requested) {
            RepositoryEvidence evidence = allocation.evidence();
            String revision = evidence.extractionMetadata().get("resolvedRevision");
            String refusal = "ENRICHED_FILE_LIMIT";
            RepositoryEvidenceContent.Status status = RepositoryEvidenceContent.Status.SKIPPED;
            if (sources.size() < slots) {
                Optional<SynchronizedWorkspace> workspace = workspace(evidence, request, revision, workspaces);
                if (workspace.isEmpty()) {
                    status = RepositoryEvidenceContent.Status.UNAVAILABLE;
                    refusal = "WORKSPACE_UNAVAILABLE";
                } else {
                    var read = readPinned(workspace.orElseThrow(), evidence.provenance().originatingFile());
                    if (read.status() == SecureRepositoryContentReader.ReadResult.Status.COMPLETE
                            && !read.text().isBlank()) {
                        sources.add(new RequestedSource(allocation, read.text(),
                                read.text().split("\\R", -1)));
                        continue;
                    }
                    status = status(read.status());
                    refusal = read.reason();
                }
            }
            state.releaseMetadata(metadataTokenDelta(allocation));
            replaceContent(evidence, evidence.withContent(content(status, null, refusal, revision, allocation)),
                    request, state, enriched, warnings);
        }

        int characters = Math.max(0, Math.min(
                policy.getMaxTotalCharacters() - state.usedCharacters, state.passageCharactersAvailable()));
        sources.sort(Comparator.comparingInt((RequestedSource value) ->
                        RequestedFilePassages.wholeLength(value.lines()))
                .thenComparing(value -> value.allocation().evidence().reference()));
        for (int index = 0; index < sources.size(); index++) {
            var source = sources.get(index);
            int remaining = sources.size() - index;
            state.releaseMetadata(metadataTokenDelta(source.allocation()));
            int taken = serve(source, request, state, characters / remaining, remaining, enriched, warnings);
            RepositoryEvidence current = enriched.get(source.allocation().evidence().reference());
            // One complete unit can exceed an equal share; the file then takes what it needs first.
            if (!admitted(current) && remaining > 1) {
                taken = serve(new RequestedSource(withEvidence(source.allocation(), current),
                        source.text(), source.lines()), request, state, characters, 1, enriched, warnings);
            }
            characters -= taken;
        }
    }

    /** Delivers one requested file and returns the characters it took from the shared ceiling. */
    private int serve(
            RequestedSource source, ContextRequest request, BudgetState state, int characterShare,
            int remainingFiles, Map<String, RepositoryEvidence> enriched, LinkedHashSet<String> warnings
    ) {
        RepositoryEvidence evidence = source.allocation().evidence();
        RepositoryEvidence updated = deliver(source, request, state, characterShare, remainingFiles);
        replaceContent(evidence, updated, request, state, enriched, warnings);
        RepositoryEvidence stored = enriched.get(evidence.reference());
        return admitted(stored) ? stored.content().text().length() : 0;
    }

    private RepositoryEvidence deliver(
            RequestedSource source, ContextRequest request, BudgetState state, int characterShare,
            int remainingFiles
    ) {
        var allocation = source.allocation();
        RepositoryEvidence evidence = allocation.evidence();
        String revision = evidence.extractionMetadata().get("resolvedRevision");
        int available = request.budget().maximumTokens() - state.usedTokens - state.reservedMetadataTokens;
        int allowedTokens = request.budget().maximumTokens() - state.usedTokens
                - state.reservedMetadataTokens + evidence.estimatedTokens();
        int tokenShare = Math.max(0, available / remainingFiles - metadataTokenDelta(allocation));
        int share = (int) Math.min(characterShare, Math.min(Integer.MAX_VALUE, tokenShare * 4L));
        String path = evidence.provenance().originatingFile();
        var units = passageUnits.identify(
                path.toLowerCase(java.util.Locale.ROOT), source.text(), source.lines());
        RepositoryEvidenceContent.PassageRange evicted = null;
        while (share > 0) {
            var chosen = locateUnits(path, source.text(), request, share, false).passages();
            var delivery = RequestedFilePassages.of(source.lines(), units, chosen, share);
            if (delivery.passages().isEmpty()) break;
            RepositoryEvidenceContent value = content(
                    delivery.whole() ? RepositoryEvidenceContent.Status.COMPLETE
                            : RepositoryEvidenceContent.Status.TRUNCATED,
                    joinedText(delivery.passages()),
                    delivery.whole() ? null : "REQUESTED_FILE_PARTIAL", revision, allocation);
            RepositoryEvidence updated = evidence.withContent(
                    withPassage(value, admittedRange(delivery.passages(), revision)));
            int excess = updated.estimatedTokens() - allowedTokens;
            if (excess <= 0) return updated;
            var range = admittedRange(delivery.passages(), revision);
            evicted = new RepositoryEvidenceContent.PassageRange(
                    range.startLine(), range.endLine(), revision, "PASSAGE_EVICTED", "CONTENT_TOKEN_LIMIT",
                    List.of("PASSAGE_LOCALIZED", "PASSAGE_EVICTED"), range.segments());
            share = Math.min(share - 1, value.text().length() - excess * 4);
        }
        boolean tokenBound = tokenShare * 4L <= characterShare || evicted != null;
        RepositoryEvidenceContent rejected = content(RepositoryEvidenceContent.Status.SKIPPED, null,
                tokenBound ? "CONTENT_TOKEN_LIMIT" : "CONTENT_CHARACTER_LIMIT", revision, allocation);
        return evidence.withContent(evicted == null ? rejected : withPassage(rejected, evicted));
    }

    private record RequestedSource(
            SelectedContentAllocationPolicy.Allocation allocation, String text, String[] lines) {}

    private List<RepositoryEvidence> suppressDuplicateFileBodies(
            List<RepositoryEvidence> eligible, Map<String, RepositoryEvidence> enriched,
            LinkedHashSet<String> warnings
    ) {
        Set<FileIdentity> documents = eligible.stream()
                .filter(item -> Set.of("ADR_DOCUMENT", "STORY_DOCUMENT", "ROADMAP_DOCUMENT").contains(item.kind()))
                .map(this::fileIdentity).filter(java.util.Objects::nonNull)
                .collect(java.util.stream.Collectors.toSet());
        List<RepositoryEvidence> result = new ArrayList<>();
        for (RepositoryEvidence item : eligible) {
            FileIdentity identity = fileIdentity(item);
            if ("CONFIG_FILE".equals(item.kind()) && identity != null && documents.contains(identity)
                    && !admitted(item)) {
                enriched.put(item.reference(), item.withContent(new RepositoryEvidenceContent(
                        RepositoryEvidenceContent.Status.SKIPPED, null, "DUPLICATE_CANONICAL_CONTENT",
                        RepositoryContentPolicy.POLICY_ID, RepositoryContentPolicy.POLICY_VERSION,
                        identity.revision())));
                warnings.add("DUPLICATE_CANONICAL_CONTENT");
            } else {
                result.add(item);
            }
        }
        return result;
    }

    private FileIdentity fileIdentity(RepositoryEvidence evidence) {
        var provenance = evidence.provenance();
        String revision = evidence.extractionMetadata().get("resolvedRevision");
        if (provenance == null || provenance.originatingFile() == null
                || provenance.repositoryLocation() == null || revision == null) return null;
        return new FileIdentity(provenance.repositoryLocation(), provenance.originatingFile(), revision);
    }

    private record FileIdentity(String source, String path, String revision) {}

    private boolean namedFile(RepositoryEvidence evidence, ContextRequest request) {
        String path = evidence.provenance() == null ? null : evidence.provenance().originatingFile();
        return path != null && request.guidance() != null && request.guidance().priorities().stream()
                .map(value -> value.replace('\\', '/')).anyMatch(path::equals);
    }

    /** Story 0328: a file named in the request, or under a directory named in it. */
    private boolean exactTarget(RepositoryEvidence evidence, ContextRequest request) {
        return requestedFile(evidence, request);
    }

    /**
     * Story 0311: a discovered Story already carries its stated status and the passages chosen for the
     * question. A second localization would drop the status; the shared budgets below still apply.
     */
    private boolean locatedStory(RepositoryEvidence evidence, ContextRequest request) {
        return DeliveredRanges.present(evidence) && !exactTarget(evidence, request);
    }

    private boolean hasBody(RepositoryEvidence evidence) {
        return evidence.content() != null && evidence.content().text() != null
                && !evidence.content().text().isEmpty();
    }

    private boolean admitted(RepositoryEvidence evidence) {
        return hasBody(evidence) && evidence.content().passage() != null
                && "PASSAGE_ADMITTED".equals(evidence.content().passage().state());
    }

    private boolean isBudgetLoss(RepositoryEvidence evidence) {
        String reason = evidence.content() == null ? null : evidence.content().reason();
        return "CONTENT_CHARACTER_LIMIT".equals(reason) || "CONTENT_TOKEN_LIMIT".equals(reason)
                || "COMPLETE_UNIT_EXCEEDS_BUDGET".equals(reason);
    }

    private boolean preservesRanges(RepositoryEvidence current, RepositoryEvidence complementary) {
        return current.content().passage().segments().stream().allMatch(previous ->
                complementary.content().passage().segments().stream().anyMatch(next ->
                        next.startLine() <= previous.startLine() && next.endLine() >= previous.endLine()));
    }

    private SelectedContentAllocationPolicy.Allocation withEvidence(
            SelectedContentAllocationPolicy.Allocation allocation, RepositoryEvidence evidence
    ) {
        return new SelectedContentAllocationPolicy.Allocation(evidence, allocation.rank(), allocation.reasons());
    }

    private void replaceContent(
            RepositoryEvidence original, RepositoryEvidence updated, ContextRequest request, BudgetState state,
            Map<String, RepositoryEvidence> enriched, LinkedHashSet<String> warnings
    ) {
        if (!state.fits(original, updated, request.budget().maximumTokens())) {
            String reason = updated.content() == null ? null : updated.content().reason();
            recordUnstoredTargetOutcome(original, request, warnings,
                    reason == null ? "CONTENT_TOKEN_LIMIT" : reason);
            updated = original;
            warnings.add("CONTENT_ALLOCATION_METADATA_BUDGET_EXHAUSTED");
        } else if (updated.content() != null) {
            recordUnstoredTargetOutcome(original, request, warnings, null);
        }
        enriched.put(original.reference(), updated);
        state.accountFor(original, updated, admitted(updated));
        if (updated.content() != null) addWarning(updated.content(), warnings);
    }

    /**
     * Preloaded document bodies can fill the character ceiling until their own,
     * lower-ranked turn shortens them. Discovered files refused before that point
     * get one more opportunity, in the same order and under the same ceilings:
     * one unit each first, then complementary units.
     */
    private void retryDiscoveredFiles(
            List<SelectedContentAllocationPolicy.Allocation> allocations,
            Map<String, RepositoryEvidence> enriched, BudgetState state, ContextRequest request,
            Map<String, Optional<SynchronizedWorkspace>> workspaces, LinkedHashSet<String> warnings
    ) {
        List<SelectedContentAllocationPolicy.Allocation> refused = allocations.stream()
                .filter(value -> value.evidence().extractionMetadata().containsKey("questionDiscovery"))
                .filter(value -> enriched.containsKey(value.evidence().reference()))
                .filter(value -> {
                    RepositoryEvidence current = enriched.get(value.evidence().reference());
                    return !hasBody(current) && isBudgetLoss(current);
                })
                .toList();
        if (refused.isEmpty()) return;
        Map<String, SecureRepositoryContentReader.ReadResult> reads = new HashMap<>();
        for (int index = 0; index < refused.size(); index++) {
            var allocation = refused.get(index);
            RepositoryEvidence current = enriched.get(allocation.evidence().reference());
            replaceContent(current, enrichEvidence(withEvidence(allocation, current), request, state,
                    workspaces, refused.size() - index, reads, true), request, state, enriched, warnings);
        }
        for (var allocation : refused) {
            RepositoryEvidence current = enriched.get(allocation.evidence().reference());
            if (!admitted(current)) continue;
            RepositoryEvidence complementary = enrichEvidence(withEvidence(allocation, current), request,
                    state, workspaces, 1, reads, false);
            if (admitted(complementary) && preservesRanges(current, complementary)) {
                replaceContent(current, complementary, request, state, enriched, warnings);
            }
        }
        // Losses recovered above must not remain reported.
        warnings.remove(LIMIT_WARNING);
        warnings.remove("CONTENT_ENRICHMENT_SKIPPED");
        for (var allocation : allocations) {
            RepositoryEvidence current = enriched.get(allocation.evidence().reference());
            if (current != null && current.content() != null) addWarning(current.content(), warnings);
        }
    }

    private void recordUnstoredTargetOutcome(
            RepositoryEvidence evidence, ContextRequest request, Set<String> warnings, String reason
    ) {
        if (request.question() == null || request.question().isBlank() || !exactTarget(evidence, request)) return;
        List<String> paths = request.guidance().priorities().stream()
                .map(path -> path.replace('\\', '/')).toList();
        String file = evidence.provenance().originatingFile().replace('\\', '/');
        int index = java.util.stream.IntStream.range(0, paths.size())
                .filter(value -> file.equals(paths.get(value)) || file.startsWith(paths.get(value) + "/"))
                .findFirst().orElse(-1);
        String prefix = "QUESTION_TARGET_" + index + "_UNSTORED_CONTENT=";
        warnings.removeIf(value -> value.startsWith(prefix));
        if (reason != null) warnings.add(prefix + reason);
    }

    private void restoreOptionalBodies(
            List<RepositoryEvidence> postponed, Map<String, RepositoryEvidence> enriched, BudgetState state,
            ContextRequest request, LinkedHashSet<String> warnings
    ) {
        int remaining = postponed.size();
        for (RepositoryEvidence original : postponed) {
            RepositoryEvidence current = enriched.get(original.reference());
            RepositoryEvidenceContent body = original.content();
            int slots = policy.getMaxEnrichedFiles() - state.enrichedFiles;
            int characters = Math.max(0, policy.getMaxTotalCharacters() - state.usedCharacters);
            int tokens = Math.max(0, request.budget().maximumTokens() - state.usedTokens);
            int retained = slots <= 0 ? 0
                    : Math.min(body.text().length(), Math.min(characters, tokens * 4) / remaining);
            remaining--;
            if (retained > 0 && retained < body.text().length()
                    && Character.isHighSurrogate(body.text().charAt(retained - 1))) retained--;
            RepositoryEvidence restored = original;
            if (retained < body.text().length()) {
                var reasons = new ArrayList<>(body.allocationReasons());
                reasons.add("PASSAGE_RESERVE_REALLOCATION");
                restored = original.withContent(new RepositoryEvidenceContent(
                        retained == 0 ? RepositoryEvidenceContent.Status.SKIPPED
                                : RepositoryEvidenceContent.Status.TRUNCATED,
                        retained == 0 ? null : body.text().substring(0, retained),
                        slots <= 0 ? "ENRICHED_FILE_LIMIT" : "CONTENT_REALLOCATED_FOR_PASSAGE_BUDGET",
                        body.policyId(), body.policyVersion(), body.revision(), body.allocationPolicyId(),
                        body.allocationPolicyVersion(), body.allocationRank(), reasons, null));
                warnings.add("CONTENT_REALLOCATION_FOR_PASSAGE_BUDGET");
            }
            replaceContent(current, restored, request, state, enriched, warnings);
        }
    }

    private ContextRequest withoutQuestion(ContextRequest request) {
        return new ContextRequest(request.analysisContext(), request.intent(),
                request.guidance(), request.validatedInsights(), request.contextPlan(),
                request.budget(), request.revisionScope(), null);
    }

    /** Story 0243: an explicitly requested file is enriched whatever its kind. */
    private boolean requestedFile(RepositoryEvidence evidence, ContextRequest request) {
        if (request.guidance() == null || request.guidance().priorities().isEmpty()) return false;
        String file = evidence.provenance() == null ? null : evidence.provenance().originatingFile();
        if (file == null) return false;
        String normalized = file.replace('\\', '/');
        return request.guidance().priorities().stream().map(value -> value.replace('\\', '/'))
                .anyMatch(requested -> normalized.equals(requested) || normalized.startsWith(requested + "/"));
    }

    private boolean requestedInObjective(RepositoryEvidence evidence, ContextRequest request) {
        String objective = request.intent() == null ? null : request.intent().objective();
        String file = evidence.provenance() == null ? null : evidence.provenance().originatingFile();
        return objective != null && file != null
                && objective.toLowerCase().contains(file.toLowerCase());
    }

    private int metadataTokenDelta(
            SelectedContentAllocationPolicy.Allocation allocation
    ) {
        RepositoryEvidence evidence = allocation.evidence();
        String revision = evidence.extractionMetadata().get("resolvedRevision");
        RepositoryEvidence metadataOnly = evidence.withContent(content(
                RepositoryEvidenceContent.Status.SKIPPED, null,
                BUDGET_EXHAUSTED, revision, allocation));
        return Math.max(0,
                metadataOnly.estimatedTokens() - evidence.estimatedTokens());
    }

    private RepositoryEvidence enrichEvidence(
            SelectedContentAllocationPolicy.Allocation allocation,
            ContextRequest request,
            BudgetState state,
            Map<String, Optional<SynchronizedWorkspace>> workspaces,
            int remainingCandidates,
            Map<String, SecureRepositoryContentReader.ReadResult> exactReads,
            boolean firstOnly
    ) {
        RepositoryEvidence evidence = allocation.evidence();
        String revision = evidence.extractionMetadata().get("resolvedRevision");
        if (!hasBody(evidence) && state.enrichedFiles >= policy.getMaxEnrichedFiles()) {
            return evidence.withContent(content(RepositoryEvidenceContent.Status.SKIPPED,
                    null, "ENRICHED_FILE_LIMIT", revision, allocation));
        }
        boolean questionAware = request.question() != null && !request.question().isBlank();
        PassageCapacity capacity = passageCapacity(
                request, state, evidence, allocation, revision, remainingCandidates);
        int maximumCharacters = capacity.characters();
        if (maximumCharacters < 1) {
            return evidence.withContent(content(RepositoryEvidenceContent.Status.SKIPPED,
                    null, questionAware ? capacity.limitingReason() : BUDGET_EXHAUSTED, revision, allocation));
        }
        Optional<SynchronizedWorkspace> workspace = workspace(
                evidence, request, revision, workspaces);
        if (workspace.isEmpty()) {
            return evidence.withContent(content(
                    RepositoryEvidenceContent.Status.UNAVAILABLE, null,
                    "WORKSPACE_UNAVAILABLE", revision, allocation));
        }
        String path = evidence.provenance().originatingFile();
        var pinned = workspace.orElseThrow();
        SecureRepositoryContentReader.ReadResult result = questionAware
                ? exactReads == null ? readPinned(pinned, path)
                        : exactReads.computeIfAbsent(evidence.reference(), ignored -> readPinned(pinned, path))
                : reader.read(workspace.orElseThrow(),
                        path, maximumCharacters);
        List<QuestionAwarePassageLocator.Passage> passages = List.of();
        boolean strictUnit = exactReads != null || evidence.extractionMetadata().containsKey("questionDiscovery");
        String source = result.text();
        if (questionAware
                && result.text() != null
                && result.status() == SecureRepositoryContentReader.ReadResult.Status.COMPLETE) {
            var located = strictUnit ? locateUnits(path, source, request, maximumCharacters, firstOnly)
                    : new QuestionAwarePassageLocator.UnitSelection(
                            passageLocator.locateComplementary(result.text(), request, maximumCharacters),
                            "PASSAGE_NOT_LOCALIZED");
            passages = located.passages();
            if (passages.isEmpty()) {
                return evidence.withContent(content(RepositoryEvidenceContent.Status.SKIPPED,
                        null, "COMPLETE_UNIT_EXCEEDS_BUDGET".equals(located.reason())
                                ? capacity.limitingReason() : located.reason(), revision, allocation));
            }
        }
        RepositoryEvidenceContent content = content(status(result.status()),
                passages.isEmpty() ? source : joinedText(passages), result.reason(), revision, allocation);
        if (!passages.isEmpty()) {
            content = withPassage(content, admittedRange(passages, revision));
        }
        RepositoryEvidence updated = evidence.withContent(content);
        int allowedTokens = request.budget().maximumTokens()
                - state.usedTokens + evidence.estimatedTokens();
        if (strictUnit && !passages.isEmpty() && updated.estimatedTokens() > allowedTokens) {
            int smallerLimit = content.text().length() - (updated.estimatedTokens() - allowedTokens) * 4;
            if (smallerLimit > 0) {
                var smaller = locateUnits(path, source, request, smallerLimit, firstOnly).passages();
                if (!smaller.isEmpty()) {
                    var reduced = content(status(result.status()), joinedText(smaller), result.reason(),
                            revision, allocation);
                    var candidate = evidence.withContent(withPassage(reduced, admittedRange(smaller, revision)));
                    if (candidate.estimatedTokens() <= allowedTokens) {
                        passages = smaller;
                        updated = candidate;
                    }
                }
            }
        }
        if (updated.estimatedTokens() <= allowedTokens) {
            return updated;
        }
        RepositoryEvidenceContent rejected = content(RepositoryEvidenceContent.Status.SKIPPED,
                null, "CONTENT_TOKEN_LIMIT", revision, allocation);
        if (!passages.isEmpty()) {
            rejected = withPassage(rejected, new RepositoryEvidenceContent.PassageRange(
                    passages.getFirst().startLine(), passages.getFirst().endLine(), revision,
                    "PASSAGE_EVICTED", "CONTENT_TOKEN_LIMIT",
                    List.of("PASSAGE_LOCALIZED", "PASSAGE_EVICTED"),
                    passageSegments(passages)));
        }
        return evidence.withContent(rejected);
    }

    private QuestionAwarePassageLocator.UnitSelection locateUnits(
            String path, String source, ContextRequest request, int maximumCharacters, boolean firstOnly
    ) {
        return passageLocator.locateUnits(path.toLowerCase(java.util.Locale.ROOT),
                source, request, maximumCharacters, firstOnly);
    }

    private String joinedText(List<QuestionAwarePassageLocator.Passage> passages) {
        return passages.stream().map(QuestionAwarePassageLocator.Passage::text)
                .collect(java.util.stream.Collectors.joining("\n"));
    }

    private SecureRepositoryContentReader.ReadResult readPinned(SynchronizedWorkspace workspace, String path) {
        return workspace.readPinned(() -> reader.readComplete(workspace, path, Integer.MAX_VALUE),
                () -> new SecureRepositoryContentReader.ReadResult(
                        SecureRepositoryContentReader.ReadResult.Status.UNAVAILABLE, null, "REVISION_UNAVAILABLE"));
    }

    private RepositoryEvidenceContent.PassageRange admittedRange(
            List<QuestionAwarePassageLocator.Passage> passages, String revision) {
        QuestionAwarePassageLocator.Passage first = passages.getFirst();
        return new RepositoryEvidenceContent.PassageRange(
                first.startLine(), first.endLine(), revision, "PASSAGE_ADMITTED", null,
                List.of("PASSAGE_LOCALIZED", "PASSAGE_ADMITTED"), passageSegments(passages));
    }

    private List<RepositoryEvidenceContent.PassageSegment> passageSegments(
            List<QuestionAwarePassageLocator.Passage> passages) {
        List<RepositoryEvidenceContent.PassageSegment> segments =
                new java.util.ArrayList<>();
        int offset = 0;
        for (QuestionAwarePassageLocator.Passage passage : passages) {
            if (!segments.isEmpty()) offset++; // newline separator in the single text value
            int end = offset + passage.text().codePointCount(0, passage.text().length());
            segments.add(new RepositoryEvidenceContent.PassageSegment(
                    passage.startLine(), passage.endLine(), offset, end));
            offset = end;
        }
        return List.copyOf(segments);
    }

    private RepositoryEvidenceContent withPassage(
            RepositoryEvidenceContent content,
            RepositoryEvidenceContent.PassageRange passage
    ) {
        return new RepositoryEvidenceContent(content.status(), content.text(),
                content.reason(), content.policyId(), content.policyVersion(),
                content.revision(), content.allocationPolicyId(),
                content.allocationPolicyVersion(), content.allocationRank(),
                content.allocationReasons(), passage);
    }

    private PassageCapacity passageCapacity(
            ContextRequest request,
            BudgetState state,
            RepositoryEvidence evidence,
            SelectedContentAllocationPolicy.Allocation allocation,
            String revision,
            int remainingCandidates
    ) {
        int existingContentCharacters = evidence.content() == null
                || evidence.content().text() == null ? 0 : evidence.content().text().length();
        int remainingCharacters = policy.getMaxTotalCharacters()
                - state.usedCharacters + existingContentCharacters;
        if (request.question() != null && !request.question().isBlank()) {
            // Convert the existing token reserve using the repository's shared
            // conservative estimator (four characters per token). This is a
            // derived counterpart, not an independent character percentage.
            remainingCharacters = Math.min(remainingCharacters,
                    state.passageCharactersAvailable() + existingContentCharacters);
        }
        int remainingTokens = request.budget().maximumTokens()
                - state.usedTokens - state.reservedMetadataTokens
                + (existingContentCharacters + 3) / 4;
        int remainingFileSlots = Math.max(1, Math.min(
                policy.getMaxEnrichedFiles() - state.enrichedFiles + (hasBody(evidence) ? 1 : 0),
                remainingCandidates));
        RepositoryEvidence metadataOnly = evidence.withContent(content(
                RepositoryEvidenceContent.Status.SKIPPED, null,
                BUDGET_EXHAUSTED, revision, allocation));
        int metadataTokens = Math.max(0,
                metadataOnly.estimatedTokens() - evidence.estimatedTokens());
        int contentTokensPerSlot = Math.max(0,
                remainingTokens / remainingFileSlots - metadataTokens);
        int perFile = policy.getMaxCharactersPerFile();
        int tokenCharacters = contentTokensPerSlot * 4;
        if (tokenCharacters <= Math.min(perFile, remainingCharacters)) {
            return new PassageCapacity(tokenCharacters, "CONTENT_TOKEN_LIMIT");
        }
        return new PassageCapacity(Math.min(perFile, remainingCharacters),
                perFile < remainingCharacters ? "CONTENT_PER_FILE_CHARACTER_LIMIT" : "CONTENT_CHARACTER_LIMIT");
    }

    private record PassageCapacity(int characters, String limitingReason) {}

    /**
     * Passage lookup runs before generic content gets its final share. Once the
     * admitted passage sizes are known, this reallocates already-collected
     * generic bodies deterministically into the remainder of the same
     * character ceiling. No text is hidden from accounting: shortened bodies
     * carry an explicit reason and the released capacity is available to the
     * deferred generic-enrichment pass.
     */
    private void reallocatePreloadedContent(
            List<RepositoryEvidence> selected,
            Map<String, RepositoryEvidence> enriched,
            BudgetState state,
            int maximumTokens,
            LinkedHashSet<String> warnings
    ) {
        List<RepositoryEvidence> current = selected.stream()
                .map(item -> enriched.getOrDefault(item.reference(), item))
                .toList();
        int passageCharacters = current.stream()
                .filter(item -> item.content() != null && item.content().text() != null
                        && item.content().passage() != null
                        && "PASSAGE_ADMITTED".equals(item.content().passage().state()))
                .mapToInt(item -> item.content().text().length()).sum();
        int remainingGenericCharacters = Math.max(
                0, policy.getMaxTotalCharacters() - passageCharacters);

        List<RepositoryEvidence> genericWithContent = current.stream()
                .filter(item -> item.content() != null && item.content().text() != null)
                .filter(item -> item.content().passage() == null
                        || !"PASSAGE_ADMITTED".equals(item.content().passage().state()))
                .toList();
        int genericCount = genericWithContent.size();
        boolean reallocated = false;
        for (RepositoryEvidence item : current) {
            RepositoryEvidence value = item;
            RepositoryEvidenceContent content = item.content();
            if (content != null && content.text() != null
                    && (content.passage() == null
                    || !"PASSAGE_ADMITTED".equals(content.passage().state()))) {
                int fairShare = genericCount == 0 ? 0
                        : remainingGenericCharacters / genericCount;
                int retained = Math.min(content.text().length(), fairShare);
                remainingGenericCharacters -= retained;
                genericCount--;
                if (retained < content.text().length()) {
                    List<String> reasons = new java.util.ArrayList<>(content.allocationReasons());
                    reasons.add("PASSAGE_RESERVE_REALLOCATION");
                    RepositoryEvidenceContent shortened = new RepositoryEvidenceContent(
                            RepositoryEvidenceContent.Status.TRUNCATED,
                            content.text().substring(0, retained),
                            "CONTENT_REALLOCATED_FOR_PASSAGE_BUDGET",
                            content.policyId(), content.policyVersion(), content.revision(),
                            content.allocationPolicyId(), content.allocationPolicyVersion(),
                            content.allocationRank(), reasons, null);
                    value = item.withContent(shortened);
                    reallocated = true;
                }
            }
            if (!value.equals(item)) enriched.put(item.reference(), value);
        }

        List<RepositoryEvidence> reconciled = selected.stream()
                .map(item -> enriched.getOrDefault(item.reference(), item))
                .toList();
        state.reconcile(reconciled, maximumTokens);
        if (reallocated) warnings.add("CONTENT_REALLOCATION_FOR_PASSAGE_BUDGET");
        state.addCharacterAccountingWarnings(warnings);
    }

    private void addWarning(
            RepositoryEvidenceContent value,
            LinkedHashSet<String> warnings
    ) {
        if ("ENRICHED_FILE_LIMIT".equals(value.reason())
                || "CONTENT_CHARACTER_LIMIT".equals(value.reason())
                || "CONTENT_PER_FILE_CHARACTER_LIMIT".equals(value.reason())
                || "CONTENT_TOKEN_LIMIT".equals(value.reason())
                || BUDGET_EXHAUSTED.equals(value.reason())) {
            warnings.add(LIMIT_WARNING);
        }
        if (value.status() == RepositoryEvidenceContent.Status.TRUNCATED) {
            warnings.add("CONTENT_ENRICHMENT_TRUNCATED");
        } else if (value.status() == RepositoryEvidenceContent.Status.UNAVAILABLE) {
            warnings.add("CONTENT_ENRICHMENT_UNAVAILABLE");
        } else if (value.status() == RepositoryEvidenceContent.Status.SKIPPED) {
            warnings.add("CONTENT_ENRICHMENT_SKIPPED");
        }
    }

    private Optional<SynchronizedWorkspace> workspace(
            RepositoryEvidence evidence,
            ContextRequest request,
            String revision,
            Map<String, Optional<SynchronizedWorkspace>> workspaces
    ) {
        String sourceId = evidence.provenance().repositoryLocation();
        if (request.documentaryStrict()) return request.documentaryCheckout(sourceId, revision);
        String key = sourceId + ":" + revision;
        return workspaces.computeIfAbsent(key, ignored -> {
            try {
                if (revision == null || revision.isBlank()) return Optional.empty();
                UUID id = UUID.fromString(sourceId);
                Optional<Source> found = sourceRepository
                        .findByIdAndProject_IdAndActiveTrue(id,
                                request.analysisContext().project().id());
                return found.map(source -> workspaceManager.synchronize(source, revision))
                        .filter(value -> id.equals(value.sourceId()) && revision.equals(value.resolvedRevision()))
                        .filter(value -> request.revisionScope() == null
                                || (id.equals(request.revisionScope().sourceId())
                                && revision.equals(request.revisionScope().resolvedRevision())));
            } catch (RuntimeException exception) {
                return Optional.empty();
            }
        });
    }

    private RepositoryEvidenceContent content(
            RepositoryEvidenceContent.Status status,
            String text,
            String reason,
            String revision,
            SelectedContentAllocationPolicy.Allocation allocation
    ) {
        return new RepositoryEvidenceContent(status, text, reason,
                RepositoryContentPolicy.POLICY_ID,
                RepositoryContentPolicy.POLICY_VERSION, revision,
                SelectedContentAllocationPolicy.POLICY_ID,
                SelectedContentAllocationPolicy.POLICY_VERSION,
                allocation.rank(), allocation.reasons());
    }

    private RepositoryEvidenceContent.Status status(
            SecureRepositoryContentReader.ReadResult.Status status
    ) {
        return RepositoryEvidenceContent.Status.valueOf(status.name());
    }

    public record EnrichmentResult(
            EvidenceSelector.SelectionResult selection,
            List<String> warnings
    ) {
        public EnrichmentResult {
            warnings = List.copyOf(warnings);
        }
    }

    private static final class BudgetState {
        private int usedTokens;
        private int usedCharacters;
        private int enrichedFiles;
        private int reservedMetadataTokens;
        private final int passageReservationTargetTokens;
        private final int passageReservationAvailableTokens;
        private final boolean passageAwareRequest;
        private int passageReservationRemainingTokens;
        private int passageReservationUsedTokens;
        private int passageGeneralCapacityUsedTokens;
        private int generalContentUsedTokens;
        private int releasedPassageReservationTokens;
        private int passageCharactersRemaining;
        private final int passageReservedCharacterBudget;
        private int passageGeneralCharactersRemaining;
        private final int passageCharacterBudget;

        private BudgetState(List<RepositoryEvidence> selected,
                int usedTokens, int reservedMetadataTokens, int maximumTokens,
                boolean passageAwareRequest, int maximumCharacters) {
            this.usedTokens = usedTokens;
            this.reservedMetadataTokens = reservedMetadataTokens;
            this.passageAwareRequest = passageAwareRequest;
            this.passageReservationTargetTokens = passageAwareRequest ? maximumTokens / 4 : 0;
            int currentlyAvailable = Math.max(0,
                    maximumTokens - usedTokens - reservedMetadataTokens);
            this.passageReservationRemainingTokens = Math.min(
                    passageReservationTargetTokens, currentlyAvailable);
            this.passageReservationAvailableTokens = passageReservationRemainingTokens;
            this.passageReservedCharacterBudget = Math.min(
                    maximumCharacters, passageReservationAvailableTokens * 4);
            int generallyAvailableTokens = Math.max(0,
                    maximumTokens - usedTokens - reservedMetadataTokens
                            - passageReservationAvailableTokens);
            this.passageGeneralCharactersRemaining = Math.min(
                    maximumCharacters - passageReservedCharacterBudget,
                    generallyAvailableTokens * 4);
            this.passageCharacterBudget = passageReservedCharacterBudget
                    + passageGeneralCharactersRemaining;
            this.passageCharactersRemaining = passageReservedCharacterBudget;
            this.usedCharacters = selected.stream().map(RepositoryEvidence::content)
                    .filter(java.util.Objects::nonNull)
                    .map(RepositoryEvidenceContent::text)
                    .filter(java.util.Objects::nonNull)
                    .mapToInt(String::length).sum();
            this.enrichedFiles = (int) selected.stream().map(RepositoryEvidence::content)
                    .filter(java.util.Objects::nonNull)
                    .filter(content -> content.text() != null).count();
        }

        private void releaseMetadata(int tokens) {
            reservedMetadataTokens = Math.max(0,
                    reservedMetadataTokens - tokens);
        }

        private void accountFor(
                RepositoryEvidence original,
                RepositoryEvidence enriched,
                boolean admittedPassage
        ) {
            int tokenDelta = enriched.estimatedTokens() - original.estimatedTokens();
            usedTokens += tokenDelta;
            int positiveDelta = Math.max(0, tokenDelta);
            if (admittedPassage) {
                int reserved = Math.min(positiveDelta, passageReservationRemainingTokens);
                passageReservationRemainingTokens -= reserved;
                passageReservationUsedTokens += reserved;
                passageGeneralCapacityUsedTokens += positiveDelta - reserved;
                int previous = original.content() != null && original.content().passage() != null
                        && "PASSAGE_ADMITTED".equals(original.content().passage().state())
                        && original.content().text() != null ? original.content().text().length() : 0;
                int passageCharacters = Math.max(0, enriched.content().text().length() - previous);
                int reservedCharacters = Math.min(
                        passageCharactersRemaining, passageCharacters);
                passageCharactersRemaining -= reservedCharacters;
                passageGeneralCharactersRemaining = Math.max(0,
                        passageGeneralCharactersRemaining
                                - (passageCharacters - reservedCharacters));
            } else {
                generalContentUsedTokens += positiveDelta;
            }
            int previousCharacters = original.content() == null
                    || original.content().text() == null ? 0 : original.content().text().length();
            int nextCharacters = enriched.content() == null
                    || enriched.content().text() == null ? 0 : enriched.content().text().length();
            usedCharacters += nextCharacters - previousCharacters;
            enrichedFiles += (nextCharacters > 0 ? 1 : 0) - (previousCharacters > 0 ? 1 : 0);
        }

        private boolean fits(
                RepositoryEvidence original,
                RepositoryEvidence enriched,
                int maximumTokens
        ) {
            return usedTokens + enriched.estimatedTokens()
                    - original.estimatedTokens() <= maximumTokens;
        }

        private void releaseUnusedPassageReservation() {
            releasedPassageReservationTokens += passageReservationRemainingTokens;
            passageReservationRemainingTokens = 0;
        }

        private void reconcile(List<RepositoryEvidence> selected, int maximumTokens) {
            usedTokens = selected.stream()
                    .mapToInt(RepositoryEvidence::estimatedTokens).sum();
            usedCharacters = selected.stream().map(RepositoryEvidence::content)
                    .filter(java.util.Objects::nonNull)
                    .map(RepositoryEvidenceContent::text)
                    .filter(java.util.Objects::nonNull)
                    .mapToInt(String::length).sum();
            enrichedFiles = (int) selected.stream().map(RepositoryEvidence::content)
                    .filter(java.util.Objects::nonNull)
                    .filter(content -> content.text() != null && !content.text().isEmpty())
                    .count();
            if (usedTokens > maximumTokens) {
                throw new IllegalStateException(
                        "Content reallocation exceeded the selected token budget");
            }
        }

        private void addCharacterAccountingWarnings(LinkedHashSet<String> warnings) {
            warnings.add("PASSAGE_CHARACTER_BUDGET_TARGET=" + passageCharacterBudget);
            warnings.add("PASSAGE_CHARACTER_BUDGET_RESERVED="
                    + passageReservedCharacterBudget);
            warnings.add("PASSAGE_CHARACTER_BUDGET_USED_RESERVED="
                    + (passageReservedCharacterBudget - passageCharactersRemaining));
            warnings.add("PASSAGE_CHARACTER_BUDGET_USED_GENERAL="
                    + (passageCharacterBudget - passageReservedCharacterBudget
                            - passageGeneralCharactersRemaining));
            warnings.add("PASSAGE_CHARACTER_BUDGET_RELEASED="
                    + (passageCharactersRemaining + passageGeneralCharactersRemaining));
        }

        private int passageCharactersAvailable() {
            return passageCharactersRemaining + passageGeneralCharactersRemaining;
        }

        private void addAccountingWarnings(LinkedHashSet<String> warnings) {
            if (!passageAwareRequest) return;
            warnings.add("PASSAGE_BUDGET_TARGET_TOKENS=" + passageReservationTargetTokens);
            warnings.add("PASSAGE_BUDGET_AVAILABLE_TOKENS="
                    + passageReservationAvailableTokens);
            warnings.add("PASSAGE_BUDGET_USED_RESERVED_TOKENS="
                    + passageReservationUsedTokens);
            warnings.add("PASSAGE_BUDGET_PASSAGE_TOKENS="
                    + (passageReservationUsedTokens + passageGeneralCapacityUsedTokens));
            warnings.add("PASSAGE_BUDGET_USED_GENERAL_TOKENS="
                    + (passageGeneralCapacityUsedTokens + generalContentUsedTokens));
            warnings.add("PASSAGE_BUDGET_RELEASED_TOKENS="
                    + releasedPassageReservationTokens);
        }
    }
}
