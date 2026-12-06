package com.hopeful117.devlogai.storycontextanalysis.service;

import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.shared.exception.ConflictException;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;

/** Transport of existing Core authority for new investigation v3 tasks. */
public final class StoryContextTemporalEnvelope {
    public static final String KEY = "temporalEnvelope";
    private static final String VERSION = "story-context-temporal-envelope/v1";

    private StoryContextTemporalEnvelope() {}

    public static Map<String, Object> metadata(Instant issuedAt, Instant deadlineAt, Instant permissionsExpireAt) {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("contractVersion", VERSION);
        result.put("issuedAt", issuedAt.toString());
        result.put("deadlineAt", deadlineAt.toString());
        if (permissionsExpireAt != null) {
            result.put("permissionsExpireAt", permissionsExpireAt.toString());
        }
        return result;
    }

    private static Map<?, ?> envelope(AiTask task) {
        if (task.getContextSnapshot() != null
                && task.getContextSnapshot().get("investigation") instanceof Map<?, ?> investigation
                && "story-context-agent-protocol/v3".equals(investigation.get("protocolVersion"))
                && investigation.get(KEY) instanceof Map<?, ?> value
                && VERSION.equals(value.get("contractVersion"))) {
            return value;
        }
        return Map.of();
    }

    public static boolean enabled(AiTask task) {
        return !envelope(task).isEmpty();
    }

    public static void requireLive(AiTask task, Instant now) {
        Map<?, ?> envelope = envelope(task);
        if (envelope.isEmpty()) return;
        if (task.getDeadlineAt() == null || !now.isBefore(task.getDeadlineAt())
                || envelope.get("permissionsExpireAt") instanceof String expiry
                && !now.isBefore(Instant.parse(expiry))) {
            throw new ConflictException("Story Context investigation deadline has elapsed");
        }
    }
}
