import { mkdir, open, rename, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { createResult, validateResult } from "../../shared/result-contract/result.mjs";

const SAFE_TOOL_NAMES = new Set([
  "devlog_story_agent",
  "execute",
  "task",
  "code_mode",
  "subagent",
]);
const SAFE_DETAILS = new Set([
  "pid",
  "processStartIdentity",
  "namespaceId",
  "modelId",
  "toolNames",
  "toolCount",
  "schemaCount",
  "schemaDigest",
  "reasonCode",
  "signal",
  "exitCode",
  "allowed",
  "fixtureCase",
  "status",
  "version",
]);
const ALLOWED_PHASES = new Set([
  "runner_start",
  "prerequisite",
  "profile_created",
  "fixture_start",
  "fixture_ready",
  "runtime_start",
  "plugin_loading",
  "plugin_setup",
  "mcp_connection",
  "mcp_tool_discovery",
  "effective_registry",
  "model_request",
  "compaction",
  "mcp_dispatch",
  "subagent_dispatch",
  "gate_decision",
  "session_inventory",
  "runtime_termination",
  "cleanup",
  "runner_failure",
]);
const ALLOWED_STATES = new Set([
  "OBSERVED",
  "NOT_OBSERVED",
  "NOT_SUPPORTED",
  "UNKNOWN",
  "STARTED",
  "SUCCEEDED",
  "FAILED",
]);

function sanitizeDetails(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const result = {};
  for (const [key, child] of Object.entries(value)) {
    if (!SAFE_DETAILS.has(key)) continue;
    if (key === "toolNames" && Array.isArray(child)) {
      result.toolNames = child.filter((name) => SAFE_TOOL_NAMES.has(name)).slice(0, 32);
    } else if (["pid", "processStartIdentity", "toolCount", "schemaCount", "exitCode"].includes(key)) {
      if (Number.isSafeInteger(child) && child >= 0) result[key] = child;
    } else if (["allowed"].includes(key)) {
      if (typeof child === "boolean") result[key] = child;
    } else if (key === "modelId") {
      if (typeof child === "string" && /^synthetic\/[A-Za-z0-9._-]{1,64}$/.test(child)) result[key] = child;
    } else if (key === "signal") {
      if (["SIGTERM", "SIGKILL", "SIGINT", "SIGHUP"].includes(child)) result[key] = child;
    } else if (["reasonCode", "status", "fixtureCase", "version"].includes(key)) {
      if (typeof child === "string" && /^[A-Z0-9_.-]{1,64}$/.test(child)) result[key] = child;
    } else if (key === "schemaDigest") {
      if (typeof child === "string" && /^[a-f0-9]{64}$/.test(child)) result[key] = child;
    } else if (key === "namespaceId") {
      if (typeof child === "string" && /^pid:\[\d+\]$/.test(child)) result[key] = child;
    }
  }
  return result;
}

export class EvidenceWriter {
  #handle;
  #sequence = 0;
  #tail = Promise.resolve();
  #closed = false;

  static async create(evidenceDir) {
    await mkdir(evidenceDir, { recursive: true, mode: 0o700 });
    const writer = new EvidenceWriter();
    writer.directory = evidenceDir;
    writer.eventsPath = path.join(evidenceDir, "events.jsonl");
    writer.resultPath = path.join(evidenceDir, "result.json");
    writer.#handle = await open(writer.eventsPath, "wx", 0o600);
    return writer;
  }

  append({ phase, state, details = {} }) {
    if (this.#closed) return Promise.reject(new Error("evidence writer is closed"));
    if (!ALLOWED_PHASES.has(phase)) return Promise.reject(new TypeError("unknown evidence phase"));
    if (!ALLOWED_STATES.has(state)) return Promise.reject(new TypeError("unknown evidence state"));
    const record = {
      schemaVersion: "runtime-validation-events/v1",
      eventId: randomUUID(),
      sequence: ++this.#sequence,
      timestamp: new Date().toISOString(),
      phase,
      state,
      details: sanitizeDetails(details),
    };
    const line = `${JSON.stringify(record)}\n`;
    this.#tail = this.#tail.then(async () => {
      await this.#handle.write(line);
      await this.#handle.sync();
      return record;
    });
    return this.#tail;
  }

  async writeResult(result) {
    const errors = validateResult(result);
    if (errors.length) throw new TypeError(`invalid result: ${errors.join(", ")}`);
    const temporary = path.join(
      this.directory,
      `.result-${process.pid}-${this.#sequence}.tmp`,
    );
    const contents = `${JSON.stringify(result, null, 2)}\n`;
    await writeFile(temporary, contents, { flag: "wx", mode: 0o600 });
    const file = await open(temporary, "r");
    try {
      await file.sync();
    } finally {
      await file.close();
    }
    await rename(temporary, this.resultPath);
  }

  async failAndWritePartial({
    runId,
    scenarioId,
    reasonCode,
    runnerOutcome = "FAILED",
    runtimeOutcome = "UNKNOWN",
    cleanupOutcome = "UNKNOWN",
    evidencePhases = {},
  }) {
    await this.append({
      phase: "runner_failure",
      state: "FAILED",
      details: { reasonCode },
    });
    await this.writeResult(
      createResult({
        runId,
        scenarioId,
        scenario: { outcome: "INCONCLUSIVE", reasonCode: "RUNNER_FAILED" },
        runner: { outcome: runnerOutcome, reasonCode },
        runtime: { outcome: runtimeOutcome },
        evidence: { completeness: this.#sequence > 1 ? "PARTIAL" : "ABSENT", phases: evidencePhases },
        cleanup: { outcome: cleanupOutcome },
        configurationIntegrity: { outcome: "NOT_CHECKED" },
      }),
    );
  }

  async close() {
    if (this.#closed) return;
    await this.#tail;
    this.#closed = true;
    await this.#handle.close();
  }
}

export async function readEvidenceEvents(evidenceDir) {
  const file = await open(path.join(evidenceDir, "events.jsonl"), "r").catch(() => undefined);
  if (!file) return [];
  try {
    const text = await file.readFile("utf8");
    return text
      .split(/\r?\n/)
      .filter(Boolean)
      .map((line) => JSON.parse(line));
  } finally {
    await file.close();
  }
}

export async function removeIncompleteResult(evidenceDir) {
  await rm(path.join(evidenceDir, "result.json"), { force: true });
}
