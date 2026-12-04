import { readdir, readFile, readlink, realpath, stat } from "node:fs/promises";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { processStartIdentity, signalOwnedChild } from "./lifecycle.mjs";

const PID_NAMESPACE_ID = /^pid:\[\d+\]$/;
const TRUSTED_CODE_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const RUNNER_CODE_ROOT = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE_CODE_ROOT = path.resolve(RUNNER_CODE_ROOT, "../fixtures");
const TRUSTED_CODE_ROOTS = [RUNNER_CODE_ROOT, FIXTURE_CODE_ROOT];

function isTrustedSourceFile(file) {
  return TRUSTED_CODE_ROOTS.some((root) => file.startsWith(`${root}${path.sep}`)) &&
    /\.(?:mjs|cjs|js)$/.test(file);
}
const RUN_OWNERSHIP_MARKER = ".runtime-validation-owned.json";

async function verifyOwnedRunRoot(runRoot, profileRoot, projectRoot) {
  try {
    const resolvedRoot = await realpath(runRoot);
    if (resolvedRoot !== runRoot ||
        resolvedRoot === TRUSTED_CODE_ROOT ||
        resolvedRoot.startsWith(`${TRUSTED_CODE_ROOT}${path.sep}`) ||
        TRUSTED_CODE_ROOT.startsWith(`${resolvedRoot}${path.sep}`)) return false;
    const marker = JSON.parse(await readFile(path.join(runRoot, RUN_OWNERSHIP_MARKER), "utf8"));
    return marker.schemaVersion === "runtime-validation-manifest/v1" &&
      marker.runId === path.basename(runRoot) &&
      marker.paths?.runRoot === runRoot &&
      marker.paths?.profileRoot === profileRoot &&
      marker.paths?.projectRoot === projectRoot &&
      marker.ownership?.marker === RUN_OWNERSHIP_MARKER;
  } catch {
    return false;
  }
}
const admittedPidNamespaces = new Set();

function classifyInspection({ members, errors }) {
  if (members.length > 0) {
    return { outcome: "FAILED", members, reasonCode: "OWNED_PROCESSES_REMAIN" };
  }
  if (errors.length > 0) {
    return { outcome: "UNKNOWN", members: [], reasonCode: "PROCESS_INSPECTION_INCOMPLETE" };
  }
  return { outcome: "COMPLETE", members: [], reasonCode: "PID_NAMESPACE_EMPTY" };
}

/**
 * Inspect host-visible processes for membership in a unique PID namespace.
 * An inaccessible proc entry makes an empty result UNKNOWN, not COMPLETE.
 */
export async function inspectPidNamespace(namespaceId, {
  procRoot = "/proc",
  readProcEntries = readdir,
  readNamespaceLink = readlink,
  getStartIdentity = processStartIdentity,
} = {}) {
  if (typeof namespaceId !== "string" || !PID_NAMESPACE_ID.test(namespaceId)) {
    return { outcome: "UNKNOWN", members: [], reasonCode: "INVALID_NAMESPACE_ID" };
  }
  let entries;
  try {
    entries = await readProcEntries(procRoot);
  } catch {
    return { outcome: "UNKNOWN", members: [], reasonCode: "PROCFS_UNAVAILABLE" };
  }
  const members = [];
  const errors = [];
  for (const entry of entries) {
    if (!/^\d+$/.test(entry)) continue;
    const pid = Number(entry);
    try {
      const currentNamespace = await readNamespaceLink(path.join(procRoot, entry, "ns/pid"));
      if (currentNamespace === namespaceId) {
        members.push({ pid, startIdentity: await getStartIdentity(pid) ?? null });
      }
    } catch (error) {
      if (["ENOENT", "ESRCH"].includes(error?.code)) continue;
      errors.push(error?.code ?? "INSPECTION_ERROR");
    }
  }
  return classifyInspection({ members, errors });
}

async function inspectNamespaceStable(inspect, namespaceId) {
  const first = await inspect(namespaceId);
  if (first.outcome !== "COMPLETE") return first;
  await wait(20);
  const second = await inspect(namespaceId);
  if (second.outcome !== "COMPLETE") return second;
  return { ...second, reasonCode: "PID_NAMESPACE_STABLY_EMPTY" };
}

