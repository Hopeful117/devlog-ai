import { readFile, readdir, readlink, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { spawn } from "node:child_process";
import {
  admitDedicatedPidNamespace,
  cleanupCurrentPidNamespace,
} from "./process-containment-linux.mjs";

const markerPath = process.env.DEVLOG_PID_NAMESPACE_MARKER;
const targetPath = process.argv[2];
const targetArgs = process.argv.slice(3);
const graceMs = Number(process.env.DEVLOG_PID_NAMESPACE_GRACE_MS ?? 500);
const killWaitMs = Number(process.env.DEVLOG_PID_NAMESPACE_KILL_WAIT_MS ?? 1000);

if (process.platform !== "linux" || process.pid !== 1) {
  process.stderr.write("PID namespace init prerequisites failed\n");
  process.exit(70);
}

async function listNamespaceMembers() {
  let entries;
  try {
    entries = await readdir("/proc");
  } catch {
    return { outcome: "UNKNOWN", members: [], reasonCode: "NAMESPACE_PROC_UNAVAILABLE" };
  }
  const members = [];
  let incomplete = false;
  for (const entry of entries) {
    if (!/^\d+$/.test(entry) || entry === "1") continue;
    try {
      const status = await readFile(`/proc/${entry}/status`, "utf8");
      const state = status.match(/^State:\s+(\S+)/m)?.[1];
      members.push({ pid: Number(entry), state: state ?? "UNKNOWN" });
    } catch (error) {
      if (!["ENOENT", "ESRCH"].includes(error?.code)) incomplete = true;
    }
  }
  if (members.length) return { outcome: "FAILED", members, reasonCode: "NAMESPACE_MEMBERS_REMAIN" };
  return incomplete
    ? { outcome: "UNKNOWN", members: [], reasonCode: "NAMESPACE_PROC_INCOMPLETE" }
    : { outcome: "COMPLETE", members: [], reasonCode: "NO_DESCENDANT_PROCESSES" };
}

async function remainAliveWithoutOwnership() {
  process.stderr.write("PID namespace ownership could not be established; refusing cleanup signals\n");
  process.stdin.resume();
  process.stdin.on("data", () => {});
  await new Promise(() => {});
}

if (
  !path.isAbsolute(markerPath ?? "") ||
  !path.isAbsolute(targetPath ?? "") ||
  !Number.isInteger(graceMs) || graceMs < 0 ||
  !Number.isInteger(killWaitMs) || killWaitMs < 1
) {
  await remainAliveWithoutOwnership();
}

let namespaceId;
try {
  namespaceId = await readlink("/proc/self/ns/pid");
} catch {
  await remainAliveWithoutOwnership();
}
if (!/^pid:\[\d+\]$/.test(namespaceId)) await remainAliveWithoutOwnership();

const initialMembers = await listNamespaceMembers();
if (initialMembers.outcome !== "COMPLETE") {
  await remainAliveWithoutOwnership();
}
let admission;
try {
  admission = await admitDedicatedPidNamespace(listNamespaceMembers);
} catch {
  await remainAliveWithoutOwnership();
}

const marker = {
  schemaVersion: "runtime-validation-pidns/v1",
  namespaceId,
  initializedAt: new Date().toISOString(),
  pidNamespaceInitPid: process.pid,
  processCleanupOutcome: "UNKNOWN",
  targetStarted: false,
  targetExitCode: null,
  targetSignal: null,
};
await writeFile(markerPath, `${JSON.stringify(marker)}\n`, { flag: "wx", mode: 0o600 });

let target;
let targetExit = { code: 70, signal: null };
let cleanupPromise;
let requested = false;
let targetStartFailed = false;

function beginCleanup(reasonCode) {
  if (cleanupPromise) return cleanupPromise;
  requested = true;
  cleanupPromise = (async () => {
    const result = await cleanupCurrentPidNamespace({
      admission,
      inspect: listNamespaceMembers,
      graceMs,
      killWaitMs,
    });
    marker.processCleanupOutcome = result.outcome;
    marker.cleanupReasonCode = reasonCode;
    marker.cleanupDetail = result.reasonCode;
    const temporary = `${markerPath}.${process.pid}.tmp`;
    await writeFile(temporary, `${JSON.stringify(marker)}\n`, { flag: "wx", mode: 0o600 });
    await rename(temporary, markerPath);
    return result;
  })();
  return cleanupPromise;
}

const input = createInterface();
input.on("command", (command) => {
  if (command === "terminate") void beginCleanup("EXTERNAL_TERMINATION_REQUEST");
});
input.on("end", () => {
  if (!requested) void beginCleanup("CONTROL_CHANNEL_CLOSED");
});
process.once("SIGTERM", () => { void beginCleanup("SIGTERM"); });
process.once("SIGINT", () => { void beginCleanup("SIGINT"); });

try {
  target = spawn(targetPath, targetArgs, {
    env: process.env,
    stdio: "ignore",
    detached: false,
  });
  target.once("error", () => {
    targetStartFailed = true;
    targetExit = { code: 70, signal: null };
    marker.targetStarted = false;
    void beginCleanup("TARGET_START_FAILED");
  });
  target.once("close", (code, signal) => {
    if (!targetStartFailed) {
      targetExit = { code: Number.isInteger(code) ? code : 70, signal };
      marker.targetStarted = true;
      marker.targetExitCode = targetExit.code;
      marker.targetSignal = targetExit.signal;
    }
    void beginCleanup("TARGET_CLOSED");
  });
} catch {
  void beginCleanup("TARGET_START_FAILED");
}

try {
  const result = await new Promise((resolve) => {
    const poll = () => {
      if (cleanupPromise) {
        cleanupPromise.then(resolve, () => resolve({ outcome: "UNKNOWN" }));
      } else {
        setTimeout(poll, 10).unref?.();
      }
    };
    poll();
  });
  process.exitCode = targetExit.code;
} catch {
  process.exitCode = 70;
}

function createInterface() {
  const listeners = new Map();
  let buffer = "";
  process.stdin.on("data", (chunk) => {
    buffer += chunk.toString("utf8");
    if (buffer.length > 4096) {
      listeners.get("command")?.("terminate");
      buffer = "";
      return;
    }
    let index;
    while ((index = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, index);
      buffer = buffer.slice(index + 1);
      try {
        const message = JSON.parse(line);
        if (message?.command === "terminate") listeners.get("command")?.("terminate");
      } catch {
        listeners.get("command")?.("terminate");
      }
    }
  });
  process.stdin.on("end", () => listeners.get("end")?.());
  process.stdin.resume();
  return {
    on(event, listener) { listeners.set(event, listener); },
  };
}
