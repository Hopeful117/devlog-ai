package com.hopeful117.devlogai.retrieval.entity;

import com.hopeful117.devlogai.followup.FollowUpCode;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;
import java.util.UUID;

/**
 * One index generation of a document corpus (Story 0312). A scope is a project, a source and a
 * corpus; the database allows at most one ACTIVE and one CANDIDATE generation per scope.
 */
@Entity
@Table(name = "retrieval_corpus_generations")
@Getter
@Setter
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class RetrievalCorpusGeneration {

    /** ACTIVE serves searches; CANDIDATE is being built or failed; SUPERSEDED is only a source of reusable vectors. */
    public enum Role { ACTIVE, CANDIDATE, SUPERSEDED }

    @Id
    @Column(name = "generation_id", nullable = false)
    private UUID generationId;

    @Column(name = "project_id", nullable = false)
    private UUID projectId;

    @Column(name = "source_repository_id", nullable = false)
    private UUID sourceRepositoryId;

    @Enumerated(EnumType.STRING)
    @Column(name = "corpus", nullable = false, length = 30)
    private DocumentCorpus corpus;

    @Enumerated(EnumType.STRING)
    @Column(name = "role", nullable = false, length = 20)
    private Role role;

    /** Story 0329: root the generation was built for; NULL for rows built on the default root. */
    @Column(name = "document_root", length = 255)
    private String documentRoot;

    /** Whether this generation was built for the root now in effect for its corpus. */
    public boolean builtFor(DocumentCorpus scope, DocumentRoots roots) {
        return (documentRoot == null ? scope.root() : documentRoot).equals(roots.root(scope));
    }

    @Column(name = "target_revision", nullable = false, length = 64)
    private String targetRevision;

    /** Digest of the indexed corpus content; NULL for migrated rows until it is computed. */
    @Column(name = "corpus_digest", length = 64)
    private String corpusDigest;

    @Column(name = "embedding_model", nullable = false, length = 100)
    private String embeddingModel;

    /** Core-derived vector-space key of this generation (Story 0268); NULL for legacy rows. */
    @Column(name = "vector_space_id", length = 255)
    private String vectorSpaceId;

    /** Story 0269: chunker version bound to this generation; NULL for pre-0269 rows. */
    @Column(name = "chunker_version", length = 50)
    private String chunkerVersion;

    @Column(name = "expected_chunks", nullable = false)
    private int expectedChunks;

    @Column(name = "indexed_chunks", nullable = false)
    private int indexedChunks;

    @Column(name = "planned_provider_calls", nullable = false)
    private int plannedProviderCalls;

    @Column(name = "chunk_plan_digest", length = 64)
    private String chunkPlanDigest;

    @Column(name = "status", nullable = false, length = 20)
    private String status;

    @Column(name = "inventory_digest", length = 64)
    private String inventoryDigest;

    @Column(name = "expected_documents", nullable = false)
    private int expectedDocuments;

    @Column(name = "indexed_documents", nullable = false)
    private int indexedDocuments;

    @Column(name = "failed_documents", nullable = false)
    private int failedDocuments;

    @Column(name = "started_at", nullable = false)
    private Instant startedAt;

    @Column(name = "completed_at")
    private Instant completedAt;

    @Column(name = "last_error")
    private String lastError;

    /** Story 0319. NULL when the generation did not fail, or failed before that Story. */
    @Enumerated(EnumType.STRING)
    @Column(name = "failure_code", length = 40)
    private FollowUpCode failureCode;

    /** Tries of the same revision, the explicit or first one included; NULL for older rows. */
    @Column(name = "attempt")
    private Integer attempt;

    /** When Core starts this failed generation again by itself; NULL when it does not. */
    @Column(name = "next_attempt_at")
    private Instant nextAttemptAt;

    /** First failure of the series, kept across automatic retries. */
    @Column(name = "failing_since")
    private Instant failingSince;
}
