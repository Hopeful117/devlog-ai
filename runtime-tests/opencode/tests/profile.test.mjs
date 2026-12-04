import assert from "node:assert/strict";
import { access, mkdir, mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import {
  createAllowedRuntimeEnvironment,
  createRunProfile,
  removeOwnedProfile,
  verifyConfigurationHash,
  verifyRuntimeVersion,
} from "../runner/profile.mjs";

test("creates isolated profile/config and removes only marked profile", async () => {
  const parent = await mkdtemp(path.join(os.tmpdir(), "runtime-profile-"));
  const checkout = path.join(parent, "checkout");
  const artifacts = path.join(parent, "artifacts");
  await mkdir(checkout);
  const run = await createRunProfile({
    artifactRoot: artifacts,
    checkoutRoot: checkout,
    runtimeExecutable: "/usr/bin/opencode",
    expectedVersion: "1.0.0",
    scenarioId: "opencode.runtime-smoke",
    fullCodemode: false,
    baseURL: "http://127.0.0.1:3456",
    mcpFixturePath: "/repo/mcp-fixture.mjs",
    runId: "test-run",
  });
  try {
    const config = await readFile(run.configPath, "utf8");
    assert.match(config, /"full_codemode": false/);
    const integrity = await verifyConfigurationHash(run.configPath, run.configHash);
    assert.equal(integrity.outcome, "VERIFIED_UNCHANGED");
    const env = createAllowedRuntimeEnvironment({
      xdg: run.xdg,
      fixtureLogPath: path.join(run.evidenceRoot, "fixture.jsonl"),
    });
    assert.equal("HOME" in env, true);
    assert.equal("PATH" in env, true);
    assert.equal("AWS_ACCESS_KEY_ID" in env, false);
    await removeOwnedProfile({ ...run, artifactRoot: artifacts });
    assert.equal(await access(run.profileRoot).then(() => true, () => false), false);
    assert.equal(await access(run.evidenceRoot).then(() => true, () => false), true);
  } finally {
    await rm(parent, { recursive: true, force: true });
  }
});

test("rejects artifact roots within or above checkout", async () => {
  const parent = await mkdtemp(path.join(os.tmpdir(), "runtime-root-"));
  const checkout = path.join(parent, "checkout");
  await mkdir(checkout);
  const options = {
    checkoutRoot: checkout,
    runtimeExecutable: "/bin/true",
    expectedVersion: "true",
    scenarioId: "x",
    fullCodemode: false,
    baseURL: "http://127.0.0.1:3456",
    mcpFixturePath: "/tmp/mcp.mjs",
  };
  try {
    await assert.rejects(createRunProfile({ ...options, artifactRoot: path.join(checkout, "artifacts") }));
    await assert.rejects(createRunProfile({ ...options, artifactRoot: parent }));
  } finally {
    await rm(parent, { recursive: true, force: true });
  }
});

test("runtime version verification checks path, expected version, mismatch and timeout", async () => {
  const matching = await verifyRuntimeVersion("/bin/true", "1.2.3", {
    spawnSyncImpl: () => ({ status: 0, stdout: "opencode 1.2.3", stderr: "" }),
  });
  assert.equal(matching.ok, true);
  const mismatch = await verifyRuntimeVersion("/bin/true", "9.9", {
    spawnSyncImpl: () => ({ status: 0, stdout: "opencode 1.2.3", stderr: "" }),
  });
  assert.equal(mismatch.reasonCode, "VERSION_MISMATCH");
  const partialVersion = await verifyRuntimeVersion("/bin/true", "1.2", {
    spawnSyncImpl: () => ({ status: 0, stdout: "opencode 1.2.3", stderr: "" }),
  });
  assert.equal(partialVersion.reasonCode, "VERSION_MISMATCH");
  const timeout = await verifyRuntimeVersion("/bin/true", "1.2.3", {
    spawnSyncImpl: () => ({ status: null, error: { code: "ETIMEDOUT" } }),
  });
  assert.equal(timeout.reasonCode, "VERSION_CHECK_TIMEOUT");
  assert.equal((await verifyRuntimeVersion("opencode", "1")).reasonCode, "ABSOLUTE_EXECUTABLE_REQUIRED");
});
