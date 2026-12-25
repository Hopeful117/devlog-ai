package com.hopeful117.devlogai.proposal.service;

import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.analysis.entity.Analysis;
import com.hopeful117.devlogai.analysis.repository.AnalysisRepository;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.proposal.dto.request.CreateValidatableProposalRequest;
import com.hopeful117.devlogai.proposal.dto.response.ValidatableProposalResponse;
import com.hopeful117.devlogai.proposal.entity.ProposalStatus;
import com.hopeful117.devlogai.proposal.entity.ValidatableProposal;
import com.hopeful117.devlogai.proposal.mapper.ValidatableProposalMapper;
import com.hopeful117.devlogai.proposal.repository.ValidatableProposalRepository;
import jakarta.transaction.Transactional;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.UUID;

@Service
@RequiredArgsConstructor
@Transactional
public class ValidatableProposalServiceImpl implements ValidatableProposalService{
    private final ValidatableProposalRepository proposalRepository;
    private final ValidatableProposalMapper proposalMapper;

    private final ProjectRepository projectRepository;
    private final AnalysisRepository analysisRepository;
    private final CoreProjectAuthorizationService authorization;

    @Override
    @Transactional
    public ValidatableProposalResponse create(
            CreateValidatableProposalRequest request,
            AuthenticatedPrincipal principal
    ) {

        if (!authorization.isHumanCrudPrincipal(principal) && !authorization.isConfiguredAgent(principal)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "This caller cannot create proposals.");
        }
        Project project = projectRepository.findById(request.projectId())
                .filter(value -> authorization.canCreateProposals(principal, value))
                .orElseThrow(() -> new EntityNotFoundException("Project", request.projectId()));

        // An analysis of another project is reported like an unknown one.
        Analysis analysis = analysisRepository.findById(request.analysisId())
                .filter(value -> value.getProject().getId().equals(project.getId()))
                .orElseThrow(() -> new EntityNotFoundException("Analysis", request.analysisId()));

        ValidatableProposal proposal =
                proposalMapper.toEntity(request);

        proposal.setProject(project);
        proposal.setAnalysis(analysis);

        ValidatableProposal saved =
                proposalRepository.save(proposal);

        return proposalMapper.toResponse(saved);
    }

    @Override
    public ValidatableProposalResponse getById(UUID id, AuthenticatedPrincipal principal) {

        return proposalRepository.findById(id)
                .filter(proposal -> authorization.canReadProposals(principal, proposal.getProject()))
                .map(proposalMapper::toResponse)
                .orElseThrow(() -> new EntityNotFoundException("Proposal", id));
    }


    @Override
    public List<ValidatableProposalResponse> getByProjectIdAndStatus(
            UUID projectId
    ) {

        return proposalRepository
                .findByProjectIdAndStatus(
                        projectId,
                        ProposalStatus.PROPOSED
                )
                .stream()
                .map(proposalMapper::toResponse)
                .toList();
    }

    @Override
    public List<ValidatableProposalResponse> getByProjectId(UUID projectId, AuthenticatedPrincipal principal) {
        if (!authorization.canReadProposals(principal, projectId)) {
            throw new EntityNotFoundException("Project", projectId);
        }
        return proposalRepository.findByProjectId(projectId).stream().map(proposalMapper::toResponse).toList();
    }

    @Override
    public List<ValidatableProposalResponse> getByAnalysisId(
            UUID analysisId,
            AuthenticatedPrincipal principal
    ) {
        analysisRepository.findById(analysisId)
                .filter(analysis -> authorization.canReadProposals(principal, analysis.getProject()))
                .orElseThrow(() -> new EntityNotFoundException("Analysis", analysisId));

        return proposalRepository.findByAnalysisId(analysisId)
                .stream()
                .map(proposalMapper::toResponse)
                .toList();
    }
}
