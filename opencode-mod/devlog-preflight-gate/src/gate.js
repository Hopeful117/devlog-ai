export const PREFLIGHT_TOOLS = new Set([
  "devlog_devlog_story_agent",
  "devlog_story_agent",
]);

export const DELEGATION_TOOLS = new Set(["task", "subagent"]);
export const HANDOFF_TTL_MS = 5 * 60 * 1000;
export const MAX_SESSIONS = 100;
export const MAX_REPLAY_IDS = 256;

const UUID =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const HANDOFF_PATTERN =
  /DEVLOG_PREFLIGHT_V1\s*```json\s*([\s\S]*?)\s*```/g;

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function nonEmptyString(value) {
  return typeof value === "string" && value.trim().length > 0;
}

function cleanString(value) {
  return typeof value === "string" ? value : "";
}

function scopeKey(location = {}) {
  return [
    cleanString(location.project?.id),
    cleanString(location.directory),
    cleanString(location.workspaceID),
  ].join("\u0000");
}

function stateKey(sessionID, location) {
  return `${scopeKey(location)}\u0000${sessionID}`;
}

export function createGateState() {
  return {
    sessions: new Map(),
    seenPreflightCalls: new Set(),
    preflightFingerprints: new Map(),
  };
}

function sessionState(state, key, now, create = false) {
  let entry = state.sessions.get(key);
  if (!entry && create) {
    entry = {
      preflight: undefined,
      seenDelegationCalls: new Set(),
    };
    state.sessions.set(key, entry);
  }
  if (entry?.preflight && now - entry.preflight.issuedAt >= HANDOFF_TTL_MS) {
    entry.preflight = undefined;
  }
  while (state.sessions.size > MAX_SESSIONS) {
    state.sessions.delete(state.sessions.keys().next().value);
  }
  return entry;
}

function parseJson(value) {
  if (typeof value !== "string") return undefined;
  try {
    const parsed = JSON.parse(value);
    return isRecord(parsed) ? parsed : undefined;
  } catch {
    return undefined;
  }
}

function outputCandidates(result) {
  if (!isRecord(result)) return [];
  const candidates = [];
  const output = result.output;
  if (isRecord(output)) candidates.push(output);
  if (typeof output === "string") {
    const parsed = parseJson(output);
    if (parsed) candidates.push(parsed);
  }
  if (typeof result.content === "string") {
    const parsed = parseJson(result.content);
    if (parsed) candidates.push(parsed);
  }
  if (Array.isArray(result.content)) {
    for (const item of result.content) {
      if (item?.type !== "text") continue;
      const parsed = parseJson(item.text);
      if (parsed) candidates.push(parsed);
    }
  }
  const unique = new Map();
  for (const candidate of candidates) {
    unique.set(JSON.stringify(candidate), candidate);
  }
  return [...unique.values()];
}

function taskIdentity(payload) {
  const aiTaskId = payload.aiTaskId;
  const snapshotId = payload.snapshotId;
  if (
    (aiTaskId !== undefined && !UUID.test(cleanString(aiTaskId))) ||
    (snapshotId !== undefined && !UUID.test(cleanString(snapshotId))) ||
    (aiTaskId !== undefined &&
      snapshotId !== undefined &&
      aiTaskId !== snapshotId)
  ) {
    return undefined;
  }
  return { aiTaskId, snapshotId };
}

function validDiagnostics(payload) {
  return (
    isRecord(payload.diagnostics) &&
    payload.diagnostics.status === payload.status
  );
}

