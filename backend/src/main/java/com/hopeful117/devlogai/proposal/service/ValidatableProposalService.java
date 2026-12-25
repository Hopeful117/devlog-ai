package com.hopeful117.devlogai.proposal.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.proposal.dto.request.CreateValidatableProposalRequest;
import com.hopeful117.devlogai.proposal.dto.response.ValidatableProposalResponse;

import java.util.List;
import java.util.UUID;

public interface ValidatableProposalService {
    ValidatableProposalResponse create(
            CreateValidatableProposalRequest request,
            AuthenticatedPrincipal principal
    );

    ValidatableProposalResponse getById(
            UUID id,
            AuthenticatedPrincipal principal
    );

    List<ValidatableProposalResponse> getByProjectIdAndStatus(
            UUID projectId
    );

    List<ValidatableProposalResponse> getByProjectId(UUID projectId, AuthenticatedPrincipal principal);

    List<ValidatableProposalResponse> getByAnalysisId(
            UUID analysisId,
            AuthenticatedPrincipal principal
    );
}
