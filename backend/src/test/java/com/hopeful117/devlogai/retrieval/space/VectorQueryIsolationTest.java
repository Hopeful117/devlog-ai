package com.hopeful117.devlogai.retrieval.space;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class VectorQueryIsolationTest {

    @Test
    void iterativeScanRequiresPgvector08OrLater() {
        assertThat(VectorQueryIsolation.supportsIterativeScan("0.8.0")).isTrue();
        assertThat(VectorQueryIsolation.supportsIterativeScan("0.8.1")).isTrue();
        assertThat(VectorQueryIsolation.supportsIterativeScan("0.10.0")).isTrue();
        assertThat(VectorQueryIsolation.supportsIterativeScan("1.0")).isTrue();
        assertThat(VectorQueryIsolation.supportsIterativeScan("0.7.4")).isFalse();
        assertThat(VectorQueryIsolation.supportsIterativeScan(null)).isFalse();
        assertThat(VectorQueryIsolation.supportsIterativeScan("garbage")).isFalse();
    }

    @Test
    void directInstanceRunsQueryUnchanged() {
        assertThat(VectorQueryIsolation.direct().query(() -> "result")).isEqualTo("result");
        assertThat(VectorQueryIsolation.direct().strategy()).isEqualTo(VectorQueryIsolation.Strategy.NONE);
    }
}
