#!/usr/bin/env python3
"""Reproduce the Story 0288 inventory from pinned Git blobs; never read .env."""

import argparse
import ast
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import subprocess
import tarfile
from io import BytesIO


REVISION = "29515198a7eb910b497390d130accdce13b68828"
CATALOG = Path(__file__).resolve().with_name("configuration-catalog.json")
REPOSITORY = CATALOG.parents[3]
ENV = r"[A-Z][A-Z_0-9]+"
PLACEHOLDER = re.compile(r"\$\{([A-Za-z][\w.-]*)(?:(:-?)([^{}]*))?\}")
SENSITIVE = re.compile(r"password|secret|credential|(?:api|encrypt\w*)[-_.]?key|"
                       r"bearer[-_.]?token|delegation[-_.]?token|private[-_.]?key",
                       re.I)
COMPONENTS = {
    "backend": "Core", "ai-engine": "AI Engine", "frontend": "Frontend",
    "postgres": "PostgreSQL", "keycloak": "Keycloak",
}
MODES = {
    "spring": "CLI > application JSON > JVM system property > process env > external/profile/bundled config data > binding/code fallback (ordinary launch).",
    "python": "Injected process environment > explicit loader default; branch-specific fallbacks are separate relationships.",
    "supervisor": "Explicit CLI argument where defined > process env > supervisor default; separate child Java configuration.",
    "compose": "Shell > selected interpolation env files > expression fallback; merge ordered overlays; injected environment > image ENV.",
    "example": "Example only; becomes input only if selected or copied.",
    "frontend": "Selected Angular build configuration/file replacement > compiled source default; nginx and dev proxy are separate consumers.",
    "image": "Build/runtime image declaration; runtime service settings can override the corresponding container defaults.",
    "ci": "Workflow input/job/step or selected dev launcher; no automatic propagation to the installation.",
    "realm": "Bootstrap realm import; existing persisted identity configuration is not an alias for the import file.",
    "persisted": "Authenticated application workflow and persisted state; does not override arbitrary environment properties.",
}
APPLICATION_TIMING = {
    "spring": "Recreate or restart the affected process unless a tested refresh path is identified.",
    "python": "Application startup or new process; cached settings are not a live reload contract.",
    "supervisor": "Supervisor-start inputs except the watched JAR contents; validate client reload behavior separately.",
    "compose": "Re-render then recreate affected services; the environment of an existing container does not change.",
    "example": "No effect unless applied through another input source.",
    "frontend": "Rebuild when compiled into frontend; proxy-specific settings are applied at proxy lifecycle.",
    "image": "Build or recreate with the selected image or runtime override.",
    "ci": "Next invocation of the selected build, test or launch operation.",
    "realm": "Bootstrap; applying changes to existing persisted identity requires its own authorized lifecycle.",
    "persisted": "Validated application write; reads use existing persisted state, not Compose recreation.",
}

# Equivalences are scoped to a flow. Cross-layer relationships which are not
# equivalent (compositions, fallbacks and lifecycle boundaries) stay separate.
REVIEWED = {
    "ai.execution.default-provider": [("AI Engine", "env", "LLM_PROVIDER")],
    "ai.oauth.chatgpt.enabled": [("AI Engine", "env", "CHATGPT_OAUTH_ENABLED")],
    "ai.execution.output-token-ceiling": [
        ("Core", "spring", "story-context.output-token-ceiling"),
        ("AI Engine", "env", "LLM_MAX_OUTPUT_TOKENS"),
    ],
    "ai.engine.timeout": [("AI Engine", "env", "LLM_TIMEOUT_SECONDS")],
    "core.context.max-tokens": [("Core", "spring", "devlog.repository-context.max-tokens")],
    "service.authentication.secret": [
        ("Core", "spring", "devlog.service-auth.secret"),
        ("AI Engine", "env", "DEVLOG_SERVICE_AUTH_SECRET"),
    ],
    "database.connection": [("Core", "spring", "spring.datasource.url")],
    "identity.oidc.issuer": [
        ("Core", "spring", "devlog.security.oidc.issuer-uri"),
        ("MCP Server", "spring", "devlog.security.oidc.issuer-uri"),
        ("MCP Supervisor", "env", "KEYCLOAK_ISSUER_URI"),
    ],
    "mcp.artifact.path": [
        ("MCP Supervisor", "env", "DEVLOG_MCP_JAR"),
    ],
    "frontend.auth.endpoint": [("Frontend", "ts", "oidc.url")],
}

MAPPINGS = {
    "identity.oidc.audience": [
        ("Core", "spring", "devlog.security.oidc.audience"),
        ("MCP Server", "spring", "devlog.security.oidc.audience"),
    ],
    "identity.mcp.agent-principal": [
        ("Core", "spring", "devlog.security.mcp.agent-principal-id"),
        ("MCP Server", "spring", "devlog.security.mcp.agent-principal-id"),
    ],
    "identity.oidc.jwks": [
        ("MCP Server", "spring", "devlog.security.oidc.jwks-uri"),
        ("MCP Supervisor", "env", "KEYCLOAK_JWKS_URI"),
    ],
    "network.core.mcp-base-url": [
        ("MCP Server", "spring", "devlog.backend.base-url"),
        ("MCP Supervisor", "env", "DEVLOG_BACKEND_BASE_URL"),
    ],
    "network.ai.public-base-url": [
        ("Core", "spring", "ai-engine.public-base-url"),
        ("AI Engine", "env", "AI_ENGINE_PUBLIC_BASE_URL"),
    ],
    "mcp.authentication.transport-bearer": [
        ("MCP Server", "spring", "devlog.security.oidc.bearer-token"),
        ("MCP Supervisor", "env", "DEVLOG_MCP_BEARER_TOKEN"),
    ],
}

