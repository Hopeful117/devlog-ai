package com.hopeful117.devlogai.provisioning;

import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoders;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.function.BiFunction;

/**
 * Proof that a fresh, directly authenticated human ID token was verified by Core.
 *
 * <p>The constructor is private so the recovery domain service can accept this type rather than
 * caller-controlled subject strings. A proof is bound to the installation's configured issuer,
 * the Core client audience, the asserted subject, and a single-use token ID.</p>
 */
final class VerifiedRecoveryHuman {
    static final String CLIENT = "devlog-core";
    private static final int MAX_TOKEN_BYTES = 16_384;
    private static final Duration MAX_AGE = Duration.ofMinutes(5);

    private final String issuer;
    private final String subject;
    private final String tokenId;
    private final Instant issuedAt;

    private VerifiedRecoveryHuman(String issuer, String subject, String tokenId, Instant issuedAt) {
        this.issuer = issuer;
        this.subject = subject;
        this.tokenId = tokenId;
        this.issuedAt = issuedAt;
    }

    String issuer() {
        return issuer;
    }

    String subject() {
        return subject;
    }

    String tokenId() {
        return tokenId;
    }

    Instant issuedAt() {
        return issuedAt;
    }

    static VerifiedRecoveryHuman verify(String issuer, String expectedSubject, InputStream input,
                                        Clock clock, String agentSubject,
                                        BiFunction<String, String, Jwt> decode) {
        if (!FirstProjectCommand.ISSUER.equals(issuer)
                || expectedSubject == null
                || !expectedSubject.matches("[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")) {
            throw blocked("A supported issuer and exact human subject are required.");
        }
        try {
            byte[] bytes = input.readNBytes(MAX_TOKEN_BYTES + 1);
            if (bytes.length == 0 || bytes.length > MAX_TOKEN_BYTES) {
                throw new IllegalArgumentException();
            }
            String token = new String(bytes, StandardCharsets.US_ASCII).strip();
            if (!token.matches("[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+")) {
                throw new IllegalArgumentException();
            }
            Jwt jwt = decode.apply(issuer, token);
            Instant now = clock.instant();
            Instant issued = jwt.getIssuedAt();
            Instant expires = jwt.getExpiresAt();
            String tokenId = jwt.getId();
            String preferredUsername = jwt.getClaimAsString("preferred_username");
            Boolean emailVerified = jwt.getClaimAsBoolean("email_verified");
            boolean directHuman = Boolean.TRUE.equals(emailVerified)
                    && preferredUsername != null && !preferredUsername.isBlank()
                    && !preferredUsername.toLowerCase(java.util.Locale.ROOT).startsWith("service-account-")
                    && jwt.getClaim("act") == null && jwt.getClaim("may_act") == null;
            if (jwt.getIssuer() != null && issuer.equals(jwt.getIssuer().toString())
                    && List.of(CLIENT).equals(jwt.getAudience())
                    && CLIENT.equals(jwt.getClaimAsString("azp"))
                    && "ID".equals(jwt.getClaimAsString("typ"))
                    && expectedSubject.equals(jwt.getSubject())
                    && (agentSubject == null || !agentSubject.equalsIgnoreCase(expectedSubject))
                    && directHuman
                    && issued != null && !issued.isBefore(now.minus(MAX_AGE)) && !issued.isAfter(now)
                    && expires != null && expires.isAfter(now)
                    && tokenId != null && tokenId.matches("[A-Za-z0-9._-]{8,256}")) {
                return new VerifiedRecoveryHuman(issuer, expectedSubject, tokenId, issued);
            }
        } catch (IOException | RuntimeException exception) {
            // Decoder exceptions can contain the token or remote response payload.
        }
        throw blocked("Fresh direct-human identity proof was rejected.");
    }

    static VerifiedRecoveryHuman decode(String expectedSubject, InputStream input, Clock clock,
                                        String agentSubject) {
        return verify(FirstProjectCommand.ISSUER, expectedSubject, input, clock, agentSubject,
                (issuer, token) -> JwtDecoders.fromIssuerLocation(issuer).decode(token));
    }

    private static FirstProjectProvisioning.Blocked blocked(String message) {
        return new FirstProjectProvisioning.Blocked(message);
    }
}
