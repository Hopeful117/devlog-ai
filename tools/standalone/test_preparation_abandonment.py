"""Story 0316: abandoning an interrupted `install --prepare-only`.

The real bootstrap.sh runs against a stateful Docker double. Interruptions are real: the whole process
group is killed with SIGKILL just before or just after each external command."""

from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_manifest

BOOTSTRAP = HERE / "bootstrap.sh"
INSTALLATION = "devlog-0123456789abcdef"
OTHER = "devlog-fedcba9876543210"
VOLUMES = ("postgres-data", "keycloak-data", "ai-data", "core-workspaces")
NAMES = [f"{INSTALLATION}_{name}" for name in VOLUMES]
NETWORK = f"{INSTALLATION}_default"
IMAGE = "pgvector/pgvector:pg17@sha256:" + "4" * 64
PREPARED = (".target-preparation.json", ".target-network.override.yaml", ".standalone-maintenance.lock")
PROJECT = "com.docker.compose.project"

FAKE_DOCKER = r'''
import json, os, sys
path = os.environ["FAKE_STATE"]
state = json.load(open(path))
args = sys.argv[1:]
with open(path + ".log", "a") as log: log.write(json.dumps(args) + "\n")
def save():
    with open(path + ".new", "w") as stream: json.dump(state, stream)
    os.replace(path + ".new", path)
def options(name): return [args[i + 1] for i, item in enumerate(args[:-1]) if item == name]
if args[:2] == state.get("fail"): sys.exit(1)
if args[0] == "info": print(state["engine"])
elif args[0] == "ps":
    kind, _, value = options("--filter")[0].partition("=")
    for box in state["containers"]:
        if value in {"label": ["%s=%s" % pair for pair in box.get("labels", {}).items()],
                     "volume": box.get("volumes", []), "network": box.get("networks", [])}[kind]: print(box["id"])
elif args[0] == "image": sys.exit(0 if args[2] in state["images"] else 1)
elif args[0] == "run":
    assert "--pull=never" in args and "none" in args and args[args.index("--entrypoint") + 2] in state["images"]
    mount = options("--mount")[0].split(",")
    assert "readonly" in mount
    name = [item[7:] for item in mount if item.startswith("source=")][0]
    if state["volumes"][name].get("data"): print("/v/data")
elif args[1] == "ls":
    if "-q" in args: print("\n".join(row["Id"] for row in state["networks"].values())); sys.exit(0)
    wanted = [item[len("label="):] for item in options("--filter")]
    for name, row in state[args[0] + "s"].items():
        if all(item in ["%s=%s" % pair for pair in row["Labels"].items()] for item in wanted): print(name)
elif args[1] == "inspect":
    rows = [row for name, row in state[args[0] + "s"].items() if name in args[2:] or row.get("Id") in args[2:]]
    if not rows: sys.exit(1)
    print(json.dumps(rows))
elif args[1] == "create":
    name = args[-1]; state["clock"] += 1
    assert name not in state[args[0] + "s"]
    labels = dict(item.split("=", 1) for item in options("--label"))
    if args[0] == "network":
        state["networks"][name] = {"Name": name, "Id": "net%d" % state["clock"], "Created": str(state["clock"]),
            "Labels": labels, "Internal": "--internal" in args, "Driver": "bridge", "Scope": "local",
            "IPAM": {"Config": [{"Subnet": options("--subnet")[0]}]}, "Containers": {}}
        print("net%d" % state["clock"])
    else:
        state["volumes"][name] = {"Name": name, "CreatedAt": str(state["clock"]), "Labels": labels,
            "Driver": "local", "Scope": "local", "Options": None}
        print(name)
    save()
elif args[1] == "rm":
    assert len(args) == 3
    rows = state[args[0] + "s"]
    found = [name for name, row in rows.items() if args[2] in (name, row.get("Id"))]
    if not found: sys.exit(1)
    del rows[found[0]]; save()
else: sys.exit(90)
'''

# Counts each external command and kills the whole process group at the selected point.
SHIM = r'''#!/bin/bash
[[ -n "$FAKE_KILL" ]] || exec "$FAKE_PYTHON" @TARGET@ "$@"
n=0; [[ -e "$FAKE_STATE.count" ]] && read -r n < "$FAKE_STATE.count"; n=$((n + 1)); echo "$n" > "$FAKE_STATE.count"
[[ "$FAKE_KILL" == "$n:before" ]] && kill -KILL 0
"$FAKE_PYTHON" @TARGET@ "$@"; status=$?
[[ "$FAKE_KILL" == "$n:after" ]] && kill -KILL 0
exit "$status"
'''


