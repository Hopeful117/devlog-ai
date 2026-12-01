package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.ai.engine.client.AIEngineClient;
import com.hopeful117.devlogai.ai.engine.dto.PromptRequest;
import com.hopeful117.devlogai.ai.reference.AiReferenceRegistryFactory;
import com.hopeful117.devlogai.ai.task.dto.request.SubmitAiTaskRequest;
import com.hopeful117.devlogai.ai.task.dto.request.FailAiTaskRequest;
import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.ai.task.entity.AiTaskType;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.ai.task.service.AiTaskService;
import com.hopeful117.devlogai.aicredentialbinding.entity.AiCredentialBinding;
import com.hopeful117.devlogai.aicredentialbinding.service.AiCredentialBindingService;
import com.hopeful117.devlogai.aicredentialbinding.service.AiEngineBindingClient;
import com.hopeful117.devlogai.aicredentialbinding.service.AiTaskExecutionAuthorizationService;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.analysis.entity.Analysis;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.analysis.repository.AnalysisRepository;
import com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef;
import com.hopeful117.devlogai.contracts.storycontextagent.StoryContextAgentProtocolV1;
import com.hopeful117.devlogai.engineeringcontext.CanonicalEngineeringContext;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import com.hopeful117.devlogai.intent.service.IntentCatalog;
import com.hopeful117.devlogai.aicatalog.service.AiProviderCatalogService;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.storycontextanalysis.policy.StoryContextCompletionPolicyResolver;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextOperationService;
import com.hopeful117.devlogai.shared.evidence.EvidencePathValidator;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.ObjectMapper;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/** Creates the immutable Core snapshot and submits the prepared task to the AI engine. */
@Service
public class StoryContextSubmissionService {
    @org.springframework.beans.factory.annotation.Autowired
    private StoryContextOperationService operationService;
    @org.springframework.beans.factory.annotation.Autowired
    private org.springframework.transaction.PlatformTransactionManager transactionManager;
    private static final String INTENT_VERSION = "v1";
    private static final String INVESTIGATION_PROTOCOL_VERSION = "story-context-agent-protocol/v2";
    private static final int MAX_INVESTIGATION_STEPS = 100;
    private static final int MAX_INVESTIGATION_RETRIEVAL_CALLS = 100;
    private static final int MAX_INVESTIGATION_EVIDENCE_ITEMS = 1_000;
    private static final long MAX_INVESTIGATION_BYTES = 10_000_000L;
    private static final long MAX_INVESTIGATION_TOKENS = 2_000_000L;
    private static final long MAX_INVESTIGATION_ELAPSED_MILLIS = 600_000L;
    private static final int MAX_INVESTIGATION_PROVIDER_OUTPUT_TOKENS = 100_000;
    /** Story 0244: time beyond the investigation budget for submission, dispatch and the final callback. */
    static final long INVESTIGATION_DEADLINE_MARGIN_SECONDS = 120L;

    @org.springframework.beans.factory.annotation.Value("${ai-task.timeout-seconds:300}")
    private long taskTimeoutSeconds = 300L;

    private final IntentCatalog intentCatalog;
    private final AiTaskService aiTaskService;
    private final AIEngineClient aiEngineClient;
    private final AiTaskRepository aiTaskRepository;
    private final AnalysisRepository analysisRepository;
    private final ObjectMapper objectMapper;
    private final StoryContextDigestService digestService;
    private final AiCredentialBindingService credentialBindingService;
    private final AiEngineBindingClient aiEngineBindingClient;
    private final AiTaskExecutionAuthorizationService taskAuthorizationService;
    private final StoryContextBudgetPreflight budgetPreflight;

    @Autowired
    public StoryContextSubmissionService(
            IntentCatalog intentCatalog, AiTaskService aiTaskService, AIEngineClient aiEngineClient,
            AiTaskRepository aiTaskRepository, AnalysisRepository analysisRepository, ObjectMapper objectMapper,
             StoryContextDigestService digestService, AiCredentialBindingService credentialBindingService,
             AiEngineBindingClient aiEngineBindingClient,
             AiTaskExecutionAuthorizationService taskAuthorizationService,
             AiProviderCatalogService providerCatalog,
             StoryContextCompletionPolicyResolver completionPolicyResolver) {
        this(intentCatalog, aiTaskService, aiEngineClient, aiTaskRepository, analysisRepository, objectMapper,
                digestService, credentialBindingService, aiEngineBindingClient, taskAuthorizationService,
                providerCatalog, completionPolicyResolver, true);
    }

