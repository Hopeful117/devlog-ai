"""Story 0276 D5: section gold lint and "section delivered@5" scoring (no provider, no network)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evaluations import adr_sections

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = ROOT / "ai-engine/evaluations/scenarios"
DECISIONS = ROOT / "docs/decisions"


def test_story_0276_section_gold_is_validated_and_consistent_with_its_source_corpora() -> None:
    raw = json.loads(adr_sections.GOLD_PATH.read_text(encoding="utf-8"))
    assert raw["status"] == "OWNER_VALIDATED"
    sources = {}
    for question in raw["questions"]:
        corpus = sources.setdefault(question["sourceCorpus"], {
            q["id"]: q for q in json.loads(
                (SCENARIOS / question["sourceCorpus"] / "manifest.json").read_text(encoding="utf-8"))["questions"]})
        source = corpus[question["id"]]
        assert source["class"] == "PARAPHRASE"
        assert source["question"] == question["question"]
        assert {s["adrPath"] for s in question["expectedSections"]} == set(source["expectedAdrPaths"])
    assert len(raw["questions"]) == 20


def test_story_0276_every_accepted_heading_exists_exactly_once() -> None:
    for pair in adr_sections.load_section_gold():
        text = adr_sections.normalize((ROOT / pair.adr_path).read_text(encoding="utf-8"))
        headings = [m.group(2).strip() for m in adr_sections.HEADING.finditer(text)]
        for heading in pair.headings:
            assert headings.count(heading) == 1, (pair.question_id, pair.adr_path, heading)


DOC = "# ADR-900 — Title\n\n## Status\n\nAccepted\n\n## Context\n\n" + "c" * 3000 + \
      "\n\n## Decision\n\n" + "d" * 3000 + "\n"


def capture(shares: dict[str, int], excerpts: dict[str, list[dict[str, int]]] | None = None) -> dict:
    return {"protocolVersion": "story-0272-adr-capture/v2", "question": "Q?", "revision": "r",
            "adrDiscovery": {"admitted": ["docs/decisions/ADR-900.md"], "shares": shares,
                             "excerpts": excerpts or {}}}


def setup(tmp_path: Path, record: dict) -> tuple[tuple[adr_sections.SectionPair, ...], dict, Path]:
    captures = tmp_path / "captures"
    captures.mkdir()
    (captures / "Q.json").write_text(json.dumps(record), encoding="utf-8")
    adr_dir = tmp_path / "adr"
    adr_dir.mkdir()
    (adr_dir / "ADR-900.md").write_text(DOC, encoding="utf-8")
    pairs = (adr_sections.SectionPair("P99", "corpus", "Q?", "docs/decisions/ADR-900.md", ("Decision",)),)
    return pairs, adr_sections.load_section_captures([captures]), adr_dir


def test_story_0276_prefix_misses_a_late_section_that_the_excerpt_delivers(tmp_path: Path) -> None:
    decision = DOC.index("## Decision")
    record = capture({"docs/decisions/ADR-900.md": 2000},
                     {"docs/decisions/ADR-900.md": [{"start": 0, "end": 40},
                                                    {"start": decision, "end": decision + 1500}]})
    pairs, captures, adr_dir = setup(tmp_path, record)
    summary = adr_sections.evaluate(pairs, captures, adr_dir)["summary"]["corpus"]
    assert summary["sectionDeliveredPrefix"] == 0.0
    assert summary["sectionDeliveredExcerpt"] == 1.0


def test_story_0276_without_excerpt_both_variants_use_the_prefix(tmp_path: Path) -> None:
    pairs, captures, adr_dir = setup(tmp_path, capture({"docs/decisions/ADR-900.md": len(DOC)}))
    result = adr_sections.evaluate(pairs, captures, adr_dir)
    summary = result["summary"]["corpus"]
    assert summary["sectionDeliveredPrefix"] == summary["sectionDeliveredExcerpt"] == 1.0
    assert set(result["adrSha256"]) == {"docs/decisions/ADR-900.md"}


def test_story_0276_section_needs_the_first_500_characters_of_its_body() -> None:
    start, need = adr_sections.section_span(DOC, "Decision")
    assert DOC[start:].startswith("## Decision")
    assert need == start + len("## Decision") + 500


def test_story_0276_captures_without_shares_are_rejected(tmp_path: Path) -> None:
    record = capture({})
    pairs, captures, adr_dir = setup(tmp_path, record)
    with pytest.raises(ValueError, match="no share"):
        adr_sections.evaluate(pairs, captures, adr_dir)


# --- Story 0277 D3: R0 / D1 replays and held-out v3 lint ---

LONG = ("# ADR-901 — T\n\n## Status\n\nAccepted\n\n## Context\n\n" + "c" * 4000 + "\n\n## Decision\n\n"
        + "d" * 4000 + "\n\n## Amendment\n\n" + "a" * 3000 + "\n")


def test_story_0277_d1_keeps_the_prefix_first_when_chunk_zero_is_a_hit() -> None:
    amendment = LONG.index("## Amendment")
    zero_end = LONG.index("## Decision")
    hits = ((2, amendment, len(LONG)), (0, 0, zero_end))  # later chunk best, chunk 0 second
    r0 = adr_sections.replay_excerpt(LONG, hits, 5000, "R0")
    d1 = adr_sections.replay_excerpt(LONG, hits, 5000, "D1")
    assert r0[0][0] == 0 and r0[0][1] < 100 and r0[1][0] == amendment  # Status header + amendment chunk
    assert d1[0] == (0, zero_end)  # prefix up to the end of chunk 0 first
    assert d1[1][0] == amendment and d1[1][1] - d1[1][0] < len(LONG) - amendment  # amendment gets the rest


def test_story_0277_replays_agree_without_chunk_zero_and_fall_back_when_only_the_prefix_fits() -> None:
    amendment = LONG.index("## Amendment")
    later_only = ((2, amendment, len(LONG)),)
    assert adr_sections.replay_excerpt(LONG, later_only, 5000, "R0") == adr_sections.replay_excerpt(
        LONG, later_only, 5000, "D1")
    big_zero = ((0, 0, 4900), (2, amendment, len(LONG)))
    assert adr_sections.replay_excerpt(LONG, big_zero, 5000, "D1") is None  # only the prefix got budget


def test_story_0277_captures_without_chunk_ranges_are_not_replayed(tmp_path: Path) -> None:
    record = capture({"docs/decisions/ADR-900.md": 2000})
    record["adrDiscovery"]["semantic"] = [{"path": "docs/decisions/ADR-900.md", "distance": 0.2,
                                           "chunks": [{"ordinal": 1, "distance": 0.2}]}]
    pairs, captures, adr_dir = setup(tmp_path, record)
    summary = adr_sections.evaluate(pairs, captures, adr_dir)["summary"]["corpus"]
    assert summary["sectionDeliveredR0"] is None and summary["sectionDeliveredD1"] is None
    assert summary["sectionDeliveredPrefix"] is not None and summary["replayMismatches"] is None


V3 = SCENARIOS / "story-0277-adr-excerpt-heldout-v3" / "manifest.json"


def test_story_0277_heldout_v3_is_validated_new_and_targets_late_sections() -> None:
    raw = json.loads(V3.read_text(encoding="utf-8"))
    assert raw["status"] == "OWNER_VALIDATED" and len(raw["questions"]) == 13
    earlier = set()
    for manifest in SCENARIOS.glob("*adr*/manifest.json"):
        if manifest == V3:
            continue
        for question in json.loads(manifest.read_text(encoding="utf-8")).get("questions", []):
            earlier.update(question.get("expectedAdrPaths", []))
            earlier.update(section["adrPath"] for section in question.get("expectedSections", []))
    for question in raw["questions"]:
        assert question["class"] == "PARAPHRASE"
        (path,) = question["expectedAdrPaths"]
        assert path not in earlier, path
        text = adr_sections.normalize((ROOT / path).read_text(encoding="utf-8"))
        starts = [adr_sections.section_span(text, heading)[0]
                  for section in question["expectedSections"] for heading in section["acceptedHeadings"]]
        if question["id"] in ("T12", "T13"):
            assert min(starts) < 5000, question["id"]
        else:
            assert min(starts) >= 5000, question["id"]


def test_story_0277_whole_admitted_adr_replays_as_the_prefix_without_chunk_ranges(tmp_path: Path) -> None:
    record = capture({"docs/decisions/ADR-900.md": len(DOC) + 10})  # admitted whole, hits untraced
    record["adrDiscovery"]["semantic"] = [{"path": "docs/decisions/ADR-900.md", "distance": 0.2,
                                           "chunks": [{"ordinal": 1, "distance": 0.2, "start": -1, "end": -1}]}]
    pairs, captures, adr_dir = setup(tmp_path, record)
    summary = adr_sections.evaluate(pairs, captures, adr_dir)["summary"]["corpus"]
    assert summary["sectionDeliveredR0"] == summary["sectionDeliveredD1"] == summary["sectionDeliveredPrefix"] == 1.0


# Story 0279 D2/D3 ------------------------------------------------------------------------------

def test_story_0279_s4_serves_the_best_chunk_first_unless_chunk_zero_is_near_tied() -> None:
    amendment = LONG.index("## Amendment")
    zero_end = LONG.index("## Decision")
    header = adr_sections.header_end(LONG)
    hits = ((2, amendment, len(LONG)), (0, 0, zero_end))
    far = adr_sections.replay_excerpt(LONG, hits, 5000, "S4", {2: 0.29, 0: 0.33})
    assert far[-1] == (amendment, len(LONG))  # best chunk whole
    assert far[0][0] == 0 and header < far[0][1] <= zero_end  # remainder extends the header
    near = adr_sections.replay_excerpt(LONG, hits, 5000, "S4", {2: 0.290, 0: 0.296})
    assert near == adr_sections.replay_excerpt(LONG, hits, 5000, "D1")
    disabled = adr_sections.replay_excerpt(LONG, hits, 5000, "S4", {2: 0.29, 0: 0.33}, near_tie=-1.0)
    assert disabled == adr_sections.replay_excerpt(LONG, hits, 5000, "D1")


def test_story_0279_s4_equals_d1_when_chunk_zero_is_first_or_absent() -> None:
    amendment = LONG.index("## Amendment")
    zero_end = LONG.index("## Decision")
    zero_first = ((0, 0, zero_end), (2, amendment, len(LONG)))
    later_only = ((2, amendment, len(LONG)),)
    for hits in (zero_first, later_only):
        assert adr_sections.replay_excerpt(LONG, hits, 5000, "S4", {0: 0.2, 2: 0.4}) == \
            adr_sections.replay_excerpt(LONG, hits, 5000, "D1")


SECTION_V4 = SCENARIOS / "story-0279-adr-section-gold-v4" / "manifest.json"
V5 = SCENARIOS / "story-0279-adr-excerpt-heldout-v5" / "manifest.json"
DIAGNOSIS = (SCENARIOS / "story-0276-adr-section-gold-v1" / "manifest.json", V3)


def test_story_0279_section_gold_v4_is_validated_and_covers_the_v4_paraphrases() -> None:
    raw = json.loads(SECTION_V4.read_text(encoding="utf-8"))
    assert raw["status"] == "OWNER_VALIDATED"
    v4 = {q["id"]: q for q in json.loads(
        (SCENARIOS / "story-0278-adr-admission-heldout-v4" / "manifest.json").read_text(encoding="utf-8"))["questions"]}
    assert [q["id"] for q in raw["questions"]] == [f"W{i:02d}" for i in range(1, 13)]
    for question in raw["questions"]:
        assert question["question"] == v4[question["id"]]["question"]
        assert {s["adrPath"] for s in question["expectedSections"]} == set(v4[question["id"]]["expectedAdrPaths"])
        for section in question["expectedSections"]:
            text = adr_sections.normalize((ROOT / section["adrPath"]).read_text(encoding="utf-8"))
            for heading in section["acceptedHeadings"]:
                adr_sections.section_span(text, heading)  # raises when missing


def test_story_0279_heldout_v5_is_validated_new_and_targets_late_sections() -> None:
    raw = json.loads(V5.read_text(encoding="utf-8"))
    assert raw["status"] == "OWNER_VALIDATED" and len(raw["questions"]) == 16
    diagnosis_adrs, earlier_questions = set(), set()
    for manifest in DIAGNOSIS + (SECTION_V4,):
        for question in json.loads(manifest.read_text(encoding="utf-8"))["questions"]:
            diagnosis_adrs.update(section["adrPath"] for section in question.get("expectedSections", []))
    for manifest in SCENARIOS.glob("*/manifest.json"):
        if manifest != V5:
            earlier_questions.update(q.get("question") for q in json.loads(
                manifest.read_text(encoding="utf-8")).get("questions", []))
    for question in raw["questions"]:
        assert question["class"] == "PARAPHRASE" and question["question"] not in earlier_questions
        (path,) = question["expectedAdrPaths"]
        assert path not in diagnosis_adrs, path
        text = adr_sections.normalize((ROOT / path).read_text(encoding="utf-8"))
        starts = [adr_sections.section_span(text, heading)[0]
                  for section in question["expectedSections"] for heading in section["acceptedHeadings"]]
        assert min(starts) >= 6500, question["id"]


def test_story_0279_s4_replay_on_the_heldout_v5_captures() -> None:
    pairs = adr_sections.load_section_gold(V5)
    captures = adr_sections.load_section_captures(
        [ROOT / "ai-engine/evaluations/captures/story-0279-run1-heldout-v5"])
    summary = adr_sections.evaluate(pairs, captures, DECISIONS)["summary"]["story-0279-adr-excerpt-heldout-v5"]
    assert summary["replayMismatches"] == []  # live D1 equals the D1 replay
    assert summary["sectionDeliveredD1"] == 0.312 and summary["sectionDeliveredS4"] == 0.562