function analyzePayload(payload, requestInput) {
  if (!isRecord(payload) || !validDiagnostics(payload)) return undefined;
  const identity = taskIdentity(payload);
  if (!identity) return undefined;

  const requestedProject = requestInput?.projectSlug;
  const requestedIntent = requestInput?.intent;
  if (!nonEmptyString(requestedProject) || !nonEmptyString(requestedIntent)) {
    return undefined;
  }

  if (payload.status === "COMPLETED") {
    const result = payload.result;
    if (
      (!identity.aiTaskId && !identity.snapshotId) ||
      !isRecord(result) ||
      !isRecord(result.analysis) ||
      !isRecord(result.scope) ||
      result.scope.projectSlug !== requestedProject ||
      !nonEmptyString(result.contextDigest) ||
      !nonEmptyString(result.projectionDigest) ||
      !isRecord(result.freshness) ||
      !nonEmptyString(result.freshness.status) ||
      !nonEmptyString(result.freshness.state) ||
      !isRecord(result.accounting) ||
      typeof result.accounting.truncated !== "boolean" ||
      !Array.isArray(result.freshness.warnings) ||
      !result.freshness.warnings.every((warning) =>
        nonEmptyString(warning),
      )
    ) {
      return undefined;
    }
    return {
      status: "COMPLETED",
      projectSlug: requestedProject,
      intent: cleanString(requestedIntent),
      ...identity,
      contextDigest: result.contextDigest,
      projectionDigest: result.projectionDigest,
      freshness: result.freshness,
      accounting: result.accounting,
      diagnostics: payload.diagnostics,
    };
  }

  if (payload.status !== "FAILED" && payload.status !== "NOT_ESTABLISHED") {
    return undefined;
  }

  const result = isRecord(payload.result) ? payload.result : {};
  if (
    result.scope !== undefined &&
    (!isRecord(result.scope) ||
      result.scope.projectSlug !== requestedProject)
  ) {
    return undefined;
  }
  const failureCode =
    cleanString(payload.diagnostics.failureCode) ||
    cleanString(payload.diagnostics.code);
  if (!failureCode) return undefined;

  return {
    status: payload.status,
    projectSlug: requestedProject,
    intent: cleanString(requestedIntent),
    ...identity,
    failureCode,
    lastKnownStatus: cleanString(payload.diagnostics.lastKnownStatus),
    diagnostics: payload.diagnostics,
  };
}

function extractPayload(event) {
  if (
    event?.status !== "completed" ||
    event.result?.isError === true ||
    event.result?.output?.isError === true
  ) {
    return undefined;
  }
  const candidates = outputCandidates(event.result);
  if (candidates.length !== 1) return undefined;
  if (candidates[0].isError === true) return undefined;
  return candidates[0];
}

export function recordPreflight(state, event, location, now = Date.now()) {
  if (
    !PREFLIGHT_TOOLS.has(cleanString(event?.tool)) ||
    typeof event?.sessionID !== "string" ||
    !event.sessionID
  ) {
    return { recorded: false, reason: "NOT_PREFLIGHT" };
  }

  const callID = cleanString(event.id);
  const key = stateKey(event.sessionID, location);
  const replayKey = `${key}\u0000${callID}`;
  if (!callID || state.seenPreflightCalls.has(replayKey)) {
    return { recorded: false, reason: "DUPLICATE_OR_MISSING_CALL_ID" };
  }
  const payload = extractPayload(event);
  const outcome = payload && analyzePayload(payload, event.input);
  if (!outcome) return { recorded: false, reason: "INVALID_PREFLIGHT_RESULT" };

  state.seenPreflightCalls.add(replayKey);
  while (state.seenPreflightCalls.size > MAX_REPLAY_IDS) {
    state.seenPreflightCalls.delete(state.seenPreflightCalls.values().next().value);
  }

  const fingerprint = stableJson({
    status: outcome.status,
    projectSlug: outcome.projectSlug,
    intent: outcome.intent,
    aiTaskId: outcome.aiTaskId,
    snapshotId: outcome.snapshotId,
    contextDigest: outcome.contextDigest,
    projectionDigest: outcome.projectionDigest,
    failureCode: outcome.failureCode,
  });
  const fingerprintKey = `${key}\u0000${fingerprint}`;
  const previouslyObserved = state.preflightFingerprints.has(fingerprintKey);
  if (!previouslyObserved) {
    state.preflightFingerprints.set(fingerprintKey, now);
    while (state.preflightFingerprints.size > MAX_REPLAY_IDS) {
      state.preflightFingerprints.delete(
        state.preflightFingerprints.keys().next().value,
      );
    }
  }
  const entry = sessionState(state, key, now, !previouslyObserved);
  if (!entry) {
    return { recorded: true, status: outcome.status, refreshed: false };
  }
  const previous = entry.preflight;
  const sameExecution = previouslyObserved || (
    previous?.aiTaskId === outcome.aiTaskId &&
    previous?.snapshotId === outcome.snapshotId &&
    previous?.status === outcome.status &&
    previous?.projectSlug === outcome.projectSlug
  );

  if (!sameExecution) {
    entry.preflight = {
      ...outcome,
      tool: cleanString(event.tool),
      issuedAt: now,
      locationKey: scopeKey(location),
      sessionID: event.sessionID,
      callID,
    };
  }

  return {
    recorded: true,
    status: outcome.status,
    refreshed: !sameExecution,
  };
}

function inputArgs(event) {
  return isRecord(event?.input) ? event.input : undefined;
}