    private StoryContextSubmissionService(
            IntentCatalog intentCatalog, AiTaskService aiTaskService, AIEngineClient aiEngineClient,
            AiTaskRepository aiTaskRepository, AnalysisRepository analysisRepository, ObjectMapper objectMapper,
             StoryContextDigestService digestService, AiCredentialBindingService credentialBindingService,
              AiEngineBindingClient aiEngineBindingClient, AiTaskExecutionAuthorizationService taskAuthorizationService,
              AiProviderCatalogService providerCatalog, StoryContextCompletionPolicyResolver completionPolicyResolver,
              boolean ignored) {
        this.intentCatalog = intentCatalog;
        this.aiTaskService = aiTaskService;
        this.aiEngineClient = aiEngineClient;
        this.aiTaskRepository = aiTaskRepository;
        this.analysisRepository = analysisRepository;
        this.objectMapper = objectMapper;
        this.digestService = digestService;
        this.credentialBindingService = credentialBindingService;
        this.aiEngineBindingClient = aiEngineBindingClient;
        this.taskAuthorizationService = taskAuthorizationService;
        this.budgetPreflight = new StoryContextBudgetPreflight(providerCatalog, objectMapper, completionPolicyResolver);
    }

    public StoryContextSubmissionService(
            IntentCatalog intentCatalog, AiTaskService aiTaskService, AIEngineClient aiEngineClient,
            AiTaskRepository aiTaskRepository, AnalysisRepository analysisRepository, ObjectMapper objectMapper,
            StoryContextDigestService digestService, StoryContextCompletionPolicyResolver completionPolicyResolver) {
        this(intentCatalog, aiTaskService, aiEngineClient, aiTaskRepository, analysisRepository,
                objectMapper, digestService, null, null, null, new AiProviderCatalogService(), completionPolicyResolver);
    }

    public StoryContextSubmissionService(
            IntentCatalog intentCatalog, AiTaskService aiTaskService, AIEngineClient aiEngineClient,
            AiTaskRepository aiTaskRepository, AnalysisRepository analysisRepository, ObjectMapper objectMapper,
            StoryContextDigestService digestService, AiCredentialBindingService credentialBindingService,
             AiEngineBindingClient aiEngineBindingClient,
             AiTaskExecutionAuthorizationService taskAuthorizationService,
             StoryContextCompletionPolicyResolver completionPolicyResolver) {
        this(intentCatalog, aiTaskService, aiEngineClient, aiTaskRepository, analysisRepository,
                objectMapper, digestService, credentialBindingService, aiEngineBindingClient,
                taskAuthorizationService, new AiProviderCatalogService(), completionPolicyResolver);
    }

    @Transactional(propagation = org.springframework.transaction.annotation.Propagation.NOT_SUPPORTED)
    public UUID submit(PreparedStoryContext prepared, Map<String, Object> guidance,
                       String submissionDigest, String idempotencyKeyHash) {
        return submit(prepared, guidance, submissionDigest, idempotencyKeyHash, null, null, null, true, null);
    }

    @Transactional(propagation = org.springframework.transaction.annotation.Propagation.NOT_SUPPORTED)
    public UUID submit(PreparedStoryContext prepared, Map<String, Object> guidance,
                       String submissionDigest, String idempotencyKeyHash,
                       AuthenticatedPrincipal principal, String provider) {
        return submit(prepared, guidance, submissionDigest, idempotencyKeyHash, null, principal, provider, true, null);
    }

    @Transactional(propagation = org.springframework.transaction.annotation.Propagation.NOT_SUPPORTED)
    public UUID submit(PreparedStoryContext prepared, Map<String, Object> guidance,
                       String submissionDigest, String idempotencyKeyHash, String idempotencyScopeHash,
                       AuthenticatedPrincipal principal, String provider) {
        return submit(prepared, guidance, submissionDigest, idempotencyKeyHash, idempotencyScopeHash,
                principal, provider, true, null);
    }

    @Transactional(propagation = org.springframework.transaction.annotation.Propagation.NOT_SUPPORTED)
    public UUID submit(PreparedStoryContext prepared, Map<String, Object> guidance,
                       String submissionDigest, String idempotencyKeyHash, String idempotencyScopeHash,
                       AuthenticatedPrincipal principal, String provider,
                       StoryContextOperationService.Lease operationLease) {
        return submit(prepared, guidance, submissionDigest, idempotencyKeyHash, idempotencyScopeHash,
                principal, provider, true, operationLease);
    }

    @Transactional(propagation = org.springframework.transaction.annotation.Propagation.NOT_SUPPORTED)
    public UUID reserveCredentialBinding(PreparedStoryContext prepared, Map<String, Object> guidance,
                                         String submissionDigest, String idempotencyKeyHash,
                                         String idempotencyScopeHash, AuthenticatedPrincipal principal,
                                         String provider) {
        return submit(prepared, guidance, submissionDigest, idempotencyKeyHash, idempotencyScopeHash,
                principal, provider, false, null);
    }

