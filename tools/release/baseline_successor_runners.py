"""AC34 runners: establish the prospective baseline, then consume it with a V111 successor.

The ordering and the identity expectations live here; the acceptance decision lives in
baseline_successor_gate.py. Everything that needs Docker, Keycloak or the standalone
installer is injected, and `real_dependencies()` is the only place those modules are
imported, so unit tests exercise the real ordering, redaction and binding without them.

Credentials are generated per run, passed to the existing provisioning path over stdin,
never written to files or argv, and removed from diagnostics. Failure evidence is redacted.
"""

import argparse
import contextlib
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import baseline_successor_gate as gate

FAILURE_NAME = "baseline-successor-failure.json"
# Pinned authenticated predecessor for the isolated AC34 fixture (tools/operations pin ops-23).
OPERATIONS_PREDECESSOR_SHA = "c04577d64174f8e776b1313fd5ceeb82c781fd12710a529aa8b0a04a6e14d5e8"
JWT = re.compile(r"eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}")
# Every ephemeral value generated in this process; used only for redaction.
_EPHEMERAL = []


def ephemeral_credentials():
    """Synthetic human credentials for one isolated rehearsal; never persisted."""
    credentials = {
        "username": "rehearsal-" + secrets.token_hex(6),
        "password": secrets.token_urlsafe(24),
        "adminUsername": "rehearsal-admin-" + secrets.token_hex(4),
        "adminPassword": secrets.token_urlsafe(24),
    }
    _EPHEMERAL.extend((credentials["password"], credentials["adminPassword"]))
    return credentials


def redact(text):
    """Remove every ephemeral value and token-shaped string from diagnostic text."""
    for value in _EPHEMERAL:
        text = text.replace(value, "[REDACTED]")
    return JWT.sub("[REDACTED]", text)


def require_subject(value):
    try:
        return str(uuid.UUID(str(value)))
    except ValueError as error:
        raise gate.GateRefusal("provisioned human subject is not an exact UUID") from error


def establish(*, run_baseline, root, installation, predecessor, observed, operation_id,
               subject, image, identity, human):
    """Run the protected establishment ceremony and bind its outcome to this run's identities."""
    outcome = run_baseline(root, operation_id, subject, image=image, username=human["username"],
                           password=human["password"], identity=identity)
    return {**outcome, "installationId": installation,
            "predecessorOperationsManifestSha256": predecessor,
            "candidateManifestSha256": observed["candidateManifestSha256"],
            "releaseManifestSha256": observed["releaseManifestSha256"]}


def consume(*, install_operations, observe, root, successor_archive):
    """Install the same-run successor through install-operations and record what was observed."""
    observed = observe(root)
    result = install_operations(root, successor_archive)
    return {"installResult": result,
            "candidateManifestSha256": observed["candidateManifestSha256"],
            "releaseManifestSha256": observed["releaseManifestSha256"]}


def rehearse(output_directory, *, run_id, source_sha, candidate_sha, migrations, predecessor_sha,
             build_successor, open_fixture, establish_step, consume_step):
    """Order the real steps. The successor is built first so its digest is fixed before the
    fixture starts; the gate then refuses anything that is not bound to these identities."""
    gate.require_capability(migrations)
    successor_archive, successor_sha = build_successor()
    # D44: a manager cannot be its own successor. Refuse before any fixture or ceremony starts.
    if successor_sha == predecessor_sha:
        raise gate.GateRefusal("the successor must be distinct from the establishing Operations manager")
    with open_fixture(predecessor_sha) as fixture:
        expected = {
            "installationId": fixture["installationId"],
            "predecessorOperationsManifestSha256": predecessor_sha,
            "successorOperationsManifestSha256": successor_sha,
            "candidateManifestSha256": candidate_sha,
            "runId": run_id,
            "sourceSha": source_sha,
        }
        return gate.run_gate(
            output_directory,
            expected=expected,
            migrations=migrations,
            establish=lambda: establish_step(fixture),
            install_successor=lambda: consume_step(fixture, successor_archive),
        )


# Compatible establishing manager for the published V111 candidate (D41, pinned by ops-24 run 50941206935).
ESTABLISHING_OPERATIONS_SHA = "464c0b56675a756c6f0f29f491415c91d11061b6d18bf85ed07f19a0cb2fb966"
SUCCESSOR_OPERATIONS_VERSION = "ops-25"


