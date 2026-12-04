import { createHash } from "node:crypto";
import {
  clearGateState,
  createGateState,
  evaluateDelegation,
  PREFLIGHT_TOOLS,
  recordPreflight,
} from "./gate.js";

function pseudonym(value) {
  if (typeof value !== "string" || !value) return undefined;
  return createHash("sha256").update(value).digest("hex").slice(0, 16);
}

function sameLocation(session, location) {
  const sessionWorkspaceID = session?.location?.workspaceID;
  const currentWorkspaceID = location?.workspaceID;
  return (
    session?.projectID === location?.project?.id &&
    session?.location?.directory === location?.directory &&
    (sessionWorkspaceID === undefined ||
      typeof sessionWorkspaceID === "string") &&
    (currentWorkspaceID === undefined ||
      typeof currentWorkspaceID === "string") &&
    sessionWorkspaceID === currentWorkspaceID
  );
}

function safeLog(ctx, level, message, event, extra = {}) {
  if (!ctx?.app?.log) return;
  void ctx.app
    .log({
      body: {
        service: "devlog-preflight-gate",
        level,
        message,
        extra: {
          session: pseudonym(event?.sessionID),
          call: pseudonym(event?.id),
          ...extra,
        },
      },
    })
    .catch(() => {});
}

async function sessionIsLocal(ctx, event) {
  if (typeof event?.sessionID !== "string" || !event.sessionID) return false;
  try {
    const session = await ctx.session.get({ sessionID: event.sessionID });
    return sameLocation(session, ctx.location);
  } catch {
    return false;
  }
}

export function createPlugin(definePlugin) {
  return definePlugin({
    id: "devlog-preflight-gate",
    async setup(ctx) {
      const state = createGateState();
      const registrations = [];
      try {
        registrations.push(
          await ctx.tool.hook("execute.after", async (event) => {
            if (!PREFLIGHT_TOOLS.has(event.tool)) return;
            if (!(await sessionIsLocal(ctx, event))) {
              safeLog(ctx, "warn", "DEVLOG_PREFLIGHT_SCOPE_UNKNOWN", event);
              return;
            }
            const result = recordPreflight(state, event, ctx.location);
            safeLog(
              ctx,
              result.recorded ? "info" : "warn",
              result.recorded
                ? `DEVLOG_PREFLIGHT_${result.status}`
                : "DEVLOG_PREFLIGHT_RESULT_REJECTED",
              event,
              { reason: result.reason, refreshed: result.refreshed },
            );
          }),
        );

        registrations.push(
          await ctx.tool.hook("execute.before", async (event) => {
            const decision = evaluateDelegation(state, event, ctx.location);
            if (decision.decision === "ALLOW") {
              if (
                decision.reason !== "NOT_DELEGATION" &&
                decision.reason !== "NON_GOVERNED_AGENT" &&
                !(await sessionIsLocal(ctx, event))
              ) {
                safeLog(ctx, "warn", "DEVLOG_PREFLIGHT_SCOPE_UNKNOWN", event);
                throw new Error(
                  "DEVLOG_PREFLIGHT_REQUIRED: session/project scope is unknown",
                );
              }
              if (
                decision.reason === "DEVLOG_EXPLORE_ALLOWED" ||
                decision.reason ===
                  "DEVLOG_EXPLORE_ALLOWED_WITH_UNAVAILABLE_CONTEXT"
              ) {
                safeLog(ctx, "info", decision.reason, event, {
                  preflightStatus: decision.status,
                });
              }
              return;
            }
            safeLog(ctx, "warn", decision.reason, event, {
              detail: decision.detail,
            });
            throw new Error(
              `${decision.reason}: complete the DevLog preflight and pass a ` +
                "matching DEVLOG_PREFLIGHT_V1 handoff before delegating to explore",
            );
          }),
        );
      } catch (error) {
        clearGateState(state);
        await Promise.allSettled(
          registrations.map((registration) => registration.dispose()),
        );
        throw error;
      }

      return async () => {
        clearGateState(state);
        await Promise.all(
          registrations.map((registration) => registration.dispose()),
        );
      };
    },
  });
}

export const __testing = {
  sameLocation,
  sessionIsLocal,
  safeLog,
};