    private UUID submit(PreparedStoryContext prepared, Map<String, Object> guidance,
                        String submissionDigest, String idempotencyKeyHash, String idempotencyScopeHash,
                        AuthenticatedPrincipal principal, String provider, boolean dispatch,
                        StoryContextOperationService.Lease operationLease) {
        UUID operationId = operationLease == null ? null : operationLease.operationId();
        String projectSlug = prepared.projectSlug();
        UUID storyId = prepared.storyId();
        String requestedIntent = prepared.intent();
        List<String> files = prepared.files();
        CanonicalEngineeringContext canonicalContext = prepared.canonicalContext();
        Map<String, Object> projection = prepared.projection();
        validateInvestigationGuidance(guidance);
        IntentDefinition intent = intentCatalog.resolve(requestedIntent, INTENT_VERSION);
        UserGuidance userGuidance = mapGuidance(guidance);
        String projectionDigest = prepared.projectionDigest();
        String contextDigest = canonicalContext.contextDigest();
        if (contextDigest == null || contextDigest.isBlank()) {
            throw new IllegalStateException("Canonical context digest is required before submission");
        }

        Map<String, Object> groundingContract = buildGroundingContract(canonicalContext, projectSlug, guidance);
        AiTask task = persistTaskAndSnapshot(
                prepared, guidance, submissionDigest, idempotencyKeyHash, idempotencyScopeHash,
                requestedIntent, intent, projection, canonicalContext, projectionDigest,
                contextDigest, groundingContract, projectSlug, storyId, files, operationLease);
        Map<String, Object> snapshot = task.getContextSnapshot();
        UUID bindingId = null;
        String authorizedProvider = null;
        String authorizedModel = null;
        Map<String, Object> authorizedParameters = Map.of();
        if (principal != null) {
            if (taskAuthorizationService == null || aiEngineBindingClient == null) {
                throw new IllegalStateException("user-bound AI task authorization is not configured");
            }
            var authorization = taskAuthorizationService.authorizeAndIssue(principal, task);
            bindingId = authorization.binding().getId();
            authorizedProvider = authorization.provider();
            authorizedModel = authorization.model();
            authorizedParameters = authorization.allowedParameters();
            task.setCredentialBindingId(bindingId);
            task.setProvider(authorizedProvider);
            task.setModelIdentifier(authorizedModel);
            aiEngineBindingClient.register(authorization.binding());
            snapshot.put("allowedParameters", authorizedParameters);
            task.setContextSnapshot(snapshot);
        } else if (provider != null) {
            throw new IllegalStateException("authenticated principal is required for user-bound AI execution");
        }
        Map<String, Object> metadata = new LinkedHashMap<>();
        metadata.put("projectSlug", projectSlug);
        if (storyId != null) {
            metadata.put("storyId", storyId.toString());
        }
        metadata.put("contextDigest", contextDigest);
        metadata.put("projectionDigest", projectionDigest);
        metadata.put("protocolVersion", StoryContextAgentProtocolV1.PROTOCOL_VERSION);
        metadata.put("contractVersion", projection.get("contractVersion"));
        metadata.put("projectionVersion", projection.get("projectionVersion"));
        metadata.put("scope", snapshot.get("scope"));
        metadata.put("freshness", projection.get("freshness"));
        metadata.put("groundingDigest", digestService.sha256(digestService.canonicalJson(groundingContract)));
        metadata.put("storyAgentContractVersion", projection.get("contractVersion"));
        addQ1EvaluationBudget(metadata, guidance);
        if (metadata.containsKey("q1Evaluation")) {
            snapshot.put("q1Evaluation", metadata.get("q1Evaluation"));
        }
        Object investigation = snapshot.get("investigation");
        if (investigation instanceof Map<?, ?> initialized
                && Boolean.TRUE.equals(initialized.get("initialized"))) {
            metadata.put("investigation", investigation);
        }
        if (bindingId != null) {
            metadata.put("credentialBindingId", bindingId.toString());
            metadata.put("provider", authorizedProvider);
            metadata.put("modelIdentifier", authorizedModel);
        }
        metadata.put("lossLedgerVersion", ContextLossLedger.VERSION);
        PromptRequest prompt = new PromptRequest(
                UUID.randomUUID(), task.getCorrelationId(), prepared.project().getId(), task.getId(),
                AiTaskType.STORY_CONTEXT_ANALYSIS, intent, userGuidance, projection, intent.outputSchema(),
                 groundingContract, metadata, contextDigest, null, projectionDigest,
                 bindingId, authorizedProvider, authorizedModel, authorizedParameters);
        StoryContextBudgetPreflight.Result budget = budgetPreflight.check(prompt);
        prompt = prompt.withAllowedParameters(budget.effectiveParameters());
        snapshot.put("allowedParameters", budget.accepted()
                ? budget.effectiveParameters() : authorizedParameters);
        snapshot.put("budgetAccounting", budgetAccounting(budget));
        ContextLossLedger lossLedger = ContextLossLedger.capture(
                canonicalContext, projection, budget, objectMapper, task.getId().toString());
        Map<String, Object> lossAccounting = objectMapper.convertValue(lossLedger, Map.class);
        snapshot.put("lossAccounting", lossAccounting);
        task.setContextSnapshot(snapshot);
        applyInvestigationDeadline(task, snapshot.get("investigation"));
        aiTaskRepository.save(task);
        if (!budget.accepted()) {
            aiTaskService.failSubmission(task.getId(),
                    new FailAiTaskRequest(budget.code(), budget.message()));
            throw new IllegalStateException(budget.message());
        }
        if (dispatch) {
            if (operationLease != null) {
                operationService.beginDispatch(operationLease);
            }
            aiTaskService.submit(task.getId(), new SubmitAiTaskRequest(null));
            long dispatchStartedAt = System.nanoTime();
            try {
                var submission = aiEngineClient.submit(prompt);
                AiTask submittedTask = aiTaskRepository.findById(task.getId())
                        .orElseThrow(() -> new IllegalStateException("Submitted AI task disappeared"));
                submittedTask.setExternalJobId(submission.externalJobId());
                submittedTask.setAiEngineAcceptedAt(submission.acceptedAt());
                submittedTask.setAiEngineSubmissionDurationMs(elapsedMillis(dispatchStartedAt));
                submittedTask.setAiEngineSubmissionError(null);
                aiTaskRepository.save(submittedTask);
            } catch (RuntimeException exception) {
                AiTask latestTask = aiTaskRepository.findById(task.getId())
                        .orElseThrow(() -> new IllegalStateException("Submitted AI task disappeared"));
                latestTask.setAiEngineSubmissionDurationMs(elapsedMillis(dispatchStartedAt));
                latestTask.setAiEngineSubmissionError(boundedMessage(exception.getMessage()));
                aiTaskRepository.save(latestTask);
                throw exception;
            }
            if (operationLease != null) operationService.dispatchAccepted(operationLease);
        }
        return task.getId();
    }