RELATIONS = {
    "database.connection": ["POSTGRES_DB", "DB_USERNAME", "DB_PASSWORD", "PostgreSQL network address"],
    "service.authentication.secret": ["SCA_CALLBACK_SECRET (conditional fallback)", "DEVLOG_MCP_HUMAN_CONFIRMATION_SECRET (different use)"],
    "frontend.auth.endpoint": ["KEYCLOAK_HOSTNAME", "KEYCLOAK_ISSUER_URI", "frontend oidc.realm", "frontend oidc.clientId"],
    "ai.execution.default-provider": ["Core persisted provider preference (not an alias)", "CHATGPT_OAUTH_ENABLED"],
    "identity.mcp.actor-client": ["Core can accept an actor list; supervisor uses an individual actor", "Keycloak registered client and audience"],
    "network.ai.public-base-url": ["AI_ENGINE_BASE_URL (different network scope)", "CORE_BASE_URL (opposite direction)", "CORS and OAuth redirects"],
    "mcp.artifact.path": ["Deployment --target defaults to this path, but can independently select another destination"],
}

# Identified, bounded candidates for a future change. These do not modify any
# defaults and are counted separately from generic classroom classification.
ACTION_REVIEW = {
    "frontend.ts.analysispollingintervalms": (
        "E", "candidate-internalization", "Frontend maintainer",
        "Keep the existing production and dev values inside the existing frontend build profiles; no standard operator knob.",
        "Preserve APP_ENVIRONMENT injection, per-surface cadence and test overrides; compare browser polling load before narrowing exposure.",
    ),
    "mcp.artifact.path": (
        "G", "candidate-derivation", "Installation lifecycle owner",
        "Resolve in the installation from an explicitly chosen release; keep a fully qualified operator override.",
        "Verify loaded checksum, affected client and idle/reconnect support; do not assume deploy --target and watch path coincide.",
    ),
    "frontend.auth.endpoint": (
        "A", "candidate-derivation", "Installation identity owner",
        "Deliver a public origin from the installation topology while keeping realm, client ID and issuer independent.",
        "Prove custom host/origin support and authorized redirects; do not rewrite existing issuer, realm or principal IDs.",
    ),
    "frontend.ts.backendbaseurl": (
        "A", "candidate-derivation", "Installation networking owner",
        "Keep the standard frontend on the existing same-origin proxy; isolate development proxy selection from installed artifacts.",
        "Keep custom reverse proxies an explicit alternate topology; validate route and browser origin together.",
    ),
    "network.ai.public-base-url": (
        "A", "candidate-derivation", "Installation networking owner",
        "Supply a single validated public origin to both consumers; do not derive it from a container-internal hostname.",
        "Validate redirect origins, enrollment URLs and cookie security; do not change existing endpoints implicitly.",
    ),
    "ai.execution.default-provider": (
        "D", "candidate-relocation", "Installation operator for capability; Core for user preference",
        "Move the need to select a real provider out of standard bootstrap; preserve explicit process override profiles.",
        "Define an inactive generation capability first; keep mock explicit and keep persisted Core preferences and Engine credentials. Do not remove legacy launch inputs.",
    ),
    "core.spring.sca.callback.secret": (
        "B", "candidate-deprecation-investigation", "Installation security authority",
        "Check whether the legacy callback branch can converge on dedicated interservice auth; this is not a removal recommendation.",
        "Show compatibility of both Go/No-Go callback branches with empty and nonempty inputs and old clients; never export or silently rotate secrets.",
    ),
    "mcp-server.spring.devlog.mcp.human-confirmation.secret": (
        "B", "candidate-deprecation-investigation", "Open: MCP security contract owner",
        "Source has signer configuration. Lack of a proved live caller is not evidence that the contract can be removed.",
        "Resolve all signer/verifier consumers and external clients before proposing any deletion.",
    ),
}

PERSISTED = {
    "AiUserConfiguration.java": {
        "provider", "authenticationMethod", "selectedModel", "modelSelectionOrigin",
        "allowedParameters", "lastConfigurationTestStatus", "lastConfigurationTestId",
    },
    "Source.java": {"name", "type", "repositoryUrl", "defaultBranch", "provider", "active"},
    "AiCredentialAssociation.java": {"provider", "authenticationMethod", "credentialHandle", "state"},
}
SYMBOL = re.compile(r"\b(?:private|protected|public)\s+(?!static\b)([\w<>, ?.\[\]]+?)\s+(\w+)\s*(?:=\s*([^;]+))?;")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPOSITORY, text=True)


def relevant(path):
    return (
        path in {".env.example", "pom.xml", ".claude/launch.json", "README.md"}
        or path.startswith((".github/workflows/", "docker/keycloak/"))
        or re.fullmatch(r"docker-compose.*\.ya?ml", path)
        or re.fullmatch(r"(?:ai-engine|backend|mcp-server|frontend)/(?:Dockerfile|pom\.xml|pyproject\.toml|package\.json|angular\.json|proxy\.conf\.json|nginx\.conf|playwright\.config\.ts|\.mvn/wrapper/maven-wrapper\.properties)", path)
        or path.startswith(("backend/src/main/java/", "mcp-server/src/main/java/"))
        or re.search(r"/src/main/resources/application(?:-[^/]+)?\.(?:properties)$", path)
        or (path.startswith(("ai-engine/app/", "ai-engine/scripts/", "tools/devlog_mcp/"))
            and "/tests/" not in path and path.endswith(".py"))
        or (path.startswith("frontend/src/") and path.endswith(".ts") and not path.endswith(".spec.ts"))
    )


