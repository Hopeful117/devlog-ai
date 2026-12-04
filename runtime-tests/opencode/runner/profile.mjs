import { createHash, randomUUID } from "node:crypto";
import { access, lstat, mkdir, readFile, realpath, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { buildOpenCodeConfig, serializeOpenCodeConfig } from "./config.mjs";

const MARKER = ".runtime-validation-owned.json";

export function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

export async function assertExternalArtifactRoot(root, checkoutRoot) {
  if (!path.isAbsolute(root) || !path.isAbsolute(checkoutRoot)) {
    throw new TypeError("artifact and checkout roots must be absolute");
  }
  const resolvedCheckout = await realpath(checkoutRoot);
  const requestedRoot = path.resolve(root);
  if (
    requestedRoot === resolvedCheckout ||
    requestedRoot.startsWith(`${resolvedCheckout}${path.sep}`) ||
    resolvedCheckout.startsWith(`${requestedRoot}${path.sep}`)
  ) {
    throw new Error("artifact root must be outside the tracked checkout");
  }
  let existingAncestor = requestedRoot;
  while (true) {
    try {
      await access(existingAncestor);
      break;
    } catch (error) {
      if (error?.code !== "ENOENT") throw error;
      const parent = path.dirname(existingAncestor);
      if (parent === existingAncestor) throw error;
      existingAncestor = parent;
    }
  }
  const resolvedAncestor = await realpath(existingAncestor);
  if (
    resolvedAncestor === resolvedCheckout ||
    resolvedAncestor.startsWith(`${resolvedCheckout}${path.sep}`)
  ) {
    throw new Error("artifact root must be outside the tracked checkout");
  }
  await mkdir(requestedRoot, { recursive: true, mode: 0o700 });
  const resolvedRoot = await realpath(requestedRoot);
  if (
    resolvedRoot === resolvedCheckout ||
    resolvedRoot.startsWith(`${resolvedCheckout}${path.sep}`) ||
    resolvedCheckout.startsWith(`${resolvedRoot}${path.sep}`)
  ) {
    throw new Error("artifact root must be outside the tracked checkout");
  }
  return resolvedRoot;
}

async function assertEmptyDirectory(directory) {
  try {
    if ((await lstat(directory)).isSymbolicLink()) {
      throw new Error("run root must not be a symbolic link");
    }
  } catch (error) {
    if (error?.code !== "ENOENT") throw error;
  }
  try {
    const entries = await import("node:fs/promises").then(({ readdir }) => readdir(directory));
    if (entries.length) throw new Error("run root must be empty");
  } catch (error) {
    if (error?.code !== "ENOENT") throw error;
    await mkdir(directory, { recursive: false, mode: 0o700 });
  }
}

export async function createRunProfile({
  artifactRoot,
  checkoutRoot,
  runtimeExecutable,
  expectedVersion,
  scenarioId,
  fullCodemode,
  baseURL,
  mcpFixturePath,
  pluginCandidates = [],
  runId = randomUUID(),
}) {
  const safeRoot = await assertExternalArtifactRoot(artifactRoot, checkoutRoot);
  if (!/^[A-Za-z0-9-]{1,128}$/.test(runId)) throw new TypeError("invalid runId");
  const runRoot = path.join(safeRoot, runId);
  await assertEmptyDirectory(runRoot);
  const profileRoot = path.join(runRoot, "profile");
  const evidenceRoot = path.join(runRoot, "evidence");
  const projectRoot = path.join(profileRoot, "project");
  const xdg = {
    config: path.join(profileRoot, "config"),
    data: path.join(profileRoot, "data"),
    cache: path.join(profileRoot, "cache"),
    state: path.join(profileRoot, "state"),
    tmp: path.join(profileRoot, "tmp"),
    home: path.join(profileRoot, "home"),
  };
  await Promise.all([profileRoot, evidenceRoot, projectRoot, ...Object.values(xdg)]
    .map((directory) => mkdir(directory, { recursive: true, mode: 0o700 })));
  const fixtureLogPath = path.join(evidenceRoot, "mcp-fixture.jsonl");
  const config = buildOpenCodeConfig({
    fullCodemode,
    baseURL,
    mcpFixturePath,
    fixtureLogPath,
    pluginCandidates,
  });
  const serialized = serializeOpenCodeConfig(config);
  const configPath = path.join(xdg.config, "opencode", "opencode.json");
  await mkdir(path.dirname(configPath), { recursive: true, mode: 0o700 });
  await writeFile(configPath, serialized.json, { flag: "wx", mode: 0o600 });
  const configHash = sha256(serialized.json);
  const manifest = {
    schemaVersion: "runtime-validation-manifest/v1",
    runId,
    createdAt: new Date().toISOString(),
    scenarioId,
    runtime: {
      executable: runtimeExecutable,
      expectedVersion,
      version: "NOT_CHECKED",
      sha256: null,
    },
    node: { version: process.version, platform: process.platform, architecture: process.arch },
    paths: { runRoot, profileRoot, evidenceRoot, projectRoot, configPath },
    configuration: {
      declared: {
        fullCodemode,
        modelId: "synthetic/gate-probe",
        providerId: "synthetic",
        contextLimit: 32768,
        outputLimit: 2048,
        capabilities: { tools: true },
        permissions: { edit: "deny", bash: "deny", webfetch: "deny" },
        pluginCandidates: serialized.harnessMetadata.pluginCandidates,
      },
      sha256: configHash,
      effective: "UNKNOWN",
    },
    fixtures: {
      model: { identity: "runtime-tests/opencode/fixtures/model-stub.mjs", revision: "v1" },
      mcp: { identity: serialized.harnessMetadata.fixtureFileUrl, revision: "v1" },
    },
    ownership: { marker: MARKER, ownedProcessIds: [] },
  };
  await writeFile(path.join(runRoot, MARKER), `${JSON.stringify(manifest, null, 2)}\n`, {
    flag: "wx",
    mode: 0o600,
  });
  await writeFile(path.join(evidenceRoot, "manifest.json"), `${JSON.stringify(manifest, null, 2)}\n`, {
    flag: "wx",
    mode: 0o600,
  });
  return { runId, runRoot, profileRoot, evidenceRoot, projectRoot, xdg, configPath, configHash, manifest };
}

export async function verifyRuntimeVersion(executable, expectedVersion, { spawnSyncImpl } = {}) {
  if (typeof executable !== "string" || !path.isAbsolute(executable)) {
    return { ok: false, reasonCode: "ABSOLUTE_EXECUTABLE_REQUIRED" };
  }
  if (typeof expectedVersion !== "string" || !expectedVersion.trim()) {
    return { ok: false, reasonCode: "EXPECTED_VERSION_REQUIRED" };
  }
  const { spawnSync } = await import("node:child_process");
  const invoke = spawnSyncImpl ?? spawnSync;
  try {
    await access(executable);
    const result = invoke(executable, ["--version"], {
      encoding: "utf8",
      timeout: 5000,
      env: { PATH: "/usr/bin:/bin", LANG: "C.UTF-8" },
    });
    if (result.error?.code === "ETIMEDOUT") return { ok: false, reasonCode: "VERSION_CHECK_TIMEOUT" };
    if (result.error?.code === "ENOENT") return { ok: false, reasonCode: "EXECUTABLE_NOT_FOUND" };
    if (result.error || result.status !== 0) return { ok: false, reasonCode: "VERSION_COMMAND_FAILED" };
    const version = `${result.stdout ?? ""}${result.stderr ?? ""}`.trim().slice(0, 256);
    const escapedExpected = expectedVersion.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const exactVersionToken = new RegExp(
      `(?:^|[^0-9A-Za-z.+-])v?${escapedExpected}(?:$|[^0-9A-Za-z.+-])`,
    );
    if (!version || !exactVersionToken.test(version)) {
      return { ok: false, version, reasonCode: version ? "VERSION_MISMATCH" : "VERSION_UNPARSEABLE" };
    }
    return { ok: true, version };
  } catch (error) {
    return { ok: false, reasonCode: error?.code === "ENOENT" ? "EXECUTABLE_NOT_FOUND" : "VERSION_CHECK_FAILED" };
  }
}

export async function verifyConfigurationHash(configPath, expectedHash) {
  const current = await readFile(configPath);
  const actualHash = sha256(current);
  return {
    outcome: actualHash === expectedHash ? "VERIFIED_UNCHANGED" : "CHANGED",
    expectedHash,
    actualHash,
  };
}

export async function removeOwnedProfile({ artifactRoot, runRoot, evidenceRoot }) {
  if (![artifactRoot, runRoot, evidenceRoot].every((value) => typeof value === "string" && path.isAbsolute(value))) {
    throw new TypeError("artifactRoot, runRoot and evidenceRoot must be absolute paths");
  }
  const resolvedArtifactRoot = await realpath(artifactRoot);
  const runStat = await lstat(runRoot);
  if (runStat.isSymbolicLink() || !runStat.isDirectory()) {
    throw new Error("run root must be a real owned directory");
  }
  const markerPath = path.join(runRoot, MARKER);
  const marker = JSON.parse(await readFile(markerPath, "utf8"));
  const resolvedRunRoot = await realpath(runRoot);
  const resolvedEvidenceRoot = await realpath(evidenceRoot);
  if (path.dirname(resolvedRunRoot) !== resolvedArtifactRoot) {
    throw new Error("run root is not a direct child of the configured artifact root");
  }
  if (path.dirname(resolvedEvidenceRoot) !== resolvedRunRoot) {
    throw new Error("evidence root is not a sibling owned by this run");
  }
  if (marker.ownership?.marker !== MARKER || marker.runId !== path.basename(runRoot)) {
    throw new Error("run ownership marker does not match the requested root");
  }
  const profile = path.join(resolvedRunRoot, "profile");
  const profileStat = await lstat(profile);
  if (profileStat.isSymbolicLink() || !profileStat.isDirectory()) {
    throw new Error("profile must be an owned real directory");
  }
  await rm(profile, { recursive: true, force: false });
}

export function createAllowedRuntimeEnvironment({ xdg, fixtureLogPath, pathValue = "/usr/bin:/bin" }) {
  return {
    HOME: xdg.home,
    XDG_CONFIG_HOME: xdg.config,
    XDG_DATA_HOME: xdg.data,
    XDG_CACHE_HOME: xdg.cache,
    XDG_STATE_HOME: xdg.state,
    TMPDIR: xdg.tmp,
    PATH: pathValue,
    LANG: "C.UTF-8",
    SYNTHETIC_API_KEY: "loopback-only",
    DEVLOG_RUNTIME_FIXTURE_LOG: fixtureLogPath,
  };
}