function wait(ms) {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms);
    timer.unref?.();
  });
}

function classifyBubblewrapDiagnostic(text) {
  if (/operation not permitted|permission denied/i.test(text)) return "BWRAP_PERMISSION_DENIED";
  if (/no such file or directory|not found/i.test(text)) return "BWRAP_PATH_MISSING";
  if (/read-only file system/i.test(text)) return "BWRAP_READ_ONLY_PATH";
  if (/unknown option|invalid option|unexpected argument/i.test(text)) return "BWRAP_ARGUMENT_INVALID";
  return "BWRAP_STARTUP_FAILED";
}

export function validateBubblewrapArgs(args, {
  markerPath,
  nodePath,
  pidnsInitPath,
  targetWorkerPath,
  targetArgs,
  runRoot,
  profileRoot,
  projectRoot,
  readOnlyPaths,
  readOnlyMounts,
  runtimeExecutable,
}) {
  const seen = new Set();
  const values = new Map();
  const filesystemOperationOrder = [];
  const allowedFlags = new Set([
    "--die-with-parent",
    "--new-session",
    "--unshare-net",
    "--unshare-pid",
  ]);
  const arity = new Map([
    ["--ro-bind", 2],
    ["--tmpfs", 1],
    ["--remount-ro", 1],
    ["--dir", 1],
    ["--proc", 1],
    ["--dev", 1],
    ["--bind", 2],
    ["--setenv", 2],
    ["--chdir", 1],
  ]);
  for (let index = 0; index < args.length;) {
    const option = args[index++];
    if (option === "--") {
      const expectedMounts = [
        { source: nodePath, destination: nodePath },
        { source: pidnsInitPath, destination: pidnsInitPath },
        { source: targetWorkerPath, destination: targetWorkerPath },
        { source: runtimeExecutable, destination: runtimeExecutable },
        ...readOnlyMounts,
      ];
      const actualBindValues = values.get("--ro-bind") ?? [];
      const actualMountPairs = [];
      for (let bindIndex = 0; bindIndex < actualBindValues.length; bindIndex += 2) {
        actualMountPairs.push([actualBindValues[bindIndex], actualBindValues[bindIndex + 1]]);
      }
      const expectedDirs = new Set();
      const addParents = (targetPath) => {
        let current = path.dirname(targetPath);
        while (current !== path.parse(current).root) {
          expectedDirs.add(current);
          current = path.dirname(current);
        }
      };
      addParents(runRoot);
      for (const mount of expectedMounts) addParents(mount.destination);
      const expectedFilesystemOperationOrder = [
        "--tmpfs",
        "--dev",
        "--proc",
        ...Array(expectedDirs.size).fill("--dir"),
        ...Array(expectedMounts.length).fill("--ro-bind"),
        "--bind",
        "--remount-ro",
      ];
      const mountsMatchExactly = actualMountPairs.length === expectedMounts.length &&
        expectedMounts.every(({ source, destination }) => {
          const matchedIndex = actualMountPairs.findIndex(([actualSource, actualDestination]) =>
            actualSource === source && actualDestination === destination);
          if (matchedIndex < 0) return false;
          actualMountPairs.splice(matchedIndex, 1);
          return true;
        }) &&
        actualMountPairs.length === 0;
      const commandTail = [nodePath, pidnsInitPath, targetWorkerPath, ...targetArgs];
      return args.length - index === commandTail.length &&
        commandTail.every((value, offset) => args[index + offset] === value) &&
        JSON.stringify(filesystemOperationOrder) === JSON.stringify(expectedFilesystemOperationOrder) &&
        seen.has("--die-with-parent") &&
        seen.has("--new-session") &&
        seen.has("--unshare-net") &&
        seen.has("--unshare-pid") &&
        values.get("--dev")?.[0] === "/dev" &&
        values.get("--proc")?.[0] === "/proc" &&
        values.get("--tmpfs")?.[0] === "/" &&
        values.get("--remount-ro")?.[0] === "/" &&
        actualBindValues.length === expectedMounts.length * 2 &&
        mountsMatchExactly &&
        new Set(values.get("--dir") ?? []).size === expectedDirs.size &&
        [...expectedDirs].every((directory) => values.get("--dir")?.includes(directory)) &&
        values.get("--bind")?.length === 2 &&
        values.get("--bind")[0] === runRoot &&
        values.get("--bind")[1] === runRoot &&
        values.get("--chdir")?.[0] === projectRoot &&
        values.get("--setenv")?.length === 10 &&
        new Map(values.get("--setenv")).size === 10 &&
        Object.entries({
          HOME: path.join(profileRoot, "home"),
          XDG_CONFIG_HOME: path.join(profileRoot, "config"),
          XDG_DATA_HOME: path.join(profileRoot, "data"),
          XDG_CACHE_HOME: path.join(profileRoot, "cache"),
          XDG_STATE_HOME: path.join(profileRoot, "state"),
          TMPDIR: path.join(profileRoot, "tmp"),
          PATH: "/usr/bin:/bin",
          LANG: "C.UTF-8",
          SYNTHETIC_API_KEY: "loopback-only",
          DEVLOG_PID_NAMESPACE_MARKER: markerPath,
        }).every(([key, value]) => new Map(values.get("--setenv")).get(key) === value);
    }
    if (["--tmpfs", "--dev", "--proc", "--dir", "--ro-bind", "--bind", "--remount-ro"].includes(option)) {
      filesystemOperationOrder.push(option);
    }
    if (allowedFlags.has(option)) {
      if (seen.has(option)) return false;
      seen.add(option);
      continue;
    }
    const count = arity.get(option);
    if (!count || (seen.has(option) && !["--setenv", "--ro-bind", "--dir"].includes(option)) || index + count > args.length) return false;
    seen.add(option);
    const optionValues = args.slice(index, index + count);
    if (optionValues.some((value) => typeof value !== "string" || value.startsWith("--"))) {
      return false;
    }
    if (option === "--setenv" &&
        !new Set(["HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
          "XDG_STATE_HOME", "TMPDIR", "PATH", "LANG", "SYNTHETIC_API_KEY",
          "DEVLOG_PID_NAMESPACE_MARKER"]).has(optionValues[0])) {
      return false;
    }
    if (["--setenv", "--ro-bind", "--dir"].includes(option)) {
      const existing = values.get(option) ?? [];
      if (option === "--setenv") {
        if (existing.some(([key]) => key === optionValues[0])) return false;
        existing.push(optionValues);
      } else {
        existing.push(...optionValues);
      }
      values.set(option, existing);
    } else {
      values.set(option, optionValues);
    }
    index += count;
  }
  return false;
}

