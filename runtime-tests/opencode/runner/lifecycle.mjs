import { spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import os from "node:os";

export async function processStartIdentity(pid, platform = process.platform) {
  if (platform !== "linux") return undefined;
  try {
    const stat = await readFile(`/proc/${pid}/stat`, "utf8");
    const close = stat.lastIndexOf(")");
    if (close < 0) return undefined;
    const fields = stat.slice(close + 2).trim().split(/\s+/);
    // /proc/<pid>/stat field 22 (starttime); fields[0] is field 3.
    const identity = Number(fields[19]);
    return Number.isSafeInteger(identity) && identity >= 0 ? identity : undefined;
  } catch {
    return undefined;
  }
}

export async function isSameProcess(pid, expectedStartIdentity, platform = process.platform) {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  if (platform === "linux") {
    if (!expectedStartIdentity) return false;
    return (await processStartIdentity(pid, platform)) === expectedStartIdentity;
  }
  return false;
}

export async function signalOwnedChild(child, identity, signal, platform = process.platform) {
  if (platform !== "linux" || !await isSameProcess(child.pid, identity, platform)) {
    return false;
  }
  try {
    // Signal only the verified direct child. A start-time match on the leader
    // does not establish ownership of every member of its process group.
    return child.kill(signal);
  } catch (error) {
    if (error?.code === "ESRCH") return true;
    return false;
  }
}

export async function runOwnedProcess({
  command,
  args = [],
  cwd,
  env,
  timeoutMs,
  graceMs = 1000,
  evidence,
  spawnImpl = spawn,
  platform = process.platform,
}) {
  if (typeof command !== "string" || !command.startsWith("/")) {
    throw new TypeError("owned process command must be an absolute path");
  }
  if (!Number.isInteger(timeoutMs) || timeoutMs < 1) {
    throw new TypeError("timeoutMs must be a positive integer");
  }
  if (platform !== "linux") {
    throw new Error("V1 process-group ownership is supported only on Linux");
  }

  const child = spawnImpl(command, args, {
    cwd,
    env,
    detached: true,
    stdio: ["ignore", "ignore", "ignore"],
  });
  let spawnError;
  const closed = new Promise((resolve) => {
    child.once("error", (error) => {
      spawnError = error;
      resolve({ code: null, signal: null });
    });
    child.once("close", (code, signal) => resolve({ code, signal }));
  });
  const identity = await processStartIdentity(child.pid, platform);
  await evidence?.append({
    phase: "runtime_start",
    state: identity ? "STARTED" : "UNKNOWN",
    details: {
      pid: child.pid,
      processStartIdentity: identity ?? -1,
    },
  });

  let timedOut = false;
  let closedObserved = false;
  const observedClose = closed.then((result) => {
    closedObserved = true;
    return result;
  });
  let timer;
  const deadline = new Promise((resolve) => {
    timer = setTimeout(async () => {
      timedOut = true;
      const termSent = await signalOwnedChild(child, identity, "SIGTERM", platform);
      await evidence?.append({
        phase: "runtime_termination",
        state: termSent ? "OBSERVED" : "UNKNOWN",
        details: { reasonCode: "EXECUTION_TIMEOUT", signal: "SIGTERM" },
      }).catch(() => {});
      resolve({ code: null, signal: "SIGTERM" });
    }, timeoutMs);
    timer.unref?.();
  });
  let exit = await Promise.race([observedClose, deadline]);
  clearTimeout(timer);
  if (timedOut) {
    const graceResult = await Promise.race([
      observedClose.then((result) => ({ closed: true, result })),
      new Promise((resolve) => {
        const graceTimer = setTimeout(() => resolve({ closed: false }), graceMs);
        graceTimer.unref?.();
      }),
    ]);
    if (graceResult.closed) exit = graceResult.result;
    if (!graceResult.closed) {
      await signalOwnedChild(child, identity, "SIGKILL", platform);
      const finalResult = await Promise.race([
        observedClose,
        new Promise((resolve) => {
          const reapTimer = setTimeout(resolve, Math.max(graceMs, 1000));
          reapTimer.unref?.();
        }),
      ]);
      if (finalResult?.code !== undefined) exit = finalResult;
    }
  }
  if (spawnError) {
    return {
      outcome: "STARTUP_FAILED",
      code: null,
      signal: null,
      reasonCode: spawnError.code === "ENOENT" ? "EXECUTABLE_NOT_FOUND" : "SPAWN_FAILED",
      pid: child.pid,
      processStartIdentity: identity,
      processCleanupOutcome: spawnError.code === "ENOENT" ? "COMPLETE" : "UNKNOWN",
      directChildClosed: closedObserved,
    };
  }
  if (timedOut) {
    return {
      outcome: "TIMED_OUT",
      code: exit.code,
      signal: exit.signal,
      reasonCode: "EXECUTION_TIMEOUT",
      pid: child.pid,
      processStartIdentity: identity,
      processCleanupOutcome: closedObserved ? "UNKNOWN" : "FAILED",
      directChildClosed: closedObserved,
    };
  }
  return {
    outcome: exit.code === 0 ? "TERMINATED" : "UNEXPECTED_EXIT",
    code: exit.code,
    signal: exit.signal,
    reasonCode: exit.code === 0 ? "NORMAL_EXIT" : "NONZERO_EXIT",
    pid: child.pid,
    processStartIdentity: identity,
    // A direct child close does not prove that detached descendants are gone.
    processCleanupOutcome: "UNKNOWN",
    directChildClosed: closedObserved,
  };
}

export function currentPlatformSummary() {
  return { platform: os.platform(), architecture: os.arch() };
}