def _hex_digest(value):
    return str(value).removeprefix("sha256:")


def load_published_candidate(directory, *, verifier=None):
    """Verify an acquired, published Development candidate and return its exact identities.

    The candidate is checked by the production candidate verifier. The release manifest is read
    from the candidate's own release artifact and must hash to the digest the candidate declares.
    """
    import hashlib

    import development_candidate

    kwargs = {} if verifier is None else {"verifier": verifier}
    manifest, identity = development_candidate.verify_candidate(Path(directory), **kwargs)
    candidate_sha = _hex_digest(identity)
    release_bytes = (Path(directory) / "releaseManifest.artifact").read_bytes()
    release_sha = hashlib.sha256(release_bytes).hexdigest()
    declared = _hex_digest(manifest["artifacts"]["releaseManifest"]["digest"])
    if release_sha != declared:
        raise gate.GateRefusal("published release manifest differs from the candidate's declared digest")
    return {"directory": str(Path(directory)), "candidateSha": candidate_sha, "releaseSha": release_sha, "releaseBytes": release_bytes,
            "sourceSha": manifest["source"]["revision"]}


def materialize_standalone_asset(published, view):
    """Expose the verified standalone bytes under the name the release manifest declares.

    The store keeps the standalone artifact as `standalone.artifact`; the installer's verified_bundle
    looks for the release manifest's asset name inside the candidate directory. The bytes are copied into a
    separate view directory only after their digest is checked against the release manifest. The store is
    never modified.
    """
    import hashlib
    import json as _json
    import shutil

    published = Path(published)
    release_bytes = (published / "releaseManifest.artifact").read_bytes()
    release = _json.loads(release_bytes)
    view = Path(view)
    view.mkdir(mode=0o700, parents=True, exist_ok=True)
    # The release manifest is the file the installer names as release-manifest.json.
    (view / "release-manifest.json").write_bytes(release_bytes)
    # Each release asset is exposed under the name the release manifest declares, after its digest check.
    for key, artifact in (("standalone", "standalone.artifact"),
                          ("deploymentManager", "deploymentManager.artifact"),
                          ("compatibilityReport", "compatibilityReport.artifact")):
        declared = release["artifacts"][key]
        data = (published / artifact).read_bytes()
        if hashlib.sha256(data).hexdigest() != declared["sha256"]:
            raise gate.GateRefusal(f"published {key} artifact differs from the release manifest digest")
        (view / declared["asset"]).write_bytes(data)
    return view


def build_successor_bundle(work, establishing_sha, candidate_sha, release_sha, source_sha, workflow_sha):
    """Build a same-run Development successor that names the establishing manager as its predecessor.

    The builder accepts an authenticated bootstrap predecessor only for Development targets, so this
    successor is distinct from the establishing manager and cannot name any other predecessor.
    """
    import argparse

    if not re.fullmatch(r"[0-9a-f]{64}", establishing_sha):
        raise gate.GateRefusal("successor requires the exact establishing manifest digest")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "operations"))
    import build_operations_bundle
    result = build_operations_bundle.build(argparse.Namespace(
        output=str(Path(work) / "successor-operations"), version=SUCCESSOR_OPERATIONS_VERSION,
        source_sha=source_sha, workflow_path=".github/workflows/operations-release.yml",
        workflow_sha=workflow_sha, legacy_release=[], operations_predecessor=[],
        application_target=[], development_target=[f"{candidate_sha}:{release_sha}"],
        bootstrap_operations_predecessor=establishing_sha, retain_source_release="",
    ))
    return Path(result["archive"]), result["operationsManifestSha256"]


def activate_development(run_manager, root, candidate_sha, backup, recovery_identity):
    """Run the production Development activation through the selected manager's own CLI.

    The protected path is `development-update <root> <candidate> <backup> <recovery identity>`.
    It asks for explicit confirmation on stdin; the rehearsal supplies that confirmation for
    this single fixture only and never writes the Development selector or markers itself.
    """
    candidate_sha = _hex_digest(candidate_sha)
    if not re.fullmatch(r"[0-9a-f]{64}", candidate_sha):
        raise gate.GateRefusal("activation requires the exact candidate manifest digest")
    completed = run_manager(["development-update", str(root), "sha256:" + candidate_sha,
                             str(backup), str(recovery_identity)], stdin="yes\n")
    if completed.get("exitCode", 1) != 0:
        # Bounded and redacted: the manager's own output names the refusal; no ephemeral value is kept.
        tail = redact(json.dumps({"exitCode": completed.get("exitCode"),
                                  "stdoutTail": str(completed.get("stdout", ""))[-1200:],
                                  "stderrTail": str(completed.get("stderr", ""))[-1200:]}, sort_keys=True))
        raise gate.GateRefusal("protected Development activation did not complete: " + tail)
    return completed


