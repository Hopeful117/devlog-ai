package com.hopeful117.devlogai.validation.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.validation.entity.DecisionChannel;
import com.hopeful117.devlogai.proposal.entity.ValidatableProposal;
import com.hopeful117.devlogai.proposal.repository.ValidatableProposalRepository;
import com.hopeful117.devlogai.validation.dto.request.CreateValidationRequest;
import com.hopeful117.devlogai.validation.dto.response.ValidationResponse;
import com.hopeful117.devlogai.validation.mapper.ValidationMapper;
import com.hopeful117.devlogai.validation.repository.ValidationRepository;
import jakarta.transaction.Transactional;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.UUID;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;

@Service
@RequiredArgsConstructor
@Transactional
public class ValidationServiceImpl implements ValidationService {
    private final ValidationRepository validationRepository;

    private final ValidatableProposalRepository proposalRepository;

    private final ValidationMapper validationMapper;
    private final CoreProjectAuthorizationService authorization;
    private final ProposalDecisionRecorder recorder;

    @Override
    @Transactional
    public ValidationResponse validate(
            CreateValidationRequest request,
            AuthenticatedPrincipal principal
    ) {

        ValidatableProposal proposal =
                proposalRepository.findByIdForValidation(request.proposalId())
                        .orElseThrow(() -> new EntityNotFoundException(
                                "Proposal", request.proposalId()));

        if (!authorization.isHumanProjectOwner(principal, proposal.getProject())) {
            throw new ProposalDecisionForbiddenException();
        }

        return validationMapper.toResponse(
                recorder.record(proposal, request, principal, DecisionChannel.WEB));
    }

    @Override
    public ValidationResponse getById(UUID id, AuthenticatedPrincipal principal) {

        return validationRepository.findById(id)
                .filter(validation -> authorization.canReadProposals(
                        principal, validation.getProposal().getProject()))
                .map(validationMapper::toResponse)
                        .orElseThrow(() -> new EntityNotFoundException("Validation", id));
    }

    @Override
    public ValidationResponse getByProposalId(
            UUID proposalId,
            AuthenticatedPrincipal principal
    ) {

        return validationRepository
                .findByProposalId(proposalId)
                .filter(validation -> authorization.canReadProposals(
                        principal, validation.getProposal().getProject()))
                .map(validationMapper::toResponse)
                .orElseThrow(() -> new EntityNotFoundException(
                        "Validation for proposal", proposalId));
    }
}
