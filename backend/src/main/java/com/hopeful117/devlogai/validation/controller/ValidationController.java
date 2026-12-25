package com.hopeful117.devlogai.validation.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.ProjectOwnershipEligibility;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.validation.service.ProposalDecisionForbiddenException;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.security.core.Authentication;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import com.hopeful117.devlogai.validation.dto.request.CreateValidationRequest;
import com.hopeful117.devlogai.validation.dto.response.ValidationResponse;
import com.hopeful117.devlogai.validation.service.ValidationService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

@RestController
@RequestMapping("/api/v1/validations")
@RequiredArgsConstructor
public class ValidationController {

    private final ValidationService validationService;
    private final AuthenticatedPrincipalResolver principalResolver;

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public ValidationResponse validate(
            @Valid @RequestBody CreateValidationRequest request,
            Authentication authentication,
            HttpServletRequest httpRequest
    ) {
        var principal = principal(httpRequest);
        if (!ProjectOwnershipEligibility.isSignedInHuman(principal,
                authentication instanceof JwtAuthenticationToken jwt ? jwt.getToken() : null)) {
            throw new ProposalDecisionForbiddenException();
        }
        return validationService.validate(request, principal);
    }

    @GetMapping("/{id}")
    public ValidationResponse getById(
            @PathVariable UUID id,
            HttpServletRequest httpRequest
    ) {
        return validationService.getById(id, principal(httpRequest));
    }

    @GetMapping("/proposal/{proposalId}")
    public ValidationResponse getByProposalId(
            @PathVariable UUID proposalId,
            HttpServletRequest httpRequest
    ) {
        return validationService.getByProposalId(proposalId, principal(httpRequest));
    }

    private AuthenticatedPrincipal principal(HttpServletRequest request) {
        return principalResolver.resolve(request).orElseThrow(UnauthenticatedPrincipalException::new);
    }
}