def safe_value(name, value):
    """Omit arbitrary strings and all potentially sensitive values."""
    if value is None:
        return None
    if SENSITIVE.search(name) or name in {"DB_URL", "DB_USERNAME", "POSTGRES_USER", "KC_BOOTSTRAP_ADMIN_USERNAME"}:
        return {"redacted": True} if str(value).strip() else {"empty": True}
    value = str(value).strip().strip('"\'')
    if re.fullmatch(r"[-+]?\d[\d_]*(?:\.\d+)?", value):
        value = value.replace("_", "")
        return float(value) if "." in value else int(value)
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    if not value:
        return {"empty": True}
    if re.fullmatch(r"\d+(?:ms|s|m|h|d)|PT\d+[SMH]", value) or value in {
        "mock", "openai_chatgpt", "openai", "anthropic", "gemini", "openrouter",
        "default", "prod", "INFO", "NORMAL", "MEDIUM", "none", "validate",
        "devlog_ai", "STDIO", "SYNC", "gpt-5.6-luna", "text-embedding-3-small",
    }:
        return value
    return {"sourceOnly": True}


def scope(path):
    if path.startswith("tools/devlog_mcp/"):
        return "MCP Supervisor"
    if path.startswith("mcp-server/"):
        return "MCP Server"
    return COMPONENTS.get(path.split("/")[0], "Build and CI")


def line_at(text, index):
    return text.count("\n", 0, index) + 1


def kebab(name):
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


def python_symbols(text):
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        method = ast.unparse(node.func)
        if method not in {"os.getenv", "os.environ.get", "env", "parser.add_argument", "source.add_argument"}:
            continue
        name = node.args[0]
        if not isinstance(name, ast.Constant) or not isinstance(name.value, str):
            continue
        kind = "cli" if method.endswith(".add_argument") else "env"
        fallback = node.args[1] if len(node.args) > 1 else next(
            (x.value for x in node.keywords if x.arg == "default"), None)
        default = fallback.value if isinstance(fallback, ast.Constant) else (
            "<expression>" if fallback is not None else None)
        yield node, kind, name.value, default
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and ast.unparse(node.value) == "os.environ":
            key = node.slice
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                yield node, "env", key.value, None


