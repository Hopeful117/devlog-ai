import { lstat, mkdir, realpath } from "node:fs/promises";
import path from "node:path";

export async function assertSafeRoot(root) {
  const info = await lstat(root);
  if (!info.isDirectory() || info.isSymbolicLink()) {
    throw new Error("Config root must be an existing, non-symlink directory");
  }
  const resolved = await realpath(root);
  if (resolved !== root) {
    throw new Error("Config root must not resolve through symlinked parents");
  }
  return resolved;
}

export async function assertSafePath(root, target) {
  const relative = path.relative(root, target);
  if (
    !relative ||
    relative === ".." ||
    relative.startsWith(`..${path.sep}`) ||
    path.isAbsolute(relative)
  ) {
    throw new Error("Refusing a path outside the explicit config root");
  }

  const parts = relative.split(path.sep);
  let current = root;
  for (let index = 0; index < parts.length; index += 1) {
    current = path.join(current, parts[index]);
    let info;
    try {
      info = await lstat(current);
    } catch (error) {
      if (error.code === "ENOENT") return;
      throw error;
    }
    if (info.isSymbolicLink()) {
      throw new Error(`Refusing symlinked config path: ${current}`);
    }
    if (index < parts.length - 1 && !info.isDirectory()) {
      throw new Error(`Expected a directory in config path: ${current}`);
    }
  }
}

export async function ensureSafeDirectories(root, directory) {
  const relative = path.relative(root, directory);
  const parts = relative ? relative.split(path.sep) : [];
  let current = root;
  for (const part of parts) {
    current = path.join(current, part);
    try {
      await mkdir(current);
    } catch (error) {
      if (error.code !== "EEXIST") throw error;
    }
    await assertSafePath(root, current);
  }
}
