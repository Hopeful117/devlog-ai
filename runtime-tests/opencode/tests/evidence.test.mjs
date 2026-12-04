import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { EvidenceWriter, readEvidenceEvents } from "../runner/evidence.mjs";
import { createResult } from "../../shared/result-contract/result.mjs";

test("events persist incrementally, sanitize secrets/payloads, and survive late summary failure", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "runtime-evidence-"));
  const writer = await EvidenceWriter.create(root);
  try {
    await writer.append({
      phase: "model_request",
      state: "OBSERVED",
      details: {
        modelId: "synthetic/gate-probe",
        toolNames: ["execute"],
        prompt: "must not persist",
        authorization: "secret",
        responseBody: "private output",
      },
    });
    const eventsBeforeFailure = await readEvidenceEvents(root);
    assert.equal(eventsBeforeFailure.length, 1);
    assert.equal(eventsBeforeFailure[0].details.modelId, "synthetic/gate-probe");
    assert.equal("prompt" in eventsBeforeFailure[0].details, false);
    assert.equal("authorization" in eventsBeforeFailure[0].details, false);

    await writer.failAndWritePartial({
      runId: "run-1",
      scenarioId: "opencode.mcp-tool-exposure",
      reasonCode: "SUMMARY_BUILD_ERROR",
      runtimeOutcome: "TERMINATED",
      evidencePhases: { model_request: "OBSERVED", effective_registry: "UNKNOWN" },
    });
    const finalEvents = await readEvidenceEvents(root);
    assert.equal(finalEvents.length, 2);
    assert.equal(finalEvents[0].details.toolNames[0], "execute");
    const serialized = await readFile(path.join(root, "result.json"), "utf8");
    assert.match(serialized, /INCONCLUSIVE/);
    assert.doesNotMatch(serialized, /must not persist|secret|private output/);
  } finally {
    await writer.close();
    await rm(root, { recursive: true, force: true });
  }
});

test("cleanup failure is appended without replacing retained sanitized observations", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "runtime-cleanup-evidence-"));
  const writer = await EvidenceWriter.create(root);
  try {
    await writer.append({
      phase: "mcp_tool_discovery",
      state: "OBSERVED",
      details: { toolNames: ["devlog_story_agent"] },
    });
    await writer.append({
      phase: "cleanup",
      state: "FAILED",
      details: { reasonCode: "PROCESSES_SURVIVED_SIGKILL" },
    });
    await writer.writeResult(createResult({
      runId: "run-cleanup-failed",
      scenarioId: "opencode.runtime-smoke",
      scenario: { outcome: "PASS" },
      runner: { outcome: "COMPLETED" },
      runtime: { outcome: "TERMINATED" },
      evidence: { completeness: "COMPLETE", phases: { mcp_tool_discovery: "OBSERVED" } },
      cleanup: { outcome: "FAILED", reasonCode: "PROCESSES_SURVIVED_SIGKILL" },
      configurationIntegrity: { outcome: "VERIFIED_UNCHANGED" },
    }));
    const events = await readEvidenceEvents(root);
    const result = JSON.parse(await readFile(path.join(root, "result.json"), "utf8"));
    assert.equal(events.length, 2);
    assert.equal(events[0].phase, "mcp_tool_discovery");
    assert.equal(events[1].state, "FAILED");
    assert.equal(result.scenario.outcome, "PASS");
    assert.equal(result.cleanup.outcome, "FAILED");
  } finally {
    await writer.close();
    await rm(root, { recursive: true, force: true });
  }
});
