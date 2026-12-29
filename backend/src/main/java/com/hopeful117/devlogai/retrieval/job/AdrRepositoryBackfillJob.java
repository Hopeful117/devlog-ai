package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Component;

@Component
@RequiredArgsConstructor
public class AdrRepositoryBackfillJob {

    private final SourceRepository sources;
    private final ProjectFreshnessService freshnessService;
    private final CorpusIndexingRunService runService;

    @Value("${devlog.retrieval.adr-indexing.enabled:false}")
    private boolean indexingEnabled;

    @Value("${devlog.retrieval.adr-indexing.backfill.enabled:false}")
    private boolean backfillEnabled;

    /** A failed index keeps its due time: a restart of Core is not a new attempt (Story 0319). */
    @EventListener(ApplicationReadyEvent.class)
    public void enqueueExistingSynchronizedRepositories() {
        if (!indexingEnabled || !backfillEnabled) return;
        for (Source source : sources.findByTypeAndActiveTrueOrderByProjectIdAscCreatedAtAscIdAsc(
                SourceType.GIT_REPOSITORY)) {
            freshnessService.latest(source.getProject().getId(), source.getId())
                    .map(value -> value.source().ingestedRevision())
                    .filter(revision -> revision != null && !revision.isBlank())
                    .ifPresent(revision -> runService.schedule(
                            source.getProject().getId(), source.getId(), revision, false));
        }
    }
}
