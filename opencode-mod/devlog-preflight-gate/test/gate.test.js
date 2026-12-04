import assert from "node:assert/strict";
import test from "node:test";
import {
  HANDOFF_TTL_MS,
  clearGateState,
  createGateState,
  evaluateDelegation,
  handoffForTest,
  promptWithHandoff,
  recordPreflight,
} from "../src/gate.js";

const location = {
  project: { id: "project-a" },
  directory: "/synthetic/project-a",
  workspaceID: "workspace-a",
};
const sessionID = "parent-session";
const projectSlug = "devlog-ai";
const intent = "inspect the synthetic fixture";
const taskID = "123e4567-e89b-42d3-a456-426614174000";

function successResult(overrides = {}) {
  return {
    status: "COMPLETED",
    aiTaskId: taskID,
    snapshotId: taskID,
    diagnostics: { status: "COMPLETED" },
    result: {
      analysis: { objectiveUnderstanding: { summary: "synthetic" } },
      contextDigest: "context-digest",
      projectionDigest: "projection-digest",
      scope: { projectSlug },
      freshness: {
        status: "PARTIALLY_FRESH",
        state: "STALE",
        warnings: ["PROJECT_CONTEXT_STALE"],
      },
      accounting: {
        truncated: true,
        budget: 100,
        candidateCount: 4,
        selectedCount: 2,
      },
    },
    ...overrides,
  };
}

function preflightEvent({
  id = "preflight-call",
  status = "completed",
  payload = successResult(),
  tool = "devlog_devlog_story_agent",
  input = { projectSlug, intent, files: ["synthetic.md"] },
  encoding = "content",
} = {}) {
  const result =
    encoding === "output"
      ? { output: payload }
      : {
          content: [{ type: "text", text: JSON.stringify(payload) }],
        };
  return {
    tool,
    id,
    status,
    sessionID,
    agent: "parent-agent",
    input,
    result,
  };
}

function recordSuccess(state, now = 1_000) {
  assert.deepEqual(
    recordPreflight(state, preflightEvent(), location, now),
    { recorded: true, status: "COMPLETED", refreshed: true },
  );
  return state.sessions.values().next().value.preflight;
}

function delegationEvent({
  id = "child-call",
  tool = "subagent",
  input,
  agent = "parent-agent",
  session = sessionID,
} = {}) {
  return {
    tool,
    id,
    sessionID: session,
    agent,
    input:
      input ??
      {
        agent: "explore",
        description: "synthetic",
        prompt: "",
      },
  };
}

test("records the completed structured DevLog result", () => {
  const state = createGateState();
  const result = recordPreflight(state, preflightEvent(), location, 10);
  assert.equal(result.recorded, true);
  assert.equal(result.status, "COMPLETED");
  assert.equal(state.sessions.size, 1);
});

test("rejects the confirmed V2 native subagent shape when handoff is absent", () => {
  const state = createGateState();
  const event = delegationEvent({
    input: {
      agent: "explore",
      description: "synthetic",
      prompt: "Repository request without handoff",
    },
  });
  assert.equal(evaluateDelegation(state, event, location, 10).decision, "DENY");
  assert.equal(
    evaluateDelegation(state, event, location, 10).reason,
    "DEVLOG_PREFLIGHT_REQUIRED",
  );
});

test("allows a matching success handoff and reuses it within its TTL", () => {
  const state = createGateState();
  const record = recordSuccess(state);
  const handoff = handoffForTest(record);
  const first = delegationEvent({
    id: "child-one",
    input: {
      agent: "explore",
      description: "synthetic",
      prompt: promptWithHandoff(handoff),
    },
  });
  const second = delegationEvent({
    id: "child-two",
    input: {
      agent: "explore",
      description: "synthetic",
      prompt: promptWithHandoff(handoff),
    },
  });
  assert.equal(evaluateDelegation(state, first, location, 2_000).decision, "ALLOW");
  assert.equal(evaluateDelegation(state, second, location, 3_000).decision, "ALLOW");
});

