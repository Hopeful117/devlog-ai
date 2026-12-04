import assert from "node:assert/strict";
import test from "node:test";
import { createPlugin } from "../src/plugin-adapter.js";
import plugin from "../src/plugin.js";
import { handoffForTest, promptWithHandoff } from "../src/gate.js";

const location = {
  project: { id: "project-a" },
  directory: "/synthetic/project-a",
  workspaceID: "workspace-a",
};
const sessionID = "parent-session";
const taskID = "123e4567-e89b-42d3-a456-426614174000";

test("exports the host plugin shape without a runtime SDK dependency", () => {
  assert.equal(plugin.id, "devlog-preflight-gate");
  assert.equal(typeof plugin.setup, "function");
});

function successPayload() {
  return {
    status: "COMPLETED",
    aiTaskId: taskID,
    snapshotId: taskID,
    diagnostics: { status: "COMPLETED" },
    result: {
      analysis: { objectiveUnderstanding: { summary: "synthetic" } },
      contextDigest: "context-digest",
      projectionDigest: "projection-digest",
      scope: { projectSlug: "devlog-ai" },
      freshness: {
        status: "PARTIALLY_FRESH",
        state: "STALE",
        warnings: ["PROJECT_CONTEXT_STALE"],
      },
      accounting: { truncated: true, budget: 100, selectedCount: 1 },
    },
  };
}

test("registers hooks, enforces the handoff, and disposes bounded state", async () => {
  const hooks = new Map();
  const disposed = [];
  const logs = [];
  const ctx = {
    location,
    session: {
      async get({ sessionID: requested }) {
        return {
          id: requested,
          projectID: location.project.id,
          location: {
            directory: location.directory,
            workspaceID: location.workspaceID,
          },
        };
      },
    },
    tool: {
      async hook(name, callback) {
        hooks.set(name, callback);
        return {
          async dispose() {
            disposed.push(name);
          },
        };
      },
    },
    app: {
      async log(entry) {
        logs.push(entry);
      },
    },
  };
  const plugin = createPlugin((definition) => definition);
  const cleanup = await plugin.setup(ctx);

  const child = (id, prompt) => ({
    tool: "subagent",
    id,
    sessionID,
    agent: "parent-agent",
    input: { agent: "explore", description: "synthetic", prompt },
  });
  await assert.rejects(
    hooks.get("execute.before")(child("denied-call", "no handoff")),
    /DEVLOG_PREFLIGHT_REQUIRED/,
  );

  await hooks.get("execute.after")({
    tool: "devlog_devlog_story_agent",
    id: "preflight-call",
    status: "completed",
    sessionID,
    agent: "parent-agent",
    input: {
      projectSlug: "devlog-ai",
      intent: "inspect synthetic fixture",
    },
    result: {
      content: [{ type: "text", text: JSON.stringify(successPayload()) }],
    },
  });

  const stored = {
    status: "COMPLETED",
    tool: "devlog_devlog_story_agent",
    projectSlug: "devlog-ai",
    intent: "inspect synthetic fixture",
    aiTaskId: taskID,
    snapshotId: taskID,
    contextDigest: "context-digest",
    projectionDigest: "projection-digest",
    freshness: successPayload().result.freshness,
    accounting: successPayload().result.accounting,
  };
  const prompt = promptWithHandoff(handoffForTest(stored));
  await hooks.get("execute.before")(child("allowed-call", prompt));
  assert.equal(logs.some((entry) =>
    entry.body.message === "DEVLOG_EXPLORE_ALLOWED",
  ), true);

  await cleanup();
  assert.deepEqual(disposed.sort(), ["execute.after", "execute.before"]);
  await assert.rejects(
    hooks.get("execute.before")(child("after-disposal", prompt)),
    /DEVLOG_PREFLIGHT_REQUIRED/,
  );
});

test("fails closed when the host session belongs to another location", async () => {
  const hooks = new Map();
  const ctx = {
    location,
    session: {
      async get() {
        return {
          projectID: "other-project",
          location: { directory: "/other", workspaceID: "other-workspace" },
        };
      },
    },
    tool: {
      async hook(name, callback) {
        hooks.set(name, callback);
        return { async dispose() {} };
      },
    },
    app: { async log() {} },
  };
  const plugin = createPlugin((definition) => definition);
  const cleanup = await plugin.setup(ctx);
  await hooks.get("execute.after")({
    tool: "devlog_devlog_story_agent",
    id: "foreign-preflight",
    status: "completed",
    sessionID,
    input: { projectSlug: "devlog-ai", intent: "synthetic" },
    result: { content: [{ type: "text", text: JSON.stringify(successPayload()) }] },
  });
  await assert.rejects(
    hooks.get("execute.before")({
      tool: "subagent",
      id: "foreign-child",
      sessionID,
      agent: "parent-agent",
      input: { agent: "explore", prompt: "DEVLOG_PREFLIGHT_V1" },
    }),
    /DEVLOG_PREFLIGHT_REQUIRED/,
  );
  await cleanup();
});

test("accepts matching locations when OpenCode omits optional workspace IDs", async () => {
  const hooks = new Map();
  const locationWithoutWorkspace = {
    project: { id: "project-a" },
    directory: "/synthetic/project-a",
  };
  const ctx = {
    location: locationWithoutWorkspace,
    session: {
      async get() {
        return {
          projectID: "project-a",
          location: { directory: "/synthetic/project-a" },
        };
      },
    },
    tool: {
      async hook(name, callback) {
        hooks.set(name, callback);
        return { async dispose() {} };
      },
    },
    app: { async log() {} },
  };
  const configured = createPlugin((definition) => definition);
  const cleanup = await configured.setup(ctx);
  await hooks.get("execute.after")({
    tool: "devlog_devlog_story_agent",
    id: "no-workspace-preflight",
    status: "completed",
    sessionID,
    input: { projectSlug: "devlog-ai", intent: "synthetic" },
    result: { content: [{ type: "text", text: JSON.stringify(successPayload()) }] },
  });
  const stored = {
    status: "COMPLETED",
    tool: "devlog_devlog_story_agent",
    projectSlug: "devlog-ai",
    intent: "synthetic",
    aiTaskId: taskID,
    snapshotId: taskID,
    contextDigest: "context-digest",
    projectionDigest: "projection-digest",
    freshness: successPayload().result.freshness,
    accounting: successPayload().result.accounting,
  };
  await hooks.get("execute.before")({
    tool: "subagent",
    id: "no-workspace-child",
    sessionID,
    agent: "parent-agent",
    input: {
      agent: "explore",
      prompt: promptWithHandoff(handoffForTest(stored)),
    },
  });
  await cleanup();
});
