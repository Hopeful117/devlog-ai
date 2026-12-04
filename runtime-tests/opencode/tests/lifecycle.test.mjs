import assert from "node:assert/strict";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { processStartIdentity, isSameProcess, runOwnedProcess } from "../runner/lifecycle.mjs";
import { buildBubblewrapArgs } from "../runner/isolation-linux.mjs";

test("Linux process identity is checked against process start time", async () => {
  const identity = await processStartIdentity(process.pid, "linux");
  assert.ok(identity);
  assert.equal(await isSameProcess(process.pid, identity, "linux"), true);
  assert.equal(await isSameProcess(process.pid, "not-the-same-process", "linux"), false);
});

test("bubblewrap configuration is canonical, network-isolated and rejects traversal", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "runtime-bwrap-"));
  const runRoot = path.join(root, "run");
  const profileRoot = path.join(runRoot, "profile");
  const projectRoot = path.join(profileRoot, "project");
  const evidenceRoot = path.join(runRoot, "evidence");
  const namespaceMarkerPath = path.join(evidenceRoot, "namespace.json");
  const workerPath = fileURLToPath(new URL("../runner/pidns-init.mjs", import.meta.url));
  const targetPath = fileURLToPath(new URL("../fixtures/qualification-worker.mjs", import.meta.url));
  const trustedInputPath = fileURLToPath(new URL("../runner/lifecycle.mjs", import.meta.url));
  const untrustedWorkerPath = path.join(root, "untrusted-worker.mjs");
  const nodePath = process.execPath;
  await mkdir(projectRoot, { recursive: true });
  await mkdir(evidenceRoot, { recursive: true });
  await writeFile(untrustedWorkerPath, "");
  try {
    const args = buildBubblewrapArgs({
      runRoot,
      profileRoot,
      projectRoot,
      workerPath,
      targetPath,
      targetArgs: ["probe"],
      namespaceMarkerPath,
      runtimeExecutable: "/usr/bin/true",
      readOnlyPaths: [trustedInputPath],
    });
    assert.ok(args.includes("--unshare-net"));
    assert.ok(args.includes("--die-with-parent"));
    assert.ok(args.includes("--tmpfs"));
    const roBindPairs = [];
    for (let index = 0; index < args.length; index += 1) {
      if (args[index] === "--ro-bind") roBindPairs.push(args.slice(index + 1, index + 3));
    }
    assert.deepEqual(roBindPairs, [
      [nodePath, nodePath],
      [workerPath, workerPath],
      ["/usr/bin/true", "/usr/bin/true"],
      [targetPath, targetPath],
      [trustedInputPath, trustedInputPath],
    ]);
    assert.ok(args.includes(runRoot));
    const writableBindIndex = args.indexOf("--bind");
    const readonlyRemountIndex = args.indexOf("--remount-ro");
    assert.ok(writableBindIndex < readonlyRemountIndex);
    assert.equal(args[readonlyRemountIndex + 1], "/");
    assert.ok(args.indexOf("--dir") < writableBindIndex);
    for (let index = 0; index < args.length; index += 1) {
      if (args[index] === "--ro-bind") assert.ok(index < readonlyRemountIndex);
    }
    assert.ok(args.indexOf("--setenv") > readonlyRemountIndex);
    assert.equal(args.includes("--ro-bind") && roBindPairs.some(([source, destination]) =>
      source === "/" && destination === "/"), false);
    assert.throws(() => buildBubblewrapArgs({
      runRoot,
      profileRoot: `${runRoot}/../run-evil/profile`,
      projectRoot: `${runRoot}/../run-evil/profile/project`,
      workerPath,
      targetPath,
      namespaceMarkerPath,
      runtimeExecutable: "/usr/bin/true",
    }));
    assert.throws(() => buildBubblewrapArgs({
      runRoot,
      profileRoot,
      projectRoot,
      workerPath: untrustedWorkerPath,
      targetPath,
      namespaceMarkerPath,
      runtimeExecutable: "/usr/bin/true",
    }), /trusted harness source/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("owned process timeout is distinct from a nonzero early exit", async () => {
  const timeout = await runOwnedProcess({
    command: "/usr/bin/sleep",
    args: ["5"],
    env: { PATH: "/usr/bin:/bin" },
    timeoutMs: 50,
    graceMs: 100,
  });
  assert.equal(timeout.outcome, "TIMED_OUT");
  assert.equal(timeout.reasonCode, "EXECUTION_TIMEOUT");
  assert.equal(timeout.processCleanupOutcome, "UNKNOWN");
  assert.equal(timeout.directChildClosed, true);

  const earlyExit = await runOwnedProcess({
    command: process.execPath,
    args: ["-e", "process.exit(7)"],
    env: { PATH: "/usr/bin:/bin" },
    timeoutMs: 2000,
  });
  assert.equal(earlyExit.outcome, "UNEXPECTED_EXIT");
  assert.equal(earlyExit.code, 7);
  assert.equal(earlyExit.processCleanupOutcome, "UNKNOWN");
  assert.equal(earlyExit.directChildClosed, true);
});

test("direct child ignoring SIGTERM receives bounded SIGKILL escalation", async () => {
  const terminated = await runOwnedProcess({
    command: process.execPath,
    args: ["-e", "process.on('SIGTERM', () => {}); setInterval(() => {}, 1000)"],
    env: { PATH: "/usr/bin:/bin" },
    timeoutMs: 50,
    graceMs: 50,
  });
  assert.equal(terminated.outcome, "TIMED_OUT");
  assert.equal(terminated.directChildClosed, true);
  assert.equal(terminated.processCleanupOutcome, "UNKNOWN");
});
