export const RESULT_SCHEMA_VERSION = "runtime-validation-result/v1";

export const SCENARIO_OUTCOMES = Object.freeze([
  "PASS",
  "FAIL",
  "INCONCLUSIVE",
  "NOT_EVALUATED",
]);

export function classifyScenario({ expected, observed, evidenceComplete }) {
  if (!expected || expected === "NOT_EVALUATED") {
    return { outcome: "NOT_EVALUATED", reasonCode: "SCENARIO_NOT_STARTED" };
  }
  if (!evidenceComplete || observed === "UNKNOWN" || observed === undefined) {
    return { outcome: "INCONCLUSIVE", reasonCode: "REQUIRED_EVIDENCE_MISSING" };
  }
  if (observed === expected) {
    return { outcome: "PASS", reasonCode: "EXPECTED_BEHAVIOR_OBSERVED" };
  }
  return { outcome: "FAIL", reasonCode: "EXPECTED_BEHAVIOR_NOT_OBSERVED" };
}

export function createResult({
  runId,
  scenarioId,
  scenario = { outcome: "NOT_EVALUATED" },
  runner = { outcome: "PREREQUISITE_FAILED" },
  runtime = { outcome: "NOT_STARTED" },
  evidence = { completeness: "ABSENT", phases: {} },
  cleanup = { outcome: "UNKNOWN" },
  configurationIntegrity = { outcome: "NOT_CHECKED" },
  configuration,
}) {
  if (typeof runId !== "string" || !runId) throw new TypeError("runId is required");
  if (typeof scenarioId !== "string" || !scenarioId) {
    throw new TypeError("scenarioId is required");
  }
  if (!SCENARIO_OUTCOMES.includes(scenario.outcome)) {
    throw new TypeError("scenario outcome is invalid");
  }
  return {
    schemaVersion: RESULT_SCHEMA_VERSION,
    runId,
    scenario: { id: scenarioId, ...scenario },
    runner,
    runtime,
    evidence,
    cleanup,
    configurationIntegrity,
    ...(configuration ? { configuration } : {}),
  };
}

export function validateResult(result) {
  const errors = [];
  if (!result || typeof result !== "object" || Array.isArray(result)) {
    return ["result must be an object"];
  }
  if (result.schemaVersion !== RESULT_SCHEMA_VERSION) errors.push("schemaVersion");
  if (typeof result.runId !== "string" || !result.runId) errors.push("runId");
  if (typeof result.scenario?.id !== "string" || !result.scenario.id) {
    errors.push("scenario.id");
  }
  if (!SCENARIO_OUTCOMES.includes(result.scenario?.outcome)) {
    errors.push("scenario.outcome");
  }
  if (
    ![
      "COMPLETED",
      "FAILED",
      "TIMED_OUT",
      "INTERRUPTED",
      "PREREQUISITE_FAILED",
    ].includes(result.runner?.outcome)
  ) errors.push("runner.outcome");
  if (
    ![
      "NOT_STARTED",
      "STARTUP_FAILED",
      "RUNNING",
      "TERMINATED",
      "UNEXPECTED_EXIT",
      "UNKNOWN",
    ].includes(result.runtime?.outcome)
  ) errors.push("runtime.outcome");
  if (
    !["COMPLETE", "PARTIAL", "ABSENT", "UNKNOWN"].includes(
      result.evidence?.completeness,
    )
  ) errors.push("evidence.completeness");
  if (!result.evidence?.phases || typeof result.evidence.phases !== "object") {
    errors.push("evidence.phases");
  }
  if (!["COMPLETE", "FAILED", "PARTIAL", "UNKNOWN"].includes(result.cleanup?.outcome)) {
    errors.push("cleanup.outcome");
  }
  if (
    ![
      "VERIFIED_UNCHANGED",
      "CHANGED",
      "NOT_CHECKED",
      "UNKNOWN",
    ].includes(result.configurationIntegrity?.outcome)
  ) errors.push("configurationIntegrity.outcome");
  return errors;
}

export function isFullySuccessfulHarnessExecution(result) {
  return validateResult(result).length === 0 &&
    result.scenario.outcome === "PASS" &&
    result.runner.outcome === "COMPLETED" &&
    result.runtime.outcome === "TERMINATED" &&
    result.evidence.completeness === "COMPLETE" &&
    result.cleanup.outcome === "COMPLETE" &&
    result.configurationIntegrity.outcome === "VERIFIED_UNCHANGED";
}