    /**
     * Keeps the Core-owned Analysis, AiTask, immutable initial snapshot and
     * operation-to-task link in one short database transaction. No provider or
     * binding-client I/O is performed in this boundary.
     */
    private AiTask persistTaskAndSnapshot(
            PreparedStoryContext prepared, Map<String, Object> guidance, String submissionDigest,
            String idempotencyKeyHash, String idempotencyScopeHash, String requestedIntent,
            IntentDefinition intent, Map<String, Object> projection,
            CanonicalEngineeringContext canonicalContext, String projectionDigest,
            String contextDigest, Map<String, Object> groundingContract, String projectSlug,
            UUID storyId, List<String> files, StoryContextOperationService.Lease operationLease) {
        java.util.function.Supplier<AiTask> persistence = () -> {
            Analysis analysis = analysisRepository.save(Analysis.builder()
                    .project(prepared.project())
                    .type(AnalysisType.STORY_CONTEXT_ANALYSIS)
                    .intentId(requestedIntent)
                    .intentVersion(INTENT_VERSION)
                    .status(AnalysisStatus.IN_PROGRESS)
                    .startedAt(Instant.now())
                    .build());
            AiTask task = aiTaskService.createForStoryContextAnalysisEntity(
                    analysis.getId(), AiTaskType.STORY_CONTEXT_ANALYSIS, requestedIntent,
                    INTENT_VERSION, intent.promptTemplate(), projection, contextDigest, groundingContract,
                    guidance, AiReferenceRegistryFactory.createForStoryContext(canonicalContext.authorizedReferences()));
            task.setSelectionDigest(null);
            task.setContextDigest(contextDigest);
            task.setProjectionDigest(projectionDigest);
            task.setSubmissionDigest(submissionDigest);
            task.setIdempotencyKeyHash(idempotencyKeyHash);
            task.setIdempotencyScopeHash(idempotencyScopeHash);
            Map<String, Object> snapshot = buildExecutionSnapshot(
                    task, canonicalContext, projection, projectionDigest, projectSlug, storyId,
                    requestedIntent, files, prepared.question(), guidance, groundingContract, submissionDigest);
            task.setContextSnapshot(snapshot);
            aiTaskRepository.save(task);
            aiTaskRepository.flush();
            if (operationLease != null) {
                if (operationService == null) {
                    throw new IllegalStateException("Story Context operation persistence is not configured");
                }
                operationService.taskCreated(operationLease, task.getId());
            }
            return task;
        };
        if (transactionManager == null) return persistence.get();
        org.springframework.transaction.support.TransactionTemplate transaction =
                new org.springframework.transaction.support.TransactionTemplate(transactionManager);
        transaction.setPropagationBehavior(
                org.springframework.transaction.TransactionDefinition.PROPAGATION_REQUIRES_NEW);
        return transaction.execute(status -> persistence.get());
    }