class Inventory:
    def __init__(self):
        self.items = defaultdict(list)
        self.join = []
        self.relationships = set()
        self.bindings = []
        self.usages = defaultdict(set)
        self.code = {}

    def add(self, target, kind, name, path, number, mode, role, default=None, value_type=None):
        key = (target, kind, name)
        fact = {"source": f"{path}:{number}", "mode": mode, "role": role}
        if default is not None:
            fact["default"] = safe_value(name, default)
        if value_type:
            fact["declaredType"] = value_type
        if fact not in self.items[key]:
            self.items[key].append(fact)
        return key

    def properties(self, path, text):
        target = scope(path)
        for number, line in enumerate(text.splitlines(), 1):
            match = re.match(r"^([\w.-]+)\s*=\s*(.*)$", line)
            if not match:
                continue
            name, value = match.groups()
            main = self.add(target, "spring", name, path, number, "spring", "application-property",
                            value if "${" not in value else None)
            refs = list(re.finditer(r"\$\{("+ENV+r")(?::([^{}]*))?", value))
            for ref in refs:
                env_name, default = ref.groups()
                env = self.add(target, "env", env_name, path, number, "spring", "placeholder")
                if len(refs) == 1 and PLACEHOLDER.fullmatch(value):
                    self.join.append((main, env))
                    if default is not None:
                        self.add(target, "spring", name, path, number, "spring", "property-fallback", default)
                else:
                    self.relationships.add((main, env, "conditional-or-composed-input"))

    def java(self, path, text):
        target = scope(path)
        for match in PLACEHOLDER.finditer(text):
            name, _, fallback = match.groups()
            type_hint = re.match(r'"\)\s+(?:final\s+)?(String|int|long|double|boolean|Duration)\s+\w+',
                                 text[match.end():])
            self.add(target, "spring", name, path, line_at(text, match.start()), "spring",
                     "java-property-reference", fallback, type_hint[1] if type_hint else None)
        for match in re.finditer(r'\$\{([\w.-]+):\$\{([\w.-]+):[^{}]*\}\}', text):
            first, second = match.groups()
            number = line_at(text, match.start())
            keys = [self.add(target, "spring", name, path, number, "spring", "nested-java-reference")
                    for name in (first, second)]
            self.relationships.add((*keys, "conditional-fallback"))
        for match in re.finditer(r'System\.(getenv|getProperty)\(\s*"([^"]+)"', text):
            operation, name = match.groups()
            self.add(target, "env" if operation == "getenv" else "spring", name, path,
                     line_at(text, match.start()), "spring", "java-direct-reference")
        for match in re.finditer(r'@ConditionalOnProperty\(([^)]*)\)', text):
            statement = match[1]
            name = re.search(r'(?:name|value)\s*=\s*"([^"]+)"', statement)
            prefix = re.search(r'prefix\s*=\s*"([^"]+)"', statement)
            if name:
                key = f"{prefix[1]}.{name[1]}" if prefix else name[1]
                self.add(target, "spring", key, path, line_at(text, match.start()), "spring", "conditional-property")
        binding = re.search(r'@ConfigurationProperties\((?:prefix\s*=\s*)?"([\w.-]+)"\)', text)
        if binding:
            self.bindings.append(path)
            for match in SYMBOL.finditer(text):
                value_type, name, default = match.groups()
                if default:
                    duration = re.fullmatch(r"Duration\.of(Millis|Seconds|Minutes|Hours|Days)\((\d+)\)", default)
                    if duration:
                        default = duration[2] + {
                            "Millis": "ms", "Seconds": "s", "Minutes": "m", "Hours": "h", "Days": "d",
                        }[duration[1]]
                self.add(target, "spring", f"{binding[1]}.{kebab(name)}", path,
                         line_at(text, match.start()), "spring", "declared-binding", default, value_type)
            for match in re.finditer(r"\brecord\s+\w+\s*\((.*?)\)\s*\{", text, re.S):
                for item in re.finditer(r"(?:^|,)\s*(?:@\w+\s+)*([\w.<>]+)\s+(\w+)\s*(?=,|$)", match[1]):
                    self.add(target, "spring", f"{binding[1]}.{kebab(item[2])}", path,
                             line_at(text, match.start(1) + item.start(2)), "spring", "declared-binding",
                             value_type=item[1])
        for match in SYMBOL.finditer(text):
            value_type, field, _ = match.groups()
            if field in PERSISTED.get(Path(path).name, set()):
                self.add(target, "persisted", f"{Path(path).stem}.{field}", path,
                         line_at(text, match.start()), "persisted", "persisted-field", value_type=value_type)

    def python(self, path, text):
        target = scope(path)
        mode = "supervisor" if target == "MCP Supervisor" else "python"
        by_line = {node.lineno: (kind, name) for node, kind, name, _ in python_symbols(text)}
        for node, kind, name, default in python_symbols(text):
            self.add(target, kind, name, path, node.lineno, mode, "python-read", default)
        if path.endswith("/core/config.py"):
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if not isinstance(node, ast.keyword) or not node.arg:
                    continue
                calls = [(kind, name) for child in ast.walk(node.value)
                         if isinstance(child, ast.Call)
                         for kind, name in [by_line.get(child.lineno, (None, None))]
                         if kind == "env" and child.lineno >= node.value.lineno]
                if len(set(calls)) == 1:
                    _, name = calls[0]
                    self.usages[(target, "env", name)].add(node.arg)
            settings_fields = {node.target.id: node for node in ast.walk(tree)
                               if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)}
            for name, field in {
                "LLM_PROVIDER": "llm_provider", "LLM_API_KEY": "llm_api_key",
                "EMBEDDING_PROVIDER": "embedding_provider", "EMBEDDING_API_KEY": "embedding_api_key",
                "DEVLOG_SERVICE_AUTH_SECRET": "service_auth_secret",
            }.items():
                self.usages[(target, "env", name)].add(field)
            validator = next(node for node in ast.walk(tree)
                             if isinstance(node, ast.FunctionDef) and node.name == "validate")
            checks = [node for node in ast.walk(validator) if isinstance(node, ast.If)]
            for key, fields in self.usages.items():
                for field in fields:
                    if field in settings_fields:
                        declaration = settings_fields[field]
                        self.add(*key, path, declaration.lineno, mode, "settings-field",
                                 value_type=ast.unparse(declaration.annotation))
                    for check in checks:
                        if any(isinstance(node, ast.Attribute) and node.attr == field
                               for node in ast.walk(check.test)):
                            self.add(*key, path, check.lineno, mode, "validation-branch")
        for match in re.finditer(r'\bchild_env\[\s*"('+ENV+r')"\s*\]\s*=', text):
            self.add(target, "env", match[1], path, line_at(text, match.start()), mode, "child-environment-export")
        for match in re.finditer(r'\b(?:child_)?env\.(?:setdefault|update)\(', text):
            start = match.end()
            for key in re.finditer(r'["\']('+ENV+r')["\']\s*[:,]', text[start:text.find(")", start)]):
                self.add(target, "env", key[1], path, line_at(text, start + key.start()), mode,
                         "child-environment-export")

    def compose(self, path, text):
        target = None
        in_environment = False
        section = None
        for number, line in enumerate(text.splitlines(), 1):
            if not line.startswith(" ") and line.strip() != "services:" and line.rstrip().endswith(":"):
                target = None
            service = re.match(r"^  ([\w-]+):\s*$", line)
            if service:
                target = COMPONENTS.get(service[1])
            if re.match(r"^    \w", line):
                in_environment = line.strip() == "environment:"
                section = line.strip().split(":")[0]
                setting = re.match(r"^    (image|command|user|restart|container_name):\s*(.+)", line)
                if setting and target:
                    self.add(target, "compose", setting[1], path, number, "compose", "service-setting", setting[2])
            node = re.match(r"^      (context|dockerfile|condition|interval|timeout|retries|start_period|test):\s*(.*)", line)
            if target and node and section in {"healthcheck", "build"}:
                self.add(target, "compose", f"{section}.{node[1]}", path, number, "compose",
                         "service-setting", node[2] if node[2] else None)
            if target and section in {"ports", "volumes", "extra_hosts"} and line.startswith("      - "):
                self.add(target, "compose", section, path, number, "compose", "service-setting")
            mapping = re.match(r"^      (" + ENV + r"):\s*(.*)", line)
            dest = None
            if mapping and in_environment and target:
                name, value = mapping.groups()
                dest = self.add(target, "env", name, path, number, "compose", "injected-environment",
                                value if "${" not in value else None)
            for match in PLACEHOLDER.finditer(line):
                name, _, default = match.groups()
                if not re.fullmatch(ENV, name):
                    continue
                source = self.add(target or "Compose", "compose-input", name, path, number,
                                  "compose", "interpolation-input", default)
                if dest and (PLACEHOLDER.fullmatch(mapping[2]) or mapping[2].startswith("${" + name + ":-${")):
                    self.join.append((dest, source))
                elif dest:
                    self.relationships.add((dest, source, "composed-or-conditional-input"))
                elif target and section == "ports":
                    dest_key = (target, "compose", section)
                    self.relationships.add((dest_key, source, "host-publication-input"))
            nested = re.search(r"\$\{(" + ENV + r"):-\$\{(" + ENV + r"):-([^{}]*)\}\}", line)
            if nested and dest:
                first = self.add(target, "compose-input", nested[1], path, number, "compose", "interpolation-input")
                second = self.add(target, "compose-input", nested[2], path, number, "compose", "conditional-fallback", nested[3])
                self.join.append((dest, first))
                self.relationships.add((dest, second, "conditional-fallback"))

    def supplemental(self, path, text):
        target = scope(path)
        job = "workflow"
        step = "definition"
        proxy_location = "server"
        realm_object = "realm"
        realm_client = 0
        realm_mapper = 0
        for number, line in enumerate(text.splitlines(), 1):
            if path.endswith(".ts"):
                for match in re.finditer(r'\b(?:process|import\.meta)\.env\.(' + ENV + r')', line):
                    fallback = re.search(r"\|\|\s*(['\"])(.*?)\1", line[match.end():])
                    self.add(target, "env", match[1], path, number,
                             "ci" if "/src/" not in path else "frontend", "frontend-consumer",
                             fallback[2] if fallback else None)
            if path == ".env.example":
                match = re.match(r"^(" + ENV + r")=(.*)$", line)
                if match:
                    self.add("Example", "example-env", match[1], path, number, "example", "example", match[2])
            elif path.endswith("Dockerfile"):
                match = re.match(r"^(FROM|USER|EXPOSE|ENTRYPOINT|CMD|HEALTHCHECK|WORKDIR)\s+(.+)$", line)
                if match:
                    self.add(target, "image", match[1], path, number, "image", "image-directive", match[2])
                for match in re.finditer(r"(?:\bENV\s+|\bARG\s+|^ +)("+ENV+r")=([^\\]+)", line):
                    self.add(target, "env", match[1], path, number, "image", "image-environment", match[2].strip())
            elif path.startswith(".github/workflows/"):
                declaration = re.match(r"^  ([\w-]+):\s*$", line)
                step_name = re.match(r"^ +-\s+name:\s*(.+)", line)
                if declaration:
                    job, step = declaration[1], "definition"
                if step_name:
                    step = re.sub(r"[^a-z0-9]+", "-", step_name[1].lower()).strip("-")
                match = re.match(r"^ +("+ENV+r"|(?:java|python|node)-version|retention-days):\s*(.+)", line)
                if match:
                    key = f"{job}.{step}.{match[1]}"
                    self.add(target, "ci", key, path, number, "ci", "workflow-input", match[2])
                match = re.match(r"^ +uses:\s*([^\s#]+)", line)
                if match and "@" in match[1]:
                    action = match[1].split("@")[0]
                    self.add(target, "ci", f"{job}.{step}.action:{action}", path, number, "ci", "workflow-action")
            elif path.startswith("frontend/src/environments/"):
                match = re.match(r"^ +(\w+):\s*([^{}]+?),\s*$", line)
                if match:
                    name = f"oidc.{match[1]}" if line.startswith("    ") else match[1]
                    self.add(target, "ts", name, path, number, "frontend", "frontend-environment", match[2])
            elif path.endswith(("/nginx.conf", "/proxy.conf.json")):
                location = re.match(r"^\s*location\s+(.+)\s*\{\s*$", line)
                if location:
                    proxy_location = location[1].strip()
                match = re.match(r'^\s*(listen|server_name|root|proxy_pass|proxy_http_version|proxy_set_header\s+\S+|add_header\s+\S+|try_files|"target"|"secure"|"changeOrigin")\s*:?\s+([^;]+)', line)
                if match:
                    self.add(target, "proxy", f"{Path(path).name}:{proxy_location}:{match[1]}",
                             path, number, "frontend", "proxy-directive", match[2])
            elif path.endswith("/devlog-realm.json"):
                match = re.match(r'^\s*"([\w.]+)"\s*:\s*([^{}]+)', line)
                if match and match[1] == "clientId":
                    realm_client += 1
                    realm_mapper = 0
                    realm_object = f"client-{realm_client}"
                if match and match[1] == "roles":
                    realm_object = "roles"
                if match and match[1] == "protocolMapper":
                    realm_mapper += 1
                if match and match[1] in {
                    "realm", "enabled", "sslRequired", "registrationAllowed", "accessTokenLifespan",
                    "clientId", "publicClient", "standardFlowEnabled", "directAccessGrantsEnabled",
                    "serviceAccountsEnabled", "redirectUris", "webOrigins", "protocol", "clientAuthenticatorType",
                    "protocolMapper", "included.client.audience", "access.token.claim",
                }:
                    name = f"{realm_object}.mapper-{realm_mapper}.{match[1]}" if len(line) - len(line.lstrip()) >= 10 else f"{realm_object}.{match[1]}"
                    self.add("Keycloak", "realm", name, path, number, "realm", "realm-import",
                             match[2].rstrip(","))
            elif path.endswith("pom.xml"):
                match = re.match(r"^\s*<(java.version|maven.compiler.\w+|[^ <>]+.version|skipTests)>([^<]+)", line)
                if match:
                    self.add(target, "build", f"{path}:{match[1]}", path, number, "ci", "maven-property", match[2])
            elif path.endswith("maven-wrapper.properties"):
                match = re.match(r"^([\w.-]+)=(.*)", line)
                if match:
                    self.add(target, "build", f"{path}:{match[1]}", path, number, "ci", "wrapper-property", match[2])
            elif path.endswith(("angular.json", "pyproject.toml", "package.json", "playwright.config.ts", "launch.json")):
                match = re.match(r'^\s*"?([\w-]+)"?\s*[:=]\s*(.+)', line)
                if match and match[1] in {
                    "defaultConfiguration", "fileReplacements", "proxyConfig", "outputPath", "budgets",
                    "optimization", "sourceMap", "requires-python", "engines", "port", "runtimeExecutable",
                    "runtimeArgs", "server", "baseURL", "webServer", "browser", "production", "development",
                    "env", "args",
                }:
                    self.add(target, "build", f"{path}:{match[1]}@{number}", path, number, "ci",
                             "build-or-launch-setting", match[2])

    def scan(self, path, text):
        if path.endswith((".java", ".py", ".ts")):
            self.code[path] = text
        if path.endswith(".properties") and "/application" in path:
            self.properties(path, text)
        elif path.endswith(".java"):
            self.java(path, text)
        elif path.endswith(".py"):
            self.python(path, text)
        elif path.startswith("docker-compose"):
            self.compose(path, text)
        else:
            self.supplemental(path, text)

    def trace(self):
        for key, fields in self.usages.items():
            for path, text in self.code.items():
                if path == "ai-engine/app/core/config.py" or not path.startswith("ai-engine/app/"):
                    continue
                for field in fields:
                    for match in re.finditer(r"\b(?:settings|get_settings\(\))\." + re.escape(field) + r"\b", text):
                        self.add(*key, path, line_at(text, match.start()), "python", "settings-consumer")
        for key in list(self.items):
            target, kind, name = key
            if target == "Frontend" and kind == "ts":
                reference = name.split(".")[0]
                for path, text in self.code.items():
                    if not path.startswith("frontend/src/app/"):
                        continue
                    match = re.search(r"(?:\benvironment\b|inject\(APP_ENVIRONMENT\))\." +
                                      re.escape(reference) + r"\b", text)
                    if match:
                        self.add(*key, path, line_at(text, match.start()), "frontend", "frontend-consumer")


