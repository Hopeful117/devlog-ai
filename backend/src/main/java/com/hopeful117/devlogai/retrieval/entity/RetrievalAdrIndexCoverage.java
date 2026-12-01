package com.hopeful117.devlogai.retrieval.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.IdClass;
import jakarta.persistence.Table;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "retrieval_adr_index_coverage")
@IdClass(RetrievalAdrIndexCoverage.Key.class)
@Getter
@Setter
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class RetrievalAdrIndexCoverage {

    @Id
    @Column(name = "project_id", nullable = false)
    private UUID projectId;

    @Id
    @Column(name = "source_repository_id", nullable = false)
    private UUID sourceRepositoryId;

    @Column(name = "generation_id", nullable = false)
    private UUID generationId;

    @Column(name = "target_revision", nullable = false, length = 64)
    private String targetRevision;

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

    @Data
    @NoArgsConstructor
    @AllArgsConstructor
    public static class Key implements java.io.Serializable {
        private UUID projectId;
        private UUID sourceRepositoryId;
    }
}
