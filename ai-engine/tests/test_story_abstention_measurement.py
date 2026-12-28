"""Story 0315: question set, used record, thresholds and published verdict, without a provider or a database."""

import json

import pytest

from evaluations import story_retrieval_run_live as run
from evaluations.story_abstention_verdict import markdown, verdict

CAMPAIGN = run.CAMPAIGNS["0315"]
CORPUS = "story-0315-story-abstention-v1"


def manifest():
    return json.loads(run.manifests(CAMPAIGN)[0].read_text())


def test_the_question_set_is_complete_and_documented():
    questions = manifest()["questions"]
    classes = [question["class"] for question in questions]
    assert {name: classes.count(name) for name in classes} == {
        "NO_EVIDENCE_NEAR": 12, "NO_EVIDENCE_FAR": 8, "PARAPHRASE": 10, "CLOSE_VOCABULARY": 5, "SIMILAR_STORIES": 5}
    assert len({question["question"] for question in questions}) == CAMPAIGN.questions == 40
    assert all(bool(question["expectedStoryPaths"]) != question["class"].startswith("NO_EVIDENCE")
               for question in questions)
    document = (CAMPAIGN.story / "question-set.md").read_text()
    assert all(f"| {question['id']} | {question['question']} |" in document for question in questions)
    earlier = {path for file in run.manifests(run.CAMPAIGNS["0314"])[:2]
               for question in json.loads(file.read_text())["questions"] for path in question["expectedStoryPaths"]}
    assert not earlier & {path for question in questions for path in question["expectedStoryPaths"]}


def test_the_plan_stays_under_the_ceiling():
    assert CAMPAIGN.planned_calls == 699 and CAMPAIGN.ceiling == 750
    assert run.CAMPAIGNS["0314"].planned_calls == 1_065


def example():
    """Twenty questions with an answer and twenty without; the rule meets every threshold exactly."""
    questions, rows = {}, {name: [] for name in ("GAP_NO_STORY", "GAP_WORDS", "GAP_OFF", "GAP_ON")}

    def add(identifier, category, **delivered):
        questions[CORPUS, identifier] = {
            "class": category, "expectedStoryPaths": [] if category.startswith("NO_EVIDENCE") else ["right"]}
        for name in rows:
            story = delivered.get(name)
            rows[name].append({"corpusId": CORPUS, "id": identifier, "deliveredStories": [story] if story else [],
                               "questionVectors": 1, "omissions": [], "withinLimits": True, "provenanceVerified": True})
            if name == "GAP_ON":
                rows[name][-1] |= {"withheld": not story, "warned": not story}

    for number in range(20):
        add(f"C{number}", "PARAPHRASE", GAP_OFF="right" if number < 14 else "wrong",
            GAP_ON="right" if number < 10 else "wrong" if number >= 14 else None)
        add(f"A{number}", "NO_EVIDENCE_NEAR", GAP_WORDS="wrong" if number < 4 else None, GAP_OFF="wrong",
            GAP_ON="wrong" if number < 4 else None)
    return {"results": rows, "minDistanceGap": 0.01, "latency": {"addedOverNoStorySearch": {"p95Ms": 150.0}}}, questions


def change(measurement, condition, identifier, **values):
    next(row for row in measurement["results"][condition] if row["id"] == identifier).update(values)


def failed(result):
    return [item["measure"].split(",")[0] for item in result["checks"] if not item["passed"]]


def test_the_limits_themselves_are_accepted():
    measurement, questions = example()
    result = verdict(measurement, questions, 750, 750)
    assert result["allThresholdsMet"], failed(result)
    assert result["groups"]["PARAPHRASE"]["GAP_ON"] == "10/6/0/20"
    assert result["lostByTheRule"] == ["C10", "C11", "C12", "C13"]
    assert "**no**" not in markdown(result)


@pytest.mark.parametrize(("condition", "identifier", "values", "expected"), [
    ("GAP_ON", "A9", {"deliveredStories": ["wrong"]}, "Story delivered without an answer"),
    ("GAP_WORDS", "A0", {"deliveredStories": []}, "Story delivered without an answer"),
    ("GAP_ON", "C0", {"deliveredStories": []}, "Expected Story found"),
    ("GAP_ON", "C10", {"deliveredStories": ["wrong"]}, "Wrong Story"),
    ("GAP_OFF", "C0", {"questionVectors": 2}, "Provider calls per question"),
    ("GAP_OFF", "C0", {"provenanceVerified": False}, "Limits and provenance"),
    ("GAP_ON", "C0", {"omissions": ["STORY_SEMANTIC_DISCOVERY_OMITTED:X"]},
     "Semantic search available for every question"),
    ("GAP_ON", "A9", {"warned": False}, "Agent told each time a Story is withheld"),
])
def test_each_threshold_can_fail_alone(condition, identifier, values, expected):
    measurement, questions = example()
    change(measurement, condition, identifier, **values)
    result = verdict(measurement, questions, 750, 750)
    assert failed(result) == [expected]
    assert not result["allThresholdsMet"] and "**no**" in markdown(result)


def test_losing_more_than_four_stories_fails_even_above_ten():
    measurement, questions = example()
    for number in range(14, 16):
        change(measurement, "GAP_OFF", f"C{number}", deliveredStories=["right"])
        change(measurement, "GAP_ON", f"C{number}", deliveredStories=["right"])
    assert verdict(measurement, questions, 750, 750)["allThresholdsMet"]
    change(measurement, "GAP_ON", "C0", deliveredStories=[])
    assert failed(verdict(measurement, questions, 750, 750)) == ["Expected Story found"]


def test_latency_and_calls_above_their_limit_fail():
    measurement, questions = example()
    measurement["latency"]["addedOverNoStorySearch"]["p95Ms"] = 150.1
    assert failed(verdict(measurement, questions, 751, 750)) == [
        "Added latency", "Provider calls of the whole measurement"]


def test_a_second_real_run_is_refused_because_the_record_is_used():
    record = (CAMPAIGN.story / "transmission-decision-record.md").read_text()
    assert "Statut : UTILISÉ" in record and not run.signed(record)
    assert run.signed(record.replace("Statut : UTILISÉ", "Statut : SIGNÉ"))
    assert "transmission record" in " ".join(run.blockers(CAMPAIGN))


def test_the_published_verdict_is_the_one_the_published_rows_give():
    published = json.loads((run.SCENARIOS / CAMPAIGN.question_sets[0] / "results.json").read_text())
    questions = {(manifest()["corpusId"], question["id"]): question for question in manifest()["questions"]}
    computed = verdict(published, questions, published["calls"]["calls"], CAMPAIGN.ceiling)
    assert computed == {name: published[name] for name in computed}
    assert failed(computed) == ["Story delivered without an answer", "Added latency"]