class Sandbox:
    def __init__(self, temporary):
        self.base = Path(temporary).resolve()
        self.root = self.base / "target"
        self.state_path = self.base / "docker.json"
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.root.mkdir(mode=0o700)
        (self.base / "fake_docker.py").write_text(FAKE_DOCKER)
        for name, target in (("docker", f'-I -S "{self.base}/fake_docker.py"'), ("python3", "")):
            (self.bin / name).write_text(SHIM.replace("@TARGET@", target))
        (self.bin / "ip").write_text("#!/bin/sh\necho '[]'\n")
        for shim in self.bin.iterdir():
            shim.chmod(0o755)
        for name in sorted(verify_manifest.BUNDLE_FILES):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("fixture\n")
        (self.root / "secrets").mkdir()
        for name, text in ((".project", INSTALLATION + "\n"),
                           (".env", f"INSTALL_ROOT={self.root}\nPOSTGRES_IMAGE={IMAGE}\n")):
            (self.root / name).write_text(text)
            (self.root / name).chmod(0o600)
        self.state = {"engine": "ENGINE:1", "clock": 0, "containers": [], "images": [IMAGE],
                      "networks": {}, "volumes": {}}
        neighbour = {"Name": f"{OTHER}_postgres-data", "CreatedAt": "0", "Driver": "local", "Scope": "local",
                     "Options": None, "data": True,
                     "Labels": {PROJECT: OTHER, "com.docker.compose.volume": "postgres-data"}}
        self.state["volumes"][neighbour["Name"]] = neighbour
        self.state["networks"][f"{OTHER}_default"] = {
            "Name": f"{OTHER}_default", "Id": "other", "Labels": {PROJECT: OTHER},
            "IPAM": {"Config": [{"Subnet": "10.253.240.0/28"}]}}
        self.neighbours = json.dumps([neighbour, self.state["networks"][f"{OTHER}_default"]])
        self.save()

    def save(self):
        self.state_path.write_text(json.dumps(self.state))

    def load(self):
        self.state = json.loads(self.state_path.read_text())
        return self.state

    def run(self, *command, kill=""):
        Path(f"{self.state_path}.count").unlink(missing_ok=True)
        return subprocess.run(
            command, text=True, capture_output=True, check=False, start_new_session=True, timeout=60,
            env={"PATH": f"{self.bin}:/usr/bin:/bin", "FAKE_STATE": str(self.state_path),
                 "FAKE_PYTHON": sys.executable, "FAKE_KILL": kill, "HOME": str(self.base)})

    def prepare(self, kill=""):
        return self.run("bash", "-c", 'source "$1"; prepare_empty_storage "$2" "$3" "$4"', "test",
                        str(BOOTSTRAP), str(self.root), INSTALLATION, "a" * 64, kill=kill)

    def abandon(self, *arguments, kill=""):
        return self.run("bash", str(BOOTSTRAP), "abandon-preparation", str(self.root), *arguments, kill=kill)

    def statement(self):
        plan = self.abandon()
        match = re.search(r'--confirm "(ABANDON-PREPARATION [^"]+)"', plan.stdout)
        return match.group(1) if match else None

    def record(self):
        path = self.root / ".target-preparation.json"
        return json.loads(path.read_text()) if path.exists() else None

    def write_record(self, record):
        (self.root / ".target-preparation.json").write_text(json.dumps(record))

    def owned(self):
        state = self.load()
        return sorted(name for kind in ("networks", "volumes") for name in state[kind]
                      if name.startswith(INSTALLATION))

    def files(self):
        return {str(path.relative_to(self.root)): (path.read_bytes(), path.stat().st_mtime_ns)
                for path in self.root.rglob("*") if path.is_file()}

    def neighbours_intact(self):
        state = self.load()
        return self.neighbours == json.dumps([state["volumes"][f"{OTHER}_postgres-data"],
                                              state["networks"][f"{OTHER}_default"]])


