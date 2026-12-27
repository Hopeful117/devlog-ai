"""Story 0314: the measurement tools, without a provider, a database or the document corpus."""

import asyncio
import copy
import json
import re

import httpx
import pytest

from evaluations import story_retrieval_run_live as run
from evaluations.story_retrieval_engine_live import CallCounter, counted_provider, read_key, simulated_transport
from evaluations.story_retrieval_verdict import CORRECTED_0311, differences_with_0311, markdown, verdict

from app.schemas.embedding import EmbeddingRole
from app.services.embedding_service import EmbeddingProviderError

MODEL = "gemini-embedding-2"


def provider(tmp_path, ceiling=100, quota_at=frozenset(), manual_quota_at=frozenset()):
    counter = CallCounter(tmp_path / "calls.json", ceiling)
    kind = counted_provider(counter, simulated_transport(counter, set(quota_at), set(manual_quota_at)))
    return kind(api_key="simulated", timeout_seconds=1), counter


def embed(client, text="some words here"):
    return asyncio.run(client.embed_with_metadata([text], MODEL, EmbeddingRole.QUERY)).embeddings[0]


def test_simulated_vectors_are_valid_and_equal_texts_are_identical(tmp_path):
    client, counter = provider(tmp_path)
    first = embed(client)
    assert len(first) == 1536 and sum(value * value for value in first) == pytest.approx(1)
    assert embed(client) == first
    assert embed(client, "something else") != first
    assert counter.state["calls"] == counter.state["succeeded"] == 3


def test_injected_quota_errors_carry_a_delay_or_ask_for_a_manual_resume(tmp_path):
    client, counter = provider(tmp_path, quota_at={1}, manual_quota_at={2})
    for delay in (2.0, None):
        with pytest.raises(EmbeddingProviderError) as failure:
            embed(client)
        assert (failure.value.category, failure.value.retry_after_seconds) == ("QUOTA_RATE_LIMIT", delay)
    embed(client)
    assert (counter.state["calls"], counter.state["failed"]) == (3, 2)


def test_the_ceiling_survives_a_restart_and_nothing_leaves_after_it(tmp_path):
    client, _ = provider(tmp_path, ceiling=3)
    embed(client)
    embed(client)
    client, counter = provider(tmp_path, ceiling=3)
    embed(client)
    with pytest.raises(EmbeddingProviderError):
        embed(client)
    assert counter.state["calls"] == counter.state["succeeded"] == 3


def test_a_call_is_recorded_before_it_leaves(tmp_path):
    counter = CallCounter(tmp_path / "calls.json")
    seen = []

    def answer(request):
        seen.append(json.loads((tmp_path / "calls.json").read_text())["calls"])
        raise httpx.ConnectError("down")

    client = counted_provider(counter, httpx.MockTransport(answer))(api_key="simulated", timeout_seconds=1)
    with pytest.raises(EmbeddingProviderError):
        embed(client)
    assert seen == [1]


def test_the_key_file_must_be_private_and_hold_only_the_key(tmp_path):
    file = tmp_path / "key"
    file.write_text("fake-value\n")
    file.chmod(0o644)
    with pytest.raises(SystemExit) as refused:
        read_key(file)
    assert "fake-value" not in str(refused.value)
    file.chmod(0o600)
    assert read_key(file) == "fake-value"
    file.write_text("two words")
    with pytest.raises(SystemExit):
        read_key(file)


def test_a_real_run_is_refused_unless_the_record_is_completely_signed_and_unused():
    record = (run.CAMPAIGNS["0314"].story / "transmission-decision-record.md").read_text()
    assert "Statut : UTILISÉ" in record and not run.signed(record)
    complete = record.replace("Statut : UTILISÉ", "Statut : SIGNÉ")
    assert run.signed(complete)
    assert not run.signed(complete.replace("- [x]", "- [ ]", 1))
    assert not run.signed(re.sub("Signé par : .*", "Signé par : ______", complete))
    assert not run.signed(complete.replace("Statut : SIGNÉ", "Statut : NON SIGNÉ"))


def test_the_question_sets_are_complete_and_every_answerable_question_has_a_passage():
    manifests = [json.loads(path.read_text()) for path in run.manifests(run.CAMPAIGNS["0314"])]
    assert len({question["question"] for manifest in manifests for question in manifest["questions"]}) == 129
    stories = {question["id"]: question for manifest in manifests[:2] for question in manifest["questions"]}
    added = manifests[1]["questions"]
    assert [question["split"] for question in added].count("HELD_OUT") == 3 and len(added) == 12
    already_expected = {path for question in manifests[0]["questions"] for path in question["expectedStoryPaths"]}
    assert not already_expected & {path for question in added for path in question["expectedStoryPaths"]}
    passages = {item["questionId"]: item for item in json.loads(run.PASSAGES.read_text())["questions"]}
    assert set(passages) == {name for name, question in stories.items() if question["expectedStoryPaths"]}
    for name, item in passages.items():
        assert item["storyPath"] in stories[name]["expectedStoryPaths"] and item["passages"]
    document = (run.CAMPAIGNS["0314"].story / "question-set.md").read_text()
    assert all(question["question"] in document for question in added)
    assert all(passage["anchor"] in document for item in passages.values() for passage in item["passages"])


