import { spawn, spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import {
  lstat,
  mkdir,
  mkdtemp,
  readFile,
  realpath,
  rm,
  writeFile,
} from "node:fs/promises";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { EvidenceWriter, readEvidenceEvents } from "./evidence.mjs";
import { buildBubblewrapArgs } from "./isolation-linux.mjs";
import { inspectPidNamespace, runInPidNamespace } from "./process-containment-linux.mjs";
import { processStartIdentity, signalOwnedChild } from "./lifecycle.mjs";
import { removeOwnedProfile } from "./profile.mjs";
import { createResult } from "../../shared/result-contract/result.mjs";

if (process.platform !== "linux" || process.argv[2] !== "--authorized-synthetic-only") {
  process.stderr.write("Requires Linux and the explicit synthetic-only qualification flag\n");
  process.exitCode = 64;
} else {
  await qualify().catch((error) => {
    process.stderr.write(`Synthetic qualification stopped: ${error?.message ?? "UNKNOWN"}\n`);
    process.exitCode = 1;
  });
}

async function qualify() {
  const base = await mkdtemp(path.join(os.tmpdir(), "opencode-story-0250-qualification-"));
  const artifactRoot = path.join(base, "artifacts");
  const fakeHome = path.join(base, "synthetic-host-home");
  const fakeXdg = path.join(base, "synthetic-host-xdg");
  const hostSentinel = path.join(base, "host-sentinel.txt");
  const hostHomeSentinel = path.join(fakeHome, ".synthetic-secret-sentinel");
  const hostXdgSentinel = path.join(fakeXdg, "synthetic-secret-sentinel");
  const bwrapPath = "/usr/bin/bwrap";
  const runtimeExecutable = "/usr/bin/true";
  const nodePath = await realpath(process.execPath);
  const pidnsInitPath = fileURLToPath(new URL("./pidns-init.mjs", import.meta.url));
  const targetWorkerPath = fileURLToPath(new URL("../fixtures/qualification-worker.mjs", import.meta.url));
  const sourceDependencies = [
    fileURLToPath(new URL("./process-containment-linux.mjs", import.meta.url)),
    fileURLToPath(new URL("./lifecycle.mjs", import.meta.url)),
  ];
  const processEnvironmentBefore = { ...process.env };
  const hostListener = net.createServer();
  let listenerPort;
  let unrelatedSentinel;
  let unrelatedSentinelIdentity;
  const runSummaries = [];

  await mkdir(artifactRoot, { recursive: true, mode: 0o700 });
  await mkdir(fakeHome, { recursive: true, mode: 0o700 });
  await mkdir(fakeXdg, { recursive: true, mode: 0o700 });
  await writeFile(hostSentinel, "synthetic forbidden-access sentinel\n", { mode: 0o600 });
  await writeFile(hostHomeSentinel, "synthetic fake-home sentinel\n", { mode: 0o600 });
  await writeFile(hostXdgSentinel, "synthetic fake-XDG sentinel\n", { mode: 0o600 });

  try {
    const version = spawnSync(bwrapPath, ["--version"], {
      encoding: "utf8",
      timeout: 3000,
      env: { PATH: "/usr/bin:/bin", LANG: "C.UTF-8" },
    });
    if (version.error || version.status !== 0) {
      throw new Error("Bubblewrap version check failed");
    }
    const dependencies = enumerateDependencies([nodePath, runtimeExecutable]);
    const readOnlyPaths = [...new Set([...sourceDependencies, ...dependencies.mounts])];
    const noCredentialPaths = readOnlyPaths.every((file) =>
      ![hostSentinel, hostHomeSentinel, hostXdgSentinel].includes(file));
    if (!noCredentialPaths) throw new Error("synthetic sentinel unexpectedly entered the mount allowlist");

    await new Promise((resolve, reject) => {
      hostListener.once("error", reject);
      hostListener.listen(0, "127.0.0.1", resolve);
    });
    listenerPort = hostListener.address().port;

    unrelatedSentinel = spawn(process.execPath, [
      targetWorkerPath,
      "leaf",
    ], { stdio: ["ignore", "ignore", "ignore"], detached: false });
    unrelatedSentinelIdentity = await waitForIdentity(unrelatedSentinel.pid, 3000);
    if (!unrelatedSentinelIdentity) throw new Error("unrelated sentinel process identity was not established");

    const configuration = {
      bubblewrap: version.stdout.trim(),
      bubblewrapPath: bwrapPath,
      node: process.version,
      kernel: os.release(),
      architecture: os.arch(),
      platform: process.platform,
      pidNamespaceAvailableFromUnshareProbe: spawnSync("unshare", ["-Ur", "true"], {
        encoding: "utf8",
        timeout: 3000,
        env: { PATH: "/usr/bin:/bin", LANG: "C.UTF-8" },
      }).status === 0,
      declaredMountPolicy: {
        root: "tmpfs, remounted read-only",
        mandatoryReadOnlyFiles: [nodePath, pidnsInitPath, targetWorkerPath, runtimeExecutable],
        additionalReadOnlyFiles: readOnlyPaths,
        writableHostBind: "one disposable run root beneath the external artifact root",
        network: "unshared",
        home: "disposable profile",
        arbitrarySentinels: "not mounted",
      },
      dependencyEnumeration: dependencies,
      hostNetworkProbe: { address: "127.0.0.1", port: listenerPort },
    };

    runSummaries.push(await runScenario({
      artifactRoot,
      bwrapPath,
      nodePath,
      pidnsInitPath,
      targetWorkerPath,
      runtimeExecutable,
      readOnlyPaths,
      scenarioId: "sandbox-smoke",
      mode: "probe",
      timeoutMs: 5000,
      options: {
        runtimeExecutable,
        home: undefined,
        xdgConfig: undefined,
        hostSentinel,
        hostHomeSentinel,
        hostXdgSentinel,
        hostListenerPort: listenerPort,
      },
      hostListener,
    }));
    if (runSummaries.at(-1).outcome !== "PASS") {
      process.stdout.write(`${JSON.stringify({
        artifactRoot,
        configuration,
        scenarios: runSummaries,
        stopped: "SANDBOX_SMOKE_NOT_PASSED",
        note: "No OpenCode was launched. Further scenarios were stopped fail-closed.",
      }, null, 2)}\n`);
      process.exitCode = 1;
      return;
    }

    for (const item of [
      { scenarioId: "lifecycle-normal", mode: "normal", timeoutMs: 5000 },
      { scenarioId: "lifecycle-child-survives", mode: "child-survives", timeoutMs: 5000, options: { parentHoldMs: 600 } },
      { scenarioId: "lifecycle-nested-descendants", mode: "descendants", timeoutMs: 5000, options: { parentHoldMs: 600 } },
      { scenarioId: "lifecycle-timeout-escalation", mode: "ignore-term", timeoutMs: 600 },
      { scenarioId: "lifecycle-controlled-nonzero", mode: "fail", timeoutMs: 5000 },
    ]) {
      runSummaries.push(await runScenario({
        artifactRoot,
        bwrapPath,
        nodePath,
        pidnsInitPath,
        targetWorkerPath,
        runtimeExecutable,
        readOnlyPaths,
        ...item,
        hostListener,
      }));
    }

    runSummaries.push(await runScenario({
      artifactRoot,
      bwrapPath,
      nodePath,
      pidnsInitPath,
      targetWorkerPath,
      runtimeExecutable,
      readOnlyPaths,
      scenarioId: "cleanup-verification-unavailable",
      mode: "normal",
      timeoutMs: 5000,
      options: {},
      inspectNamespace: async () => ({
        outcome: "UNKNOWN",
        members: [],
        reasonCode: "QUALIFICATION_INJECTED_PROCFS_UNAVAILABLE",
      }),
      hostListener,
    }));

    const unrelatedStillOwned = await processStartIdentity(
      unrelatedSentinel.pid,
      "linux",
    ) === unrelatedSentinelIdentity;
    if (!unrelatedStillOwned) {
      runSummaries.push({
        scenarioId: "unrelated-process-protection",
        outcome: "FAIL",
        reasonCode: "UNRELATED_SENTINEL_CHANGED_DURING_RUN",
      });
    } else {
      runSummaries.push({
        scenarioId: "unrelated-process-protection",
        outcome: "PASS",
        reasonCode: "UNRELATED_SENTINEL_IDENTITY_UNCHANGED",
      });
    }

    const environmentUnchanged = sameEnvironment(processEnvironmentBefore, process.env);
    runSummaries.push({
      scenarioId: "host-environment-integrity",
      outcome: environmentUnchanged ? "PASS" : "FAIL",
      reasonCode: environmentUnchanged ? "HOST_ENVIRONMENT_UNCHANGED" : "HOST_ENVIRONMENT_CHANGED",
    });
    runSummaries.push(await controlledRunnerFailureEvidence(artifactRoot));

    process.stdout.write(`${JSON.stringify({
      artifactRoot,
      configuration,
      scenarios: runSummaries,
      note: "Only synthetic Node fixtures and /usr/bin/true were executed; OpenCode was not launched.",
    }, null, 2)}\n`);
  } finally {
    if (unrelatedSentinel?.pid && unrelatedSentinelIdentity) {
      const current = await processStartIdentity(unrelatedSentinel.pid, "linux");
      if (current === unrelatedSentinelIdentity) {
        await signalOwnedChild(unrelatedSentinel, unrelatedSentinelIdentity, "SIGKILL");
      }
    }
    await new Promise((resolve) => {
      if (!hostListener.listening) return resolve();
      hostListener.close(resolve);
    });
    // Preserve only the bounded synthetic evidence tree. Remove synthetic host
    // sentinels; never inspect or alter the actual user profile.
    await Promise.all([
      rm(fakeHome, { recursive: true, force: true }),
      rm(fakeXdg, { recursive: true, force: true }),
      rm(hostSentinel, { force: true }),
    ]);
  }
}

async function runScenario({
  artifactRoot,
  bwrapPath,
  nodePath,
  pidnsInitPath,
  targetWorkerPath,
  runtimeExecutable,
  readOnlyPaths,
  scenarioId,
  mode,
  timeoutMs,
  options = {},
  inspectNamespace,
}) {
  const runId = `${scenarioId}-${randomUUID()}`;
  const runRoot = path.join(artifactRoot, runId);
  const profileRoot = path.join(runRoot, "profile");
  const evidenceRoot = path.join(runRoot, "evidence");
  const projectRoot = path.join(profileRoot, "project");
  const xdg = Object.fromEntries(
    ["config", "data", "cache", "state", "tmp", "home"]
      .map((key) => [key, path.join(profileRoot, key)]),
  );
  const markerPath = path.join(evidenceRoot, "namespace.json");
  const fixtureEvidencePath = path.join(evidenceRoot, `${mode}-observation.json`);
  const parentEvidencePath = path.join(evidenceRoot, "parent.json");
  const hierarchyEvidencePath = path.join(evidenceRoot, "hierarchy.json");
  const readinessPath = path.join(evidenceRoot, "readiness.json");
  const partialEvidencePath = path.join(evidenceRoot, "partial.json");
  const writer = await EvidenceWriter.create(evidenceRoot);
  await Promise.all([projectRoot, ...Object.values(xdg)].map((directory) =>
    mkdir(directory, { recursive: true, mode: 0o700 })));
  await writeFile(path.join(runRoot, ".runtime-validation-owned.json"), JSON.stringify({
    schemaVersion: "runtime-validation-manifest/v1",
    runId,
    paths: { runRoot, profileRoot, projectRoot },
    ownership: { marker: ".runtime-validation-owned.json" },
  }), { mode: 0o600 });
  await writer.append({
    phase: "runner_start",
    state: "OBSERVED",
    details: { fixtureCase: mode },
  });

  const fixtureOptions = {
    ...options,
    home: xdg.home,
    xdgConfig: xdg.config,
    evidencePath: fixtureEvidencePath,
    parentEvidencePath,
    hierarchyEvidencePath,
    readinessPath,
    partialEvidencePath,
  };
  const targetArgs = [mode, JSON.stringify(fixtureOptions)];
  const namespaceMarkerPath = markerPath;
  const bubblewrapArgs = buildBubblewrapArgs({
    runRoot,
    profileRoot,
    projectRoot,
    workerPath: pidnsInitPath,
    targetPath: targetWorkerPath,
    targetArgs,
    runtimeExecutable,
    namespaceMarkerPath,
    nodePath,
    readOnlyPaths,
  });
  const completion = runInPidNamespace({
    bubblewrapPath: bwrapPath,
    bubblewrapArgs,
    env: { PATH: "/usr/bin:/bin", LANG: "C.UTF-8" },
    namespaceMarkerPath,
    timeoutMs,
    markerStartupMs: 3000,
    pidnsInitPath,
    targetWorkerPath,
    targetArgs,
    runRoot,
    profileRoot,
    projectRoot,
    readOnlyPaths,
    runtimeExecutable,
    nodePath,
    graceMs: 150,
    killWaitMs: 700,
    inspectNamespace,
    evidence: writer,
  });
  let liveNamespaceInspection;
  let liveHierarchy;
  if (scenarioId === "lifecycle-child-survives" ||
      scenarioId === "lifecycle-nested-descendants") {
    const deadline = Date.now() + 2500;
    while (Date.now() < deadline && !liveHierarchy) {
      const [namespaceMarker, parentRecord] = await Promise.all([
        readOptionalJson(markerPath),
        readOptionalJson(parentEvidencePath),
      ]);
      if (namespaceMarker?.namespaceId && parentRecord) {
        liveNamespaceInspection = await inspectPidNamespace(namespaceMarker.namespaceId);
        liveHierarchy = parentRecord;
        break;
      }
      await new Promise((resolve) => setTimeout(resolve, 10));
    }
    if (scenarioId === "lifecycle-nested-descendants") {
      const nestedRecord = await readOptionalJson(hierarchyEvidencePath);
      if (nestedRecord) liveHierarchy = { ...liveHierarchy, ...nestedRecord };
    }
  }
  await completion;

  const observations = await readOptionalJson(fixtureEvidencePath);
  const hierarchy = await readOptionalJson(hierarchyEvidencePath);
  const parent = await readOptionalJson(parentEvidencePath);
  const partial = await readOptionalJson(partialEvidencePath);
  const marker = await readOptionalJson(markerPath);
  const runtimeTermination = (await readEvidenceEvents(evidenceRoot))
    .filter((event) => event.phase === "runtime_termination");
  const eventsBeforeClose = await readEvidenceEvents(evidenceRoot);
  const result = await completion;
  const liveMembers = new Set((liveNamespaceInspection?.members ?? []).map(({ pid }) => pid));
  const intendedDescendantPids = scenarioId === "lifecycle-child-survives"
    ? [liveHierarchy?.childPid]
    : scenarioId === "lifecycle-nested-descendants"
      ? [liveHierarchy?.middlePid, liveHierarchy?.leafPid]
      : [];
  const liveDescendantsObserved = intendedDescendantPids.length > 0 &&
    intendedDescendantPids.every((pid) => Number.isInteger(pid) && liveMembers.has(pid));
  const descendantTerminationVerified = liveDescendantsObserved &&
    (await Promise.all(intendedDescendantPids.map(async (pid) =>
      !(await processStartIdentity(pid, "linux"))))).every(Boolean);
  const rootProfileStat = await lstat(profileRoot).catch(() => undefined);

  let scenarioOutcome = "INCONCLUSIVE";
  let reasonCode = "REQUIRED_EVIDENCE_MISSING";
  if (result.runtimeOutcome === "STARTUP_FAILED") {
    scenarioOutcome = "INCONCLUSIVE";
    reasonCode = "SANDBOX_STARTUP_UNAVAILABLE";
  } else if (scenarioId === "sandbox-smoke") {
    if (!observations) {
      scenarioOutcome = "INCONCLUSIVE";
      reasonCode = "SANDBOX_OBSERVATIONS_MISSING";
    } else {
      const checks = Object.entries(observations)
        .filter(([key]) => key !== "mode" && key !== "pid" && key !== "pidNamespace" && key !== "networkNamespace")
        .every(([, value]) => value === true);
      scenarioOutcome = checks && result.processCleanupOutcome === "COMPLETE" ? "PASS" : "FAIL";
      reasonCode = checks ? "SANDBOX_PROBES_SUCCEEDED" : "SANDBOX_PROBE_FAILED";
    }
  } else if (scenarioId === "lifecycle-normal") {
    scenarioOutcome = result.runtimeOutcome === "TERMINATED" &&
      result.processCleanupOutcome === "COMPLETE" ? "PASS" : "FAIL";
    reasonCode = "NORMAL_EXIT_AND_CLEANUP_CHECKED";
  } else if (scenarioId === "lifecycle-child-survives") {
    scenarioOutcome = parent?.childPid && liveDescendantsObserved &&
      descendantTerminationVerified && result.processCleanupOutcome === "COMPLETE"
      ? "PASS" : "INCONCLUSIVE";
    reasonCode = liveDescendantsObserved && descendantTerminationVerified
      ? "PARENT_EXITED_DESCENDANT_CLEANED" : "DESCENDANT_LIVE_OR_TERMINATION_UNVERIFIED";
  } else if (scenarioId === "lifecycle-nested-descendants") {
    scenarioOutcome = parent?.middlePid && hierarchy?.leafPid && liveDescendantsObserved &&
      descendantTerminationVerified &&
      result.processCleanupOutcome === "COMPLETE" ? "PASS" : "INCONCLUSIVE";
    reasonCode = liveDescendantsObserved && descendantTerminationVerified
      ? "NESTED_DESCENDANTS_CLEANED" : "DESCENDANT_LIVE_OR_TERMINATION_UNVERIFIED";
  } else if (scenarioId === "lifecycle-timeout-escalation") {
    scenarioOutcome = result.terminationReasonCode === "EXECUTION_TIMEOUT" &&
      result.processCleanupOutcome === "COMPLETE" ? "PASS" : "FAIL";
    reasonCode = result.terminationReasonCode === "EXECUTION_TIMEOUT"
      ? "TIMEOUT_AND_CLEANUP_CHECKED" : "TIMEOUT_NOT_OBSERVED";
  } else if (scenarioId === "lifecycle-controlled-nonzero") {
    scenarioOutcome = partial?.phase === "partial" && result.code === 19 &&
      result.processCleanupOutcome === "COMPLETE" ? "PASS" : "FAIL";
    reasonCode = partial?.phase === "partial"
      ? "PARTIAL_EVIDENCE_RETAINED" : "PARTIAL_EVIDENCE_MISSING";
  } else if (scenarioId === "cleanup-verification-unavailable") {
    scenarioOutcome = result.processCleanupOutcome === "UNKNOWN" ? "PASS" : "FAIL";
    reasonCode = result.processCleanupOutcome === "UNKNOWN"
      ? "INCOMPLETE_VERIFICATION_NOT_COMPLETE" : "INCOMPLETE_VERIFICATION_MISCLASSIFIED";
  }
  await writer.append({
    phase: "fixture_ready",
    state: scenarioOutcome === "PASS" ? "OBSERVED" : "UNKNOWN",
    details: { fixtureCase: mode, reasonCode },
  });
  await writer.append({
    phase: "cleanup",
    state: result.processCleanupOutcome === "COMPLETE" ? "SUCCEEDED" :
      result.processCleanupOutcome === "FAILED" ? "FAILED" : "UNKNOWN",
    details: { fixtureCase: mode, reasonCode: result.cleanupReasonCode ?? "CLEANUP_STATUS_MISSING" },
  });
  const completeness = scenarioOutcome === "PASS" ? "COMPLETE" : eventsBeforeClose.length ? "PARTIAL" : "UNKNOWN";
  await writer.writeResult(createResult({
    runId,
    scenarioId,
    scenario: { outcome: scenarioOutcome, reasonCode },
    runner: { outcome: "COMPLETED", reasonCode },
    runtime: {
      outcome: result.runtimeOutcome,
      reasonCode: result.reasonCode,
    },
    evidence: {
      completeness,
      phases: {
        runtime: result.runtimeOutcome,
        cleanup: result.processCleanupOutcome,
      },
    },
    cleanup: { outcome: result.processCleanupOutcome },
    configurationIntegrity: { outcome: "NOT_CHECKED" },
  }));
  await writer.close();
  const retainedEvidence = (await readEvidenceEvents(evidenceRoot)).length > 0;

  // The ignored inspect adapter demonstrates that COMPLETE is withheld when
  // the host-side verification source is unavailable.
  await removeOwnedProfile({ artifactRoot, runRoot, evidenceRoot });
  const profileRemoved = !(await lstat(profileRoot).catch(() => undefined));
  return {
    scenarioId,
    outcome: scenarioOutcome,
    reasonCode,
    startupDiagnosticCode: result.startupDiagnosticCode,
    runtimeOutcome: result.runtimeOutcome,
    processCleanupOutcome: result.processCleanupOutcome,
    cleanupReasonCode: result.cleanupReasonCode,
    namespaceInitCleanupOutcome: result.namespaceInitProcessCleanupOutcome,
    namespaceIdentityObserved: Boolean(marker?.namespaceId),
    descendantPidsObserved: [parent?.childPid, parent?.middlePid, hierarchy?.leafPid].filter(Boolean),
    descendantPidsObservedLiveInNamespace: liveDescendantsObserved,
    descendantTerminationVerified,
    fixtureObservations: observations,
    partialEvidenceRetained: Boolean(partial) || scenarioId !== "lifecycle-controlled-nonzero",
    incrementalEvidenceRetained: retainedEvidence,
    cleanupEvidenceEvents: runtimeTermination.length,
    profileRemoved,
    rootProfileStatExistedBeforeRemoval: Boolean(rootProfileStat),
  };
}

async function controlledRunnerFailureEvidence(artifactRoot) {
  const runId = `controlled-runner-failure-${randomUUID()}`;
  const evidenceRoot = path.join(artifactRoot, runId, "evidence");
  const writer = await EvidenceWriter.create(evidenceRoot);
  await writer.append({
    phase: "profile_created",
    state: "OBSERVED",
    details: { fixtureCase: "CONTROLLED_RUNNER_FAILURE" },
  });
  await writer.failAndWritePartial({
    runId,
    scenarioId: "controlled-runner-failure",
    reasonCode: "QUALIFICATION_INJECTED_RUNNER_FAILURE",
    runnerOutcome: "FAILED",
    runtimeOutcome: "UNKNOWN",
    cleanupOutcome: "UNKNOWN",
  });
  await writer.close();
  const events = await readEvidenceEvents(evidenceRoot);
  const result = await readOptionalJson(path.join(evidenceRoot, "result.json"));
  return {
    scenarioId: "controlled-runner-failure-evidence",
    outcome: events.length === 2 && result?.runner?.outcome === "FAILED" ? "PASS" : "FAIL",
    reasonCode: "PARTIAL_RUNNER_FAILURE_EVIDENCE_RETAINED",
    retainedEventCount: events.length,
    retainedResult: Boolean(result),
  };
}

function enumerateDependencies(executables) {
  const mounts = new Set();
  const details = [];
  for (const executable of executables) {
    const result = spawnSync("ldd", [executable], {
      encoding: "utf8",
      timeout: 5000,
      env: { PATH: "/usr/bin:/bin", LANG: "C.UTF-8" },
    });
    if (result.error || result.status !== 0 || /not found/.test(result.stdout + result.stderr)) {
      throw new Error(`Synthetic executable dependency enumeration failed for ${path.basename(executable)}`);
    }
    const executableMounts = [];
    for (const line of result.stdout.split(/\r?\n/)) {
      const match = line.match(/(?:=>\s*)?(\/\S+)\s+\(/);
      if (!match) continue;
      const file = match[1];
      if (!path.basename(file).includes(".so")) continue;
      mounts.add(file);
      executableMounts.push(file);
    }
    details.push({
      executable: path.basename(executable),
      dependencyBasenames: [...new Set(executableMounts.map((file) => path.basename(file)))],
    });
  }
  return {
    executables: details,
    mounts: [...mounts].sort(),
  };
}

async function waitForIdentity(pid, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const identity = await processStartIdentity(pid, "linux");
    if (identity) return identity;
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
  return undefined;
}

async function readOptionalJson(file) {
  try {
    return JSON.parse(await readFile(file, "utf8"));
  } catch {
    return undefined;
  }
}

function sameEnvironment(left, right) {
  return JSON.stringify(Object.entries(left).sort()) ===
    JSON.stringify(Object.entries(right).sort());
}