/**
 * Namespace-local implementation. The caller must be PID 1 inside a fresh,
 * dedicated PID namespace, so kill(-1) cannot target unrelated host processes.
 */
export async function terminateNamespaceMembers({
  inspect,
  signalAll,
  graceMs = 500,
  killWaitMs = 1000,
  pollMs = 20,
}) {
  if (typeof signalAll !== "function") {
    throw new TypeError("an explicit namespace-scoped signal adapter is required");
  }
  let state = await inspect();
  if (state.outcome === "COMPLETE") return state;

  try {
    await signalAll("SIGTERM");
  } catch (error) {
    if (error?.code !== "ESRCH") {
      state = { outcome: "UNKNOWN", members: state.members ?? [], reasonCode: "TERM_SIGNAL_FAILED" };
    }
  }

  const gracefulDeadline = Date.now() + graceMs;
  while (Date.now() < gracefulDeadline) {
    state = await inspect();
    if (state.outcome === "COMPLETE") return state;
    await wait(Math.min(pollMs, Math.max(1, gracefulDeadline - Date.now())));
  }

  try {
    await signalAll("SIGKILL");
  } catch (error) {
    if (error?.code !== "ESRCH") {
      return {
        outcome: "UNKNOWN",
        members: state.members ?? [],
        reasonCode: "KILL_SIGNAL_FAILED",
      };
    }
  }

  const killDeadline = Date.now() + killWaitMs;
  while (Date.now() < killDeadline) {
    state = await inspect();
    if (state.outcome === "COMPLETE") return state;
    await wait(Math.min(pollMs, Math.max(1, killDeadline - Date.now())));
  }
  state = await inspect();
  return state.outcome === "COMPLETE"
    ? state
    : {
        outcome: state.outcome === "FAILED" ? "FAILED" : "UNKNOWN",
        members: state.members ?? [],
        reasonCode: state.outcome === "FAILED"
          ? "PROCESSES_SURVIVED_SIGKILL"
          : "POST_KILL_INSPECTION_INCOMPLETE",
      };
}

