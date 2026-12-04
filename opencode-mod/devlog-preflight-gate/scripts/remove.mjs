import { createHash } from "node:crypto";
import { readFile, rm, rmdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { assertSafePath, assertSafeRoot } from "./safe-paths.mjs";

const MANIFEST = "plugins/devlog-preflight-gate.install.json";
const PACKAGE_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PACKAGE = JSON.parse(
  await readFile(path.join(PACKAGE_ROOT, "package.json"), "utf8"),
);
const OWNED_FILES = new Map([
  ["plugins/devlog-preflight-gate.js", "src/entry.js"],
  ["plugins/devlog-preflight-gate/plugin.js", "src/plugin.js"],
  ["plugins/devlog-preflight-gate/plugin-adapter.js", "src/plugin-adapter.js"],
  ["plugins/devlog-preflight-gate/gate.js", "src/gate.js"],
]);

function digest(buffer) {
  return createHash("sha256").update(buffer).digest("hex");
}

function assertConfigRoot(configRoot) {
  if (typeof configRoot !== "string" || !path.isAbsolute(configRoot)) {
    throw new Error("An explicit absolute --config-root path is required");
  }
  const resolved = path.resolve(configRoot);
  if (resolved === path.parse(resolved).root) {
    throw new Error("Refusing to remove from a filesystem root");
  }
  return resolved;
}

export async function remove(configRoot) {
  const root = assertConfigRoot(configRoot);
  await assertSafeRoot(root);
  const manifestPath = path.join(root, MANIFEST);
  await assertSafePath(root, manifestPath);
  let manifest;
  try {
    manifest = JSON.parse(await readFile(manifestPath, "utf8"));
  } catch (error) {
    if (error.code === "ENOENT") {
      throw new Error("Gate install manifest not found; refusing to remove unowned files");
    }
    throw new Error("Gate install manifest is invalid; refusing removal");
  }
  if (
    manifest?.formatVersion !== 1 ||
    manifest?.package !== PACKAGE.name ||
    manifest?.version !== PACKAGE.version ||
    !Array.isArray(manifest.files) ||
    manifest.files.length !== 4
  ) {
    throw new Error("Gate install manifest is invalid; refusing removal");
  }

  const verified = [];
  const destinations = new Set();
  for (const entry of manifest.files) {
    if (
      typeof entry?.destination !== "string" ||
      !OWNED_FILES.has(entry.destination) ||
      destinations.has(entry.destination) ||
      path.isAbsolute(entry.destination) ||
      entry.destination.split(path.sep).includes("..") ||
      !/^[a-f0-9]{64}$/.test(entry.hash)
    ) {
      throw new Error("Gate install manifest contains an unsafe entry");
    }
    destinations.add(entry.destination);
    const expectedHash = digest(
      await readFile(path.join(PACKAGE_ROOT, OWNED_FILES.get(entry.destination))),
    );
    if (entry.hash !== expectedHash) {
      throw new Error("Gate install manifest does not match this package version");
    }
    const file = path.join(root, entry.destination);
    await assertSafePath(root, file);
    const contents = await readFile(file);
    if (digest(contents) !== entry.hash) {
      throw new Error(`Installed file was modified; refusing removal: ${file}`);
    }
    verified.push(file);
  }

  for (const file of verified) {
    await assertSafePath(root, file);
    await rm(file);
  }
  await assertSafePath(root, manifestPath);
  await rm(manifestPath);
  try {
    await rmdir(path.join(root, "plugins", "devlog-preflight-gate"));
  } catch (error) {
    if (error.code !== "ENOENT" && error.code !== "ENOTEMPTY") throw error;
  }
  return { removed: true, configRoot: root, files: verified };
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href
) {
  const args = process.argv.slice(2);
  const configIndex = args.indexOf("--config-root");
  if (configIndex < 0 || !args[configIndex + 1]) {
    throw new Error("Usage: node scripts/remove.mjs --config-root <absolute-path>");
  }
  const result = await remove(args[configIndex + 1]);
  process.stdout.write(`Removed OpenCode Preflight Gate from ${result.configRoot}\n`);
}
