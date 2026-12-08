package com.hopeful117.devlogai.repositorysync;

import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.test.util.ReflectionTestUtils;

import static org.mockito.Mockito.verifyNoInteractions;

@ExtendWith(MockitoExtension.class)
class RepositorySyncJobStateServiceRecoveryModeTest {

    @Mock
    private RepositorySyncJobRepository jobs;

    @Mock
    private SourceRepository sources;

    @InjectMocks
    private RepositorySyncJobStateService service;

    @Test
    void doesNotRequeuePersistedJobsDuringRecoveryVerification() {
        ReflectionTestUtils.setField(service, "recoverySafeMode", true);

        service.requeueInterruptedJobs();

        verifyNoInteractions(jobs, sources);
    }
}
