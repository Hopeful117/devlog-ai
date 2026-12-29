package com.hopeful117.devlogai.contracts.engineeringcontext;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * Freshness declaration attached to an engineering context response
 * (ADR-062): which repository revision was observed, which revision the
 * DevLog knowledge baseline represents, and where those disagree. Purely
 * declarative — computed by the backend, never by MCP clients.
 *
 * <p>{@code status}, {@code behind} and {@code repositoryRevision} describe the project, whatever
 * revision was asked for. {@code answerRevision} is the revision this response describes; it differs
 * from the repository head when the caller asked for another one (ADR-062 D15). {@code behind} lists
 * what is late: OBSERVATION, IMPORT, ANALYSIS, ADR_INDEX.
 */
public record EngineeringContextFreshness(
        String status,
        String repositoryRevision,
        String contextRevision,
        List<SourceFreshness> sources,
        String answerRevision,
        List<String> behind
) {

    public static final String STATUS_CURRENT = "CURRENT";
    public static final String STATUS_STALE = "STALE";
    public static final String STATUS_NO_BASELINE = "NO_BASELINE";
    public static final String STATUS_UNKNOWN = "UNKNOWN";
    public static final String STATUS_PARTIALLY_FRESH = "PARTIALLY_FRESH";

    public EngineeringContextFreshness {
        sources = sources == null ? List.of() : List.copyOf(sources);
        behind = behind == null ? List.of() : List.copyOf(behind);
    }

    public EngineeringContextFreshness(String status, String repositoryRevision, String contextRevision,
            List<SourceFreshness> sources) {
        this(status, repositoryRevision, contextRevision, sources, null, List.of());
    }

    /**
     * Per-source persisted freshness state. {@code observedRevision} is the
     * latest repository revision actually observed for that source;
     * {@code contextRevision} is the revision represented by its latest
     * comparable knowledge baseline; {@code importedRevision} is its last complete
     * import; {@code indexedRevision} is the one its active ADR index covers.
     */
    public record SourceFreshness(
            UUID sourceId,
            String name,
            String status,
            String guidance,
            String observedRevision,
            String contextRevision,
            Instant checkedAt,
            String importedRevision,
            String indexedRevision,
            List<String> behind
    ) {
        public SourceFreshness {
            behind = behind == null ? List.of() : List.copyOf(behind);
        }
    }
}