class PreparationAbandonmentTest(unittest.TestCase):
    template = None

    def sandbox(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return Sandbox(temporary.name)

    def each(self, cases, check):
        """Independent sandboxes that mostly wait for processes: run a few at once, report every failure."""
        with ThreadPoolExecutor(max_workers=4) as pool:
            pending = {case: pool.submit(check, case) for case in cases}
        for case, future in pending.items():
            with self.subTest(case):
                future.result()

    def interrupted(self):
        """Interrupted after the last volume, before the final record."""
        cls = type(self)
        if cls.template is None:
            for step in range(1, 40):
                probe = self.sandbox()
                result = probe.prepare(kill=f"{step}:after")
                if len(probe.owned()) == 5:
                    self.assertEqual(result.returncode, -signal.SIGKILL)
                    self.assertEqual(probe.record()["state"], "PREPARING")
                    cls.template = (probe.state, {name: (probe.root / name).read_bytes() for name in PREPARED})
                    break
            else:
                self.fail("no interruption left every resource behind")
        sandbox = self.sandbox()
        sandbox.state = json.loads(json.dumps(cls.template[0]))
        sandbox.save()
        for name, content in cls.template[1].items():
            (sandbox.root / name).write_bytes(content)
            (sandbox.root / name).chmod(0o600)
        return sandbox

    def assert_refused(self, sandbox, message, statement=None):
        before, state = sandbox.owned(), sandbox.record()
        for arguments in ((), ("--confirm", statement or "ABANDON-PREPARATION anything")):
            result = sandbox.abandon(*arguments)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn(message, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(sandbox.owned(), before)
        self.assertEqual(sandbox.record(), state)
        self.assertTrue(sandbox.neighbours_intact())

    def test_preparation_interrupted_at_every_command_is_abandoned_completely(self):
        complete = self.sandbox()
        self.assertEqual(complete.prepare(kill="none").returncode, 0)
        commands = int(Path(f"{complete.state_path}.count").read_text())
        seen = set()

        def check(point):
            sandbox = self.sandbox()
            result = sandbox.prepare(kill=point)
            self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)
            record, owned = sandbox.record(), sandbox.owned()
            if record is None:
                self.assertEqual(owned, [])
                self.assert_refused(sandbox, "no preparation record")
                return
            if record["state"] == "EMPTY_STORAGE_PREPARED":
                self.assert_refused(sandbox, "the preparation is complete")
                return
            seen.add(len(owned))
            done = sandbox.abandon("--confirm", sandbox.statement())
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(sandbox.owned(), [])
            self.assertEqual(sandbox.record()["state"], "ABANDONED")
            self.assertTrue(sandbox.neighbours_intact())

        self.each([f"{step}:{moment}" for step in range(1, commands + 1) for moment in ("before", "after")], check)
        self.assertEqual(seen, {0, 1, 2, 3, 4, 5})

    def test_abandonment_interrupted_around_every_change_can_be_resumed(self):
        # Between two changes the command only reads, so those interruptions are all equivalent. The kill
        # points are each removal (before and after) and the commands around each record write.
        reference = self.interrupted()
        statement = reference.statement()
        log = Path(f"{reference.state_path}.log")
        log.unlink()
        self.assertEqual(reference.abandon("--confirm", statement).returncode, 0)
        # The embedded program is itself the first counted command.
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        removals = [step for step, call in enumerate(calls, 2) if call[1] == "rm"]
        self.assertEqual(len(removals), 5)
        points = [f"{step}:{moment}" for step in removals for moment in ("before", "after")]
        points += ["2:before", f"{len(calls) + 1}:after"]
        first_check = next(step for step in range(removals[0], 1, -1)
                           if calls[step - 2] == ["ps", "--all", "--quiet", "--no-trunc", "--filter",
                                                  f"volume={NAMES[0]}"])
        points += [f"{first_check - 1}:after", f"{first_check}:before"]
        left = set()

        def check(point):
            sandbox = self.interrupted()
            result = sandbox.abandon("--confirm", sandbox.statement(), kill=point)
            self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)
            left.add((sandbox.record()["state"], len(sandbox.owned())))
            done = sandbox.abandon("--confirm", sandbox.statement())
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(sandbox.owned(), [])
            self.assertEqual(sandbox.record()["state"], "ABANDONED")
            self.assertTrue(sandbox.neighbours_intact())

        self.each(points, check)
        self.assertEqual(left, {("PREPARING", 5), *(("ABANDONING", n) for n in range(6))})

    def test_plan_changes_nothing_and_names_what_would_be_removed(self):
        sandbox = self.interrupted()
        files, state = sandbox.files(), sandbox.load()
        plan = sandbox.abandon()
        self.assertEqual(plan.returncode, 0, plan.stderr)
        for name in (NETWORK, *NAMES):
            self.assertIn(name, plan.stdout)
        self.assertEqual(sandbox.files(), files)
        self.assertEqual(sandbox.load(), state)

    def test_installation_files_are_kept_and_a_second_call_is_harmless(self):
        sandbox = self.interrupted()
        before = {name: value for name, value in sandbox.files().items() if not name.startswith(".")}
        self.assertEqual(sandbox.abandon("--confirm", sandbox.statement()).returncode, 0)
        after = sandbox.files()
        self.assertEqual({name: after[name] for name in before}, before)
        again = sandbox.abandon("--confirm", "anything")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("Nothing was changed", again.stdout)

    def test_removal_is_by_exact_identity_without_force(self):
        sandbox = self.interrupted()
        network = sandbox.load()["networks"][NETWORK]["Id"]
        sandbox.abandon("--confirm", sandbox.statement())
        calls = [json.loads(line) for line in Path(f"{sandbox.state_path}.log").read_text().splitlines()]
        self.assertEqual([call for call in calls if "rm" in call[:2] or "prune" in call],
                         [["volume", "rm", name] for name in NAMES] + [["network", "rm", network]])

    def test_a_stale_confirmation_is_refused(self):
        sandbox = self.interrupted()
        statement = sandbox.statement()
        state = sandbox.load()
        state["volumes"][NAMES[0]]["CreatedAt"] = "later"
        sandbox.save()
        result = sandbox.abandon("--confirm", statement)
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not match the current plan", result.stderr)
        self.assertEqual(len(sandbox.owned()), 5)

    def test_each_missing_docker_proof_refuses(self):
        def volume(**change):
            return lambda state: state["volumes"][NAMES[2]].update(change)

        def network(**change):
            return lambda state: state["networks"][NETWORK].update(change)

        def container(**box):
            return lambda state: state["containers"].append({"id": "c1", **box})

        labels = {PROJECT: INSTALLATION}
        cases = {
            "project container": (container(labels=labels), "a container, running or stopped"),
            "container on volume": (container(volumes=[NAMES[1]]), "a container, running or stopped"),
            "container on network": (container(networks=[NETWORK]), "a container, running or stopped"),
            "volume data": (volume(data=True), "contains data"),
            "volume owner": (volume(Labels={**labels, PROJECT: OTHER}), "is not the one"),
            "volume unlabelled": (volume(Labels={}), "is not the one"),
            "volume extra label": (volume(Labels={
                **labels, "com.docker.compose.volume": "ai-data", "keep": "1"}), "is not the one"),
            "volume driver": (volume(Driver="nfs"), "is not the one"),
            "volume options": (volume(Options={"device": "/srv"}), "is not the one"),
            "network owner": (network(Labels={PROJECT: OTHER}), "is not the one"),
            "network subnet": (network(IPAM={"Config": [{"Subnet": "10.0.0.0/28"}]}), "is not the one"),
            "network not internal": (network(Internal=False), "is not the one"),
            "network endpoint": (network(Containers={"x": {}}), "attached endpoint"),
            "extra labelled volume": (lambda state: state["volumes"].update(
                extra={"Name": "extra", "Labels": labels}), "unexpected volume"),
            "extra named network": (lambda state: state["networks"].update({
                INSTALLATION + "_more": {"Name": INSTALLATION + "_more", "Id": "m", "Labels": {}}}),
                "unexpected network"),
            "image absent": (lambda state: state["images"].clear(), f"docker pull {IMAGE}"),
            "other engine": (lambda state: state.update(engine="ENGINE:2"), "another Docker engine"),
            "docker listing fails": (lambda state: state.update(fail=["volume", "ls"]), "docker volume ls failed"),
            "docker ps fails": (lambda state: state.update(fail=["ps", "--all"]), "docker ps --all failed"),
        }

        def check(name):
            change, message = cases[name]
            sandbox = self.interrupted()
            statement = sandbox.statement()
            change(sandbox.load())
            sandbox.save()
            self.assert_refused(sandbox, message, statement)

        self.interrupted()
        self.each(cases, check)

    def test_each_missing_directory_proof_refuses(self):
        def entry(name):
            return lambda sandbox: (sandbox.root / name).write_text("{}")

        def record(**change):
            return lambda sandbox: sandbox.write_record({**sandbox.record(), **change})

        def other_identity(sandbox):
            (sandbox.root / ".project").write_text(OTHER + "\n")

        def linked(sandbox):
            path = sandbox.root / ".target-preparation.json"
            path.rename(sandbox.base / "moved.json")
            path.symlink_to(sandbox.base / "moved.json")

        cases = {
            "migration journal": (entry(".historical-migration.json"), "unexpected entry"),
            "update journal": (entry(".standalone-operation.json"), "unexpected entry"),
            "cutover journal": (entry(".fresh-cutover.json"), "unexpected entry"),
            "selected operations": (entry(".active-operations"), "unexpected entry"),
            "local candidate": (entry(".local-candidate.json"), "unexpected entry"),
            "unknown file": (entry("notes.txt"), "unexpected entry"),
            "identity": (other_identity, "does not describe"),
            "truncated record": (lambda sandbox: (sandbox.root / ".target-preparation.json").write_text("{"),
                                 "malformed"),
            "symlinked record": (linked, "not a private regular file"),
            "public record": (lambda sandbox: (sandbox.root / ".target-preparation.json").chmod(0o644),
                              "not a private regular file"),
            "services started": (record(applicationServicesStarted=True), "does not describe"),
            "flyway executed": (record(flywayExecuted=True), "does not describe"),
            "unknown field": (record(extra=1), "does not describe"),
            "unknown state": (record(state="OTHER"), "state is unknown"),
            "complete": (record(state="EMPTY_STORAGE_PREPARED"), "preparation is complete"),
            "moved directory": (lambda sandbox: (sandbox.root / ".env").write_text(
                f"INSTALL_ROOT=/elsewhere\nPOSTGRES_IMAGE={IMAGE}\n"), "moved or copied"),
        }

        def check(name):
            change, message = cases[name]
            sandbox = self.interrupted()
            change(sandbox)
            before = sandbox.owned()
            for arguments in ((), ("--confirm", "ABANDON-PREPARATION anything")):
                result = sandbox.abandon(*arguments)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(sandbox.owned(), before)
            self.assertTrue(sandbox.neighbours_intact())

        self.interrupted()
        self.each(cases, check)

    def test_a_running_preparation_cannot_be_abandoned(self):
        sandbox = self.interrupted()
        with open(sandbox.root / ".standalone-maintenance.lock", "r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assert_refused(sandbox, "still running")

    def test_preparation_holds_the_maintenance_lock_while_it_creates_resources(self):
        sandbox = self.sandbox()
        probe = sandbox.base / "probe.txt"
        docker = sandbox.bin / "docker"
        docker.write_text(docker.read_text().replace(
            "#!/bin/bash\n",
            '#!/bin/bash\n[[ "$2" == create ]] && { flock -n "$PWD/target/.standalone-maintenance.lock" true '
            f'&& echo free >> "{probe}" || echo held >> "{probe}"; }}\n'))
        result = subprocess.run(
            ["bash", "-c", 'source "$1"; prepare_empty_storage "$2" "$3" "$4"', "test", str(BOOTSTRAP),
             str(sandbox.root), INSTALLATION, "a" * 64], cwd=sandbox.base, capture_output=True, text=True,
            env={"PATH": f"{sandbox.bin}:/usr/bin:/bin", "FAKE_STATE": str(sandbox.state_path),
                 "FAKE_PYTHON": sys.executable, "FAKE_KILL": ""}, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(probe.read_text().split(), ["held"] * 5)

    def test_a_resource_changed_since_the_abandonment_started_is_refused(self):
        sandbox = self.interrupted()
        sandbox.load()["fail"] = ["volume", "rm"]
        sandbox.save()
        failed = sandbox.abandon("--confirm", sandbox.statement())
        self.assertEqual(failed.returncode, 1)
        self.assertIn("unfinished", failed.stderr)
        self.assertEqual(sandbox.record()["state"], "ABANDONING")
        state = sandbox.load()
        state["fail"] = None
        state["volumes"][NAMES[3]]["CreatedAt"] = "recreated"
        sandbox.save()
        self.assert_refused(sandbox, "changed since the abandonment started")

    def test_a_record_without_an_engine_is_accepted_with_a_warning(self):
        sandbox = self.interrupted()
        record = sandbox.record()
        del record["dockerEngineId"]
        sandbox.write_record(record)
        self.assertIn("does not name its Docker engine", sandbox.abandon().stdout)
        self.assertEqual(sandbox.abandon("--confirm", sandbox.statement()).returncode, 0)
        self.assertEqual(sandbox.owned(), [])

    def test_an_ordinary_installation_is_refused(self):
        sandbox = self.sandbox()
        self.assert_refused(sandbox, "ordinary installation")

    def test_command_line_shape(self):
        sandbox = self.sandbox()
        for arguments in (("--confirm",), ("--confirm", ""), ("--force", "x")):
            self.assertEqual(sandbox.abandon(*arguments).returncode, 2)


if __name__ == "__main__":
    unittest.main()