export async function cleanupCurrentPidNamespace({
  admission,
  inspect,
  graceMs = 500,
  killWaitMs = 1000,
  pollMs = 20,
}) {
  if (
    process.platform !== "linux" ||
    process.pid !== 1 ||
    typeof admission !== "symbol" ||
    !admittedPidNamespaces.has(admission)
  ) {
    throw new Error("namespace-wide signaling is restricted to PID 1 of a dedicated Linux namespace");
  }
  return terminateNamespaceMembers({
    inspect,
    signalAll: async (signal) => process.kill(-1, signal),
    graceMs,
    killWaitMs,
    pollMs,
  });
}

export async function admitDedicatedPidNamespace(inspect) {
  if (process.platform !== "linux" || process.pid !== 1 || typeof inspect !== "function") {
    throw new Error("only Linux PID 1 can establish dedicated namespace ownership");
  }
  const initial = await inspect();
  if (initial.outcome !== "COMPLETE") {
    throw new Error("PID namespace must be verified empty before run processes start");
  }
  const admission = Symbol("dedicated-pid-namespace");
  admittedPidNamespaces.add(admission);
  return admission;
}

/**
 * Run one bounded command beneath bubblewrap and a dedicated PID namespace.
 * This helper reports process containment only; profile/evidence cleanup is
 * separate. The command must be the trusted pidns-init worker.
 */
