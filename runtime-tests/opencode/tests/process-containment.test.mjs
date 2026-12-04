import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import {
  inspectPidNamespace,
  runInPidNamespace,
  terminateNamespaceMembers,
} from "../runner/process-containment-linux.mjs";

const namespaceId = "pid:[424242]";
const pidnsInitPath = new URL("../runner/pidns-init.mjs", import.meta.url).pathname;
const qualificationWorkerPath = new URL("../fixtures/qualification-worker.mjs", import.meta.url).pathname;

function isolationArgs({ root, profileRoot, projectRoot, markerPath, nodePath, pidnsInitPath, targetWorkerPath, targetArgs = [], runtimeExecutable, readOnlyPaths = [] }) {
  const files = [...new Set([nodePath, pidnsInitPath, targetWorkerPath, runtimeExecutable, ...readOnlyPaths])];
  const dirs = new Set();
  for (const target of [root, ...files]) {
    let current = path.dirname(target);
    while (current !== path.parse(current).root) {
      dirs.add(current);
      current = path.dirname(current);
    }
  }
  return [
    "--die-with-parent", "--new-session", "--unshare-net", "--unshare-pid",
    "--tmpfs", "/", "--dev", "/dev", "--proc", "/proc",
    ...[...dirs].sort((a, b) => a.split(path.sep).length - b.split(path.sep).length)
      .flatMap((directory) => ["--dir", directory]),
    ...files.flatMap((file) => ["--ro-bind", file, file]),
    "--bind", root, root,
    "--remount-ro", "/",
    "--setenv", "HOME", path.join(profileRoot, "home"),
    "--setenv", "XDG_CONFIG_HOME", path.join(profileRoot, "config"),
    "--setenv", "XDG_DATA_HOME", path.join(profileRoot, "data"),
    "--setenv", "XDG_CACHE_HOME", path.join(profileRoot, "cache"),
    "--setenv", "XDG_STATE_HOME", path.join(profileRoot, "state"),
    "--setenv", "TMPDIR", path.join(profileRoot, "tmp"),
    "--setenv", "PATH", "/usr/bin:/bin",
    "--setenv", "LANG", "C.UTF-8",
    "--setenv", "SYNTHETIC_API_KEY", "loopback-only",
    "--setenv", "DEVLOG_PID_NAMESPACE_MARKER", markerPath,
    "--chdir", projectRoot,
    "--", nodePath, pidnsInitPath, targetWorkerPath, ...targetArgs,
  ];
}

async function writeRunOwnershipMarker(root, profileRoot, projectRoot) {
  await writeFile(path.join(root, ".runtime-validation-owned.json"), JSON.stringify({
    schemaVersion: "runtime-validation-manifest/v1",
    runId: path.basename(root),
    paths: { runRoot: root, profileRoot, projectRoot },
    ownership: { marker: ".runtime-validation-owned.json" },
  }));
}

function members(...pids) {
  return { outcome: pids.length ? "FAILED" : "COMPLETE", members: pids.map((pid) => ({ pid })) };
}

test("host inspection identifies only processes in the unique run PID namespace", async () => {
  const inspection = await inspectPidNamespace(namespaceId, {
    procRoot: "/synthetic/proc",
    readProcEntries: async () => ["101", "202"],
    readNamespaceLink: async (entry) => entry.includes("/101/") ? namespaceId : "pid:[7]",
    getStartIdentity: async (pid) => `start-${pid}`,
  });
  assert.equal(inspection.outcome, "FAILED");
  assert.deepEqual(inspection.members, [{ pid: 101, startIdentity: "start-101" }]);

  const unavailable = await inspectPidNamespace(namespaceId, {
    procRoot: "/synthetic/proc",
    readProcEntries: async () => ["101"],
    readNamespaceLink: async () => { const error = new Error(); error.code = "EACCES"; throw error; },
  });
  assert.equal(unavailable.outcome, "UNKNOWN");
});

test("procfs inspection failure is UNKNOWN, never an empty namespace", async () => {
  const unavailable = await inspectPidNamespace(namespaceId, {
    procRoot: "/synthetic/proc",
    readProcEntries: async () => { const error = new Error(); error.code = "EACCES"; throw error; },
  });
  assert.equal(unavailable.outcome, "UNKNOWN");
  assert.equal(unavailable.reasonCode, "PROCFS_UNAVAILABLE");
});

