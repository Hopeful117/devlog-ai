import { appendFile, mkdir } from "node:fs/promises";
import path from "node:path";

const logPath = process.env.DEVLOG_RUNTIME_FIXTURE_LOG;
const allowCall = process.env.DEVLOG_RUNTIME_ALLOW_CALL === "true";
const fixtureCase = ["static", "no-call", "synthetic-success", "no-handoff"].includes(
  process.env.DEVLOG_RUNTIME_FIXTURE_CASE,
)
  ? process.env.DEVLOG_RUNTIME_FIXTURE_CASE
  : "unknown";

if (!logPath || !path.isAbsolute(logPath)) {
  process.exitCode = 2;
  throw new Error("DEVLOG_RUNTIME_FIXTURE_LOG must be an absolute path");
}

async function record(kind, fields = {}) {
  await mkdir(path.dirname(logPath), { recursive: true, mode: 0o700 });
  await appendFile(logPath, `${JSON.stringify({
    kind,
    fixtureCase: fixtureCase.slice(0, 64),
    timestamp: new Date().toISOString(),
    ...fields,
  })}\n`, { mode: 0o600 });
}

function send(message) {
  process.stdout.write(`${JSON.stringify(message)}\n`);
}

let buffer = "";
for await (const chunk of process.stdin) {
  buffer += chunk;
  if (buffer.length > 1_000_000) {
    await record("protocol_error", { reasonCode: "INPUT_BUFFER_LIMIT" });
    process.exitCode = 3;
    break;
  }
  let newline;
  while ((newline = buffer.indexOf("\n")) >= 0) {
    const line = buffer.slice(0, newline);
    buffer = buffer.slice(newline + 1);
    if (!line.trim()) continue;
    let message;
    try {
      message = JSON.parse(line);
    } catch {
      await record("protocol_error", { reasonCode: "INVALID_JSON" });
      continue;
    }
    if (message.method === "notifications/initialized") {
      await record("initialized");
      continue;
    }
    if (message.id === undefined) continue;

    if (message.method === "initialize") {
      await record("initialize");
      send({
        jsonrpc: "2.0",
        id: message.id,
        result: {
          protocolVersion: "2024-11-05",
          capabilities: { tools: {} },
          serverInfo: { name: "devlog-runtime-synthetic", version: "1.0.0" },
        },
      });
    } else if (message.method === "tools/list") {
      await record("tools_list");
      send({
        jsonrpc: "2.0",
        id: message.id,
        result: {
          tools: [{
            name: "devlog_story_agent",
            description: "Synthetic runtime fixture tool; local test data only.",
            inputSchema: {
              type: "object",
              properties: {
                projectSlug: { type: "string" },
                intent: { type: "string" },
                idempotencyKey: { type: "string" },
              },
              required: ["projectSlug", "intent", "idempotencyKey"],
              additionalProperties: false,
            },
          }],
        },
      });
    } else if (message.method === "tools/call") {
      const requestedName = message.params?.name;
      const name = ["devlog_story_agent", "execute", "task", "code_mode", "subagent"].includes(requestedName)
        ? requestedName
        : "OTHER";
      await record("tools_call", { name, allowed: allowCall });
      if (!allowCall || name !== "devlog_story_agent") {
        send({
          jsonrpc: "2.0",
          id: message.id,
          error: { code: -32001, message: "Synthetic tool call not allowed in this scenario" },
        });
      } else {
        send({
          jsonrpc: "2.0",
          id: message.id,
          result: {
            content: [{
              type: "text",
              text: JSON.stringify({
                status: "COMPLETED",
                aiTaskId: "123e4567-e89b-42d3-a456-426614174000",
                snapshotId: "123e4567-e89b-42d3-a456-426614174000",
                result: { scope: { projectSlug: "runtime-test" } },
              }),
            }],
            isError: false,
          },
        });
      }
    } else {
      await record("unexpected_method", { reasonCode: "METHOD_NOT_SUPPORTED" });
      send({
        jsonrpc: "2.0",
        id: message.id,
        error: { code: -32601, message: "Method not found" },
      });
    }
  }
}