export function normalizeDelegation(event) {
  const tool = cleanString(event?.tool);
  if (!DELEGATION_TOOLS.has(tool)) return { kind: "NOT_DELEGATION" };
  const args = inputArgs(event);
  if (!args) {
    return { kind: "AMBIGUOUS", reason: "INVALID_INPUT" };
  }

  const aliases = ["agent", "subagent_type", "subagentType"];
  const present = aliases.filter((key) =>
    Object.prototype.hasOwnProperty.call(args, key),
  );
  if (present.length === 0) {
    return { kind: "AMBIGUOUS", reason: "MISSING_TARGET" };
  }
  if (present.some((key) => !nonEmptyString(args[key]))) {
    return { kind: "AMBIGUOUS", reason: "INVALID_TARGET" };
  }

  const targets = new Set(present.map((key) => args[key]));
  if (targets.size !== 1) {
    return { kind: "AMBIGUOUS", reason: "CONFLICTING_TARGETS" };
  }

  const target = [...targets][0];
  if (target !== target.trim()) {
    return { kind: "AMBIGUOUS", reason: "INVALID_TARGET" };
  }
  if (target !== "explore") {
    return { kind: "NON_GOVERNED", target };
  }
  return {
    kind: "GOVERNED",
    target,
    caller: cleanString(event.agent),
  };
}

function extractHandoff(prompt) {
  if (typeof prompt !== "string") return undefined;
  const matches = [...prompt.matchAll(HANDOFF_PATTERN)];
  if (matches.length !== 1) return undefined;
  const handoff = parseJson(matches[0][1]);
  if (!handoff || handoff.schemaVersion !== 1) return undefined;
  const allowedKeys = new Set([
    "schemaVersion",
    "tool",
    "projectSlug",
    "intent",
    "status",
    "aiTaskId",
    "snapshotId",
    "contextState",
    "contextDigest",
    "projectionDigest",
    "freshness",
    "accounting",
    "trustTierSummary",
    "limitations",
  ]);
  if (Object.keys(handoff).some((key) => !allowedKeys.has(key))) {
    return undefined;
  }
  return handoff;
}

