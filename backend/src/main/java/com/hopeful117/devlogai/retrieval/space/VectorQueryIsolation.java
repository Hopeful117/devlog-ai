package com.hopeful117.devlogai.retrieval.space;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.util.function.Supplier;

/**
 * Story 0268 D4 / P4: guarantees that a vector query filtered by vector space
 * returns its full top-K of compatible rows.
 *
 * <p>An HNSW index scan applies {@code WHERE} filters after the approximate
 * scan and may therefore return fewer than K rows. Inside one read-only
 * transaction this enables pgvector's strict iterative scan when the installed
 * extension supports it (0.8+), and otherwise disables index scans so the
 * filtered query is exact. Isolation itself never depends on this: the filter
 * is always in SQL; this only protects recall.
 */
@Component
public class VectorQueryIsolation {

    private static final Logger log = LoggerFactory.getLogger(VectorQueryIsolation.class);

    public enum Strategy { ITERATIVE_SCAN, EXACT_SCAN, NONE }

    private final JdbcTemplate jdbc;
    private final TransactionTemplate transaction;
    private volatile Strategy strategy;

    @Autowired
    public VectorQueryIsolation(JdbcTemplate jdbc, PlatformTransactionManager transactionManager) {
        this.jdbc = jdbc;
        this.transaction = new TransactionTemplate(transactionManager);
    }

    private VectorQueryIsolation() {
        this.jdbc = null;
        this.transaction = null;
        this.strategy = Strategy.NONE;
    }

    /** Pass-through instance for unit tests that mock the repository. */
    public static VectorQueryIsolation direct() {
        return new VectorQueryIsolation();
    }

    public <T> T query(Supplier<T> vectorQuery) {
        if (transaction == null) {
            return vectorQuery.get();
        }
        Strategy selected = strategy();
        String parameter = switch (selected) {
            case ITERATIVE_SCAN -> "hnsw.iterative_scan";
            case EXACT_SCAN -> "enable_indexscan";
            case NONE -> null;
        };
        return transaction.execute(status -> {
            if (parameter == null) return vectorQuery.get();
            String previous = jdbc.queryForObject("SELECT current_setting(?, true)", String.class, parameter);
            jdbc.execute(selected == Strategy.ITERATIVE_SCAN
                    ? "SET LOCAL hnsw.iterative_scan = strict_order"
                    : "SET LOCAL enable_indexscan = off");
            try {
                return vectorQuery.get();
            } finally {
                // Restore so the setting never leaks into an enclosing transaction.
                // If the transaction is already aborted, rollback discards SET LOCAL anyway.
                try {
                    jdbc.queryForObject("SELECT set_config(?, ?, true)", String.class,
                            parameter, previous == null || previous.isEmpty()
                                    ? (selected == Strategy.ITERATIVE_SCAN ? "off" : "on") : previous);
                } catch (RuntimeException restoreFailure) {
                    log.debug("Could not restore {} after vector query: {}", parameter,
                            restoreFailure.getMessage());
                }
            }
        });
    }

    public Strategy strategy() {
        Strategy current = strategy;
        if (current == null) {
            current = detect();
            strategy = current;
        }
        return current;
    }

    private Strategy detect() {
        String version = jdbc.query(
                "SELECT extversion FROM pg_extension WHERE extname = 'vector'",
                result -> result.next() ? result.getString(1) : null);
        Strategy detected = supportsIterativeScan(version) ? Strategy.ITERATIVE_SCAN : Strategy.EXACT_SCAN;
        log.info("pgvector extension version {}; filtered vector queries use {}", version, detected);
        return detected;
    }

    static boolean supportsIterativeScan(String version) {
        if (version == null || version.isBlank()) return false;
        String[] parts = version.trim().split("\\.");
        try {
            int major = Integer.parseInt(parts[0]);
            int minor = parts.length > 1 ? Integer.parseInt(parts[1]) : 0;
            return major > 0 || minor >= 8;
        } catch (NumberFormatException invalid) {
            return false;
        }
    }
}