test("parent exits while child and grandchild remain: namespace sweep observes both and escalates", async () => {
  const calls = [];
  let present = [{ pid: 31 }, { pid: 32 }];
  const result = await terminateNamespaceMembers({
    inspect: async () => members(...present.map((process) => process.pid)),
    signalAll: async (signal) => {
      calls.push(signal);
      if (signal === "SIGKILL") present = [];
    },
    graceMs: 0,
    killWaitMs: 30,
    pollMs: 1,
  });
  assert.deepEqual(calls, ["SIGTERM", "SIGKILL"]);
  assert.equal(result.outcome, "COMPLETE");
});

test("graceful termination completes without escalation", async () => {
  const calls = [];
  let inspections = 0;
  const result = await terminateNamespaceMembers({
    inspect: async () => ++inspections === 1 ? members(41) : members(),
    signalAll: async (signal) => calls.push(signal),
    graceMs: 50,
    killWaitMs: 20,
  });
  assert.equal(result.outcome, "COMPLETE");
  assert.deepEqual(calls, ["SIGTERM"]);
});

test("survivor after escalation is FAILED, never COMPLETE", async () => {
  const result = await terminateNamespaceMembers({
    inspect: async () => members(51, 52),
    signalAll: async () => {},
    graceMs: 0,
    killWaitMs: 5,
    pollMs: 1,
  });
  assert.equal(result.outcome, "FAILED");
  assert.equal(result.reasonCode, "PROCESSES_SURVIVED_SIGKILL");
});

test("unknown process inspection remains UNKNOWN after both termination attempts", async () => {
  const calls = [];
  const result = await terminateNamespaceMembers({
    inspect: async () => ({ outcome: "UNKNOWN", members: [], reasonCode: "PROCFS_INACCESSIBLE" }),
    signalAll: async (signal) => calls.push(signal),
    graceMs: 0,
    killWaitMs: 5,
    pollMs: 1,
  });
  assert.deepEqual(calls, ["SIGTERM", "SIGKILL"]);
  assert.equal(result.outcome, "UNKNOWN");
});

test("repeated cleanup is idempotent and does not signal unrelated processes", async () => {
  const calls = [];
  const inspect = async () => members();
  const options = { inspect, signalAll: async (signal) => calls.push(signal) };
  assert.equal((await terminateNamespaceMembers(options)).outcome, "COMPLETE");
  assert.equal((await terminateNamespaceMembers(options)).outcome, "COMPLETE");
  assert.deepEqual(calls, []);
});

class FakeBubblewrapChild extends EventEmitter {
  constructor(pid = process.pid, closeOnKill = false) {
    super();
    this.pid = pid;
    this.stdin = {
      written: "",
      write: (chunk) => { this.stdin.written += chunk; },
      end() {},
    };
    this.signals = [];
    this.closeOnKill = closeOnKill;
  }
  kill(signal) {
    this.signals.push(signal);
    if (this.closeOnKill) this.emit("close", null, signal);
    return true;
  }
}

async function runFakeNamespace({
  inspection,
  error,
  cleanupOutcome = "UNKNOWN",
  neverClose = false,
  closeOnKill = false,
  timeoutMs = 1000,
  markerStartupMs = 5000,
  omitMarker = false,
  graceMs = 20,
  killWaitMs = 20,
} = {}) {
  const root = await mkdtemp(path.join(os.tmpdir(), "runtime-pidns-"));
  const profileRoot = path.join(root, "profile");
  const projectRoot = path.join(profileRoot, "project");
  await mkdir(projectRoot, { recursive: true });
  await writeRunOwnershipMarker(root, profileRoot, projectRoot);
  const markerPath = path.join(root, "namespace.json");
  if (!omitMarker) await writeFile(markerPath, JSON.stringify({
    schemaVersion: "runtime-validation-pidns/v1",
    namespaceId,
    pidNamespaceInitPid: 1,
    processCleanupOutcome: cleanupOutcome,
    targetStarted: true,
    targetExitCode: 0,
    targetSignal: null,
  }));
  const child = new FakeBubblewrapChild(process.pid, closeOnKill);
  const nodePath = process.execPath;
  const runtimeExecutable = "/usr/bin/true";
  const targetArgs = ["test-mode"];
  const outcomePromise = runInPidNamespace({
    bubblewrapPath: "/usr/bin/bwrap",
    bubblewrapArgs: isolationArgs({
      root, profileRoot, projectRoot, markerPath, nodePath, pidnsInitPath,
      targetWorkerPath: qualificationWorkerPath, targetArgs, runtimeExecutable,
    }),
    pidnsInitPath,
    targetWorkerPath: qualificationWorkerPath,
    targetArgs,
    nodePath,
    runtimeExecutable,
    runRoot: root,
    profileRoot,
    projectRoot,
    readOnlyPaths: [],
    env: { PATH: "/usr/bin:/bin" },
    namespaceMarkerPath: markerPath,
    timeoutMs,
    graceMs,
    killWaitMs,
    markerStartupMs,
    spawnImpl: () => {
      if (neverClose) return child;
      setTimeout(() => {
        if (error) {
          error.code = error.code ?? "ENOENT";
          child.emit("error", error);
        } else {
          child.emit("close", 0, null);
        }
      }, 20);
      return child;
    },
    inspectNamespace: async () => typeof inspection === "function" ? inspection() : inspection,
  });
  try {
    return { result: await outcomePromise, child };
  } finally {
    await rm(root, { recursive: true, force: true });
  }
}