# --- verdict ---

STORY = "story-0311-story-lexical-v1"
ADR = "story-0272-adr-retrieval-v1"


def example():
    """The smallest measurement that meets every threshold."""
    questions, rows = {}, {name: [] for name in ("WORDS_0311", "OFF", "WORDS", "WORDS_AND_SEMANTICS")}

    def add(corpus, identifier, category, split, words, semantics, expected=True):
        questions[corpus, identifier] = {
            "class": category, "split": split, "expectedStoryPaths": ["s"] if expected and corpus == STORY else [],
            "expectedAdrPaths": ["a"] if corpus == ADR else []}
        for name, delivered in (("OFF", False), ("WORDS", words), ("WORDS_AND_SEMANTICS", semantics)):
            rows[name].append({
                "corpusId": corpus, "id": identifier, "maxDiscovered": 0 if name == "OFF" else 1,
                "deliveredStories": ["s"] if delivered and corpus == STORY else [], "deliveredAdrs": ["a"],
                "passageDelivered": delivered, "withinLimits": True, "provenanceVerified": True,
                "omissions": [], "questionVectors": 1})

    for number in range(3):
        add(STORY, f"V{number}", "CLOSE_VOCABULARY", "MAIN", True, True)
        add(STORY, f"P{number}", "PARAPHRASE", "MAIN", False, True)
        add(ADR, f"A{number}", "PARAPHRASE", "", True, True)
    add(STORY, "T1", "PARAPHRASE", "HELD_OUT", False, True)
    add(STORY, "N1", "NO_EVIDENCE", "MAIN", True, True, expected=False)
    add(STORY, "T2", "NO_EVIDENCE", "HELD_OUT", True, True, expected=False)
    return {"results": rows, "latency": {"addedOverNoStorySearch": {"p95Ms": 40.0}}}, questions


def judge(measurement, questions, calls=1_065):
    return verdict(measurement, questions, {"runs": []}, calls, 1_100)


def failed(result):
    return [item["measure"].split(",")[0] for item in result["checks"] if not item["passed"]]


def test_a_measurement_that_meets_every_threshold_passes():
    result = judge(*example())
    assert result["allThresholdsMet"], failed(result)
    assert "**no**" not in markdown(result)


@pytest.mark.parametrize(("condition", "change", "expected"), [
    ("WORDS_AND_SEMANTICS", {("P0",): {"deliveredStories": []}}, "Paraphrase"),
    ("WORDS_AND_SEMANTICS", {("T1",): {"deliveredStories": []}}, "Paraphrase"),
    ("WORDS_AND_SEMANTICS", {("V0", "V1"): {"deliveredStories": []}}, "Close vocabulary"),
    ("WORDS_AND_SEMANTICS", {("V0",): {"passageDelivered": False}}, "Expected passage"),
    ("WORDS", {("N1",): {"deliveredStories": []}}, "Story without relevant evidence"),
    ("WORDS_AND_SEMANTICS", {("A0", "A1"): {"deliveredAdrs": []}}, "Expected ADR"),
    ("OFF", {("A0",): {"questionVectors": 2}}, "Provider calls per question"),
    ("OFF", {("A0",): {"provenanceVerified": False}}, "Limits and provenance"),
    ("WORDS", {("A0",): {"omissions": ["ADR_SEMANTIC_DISCOVERY_OMITTED:X"]}},
     "Semantic search available for every question"),
])
def test_each_threshold_can_fail_alone(condition, change, expected):
    measurement, questions = example()
    for identifiers, values in change.items():
        for row in measurement["results"][condition]:
            if row["id"] in identifiers:
                row.update(values)
    result = judge(measurement, questions)
    assert failed(result) == [expected]
    assert not result["allThresholdsMet"]


def test_latency_and_total_calls_have_their_limits():
    measurement, questions = example()
    measurement["latency"]["addedOverNoStorySearch"]["p95Ms"] = 150.1
    assert failed(judge(measurement, questions, calls=1_101)) == [
        "Added latency", "Provider calls of the whole measurement"]


def test_the_words_only_replay_is_compared_with_the_published_results():
    published = json.loads((run.SCENARIOS / STORY / "results.json").read_text())
    measured = [copy.deepcopy(row) for item in published["runs"] for row in item["results"]]
    assert len(differences_with_0311(measured, published)) == len(CORRECTED_0311) == 2
    for row in measured:
        row |= CORRECTED_0311.get((row["corpusId"], row["id"], row["maxDiscovered"]), {})
    assert differences_with_0311(measured, published) == []
    measured[0]["usedTokens"] += 1
    del measured[-1]
    assert len(differences_with_0311(measured, published)) == 2