def build_groups(inventory):
    parents = {key: key for key in inventory.items}

    def root(key):
        while parents[key] != key:
            key = parents[key]
        return key

    def merge(first, second):
        if first in parents and second in parents:
            parents[root(second)] = root(first)

    for first, second in inventory.join:
        merge(first, second)
    # These are the same interpolation input in the checked-in Compose
    # document, not a claim about the database's persisted name.
    merge(("PostgreSQL", "compose-input", "POSTGRES_DB"), ("Core", "compose-input", "POSTGRES_DB"))
    preferred = {}
    for name, keys in (REVIEWED | MAPPINGS).items():
        present = [key for key in keys if key in parents]
        if not present:
            raise ValueError(f"No evidence for {name}")
        for key in present[1:]:
            merge(present[0], key)
        preferred[present[0]] = name
    for key in sorted(parents):
        if key[1] != "example-env":
            continue
        matching = {root(other) for other in parents
                    if other[2] == key[2] and other[1] == "compose-input"}
        if not matching:
            matching = {root(other) for other in parents
                        if other[2] == key[2] and other[1] == "env"}
        if len(matching) == 1:
            merge(next(iter(matching)), key)
    groups = defaultdict(list)
    for key in sorted(parents):
        groups[root(key)].append(key)
    order = {"spring": 0, "persisted": 1, "env": 2, "ts": 3, "compose-input": 4}
    ids = {root(key): value for key, value in preferred.items()}
    for group, members in groups.items():
        if group not in ids:
            signature = min(members, key=lambda x: (order.get(x[1], 5), x))
            ids[group] = ".".join(re.sub(r"[^a-z0-9._-]+", "-", x.lower()).strip("-") for x in signature)
    if len(set(ids.values())) != len(ids):
        raise ValueError("Nonunique parameter IDs")
    return groups, {key: ids[root(key)] for key in inventory.items}