test("security regression: direct child closes but surviving descendant makes cleanup FAILED", async () => {
  const { result } = await runFakeNamespace({
    inspection: { outcome: "FAILED", members: [{ pid: 707, startIdentity: "1234" }], reasonCode: "OWNED_PROCESSES_REMAIN" },
  });
  assert.equal(result.runtimeOutcome, "TERMINATED");
  assert.equal(result.processCleanupOutcome, "FAILED");
  assert.equal(result.cleanupReasonCode, "OWNED_PROCESSES_REMAIN");
});

test("namespace inspection failure after direct-child close is UNKNOWN", async () => {
  const { result } = await runFakeNamespace({
    inspection: { outcome: "UNKNOWN", members: [], reasonCode: "PROCESS_INSPECTION_INCOMPLETE" },
  });
  assert.equal(result.processCleanupOutcome, "UNKNOWN");
});

test("host emptiness must be stable across two complete scans", async () => {
  let scans = 0;
  const { result } = await runFakeNamespace({
    inspection: () => ++scans === 1
      ? { outcome: "COMPLETE", members: [], reasonCode: "PID_NAMESPACE_EMPTY" }
      : { outcome: "FAILED", members: [{ pid: 808, startIdentity: "5678" }], reasonCode: "OWNED_PROCESSES_REMAIN" },
  });
  assert.equal(scans, 2);
  assert.equal(result.processCleanupOutcome, "FAILED");
});

test("namespace init reporting a confirmed survivor keeps final cleanup FAILED", async () => {
  const { result } = await runFakeNamespace({
    cleanupOutcome: "FAILED",
    inspection: { outcome: "COMPLETE", members: [], reasonCode: "PID_NAMESPACE_EMPTY" },
  });
  assert.equal(result.processCleanupOutcome, "FAILED");
});

test("partial startup failure without a created process is clean and distinct", async () => {
  const { result } = await runFakeNamespace({ error: Object.assign(new Error("not found"), { code: "ENOENT" }) });
  assert.equal(result.runtimeOutcome, "STARTUP_FAILED");
  assert.equal(result.processCleanupOutcome, "COMPLETE");
  assert.equal(result.cleanupReasonCode, "PROCESS_NEVER_STARTED");
});

test("ambiguous partial startup failure does not claim cleanup", async () => {
  const { result } = await runFakeNamespace({
    error: Object.assign(new Error("permission denied"), { code: "EACCES" }),
    inspection: { outcome: "UNKNOWN", members: [], reasonCode: "NAMESPACE_ID_UNAVAILABLE" },
  });
  assert.equal(result.runtimeOutcome, "STARTUP_FAILED");
  assert.equal(result.processCleanupOutcome, "UNKNOWN");
});

test("namespace timeout requests graceful cleanup then safely escalates the direct bubblewrap child", async () => {
  const { result, child } = await runFakeNamespace({
    inspection: { outcome: "COMPLETE", members: [], reasonCode: "PID_NAMESPACE_EMPTY" },
    neverClose: true,
    closeOnKill: true,
    timeoutMs: 20,
    graceMs: 10,
    killWaitMs: 10,
  });
  assert.equal(result.runtimeOutcome, "UNEXPECTED_EXIT");
  assert.equal(result.terminationReasonCode, "EXECUTION_TIMEOUT");
  assert.equal(result.processCleanupOutcome, "COMPLETE");
  assert.deepEqual(child.signals, ["SIGKILL"]);
  assert.match(child.stdin.written, /terminate/);
});

