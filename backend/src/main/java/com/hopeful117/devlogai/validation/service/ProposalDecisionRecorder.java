package com.hopeful117.devlogai.validation.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.proposal.entity.ProposalStatus;
import com.hopeful117.devlogai.proposal.entity.ValidatableProposal;
import com.hopeful117.devlogai.proposal.repository.ValidatableProposalRepository;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.validation.dto.request.CreateValidationRequest;
import com.hopeful117.devlogai.validation.entity.DecisionChannel;
import com.hopeful117.devlogai.validation.entity.Validation;
import com.hopeful117.devlogai.validation.entity.ValidationDecision;
import com.hopeful117.devlogai.validation.mapper.ValidationMapper;
import com.hopeful117.devlogai.validation.repository.ValidationRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.time.Instant;

/** Records one decision inside the caller's transaction. The caller has already authorized it. */
@Component
@RequiredArgsConstructor
public class ProposalDecisionRecorder {
    private final ValidationRepository validationRepository;
    private final ValidatableProposalRepository proposalRepository;
    private final ValidationMapper validationMapper;
    private final ProposalPromotionService promotionService;
    private final TrustedKnowledgeDuplicateGuard trustedKnowledgeDuplicateGuard;

    /** Refuses a decision that could not be recorded in the current state, without changing anything. */
    void assertCanRecord(ValidatableProposal proposal, ValidationDecision decision) {
        if (proposal.getStatus() != ProposalStatus.PROPOSED) {
            throw new ConflictException("Proposal has already been decided");
        }
        if (validationRepository.existsByProposalId(proposal.getId())) {
            throw new ConflictException("Proposal has already been validated");
        }
        if (decision == ValidationDecision.ACCEPTED) {
            trustedKnowledgeDuplicateGuard.assertCanAccept(proposal);
        }
    }

    Validation record(ValidatableProposal proposal, CreateValidationRequest request,
                      AuthenticatedPrincipal principal, DecisionChannel channel) {
        assertCanRecord(proposal, request.decision());

        Validation validation = validationMapper.toEntity(request);
        validation.setProposal(proposal);
        validation.setChannel(channel);
        validation.setDecidedBy(principal.principalId());
        validation.setDecidedByKind(principal.kind());

        proposal.setStatus(request.decision() == ValidationDecision.ACCEPTED
                ? ProposalStatus.ACCEPTED
                : ProposalStatus.REJECTED);
        proposal.setDecidedAt(Instant.now());
        proposalRepository.save(proposal);

        Validation savedValidation = validationRepository.save(validation);
        if (request.decision() == ValidationDecision.ACCEPTED) {
            promotionService.promote(proposal, savedValidation, request.insightSeverity());
        }
        return savedValidation;
    }
}