def image_diagnostic(root):
    """Read-only evidence for a refused fixture start: image variables and rendered image names.

    Values are image references only; no credential, secret or .env value other than *_IMAGE is recorded.
    """
    overrides = os.environ.get("RELEASE_REGISTRY_OVERRIDE", "")
    evidence = {"overridePresent": bool(overrides)}
    try:
        evidence["overrideKeys"] = len(json.loads(overrides)) if overrides else 0
    except ValueError:
        evidence["overrideKeys"] = "malformed"
    try:
        lines = (Path(root) / ".env").read_text(encoding="utf-8").splitlines()
        evidence["envImages"] = {line.split("=", 1)[0]: line.split("=", 1)[1]
                                 for line in lines if re.match(r"^[A-Z_]+_IMAGE=", line)}
    except OSError as error:
        evidence["envImages"] = f"unreadable: {type(error).__name__}"
    try:
        import candidate_upgrade as cu

        rendered = json.loads(cu.action(Path(root), "config", "--format", "json", timeout=60))
        evidence["renderedImages"] = {name: spec.get("image") for name, spec in rendered.get("services", {}).items()}
    except Exception as error:  # diagnostic only; the refusal itself is still raised
        evidence["renderedImages"] = f"unavailable: {type(error).__name__}"
    return evidence


def describe(error):
    """The refusal and every cause in its chain, so the bounded diagnostic names the real fault."""
    parts, seen = [], set()
    current = error
    while current is not None and id(current) not in seen and len(parts) < 6:
        seen.add(id(current))
        parts.append(f"{type(current).__name__}: {current}")
        current = current.__cause__ or current.__context__
    return " <- ".join(parts)


