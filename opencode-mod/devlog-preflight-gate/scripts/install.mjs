import { createHash } from "node:crypto";
import { copyFile, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import {
  assertSafePath,
  assertSafeRoot,
  ensureSafeDirectories,
} from "./safe-paths.mjs";

const PACKAGE_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PACKAGE = JSON.parse(
  await readFile(path.join(PACKAGE_ROOT, "package.json"), "utf8"),
);
const FILES = [
  ["src/entry.js", "plugins/devlog-preflight-gate.js"],
  ["src/plugin.js", "plugins/devlog-preflight-gate/plugin.js"],
  ["src/plugin-adapter.js", "plugins/devlog-preflight-gate/plugin-adapter.js"],
  ["src/gate.js", "plugins/devlog-preflight-gate/gate.js"],
];
const MANIFEST = "plugins/devlog-preflight-gate.install.json";

function digest(buffer) {
  return createHash("sha256").update(buffer).digest("hex");
}

function assertConfigRoot(configRoot) {
  if (typeof configRoot !== "string" || !path.isAbsolute(configRoot)) {
    throw new Error("An explicit absolute --config-root path is required");
  }
  const resolved = path.resolve(configRoot);
  if (resolved === path.parse(resolved).root) {
    throw new Error("Refusing to install into a filesystem root");
  }
  return resolved;
}

export async function install(configRoot) {
  const root = assertConfigRoot(configRoot);
  await assertSafeRoot(root);
  const manifestPath = path.join(root, MANIFEST);
  await assertSafePath(root, manifestPath);
  try {
    await readFile(manifestPath);
    throw new Error("Gate install manifest already exists; refusing to overwrite");
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }

  const entries = [];
  for (const [source, destination] of FILES) {
    const sourcePath = path.join(PACKAGE_ROOT, source);
    const destinationPath = path.join(root, destination);
    await assertSafePath(root, destinationPath);
    try {
      await readFile(destinationPath);
      throw new Error(
        `Refusing to overwrite existing user-owned file: ${destinationPath}`,
      );
    } catch (error) {
      if (error.code !== "ENOENT") throw error;
    }
    entries.push({
      sourcePath,
      destinationPath,
      destination,
      hash: digest(await readFile(sourcePath)),
    });
  }

  const created = [];
  try {
    for (const entry of entries) {
      await ensureSafeDirectories(root, path.dirname(entry.destinationPath));
      await assertSafePath(root, entry.destinationPath);
      await copyFile(entry.sourcePath, entry.destinationPath, 1);
      created.push(entry.destinationPath);
    }
    const manifest = {
      formatVersion: 1,
      package: PACKAGE.name,
      version: PACKAGE.version,
      files: entries.map(({ destination, hash }) => ({ destination, hash })),
    };
    await assertSafePath(root, manifestPath);
    await writeFile(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, {
      flag: "wx",
      mode: 0o600,
    });
    return { installed: true, configRoot: root, files: manifest.files };
  } catch (error) {
    // Only files created by this invocation are eligible for rollback.
    const { rm } = await import("node:fs/promises");
    await Promise.allSettled(created.map((file) => rm(file)));
    throw error;
  }
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href
) {
  const args = process.argv.slice(2);
  const configIndex = args.indexOf("--config-root");
  if (configIndex < 0 || !args[configIndex + 1]) {
    throw new Error("Usage: node scripts/install.mjs --config-root <absolute-path>");
  }
  const result = await install(args[configIndex + 1]);
  process.stdout.write(`Installed OpenCode Preflight Gate into ${result.configRoot}\n`);
}
