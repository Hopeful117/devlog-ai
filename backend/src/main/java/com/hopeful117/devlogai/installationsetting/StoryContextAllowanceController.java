package com.hopeful117.devlogai.installationsetting;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/v1/installation-settings/story-context-output-allowance")
@RequiredArgsConstructor
public class StoryContextAllowanceController {
    private final StoryContextAllowanceService service;
    private final AuthenticatedPrincipalResolver principalResolver;

    @GetMapping
    public AllowanceView view(HttpServletRequest httpRequest) {
        return service.view(principal(httpRequest));
    }

    @GetMapping("/history")
    public List<AllowanceChange> history(HttpServletRequest httpRequest) {
        return service.history(principal(httpRequest));
    }

    @PostMapping("/changes")
    public AllowanceView change(@Valid @RequestBody AllowanceChangeRequest request,
                                HttpServletRequest httpRequest) {
        return service.changeAsOperator(request, principal(httpRequest));
    }

    /** Used by the DevLog MCP server only, after its confirmation dialog. */
    @PostMapping("/client-confirmed-changes")
    public AllowanceView changeAfterClientConfirmation(@Valid @RequestBody AllowanceChangeRequest request,
                                                       HttpServletRequest httpRequest) {
        return service.changeAfterClientConfirmation(request, principal(httpRequest));
    }

    private AuthenticatedPrincipal principal(HttpServletRequest request) {
        return principalResolver.resolve(request).orElseThrow(UnauthenticatedPrincipalException::new);
    }
}