test("supports the verified legacy aliases without claiming runtime compatibility", () => {
  const state = createGateState();
  const record = recordSuccess(state);
  const prompt = promptWithHandoff(handoffForTest(record));
  for (const [tool, alias] of [
    ["task", "subagent_type"],
    ["subagent", "subagentType"],
  ]) {
    const result = evaluateDelegation(
      state,
      delegationEvent({
        id: `legacy-${alias}`,
        tool,
        input: { [alias]: "explore", prompt },
      }),
      location,
      2_000,
    );
    assert.equal(result.decision, "ALLOW");
  }
});

test("allows FAILED_NON_BLOCKING only with the complete failure handoff", () => {
  const state = createGateState();
  const failedPayload = {
    status: "FAILED",
    aiTaskId: taskID,
    snapshotId: taskID,
    diagnostics: { status: "FAILED", failureCode: "CONTEXT_UNAVAILABLE" },
    result: { scope: { projectSlug } },
  };
  assert.equal(
    recordPreflight(
      state,
      preflightEvent({ id: "failed-call", payload: failedPayload }),
      location,
      1_000,
    ).recorded,
    true,
  );
  const record = state.sessions.values().next().value.preflight;
  const valid = handoffForTest(record);
  const event = delegationEvent({
    input: {
      agent: "explore",
      prompt: promptWithHandoff(valid),
    },
  });
  assert.equal(evaluateDelegation(state, event, location, 2_000).decision, "ALLOW");

  const missingDisclosure = handoffForTest(record, {
    limitations: [],
  });
  assert.equal(
    evaluateDelegation(
      state,
      delegationEvent({
        id: "missing-disclosure",
        input: {
          agent: "explore",
          prompt: promptWithHandoff(missingDisclosure),
        },
      }),
      location,
      2_000,
    ).decision,
    "DENY",
  );
});

test("does not invent task identity or successful context for a taskless failure", () => {
  const state = createGateState();
  const payload = {
    status: "NOT_ESTABLISHED",
    diagnostics: {
      status: "NOT_ESTABLISHED",
      code: "PROJECT_NOT_FOUND",
    },
  };
  assert.equal(
    recordPreflight(
      state,
      preflightEvent({ id: "taskless-failure", payload }),
      location,
      1_000,
    ).recorded,
    true,
  );
  const record = state.sessions.values().next().value.preflight;
  assert.equal(record.aiTaskId, undefined);
  const honest = handoffForTest(record);
  assert.equal(
    evaluateDelegation(
      state,
      delegationEvent({
        id: "taskless-child",
        input: {
          agent: "explore",
          prompt: promptWithHandoff(honest),
        },
      }),
      location,
      2_000,
    ).decision,
    "ALLOW",
  );

  const fabricated = handoffForTest(record, {
    contextDigest: "invented-success-digest",
    freshness: { state: "FRESH", status: "FRESH" },
  });
  assert.equal(
    evaluateDelegation(
      state,
      delegationEvent({
        id: "taskless-child-fabricated",
        input: {
          agent: "explore",
          prompt: promptWithHandoff(fabricated),
        },
      }),
      location,
      2_000,
    ).decision,
    "DENY",
  );
});

test("does not authorize timed-out, pending, malformed, or error tool outcomes", () => {
  const payloads = [
    { status: "SUBMITTED", aiTaskId: taskID, diagnostics: { status: "SUBMITTED" } },
    { status: "PROCESSING", aiTaskId: taskID, diagnostics: { status: "PROCESSING" } },
    { status: "TIMED_OUT", aiTaskId: taskID, diagnostics: { status: "TIMED_OUT" } },
    { status: "FAILED_NON_BLOCKING", diagnostics: { status: "FAILED_NON_BLOCKING" } },
    { status: "COMPLETED", diagnostics: { status: "FAILED" } },
    { status: "COMPLETED", aiTaskId: "bad-id", diagnostics: { status: "COMPLETED" } },
  ];
  for (const [index, payload] of payloads.entries()) {
    const state = createGateState();
    assert.equal(
      recordPreflight(
        state,
        preflightEvent({ id: `invalid-${index}`, payload }),
        location,
        1_000,
      ).recorded,
      false,
    );
    assert.equal(
      evaluateDelegation(
        state,
        delegationEvent({ id: `child-${index}` }),
        location,
        2_000,
      ).decision,
      "DENY",
    );
  }

  const state = createGateState();
  assert.equal(
    recordPreflight(
      state,
      preflightEvent({ id: "host-error", status: "error" }),
      location,
      1_000,
    ).recorded,
    false,
  );
  assert.equal(
    recordPreflight(
      createGateState(),
      {
        ...preflightEvent({ id: "mcp-error" }),
        result: {
          isError: true,
          content: [
            { type: "text", text: JSON.stringify(successResult()) },
          ],
        },
      },
      location,
      1_000,
    ).recorded,
    false,
  );
});

