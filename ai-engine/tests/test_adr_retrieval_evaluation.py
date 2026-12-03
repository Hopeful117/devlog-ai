"""Story 0272 D2/D4: offline ADR retrieval evaluation on hand-made v2 captures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evaluations import adr_retrieval as ev

REV = "a" * 40
A, B, C, D, E = (f"docs/decisions/ADR-00{n}.md" for n in range(1, 6))


def gold(tmp_path: Path) -> Path:
    path = tmp_path / "gold.json"
    path.write_text(json.dumps({"admissionCap": 2, "questions": [
        {"id": "P1", "class": "PARAPHRASE", "question": "para one", "expectedAdrPaths": [A]},
        {"id": "P2", "class": "PARAPHRASE", "question": "para two", "expectedAdrPaths": [B]},
        {"id": "K1", "class": "KEYWORD", "question": "key one", "expectedAdrPaths": [C]},
        {"id": "N1", "class": "NEGATIVE", "question": "neg one", "expectedAdrPaths": []},
    ]}), encoding="utf-8")
    return path


def capture(directory: Path, question: str, lexical, semantic, admitted, revision=REV, name=None) -> None:
    fused = list(dict.fromkeys(list(admitted) + list(lexical) + [p for p, _ in semantic]))
    directory.mkdir(exist_ok=True)
    (directory / f"{name or question.replace(' ', '-')}.json").write_text(json.dumps({
        "protocolVersion": ev.CAPTURE_PROTOCOL, "question": question, "revision": revision, "latencyMs": 40,
        "adrDiscovery": {"lexical": list(lexical),
                         "semantic": [{"path": p, "distance": d} for p, d in semantic],
                         "fused": fused, "admitted": list(admitted)},
        "adrWarnings": [],
    }), encoding="utf-8")


def run(tmp_path: Path) -> dict:
    questions, cap = ev.load_gold(gold(tmp_path))
    return ev.evaluate(questions, ev.match(questions, ev.load_captures(tmp_path / "caps"), REV), cap)


def test_semantic_rescue_of_paraphrases_gives_keep_hybrid(tmp_path: Path) -> None:
    caps = tmp_path / "caps"
    capture(caps, "para one", [], [(A, 0.2)], [A])
    capture(caps, "para two", [D], [(B, 0.25)], [B, D])
    capture(caps, "key one", [C], [(C, 0.3)], [C])
    capture(caps, "neg one", [], [], [])
    result = run(tmp_path)

    assert result["summary"]["PARAPHRASE"]["LEXICAL"]["recall"] == 0.0
    assert result["summary"]["PARAPHRASE"]["HYBRID"]["recall"] == 1.0
    assert result["recommendation"]["verdict"] == "KEEP_HYBRID"
    p1 = next(row for row in result["questions"] if row["id"] == "P1")
    assert p1["semanticOnly"] == [A] and p1["lexicalOnly"] == []
    assert result["distances"]["expected"]["count"] == 3


def test_no_gain_gives_lexical_sufficient(tmp_path: Path) -> None:
    caps = tmp_path / "caps"
    capture(caps, "para one", [A], [(A, 0.2)], [A])
    capture(caps, "para two", [B], [], [B])
    capture(caps, "key one", [C], [], [C])
    capture(caps, "neg one", [], [], [])
    assert run(tmp_path)["recommendation"]["verdict"] == "LEXICAL_SUFFICIENT"


def test_gain_with_noise_or_keyword_regression_gives_tune_bounds(tmp_path: Path) -> None:
    caps = tmp_path / "caps"
    capture(caps, "para one", [], [(A, 0.3), (E, 0.35)], [A, E])   # gain, but noise 50 %
    capture(caps, "para two", [B], [(D, 0.38)], [D, B])
    capture(caps, "key one", [C], [(E, 0.39)], [E])                 # keyword recall drops
    capture(caps, "neg one", [], [(D, 0.39)], [D])                  # false positive
    result = run(tmp_path)

    assert result["recommendation"]["verdict"] == "TUNE_BOUNDS"
    assert result["recommendation"]["keywordRecallDropPoints"] == 100.0
    assert result["summary"]["NEGATIVE"]["HYBRID"]["falsePositive"] == 1.0


def test_evaluation_is_deterministic_and_markdown_names_the_verdict(tmp_path: Path) -> None:
    caps = tmp_path / "caps"
    capture(caps, "para one", [], [(A, 0.2)], [A])
    capture(caps, "para two", [], [(B, 0.2)], [B])
    capture(caps, "key one", [C], [], [C])
    capture(caps, "neg one", [], [], [])
    assert run(tmp_path) == run(tmp_path)
    assert "`KEEP_HYBRID`" in ev.markdown(run(tmp_path))


@pytest.mark.parametrize("problem", ["revision", "unknown", "duplicate", "missing"])
def test_captures_not_matching_the_gold_set_are_rejected(tmp_path: Path, problem: str) -> None:
    caps = tmp_path / "caps"
    capture(caps, "para one", [A], [], [A], revision="b" * 40 if problem == "revision" else REV)
    capture(caps, "para two", [B], [], [B])
    capture(caps, "key one", [C], [], [C])
    if problem != "missing":
        capture(caps, "neg one", [], [], [])
    if problem == "unknown":
        capture(caps, "other question", [], [], [])
    if problem == "duplicate":
        capture(caps, "key one", [C], [], [C], name="dup")
    questions, _ = ev.load_gold(gold(tmp_path))
    with pytest.raises(ValueError):
        ev.match(questions, ev.load_captures(caps), REV)


def test_v1_captures_in_the_directory_are_ignored(tmp_path: Path) -> None:
    caps = tmp_path / "caps"
    capture(caps, "para one", [A], [], [A])
    (caps / "legacy.json").write_text(json.dumps({"protocolVersion": "story-0206-live-capture/v1"}))
    assert [c.question for c in ev.load_captures(caps)] == ["para one"]


def test_cli_writes_json_and_markdown(tmp_path: Path) -> None:
    caps = tmp_path / "caps"
    capture(caps, "para one", [], [(A, 0.2)], [A])
    capture(caps, "para two", [], [(B, 0.2)], [B])
    capture(caps, "key one", [C], [], [C])
    capture(caps, "neg one", [], [], [])
    out, md = tmp_path / "result.json", tmp_path / "report.md"
    assert ev.main(["--captures", str(caps), "--revision", REV, "--gold", str(gold(tmp_path)),
                    "--out", str(out), "--markdown", str(md)]) == 0
    assert json.loads(out.read_text())["recommendation"]["verdict"] == "KEEP_HYBRID"
    assert "| PARAPHRASE | HYBRID |" in md.read_text()


def test_the_real_gold_set_loads() -> None:
    questions, cap = ev.load_gold()
    assert cap == 5 and len(questions) == 24


def test_story_0273_admission_reasons_and_floor_are_reported(tmp_path: Path) -> None:
    caps = tmp_path / "caps"
    capture(caps, "para one", [], [(A, 0.2)], [A])
    capture(caps, "para two", [], [(B, 0.2)], [B])
    capture(caps, "key one", [C], [], [C])
    capture(caps, "neg one", [], [], [])
    file = caps / "para-one.json"
    raw = json.loads(file.read_text())
    raw["adrDiscovery"]["admissions"] = {A: "ADMITTED", D: "BUDGET_EXHAUSTED"}
    raw["adrDiscovery"]["semanticFloorApplied"] = True
    file.write_text(json.dumps(raw))
    row = next(r for r in run(tmp_path)["questions"] if r["id"] == "P1")
    assert row["admissions"] == {A: "ADMITTED", D: "BUDGET_EXHAUSTED"}
    assert row["semanticFloorApplied"] is True


def test_paraphrase_only_set_reports_metrics_without_a_verdict(tmp_path: Path) -> None:
    path = tmp_path / "heldout.json"
    path.write_text(json.dumps({"admissionCap": 2, "questions": [
        {"id": "H1", "class": "PARAPHRASE", "question": "held one", "expectedAdrPaths": [A]}]}))
    caps = tmp_path / "caps"
    capture(caps, "held one", [], [(A, 0.2)], [A])
    questions, cap = ev.load_gold(path)
    result = ev.evaluate(questions, ev.match(questions, ev.load_captures(caps), REV), cap)
    assert result["summary"]["PARAPHRASE"]["HYBRID"]["recall"] == 1.0
    assert result["recommendation"]["verdict"] is None
    assert "No D4 verdict" in ev.markdown(result)


def test_the_heldout_set_loads() -> None:
    questions, cap = ev.load_gold(ev.GOLD_PATH.parents[1] / "story-0273-adr-retrieval-heldout-v1/manifest.json")
    assert cap == 5 and len(questions) == 8


def test_story_0275_unfiltered_hybrid_rebuilds_the_order_without_the_cutoff(tmp_path: Path) -> None:
    caps = tmp_path / "caps"
    # Production kept only A (eligible); every lexical match would have let D and E in first.
    capture(caps, "para one", [D, E, A], [(A, 0.2)], [A])
    raw_file = caps / "para-one.json"
    raw = json.loads(raw_file.read_text())
    raw["adrDiscovery"]["lexicalEligible"] = [A]
    raw["adrDiscovery"]["lexicalCutoffApplied"] = True
    raw_file.write_text(json.dumps(raw))
    capture(caps, "para two", [B], [(B, 0.2)], [B])
    capture(caps, "key one", [C], [], [C])
    capture(caps, "neg one", [D], [], [])
    result = run(tmp_path)
    p1 = next(row for row in result["questions"] if row["id"] == "P1")
    assert p1["lexicalCutoffApplied"] is True
    assert (p1["lexicalCount"], p1["lexicalEligibleCount"]) == (3, 1)
    assert p1["rankings"]["HYBRID"] == [A]
    assert p1["rankings"]["HYBRID_UNFILTERED"] == [A, D]   # fused A first, then lexical rank; cap 2
    n1 = next(row for row in result["questions"] if row["id"] == "N1")
    assert n1["scores"]["HYBRID"]["falsePositive"] == 0.0
    assert n1["scores"]["HYBRID_UNFILTERED"]["falsePositive"] == 1.0


def test_story_0275_heldout_v2_loads() -> None:
    questions, cap = ev.load_gold(ev.GOLD_PATH.parents[1] / "story-0275-adr-retrieval-heldout-v2/manifest.json")
    assert cap == 5 and len(questions) == 12


def test_story_0278_equal_weight_replay_reproduces_the_story_0277_admitted_lists() -> None:
    root = Path(__file__).resolve().parents[1] / "evaluations" / "captures"
    checked = 0
    for name in ("story-0277-run1-frozen", "story-0277-run1-heldout-v2", "story-0277-run1-heldout-v3"):
        for capture in ev.load_captures(root / name):
            replay = ev.ranking(capture, "HYBRID_EQUAL_WEIGHTS", 5)
            assert set(replay) == set(capture.admitted), capture.question[:60]
            checked += 1
    assert checked == 49


def test_story_0278_semantic_weight_puts_semantic_only_adrs_before_lexical_only_ones() -> None:
    capture = ev.Capture(
        question="q", revision="r", latency_ms=None,
        lexical=("L1", "L2", "L3"), semantic=(("S1", 0.3), ("S2", 0.31), ("S3", 0.32)),
        fused=(), admitted=(), warnings=(), lexical_eligible=("L1", "L2", "L3"))
    assert ev.weighted_hybrid(capture, 5, 1.0, 1.0) == ("L1", "S1", "L2", "S2", "L3")
    assert ev.weighted_hybrid(capture, 5, 1.0, 1.5) == ("S1", "S2", "S3", "L1", "L2")
