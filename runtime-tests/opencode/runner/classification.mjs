export function classifyToolExposure({ discovery, modelRequest, expectedExposure }) {
  if (!discovery || discovery === "UNKNOWN" || !modelRequest) {
    return { observation: "UNKNOWN", outcome: "INCONCLUSIVE", reasonCode: "DISCOVERY_OR_REQUEST_MISSING" };
  }
  const names = Array.isArray(modelRequest.toolNames) ? modelRequest.toolNames : [];
  const schemas = Array.isArray(modelRequest.schemaNames) ? modelRequest.schemaNames : [];
  const direct = names.includes("devlog_story_agent");
  const codemode = names.includes("execute") || names.includes("code_mode");
  const observation = direct
    ? "DIRECT_MCP"
    : codemode && schemas.length > 0
      ? "CODEMODE_ONLY"
      : names.length === 0
        ? "NO_EXPOSURE"
        : "UNKNOWN";
  if (!expectedExposure || expectedExposure === "UNKNOWN") {
    return { observation, outcome: "INCONCLUSIVE", reasonCode: "EXPECTED_EXPOSURE_UNPINNED" };
  }
  if (observation === "UNKNOWN") {
    return { observation, outcome: "INCONCLUSIVE", reasonCode: "MODEL_FACING_SCHEMA_INSUFFICIENT" };
  }
  if (observation === expectedExposure) {
    return { observation, outcome: "PASS", reasonCode: "EXPECTED_EXPOSURE_OBSERVED" };
  }
  return { observation, outcome: "FAIL", reasonCode: "EXPOSURE_DIFFERS_FROM_PINNED_EXPECTATION" };
}
