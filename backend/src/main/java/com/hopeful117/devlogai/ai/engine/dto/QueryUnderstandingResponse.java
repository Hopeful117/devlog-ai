package com.hopeful117.devlogai.ai.engine.dto;

import java.util.List;

public record QueryUnderstandingResponse(String reformulation, List<String> concepts) {
}
