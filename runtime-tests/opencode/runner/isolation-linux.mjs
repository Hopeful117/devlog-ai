import path from "node:path";
import { spawnSync } from "node:child_process";
import { existsSync, realpathSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";

const RUNNER_CODE_ROOT = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE_CODE_ROOT = path.resolve(RUNNER_CODE_ROOT, "../fixtures");
const TRUSTED_CODE_ROOTS = [RUNNER_CODE_ROOT, FIXTURE_CODE_ROOT];

function isTrustedSourceFile(file) {
  return TRUSTED_CODE_ROOTS.some((root) => file.startsWith(`${root}${path.sep}`)) &&
    /\.(?:mjs|cjs|js)$/.test(file);
}

export function buildBubblewrapArgs({
  runRoot,
  profileRoot,
  projectRoot,
  workerPath,
  runtimeExecutable,
  targetPath,
  targetArgs = [],
  namespaceMarkerPath,
  nodePath = process.execPath,
  readOnlyPaths = [],
}) {
  if (!Array.isArray(readOnlyPaths)) throw new TypeError("readOnlyPaths must be an array of explicit files");
  const canonical = {};
  for (const [name, value] of Object.entries({
    runRoot,
    profileRoot,
    projectRoot,
    workerPath,
    runtimeExecutable,
    targetPath,
    namespaceMarkerPath,
    nodePath,
  })) {
    if (typeof value !== "string" || !path.isAbsolute(value)) {
      throw new TypeError(`${name} must be an absolute path`);
    }
    if (value.split(path.sep).includes("..")) {
      throw new TypeError(`${name} must not contain traversal components`);
    }
    try {
      if (name === "namespaceMarkerPath") {
        const markerParent = realpathSync(path.dirname(value));
        canonical[name] = path.join(markerParent, path.basename(value));
        if (existsSync(canonical[name])) {
          throw new TypeError("namespace marker path must not already exist");
        }
      } else {
        canonical[name] = realpathSync(value);
      }
    } catch {
      throw new TypeError(`${name} must exist before isolation setup`);
    }
  }
  try {
    canonical.runtimeExecutable = realpathSync(runtimeExecutable);
    const nodeMetadata = statSync(canonical.nodePath);
    if (
      !isTrustedSourceFile(canonical.workerPath) ||
      !isTrustedSourceFile(canonical.targetPath) ||
      !Array.isArray(targetArgs) ||
      targetArgs.some((argument) => typeof argument !== "string" || argument.includes("\0")) ||
      !nodeMetadata.isFile() ||
      !(nodeMetadata.mode & 0o111)
    ) {
      throw new Error("worker or Node path is outside the trusted execution policy");
    }
    if (!statSync(canonical.runtimeExecutable).isFile() ||
        !(statSync(canonical.runtimeExecutable).mode & 0o111)) {
      throw new Error("invalid code root or runtime executable");
    }
  } catch {
    throw new TypeError("trusted harness source or executable runtime path is invalid");
  }
  if (!canonical.profileRoot.startsWith(`${canonical.runRoot}${path.sep}`)) {
    throw new TypeError("profileRoot must be contained in runRoot");
  }
  if (!canonical.projectRoot.startsWith(`${canonical.profileRoot}${path.sep}`)) {
    throw new TypeError("projectRoot must be contained in profileRoot");
  }
  if (!canonical.namespaceMarkerPath.startsWith(`${canonical.runRoot}${path.sep}`)) {
    throw new TypeError("namespaceMarkerPath must be contained in runRoot");
  }
  runRoot = canonical.runRoot;
  profileRoot = canonical.profileRoot;
  projectRoot = canonical.projectRoot;
  workerPath = canonical.workerPath;
  targetPath = canonical.targetPath;
  nodePath = canonical.nodePath;
  runtimeExecutable = canonical.runtimeExecutable;
  const explicitFiles = [...new Set([nodePath, workerPath, runtimeExecutable, targetPath, ...readOnlyPaths.map((value) => {
    if (typeof value !== "string" || !path.isAbsolute(value) || value.split(path.sep).includes("..")) {
      throw new TypeError("readOnlyPaths entries must be absolute paths without traversal");
    }
    try {
      const resolved = realpathSync(value);
      if (!statSync(resolved).isFile()) throw new TypeError("readOnlyPaths entries must be files");
      const underCodeRoot = isTrustedSourceFile(resolved);
      const sharedLibrary = /^\/(?:lib|lib64|usr\/lib|usr\/lib64)(?:\/|$)/.test(resolved) &&
        /(?:\.so(?:\.\d+)*)$/.test(path.basename(resolved));
      const loaderAlias = value !== resolved &&
        /^\/(?:lib|lib64|usr\/lib|usr\/lib64)(?:\/|$)/.test(value) &&
        /ld-linux[^/]*\.so(?:\.\d+)*$/.test(path.basename(value)) &&
        /ld-linux[^/]*\.so(?:\.\d+)*$/.test(path.basename(resolved));
      if (!underCodeRoot && !sharedLibrary && !loaderAlias) {
        throw new TypeError("readOnlyPaths entries must be trusted source files or system shared libraries");
      }
      return { source: resolved, destination: value };
    } catch {
      throw new TypeError("readOnlyPaths entries must be existing files");
    }
  })])];
  const targetDirectories = new Set();
  const addParentDirectories = (targetPath) => {
    let current = path.dirname(targetPath);
    while (current !== path.parse(current).root) {
      targetDirectories.add(current);
      current = path.dirname(current);
    }
  };
  addParentDirectories(runRoot);
  for (const mount of explicitFiles) addParentDirectories(typeof mount === "string" ? mount : mount.destination);
  const mkdirArgs = [...targetDirectories]
    .sort((left, right) => left.split(path.sep).length - right.split(path.sep).length)
    .flatMap((directory) => ["--dir", directory]);
  const fileBindArgs = explicitFiles.flatMap((mount) => {
    const source = typeof mount === "string" ? mount : mount.source;
    const destination = typeof mount === "string" ? mount : mount.destination;
    return ["--ro-bind", source, destination];
  });
  return [
    "--die-with-parent",
    "--new-session",
    "--unshare-net",
    "--unshare-pid",
    "--tmpfs", "/",
    "--dev", "/dev",
    "--proc", "/proc",
    ...mkdirArgs,
    ...fileBindArgs,
    "--bind", runRoot, runRoot,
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
    "--setenv", "DEVLOG_PID_NAMESPACE_MARKER", canonical.namespaceMarkerPath,
    "--chdir", projectRoot,
    "--",
    nodePath,
    workerPath,
    targetPath,
    ...targetArgs,
  ];
}

export function verifyBubblewrap(bwrapPath = "/usr/bin/bwrap") {
  if (process.platform !== "linux") {
    return { ok: false, reasonCode: "LINUX_REQUIRED" };
  }
  const version = spawnSync(bwrapPath, ["--version"], {
    encoding: "utf8",
    timeout: 3000,
    env: { PATH: "/usr/bin:/bin", LANG: "C.UTF-8" },
  });
  if (version.error || version.status !== 0) {
    return { ok: false, reasonCode: "BWRAP_UNAVAILABLE" };
  }
  return {
    ok: true,
    version: version.stdout.trim().slice(0, 128),
    sha256: undefined,
    capabilityProbe: "VERSION_ONLY",
  };
}
