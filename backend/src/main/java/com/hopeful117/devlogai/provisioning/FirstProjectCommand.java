package com.hopeful117.devlogai.provisioning;

import ch.qos.logback.classic.Level;
import com.hopeful117.devlogai.shared.service.SlugServiceImpl;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoders;

import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.function.BiFunction;

public final class FirstProjectCommand {
    public static final String NAME = "provision-first-project";
    static final String ISSUER = "http://devlog.localhost:18084/realms/devlog";
    private static final String CLIENT = "devlog-core";
    private static final int MAX_TOKEN_BYTES = 16_384;

    private FirstProjectCommand() {
    }

    public static int run(String[] args) {
        // This is a separate process. Only categorized command diagnostics should leave it.
        if (LoggerFactory.getLogger(Logger.ROOT_LOGGER_NAME) instanceof ch.qos.logback.classic.Logger root) {
            root.setLevel(Level.OFF);
        }
        return invoke(args, System.getenv(), System.in, System.out, System.err, Clock.systemUTC(),
                (issuer, token) -> JwtDecoders.fromIssuerLocation(issuer).decode(token));
    }

    static int invoke(String[] args, Map<String, String> env, InputStream input, PrintStream out, PrintStream err,
                      Clock clock, BiFunction<String, String, Jwt> decode) {
        try {
            if (args.length != 4 || !NAME.equals(args[0])) {
                throw blocked("Expected installation ID, confirmed subject, and project name.");
            }
            String installation = env.getOrDefault("DEVLOG_STANDALONE_INSTALLATION_ID", "");
            if (!installation.matches("devlog-[0-9a-f]{16}") || !installation.equals(args[1])) {
                throw blocked("Standalone setup is disabled or the installation identity does not match.");
            }
            String issuer = env.get("KEYCLOAK_ISSUER_URI");
            if (!ISSUER.equals(issuer) || !CLIENT.equals(env.get("KEYCLOAK_AUDIENCE"))) {
                throw blocked("The configured standalone OIDC issuer or client does not match.");
            }
            String subject = args[2];
            String name = args[3].strip();
            if (!subject.matches("[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")) {
                throw blocked("Use the confirmed local Keycloak user ID as the subject.");
            }
            if (name.isBlank() || name.length() > 100 || name.chars().anyMatch(Character::isISOControl)
                    || new SlugServiceImpl().generate(name).isEmpty()) {
                throw blocked("Provide a valid project name of at most 100 characters.");
            }
            verifyIdentity(issuer, subject, input, clock, decode);
            try (var context = FirstProjectConfiguration.open(env)) {
                var result = context.getBean(FirstProjectProvisioning.class).provision(installation, issuer, subject, name);
                out.printf("%s project %s (operation %s).%n",
                        result.created() ? "Provisioned" : "Already provisioned", result.project(), result.operation());
            }
            return 0;
        } catch (FirstProjectProvisioning.Blocked exception) {
            err.println("Provisioning blocked: " + exception.getMessage());
        } catch (RuntimeException exception) {
            err.println("Provisioning blocked: Core database operation failed. Check service readiness and retry the same request.");
        }
        return 1;
    }

    private static void verifyIdentity(String issuer, String subject, InputStream input, Clock clock,
                                       BiFunction<String, String, Jwt> decode) {
        Jwt jwt;
        try {
            byte[] bytes = input.readNBytes(MAX_TOKEN_BYTES + 1);
            if (bytes.length > MAX_TOKEN_BYTES) {
                throw new IllegalArgumentException();
            }
            String token = new String(bytes, StandardCharsets.US_ASCII).strip();
            if (!token.matches("[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+")) {
                throw new IllegalArgumentException();
            }
            jwt = decode.apply(issuer, token);
            Instant now = clock.instant();
            Instant issued = jwt.getIssuedAt();
            Instant expires = jwt.getExpiresAt();
            if (jwt.getIssuer() != null && issuer.equals(jwt.getIssuer().toString())
                    && List.of(CLIENT).equals(jwt.getAudience()) && CLIENT.equals(jwt.getClaimAsString("azp"))
                    && "ID".equals(jwt.getClaimAsString("typ")) && subject.equals(jwt.getSubject())
                    && issued != null && !issued.isBefore(now.minus(Duration.ofMinutes(5)))
                    && !issued.isAfter(now) && expires != null && expires.isAfter(now)) {
                return;
            }
        } catch (IOException | RuntimeException exception) {
            // Decoder exceptions can include input or remote response details.
        }
        throw blocked("Identity proof was rejected. Confirm the local human account and sign in again.");
    }

    private static FirstProjectProvisioning.Blocked blocked(String message) {
        return new FirstProjectProvisioning.Blocked(message);
    }
}
