package com.hopeful117.devlogai.installationsetting;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextOutputTokenCeiling;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Objects;

/** Story 0327: who may read and change the installation's Story Context output allowance. */
@Slf4j
@Service
public class StoryContextAllowanceService {
    private final StoryContextAllowanceStore store;
    private final StoryContextOutputTokenCeiling ceiling;
    private final CoreProjectAuthorizationService authorization;
    private final String installationId;
    private final String issuer;

    public StoryContextAllowanceService(
            StoryContextAllowanceStore store,
            StoryContextOutputTokenCeiling ceiling,
            CoreProjectAuthorizationService authorization,
            @Value("${devlog.installation-id:}") String installationId,
            @Value("${devlog.security.oidc.issuer-uri:}") String issuer) {
        this.store = store;
        this.ceiling = ceiling;
        this.authorization = authorization;
        this.installationId = installationId;
        this.issuer = issuer;
    }

    @Transactional(readOnly = true)
    public AllowanceView view(AuthenticatedPrincipal principal) {
        StoryContextOutputTokenCeiling.Resolution resolution = ceiling.resolve();
        return new AllowanceView(
                resolution.valid() ? resolution.value() : null,
                store.latest().isPresent() ? "STORED" : "CONFIGURED",
                isOperator(principal),
                authorization.canAdministerProjects(principal),
                StoryContextOutputTokenCeiling.MINIMUM,
                StoryContextOutputTokenCeiling.MAXIMUM);
    }

    @Transactional(readOnly = true)
    public List<AllowanceChange> history(AuthenticatedPrincipal principal) {
        require(isOperator(principal));
        return store.history();
    }

    @Transactional
    public AllowanceView changeAsOperator(AllowanceChangeRequest request, AuthenticatedPrincipal principal) {
        require(isOperator(principal));
        apply(request, principal, "OPERATOR");
        return view(principal);
    }

    /** D7: the MCP agent principal, after its client showed the change; Core cannot verify the dialog. */
    @Transactional
    public AllowanceView changeAfterClientConfirmation(AllowanceChangeRequest request,
                                                       AuthenticatedPrincipal principal) {
        require(authorization.canAdministerProjects(principal));
        apply(request, principal, "CLIENT_CONFIRMED");
        return view(principal);
    }

    private void apply(AllowanceChangeRequest request, AuthenticatedPrincipal principal, String actorKind) {
        store.lock();
        StoryContextOutputTokenCeiling.Resolution resolution = ceiling.resolve();
        Integer current = resolution.valid() ? resolution.value() : null;
        if (!Objects.equals(current, request.expectedValue())) {
            throw new ConflictException("The allowance changed meanwhile; read it again.");
        }
        if (!Objects.equals(current, request.value())) {
            store.append(current, request.value(), principal.principalId(),
                    principal.technicalActorId(), actorKind);
            log.info("Story Context output allowance changed from {} to {} ({})",
                    current, request.value(), actorKind);
        }
    }

    private boolean isOperator(AuthenticatedPrincipal principal) {
        return principal != null
                && principal.kind() == PrincipalKind.HUMAN
                && principal.technicalActorId() == null
                && principal.delegationGrantId() == null
                && principal.delegatedProjectId() == null
                && principal.delegatedScopes() == null
                && !installationId.isBlank()
                && !issuer.isBlank()
                && issuer.equals(principal.authenticationSource())
                && store.isActiveOperator(installationId, issuer, principal.principalId());
    }

    private static void require(boolean allowed) {
        if (!allowed) {
            throw new AllowanceForbiddenException();
        }
    }
}
