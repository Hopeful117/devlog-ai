package com.hopeful117.devlogai.analysis.result.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.analysis.result.dto.AnalysisResultResponse;
import java.util.UUID;

public interface AnalysisResultQueryService {
    /** For Core's own use; a request must go through the variant that checks project access. */
    AnalysisResultResponse getResult(UUID analysisId);

    AnalysisResultResponse getResult(UUID analysisId, AuthenticatedPrincipal principal);
}