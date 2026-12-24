package com.hopeful117.devlogai.validation.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.validation.dto.request.ClientDecisionBatchRequest;
import com.hopeful117.devlogai.validation.dto.response.ClientDecisionBatchResponse;
import com.hopeful117.devlogai.validation.dto.response.ClientDecisionPreviewResponse;
import com.hopeful117.devlogai.validation.service.ClientConfirmedDecisionService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

/** Used by the DevLog MCP server only: preview, dialog in the client, then submission (ADR-094). */
@RestController
@RequestMapping("/api/v1/projects/{projectId}/client-confirmed-decisions")
@RequiredArgsConstructor
public class ClientConfirmedDecisionController {
    private final ClientConfirmedDecisionService service;
    private final AuthenticatedPrincipalResolver principalResolver;

    @PostMapping("/preview")
    public ClientDecisionPreviewResponse preview(
            @PathVariable UUID projectId,
            @Valid @RequestBody ClientDecisionBatchRequest request,
            HttpServletRequest httpRequest) {
        return service.preview(projectId, request, principal(httpRequest));
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public ClientDecisionBatchResponse submit(
            @PathVariable UUID projectId,
            @Valid @RequestBody ClientDecisionBatchRequest request,
            HttpServletRequest httpRequest) {
        return service.submit(projectId, request, principal(httpRequest));
    }

    private AuthenticatedPrincipal principal(HttpServletRequest request) {
        return principalResolver.resolve(request).orElseThrow(UnauthenticatedPrincipalException::new);
    }
}
