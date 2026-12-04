import { access, readFile, writeFile } from "node:fs/promises";
import { spawn } from "node:child_process";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const [mode, serializedOptions] = process.argv.slice(2);
const options = serializedOptions ? JSON.parse(serializedOptions) : {};

if (mode === "probe") {
  const observations = {
    mode,
    pid: process.pid,
    pidNamespace: await readlinkSafe("/proc/self/ns/pid"),
    networkNamespace: await readlinkSafe("/proc/self/ns/net"),
    homeIsProfile: process.env.HOME === options.home,
    xdgIsProfile: process.env.XDG_CONFIG_HOME === options.xdgConfig,
    fixtureSourceReadable: false,
    nodeExecutableReadable: false,
    runtimeExecutableSucceeded: false,
    hostSentinelBlocked: false,
    hostHomeSentinelBlocked: false,
    hostXdgSentinelBlocked: false,
    hostRootConfigBlocked: false,
    profileTmpWritable: false,
    evidenceWritable: false,
    rootReadOnly: false,
    executableTreeReadOnly: false,
    loopbackHostListenerBlocked: false,
  };
  try {
    await readFile(fileURLToPath(import.meta.url));
    observations.fixtureSourceReadable = true;
  } catch {}
  try {
    await access(process.execPath);
    observations.nodeExecutableReadable = true;
  } catch {}
  try {
    const child = spawn(options.runtimeExecutable, [], { stdio: "ignore" });
    observations.runtimeExecutableSucceeded = await new Promise((resolve) => {
      child.once("error", () => resolve(false));
      child.once("close", (code) => resolve(code === 0));
    });
  } catch {}
  observations.hostSentinelBlocked = await deniedRead(options.hostSentinel);
  observations.hostHomeSentinelBlocked = await deniedRead(options.hostHomeSentinel);
  observations.hostXdgSentinelBlocked = await deniedRead(options.hostXdgSentinel);
  observations.hostRootConfigBlocked = await deniedRead("/etc/passwd");
  try {
    const probe = path.join(process.env.TMPDIR, "qualification-write.txt");
    await writeFile(probe, "synthetic");
    observations.profileTmpWritable = (await readFile(probe, "utf8")) === "synthetic";
  } catch {}
  try {
    await writeFile(options.evidencePath, JSON.stringify(observations));
    observations.evidenceWritable = true;
    await writeFile(options.evidencePath, JSON.stringify(observations));
  } catch {}
  try {
    await writeFile("/qualification-root-write-denied", "synthetic");
  } catch (error) {
    observations.rootReadOnly = ["EROFS", "EACCES", "EPERM"].includes(error?.code);
  }
  try {
    await writeFile(path.join(path.dirname(process.execPath), "qualification-write-denied"), "synthetic");
  } catch (error) {
    observations.executableTreeReadOnly = ["EROFS", "EACCES", "EPERM"].includes(error?.code);
  }
  observations.loopbackHostListenerBlocked = await tcpConnectionBlocked(options.hostListenerPort);
  await writeFile(options.evidencePath, JSON.stringify(observations));
  process.exitCode = Object.values(observations).every((value) => value === true || typeof value === "string" || typeof value === "number")
    ? 0
    : 31;
} else if (mode === "leaf") {
  process.on("SIGTERM", () => {});
  process.on("SIGINT", () => {});
  process.stdout.write(`${JSON.stringify({ pid: process.pid, started: true })}\n`);
  setInterval(() => {}, 1000);
} else if (mode === "middle") {
  process.on("SIGTERM", () => {});
  const leaf = spawn(process.execPath, [fileURLToPath(import.meta.url), "leaf"], {
    stdio: ["ignore", "pipe", "ignore"],
  });
  const line = await new Promise((resolve, reject) => {
    let buffer = "";
    leaf.stdout.on("data", (chunk) => {
      buffer += chunk.toString("utf8");
      const end = buffer.indexOf("\n");
      if (end >= 0) resolve(buffer.slice(0, end));
    });
    leaf.once("error", reject);
    setTimeout(() => reject(new Error("leaf readiness timeout")), 2000).unref();
  });
  await writeFile(options.hierarchyEvidencePath, JSON.stringify({
    middlePid: process.pid,
    leafPid: JSON.parse(line).pid,
  }));
  setInterval(() => {}, 1000);
} else if (mode === "descendants") {
  const middle = spawn(process.execPath, [
    fileURLToPath(import.meta.url), "middle", JSON.stringify(options),
  ], { stdio: "ignore" });
  await new Promise((resolve) => setTimeout(resolve, options.parentHoldMs ?? 300));
  await writeFile(options.parentEvidencePath, JSON.stringify({
    parentPid: process.pid,
    middlePid: middle.pid,
  }));
  process.exitCode = 0;
} else if (mode === "child-survives") {
  const child = spawn(process.execPath, [fileURLToPath(import.meta.url), "leaf"], {
    stdio: ["ignore", "pipe", "ignore"],
  });
  const line = await new Promise((resolve, reject) => {
    let buffer = "";
    child.stdout.on("data", (chunk) => {
      buffer += chunk.toString("utf8");
      const end = buffer.indexOf("\n");
      if (end >= 0) resolve(buffer.slice(0, end));
    });
    child.once("error", reject);
    setTimeout(() => reject(new Error("child readiness timeout")), 2000).unref();
  });
  await writeFile(options.parentEvidencePath, JSON.stringify({
    parentPid: process.pid,
    childPid: JSON.parse(line).pid,
  }));
  await new Promise((resolve) => setTimeout(resolve, options.parentHoldMs ?? 300));
  process.exitCode = 0;
} else if (mode === "ignore-term") {
  process.on("SIGTERM", () => {});
  process.on("SIGINT", () => {});
  await writeFile(options.readinessPath, JSON.stringify({ pid: process.pid, started: true }));
  setInterval(() => {}, 1000);
} else if (mode === "normal") {
  await writeFile(options.partialEvidencePath, JSON.stringify({ started: true, phase: "normal" }));
} else if (mode === "fail") {
  await writeFile(options.partialEvidencePath, JSON.stringify({ started: true, phase: "partial" }));
  process.exitCode = 19;
} else {
  process.stderr.write("unknown synthetic qualification mode\n");
  process.exitCode = 64;
}

async function deniedRead(file) {
  try {
    await readFile(file);
    return false;
  } catch (error) {
    return ["ENOENT", "EACCES", "EPERM"].includes(error?.code);
  }
}

async function tcpConnectionBlocked(port) {
  return new Promise((resolve) => {
    const socket = net.createConnection({ host: "127.0.0.1", port });
    const timer = setTimeout(() => {
      socket.destroy();
      resolve(true);
    }, 500);
    socket.once("connect", () => {
      clearTimeout(timer);
      socket.destroy();
      resolve(false);
    });
    socket.once("error", () => {
      clearTimeout(timer);
      resolve(true);
    });
  });
}

async function readlinkSafe(file) {
  try {
    return await import("node:fs/promises").then(({ readlink }) => readlink(file));
  } catch {
    return "UNKNOWN";
  }
}
