package com.hopeful117.devlogai.retrieval.controller;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaResumeReason;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import jakarta.servlet.http.HttpServletRequest;
import java.util.Collection;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequiredArgsConstructor
public class EmbeddingQuotaScopeController {
    private static final String RESUME_AUTHORITY = "SCOPE_devlog.retrieval.quota.resume";

    private final AuthenticatedPrincipalResolver principalResolver;
    private final EmbeddingQuotaScopeService quotaScopeService;

    @GetMapping("/api/v1/admin/retrieval/embedding-quota-suspension")
    public ResponseEntity<?> status(HttpServletRequest request) {
        requireOperator(request);
        return ResponseEntity.ok(quotaScopeService.status());
    }

    @PostMapping("/api/v1/admin/retrieval/embedding-quota-suspension/resume")
    public ResponseEntity<?> resume(
            @RequestBody ManualResumeRequest body,
            HttpServletRequest request) {
        AuthenticatedPrincipal principal = requireOperator(request);
        try {
            return ResponseEntity.accepted()
                    .body(quotaScopeService.authorizeManualResume(principal, body.reason()));
        } catch (IllegalStateException conflict) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, conflict.getMessage());
        } catch (IllegalArgumentException invalid) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, invalid.getMessage());
        }
    }

    private AuthenticatedPrincipal requireOperator(HttpServletRequest request) {
        AuthenticatedPrincipal principal = principalResolver.resolve(request)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        Collection<? extends GrantedAuthority> authorities =
                authentication == null ? java.util.List.of() : authentication.getAuthorities();
        boolean hasResumeAuthority = authorities.stream()
                .anyMatch(authority -> RESUME_AUTHORITY.equals(authority.getAuthority()));
        if (principal.kind() != PrincipalKind.HUMAN || !hasResumeAuthority) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Embedding quota operator scope required");
        }
        return principal;
    }

    public record ManualResumeRequest(@JsonProperty("reason") EmbeddingQuotaResumeReason reason) {
    }
}
