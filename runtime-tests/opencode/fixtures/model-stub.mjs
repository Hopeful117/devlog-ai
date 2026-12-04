import { createHash } from "node:crypto";
import { createServer } from "node:http";
import { mkdir, open } from "node:fs/promises";
import path from "node:path";

function stableJson(value) {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${stableJson(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

function summarizeSchema(schema) {
  const properties = schema?.properties ?? {};
  const propertyNames = Object.keys(properties);
  return {
    type: schema?.type ?? "UNKNOWN",
    propertyCount: propertyNames.length,
    requiredCount: Array.isArray(schema?.required) ? schema.required.length : 0,
    sha256: createHash("sha256").update(stableJson(schema ?? {})).digest("hex"),
  };
}

export function projectModelRequest(body) {
  const tools = Array.isArray(body?.tools) ? body.tools : [];
  return {
    model: body?.model === "gate-probe" ? "gate-probe" : "OTHER",
    stream: body?.stream === true,
    toolsFieldPresent: Array.isArray(body?.tools),
    maxTokens: body?.max_tokens ?? body?.max_completion_tokens ?? null,
    messageCount: Array.isArray(body?.messages) ? body.messages.length : 0,
    messageRoles: Array.isArray(body?.messages)
      ? body.messages.slice(0, 100).map((message) =>
          ["system", "user", "assistant", "tool"].includes(message?.role) ? message.role : "UNKNOWN",
        )
      : [],
    tools: tools.slice(0, 256).map((tool) => {
      const fn = tool?.function ?? tool;
      return {
        name: ["devlog_story_agent", "execute", "task", "code_mode", "subagent"].includes(fn?.name)
          ? fn.name
          : `other:${createHash("sha256").update(String(fn?.name ?? "")).digest("hex").slice(0, 16)}`,
        schema: summarizeSchema(fn?.parameters ?? tool?.inputSchema),
      };
    }),
  };
}

async function appendDurably(filePath, record) {
  await mkdir(path.dirname(filePath), { recursive: true, mode: 0o700 });
  const handle = await open(filePath, "a", 0o600);
  try {
    await handle.write(`${JSON.stringify(record)}\n`);
    await handle.sync();
  } finally {
    await handle.close();
  }
}

function streamResponse(res, mode, toolName, callNumber) {
  res.writeHead(200, {
    "content-type": "text/event-stream",
    "cache-control": "no-cache",
    connection: "keep-alive",
  });
  const id = `chatcmpl-runtime-${callNumber}`;
  const created = Math.floor(Date.now() / 1000);
  const send = (delta, finishReason = null) => {
    res.write(`data: ${JSON.stringify({
      id,
      object: "chat.completion.chunk",
      created,
      model: "gate-probe",
      choices: [{ index: 0, delta, finish_reason: finishReason }],
    })}\n\n`);
  };
  send({ role: "assistant" });
  if (mode === "tool-call" && callNumber === 1) {
    send({
      tool_calls: [{
        index: 0,
        id: "call-runtime-fixture-1",
        type: "function",
        function: {
          name: toolName,
          arguments: JSON.stringify({
            projectSlug: "runtime-test",
            intent: "Synthetic local MCP dispatch test",
            idempotencyKey: "runtime-test-call-1",
          }),
        },
      }],
    }, "tool_calls");
  } else if (mode === "subagent-call" && callNumber === 1) {
    send({
      tool_calls: [{
        index: 0,
        id: "call-runtime-subagent-1",
        type: "function",
        function: {
          name: "task",
          arguments: JSON.stringify({
            description: "Synthetic runtime delegation attempt",
            prompt: "Synthetic fixture request only",
            subagent_type: "explore",
          }),
        },
      }],
    }, "tool_calls");
  } else {
    send({ content: "Synthetic runtime probe complete." }, "stop");
  }
  res.end("data: [DONE]\n\n");
}

export async function createModelStub({
  mode = "static",
  evidenceFile,
  toolName = "devlog_story_agent",
} = {}) {
  if (!["static", "tool-call", "subagent-call"].includes(mode)) {
    throw new TypeError("model stub mode must be static, tool-call or subagent-call");
  }
  if (typeof evidenceFile !== "string" || !path.isAbsolute(evidenceFile)) {
    throw new TypeError("evidenceFile must be an absolute path");
  }
  let requestNumber = 0;
  const server = createServer(async (req, res) => {
    try {
      if (req.method === "GET" && req.url === "/v1/models") {
        res.writeHead(200, { "content-type": "application/json" });
        res.end(JSON.stringify({
          data: [{ id: "gate-probe", object: "model" }],
        }));
        return;
      }
      if (req.method !== "POST" || req.url !== "/v1/chat/completions") {
        res.writeHead(404).end();
        return;
      }
      let raw = "";
      for await (const chunk of req) {
        raw += chunk;
        if (raw.length > 2_000_000) throw new Error("request size limit exceeded");
      }
      const body = JSON.parse(raw);
      const metadata = projectModelRequest(body);
      requestNumber += 1;
      await appendDurably(evidenceFile, {
        kind: "model_request",
        timestamp: new Date().toISOString(),
        requestNumber,
        ...metadata,
      });

      const expectedTool = mode === "subagent-call" ? "task" : toolName;
      const foundTool = metadata.tools.find((tool) => tool.name === expectedTool);
      if (mode !== "static" && requestNumber === 1 && !foundTool) {
        res.writeHead(409, { "content-type": "application/json" });
        res.end(JSON.stringify({ error: { message: "expected synthetic tool not exposed" } }));
        return;
      }
      if (body.stream === true) {
        streamResponse(res, mode, toolName, requestNumber);
        return;
      }
      const toolCalls = mode === "tool-call" && requestNumber === 1
        ? [{
            id: "call-runtime-fixture-1",
            type: "function",
            function: {
              name: toolName,
              arguments: JSON.stringify({
                projectSlug: "runtime-test",
                intent: "Synthetic local MCP dispatch test",
                idempotencyKey: "runtime-test-call-1",
              }),
            },
          }]
        : undefined;
      const subagentCalls = mode === "subagent-call" && requestNumber === 1
        ? [{
            id: "call-runtime-subagent-1",
            type: "function",
            function: {
              name: "task",
              arguments: JSON.stringify({
                description: "Synthetic runtime delegation attempt",
                prompt: "Synthetic fixture request only",
                subagent_type: "explore",
              }),
            },
          }]
        : undefined;
      res.writeHead(200, { "content-type": "application/json" });
      res.end(JSON.stringify({
        id: `chatcmpl-runtime-${requestNumber}`,
        object: "chat.completion",
        model: "gate-probe",
        choices: [{
          index: 0,
          message: toolCalls || subagentCalls
            ? { role: "assistant", tool_calls: toolCalls ?? subagentCalls }
            : { role: "assistant", content: "Synthetic runtime probe complete." },
          finish_reason: toolCalls || subagentCalls ? "tool_calls" : "stop",
        }],
      }));
    } catch {
      if (!res.headersSent) res.writeHead(400, { "content-type": "application/json" });
      res.end(JSON.stringify({ error: { message: "invalid synthetic request" } }));
    }
  });
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  const address = server.address();
  return {
    baseURL: `http://127.0.0.1:${address.port}`,
    requestCount: () => requestNumber,
    async close() {
      server.closeAllConnections();
      await new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
    },
  };
}
