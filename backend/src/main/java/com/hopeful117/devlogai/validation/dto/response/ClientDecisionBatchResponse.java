package com.hopeful117.devlogai.validation.dto.response;

import java.util.List;

public record ClientDecisionBatchResponse(List<ValidationResponse> decisions) {
}