    private static void addQ1EvaluationBudget(Map<String, Object> metadata, Map<String, Object> guidance) {
        Object evaluationValue = guidance == null ? null : guidance.get("evaluation");
        if (!(evaluationValue instanceof Map<?, ?> evaluation)) {
            return;
        }
        Object q1Value = evaluation.get("q1Evaluation");
        if (!(q1Value instanceof Map<?, ?> q1)) {
            return;
        }
        Object contractValue = q1.get("contract");
        if (!(contractValue instanceof String contract)
                || !Set.of("devlog-ai-q1-technical-budgets-v1",
                "devlog-ai-q1-technical-budgets-v2").contains(contract)
                || !(q1.get("technicalBudgets") instanceof Map<?, ?> budgets)) {
            throw new IllegalArgumentException("Q1 technical budget contract is unsupported or malformed");
        }
        Map<String, Object> accepted = new LinkedHashMap<>();
        List<String> budgetKeys = new java.util.ArrayList<>(List.of(
                "maxModelTurns", "maxProviderCalls", "maxToolOrActionOperations",
                "maxReadBytesPerOperation", "maxWallClockSeconds",
                "maxOutputTokensPerResponse"));
        if ("devlog-ai-q1-technical-budgets-v1".equals(contract)) {
            budgetKeys.add(4, "maxReadTokensPerOperation");
        }
        if (budgets.size() != budgetKeys.size()) {
            throw new IllegalArgumentException("Q1 technical budget dimensions do not match contract");
        }
        for (String key : budgetKeys) {
            Object value = budgets.get(key);
            if (!(value instanceof Integer number) || number <= 0) {
                throw new IllegalArgumentException("Q1 technical budget is invalid: " + key);
            }
            accepted.put(key, number);
        }
        metadata.put("q1Evaluation", Map.of(
                "contract", contract,
                "technicalBudgets", accepted,
                "deadlineAt", Instant.now().plusSeconds(
                        (Integer) accepted.get("maxWallClockSeconds")).toString()
        ));
    }

    private long elapsedMillis(long startedAt) {
        return (System.nanoTime() - startedAt) / 1_000_000;
    }

    private String boundedMessage(String message) {
        if (message == null || message.isBlank()) return "AI Engine submission failed";
        return message.length() <= 5000 ? message : message.substring(0, 5000);
    }

    /**
     * Story 0244: an investigation task may legitimately run for its whole
     * authorized elapsed budget. Its deadline covers that budget plus a fixed
     * margin, never less than the default task timeout. Other tasks keep the
     * default deadline set at submission.
     */
    void applyInvestigationDeadline(AiTask task, Object investigation) {
        if (task.getDeadlineAt() != null
                || !(investigation instanceof Map<?, ?> initialized)
                || !Boolean.TRUE.equals(initialized.get("initialized"))
                || !(initialized.get("budget") instanceof Map<?, ?> budget)
                || !(budget.get("maximumElapsedMillis") instanceof Number elapsed)) {
            return;
        }
        long budgetSeconds = Math.min(elapsed.longValue(), MAX_INVESTIGATION_ELAPSED_MILLIS) / 1000L;
        long seconds = Math.max(taskTimeoutSeconds, budgetSeconds + INVESTIGATION_DEADLINE_MARGIN_SECONDS);
        task.setDeadlineAt(java.time.Instant.now().plusSeconds(seconds));
    }