function stableJson(value) {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(",")}]`;
  if (isRecord(value)) {
    return `{${Object.keys(value)
      .sort()
      .map((key) => `${JSON.stringify(key)}:${stableJson(value[key])}`)
      .join(",")}}`;
  }
  return JSON.stringify(value);
}

function sameJson(left, right) {
  return stableJson(left) === stableJson(right);
}

function matchesSuccessfulHandoff(record, handoff) {
  return (
    handoff.status === "COMPLETED" &&
    handoff.contextState === "AVAILABLE" &&
    handoff.projectSlug === record.projectSlug &&
    handoff.intent === record.intent &&
    handoff.tool === record.tool &&
    handoff.aiTaskId === record.aiTaskId &&
    handoff.snapshotId === record.snapshotId &&
    handoff.contextDigest === record.contextDigest &&
    handoff.projectionDigest === record.projectionDigest &&
    sameJson(handoff.freshness, record.freshness) &&
    sameJson(handoff.accounting, record.accounting) &&
    sameJson(handoff.trustTierSummary, ["NOT_EXPOSED_BY_TOOL"]) &&
    Array.isArray(handoff.limitations) &&
    handoff.limitations.every(nonEmptyString)
  );
}

function matchesFailureHandoff(record, handoff) {
  return (
    (record.status === "FAILED" || record.status === "NOT_ESTABLISHED") &&
    handoff.status === "FAILED_NON_BLOCKING" &&
    handoff.contextState === "UNAVAILABLE_UNVALIDATED" &&
    handoff.projectSlug === record.projectSlug &&
    handoff.intent === record.intent &&
    handoff.tool === record.tool &&
    handoff.aiTaskId === record.aiTaskId &&
    handoff.snapshotId === record.snapshotId &&
    (record.aiTaskId === undefined || handoff.aiTaskId === record.aiTaskId) &&
    (record.snapshotId === undefined ||
      handoff.snapshotId === record.snapshotId) &&
    Array.isArray(handoff.trustTierSummary) &&
    handoff.trustTierSummary.includes("UNAVAILABLE_UNVALIDATED") &&
    Array.isArray(handoff.limitations) &&
    handoff.limitations.length > 0 &&
    handoff.limitations.every(nonEmptyString) &&
    handoff.limitations.includes(record.failureCode) &&
    handoff.contextDigest === undefined &&
    handoff.projectionDigest === undefined &&
    handoff.freshness === undefined &&
    handoff.accounting === undefined
  );
}

export function evaluateDelegation(
  state,
  event,
  location,
  now = Date.now(),
) {
  const normalized = normalizeDelegation(event);
  if (normalized.kind === "NOT_DELEGATION") {
    return { decision: "ALLOW", reason: "NOT_DELEGATION" };
  }
  if (normalized.kind === "NON_GOVERNED") {
    return {
      decision: "ALLOW",
      reason: "NON_GOVERNED_AGENT",
      target: normalized.target,
    };
  }
  if (normalized.kind === "AMBIGUOUS") {
    return {
      decision: "DENY",
      reason: "DEVLOG_PREFLIGHT_REQUIRED",
      detail: normalized.reason,
    };
  }

  const sessionID = cleanString(event.sessionID);
  const callID = cleanString(event.id);
  if (!sessionID || !callID) {
    return {
      decision: "DENY",
      reason: "DEVLOG_PREFLIGHT_REQUIRED",
      detail: "MISSING_SESSION_OR_CALL_ID",
    };
  }
  const key = stateKey(sessionID, location);
  const entry = sessionState(state, key, now);
  const record = entry?.preflight;
  if (
    !record ||
    record.locationKey !== scopeKey(location) ||
    record.sessionID !== sessionID ||
    now - record.issuedAt >= HANDOFF_TTL_MS
  ) {
    return {
      decision: "DENY",
      reason: "DEVLOG_PREFLIGHT_REQUIRED",
      detail: "MISSING_OR_EXPIRED_PREFLIGHT",
    };
  }
  if (entry.seenDelegationCalls.has(callID)) {
    return {
      decision: "DENY",
      reason: "DEVLOG_PREFLIGHT_REPLAYED_CALL",
    };
  }

  const args = inputArgs(event);
  const prompt =
    (typeof args.prompt === "string" && args.prompt) ||
    (typeof args.instructions === "string" && args.instructions);
  const handoff = extractHandoff(prompt);
  if (!handoff) {
    return {
      decision: "DENY",
      reason: "DEVLOG_PREFLIGHT_REQUIRED",
      detail: "MISSING_OR_MALFORMED_HANDOFF",
    };
  }

  const matches =
    record.status === "COMPLETED"
      ? matchesSuccessfulHandoff(record, handoff)
      : matchesFailureHandoff(record, handoff);
  if (!matches) {
    return {
      decision: "DENY",
      reason: "DEVLOG_PREFLIGHT_REQUIRED",
      detail: "HANDOFF_DOES_NOT_MATCH_PREFLIGHT",
    };
  }

  entry.seenDelegationCalls.add(callID);
  while (entry.seenDelegationCalls.size > MAX_REPLAY_IDS) {
    entry.seenDelegationCalls.delete(
      entry.seenDelegationCalls.values().next().value,
    );
  }
  return {
    decision: "ALLOW",
    reason:
      record.status === "COMPLETED"
        ? "DEVLOG_EXPLORE_ALLOWED"
        : "DEVLOG_EXPLORE_ALLOWED_WITH_UNAVAILABLE_CONTEXT",
    status: record.status,
  };
}

export function clearGateState(state) {
  state.sessions.clear();
  state.seenPreflightCalls.clear();
  state.preflightFingerprints.clear();
}

export function handoffForTest(record, overrides = {}) {
  if (record.status === "COMPLETED") {
    return {
      schemaVersion: 1,
      tool: record.tool,
      projectSlug: record.projectSlug,
      intent: record.intent,
      status: "COMPLETED",
      aiTaskId: record.aiTaskId,
      snapshotId: record.snapshotId,
      contextState: "AVAILABLE",
      contextDigest: record.contextDigest,
      projectionDigest: record.projectionDigest,
      freshness: record.freshness,
      accounting: record.accounting,
      trustTierSummary: ["NOT_EXPOSED_BY_TOOL"],
      limitations: [],
      ...overrides,
    };
  }
  return {
    schemaVersion: 1,
    tool: record.tool,
    projectSlug: record.projectSlug,
    intent: record.intent,
    status: "FAILED_NON_BLOCKING",
    aiTaskId: record.aiTaskId,
    snapshotId: record.snapshotId,
    contextState: "UNAVAILABLE_UNVALIDATED",
    trustTierSummary: ["UNAVAILABLE_UNVALIDATED"],
    limitations: [record.failureCode],
    ...overrides,
  };
}

export function promptWithHandoff(handoff) {
  return `Investigation instructions.\n\nDEVLOG_PREFLIGHT_V1\n\`\`\`json\n${JSON.stringify(handoff)}\n\`\`\``;
}
