package com.hopeful117.devlogai.proposal.review;

import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import java.util.UUID;

@RestController
@RequiredArgsConstructor
public class ProposalReviewController {
    private final ProposalReviewService service;
    private final AuthenticatedPrincipalResolver principalResolver;

    @GetMapping("/api/v1/analyses/{analysisId}/proposal-review")
    public ProposalReviewResponse get(@PathVariable UUID analysisId,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(required = false) Integer size,
            HttpServletRequest httpRequest) {
        return service.get(analysisId, page, size, principal(httpRequest));
    }

    private AuthenticatedPrincipal principal(HttpServletRequest request) {
        return principalResolver.resolve(request).orElseThrow(UnauthenticatedPrincipalException::new);
    }
}