def family(keys):
    """Assign one work lot; responsibility and action are independent."""
    names = " ".join(x[2].lower() for x in keys)
    kinds = {key[1] for key in keys}
    components = {key[0] for key in keys}
    if ("persisted" in kinds and "aiuserconfiguration." in names) or re.search(
        r"(^|[\s.])(llm[_-](?:provider|model)|chatgpt[_-]|anthropic[_-]|embedding_provider)", names
    ):
        return "3-providers"
    if "compose-input" in kinds and re.search(r"(?:^| )\w+_port\b", names):
        return "1-bootstrap-network-storage"
    if SENSITIVE.search(names) or re.search(r"oidc|keycloak|(?:^|[\s.])kc_|mcp\.actor|mcp\.agent|cors|audience", names):
        return "2-identity"
    if kinds & {"build", "ci", "image"} and kinds <= {"build", "ci", "image", "env"}:
        return "7-build-ci-deployment"
    if "Frontend" in components and kinds & {"proxy", "ts"}:
        return "6-frontend"
    if components & {"MCP Server", "MCP Supervisor"} and not components & {"Core", "AI Engine"}:
        return "5-mcp"
    if re.search(r"retrieval|ranking|repository.context|story.context|query.understanding|"
                 r"observation|\.collect|history.context|llm[_-]|embedding", names):
        return "4-execution-retrieval"
    if re.search(r"\bdb_|postgres|datasource|port\b|(?:base|host)[-_.]?url|store.path|workspace.root|flyway|^ports$|^volumes$|^extra_hosts$", names):
        return "1-bootstrap-network-storage"
    return "8-technical-historical"


