package com.hopeful117.devlogai.authorization;

import org.springframework.security.oauth2.jwt.Jwt;

import java.util.Optional;

/**
 * Bounded rule for initial project ownership on creation. A kind of {@link PrincipalKind#HUMAN}
 * alone is not sufficient: any non-MCP JWT classifies as human. Ownership is granted only when
 * every condition holds; any missing or ambiguous claim fails closed.
 */
public final class ProjectOwnershipEligibility {

    /**
     * The only human-facing client: a public standard-flow client with no service accounts and no
     * direct grants (tools/standalone/keycloak/devlog-realm.json). Machine tokens cannot carry it.
     */
    public static final String HUMAN_CLIENT_ID = "devlog-core";
    private static final String SERVICE_ACCOUNT_PREFIX = "service-account-";

    private ProjectOwnershipEligibility() {
    }

    /**
     * Whether the caller is a human signed in through the human-facing client. This says nothing
     * about any project: ownership is checked separately.
     */
    public static boolean isSignedInHuman(AuthenticatedPrincipal principal, Jwt jwt) {
        return initialOwner(principal, jwt).isPresent();
    }

    /**
     * Returns the principal that receives initial PROJECT_OWNER on creation, or empty when the
     * caller is not eligible. Delegated, agent, client-credentials and unknown principals are never
     * eligible.
     */
    public static Optional<String> initialOwner(AuthenticatedPrincipal principal, Jwt jwt) {
        if (principal == null || jwt == null) {
            return Optional.empty();
        }
        if (principal.kind() != PrincipalKind.HUMAN || principal.isDelegated()
                || principal.technicalActorId() != null || principal.delegationGrantId() != null
                || principal.delegatedProjectId() != null || principal.delegatedScopes() != null) {
            return Optional.empty();
        }
        String subject = jwt.getSubject();
        if (subject == null || subject.isBlank() || !subject.equals(principal.principalId())) {
            return Optional.empty();
        }
        if (jwt.getIssuer() == null || !principal.authenticationSource().equals(jwt.getIssuer().toString())) {
            return Optional.empty();
        }
        if (!HUMAN_CLIENT_ID.equals(jwt.getClaimAsString("azp"))) {
            return Optional.empty();
        }
        if (jwt.getClaim("gty") != null) {
            return Optional.empty();
        }
        String username = jwt.getClaimAsString("preferred_username");
        if (username != null && username.startsWith(SERVICE_ACCOUNT_PREFIX)) {
            return Optional.empty();
        }
        return Optional.of(principal.principalId());
    }
}
