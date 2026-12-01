package com.hopeful117.devlogai.retrieval.guard;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Story 0270 D6: deterministic check of any text before it is sent for
 * embedding. On Google's free tier submitted content may be used to improve
 * Google products, and sensitive, confidential or personal information must not
 * be submitted.
 *
 * <p>Conservative by design: a false positive blocks. Findings carry only the
 * pattern name and offset, never the matched text. This is a technical safety
 * net, not a data-classification guarantee. Changing the patterns requires a
 * new {@link #VERSION}.
 */
public final class OutboundEmbeddingContentGuard {

    public static final String VERSION = "content-guard-v1";

    public enum PatternName {
        EMAIL,
        PRIVATE_KEY,
        OPENAI_KEY,
        GOOGLE_API_KEY,
        GITHUB_TOKEN,
        SLACK_TOKEN,
        JWT,
        AWS_ACCESS_KEY_ID,
        CREDENTIAL_ASSIGNMENT
    }

    public record Finding(PatternName pattern, int offset) {
    }

    private record Rule(PatternName name, Pattern pattern) {
    }

    private static final List<Rule> RULES = List.of(
            new Rule(PatternName.EMAIL,
                    Pattern.compile("(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\\.[A-Za-z0-9-]+)*\\.[A-Za-z]{2,}")),
            new Rule(PatternName.PRIVATE_KEY,
                    Pattern.compile("-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
            new Rule(PatternName.OPENAI_KEY,
                    Pattern.compile("\\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}")),
            new Rule(PatternName.GOOGLE_API_KEY,
                    Pattern.compile("\\bAIza[0-9A-Za-z_-]{30,}")),
            new Rule(PatternName.GITHUB_TOKEN,
                    Pattern.compile("\\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
            new Rule(PatternName.SLACK_TOKEN,
                    Pattern.compile("\\bxox[abprs]-[A-Za-z0-9-]{10,}")),
            new Rule(PatternName.JWT,
                    Pattern.compile("\\beyJ[A-Za-z0-9_-]{10,}\\.eyJ[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}")),
            new Rule(PatternName.AWS_ACCESS_KEY_ID,
                    Pattern.compile("\\b(?:AKIA|ASIA)[0-9A-Z]{16}\\b")),
            new Rule(PatternName.CREDENTIAL_ASSIGNMENT,
                    Pattern.compile("(?i)\\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|client[_-]?secret)"
                            + "\\s*[:=]\\s*[\"']?(?![<{$])[^\\s\"'<>{}]{8,}")));

    private OutboundEmbeddingContentGuard() {
    }

    public static List<Finding> scan(String text) {
        if (text == null || text.isEmpty()) return List.of();
        List<Finding> findings = new ArrayList<>();
        for (Rule rule : RULES) {
            Matcher matcher = rule.pattern().matcher(text);
            if (matcher.find()) findings.add(new Finding(rule.name(), matcher.start()));
        }
        return List.copyOf(findings);
    }

    public static boolean blocks(String text) {
        return !scan(text).isEmpty();
    }
}