def guidance(keys, lot, evidence):
    names = " ".join(x[2].lower() for x in keys)
    kinds = {x[1] for x in keys}
    if SENSITIVE.search(names):
        return ("B", "Installation security authority or AI Engine for provider credentials",
                "retain-protected", "Required only for dependent capability; never merge or expose based on name.",
                ["authentication, secret lifecycle or capability gating"])
    if evidence == "declaration-only":
        return ("UNKNOWN", "Open", "investigate", "No change without a consumer or binding contract.",
                ["Effect unresolved"])
    if "persisted" in kinds and ("aiuserconfiguration." in names or "source." in names):
        if re.search(r"lastconfiguration|origin", names):
            return ("E", "Core", "preserve", "Derived state or metadata; not an installation knob.",
                    ["configuration readiness or selection provenance"])
        return ("C", "Authenticated user; validated and stored by Core", "preserve",
                "User selection or permitted parameter; retain in the existing product model.",
                ["provider/model selection or project source settings, not execution authorization"])
    if lot == "2-identity":
        return ("D", "Installation identity administrator", "preserve", "Administrative when topology varies.",
                ["identity, authorization or browser trust"])
    if lot == "1-bootstrap-network-storage":
        return ("A", "Installation administrator", "preserve", "Conditional on topology; prefer safe defaults.",
                ["network reachability, bootstrap or storage continuity"])
    if lot == "3-providers":
        return ("D", "Installation capability policy; user selections remain Core-owned", "preserve",
                "Conditional on provider integration; no activation or fallback change inferred.",
                ["provider availability and possible external effects"])
    if lot == "4-execution-retrieval":
        return ("F", "Core execution-policy owner; operator controls authorized overrides", "preserve",
                "Outside standard UI; no change to execution semantics, budgets or ranking.",
                ["retrieval, limits, diagnostics or governed external effects"])
    if lot == "7-build-ci-deployment":
        return ("E", "Release or CI maintainer", "preserve",
                "Versioned build and validation input, not a user runtime setting.",
                ["artifact production or test execution"])
    if lot == "5-mcp":
        return ("F", "Installation/MCP operator; host client chooses integration",
                "preserve", "Keep only for clients or operations relying on it; verify before narrowing.",
                ["MCP lifecycle, diagnostic or operation behavior"])
    return ("E", "Component maintainer", "preserve", "Not shown to require standard user exposure.",
            ["Component behavior; see consumers and role"])


def consolidate(inventory, reviewed):
    groups, key_to_id = build_groups(inventory)
    relations = defaultdict(set)
    for first, second, relation in inventory.relationships:
        from_id, to_id = key_to_id[first], key_to_id[second]
        if from_id != to_id:
            relations[from_id].add((to_id, relation))

    result = []
    for keys in groups.values():
        identity = key_to_id[keys[0]]
        prior = reviewed.get(identity, {})
        evidence = sorted(({"binding": list(key), **fact} for key in keys for fact in inventory.items[key]),
                          key=lambda x: (x["binding"], x["source"], x["role"]))
        sources = sorted({f["source"] for f in evidence})
        modes = sorted({f["mode"] for f in evidence})
        components = sorted({k[0] for k in keys} - {"Example"})
        aliases = sorted({k[2] for k in keys})
        targets = {f["source"] for f in evidence if f["role"] in {
            "java-property-reference", "nested-java-reference", "java-direct-reference",
            "declared-binding", "conditional-property", "python-read", "settings-consumer", "frontend-consumer",
            "persisted-field", "service-setting", "build-or-launch-setting", "workflow-action", "workflow-input",
            "realm-import", "image-directive", "proxy-directive",
        }}
        grade = ("reviewed" if prior else "static-binding" if targets else
                 "static-routing" if any(f["role"] == "injected-environment" for f in evidence) else "declaration-only")
        lot = family(keys)
        responsibility, owner, action, necessity, impacts = guidance(keys, lot, grade)
        sensitive = any(SENSITIVE.search(alias) for alias in aliases)
        defaults = [{"source": f["source"], "role": f["role"], "value": f["default"]}
                    for f in evidence if "default" in f]
        verified_types = sorted({f["declaredType"] for f in evidence if "declaredType" in f})
        validation = sorted({f["source"] for f in evidence if f["role"] == "validation-branch"})
        related = [{"id": other, "relationship": kind} for other, kind in sorted(relations[identity])]

        entry = {
            "id": identity, "family": lot, "aliases": aliases, "components": components,
            "consumers": sorted(targets), "technicalReferences": sources,
            "sources": modes, "precedenceByMode": {m: MODES[m] for m in modes},
            "type": verified_types or "See bindings and value evidence; exact semantic type unresolved",
            "validation": validation or "Binding/reader reference attached where found; validator, bounds and invalid-value behavior not inferred.",
            "defaults": defaults,
            "required": "Unresolved individually; a declaration or default does not establish a bootstrap requirement.",
            "sensitivity": "protected or credential-related" if sensitive else "not detected as a secret; no arbitrary values exported",
            "currentOwner": "Source/configuration operator or component owner as indicated by lifecycle; actual installation authority unobserved.",
            "targetOwner": owner, "lifecycle": modes,
            "applicationTimingByMode": {m: APPLICATION_TIMING[m] for m in modes},
            "changeFrequency": "Actual frequency not measured; change through the cited source's lifecycle.",
            "dependencies": related, "impacts": impacts, "configurability": necessity,
            "responsibility": [responsibility], "action": action,
            "migration": "Preserve current behavior and explicit settings; no change without consumer, precedence and compatibility verification.",
            "evidence": grade, "unknowns": [
                "Effective runtime value not inspected.",
                "Semantic validator, operational exposure and requiredness are not established beyond cited evidence.",
            ],
            "bindingEvidence": evidence,
        }
        # Hand-reviewed details remain authoritative only for the prior review;
        # aliases, bindings and references always come from the pinned scan.
        if prior:
            for field in ("type", "validation", "required", "sensitivity", "currentOwner",
                          "targetOwner", "lifecycle", "impacts", "configurability", "responsibility",
                          "action", "migration", "unknowns"):
                entry[field] = prior[field]
            entry["precedenceByMode"].update(prior.get("reviewedPrecedence", prior["precedenceByMode"]))
            entry["reviewedPrecedence"] = prior.get("reviewedPrecedence", prior["precedenceByMode"])
            entry["reviewNotes"] = prior.get("reviewNotes", prior["evidence"])
            entry["reviewedDefaults"] = prior.get("reviewedDefaults", prior["defaults"])
            entry["reviewedDependencies"] = RELATIONS.get(identity, prior.get("reviewedDependencies", prior["dependencies"]))
        if identity in ACTION_REVIEW:
            category, recommendation, authority, why, migration = ACTION_REVIEW[identity]
            entry.update(responsibility=[category], action=recommendation, targetOwner=authority,
                         configurability=why, migration=migration)
            if recommendation == "candidate-derivation":
                entry["rationalizationTags"] = ["G"]
            if recommendation == "candidate-deprecation-investigation":
                entry["rationalizationTags"] = ["H"]
        result.append(entry)
    return sorted(result, key=lambda x: (x["family"], x["id"]))


