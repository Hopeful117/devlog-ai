package com.hopeful117.devlogai.proposal.controller;

import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.proposal.dto.request.CreateValidatableProposalRequest;
import com.hopeful117.devlogai.proposal.dto.response.ValidatableProposalResponse;
import com.hopeful117.devlogai.proposal.service.ValidatableProposalService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/proposals")
@RequiredArgsConstructor
public class ValidatableProposalController {
    private final ValidatableProposalService proposalService;
    private final AuthenticatedPrincipalResolver principalResolver;

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public ValidatableProposalResponse create(
            @Valid @RequestBody CreateValidatableProposalRequest request,
            HttpServletRequest httpRequest
    ) {
        return proposalService.create(request, principal(httpRequest));
    }

    @GetMapping("/{id}")
    public ValidatableProposalResponse getById(
            @PathVariable UUID id,
            HttpServletRequest httpRequest
    ) {
        return proposalService.getById(id, principal(httpRequest));
    }

    @GetMapping("/project/{projectId}")
    public List<ValidatableProposalResponse> getByProjectId(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest
    ) {
        return proposalService.getByProjectId(projectId, principal(httpRequest));
    }

    @GetMapping("/analysis/{analysisId}")
    public List<ValidatableProposalResponse> getByAnalysisId(
            @PathVariable UUID analysisId,
            HttpServletRequest httpRequest
    ) {
        return proposalService.getByAnalysisId(analysisId, principal(httpRequest));
    }

    private AuthenticatedPrincipal principal(HttpServletRequest request) {
        return principalResolver.resolve(request).orElseThrow(UnauthenticatedPrincipalException::new);
    }
}