export async function runInPidNamespace({
  bubblewrapPath,
  bubblewrapArgs,
  env,
  namespaceMarkerPath,
  timeoutMs,
  markerStartupMs = 5000,
  pidnsInitPath,
  targetWorkerPath,
  targetArgs = [],
  runRoot,
  profileRoot,
  projectRoot,
  readOnlyPaths = [],
  runtimeExecutable,
  nodePath,
  graceMs = 500,
  killWaitMs = 1000,
  spawnImpl = spawn,
  inspectNamespace = inspectPidNamespace,
  evidence,
}) {
  if (process.platform !== "linux") {
    throw new Error("Linux PID namespace containment is required");
  }
  const readonlyMountResults = Array.isArray(readOnlyPaths) &&
    typeof runtimeExecutable === "string" &&
    path.isAbsolute(runtimeExecutable) &&
    readOnlyPaths.length === new Set(readOnlyPaths).size &&
    await Promise.all([nodePath, pidnsInitPath, targetWorkerPath, runtimeExecutable, ...readOnlyPaths].map(async (file, index) => {
      try {
        const [resolved, metadata] = await Promise.all([realpath(file), stat(file)]);
        if (!metadata.isFile()) return false;
        if (index === 0 || index === 3) {
          return resolved === file && Boolean(metadata.mode & 0o111)
            ? { source: resolved, destination: file }
            : false;
        }
        const trustedSource = resolved === file && isTrustedSourceFile(file);
        const sharedLibrary = /^\/(?:lib|lib64|usr\/lib|usr\/lib64)(?:\/|$)/.test(resolved) &&
          /(?:\.so(?:\.\d+)*)$/.test(path.basename(file));
        const loaderAlias = resolved !== file &&
          /^\/(?:lib|lib64|usr\/lib|usr\/lib64)(?:\/|$)/.test(file) &&
          /ld-linux[^/]*\.so(?:\.\d+)*$/.test(path.basename(file)) &&
          /ld-linux[^/]*\.so(?:\.\d+)*$/.test(path.basename(resolved));
        return trustedSource || sharedLibrary || loaderAlias
          ? { source: resolved, destination: file }
          : false;
      } catch {
        return false;
      }
    }));
  const readOnlyFilesAreValid = Array.isArray(readonlyMountResults) &&
    readonlyMountResults.every(Boolean);
  const readOnlyMounts = readOnlyFilesAreValid ? readonlyMountResults.slice(4) : [];
  const runRootOwnershipValid = typeof runRoot === "string" &&
    typeof profileRoot === "string" &&
    typeof projectRoot === "string" &&
    await verifyOwnedRunRoot(runRoot, profileRoot, projectRoot);
  if (
    typeof bubblewrapPath !== "string" ||
    !path.isAbsolute(bubblewrapPath) ||
    !Array.isArray(bubblewrapArgs) ||
    !readOnlyFilesAreValid ||
    typeof pidnsInitPath !== "string" ||
    !path.isAbsolute(pidnsInitPath) ||
    typeof targetWorkerPath !== "string" ||
    !path.isAbsolute(targetWorkerPath) ||
    !isTrustedSourceFile(targetWorkerPath) ||
    !Array.isArray(targetArgs) ||
    targetArgs.some((argument) => typeof argument !== "string" || argument.includes("\0")) ||
    typeof nodePath !== "string" ||
    !path.isAbsolute(nodePath) ||
    typeof runRoot !== "string" ||
    !path.isAbsolute(runRoot) ||
    typeof projectRoot !== "string" ||
    !path.isAbsolute(projectRoot) ||
    typeof runtimeExecutable !== "string" ||
    !path.isAbsolute(runtimeExecutable) ||
    typeof profileRoot !== "string" ||
    !path.isAbsolute(profileRoot) ||
    path.resolve(runRoot) !== runRoot ||
    runRoot === path.parse(runRoot).root ||
    !/^[A-Za-z0-9-]{1,128}$/.test(path.basename(runRoot)) ||
    profileRoot !== path.join(runRoot, "profile") ||
    projectRoot !== path.join(profileRoot, "project") ||
    !namespaceMarkerPath.startsWith(`${runRoot}${path.sep}`) ||
    !runRootOwnershipValid ||
    readOnlyPaths.some((file) =>
      typeof file !== "string" ||
      !path.isAbsolute(file) ||
      path.resolve(file) !== file ||
      file === path.parse(file).root) ||
    !path.isAbsolute(namespaceMarkerPath) ||
    !validateBubblewrapArgs(bubblewrapArgs, {
      markerPath: namespaceMarkerPath,
      nodePath,
      pidnsInitPath,
      targetWorkerPath,
      targetArgs,
      runRoot,
      profileRoot,
      projectRoot,
      readOnlyMounts,
      runtimeExecutable,
    }) ||
    !Number.isInteger(timeoutMs) ||
    timeoutMs < 1 ||
    !Number.isInteger(markerStartupMs) ||
    markerStartupMs < 1
  ) {
    throw new TypeError("invalid PID namespace run configuration");
  }
  const parentNamespaceId = await readlink("/proc/self/ns/pid").catch(() => undefined);
  const child = spawnImpl(bubblewrapPath, bubblewrapArgs, {
    env,
    detached: true,
    stdio: ["pipe", "ignore", "pipe"],
  });
  let spawnError;
  let bubblewrapDiagnostic = "";
  child.stderr?.on("data", (chunk) => {
    if (bubblewrapDiagnostic.length < 4096) {
      bubblewrapDiagnostic += chunk.toString("utf8").slice(0, 4096 - bubblewrapDiagnostic.length);
    }
  });
  const closed = new Promise((resolve) => {
    child.once("error", (error) => {
      spawnError = error;
      resolve({ code: null, signal: null });
    });
    child.once("close", (code, signal) => resolve({ code, signal }));
  });
  const startIdentity = await processStartIdentity(child.pid);
  await evidence?.append({
    phase: "runtime_start",
    state: startIdentity ? "STARTED" : "UNKNOWN",
    details: { pid: child.pid, processStartIdentity: startIdentity ?? -1 },
  }).catch(() => {});
  const markerPromise = readNamespaceMarker(
    namespaceMarkerPath,
    closed,
    Math.min(timeoutMs, markerStartupMs),
  );
  let markerStartupFailed = false;
  const markerFailure = markerPromise.then(
    () => new Promise(() => {}),
    () => {
      markerStartupFailed = true;
      try {
        child.stdin.write('{"command":"terminate"}\n');
        child.stdin.end();
      } catch {
        // Missing startup identity remains UNKNOWN.
      }
      return { code: null, signal: "MARKER_STARTUP_FAILED" };
    },
  );
  let timedOut = false;
  let timer;
  const deadline = new Promise((resolve) => {
    timer = setTimeout(() => {
      timedOut = true;
      try {
        child.stdin.write('{"command":"terminate"}\n');
        child.stdin.end();
      } catch {
        // A closed pipe is recorded by the process and namespace checks below.
      }
      resolve({ code: null, signal: "TIMEOUT" });
    }, timeoutMs);
    timer.unref?.();
  });
  let exit = await Promise.race([closed, deadline, markerFailure]);
  clearTimeout(timer);
  let marker;
  try {
    marker = await markerPromise;
  } catch {
    marker = undefined;
  }
  let namespaceIdentityVerified = Boolean(
    marker?.namespaceId &&
    marker.namespaceId !== parentNamespaceId &&
    marker.pidNamespaceInitPid === 1,
  );
  if (marker) {
    await evidence?.append({
      phase: "runtime_start",
      state: namespaceIdentityVerified ? "OBSERVED" : "UNKNOWN",
      details: { namespaceId: marker.namespaceId, reasonCode: namespaceIdentityVerified ? "PID_NAMESPACE_CONFIRMED" : "PID_NAMESPACE_NOT_ISOLATED" },
    }).catch(() => {});
  }
  if (timedOut || markerStartupFailed) {
    await evidence?.append({
      phase: "runtime_termination",
      state: "STARTED",
      details: {
        reasonCode: timedOut ? "EXECUTION_TIMEOUT" : "NAMESPACE_MARKER_STARTUP_FAILED",
        signal: "SIGTERM",
      },
    }).catch(() => {});
    await Promise.race([
      closed,
      wait(graceMs + killWaitMs).then(async () => {
        // ChildProcess still owns this unreaped direct child PID. Do not signal
        // a namespace member discovered by an untrusted post-exit PID lookup.
        if (startIdentity) await signalOwnedChild(child, startIdentity, "SIGKILL");
      }),
    ]);
  }
  const closeObserved = !spawnError && exit.signal !== "TIMEOUT"
    ? { code: exit.code, signal: exit.signal }
    : await Promise.race([closed, wait(graceMs + killWaitMs).then(() => undefined)]);
  const childClosed = Boolean(closeObserved);
  if ((timedOut || markerStartupFailed) && childClosed) {
    exit = closeObserved;
    const terminationDetails = {
      reasonCode: "BOUNDED_TERMINATION_CONFIRMED",
      signal: exit.signal ?? "SIGTERM",
    };
    if (Number.isInteger(exit.code) && exit.code >= 0) terminationDetails.exitCode = exit.code;
    await evidence?.append({
      phase: "runtime_termination",
      state: "OBSERVED",
      details: terminationDetails,
    }).catch(() => {});
  } else if (timedOut || markerStartupFailed) {
    await evidence?.append({
      phase: "runtime_termination",
      state: "UNKNOWN",
      details: { reasonCode: "PROCESS_CLOSE_NOT_OBSERVED" },
    }).catch(() => {});
  }
  if (marker && !namespaceIdentityVerified && !childClosed) {
    try {
      child.stdin.write('{"command":"terminate"}\n');
      child.stdin.end();
    } catch {
      // Identity mismatch remains UNKNOWN; never signal a host PID by lookup.
    }
  }
  if (childClosed && marker?.namespaceId) {
    try {
      const finalMarker = JSON.parse(await readFile(namespaceMarkerPath, "utf8"));
      if (
        finalMarker.schemaVersion === "runtime-validation-pidns/v1" &&
        finalMarker.namespaceId === marker.namespaceId
      ) marker = finalMarker;
    } catch {
      // A missing final status is not treated as proof of cleanup.
    }
  }
  namespaceIdentityVerified = Boolean(
    namespaceIdentityVerified &&
    marker?.namespaceId &&
    marker.namespaceId !== parentNamespaceId &&
    marker.pidNamespaceInitPid === 1,
  );
  if (!childClosed && startIdentity) {
    // The still-owned direct bubblewrap child is safe to target through its
    // ChildProcess handle. Descendant PIDs are never signalled from the host.
    await signalOwnedChild(child, startIdentity, "SIGKILL");
  }
  const noProcessCreated = spawnError?.code === "ENOENT";
  const startupDiagnosticCode = !marker && childClosed && !noProcessCreated
    ? classifyBubblewrapDiagnostic(bubblewrapDiagnostic)
    : undefined;
  const processInspection = noProcessCreated
    ? { outcome: "COMPLETE", members: [], reasonCode: "PROCESS_NEVER_STARTED" }
    : namespaceIdentityVerified
    ? await inspectNamespaceStable(inspectNamespace, marker.namespaceId)
    : { outcome: "UNKNOWN", members: [], reasonCode: "NAMESPACE_ID_UNAVAILABLE" };
  const processCleanupOutcome = noProcessCreated
    ? "COMPLETE"
    : processInspection.outcome === "FAILED" || marker?.processCleanupOutcome === "FAILED"
      ? "FAILED"
      : namespaceIdentityVerified && processInspection.outcome === "COMPLETE" && childClosed
        ? "COMPLETE"
        : "UNKNOWN";
  const cleanupReasonCode = processCleanupOutcome === "COMPLETE"
    ? noProcessCreated
      ? "PROCESS_NEVER_STARTED"
      : "CHILD_CLOSED_AND_NAMESPACE_EMPTY"
    : marker?.processCleanupOutcome === "FAILED"
      ? marker.cleanupDetail ?? "NAMESPACE_INIT_CLEANUP_FAILED"
      : processInspection.reasonCode;
  await evidence?.append({
    phase: "cleanup",
    state: processCleanupOutcome === "COMPLETE"
      ? "SUCCEEDED"
      : processCleanupOutcome === "FAILED"
        ? "FAILED"
        : "UNKNOWN",
    details: {
      reasonCode: cleanupReasonCode ?? "PROCESS_INSPECTION_UNKNOWN",
      namespaceId: marker?.namespaceId,
    },
  }).catch(() => {});
  if (startupDiagnosticCode) {
    await evidence?.append({
      phase: "runner_failure",
      state: "FAILED",
      details: { reasonCode: startupDiagnosticCode },
    }).catch(() => {});
  }
  const targetExitCode = Number.isInteger(marker?.targetExitCode)
    ? marker.targetExitCode
    : exit.code;
  const targetSignal = typeof marker?.targetSignal === "string"
    ? marker.targetSignal
    : exit.signal;
  const runtimeOutcome = spawnError
    ? "STARTUP_FAILED"
    : timedOut
      ? "UNEXPECTED_EXIT"
      : markerStartupFailed
        ? "STARTUP_FAILED"
      : marker?.cleanupReasonCode === "TARGET_START_FAILED"
        ? "STARTUP_FAILED"
        : Number.isInteger(targetExitCode) && targetExitCode === 0
          ? "TERMINATED"
          : Number.isInteger(targetExitCode)
            ? "UNEXPECTED_EXIT"
            : "UNKNOWN";
  return {
    runtimeOutcome,
    code: targetExitCode,
    signal: targetSignal,
    supervisorExitCode: exit.code,
    terminationReasonCode: timedOut ? "EXECUTION_TIMEOUT" : undefined,
    reasonCode: spawnError?.code === "ENOENT"
      ? "BWRAP_NOT_FOUND"
      : timedOut
        ? "EXECUTION_TIMEOUT"
        : markerStartupFailed
          ? "NAMESPACE_MARKER_STARTUP_FAILED"
        : exit.code === 0
          ? "NORMAL_EXIT"
          : "NONZERO_EXIT",
    processCleanupOutcome,
    cleanupReasonCode,
    namespaceId: marker?.namespaceId ?? null,
    namespaceInitProcessCleanupOutcome: marker?.processCleanupOutcome ?? "UNKNOWN",
    childPid: child.pid,
    childStartIdentity: startIdentity ?? null,
    startupDiagnosticCode,
  };
}

async function readNamespaceMarker(markerPath, closed, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const marker = JSON.parse(await readFile(markerPath, "utf8"));
      if (marker.schemaVersion === "runtime-validation-pidns/v1" &&
          PID_NAMESPACE_ID.test(marker.namespaceId) &&
          marker.pidNamespaceInitPid === 1) {
        return marker;
      }
    } catch {
      // Marker can be absent until the trusted namespace init starts.
    }
    if (await Promise.race([closed.then(() => true), wait(10).then(() => false)])) {
      throw new Error("process exited before namespace marker was available");
    }
  }
  throw new Error("namespace marker startup deadline expired");
}