def baseline(entries, files):
    facts = [fact for row in entries for fact in row["bindingEvidence"]]
    bindings = {tuple(fact["binding"]) for fact in facts}
    env = {name for _, kind, name in bindings if kind in {"env", "compose-input", "example-env"}}
    by_family = {}
    for row in entries:
        group = by_family.setdefault(row["family"], Counter())
        group["logicalCandidates"] += 1
        group["bindingKeys"] += len({tuple(f["binding"]) for f in row["bindingEvidence"]})
        group[row["evidence"]] += 1
    gaps = {row["id"] for row in entries if row["evidence"] in {"declaration-only", "static-routing"}}
    scalar_conflicts = []
    for row in entries:
        defaults = defaultdict(set)
        for date in row["defaults"]:
            value = date["value"]
            if isinstance(value, (str, bool, int, float)):
                defaults[date["role"]].add(json.dumps(value))
        if len(set().union(*defaults.values())) > 1:
            scalar_conflicts.append(row["id"])
    return {
        "pinnedFilesScanned": files, "occurrencesDeduplicated": len(facts),
        "scopedCandidateKeys": len(bindings), "environmentAndInterpolationNames": len(env),
        "logicalCandidates": len(entries),
        "logicalCandidatesWithBindingOrManualReview": len(entries) - len(gaps),
        "logicalCandidatesWithMultipleDistinctNames": sum(len(e["aliases"]) > 1 for e in entries),
        "extraScopedBindings": len(bindings) - len(entries),
        "multipleConsumerComponents": [
            row["id"] for row in entries if len(set(row["components"]) - {"Compose", "Example"}) > 1
        ],
        "declarationOrRoutingOnly": sorted(gaps),
        "differingWhitelistedScalarsForReview": sorted(scalar_conflicts),
        "unresolvedClassification": sum("UNKNOWN" in e["responsibility"] for e in entries),
        "knownSurfaces": {
            "baseComposeOperatorInterpolationNames": len({
                f["binding"][2] for f in facts if f["source"].startswith("docker-compose.yml:")
                and f["binding"][1] == "compose-input"
            }),
            "devOrTestNamedInputsConfirmed": sorted({
                f["binding"][2] for f in facts if (
                    f["source"].startswith(("frontend/playwright.config.ts:", ".github/workflows/quality.yml:"))
                    and f["binding"][2].split(".")[-1].startswith(("PLAYWRIGHT_", "DEVLOG_TRADING_OS_REPOSITORY"))
                )
            }),
            "currentAiUiDirectControlsVerified": ["provider", "selected model", "Advanced maxOutputTokens", "API-key entry when applicable"],
            "currentBaseComposeBlankInputsRequiredByDefaultOAuthValidation": [
                "CHATGPT_EXT_AGENT_HOST_ID", "DEVLOG_CREDENTIAL_ENCRYPTION_KEY", "DEVLOG_SERVICE_AUTH_SECRET",
            ],
            "completeCurrentStandardRequiredOrExposed": "UNKNOWN — launch- and installation-specific alternatives and visibility not fully verified.",
        },
        "withoutFullIndividualReview": len(entries) - sum(e["evidence"] == "reviewed" for e in entries),
        "evidenceLevels": dict(Counter(row["evidence"] for row in entries)),
        "byFamily": {key: dict(value) for key, value in sorted(by_family.items())},
        "actions": dict(Counter(row["action"] for row in entries)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Replace the generated Story-local JSON")
    mode.add_argument("--check", action="store_true", help="Verify the saved JSON matches a fresh scan")
    mode.add_argument("--baseline", action="store_true", help="Print derived counts without writing")
    args = parser.parse_args()
    current = json.loads(CATALOG.read_text(encoding="utf-8"))
    selected_paths = [path for path in git("ls-tree", "-r", "--name-only", REVISION).splitlines()
                      if relevant(path)]
    archive = subprocess.check_output(["git", "archive", REVISION, "--", *selected_paths], cwd=REPOSITORY)
    inventory = Inventory()
    with tarfile.open(fileobj=BytesIO(archive)) as source:
        for path in sorted(selected_paths):
            with source.extractfile(path) as stream:
                inventory.scan(path, stream.read().decode("utf-8", errors="replace"))
    inventory.trace()
    rows = consolidate(inventory, {row["id"]: row for row in current["entries"] if row["id"] in REVIEWED})
    result = {
        "schemaVersion": 2,
        "referenceRevision": REVISION,
        "status": "BOUNDED_STATIC_CATALOG",
        "scope": "Versioned reference scan and retained hand review; unknowns are not presumed unused or safe to change.",
        "sharedContractsMatrix": "rationalization-review.md#shared-parameters-and-contracts-ac14",
        "unmeasuredSurfaces": [
            "Installed host environment, active .env and credential material are out of observation scope.",
            "External deployment overlays are named in the review, not folded into the pinned counts.",
            "Arbitrary dynamic property keys, dependency defaults, unrelated repository settings and local client extensions are not exhaustive.",
        ],
        "classificationLegend": current["classificationLegend"] | {"UNKNOWN": "responsibility not demonstrated"},
        "baseline": baseline(rows, len(selected_paths)),
        "entries": rows,
    }
    encoded = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.baseline:
        print(json.dumps(result["baseline"], indent=2))
    elif args.write:
        CATALOG.write_text(encoded, encoding="utf-8")
    elif CATALOG.read_text(encoding="utf-8") != encoded:
        raise SystemExit("Saved catalog differs from pinned scan and retained review")
    else:
        print(f"Catalog verified: {len(rows)} unique logical candidate IDs")


if __name__ == "__main__":
    main()