test("denies mismatched project, intent, status and result metadata", () => {
  const state = createGateState();
  const record = recordSuccess(state);
  const handoff = handoffForTest(record);
  for (const [index, patch] of [
    { projectSlug: "other-project" },
    { intent: "different request" },
    { status: "FAILED_NON_BLOCKING" },
    { contextDigest: "forged" },
    { freshness: { ...record.freshness, state: "FRESH" } },
    { accounting: { ...record.accounting, truncated: false } },
    { trustTierSummary: [] },
    { trustTierSummary: ["TRUSTED", "TECHNICAL_EVIDENCE"] },
    { extra: "unexpected" },
  ].entries()) {
    const altered = { ...handoff, ...patch };
    assert.equal(
      evaluateDelegation(
        state,
        delegationEvent({
          id: `mismatch-${index}`,
          input: {
            agent: "explore",
            prompt: promptWithHandoff(altered),
          },
        }),
        location,
        2_000,
      ).decision,
      "DENY",
    );
  }
});

test("denies missing, malformed, duplicate and version-mismatched handoffs", () => {
  const state = createGateState();
  recordSuccess(state);
  const prompts = [
    "",
    "DEVLOG_PREFLIGHT",
    "DEVLOG_PREFLIGHT_V1```json\n{}\n```",
    "DEVLOG_PREFLIGHT_V1```json\n{broken}\n```",
    `${promptWithHandoff(handoffForTest(state.sessions.values().next().value.preflight))}\n${promptWithHandoff(handoffForTest(state.sessions.values().next().value.preflight))}`,
    promptWithHandoff(
      handoffForTest(state.sessions.values().next().value.preflight, {
        schemaVersion: 2,
      }),
    ),
  ];
  for (const [index, prompt] of prompts.entries()) {
    assert.equal(
      evaluateDelegation(
        state,
        delegationEvent({
          id: `bad-handoff-${index}`,
          input: { agent: "explore", prompt },
        }),
        location,
        2_000,
      ).decision,
      "DENY",
    );
  }
});

test("expires authorization after five minutes and does not extend on duplicate result", () => {
  const state = createGateState();
  recordSuccess(state, 1_000);
  const duplicate = recordPreflight(
    state,
    preflightEvent(),
    location,
    1_000 + HANDOFF_TTL_MS - 1,
  );
  assert.deepEqual(duplicate, {
    recorded: false,
    reason: "DUPLICATE_OR_MISSING_CALL_ID",
  });
  assert.equal(state.sessions.values().next().value.preflight.issuedAt, 1_000);
  const record = state.sessions.values().next().value.preflight;
  assert.equal(
    evaluateDelegation(
      state,
      delegationEvent({
        input: {
          agent: "explore",
          prompt: promptWithHandoff(handoffForTest(record)),
        },
      }),
      location,
      1_000 + HANDOFF_TTL_MS + 1,
    ).decision,
    "DENY",
  );
});

test("expires authorization exactly at the five-minute boundary", () => {
  const state = createGateState();
  const record = recordSuccess(state, 1_000);
  assert.equal(
    evaluateDelegation(
      state,
      delegationEvent({
        id: "ttl-boundary-child",
        input: {
          agent: "explore",
          prompt: promptWithHandoff(handoffForTest(record)),
        },
      }),
      location,
      1_000 + HANDOFF_TTL_MS,
    ).decision,
    "DENY",
  );
});

