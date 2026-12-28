"""Stories 0314 and 0315: drives their local measurement (see measurement-procedure.md of each Story).

    python -m evaluations.story_retrieval_run_live rehearse --run-dir DIR --story 0315
    python -m evaluations.story_retrieval_run_live prepare  --run-dir DIR --story 0315 [--real]
    python -m evaluations.story_retrieval_run_live step     --run-dir DIR PLAN|REPLAY|INDEX|QUESTIONS|MEASURE|MEASURE_GAP|RESUME,... [--key-file F]
    python -m evaluations.story_retrieval_run_live verdict  --run-dir DIR
    python -m evaluations.story_retrieval_run_live clean    --run-dir DIR

Everything lives in the run directory, one throwaway PostgreSQL container and its volume. A real run
refuses to start before the questions are validated, the transmission record is signed and the
repository is clean; it never reads the key, whose path goes to the engine.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from evaluations import story_abstention_verdict
from evaluations.story_retrieval_engine_live import CALL_CEILING
from evaluations.story_retrieval_verdict import differences_with_0311, markdown, verdict

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = ROOT / "ai-engine/evaluations/scenarios"
REVISION = "a53625db44d5e5c6f0b07307429d603323c96dee"
IMAGE = "pgvector/pgvector:pg17"
SOURCE_ID = str(uuid.UUID(bytes=hashlib.md5(b"source").digest(), version=3))  # UUID.nameUUIDFromBytes
QUESTION_SETS = [
    "story-0311-story-lexical-v1", "story-0314-story-hybrid-v1", "story-0272-adr-retrieval-v1",
    "story-0275-adr-retrieval-heldout-v2", "story-0277-adr-excerpt-heldout-v3",
    "story-0278-adr-admission-heldout-v4", "story-0279-adr-excerpt-heldout-v5"]
PASSAGES = SCENARIOS / "story-0314-story-hybrid-v1/passages.json"


@dataclass(frozen=True)
class Campaign:
    story: Path
    question_sets: tuple[str, ...]
    plan: dict[str, tuple[int, int]]  # documents and chunks per corpus
    questions: int
    ceiling: int
    measure: str
    passages: Path | None
    replay: bool
    # Rehearsal only: calls answered with a quota error (short, short, short, manual resume).
    quota_errors: tuple[int, int, int, int]

    @property
    def planned_calls(self) -> int:
        return sum(chunks for _, chunks in self.plan.values()) + self.questions


CAMPAIGNS = {
    "0314": Campaign(
        ROOT / "docs/stories/0314-story-retrieval-measurement-and-activation", tuple(QUESTION_SETS),
        {"ADR": (93, 277), "ENGINEERING_STORY": (290, 659)}, 129, CALL_CEILING, "MEASURE", PASSAGES, True,
        (300, 900, 1050, 600)),
    "0315": Campaign(
        ROOT / "docs/stories/0315-story-discovery-abstention", ("story-0315-story-abstention-v1",),
        {"ENGINEERING_STORY": (290, 659)}, 40, 750, "MEASURE_GAP", None, False,
        (200, 500, 690, 400)),
}
PROVIDER_STEPS = {"INDEX", "QUESTIONS"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("rehearse", "prepare", "step", "verdict", "clean"):
        command = commands.add_parser(name)
        command.add_argument("--run-dir", type=lambda value: Path(value).resolve(), required=True)
        if name in ("rehearse", "prepare"):
            command.add_argument("--story", choices=CAMPAIGNS, required=True)
        if name == "prepare":
            command.add_argument("--real", action="store_true")
        if name == "step":
            command.add_argument("steps", type=lambda value: value.split(","))
            command.add_argument("--key-file", type=lambda value: Path(value).resolve())
            command.add_argument("--retry-failed", action="store_true")
            command.add_argument("--tokens-per-minute", type=int, default=25_000)
    arguments = parser.parse_args()
    run = arguments.run_dir
    if arguments.command == "rehearse":
        rehearse(run, arguments.story)
    elif arguments.command == "prepare":
        prepare(run, arguments.story, arguments.real)
    elif arguments.command == "step":
        step(run, arguments.steps, key_file=arguments.key_file, retry_failed=arguments.retry_failed,
             tokens_per_minute=arguments.tokens_per_minute)
    elif arguments.command == "verdict":
        conclude(run)
    else:
        clean(run)


# --- preparation ---

def manifests(campaign: Campaign) -> list[Path]:
    return [SCENARIOS / name / "manifest.json" for name in campaign.question_sets]


def validated_files(campaign: Campaign) -> list[Path]:
    return manifests(campaign) + ([campaign.passages] if campaign.passages else [])


def fingerprint(campaign: Campaign) -> dict[str, str]:
    """What must not change between the preparation and the last step."""
    files = [*validated_files(campaign), SCENARIOS / "story-0311-story-lexical-v1/registry-fixture.json"]
    return {"codeRevision": git("rev-parse", "HEAD"),
            **{str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}}


def blockers(campaign: Campaign) -> list[str]:
    """Reasons that forbid any real call."""
    reasons = []
    for path in validated_files(campaign):
        if json.loads(path.read_text())["status"] != "OWNER_VALIDATED":
            reasons.append(f"not validated by the owner: {path.relative_to(ROOT)}")
    if not signed((campaign.story / "transmission-decision-record.md").read_text()):
        reasons.append("the transmission record is not completely filled in and signed")
    if git("status", "--porcelain"):
        reasons.append("the repository has uncommitted changes")
    return reasons


def signed(record: str) -> bool:
    return "NON SIGNÉ" not in record and "- [ ]" not in record and "____" not in record \
        and re.search(r"Statut : SIGNÉ", record) is not None


def prepare(run: Path, story: str, real: bool) -> None:
    campaign = CAMPAIGNS[story]
    if real and (reasons := blockers(campaign)):
        raise SystemExit("Real run refused:\n- " + "\n- ".join(reasons))
    if run.exists():
        raise SystemExit(f"{run} already exists")
    run.mkdir(parents=True, mode=0o700)
    workspace = run / "workspace" / SOURCE_ID
    workspace.parent.mkdir()
    command("git", "clone", "--quiet", "--no-checkout", "--no-hardlinks", str(ROOT), str(workspace))
    command("git", "-C", str(workspace), "checkout", "--quiet", "--detach", REVISION)
    container = f"devlog-story{story}-{uuid.uuid4().hex[:8]}"
    save(run, {"story": story, "real": real, "container": container, "frozen": fingerprint(campaign)})
    command("docker", "run", "--detach", "--name", container, "--volume", f"{container}:/var/lib/postgresql/data",
            "--env", "POSTGRES_USER=devlog", "--env", "POSTGRES_PASSWORD=devlog", "--env", "POSTGRES_DB=devlog_ai",
            "--publish", "127.0.0.1::5432", "--pull", "never", IMAGE)
    for _ in range(60):
        ready = subprocess.run(["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "devlog"],
                               capture_output=True)
        if ready.returncode == 0:
            return
        time.sleep(1)
    raise SystemExit("PostgreSQL did not start")


# --- steps ---

def step(run: Path, steps: list[str], *, key_file: Path | None = None, retry_failed: bool = False,
         tokens_per_minute: int = 25_000, halt_after: int = 0, quota_at: str = "", manual_quota_at: str = "") -> None:
    state = load(run)
    campaign = CAMPAIGNS[state["story"]]
    if fingerprint(campaign) != state["frozen"]:
        raise SystemExit("Code, questions or passages changed since the preparation")
    asks_provider = bool(PROVIDER_STEPS & set(steps))
    if state["real"] and asks_provider:
        if reasons := blockers(campaign):
            raise SystemExit("Real run refused:\n- " + "\n- ".join(reasons))
        if key_file is None:
            raise SystemExit("A real run needs --key-file")
    if asks_provider:
        check_plan(run, campaign)
        if campaign.replay:
            check_replay(run)
    port = free_port()
    engine = None
    try:
        if asks_provider or "PLAN" in steps:  # a MEASURE step alone runs without any engine: it cannot call anyone
            real = state["real"] and asks_provider
            engine = start_engine(run, campaign, port, key_file if real else None, quota_at, manual_quota_at)
        maven(run, state, steps, port, retry_failed, tokens_per_minute if state["real"] else 0, halt_after)
    finally:
        if engine:
            engine.terminate()
            engine.wait(timeout=20)
    if "PLAN" in steps:
        check_plan(run, campaign)
    if "REPLAY" in steps:
        check_replay(run)


def start_engine(run: Path, campaign: Campaign, port: int, key_file: Path | None, quota_at: str,
                 manual_quota_at: str) -> subprocess.Popen:
    mode = ["--key-file", str(key_file)] if key_file else [
        "--simulate", "--quota-at", quota_at, "--manual-quota-at", manual_quota_at]
    environment = {name: value for name, value in os.environ.items()
                   if not name.startswith(("LLM_", "EMBEDDING_", "GEMINI_", "GOOGLE_", "OPENAI_"))}
    log = (run / "engine.log").open("a")
    engine = subprocess.Popen(
        [sys.executable, "-m", "evaluations.story_retrieval_engine_live", *mode, "--port", str(port),
         "--counter", str(run / "calls.json"), "--ceiling", str(campaign.ceiling)],
        cwd=ROOT / "ai-engine", env=environment, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(60):
        if engine.poll() is not None:
            raise SystemExit(f"The engine stopped; see {run / 'engine.log'}")
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/embeddings/configuration", timeout=2).close()
            return engine
        except OSError:
            time.sleep(0.5)
    engine.terminate()
    raise SystemExit("The engine did not answer")


def maven(run: Path, state: dict, steps: list[str], port: int, retry_failed: bool, tokens_per_minute: int,
          halt_after: int) -> None:
    campaign = CAMPAIGNS[state["story"]]
    published = command("docker", "port", state["container"], "5432/tcp").splitlines()[0]
    environment = os.environ | {
        "MAVEN_OPTS": "-Xmx768m",
        "STORY_0314_RUN": str(run), "STORY_0314_STEPS": ",".join(steps), "STORY_0314_REVISION": REVISION,
        "STORY_0314_DB_URL": f"jdbc:postgresql://{published}/devlog_ai",
        "STORY_0314_ENGINE_URL": f"http://127.0.0.1:{port}",
        "STORY_0314_MANIFESTS": ",".join(map(str, manifests(campaign))),
        "STORY_0314_CORPORA": ",".join(campaign.plan),
        "STORY_0314_FIXTURE": str(SCENARIOS / "story-0311-story-lexical-v1/registry-fixture.json"),
        "STORY_0314_RETRY_FAILED": str(retry_failed).lower(),
        "STORY_0314_TOKENS_PER_MINUTE": str(tokens_per_minute), "STORY_0314_HALT_AFTER_CALLS": str(halt_after)}
    if campaign.passages:
        environment["STORY_0314_PASSAGES"] = str(campaign.passages)
    # The defaults of application.properties are what production uses: no setting may come from the shell.
    for name in [name for name in environment if name.startswith(("RETRIEVAL_", "DB_", "SPRING_", "DEVLOG_"))]:
        del environment[name]
    with (run / "maven.log").open("a") as log:
        result = subprocess.run(
            ["./backend/mvnw", "-o", "-q", "-pl", "backend", "-am", "test", "-Dsurefire.failIfNoSpecifiedTests=false",
             "-Djacoco.skip=true", "-Dtest=StoryRetrievalMeasurement"],
            cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise StepFailed(f"Step {','.join(steps)} stopped; see {run / 'maven.log'}")


class StepFailed(RuntimeError):
    pass


def check_plan(run: Path, campaign: Campaign) -> None:
    path = run / "plan.json"
    if not path.exists():
        raise SystemExit("Run the PLAN step first")
    plan = json.loads(path.read_text())
    for corpus, expected in campaign.plan.items():
        measured = (plan[corpus]["documents"], plan[corpus]["totalChunks"])
        if measured != expected or plan[corpus]["contentGuardFindings"]:
            raise SystemExit(f"The {corpus} plan differs from the validated one: {measured}")
    if plan["questions"] != campaign.questions:
        raise SystemExit(f"Unexpected number of questions: {plan['questions']}")


def check_replay(run: Path) -> None:
    """Words only must still give what Story 0311 published; checked before the first call."""
    path = run / "replay.json"
    if not path.exists():
        raise SystemExit("Run the REPLAY step first")
    if different := differences_with_0311(json.loads(path.read_text())["results"]["WORDS_0311"], published_0311()):
        raise SystemExit("Words only differ from Story 0311: " + "; ".join(different[:5]))


def published_0311() -> dict:
    return json.loads((SCENARIOS / "story-0311-story-lexical-v1/results.json").read_text())


# --- result ---

def conclude(run: Path) -> dict:
    state = load(run)
    campaign = CAMPAIGNS[state["story"]]
    questions = {}
    for path in manifests(campaign):
        manifest = json.loads(path.read_text())
        for question in manifest["questions"]:
            questions[manifest["corpusId"], question["id"]] = question
    calls = json.loads((run / "calls.json").read_text())
    measurement = json.loads((run / "results.json").read_text())
    if campaign.replay:
        measurement["results"] |= json.loads((run / "replay.json").read_text())["results"]
        result = verdict(measurement, questions, published_0311(), calls["calls"], campaign.ceiling)
        table = markdown(result)
    else:
        result = story_abstention_verdict.verdict(measurement, questions, calls["calls"], campaign.ceiling)
        table = story_abstention_verdict.markdown(result)
    result = {"simulated": not state["real"], "frozen": state["frozen"], "calls": calls,
              "index": json.loads((run / "index.json").read_text()), **result}
    (run / "verdict.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(("SIMULATED PROVIDER: these numbers say nothing about the search quality.\n\n"
           if result["simulated"] else "") + table)
    return result


def clean(run: Path) -> None:
    """Removes the database, the vectors and the clone; keeps the content-free results and the logs."""
    container = load(run)["container"]
    subprocess.run(["docker", "rm", "--force", container], capture_output=True)
    subprocess.run(["docker", "volume", "rm", container], capture_output=True)
    left = command("docker", "ps", "--all", "--quiet", "--filter", f"name={container}") \
        + command("docker", "volume", "ls", "--quiet", "--filter", f"name={container}")
    if left:
        raise SystemExit(f"Still present: {left}")
    shutil.rmtree(run / "workspace", ignore_errors=True)
    (run / "question-vectors.json").unlink(missing_ok=True)
    print("Database, vectors and clone deleted")


# --- rehearsal ---

def rehearse(run: Path, story: str) -> None:
    campaign = CAMPAIGNS[story]
    first, second, third, manual = map(str, campaign.quota_errors)
    started = time.monotonic()

    def say(text: str) -> None:
        calls = json.loads((run / "calls.json").read_text()) if (run / "calls.json").exists() else {}
        print(f"[{time.monotonic() - started:4.0f} s] {text} {calls or ''}", flush=True)

    def must_stop(text: str, *steps: str, **options) -> None:
        try:
            step(run, list(steps), **options)
        except StepFailed:
            say(text)
            return
        raise SystemExit("This step should have stopped")

    prepare(run, story, real=False)
    try:
        step(run, ["PLAN", "REPLAY"] if campaign.replay else ["PLAN"])
        say("plan identical to the validated one" + (
            ", words only identical to Story 0311" if campaign.replay else "") + ", no call")
        must_stop("process killed during the indexing", "INDEX", halt_after=120)
        must_stop("restarted; one short suspension waited out, then a long one stops the step", "INDEX",
                  quota_at=first, manual_quota_at=manual)
        step(run, ["RESUME", "INDEX"], quota_at=second)
        say("resumed by hand; every index complete")
        must_stop("process killed during the questions", "QUESTIONS", halt_after=10)
        step(run, ["QUESTIONS"], quota_at=third)
        say("every question vector stored")
        before = (run / "calls.json").read_text()
        step(run, [campaign.measure])
        if (run / "calls.json").read_text() != before:
            raise SystemExit("The measurement made a call")
        say("measured without an engine")
        result = conclude(run)
        # Each kill loses one answer, and each of the four refusals is one more request.
        if (result["calls"]["succeeded"], result["calls"]["failed"]) != (campaign.planned_calls + 2, 4):
            raise SystemExit(f"Unexpected number of calls: {result['calls']}")
    finally:
        clean(run)
    say("rehearsal complete")


# --- helpers ---

def save(run: Path, state: dict) -> None:
    (run / "run.json").write_text(json.dumps(state, indent=2) + "\n")


def load(run: Path) -> dict:
    return json.loads((run / "run.json").read_text())


def command(*arguments: str) -> str:
    result = subprocess.run(arguments, capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(f"{' '.join(arguments[:3])} failed: {result.stderr.strip()[:500]}")
    return result.stdout.strip()


def git(*arguments: str) -> str:
    return command("git", "-C", str(ROOT), *arguments)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


if __name__ == "__main__":
    main()
