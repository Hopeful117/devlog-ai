package com.hopeful117.devlogai.authorization;

import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.Jwt;

import java.time.Instant;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class ProjectOwnershipEligibilityTest {

    private static final String ISSUER = "http://devlog.localhost:18084/realms/devlog";
    private static final String SUBJECT = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String MCP_ACTOR = "devlog-mcp-actor";

    private static AuthenticatedPrincipal human() {
        return new AuthenticatedPrincipal(SUBJECT, PrincipalKind.HUMAN, ISSUER);
    }

    private static Jwt jwt(Map<String, Object> extra) {
        Jwt.Builder builder = Jwt.withTokenValue("token")
                .header("alg", "RS256")
                .subject(SUBJECT)
                .issuer(ISSUER)
                .issuedAt(Instant.now())
                .expiresAt(Instant.now().plusSeconds(300))
                .claim("azp", ProjectOwnershipEligibility.HUMAN_CLIENT_ID);
        extra.forEach(builder::claim);
        return builder.build();
    }

    @Test
    void humanSignedInThroughTheHumanClientIsEligible() {
        assertThat(ProjectOwnershipEligibility.initialOwner(human(), jwt(Map.of())))
                .contains(SUBJECT);
    }

    @Test
    void delegatedPrincipalIsNeverEligible() {
        AuthenticatedPrincipal delegated = new AuthenticatedPrincipal(SUBJECT, PrincipalKind.HUMAN, ISSUER,
                MCP_ACTOR, "grant-id", "project-id", "MCP_ENGINEERING_CONTEXT_READ");
        assertThat(ProjectOwnershipEligibility.initialOwner(delegated, jwt(Map.of()))).isEmpty();
    }

    @Test
    void incompleteDelegationMetadataIsNotEligible() {
        AuthenticatedPrincipal unresolved = new AuthenticatedPrincipal(
                SUBJECT, PrincipalKind.HUMAN, ISSUER, MCP_ACTOR, null, null, null);
        assertThat(ProjectOwnershipEligibility.initialOwner(unresolved, jwt(Map.of()))).isEmpty();
    }

    @Test
    void agentPrincipalIsNeverEligible() {
        AuthenticatedPrincipal agent = new AuthenticatedPrincipal(SUBJECT, PrincipalKind.AI_AGENT, ISSUER,
                MCP_ACTOR, null, null, null);
        assertThat(ProjectOwnershipEligibility.initialOwner(agent, jwt(Map.of()))).isEmpty();
    }

    @Test
    void tokenFromAnotherClientIsNotEligibleEvenWhenClassifiedHuman() {
        // Any non-MCP JWT classifies as HUMAN; the azp rule is what excludes technical clients.
        assertThat(ProjectOwnershipEligibility.initialOwner(human(), jwt(Map.of("azp", "some-service-client"))))
                .isEmpty();
    }

    @Test
    void clientCredentialsGrantIsNotEligibleEvenWithTheHumanClient() {
        assertThat(ProjectOwnershipEligibility.initialOwner(human(), jwt(Map.of("gty", "client_credentials"))))
                .isEmpty();
    }

    @Test
    void serviceAccountUsernameIsNotEligible() {
        assertThat(ProjectOwnershipEligibility.initialOwner(human(),
                jwt(Map.of("preferred_username", "service-account-devlog-core")))).isEmpty();
    }

    @Test
    void missingAuthorizedClientClaimFailsClosed() {
        Jwt withoutAzp = Jwt.withTokenValue("token").header("alg", "RS256").subject(SUBJECT)
                .issuer(ISSUER).issuedAt(Instant.now()).expiresAt(Instant.now().plusSeconds(300)).build();
        assertThat(ProjectOwnershipEligibility.initialOwner(human(), withoutAzp)).isEmpty();
    }

    @Test
    void subjectMismatchFailsClosed() {
        AuthenticatedPrincipal other = new AuthenticatedPrincipal("someone-else", PrincipalKind.HUMAN, ISSUER);
        assertThat(ProjectOwnershipEligibility.initialOwner(other, jwt(Map.of()))).isEmpty();
    }

    @Test
    void issuerMismatchFailsClosed() {
        AuthenticatedPrincipal otherIssuer = new AuthenticatedPrincipal(SUBJECT, PrincipalKind.HUMAN,
                "https://other.example/realms/x");
        assertThat(ProjectOwnershipEligibility.initialOwner(otherIssuer, jwt(Map.of()))).isEmpty();
    }

    @Test
    void absentPrincipalOrTokenFailsClosed() {
        assertThat(ProjectOwnershipEligibility.initialOwner(null, jwt(Map.of()))).isEmpty();
        assertThat(ProjectOwnershipEligibility.initialOwner(human(), null)).isEmpty();
    }
}