def write_failure(output_directory, error):
    """Retain a bounded, redacted failure record; no ephemeral value is ever written."""
    path = Path(output_directory) / FAILURE_NAME
    path.write_text(json.dumps({"schemaVersion": 1, "result": "REFUSED",
                                "reason": redact(describe(error))[:4000]},
                               sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    return path


def write_disposable_policy(root):
    """Create the disposable installation's Development policy with the production validator's exact schema."""
    path = Path(root) / ".development-policy.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"schemaVersion": 1, "enabled": True, "scope": "DISPOSABLE"}, sort_keys=True) + "\n")
    import deploy
    if deploy.development_policy(Path(root))["scope"] != "DISPOSABLE":
        raise gate.GateRefusal("disposable Development policy did not validate")


def require_predecessor_identity(declared, predecessor_raw, target_raw):
    """The fixture source must be the candidate's declared predecessor and never the target itself."""
    predecessor = "sha256:" + hashlib.sha256(predecessor_raw).hexdigest()
    if predecessor != declared:
        raise gate.GateRefusal("fixture source does not match the candidate's declared predecessor")
    if predecessor == "sha256:" + hashlib.sha256(target_raw).hexdigest():
        raise gate.GateRefusal("fixture source must differ from the target release")


def tree_digests(directory):
    return {str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(Path(directory).rglob("*")) if path.is_file()}


def required_attestation_subjects(candidate_directory, candidate_sha):
    """The subject digests the production verifier attests: manifest, payload and the three images."""
    manifest = json.loads((Path(candidate_directory) / "candidate-manifest.json").read_bytes())
    return ["sha256:" + _hex_digest(candidate_sha), manifest["payload"]["digest"],
            *(manifest["artifacts"][name]["digest"] for name in ("core", "ai-engine", "frontend"))]


def activation_evidence(cu, root, completed):
    """Read-only observations after a successful protected update; a failed read is reported, not hidden."""
    def read(source):
        try:
            return redact(str(source()).strip())[-1500:]
        except Exception as error:
            return f"unavailable: {type(error).__name__}"

    return {
        "managerOutput": read(lambda: completed.get("stdout", "")),
        "activeRelease": read(lambda: (root / ".active-release").read_text(encoding="ascii")),
        "activeTarget": read(lambda: (root / ".active-development-target.json").read_text(encoding="utf-8")),
        "activeOperations": read(lambda: (root / ".active-operations").read_text(encoding="ascii")),
        "migrations": read(lambda: cu.action(
            root, "exec", "-T", "postgres", "psql", "-X", "-U", "devlog_bootstrap", "-d", "devlog_ai", "-Atc",
            "SELECT version || ':' || success FROM flyway_schema_history WHERE version IN ('109','110','111')")),
        "services": read(lambda: cu.action(root, "ps", "--format", "{{.Service}} {{.State}} {{.Health}}")),
    }


def real_dependencies(work, built, operations_predecessor, auth_image, establisher_directory=None, published=None,
                      predecessor_release=None, attestation_log=None):
    """Compose the existing isolated fixture, PTY ceremony and same-run Operations helpers.

    Imported lazily: these modules need Docker and the standalone installer tree.
    """
    import hashlib
    from unittest import mock

    # The script directory is tools/release; the ceremony lives in tools/operations and the standalone
    # installer in tools/standalone. Make both importable before importing them.
    tools = Path(__file__).resolve().parents[1]
    for directory in ("operations", "standalone"):
        if str(tools / directory) not in sys.path:
            sys.path.insert(0, str(tools / directory))
    import baseline_interactive_rehearsal as ceremony
    import candidate_upgrade as cu
    import deploy
    import fresh_cutover
    import release

    # Read now: open_fixture clears the environment, so reading it there finds nothing (run 51070192245).
    job_token = os.environ.get("GH_TOKEN")
    if job_token:
        _EPHEMERAL.append(job_token)  # redacted from any activation output

    # Rehearsal-only: release Compose files must name the local registry references.
    cu.map_release_compose_images(deploy)

    if published is None:
        raw = (built / release.MANIFEST).read_bytes()
        candidate_sha = hashlib.sha256(raw).hexdigest()
    else:
        # The published V111 candidate: its verified release bytes, never a rebuilt candidate.
        raw = published["releaseBytes"]
        candidate_sha = published["releaseSha"]
    source = json.loads(raw)
    # The fixture installs the candidate's declared predecessor, never the target. Activation and the
    # successor keep the candidate identity above.
    fixture_built, fixture_raw = built, raw
    if predecessor_release is not None:
        if published is None:
            raise gate.GateRefusal("a predecessor source requires the published candidate")
        fixture_raw = (Path(predecessor_release) / release.MANIFEST).read_bytes()
        candidate = json.loads((Path(published["directory"]) / "candidate-manifest.json").read_bytes())
        require_predecessor_identity(candidate["compatibility"]["predecessorManifestSha256"], fixture_raw, raw)
        fixture_built = Path(predecessor_release)
    fixture_source = json.loads(fixture_raw)
    # The authenticated ops predecessor: pinned bytes plus provenance, verified by the existing
    # bootstrap predecessor check. Its manifest digest is the identity the successor must name.
    import authenticated_bootstrap_predecessors as pinned
    pin, predecessor_archive, _bundle = pinned.verify_directory(operations_predecessor, OPERATIONS_PREDECESSOR_SHA)
    predecessor_sha = pin["manifestSha256"]
    # The bootstrap predecessor (ops-23) must be the selection before the establishing manager is installed.
    bootstrap_sha = pin["manifestSha256"]
    # The compatible establishing manager is verified by its pin; the candidate-declaring manager is
    # the only manager that may establish the baseline (D41/D42).
    establisher = None
    if establisher_directory is not None:
        establisher_pin, establisher_archive, _establisher_bundle = pinned.verify_directory(
            establisher_directory, ESTABLISHING_OPERATIONS_SHA)
        establisher = (establisher_pin["manifestSha256"], establisher_archive)
    # The release predecessor is the fixed transition predecessor the candidate rehearsal already uses.
    predecessor_directory = cu.verify_predecessor(work / "predecessors", *cu.FULL_TRANSITION_PREDECESSOR)

    def observe(root):
        return fresh_cutover._baseline_runtime_observations(root, deploy.maintenance.installation_identity(root))

    def build_successor():
        if establisher is None or published is None:
            archive, built_bundle = cu.build_operations(
                work, predecessor_directory, raw, source["source"]["sha"], source["workflow"]["sha"])
            return archive, built_bundle["operationsManifestSha256"]
        return build_successor_bundle(work, establisher[0], published["candidateSha"],
                                      published["releaseSha"], source["source"]["sha"],
                                      source["workflow"]["sha"])

    fixture_identity = work / "fixture-identity.age"
    deploy.run_command(["age-keygen", "-o", str(fixture_identity)], cwd=work)

    @contextlib.contextmanager
    def open_fixture(expected_predecessor):
        root, environment = cu.isolated_fixture(work, fixture_built, fixture_source, fixture_raw,
                                                predecessor_directory, fixture_identity)
        with mock.patch.dict(os.environ, environment, clear=True):
            cu.check_compose_isolation(root, fixture_source)
            try:
                try:
                    cu.start_fixture(root, "prospective baseline")
                except Exception as error:
                    raise gate.GateRefusal(
                        "fixture start diagnostic: " + json.dumps(image_diagnostic(root), sort_keys=True)
                    ) from error
                deploy.observe_runtime(root, fixture_source)
                cu.seed(root)
                staged = work / "predecessor-staged"
                deploy.operations.extract_archive(predecessor_archive, staged)
                cu.install_staged_operations(root, staged / "deploy.py", predecessor_archive, work)
                selected = deploy.operations.classify(root)
                if selected.state != "SELECTED" or selected.digest != bootstrap_sha:
                    raise gate.GateRefusal(
                        "isolated fixture does not select the bootstrap predecessor: "
                        + json.dumps({"state": str(selected.state), "digest": str(selected.digest),
                                      "expected": bootstrap_sha}, sort_keys=True)
                    )
                if establisher is not None:
                    # D41/D42: install and select the compatible establishing manager through the
                    # selected predecessor's own install path, then require it to be the selection.
                    cu.install_staged_operations(root, staged / "deploy.py", establisher[1], work)
                    staged_establishing = work / "establisher-staged"
                    deploy.operations.extract_archive(establisher[1], staged_establishing)
                    if deploy.operations.classify(root).digest != establisher[0]:
                        raise gate.GateRefusal("establishing Operations manager is not the selection")
                # D42/D45: the protected activation of the published V111 candidate, executed by the
                # selected establishing manager through its own development-update CLI. The update creates
                # and verifies its own backup; it needs the fixture age identity that the backup recipient
                # was configured with, and a DEVLOG_DEVELOPMENT_STORE whose development/candidates holds
                # the acquired candidate. Markers are written only by that production path.
                if published is not None and establisher is not None:
                    store = Path(published["directory"]).parents[2]
                    backup = work / "activation-backup.age"
                    activation_env = {**environment, "DEVLOG_DEVELOPMENT_STORE": str(store)}
                    # The protected update verifies the candidate's GitHub attestation with `gh`, which needs the
                    # job's read-only token. Only the protected-update process receives it; the fixture keeps none.
                    if job_token:
                        activation_env["GH_TOKEN"] = job_token
                    # D69: the explicit DISPOSABLE enablement, created only in this disposable fixture, before the
                    # normal protected update. Its existence selects the normal path instead of the one-time transition.
                    write_disposable_policy(root)

                    # D104: observe the genuine gh calls of the protected-update process only. The shim
                    # hands the genuine executable the same environment, so it changes no outcome.
                    if attestation_log is not None:
                        import gh_observer

                        observer = work / "gh-observer"
                        gh_observer.install(observer, attestation_log, activation_env["PATH"])
                        activation_env["PATH"] = f"{observer}:{activation_env['PATH']}"
                    # The manager refuses any copy of itself: run the installed, selected version.
                    selected_manager = root / deploy.operations.VERSIONS_DIR / establisher[0]
                    manager_before = tree_digests(selected_manager)

                    def run_manager(argv, stdin, _root=root, _env=activation_env):
                        completed = subprocess.run(
                            [sys.executable, "-I", "-B", str(selected_manager / "deploy.py"), *argv],
                            cwd=_root, env=_env, input=stdin, capture_output=True, text=True,
                            timeout=1800, check=False,
                        )
                        return {"exitCode": completed.returncode, "stdout": completed.stdout[-2000:],
                                "stderr": completed.stderr[-2000:]}

                    try:
                        completed = activate_development(
                            run_manager, root, published["candidateSha"], backup, fixture_identity)
                        print(json.dumps({"activationEvidence": {
                            **activation_evidence(cu, root, completed),
                            "backupCreated": backup.is_file()}}, sort_keys=True), flush=True)
                    finally:
                        unchanged = tree_digests(selected_manager) == manager_before
                        print(json.dumps({"managerUnchanged": unchanged, "bundledVerifierSha256":
                                          manager_before.get("development_candidate.py")}), flush=True)
                    if not unchanged:
                        raise gate.GateRefusal("authenticated Operations manager changed during activation")
                    if attestation_log is not None:
                        missing = gh_observer.missing_verifications(
                            gh_observer.records(attestation_log),
                            required_attestation_subjects(published["directory"], published["candidateSha"]))
                        if missing:
                            raise gate.GateRefusal("required attestation verification was not observed: "
                                                   + ", ".join(missing))
                for marker in (".development-policy.json", ".active-development-target.json"):
                    # Created only by the production Development activation path; never fabricated here.
                    if not os.path.lexists(root / marker):
                        raise gate.GateRefusal("isolated fixture lacks an active Development application policy")
                yield {"root": root, "installationId": deploy.maintenance.installation_identity(root),
                       "auth_image": auth_image, "identity": fixture_identity}
            finally:
                cu.cleanup_fixture(root)

    def establish_step(fixture):
        root = fixture["root"]
        human = ephemeral_credentials()
        subject = require_subject(ceremony.provision_human(
            root, image=fixture["auth_image"], username=human["username"], password=human["password"],
            admin_username=human["adminUsername"], admin_password=human["adminPassword"]).strip())
        return establish(
            run_baseline=ceremony.run_baseline, root=root, installation=fixture["installationId"],
            predecessor=predecessor_sha, observed=observe(root), operation_id=str(uuid.uuid4()),
            subject=subject, image=fixture["auth_image"], identity=fixture["identity"], human=human)
    def consume_step(fixture, successor_archive):
        staged = work / "successor-staged"
        deploy.operations.extract_archive(successor_archive, staged)

        def install_operations(root, archive):
            return cu.install_staged_operations(root, staged / "deploy.py", archive, work)

        return consume(install_operations=install_operations, observe=observe,
                       root=fixture["root"], successor_archive=successor_archive)

    if establisher is not None:
        predecessor_sha = establisher[0]
    return {"candidate_sha": candidate_sha, "predecessor_sha": predecessor_sha,
            "build_successor": build_successor, "open_fixture": open_fixture,
            "establish_step": establish_step, "consume_step": consume_step,
            "migrations_source": source}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("built", type=Path)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("operations_predecessor", type=Path)
    parser.add_argument("--auth-image", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--published-candidate", type=Path, default=None,
                        help="acquired, verified published Development candidate directory (D41)")
    parser.add_argument("--predecessor-release", type=Path, default=None,
                        help="verified declared predecessor release directory: the fixture source")
    parser.add_argument("--establisher-operations", type=Path, default=None,
                        help="pinned compatible establishing Operations manager directory (ops-24)")
    parser.add_argument("--attestation-log", type=Path, default=None,
                        help="record the protected update's genuine gh calls here (outside the candidate)")
    args = parser.parse_args(argv)
    try:
        migrations = gate.candidate_migrations(args.source_root)
        with tempfile.TemporaryDirectory(prefix="ac34-") as directory:
            published = (load_published_candidate(args.published_candidate)
                          if args.published_candidate is not None else None)
            view = args.built
            if published is not None:
                published["directory"] = str(args.published_candidate)
                view = materialize_standalone_asset(args.published_candidate,
                                                    Path(directory) / "candidate-view")
            dependencies = real_dependencies(Path(directory), view,
                                             args.operations_predecessor, args.auth_image,
                                             establisher_directory=args.establisher_operations,
                                             published=published,
                                             predecessor_release=args.predecessor_release,
                                             attestation_log=args.attestation_log)
            rehearse(
                args.built, run_id=args.run_id, source_sha=args.source_sha,
                candidate_sha=dependencies["candidate_sha"], migrations=migrations,
                predecessor_sha=dependencies["predecessor_sha"],
                build_successor=dependencies["build_successor"],
                open_fixture=dependencies["open_fixture"],
                establish_step=dependencies["establish_step"],
                consume_step=dependencies["consume_step"],
            )
    except Exception as error:  # fail closed: every refusal or fault blocks publication
        write_failure(args.built, error)
        sys.exit(f"AC34 baseline successor rehearsal refused: {redact(str(error))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
