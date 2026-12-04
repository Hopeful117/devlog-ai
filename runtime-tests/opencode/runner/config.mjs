import path from "node:path";
import { pathToFileURL } from "node:url";

const FEATURE_FLAGS = new Set(["experimental.full_codemode"]);

function requireAbsolute(value, name) {
  if (typeof value !== "string" || !path.isAbsolute(value)) {
    throw new TypeError(`${name} must be an absolute path`);
  }
  return path.normalize(value);
}

function requireLoopbackUrl(value) {
  const url = new URL(value);
  if (!["127.0.0.1", "[::1]", "localhost"].includes(url.hostname)) {
    throw new TypeError("model base URL must use loopback");
  }
  if (!["http:", "https:"].includes(url.protocol)) {
    throw new TypeError("model base URL must use HTTP");
  }
  return url.toString().replace(/\/$/, "");
}

export function buildOpenCodeConfig({
  fullCodemode,
  modelId = "synthetic/gate-probe",
  providerId = "synthetic",
  baseURL,
  mcpFixturePath,
  fixtureLogPath,
  contextLimit = 32768,
  outputLimit = 2048,
  capabilities = { tools: true },
  pluginCandidates = [],
  permissions = { edit: "deny", bash: "deny", webfetch: "deny" },
}) {
  if (typeof fullCodemode !== "boolean") {
    throw new TypeError("experimental.full_codemode must be explicitly true or false");
  }
  if (!Number.isInteger(contextLimit) || contextLimit < 1) {
    throw new TypeError("contextLimit must be a positive integer");
  }
  if (!Number.isInteger(outputLimit) || outputLimit < 1 || outputLimit > contextLimit) {
    throw new TypeError("outputLimit must be a positive integer no larger than contextLimit");
  }
  const fixture = requireAbsolute(mcpFixturePath, "mcpFixturePath");
  const fixtureLog = requireAbsolute(fixtureLogPath, "fixtureLogPath");
  const endpoint = requireLoopbackUrl(baseURL);
  const plugins = pluginCandidates.map((candidate) => ({
    path: requireAbsolute(candidate.path, "plugin candidate path"),
    sha256: candidate.sha256,
  }));
  const unsupportedFlags = Object.keys({ "experimental.full_codemode": fullCodemode })
    .filter((flag) => !FEATURE_FLAGS.has(flag));
  if (unsupportedFlags.length) throw new TypeError("unsupported feature flag");

  return {
    model: modelId,
    experimental: { full_codemode: fullCodemode },
    mcp: {
      servers: {
        devlog: {
          type: "local",
          command: [process.execPath, fixture],
          environment: { DEVLOG_RUNTIME_FIXTURE_LOG: fixtureLog },
          enabled: true,
          timeout: 5000,
        },
      },
    },
    providers: {
      [providerId]: {
        name: "Synthetic Loopback",
        env: ["SYNTHETIC_API_KEY"],
        package: "@opencode/ai/providers/openai-compatible",
        settings: { baseURL: `${endpoint}/v1`, timeout: 5000 },
        models: {
          "gate-probe": {
            name: "Synthetic Gate Probe",
            limit: { context: contextLimit, output: outputLimit },
            capabilities: { ...capabilities },
          },
        },
      },
    },
    permission: { ...permissions },
    agent: {
      runtime_probe: {
        description: "Bounded synthetic runtime validation",
        mode: "primary",
        tools: { "*": false },
        permission: { ...permissions },
      },
    },
    // Plugin files are staged only from the explicit candidate allowlist under
    // the disposable XDG config root; no global plugin discovery is permitted.
    __harness: {
      pluginCandidates: plugins.map(({ path: candidatePath, sha256 }) => ({
        path: candidatePath,
        sha256: sha256 ?? null,
      })),
      fixtureFileUrl: pathToFileURL(fixture).href,
    },
  };
}

export function serializeOpenCodeConfig(config) {
  const { __harness, ...opencodeConfig } = config;
  return {
    json: `${JSON.stringify(opencodeConfig, null, 2)}\n`,
    harnessMetadata: __harness,
  };
}
