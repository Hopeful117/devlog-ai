import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { createModelStub } from "../fixtures/model-stub.mjs";

test("model stub logs bounded request structure, not prompts, and responds deterministically", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "runtime-model-"));
  const evidenceFile = path.join(root, "models.jsonl");
  const stub = await createModelStub({ mode: "static", evidenceFile });
  try {
    const response = await fetch(`${stub.baseURL}/v1/chat/completions`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        model: "gate-probe",
        stream: false,
        messages: [{ role: "user", content: "raw secret prompt must not persist" }],
        tools: [{ function: { name: "execute", parameters: { type: "object", properties: { code: { type: "string" } } } } }],
      }),
    });
    assert.equal(response.status, 200);
    assert.equal((await response.json()).choices[0].message.content, "Synthetic runtime probe complete.");
    const evidence = await readFile(evidenceFile, "utf8");
    assert.match(evidence, /execute/);
    assert.doesNotMatch(evidence, /raw secret prompt must not persist/);
  } finally {
    await stub.close();
    await rm(root, { recursive: true, force: true });
  }
});
