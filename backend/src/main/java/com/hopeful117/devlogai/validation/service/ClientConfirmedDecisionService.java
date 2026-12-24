package com.hopeful117.devlogai.validation.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.proposal.entity.ProposalType;
import com.hopeful117.devlogai.proposal.entity.ValidatableProposal;
import com.hopeful117.devlogai.proposal.repository.ValidatableProposalRepository;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextDigestService;
import com.hopeful117.devlogai.validation.dto.request.ClientDecisionBatchRequest;
import com.hopeful117.devlogai.validation.dto.request.ClientDecisionRequest;
import com.hopeful117.devlogai.validation.dto.request.CreateValidationRequest;
import com.hopeful117.devlogai.validation.dto.response.ClientDecisionBatchResponse;
import com.hopeful117.devlogai.validation.dto.response.ClientDecisionPreviewResponse;
import com.hopeful117.devlogai.validation.dto.response.ValidationResponse;
import com.hopeful117.devlogai.validation.entity.DecisionChannel;
import com.hopeful117.devlogai.validation.entity.ValidationDecision;
import com.hopeful117.devlogai.validation.mapper.ValidationMapper;
import com.hopeful117.devlogai.validation.repository.ValidationRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Decisions submitted by the configured agent after the user confirmed them in the MCP client
 * (ADR-094 D4 to D6). A batch is recorded entirely or not at all.
 */
@Service
@RequiredArgsConstructor
public class ClientConfirmedDecisionService {
    private static final Set<ProposalType> ACCEPTABLE_TYPES = Set.of(
            ProposalType.INSIGHT, ProposalType.ENGINEERING_EVENT, ProposalType.ENGINEERING_DECISION);

    private final ProjectRepository projectRepository;
    private final ValidatableProposalRepository proposalRepository;
    private final ValidationRepository validationRepository;
    private final ValidationMapper validationMapper;
    private final CoreProjectAuthorizationService authorization;
    private final ProposalDecisionRecorder recorder;
    private final StoryContextDigestService digests;

    /** Everything that can be refused is refused here, before the user is asked to confirm. */
    @Transactional(readOnly = true)
    public ClientDecisionPreviewResponse preview(
            UUID projectId, ClientDecisionBatchRequest request, AuthenticatedPrincipal principal) {
        Project project = authorizedProject(projectId, principal);
        assertDistinct(request.decisions());
        List<ClientDecisionPreviewResponse.Item> items = request.decisions().stream().map(decision -> {
            ValidatableProposal proposal = proposalRepository.findById(decision.proposalId()).orElse(null);
            assertDecidable(projectId, proposal, decision);
            return new ClientDecisionPreviewResponse.Item(
                    proposal.getId(), proposal.getType(), title(proposal), contentDigest(proposal));
        }).toList();
        return new ClientDecisionPreviewResponse(project.getName(), project.getSlug(), items);
    }

    @Transactional
    public ClientDecisionBatchResponse submit(
            UUID projectId, ClientDecisionBatchRequest request, AuthenticatedPrincipal principal) {
        authorizedProject(projectId, principal);
        if (!request.clientConfirmed()) {
            throw new ConflictException("No decision was recorded: the batch was not confirmed in the client.");
        }
        assertDistinct(request.decisions());

        // One lock order for every batch, so that two overlapping batches cannot deadlock.
        Map<UUID, ValidatableProposal> locked = new LinkedHashMap<>();
        request.decisions().stream().map(ClientDecisionRequest::proposalId).sorted().forEach(id ->
                proposalRepository.findByIdForValidation(id).ifPresent(value -> locked.put(id, value)));

        List<ValidationResponse> recorded = new ArrayList<>();
        for (ClientDecisionRequest decision : request.decisions()) {
            ValidatableProposal proposal = locked.get(decision.proposalId());
            assertDecidable(projectId, proposal, decision);
            if (!contentDigest(proposal).equals(decision.contentDigest())) {
                throw new ProposalBatchRefusedException(decision.proposalId(),
                        "its content is not the content that was shown for confirmation.");
            }
            recorded.add(record(proposal, decision, principal));
        }
        return new ClientDecisionBatchResponse(recorded);
    }