test("does not transfer authorization across session, project, workspace, or location", () => {
  const state = createGateState();
  const record = recordSuccess(state);
  const prompt = promptWithHandoff(handoffForTest(record));
  const sessionMismatch = evaluateDelegation(
    state,
    delegationEvent({
      id: "foreign-session",
      session: "other-session",
      input: { agent: "explore", prompt },
    }),
    location,
    2_000,
  );
  assert.equal(sessionMismatch.decision, "DENY");
  const locationMismatch = evaluateDelegation(
    state,
    delegationEvent({
      id: "foreign-location",
      input: { agent: "explore", prompt },
    }),
    { ...location, workspaceID: "workspace-b" },
    2_000,
  );
  assert.equal(locationMismatch.decision, "DENY");
});

test("bounds retained session authorization state and evicts oldest sessions", () => {
  const state = createGateState();
  const first = preflightEvent({ id: "session-0-call" });
  first.sessionID = "session-0";
  assert.equal(recordPreflight(state, first, location, 1_000).recorded, true);

  for (let index = 1; index <= 100; index += 1) {
    const event = preflightEvent({ id: `session-${index}-call` });
    event.sessionID = `session-${index}`;
    assert.equal(recordPreflight(state, event, location, 1_000 + index).recorded, true);
  }
  assert.equal(state.sessions.size, 100);
  assert.equal(
    evaluateDelegation(
      state,
      delegationEvent({ session: "session-0", id: "evicted-child" }),
      location,
      2_000,
    ).decision,
    "DENY",
  );
});

test("isolates concurrent sessions even when tool call IDs collide", () => {
  const state = createGateState();
  const first = preflightEvent({ id: "same-call-id" });
  const second = preflightEvent({
    id: "same-call-id",
    input: { projectSlug, intent, files: ["synthetic.md"] },
  });
  second.sessionID = "second-session";
  assert.equal(recordPreflight(state, first, location, 1_000).recorded, true);
  assert.equal(recordPreflight(state, second, location, 1_000).recorded, true);
  assert.equal(state.sessions.size, 2);
});

test("denies ambiguous target identities without rejecting unrelated tools", () => {
  const state = createGateState();
  for (const [index, input] of [
    {},
    { agent: "" },
    { agent: 3 },
    { agent: "explore", subagent_type: "review" },
    { agent: " explore " },
  ].entries()) {
    assert.equal(
      evaluateDelegation(
        state,
        delegationEvent({ id: `ambiguous-${index}`, input }),
        location,
        10,
      ).decision,
      "DENY",
    );
  }
  assert.equal(
    evaluateDelegation(
      state,
      { tool: "read", sessionID, id: "unrelated", input: {} },
      location,
      10,
    ).decision,
    "ALLOW",
  );
  assert.equal(
    evaluateDelegation(
      state,
      delegationEvent({
        id: "valid-reviewer",
        input: { agent: "reviewer" },
      }),
      location,
      10,
    ).reason,
    "NON_GOVERNED_AGENT",
  );
});

test("does not allow duplicate child call IDs, but distinct calls may reuse grant", () => {
  const state = createGateState();
  const record = recordSuccess(state);
  const input = {
    agent: "explore",
    prompt: promptWithHandoff(handoffForTest(record)),
  };
  const first = delegationEvent({ id: "replayed-child", input });
  assert.equal(evaluateDelegation(state, first, location, 2_000).decision, "ALLOW");
  assert.equal(
    evaluateDelegation(state, first, location, 2_001).reason,
    "DEVLOG_PREFLIGHT_REPLAYED_CALL",
  );
  assert.equal(
    evaluateDelegation(
      state,
      delegationEvent({ id: "new-child", input }),
      location,
      2_001,
    ).decision,
    "ALLOW",
  );
});

test("clears all state on plugin disposal", () => {
  const state = createGateState();
  recordSuccess(state);
  clearGateState(state);
  assert.equal(state.sessions.size, 0);
  assert.equal(state.seenPreflightCalls.size, 0);
});
