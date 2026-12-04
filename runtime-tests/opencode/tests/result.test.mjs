import assert from "node:assert/strict";
import test from "node:test";
import { classifyScenario, createResult, isFullySuccessfulHarnessExecution, validateResult } from "../../shared/result-contract/result.mjs";
import { classifyToolExposure } from "../runner/classification.mjs";

test("runner failure does not turn behavior into failure", () => {
  const scenario = classifyScenario({ expected: "allowed", observed: "UNKNOWN", evidenceComplete: false });
  const result = createResult({
    runId: "run-1",
    scenarioId: "opencode.mcp-tool-exposure",
    scenario,
    runner: { outcome: "FAILED", reasonCode: "SUMMARY_BUILD_ERROR" },
    runtime: { outcome: "TERMINATED", exitCode: 0, signal: null },
    evidence: { completeness: "PARTIAL", phases: { model_request: "OBSERVED" } },
    cleanup: { outcome: "COMPLETE" },
    configurationIntegrity: { outcome: "VERIFIED_UNCHANGED" },
  });
  assert.equal(result.scenario.outcome, "INCONCLUSIVE");
  assert.equal(result.runner.outcome, "FAILED");
  assert.deepEqual(validateResult(result), []);
});

test("scenario classification handles missing, matching and contradictory evidence", () => {
  assert.equal(classifyScenario({ expected: "A", observed: "UNKNOWN", evidenceComplete: false }).outcome, "INCONCLUSIVE");
  assert.equal(classifyScenario({ expected: "A", observed: "A", evidenceComplete: true }).outcome, "PASS");
  assert.equal(classifyScenario({ expected: "A", observed: "B", evidenceComplete: true }).outcome, "FAIL");
});

test("exposure categories require discovery and model-facing request", () => {
  assert.equal(classifyToolExposure({ discovery: "OBSERVED", modelRequest: { toolNames: ["devlog_story_agent"] }, expectedExposure: "DIRECT_MCP" }).outcome, "PASS");
  assert.equal(classifyToolExposure({ discovery: "OBSERVED", modelRequest: { toolNames: ["execute"], schemaNames: ["tools"] }, expectedExposure: "CODEMODE_ONLY" }).observation, "CODEMODE_ONLY");
  assert.equal(classifyToolExposure({ discovery: "OBSERVED", modelRequest: { toolNames: [] }, expectedExposure: "NO_EXPOSURE" }).outcome, "PASS");
  assert.equal(classifyToolExposure({ discovery: "UNKNOWN", modelRequest: null, expectedExposure: "NO_EXPOSURE" }).outcome, "INCONCLUSIVE");
});

test("cleanup UNKNOWN or FAILED prevents a fully successful harness result without changing scenario outcome", () => {
  for (const cleanup of [{ outcome: "UNKNOWN" }, { outcome: "FAILED" }]) {
    const result = createResult({
      runId: "run-cleanup",
      scenarioId: "opencode.runtime-smoke",
      scenario: { outcome: "PASS" },
      runner: { outcome: "COMPLETED" },
      runtime: { outcome: "TERMINATED" },
      evidence: { completeness: "COMPLETE", phases: { runtime_termination: "OBSERVED" } },
      cleanup,
      configurationIntegrity: { outcome: "VERIFIED_UNCHANGED" },
    });
    assert.equal(result.scenario.outcome, "PASS");
    assert.equal(isFullySuccessfulHarnessExecution(result), false);
  }
});

test("only fully evidenced and completely cleaned execution qualifies as successful", () => {
  const result = createResult({
    runId: "run-success",
    scenarioId: "opencode.runtime-smoke",
    scenario: { outcome: "PASS" },
    runner: { outcome: "COMPLETED" },
    runtime: { outcome: "TERMINATED" },
    evidence: { completeness: "COMPLETE", phases: { runtime_termination: "OBSERVED" } },
    cleanup: { outcome: "COMPLETE" },
    configurationIntegrity: { outcome: "VERIFIED_UNCHANGED" },
  });
  assert.equal(isFullySuccessfulHarnessExecution(result), true);
});
