import assert from "node:assert/strict";
import {
  cp,
  lstat,
  mkdir,
  mkdtemp,
  readFile,
  rename,
  rm,
  stat,
  symlink,
  writeFile,
} from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { install } from "../scripts/install.mjs";
import { remove } from "../scripts/remove.mjs";

test("install and remove operate only on the explicit disposable config root", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "devlog-gate-install-"));
  try {
    const installed = await install(root);
    assert.equal(installed.installed, true);
    assert.match(
      await readFile(path.join(root, "plugins", "devlog-preflight-gate.js"), "utf8"),
      /devlog-preflight-gate\/plugin\.js/,
    );
    assert.match(
      await readFile(
        path.join(root, "plugins", "devlog-preflight-gate", "plugin.js"),
        "utf8",
      ),
      /export default createPlugin/,
    );
    assert.equal((await remove(root)).removed, true);
    await assert.rejects(
      stat(path.join(root, "plugins", "devlog-preflight-gate.js")),
      { code: "ENOENT" },
    );
    await assert.rejects(
      stat(path.join(root, "plugins", "devlog-preflight-gate")),
      { code: "ENOENT" },
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("installer refuses to overwrite any existing plugin file", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "devlog-gate-collision-"));
  const pluginPath = path.join(root, "plugins", "devlog-preflight-gate.js");
  const { mkdir, writeFile } = await import("node:fs/promises");
  try {
    await mkdir(path.dirname(pluginPath), { recursive: true });
    await writeFile(pluginPath, "user-owned", { flag: "wx" });
    await assert.rejects(install(root), /refusing to overwrite/i);
    assert.equal(await readFile(pluginPath, "utf8"), "user-owned");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("installer and remover refuse symlinked paths and leave external files intact", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "devlog-gate-symlink-"));
  const outside = await mkdtemp(path.join(os.tmpdir(), "devlog-gate-outside-"));
  try {
    await symlink(outside, path.join(root, "plugins"), "dir");
    await assert.rejects(install(root), /symlink/i);
    assert.deepEqual(await (await import("node:fs/promises")).readdir(outside), []);

    await rm(path.join(root, "plugins"));
    await install(root);
    await rename(path.join(root, "plugins"), path.join(outside, "plugins"));
    await symlink(path.join(outside, "plugins"), path.join(root, "plugins"), "dir");
    const outsidePlugin = path.join(
      outside,
      "plugins",
      "devlog-preflight-gate.js",
    );
    await assert.rejects(remove(root), /symlink/i);
    assert.equal((await lstat(outsidePlugin)).isFile(), true);
  } finally {
    await rm(root, { recursive: true, force: true });
    await rm(outside, { recursive: true, force: true });
  }
});

test("removal refuses changed or unowned files", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "devlog-gate-remove-"));
  const pluginPath = path.join(root, "plugins", "devlog-preflight-gate.js");
  try {
    await install(root);
    const { writeFile } = await import("node:fs/promises");
    await writeFile(pluginPath, "changed");
    await assert.rejects(remove(root), /modified/i);
    assert.equal(await readFile(pluginPath, "utf8"), "changed");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("CLI installer and remover require the explicit temporary config root", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "devlog-gate-cli-"));
  const scripts = path.resolve(
    path.dirname(fileURLToPath(import.meta.url)),
    "../scripts",
  );
  try {
    const installResult = spawnSync(
      process.execPath,
      [path.join(scripts, "install.mjs"), "--config-root", root],
      { encoding: "utf8" },
    );
    assert.equal(installResult.status, 0, installResult.stderr);
    assert.match(installResult.stdout, /Installed OpenCode Preflight Gate/);

    const removeResult = spawnSync(
      process.execPath,
      [path.join(scripts, "remove.mjs"), "--config-root", root],
      { encoding: "utf8" },
    );
    assert.equal(removeResult.status, 0, removeResult.stderr);
    assert.match(removeResult.stdout, /Removed OpenCode Preflight Gate/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("documented versioned remove/install sequence supports update and rollback", async () => {
  const packageRoot = path.resolve(
    path.dirname(fileURLToPath(import.meta.url)),
    "..",
  );
  const archiveRoot = await mkdtemp(path.join(os.tmpdir(), "devlog-gate-versions-"));
  const oldPackage = path.join(archiveRoot, "v1");
  const newPackage = path.join(archiveRoot, "v2");
  const configRoot = await mkdtemp(path.join(os.tmpdir(), "devlog-gate-update-"));
  const run = (packagePath, script, args = []) =>
    spawnSync(
      process.execPath,
      [path.join(packagePath, "scripts", script), "--config-root", configRoot, ...args],
      { encoding: "utf8" },
    );

  try {
    await cp(packageRoot, oldPackage, { recursive: true });
    await cp(packageRoot, newPackage, { recursive: true });
    const newPackageJsonPath = path.join(newPackage, "package.json");
    const newPackageJson = JSON.parse(await readFile(newPackageJsonPath, "utf8"));
    newPackageJson.version = "1.1.0";
    await writeFile(newPackageJsonPath, `${JSON.stringify(newPackageJson, null, 2)}\n`);
    await writeFile(
      path.join(newPackage, "src", "gate.js"),
      `${await readFile(path.join(newPackage, "src", "gate.js"), "utf8")}\n// synthetic v2 package`,
    );

    assert.equal(run(oldPackage, "install.mjs").status, 0);
    assert.notEqual(run(newPackage, "install.mjs").status, 0);

    // Update: stop OpenCode, remove with the exact old package, then install new.
    assert.equal(run(oldPackage, "remove.mjs").status, 0);
    assert.equal(run(newPackage, "install.mjs").status, 0);
    const installedManifest = JSON.parse(
      await readFile(
        path.join(configRoot, "plugins", "devlog-preflight-gate.install.json"),
        "utf8",
      ),
    );
    assert.equal(installedManifest.version, "1.1.0");
    assert.notEqual(run(oldPackage, "remove.mjs").status, 0);

    // Roll back: remove with the exact new package, then restore the archived old package.
    assert.equal(run(newPackage, "remove.mjs").status, 0);
    assert.equal(run(oldPackage, "install.mjs").status, 0);
    assert.equal(run(oldPackage, "remove.mjs").status, 0);
  } finally {
    await rm(archiveRoot, { recursive: true, force: true });
    await rm(configRoot, { recursive: true, force: true });
  }
});
