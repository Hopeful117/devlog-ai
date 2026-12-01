package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy;
import com.hopeful117.devlogai.retrieval.contract.IndexableDocument;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceProperties;
import org.junit.jupiter.api.Test;

import java.time.Duration;
import java.util.Map;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;

/** Story 0268 AC8: without a configured vector space nothing is embedded or persisted. */
class RetrievalDocumentIndexingServiceUnconfiguredSpaceTest {

    @Test
    void unconfiguredVectorSpaceMakesNoProviderCallAndPersistsNothing() {
        EmbeddingClient client = mock(EmbeddingClient.class);
        RetrievalDocumentRepository repository = mock(RetrievalDocumentRepository.class);
        RetrievalDocumentPersistenceService persistence = mock(RetrievalDocumentPersistenceService.class);
        var service = new RetrievalDocumentIndexingServiceImpl(repository, client,
                new EmbeddingClientProperties(Duration.ofSeconds(1), "text-embedding-3-small"),
                persistence, new VectorSpaceIdentityResolver(new VectorSpaceProperties(null, null, null)),
                ProjectWideIndexingPolicy.of(true));

        IndexingResult result = service.index(document());

        assertThat(result).isEqualTo(IndexingResult.EMBEDDING_FAILED);
        verifyNoInteractions(client, repository, persistence);
    }

    /** Story 0270 A2 AC3: the choke point refuses before reading state or calling the provider. */
    @Test
    void disabledProjectWideChannelReadsNothingAndSendsNothing() {
        EmbeddingClient client = mock(EmbeddingClient.class);
        RetrievalDocumentRepository repository = mock(RetrievalDocumentRepository.class);
        RetrievalDocumentPersistenceService persistence = mock(RetrievalDocumentPersistenceService.class);
        var service = new RetrievalDocumentIndexingServiceImpl(repository, client,
                new EmbeddingClientProperties(Duration.ofSeconds(1), "gemini-embedding-2"), persistence,
                new VectorSpaceIdentityResolver(new VectorSpaceProperties(
                        "gemini", "models/gemini-embedding-2", "asymmetric-search-text-v1")),
                ProjectWideIndexingPolicy.of(false));

        assertThat(service.index(document())).isEqualTo(IndexingResult.DISABLED);
        verifyNoInteractions(client, repository, persistence);
    }

    private static IndexableDocument document() {
        return new IndexableDocument() {
            public UUID projectId() { return UUID.randomUUID(); }
            public String sourceType() { return "INSIGHT"; }
            public UUID sourceId() { return UUID.randomUUID(); }
            public String sourceRevision() { return null; }
            public String trustTier() { return "TRUSTED"; }
            public String status() { return "CURRENT"; }
            public String title() { return "t"; }
            public String content() { return "c"; }
            public Map<String, Object> metadata() { return Map.of(); }
        };
    }
}