    private Map<String, Object> budgetAccounting(StoryContextBudgetPreflight.Result budget) {
        Map<String, Object> accounting = new LinkedHashMap<>();
        accounting.put("preflightOutcome", budget.outcome());
        accounting.put("promptPolicyVersion", StoryContextBudgetPreflight.PROMPT_POLICY_VERSION);
        if (budget.policyVersion() != null) accounting.put("completionPolicyVersion", budget.policyVersion());
        if (budget.complexityClass() != null) accounting.put("complexityClass", budget.complexityClass());
        if (budget.measurementCertainty() != null) accounting.put("measurementCertainty", budget.measurementCertainty());
        accounting.put("measurementUnit", "tokens");
        accounting.put("measurementStatus", budget.inputEstimate() >= 0 ? "ESTIMATED" : "UNKNOWN");
        if (budget.inputEstimate() >= 0) accounting.put("inputEstimate", budget.inputEstimate());
        if (budget.outputLimit() >= 0) accounting.put("outputLimit", budget.outputLimit());
        if (budget.requiredOutputLimit() > 0) accounting.put("requiredOutputLimit", budget.requiredOutputLimit());
        if (budget.targetOutputLimit() >= 0) accounting.put("targetOutputLimit", budget.targetOutputLimit());
        accounting.put("outputLimitSource", budget.outputLimitSource());
        if (budget.capacity() >= 0) accounting.put("modelCapacity", budget.capacity());
        if (budget.code() != null) accounting.put("failureCode", budget.code());
        if (budget.message() != null) accounting.put("failureMessage", budget.message());
        return accounting;
    }

    private Map<String, Object> buildGroundingContract(
            CanonicalEngineeringContext canonical, String projectSlug, Map<String, Object> guidance) {
        Map<String, Object> contract = new LinkedHashMap<>();
        String revision = StoryContextAgentProjectionV1.canonicalRevision(canonical);
        contract.put("allowedGroundingReferences", canonical.authorizedReferences().stream().map(ref -> {
            Map<String, Object> entry = new LinkedHashMap<>();
            entry.put("type", "REPOSITORY_EVIDENCE");
            entry.put("ref", ref.reference());
            entry.put("coreReference", ref.reference());
            entry.put("taskReference", ref.reference());
            entry.put("scope", "PROJECT_REVISION");
            entry.put("project", projectSlug);
            entry.put("revision", revision);
            entry.put("provenance", canonical.provenanceByReference().get(ref.reference()));
            entry.put("resource", ref.resource());
            entry.put("trust", canonical.trustByReference().getOrDefault(ref.reference(), "UNKNOWN"));
            return entry;
        }).toList());
        contract.put("groundingContractVersion", "story-context-grounding/v1");
        boolean required = guidance != null && Boolean.TRUE.equals(guidance.get("causalAnswerRequired"));
        contract.put("causalAnswerRequired", required);
        if (required && guidance.get("causalRelationship") instanceof Map<?, ?> relationship) {
            Object source = relationship.get("source"), target = relationship.get("target");
            if (source instanceof String sourceValue && !sourceValue.isBlank()
                    && target instanceof String targetValue && !targetValue.isBlank()) {
                contract.put("causalContractVersion", "V2");
                contract.put("causalQuestion", Map.of("source", sourceValue, "target", targetValue,
                        "relationAsked", guidance.getOrDefault("relationAsked", "CAUSAL"), "answerRequired", true));
                contract.put("causalRelationship", Map.of("source", sourceValue, "target", targetValue));
            }
        }
        if (required && !contract.containsKey("causalQuestion")) {
            throw new IllegalArgumentException("causalAnswerRequired requires a valid causalRelationship");
        }
        return contract;
    }

