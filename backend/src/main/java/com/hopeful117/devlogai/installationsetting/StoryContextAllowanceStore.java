package com.hopeful117.devlogai.installationsetting;

import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.OptionalInt;

/** Persistence of the allowance history and read of the installation operator (V109). */
@Repository
@RequiredArgsConstructor
public class StoryContextAllowanceStore {
    private final JdbcTemplate db;

    public OptionalInt latest() {
        return db.queryForList(
                        "SELECT new_value FROM story_context_allowance_changes ORDER BY sequence DESC LIMIT 1",
                        Integer.class)
                .stream().mapToInt(Integer::intValue).findFirst();
    }

    /** Serializes changes until the surrounding transaction ends. */
    void lock() {
        db.execute("SET LOCAL lock_timeout = '10s'");
        db.execute("LOCK TABLE story_context_allowance_changes IN EXCLUSIVE MODE");
    }

    void append(Integer oldValue, int newValue, String actor, String clientId, String actorKind) {
        db.update("""
                INSERT INTO story_context_allowance_changes
                    (old_value, new_value, actor_principal_id, actor_client_id, actor_kind)
                VALUES (?, ?, ?, ?, ?)
                """, oldValue, newValue, actor, clientId, actorKind);
    }

    List<AllowanceChange> history() {
        return db.query("""
                SELECT old_value, new_value, actor_principal_id, actor_client_id, actor_kind, changed_at
                  FROM story_context_allowance_changes ORDER BY sequence DESC
                """, (row, index) -> new AllowanceChange(
                row.getObject("old_value", Integer.class), row.getInt("new_value"),
                row.getString("actor_principal_id"), row.getString("actor_client_id"),
                row.getString("actor_kind"),
                row.getObject("changed_at", OffsetDateTime.class)));
    }

    boolean isActiveOperator(String installation, String issuer, String subject) {
        return Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM personal_installation_operator_enrollments
                 WHERE installation_id = ? AND issuer = ? AND operator_subject = ? AND state = 'ACTIVE')
                """, Boolean.class, installation, issuer, subject));
    }
}
