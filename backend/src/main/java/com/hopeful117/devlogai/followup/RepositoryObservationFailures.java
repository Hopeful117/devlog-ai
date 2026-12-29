package com.hopeful117.devlogai.followup;

import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.sql.Timestamp;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

/** Last failed observation of each source. A row exists only while the observation fails. */
@Repository
@RequiredArgsConstructor
public class RepositoryObservationFailures {

    private final JdbcTemplate jdbc;

    public void record(UUID sourceId, FollowUpCode code, Instant now) {
        jdbc.update("""
                INSERT INTO repository_observation_failures
                    (source_id, failure_code, attempts, failing_since, last_failed_at)
                VALUES (?, ?, 1, ?, ?)
                ON CONFLICT (source_id) DO UPDATE
                   SET failure_code = EXCLUDED.failure_code,
                       attempts = repository_observation_failures.attempts + 1,
                       last_failed_at = EXCLUDED.last_failed_at
                """, sourceId, code.name(), Timestamp.from(now), Timestamp.from(now));
    }

    public void clear(UUID sourceId) {
        jdbc.update("DELETE FROM repository_observation_failures WHERE source_id = ?", sourceId);
    }

    public Optional<Failure> find(UUID sourceId) {
        return jdbc.query("""
                SELECT failure_code, attempts, failing_since, last_failed_at
                  FROM repository_observation_failures WHERE source_id = ?
                """, (row, index) -> new Failure(FollowUpCode.valueOf(row.getString(1)), row.getInt(2),
                row.getTimestamp(3).toInstant(), row.getTimestamp(4).toInstant()), sourceId).stream().findFirst();
    }

    public record Failure(FollowUpCode code, int attempts, Instant since, Instant lastFailedAt) {

        /** The step is tried at a fixed interval: attention comes after the time of the growing delays. */
        boolean needsAttention(Instant now) {
            return since.plus(RetrySchedule.window()).isBefore(now);
        }
    }
}