    private Map<String, Object> buildExecutionSnapshot(
            AiTask task, CanonicalEngineeringContext canonical, Map<String, Object> projection,
            String projectionDigest, String projectSlug, UUID storyId, String intent, List<String> files,
            String question, Map<String, Object> guidance, Map<String, Object> groundingContract,
            String submissionDigest) {
        Map<String, Object> snapshot = new LinkedHashMap<>(
                task.getContextSnapshot() == null ? Map.of() : task.getContextSnapshot());
        snapshot.put("protocolVersion", StoryContextAgentProtocolV1.PROTOCOL_VERSION);
        snapshot.put("aiTaskId", task.getId());
        snapshot.put("snapshotId", task.getId());
        snapshot.put("contextDigest", canonical.contextDigest());
        snapshot.put("projectionDigest", projectionDigest);
        snapshot.put("contextVersion", canonical.contextVersion());
        snapshot.put("projectionVersion", projection.get("projectionVersion"));
        Map<String, Object> scope = new LinkedHashMap<>();
        scope.put("projectSlug", projectSlug);
        scope.put("storyId", storyId == null ? null : storyId.toString());
        scope.put("intent", intent);
        scope.put("files", files == null ? List.of() : List.copyOf(files));
        if (question != null) scope.put("question", question);
        if (projection.get("executionScope") instanceof Map<?, ?> executionScope) {
            executionScope.forEach((key, value) -> {
                if (key instanceof String stringKey) scope.put(stringKey, value);
            });
        }
        snapshot.put("scope", scope);
        snapshot.put("executionScope", projection.getOrDefault("executionScope", Map.of()));
        snapshot.put("provenance", provenance(canonical));
        Object requestEcho = projection.get("requestEcho");
        snapshot.put("requestEcho", requestEcho instanceof Map<?, ?> map
                ? new LinkedHashMap<>(map) : valueMap(canonical.requestEcho()));
        Object normalizedFreshness = projection.get("freshness");
        snapshot.put("freshness", normalizedFreshness);
        snapshot.put("contextFreshness", normalizedFreshness);
        snapshot.put("revisions", revisions(canonical));
        snapshot.put("policy", Map.of("contractVersion", projection.get("projectionVersion"),
                "projectionDigest", projectionDigest,
                "selection", "CORE_CANONICAL_ONLY", "retrieval", "NONE",
                "allowListVersion", "typed-grounding-v1"));
        snapshot.put("budgets", budgets(canonical));
        snapshot.put("accounting", canonical.accounting());
        snapshot.put("truncation", truncation(canonical));
        snapshot.put("warnings", warnings(canonical));
        snapshot.put("referenceMapping", task.getAiReferenceMappingSnapshot() == null
                ? Map.of("contractVersion", "AI_REFERENCE_MAPPING_V1", "mappingDigest", "EMPTY",
                "bindings", List.of(), "architectureKnowledgeReferences", List.of())
                : task.getAiReferenceMappingSnapshot());
        snapshot.put("allowListVersion", "typed-grounding-v1");
        snapshot.put("groundingContract", groundingContract);
        snapshot.put("groundingDigest", digestService.sha256(digestService.canonicalJson(groundingContract)));
        snapshot.put("canonicalContext", valueMap(canonical));
        snapshot.put("projection", projection);
        snapshot.put("guidance", guidance == null ? Map.of() : new LinkedHashMap<>(guidance));
        initializeInvestigation(snapshot, guidance, canonical, projectSlug, storyId, intent, files);
        snapshot.put("status", "SUBMITTED");
        snapshot.put("submissionDigest", submissionDigest);
        StoryContextAgentProtocolV1.requireSnapshotIdentity(snapshot, task.getId(), canonical.contextDigest(), projectionDigest);
        return snapshot;
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> valueMap(Object value) {
        return value == null ? Map.of() : objectMapper.convertValue(value, Map.class);
    }

    private Map<String, Object> revisions(CanonicalEngineeringContext canonical) {
        Map<String, Object> revisions = new LinkedHashMap<>();
        revisions.put("freshness", canonical.freshness());
        revisions.put("evidence", canonical.repositoryContext() == null ? List.of()
                : canonical.repositoryContext().evidence().stream()
                .map(e -> e.content() == null ? null : e.content().revision())
                .filter(java.util.Objects::nonNull).distinct().toList());
        return revisions;
    }

    private Map<String, Object> provenance(CanonicalEngineeringContext canonical) {
        Map<String, Object> result = new LinkedHashMap<>();
        canonical.provenanceByReference().forEach((reference, value) ->
                result.put(reference, objectMapper.convertValue(value, Map.class)));
        return result;
    }

    private Map<String, Object> budgets(CanonicalEngineeringContext canonical) {
        if (canonical.repositoryContext() == null || canonical.repositoryContext().budget() == null) return Map.of();
        return objectMapper.convertValue(canonical.repositoryContext().budget(), Map.class);
    }

    private Map<String, Object> truncation(CanonicalEngineeringContext canonical) {
        RepositoryContext context = canonical.repositoryContext();
        return context == null ? Map.of() : Map.of("truncated", context.truncated(),
                "discardedCount", context.discardedCount(), "candidateCount", context.candidateCount());
    }

    private List<String> warnings(CanonicalEngineeringContext canonical) {
        return canonical.repositoryContext() == null ? List.of()
                : canonical.repositoryContext().warnings().stream().sorted().toList();
    }

    private UserGuidance mapGuidance(Map<String, Object> guidance) {
        return guidance == null || guidance.isEmpty() ? null : UserGuidance.from(guidance);
    }

    private void validateInvestigationGuidance(Map<String, Object> guidance) {
        Object rawInvestigation = guidance == null ? null : guidance.get("investigation");
        if (rawInvestigation == null) return;
        if (!(rawInvestigation instanceof Map<?, ?>))
            throw new IllegalArgumentException("investigation guidance must be an object");
        Map<?, ?> investigation = (Map<?, ?>) rawInvestigation;
        Object enabled = investigation.get("enabled");
        if (Boolean.FALSE.equals(enabled)) return;
        if (!Boolean.TRUE.equals(enabled))
            throw new IllegalArgumentException("investigation enabled must be a boolean");
        if (!investigation.keySet().stream().allMatch(key -> key instanceof String
                && java.util.Set.of("enabled", "budget", "allowedPathPrefixes").contains(key))) {
            throw new IllegalArgumentException("investigation contains unsupported fields");
        }
        if (!(investigation.get("budget") instanceof Map<?, ?> budget)
                || !(investigation.get("allowedPathPrefixes") instanceof List<?> prefixes)) {
            throw new IllegalArgumentException("enabled investigation requires budget and allowedPathPrefixes");
        }
        if (!budget.keySet().equals(java.util.Set.of("maximumSteps", "maximumRetrievalCalls",
                "maximumEvidenceItems", "maximumBytes", "maximumTokens", "maximumElapsedMillis",
                "maximumProviderOutputTokens"))) {
            throw new IllegalArgumentException("investigation budget fields are invalid");
        }
        boundedInteger(budget, "maximumSteps", 1, MAX_INVESTIGATION_STEPS);
        boundedInteger(budget, "maximumRetrievalCalls", 1, MAX_INVESTIGATION_RETRIEVAL_CALLS);
        boundedInteger(budget, "maximumEvidenceItems", 1, MAX_INVESTIGATION_EVIDENCE_ITEMS);
        boundedLong(budget, "maximumBytes", 1, MAX_INVESTIGATION_BYTES);
        boundedLong(budget, "maximumTokens", 1, MAX_INVESTIGATION_TOKENS);
        boundedLong(budget, "maximumElapsedMillis", 1, MAX_INVESTIGATION_ELAPSED_MILLIS);
        boundedInteger(budget, "maximumProviderOutputTokens", 1, MAX_INVESTIGATION_PROVIDER_OUTPUT_TOKENS);
        if (prefixes.stream().anyMatch(prefix -> !(prefix instanceof String string)
                || string.isBlank() || !EvidencePathValidator.isValidRelativePath((String) prefix)
                || EvidencePathValidator.hasNonFileNamespacePrefix((String) prefix)
                || ((String) prefix).contains("//") || ((String) prefix).indexOf('\\') >= 0)) {
            throw new IllegalArgumentException("allowedPathPrefixes contains an invalid path");
        }
    }

    private void initializeInvestigation(Map<String, Object> snapshot, Map<String, Object> guidance,
                                         CanonicalEngineeringContext canonical, String projectSlug,
                                         UUID storyId, String intent, List<String> files) {
        Object rawInvestigation = guidance == null ? null : guidance.get("investigation");
        if (!(rawInvestigation instanceof Map<?, ?> input)
                || !Boolean.TRUE.equals(input.get("enabled"))) return;
        Map<String, Object> investigation = new LinkedHashMap<>();
        Map<String, Object> scope = new LinkedHashMap<>();
        scope.put("projectSlug", projectSlug);
        scope.put("storyId", storyId == null ? null : storyId.toString());
        scope.put("intent", intent);
        scope.put("files", files == null ? List.of() : List.copyOf(files));
        scope.put("allowedPathPrefixes", List.copyOf((List<String>) input.get("allowedPathPrefixes")));
        scope.put("revision", StoryContextAgentProjectionV1.canonicalRevision(canonical));
        investigation.put("protocolVersion", INVESTIGATION_PROTOCOL_VERSION);
        investigation.put("executionId", UUID.randomUUID().toString());
        investigation.put("parentTaskId", snapshot.get("aiTaskId").toString());
        investigation.put("scope", scope);
        investigation.put("budget", new LinkedHashMap<>((Map<String, Object>) input.get("budget")));
        investigation.put("usage", Map.of("steps", 0, "retrievalCalls", 0, "evidenceItems", 0,
                "bytes", 0, "tokens", 0, "elapsedMillis", 0, "providerOutputTokens", 0));
        investigation.put("actions", List.of());
        investigation.put("ledger", Map.of("actionCount", 0, "results", 0, "empty", 0, "rejected", 0));
        investigation.put("requiredEvidence", true);
        investigation.put("initialized", true);
        snapshot.put("investigation", investigation);
    }

    private void boundedInteger(Map<?, ?> budget, String key, int minimum, int maximum) {
        Object value = budget.get(key);
        if (!(value instanceof Number number) || value instanceof Float || value instanceof Double
                || number.longValue() != number.doubleValue()
                || number.longValue() < minimum || number.longValue() > maximum) {
            throw new IllegalArgumentException("investigation budget field is outside bounds: " + key);
        }
    }

    private void boundedLong(Map<?, ?> budget, String key, long minimum, long maximum) {
        Object value = budget.get(key);
        if (!(value instanceof Number number) || value instanceof Float || value instanceof Double
                || number.longValue() != number.doubleValue()
                || number.longValue() < minimum || number.longValue() > maximum) {
            throw new IllegalArgumentException("investigation budget field is outside bounds: " + key);
        }
    }
}
