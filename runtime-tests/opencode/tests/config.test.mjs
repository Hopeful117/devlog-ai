import assert from "node:assert/strict";
import test from "node:test";
import { buildOpenCodeConfig, serializeOpenCodeConfig } from "../runner/config.mjs";

function config(fullCodemode) {
  return buildOpenCodeConfig({
    fullCodemode,
    baseURL: "http://127.0.0.1:4444",
    mcpFixturePath: "/tmp/run/mcp.mjs",
    fixtureLogPath: "/tmp/run/mcp.jsonl",
    pluginCandidates: [{ path: "/tmp/run/gate.js", sha256: "a".repeat(64) }],
  });
}

test("configuration explicitly captures flag, model limits, capabilities, permissions and MCP", () => {
  const value = config(false);
  assert.equal(value.experimental.full_codemode, false);
  assert.equal(value.providers.synthetic.models["gate-probe"].limit.context, 32768);
  assert.deepEqual(value.providers.synthetic.models["gate-probe"].capabilities, { tools: true });
  assert.equal(value.permission.bash, "deny");
  assert.equal(value.mcp.servers.devlog.command.at(-1), "/tmp/run/mcp.mjs");
  assert.equal(value.__harness.pluginCandidates[0].sha256, "a".repeat(64));
});

test("paired exposure configs differ only in full_codemode", () => {
  const left = JSON.parse(serializeOpenCodeConfig(config(false)).json);
  const right = JSON.parse(serializeOpenCodeConfig(config(true)).json);
  left.experimental.full_codemode = right.experimental.full_codemode;
  assert.deepEqual(left, right);
});

test("rejects implicit flag, non-loopback endpoint and relative fixture path", () => {
  assert.throws(() => buildOpenCodeConfig({ baseURL: "http://127.0.0.1:4", mcpFixturePath: "/a", fixtureLogPath: "/b" }));
  assert.throws(() => buildOpenCodeConfig({ fullCodemode: true, baseURL: "https://example.com", mcpFixturePath: "/a", fixtureLogPath: "/b" }));
  assert.throws(() => buildOpenCodeConfig({ fullCodemode: false, baseURL: "http://127.0.0.1:4", mcpFixturePath: "relative", fixtureLogPath: "/b" }));
});