test("missing namespace marker triggers bounded startup cleanup and remains UNKNOWN", async () => {
  const { result, child } = await runFakeNamespace({
    omitMarker: true,
    neverClose: true,
    closeOnKill: true,
    timeoutMs: 20,
    markerStartupMs: 10,
    graceMs: 5,
    killWaitMs: 5,
  });
  assert.equal(result.runtimeOutcome, "STARTUP_FAILED");
  assert.equal(result.processCleanupOutcome, "UNKNOWN");
  assert.deepEqual(child.signals, ["SIGKILL"]);
  assert.match(child.stdin.written, /terminate/);
});

test("bubblewrap invocation rejects duplicate namespace flags and appended commands", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "runtime-pidns-args-"));
  const profileRoot = path.join(root, "profile");
  const projectRoot = path.join(profileRoot, "project");
  await mkdir(projectRoot, { recursive: true });
  await writeRunOwnershipMarker(root, profileRoot, projectRoot);
  const markerPath = path.join(root, "namespace.json");
  const args = isolationArgs({
    root,
    profileRoot,
    projectRoot,
    markerPath,
    nodePath: process.execPath,
    pidnsInitPath,
    targetWorkerPath: qualificationWorkerPath,
    targetArgs: [],
    runtimeExecutable: "/usr/bin/true",
  });
  const validRun = {
    bubblewrapPath: "/usr/bin/bwrap",
    pidnsInitPath,
    targetWorkerPath: qualificationWorkerPath,
    targetArgs: [],
    nodePath: process.execPath,
    runtimeExecutable: "/usr/bin/true",
    runRoot: root,
    profileRoot,
    projectRoot,
    readOnlyPaths: [],
    env: {},
    namespaceMarkerPath: markerPath,
    timeoutMs: 100,
    spawnImpl: () => { throw new Error("must reject before spawning"); },
  };
  try {
    await assert.rejects(runInPidNamespace({
      ...validRun,
      bubblewrapArgs: [...args.slice(0, 4), "--unshare-pid", ...args.slice(4)],
    }), /invalid PID namespace run configuration/);
    const rootRemountBeforeWritableBind = [...args];
    const remountIndex = rootRemountBeforeWritableBind.indexOf("--remount-ro");
    const [remountOption, remountPath] = rootRemountBeforeWritableBind.splice(remountIndex, 2);
    const writableBindIndex = rootRemountBeforeWritableBind.indexOf("--bind");
    rootRemountBeforeWritableBind.splice(writableBindIndex, 0, remountOption, remountPath);
    await assert.rejects(runInPidNamespace({
      ...validRun,
      bubblewrapArgs: rootRemountBeforeWritableBind,
    }), /invalid PID namespace run configuration/);

    const trustedBindAfterRootRemount = [...args];
    const trustedBindIndex = trustedBindAfterRootRemount.indexOf("--ro-bind");
    const trustedBind = trustedBindAfterRootRemount.splice(trustedBindIndex, 3);
    const commandSeparator = trustedBindAfterRootRemount.indexOf("--");
    trustedBindAfterRootRemount.splice(commandSeparator, 0, ...trustedBind);
    await assert.rejects(runInPidNamespace({
      ...validRun,
      bubblewrapArgs: trustedBindAfterRootRemount,
    }), /invalid PID namespace run configuration/);

    const missingRootRemount = [...args];
    missingRootRemount.splice(missingRootRemount.indexOf("--remount-ro"), 2);
    await assert.rejects(runInPidNamespace({
      ...validRun,
      bubblewrapArgs: missingRootRemount,
    }), /invalid PID namespace run configuration/);

    const duplicateExpectedMountBypass = [...args];
    const runBindIndex = duplicateExpectedMountBypass.indexOf("--bind");
    duplicateExpectedMountBypass.splice(
      runBindIndex,
      0,
      "--ro-bind",
      "/etc/passwd",
      qualificationWorkerPath,
    );
    await assert.rejects(runInPidNamespace({
      ...validRun,
      readOnlyPaths: [qualificationWorkerPath],
      bubblewrapArgs: duplicateExpectedMountBypass,
    }), /invalid PID namespace run configuration/);
    await assert.rejects(runInPidNamespace({
      bubblewrapPath: "/usr/bin/bwrap",
      bubblewrapArgs: [...args, "/bin/sh", "-c", "echo bypass"],
      pidnsInitPath,
      targetWorkerPath: qualificationWorkerPath,
      targetArgs: [],
      nodePath: process.execPath,
      runtimeExecutable: "/usr/bin/true",
      runRoot: root,
      profileRoot,
      projectRoot,
      readOnlyPaths: [],
      env: {},
      namespaceMarkerPath: markerPath,
      timeoutMs: 100,
      spawnImpl: () => { throw new Error("must reject before spawning"); },
    }), /invalid PID namespace run configuration/);
    const hostRootVisible = [...args];
    const tmpfsIndex = hostRootVisible.indexOf("--tmpfs");
    hostRootVisible.splice(tmpfsIndex, 2, "--ro-bind", "/", "/");
    await assert.rejects(runInPidNamespace({
      bubblewrapPath: "/usr/bin/bwrap",
      bubblewrapArgs: hostRootVisible,
      pidnsInitPath,
      targetWorkerPath: qualificationWorkerPath,
      targetArgs: [],
      nodePath: process.execPath,
      runtimeExecutable: "/usr/bin/true",
      runRoot: root,
      profileRoot,
      projectRoot,
      readOnlyPaths: [],
      env: {},
      namespaceMarkerPath: markerPath,
      timeoutMs: 100,
      spawnImpl: () => { throw new Error("must reject before spawning"); },
    }), /invalid PID namespace run configuration/);
    const externalMount = [...args];
    const bindIndex = externalMount.indexOf("--bind");
    externalMount.splice(bindIndex, 1, "--bind", "/home", "/home");
    await assert.rejects(runInPidNamespace({
      bubblewrapPath: "/usr/bin/bwrap",
      bubblewrapArgs: externalMount,
      pidnsInitPath,
      targetWorkerPath: qualificationWorkerPath,
      targetArgs: [],
      nodePath: process.execPath,
      runtimeExecutable: "/usr/bin/true",
      runRoot: root,
      profileRoot,
      projectRoot,
      readOnlyPaths: [],
      env: {},
      namespaceMarkerPath: markerPath,
      timeoutMs: 100,
      spawnImpl: () => { throw new Error("must reject before spawning"); },
    }), /invalid PID namespace run configuration/);
    const hostHome = [...args];
    const homeIndex = hostHome.indexOf("HOME");
    hostHome[homeIndex + 1] = "/root";
    await assert.rejects(runInPidNamespace({
      bubblewrapPath: "/usr/bin/bwrap",
      bubblewrapArgs: hostHome,
      pidnsInitPath,
      targetWorkerPath: qualificationWorkerPath,
      targetArgs: [],
      nodePath: process.execPath,
      runtimeExecutable: "/usr/bin/true",
      runRoot: root,
      profileRoot,
      projectRoot,
      env: {},
      namespaceMarkerPath: markerPath,
      timeoutMs: 100,
      spawnImpl: () => { throw new Error("must reject before spawning"); },
    }), /invalid PID namespace run configuration/);
    await assert.rejects(runInPidNamespace({
      bubblewrapPath: "/usr/bin/bwrap",
      bubblewrapArgs: args,
      pidnsInitPath,
      targetWorkerPath: qualificationWorkerPath,
      targetArgs: [],
      nodePath: process.execPath,
      runtimeExecutable: "/usr/bin/true",
      runRoot: root,
      profileRoot,
      projectRoot,
      readOnlyPaths: [root],
      env: {},
      namespaceMarkerPath: markerPath,
      timeoutMs: 100,
      spawnImpl: () => { throw new Error("must reject before spawning"); },
    }), /invalid PID namespace run configuration/);
    await assert.rejects(runInPidNamespace({
      bubblewrapPath: "/usr/bin/bwrap",
      bubblewrapArgs: args,
      pidnsInitPath,
      targetWorkerPath: qualificationWorkerPath,
      targetArgs: [],
      nodePath: process.execPath,
      runtimeExecutable: "/usr/bin/true",
      runRoot: root,
      profileRoot,
      projectRoot,
      readOnlyPaths: [markerPath],
      env: {},
      namespaceMarkerPath: markerPath,
      timeoutMs: 100,
      spawnImpl: () => { throw new Error("must reject before spawning"); },
    }), /invalid PID namespace run configuration/);
    await rm(path.join(root, ".runtime-validation-owned.json"));
    await assert.rejects(runInPidNamespace({
      ...validRun,
      bubblewrapArgs: args,
    }), /invalid PID namespace run configuration/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
