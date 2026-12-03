"""Story 0272 D1: structural checks on the ADR retrieval gold set (no provider, no network)."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "ai-engine/evaluations/scenarios/story-0272-adr-retrieval-v1/manifest.json"
DECISIONS = ROOT / "docs/decisions"
TOKEN = re.compile(r"[a-z]+")
STOPWORDS = {"about", "between", "their", "there", "which", "where", "while", "would"}

# Story 0270 content guard patterns that must never appear in evaluation questions.
GUARD = [
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"),
]


def load() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def title_words(adr_path: str) -> set[str]:
    heading = next(line for line in (ROOT / adr_path).read_text(encoding="utf-8").splitlines()
                   if line.startswith("#"))
    title = re.sub(r"^#+\s*(ADR-\d+\s*[-—]+\s*)?", "", heading).lower()
    return {word for word in TOKEN.findall(title) if len(word) >= 5 and word not in STOPWORDS}


def test_schema_and_class_counts() -> None:
    manifest = load()
    questions = manifest["questions"]
    assert manifest["admissionCap"] == 5
    counts = {cls: sum(1 for q in questions if q["class"] == cls)
              for cls in ("PARAPHRASE", "KEYWORD", "NEGATIVE")}
    assert counts == {"PARAPHRASE": 12, "KEYWORD": 8, "NEGATIVE": 4}
    assert len({q["id"] for q in questions}) == len(questions) == 24
    assert len({q["question"] for q in questions}) == 24


def test_expected_paths_exist_and_negatives_expect_nothing() -> None:
    for question in load()["questions"]:
        if question["class"] == "NEGATIVE":
            assert question["expectedAdrPaths"] == [], question["id"]
            continue
        assert question["expectedAdrPaths"], question["id"]
        for path in question["expectedAdrPaths"]:
            assert re.fullmatch(r"docs/decisions/ADR-\d{3}\.md", path), path
            assert (ROOT / path).is_file(), path


def test_paraphrases_avoid_distinctive_title_words_of_their_targets() -> None:
    for question in load()["questions"]:
        if question["class"] != "PARAPHRASE":
            continue
        words = set(TOKEN.findall(question["question"].lower()))
        for path in question["expectedAdrPaths"]:
            overlap = words & title_words(path)
            assert not overlap, f"{question['id']} reuses {sorted(overlap)} from {path}"


def test_keyword_questions_share_vocabulary_with_their_target() -> None:
    for question in load()["questions"]:
        if question["class"] != "KEYWORD":
            continue
        words = set(TOKEN.findall(question["question"].lower()))
        assert any(words & title_words(path) for path in question["expectedAdrPaths"]), question["id"]


def test_no_question_trips_the_content_guard() -> None:
    for question in load()["questions"]:
        assert not any(pattern.search(question["question"]) for pattern in GUARD), question["id"]


HELDOUT = ROOT / "ai-engine/evaluations/scenarios/story-0273-adr-retrieval-heldout-v1/manifest.json"


def test_story_0273_heldout_set_is_paraphrase_only_and_lint_clean() -> None:
    heldout = json.loads(HELDOUT.read_text(encoding="utf-8"))
    questions = heldout["questions"]
    assert len(questions) == 8 and all(q["class"] == "PARAPHRASE" for q in questions)
    assert len({q["id"] for q in questions}) == 8
    v1_questions = {q["question"] for q in load()["questions"]}
    for question in questions:
        assert question["question"] not in v1_questions, question["id"]
        assert not any(pattern.search(question["question"]) for pattern in GUARD), question["id"]
        words = set(TOKEN.findall(question["question"].lower()))
        for path in question["expectedAdrPaths"]:
            assert (ROOT / path).is_file(), path
            overlap = words & title_words(path)
            assert not overlap, f"{question['id']} reuses {sorted(overlap)} from {path}"


HELDOUT_V2 = ROOT / "ai-engine/evaluations/scenarios/story-0275-adr-retrieval-heldout-v2/manifest.json"


def test_story_0275_heldout_v2_is_new_lint_clean_and_mixed() -> None:
    questions = json.loads(HELDOUT_V2.read_text(encoding="utf-8"))["questions"]
    counts = {cls: sum(1 for q in questions if q["class"] == cls) for cls in ("PARAPHRASE", "NEGATIVE")}
    assert counts == {"PARAPHRASE": 8, "NEGATIVE": 4} and len(questions) == 12
    assert len({q["id"] for q in questions}) == 12
    earlier = {q["question"] for q in load()["questions"]}
    earlier |= {q["question"] for q in json.loads(HELDOUT.read_text(encoding="utf-8"))["questions"]}
    for question in questions:
        assert question["question"] not in earlier, question["id"]
        assert not any(pattern.search(question["question"]) for pattern in GUARD), question["id"]
        if question["class"] == "NEGATIVE":
            assert question["expectedAdrPaths"] == [], question["id"]
            continue
        words = set(TOKEN.findall(question["question"].lower()))
        for path in question["expectedAdrPaths"]:
            assert (ROOT / path).is_file(), path
            overlap = words & title_words(path)
            assert not overlap, f"{question['id']} reuses {sorted(overlap)} from {path}"


def test_story_0278_heldout_v4_is_validated_new_and_covers_the_three_classes() -> None:
    scenarios = ROOT / "ai-engine/evaluations/scenarios"
    v4 = scenarios / "story-0278-adr-admission-heldout-v4" / "manifest.json"
    raw = json.loads(v4.read_text(encoding="utf-8"))
    assert raw["status"] == "OWNER_VALIDATED"
    classes = [q["class"] for q in raw["questions"]]
    assert (classes.count("PARAPHRASE"), classes.count("KEYWORD"), classes.count("NEGATIVE")) == (12, 4, 4)
    earlier = set()
    for manifest in scenarios.glob("story-*adr*/manifest.json"):
        # Only sets that predate held-out v4 (later Stories may reuse its questions, e.g. Story 0279 sections).
        if manifest == v4 or int(manifest.parent.name.split("-")[1]) >= 278:
            continue
        for question in json.loads(manifest.read_text(encoding="utf-8")).get("questions", []):
            earlier.update(question.get("expectedAdrPaths", []))
            earlier.update(section["adrPath"] for section in question.get("expectedSections", []))
    for question in raw["questions"]:
        assert not any(pattern.search(question["question"]) for pattern in GUARD), question["id"]
        if question["class"] == "NEGATIVE":
            assert question["expectedAdrPaths"] == [], question["id"]
            continue
        assert question["expectedAdrPaths"], question["id"]
        for path in question["expectedAdrPaths"]:
            assert (ROOT / path).is_file(), path
            assert path not in earlier, (question["id"], path)
