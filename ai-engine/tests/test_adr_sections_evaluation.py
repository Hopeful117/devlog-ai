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