    private ValidationResponse record(ValidatableProposal proposal, ClientDecisionRequest decision,
                                      AuthenticatedPrincipal principal) {
        try {
            var validation = recorder.record(proposal,
                    new CreateValidationRequest(decision.proposalId(), decision.decision(),
                            decision.comment(), decision.insightSeverity()),
                    principal, DecisionChannel.CLIENT_CONFIRMED);
            // Flushed one by one, so that a database refusal still names its proposal.
            validationRepository.flush();
            return validationMapper.toResponse(validation);
        } catch (ConflictException | IllegalArgumentException | IllegalStateException refusal) {
            throw new ProposalBatchRefusedException(decision.proposalId(), refusal.getMessage());
        } catch (DataIntegrityViolationException refusal) {
            throw new ProposalBatchRefusedException(decision.proposalId(),
                    "its content cannot be stored as project knowledge.");
        }
    }

    /** An unknown project is refused like a disabled one, so that the answer reveals nothing. */
    private Project authorizedProject(UUID projectId, AuthenticatedPrincipal principal) {
        return projectRepository.findById(projectId)
                .filter(project -> authorization.canSubmitClientConfirmedDecisions(principal, project))
                .orElseThrow(ProposalDecisionForbiddenException::clientConfirmation);
    }

    private void assertDistinct(List<ClientDecisionRequest> decisions) {
        Set<UUID> seen = new HashSet<>();
        for (ClientDecisionRequest decision : decisions) {
            if (!seen.add(decision.proposalId())) {
                throw new ProposalBatchRefusedException(decision.proposalId(), "it appears more than once.");
            }
        }
    }

    private void assertDecidable(UUID projectId, ValidatableProposal proposal, ClientDecisionRequest decision) {
        UUID id = decision.proposalId();
        if (proposal == null || !projectId.equals(proposal.getProject().getId())) {
            throw new ProposalBatchRefusedException(id, "it does not exist in this project.");
        }
        boolean accepted = decision.decision() == ValidationDecision.ACCEPTED;
        if (accepted && !ACCEPTABLE_TYPES.contains(proposal.getType())) {
            throw new ProposalBatchRefusedException(id, "this type of proposal can only be rejected.");
        }
        boolean needsSeverity = accepted && proposal.getType() == ProposalType.INSIGHT;
        if (needsSeverity && decision.insightSeverity() == null) {
            throw new ProposalBatchRefusedException(id,
                    "accepting an insight requires a severity (INFO, WARNING or CRITICAL).");
        }
        if (!needsSeverity && decision.insightSeverity() != null) {
            throw new ProposalBatchRefusedException(id, "a severity only applies to an accepted insight.");
        }
        try {
            recorder.assertCanRecord(proposal, decision.decision());
        } catch (ConflictException | IllegalArgumentException refusal) {
            throw new ProposalBatchRefusedException(id, refusal.getMessage());
        }
    }

    private String title(ValidatableProposal proposal) {
        return proposal.getPayload().get("title") instanceof String title ? title : null;
    }

    private String contentDigest(ValidatableProposal proposal) {
        Map<String, Object> content = new LinkedHashMap<>();
        content.put("id", proposal.getId());
        content.put("project", proposal.getProject().getId());
        content.put("type", proposal.getType());
        content.put("payload", proposal.getPayload());
        content.put("confidence", proposal.getConfidence());
        content.put("facts", proposal.getSupportingFactIds());
        content.put("observations", proposal.getSupportingObservationIds());
        content.put("evidence", proposal.getEvidenceReferences());
        return digests.sha256(digests.canonicalJson(content));
    }
}
