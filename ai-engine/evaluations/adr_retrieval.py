"""Story 0272: offline evaluation of ADR retrieval from live capture protocol v2.

Evaluation-only (ADR-066). It reads a gold question set and ``story-0272-adr-capture/v2``
captures, and derives three conditions from each single live run:

- LEXICAL: the lexical ADR ranking alone, cut at the admission cap;
- SEMANTIC: the semantic ADR ranking alone, cut at the admission cap;
- HYBRID: the ADRs actually admitted (RRF fusion and priority sort, as in production).

It never accesses a repository, database, provider or production index.
"""

from __future__ import annotations

import argparse
import math
import json
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

CAPTURE_PROTOCOL = "story-0272-adr-capture/v2"
GOLD_PATH = Path(__file__).parent / "scenarios/story-0272-adr-retrieval-v1/manifest.json"
CONDITIONS = ("LEXICAL", "SEMANTIC", "HYBRID", "HYBRID_UNFILTERED", "HYBRID_EQUAL_WEIGHTS")
# Story 0275 D3: production composition defaults mirrored to rebuild the hybrid without the lexical cut-off.
FUSION_LEXICAL_DEPTH = 3
FUSION_K = 60
CLASSES = ("PARAPHRASE", "KEYWORD", "NEGATIVE")

# Pre-registered decision rule (Story 0272 D4). Gains and noise rise are percentage points.
KEEP_MIN_PARAPHRASE_GAIN = 15.0
LEXICAL_SUFFICIENT_MAX_GAIN = 5.0
MAX_NOISE_RISE = 15.0


@dataclass(frozen=True)
class GoldQuestion:
    question_id: str
    question_class: str
    question: str
    expected: frozenset[str]


@dataclass(frozen=True)
class Capture:
    question: str
    revision: str
    latency_ms: int | None
    lexical: tuple[str, ...]
    semantic: tuple[tuple[str, float], ...]
    fused: tuple[str, ...]
    admitted: tuple[str, ...]
    warnings: tuple[str, ...]
    admissions: tuple[tuple[str, str], ...] = ()
    semantic_floor_applied: bool = False
    lexical_eligible: tuple[str, ...] | None = None  # Story 0275 D3; None = not reported
    lexical_cutoff_applied: bool = False


def load_gold(path: Path = GOLD_PATH) -> tuple[tuple[GoldQuestion, ...], int]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    questions = tuple(
        GoldQuestion(str(q["id"]), str(q["class"]), str(q["question"]), frozenset(q["expectedAdrPaths"]))
        for q in raw["questions"]
    )
    if len({q.question for q in questions}) != len(questions):
        raise ValueError("gold questions must be unique")
    return questions, int(raw.get("admissionCap", 5))


def load_captures(directory: Path) -> tuple[Capture, ...]:
    captures = []
    for file in sorted(directory.glob("*.json")):
        raw = json.loads(file.read_text(encoding="utf-8"))
        if raw.get("protocolVersion") != CAPTURE_PROTOCOL:
            continue  # v1 and other files are not part of this evaluation
        trace = raw.get("adrDiscovery") or {}
        captures.append(Capture(
            question=str(raw["question"]),
            revision=str(raw["revision"]),
            latency_ms=int(raw["latencyMs"]) if raw.get("latencyMs") is not None else None,
            lexical=tuple(trace.get("lexical", [])),
            semantic=tuple((str(hit["path"]), float(hit["distance"])) for hit in trace.get("semantic", [])),
            fused=tuple(trace.get("fused", [])),
            admitted=tuple(trace.get("admitted", [])),
            warnings=tuple(raw.get("adrWarnings", [])),
            admissions=tuple((str(path), str(reason)) for path, reason in (trace.get("admissions") or {}).items()),
            semantic_floor_applied=bool(trace.get("semanticFloorApplied", False)),
            lexical_eligible=tuple(trace["lexicalEligible"]) if trace.get("lexicalEligible") is not None else None,
            lexical_cutoff_applied=bool(trace.get("lexicalCutoffApplied", False)),
        ))
    return tuple(captures)


def match(gold: tuple[GoldQuestion, ...], captures: tuple[Capture, ...], revision: str) -> dict[str, Capture]:
    """One capture per gold question, all at the pinned revision; anything else is rejected."""
    by_question: dict[str, Capture] = {}
    known = {q.question for q in gold}
    for capture in captures:
        if capture.question not in known:
            raise ValueError(f"capture for a question outside the gold set: {capture.question[:60]!r}")
        if capture.revision != revision:
            raise ValueError(f"capture at revision {capture.revision}, expected {revision}")
        if capture.question in by_question:
            raise ValueError(f"duplicate capture for question: {capture.question[:60]!r}")
        by_question[capture.question] = capture
    missing = [q.question_id for q in gold if q.question not in by_question]
    if missing:
        raise ValueError(f"missing captures for {missing}")
    return by_question


def ranking(capture: Capture, condition: str, cap: int) -> tuple[str, ...]:
    if condition == "LEXICAL":
        return capture.lexical[:cap]
    if condition == "SEMANTIC":
        return tuple(path for path, _ in capture.semantic)[:cap]
    if condition == "HYBRID_UNFILTERED":
        return unfiltered_hybrid(capture, cap)
    if condition == "HYBRID_EQUAL_WEIGHTS":
        return weighted_hybrid(capture, cap, 1.0, 1.0)
    ordered = tuple(path for path in capture.fused if path in set(capture.admitted))
    return ordered[:cap]


def weighted_hybrid(capture: Capture, cap: int, lexical_weight: float, semantic_weight: float) -> tuple[str, ...]:
    """Story 0278 D2: the admitted order the collector gives with the given ADR fusion weights.

    Mirrors DocumentBodyCollector and RetrievalFusionService exactly: RRF (k=60) of the eligible
    lexical top FUSION_LEXICAL_DEPTH with the semantic ranking, normalized to 0-100 and rounded
    half-up like Math.round; candidates are the eligible lexical hits and the semantic hits, ordered
    by fused score, then eligible lexical position, then ADR number. With 1.0/1.0 it reproduces the
    pre-Story 0278 order; the semantic floor is not replayed.
    """
    eligible = list(capture.lexical_eligible if capture.lexical_eligible is not None else capture.lexical)
    semantic = [path for path, _ in capture.semantic]
    lexical_input = eligible[:FUSION_LEXICAL_DEPTH]
    lexical_rank = {path: i for i, path in reversed(list(enumerate(lexical_input, 1)))}
    semantic_rank = {path: i for i, path in reversed(list(enumerate(semantic, 1)))}
    fused: dict[str, int] = {}
    if semantic:
        maximum = (lexical_weight + semantic_weight) / (FUSION_K + 1)
        for path in dict.fromkeys(lexical_input + semantic):
            raw = (lexical_weight / (FUSION_K + lexical_rank[path]) if path in lexical_rank else 0.0) \
                + (semantic_weight / (FUSION_K + semantic_rank[path]) if path in semantic_rank else 0.0)
            fused[path] = math.floor(min(100.0, raw / maximum * 100) + 0.5)
    position = {path: i for i, path in enumerate(eligible)}

    def number(path: str) -> int:
        digits = "".join(ch for ch in path.rsplit("/", 1)[-1] if ch.isdigit())
        return int(digits) if digits else 0

    candidates = list(dict.fromkeys(eligible + semantic))
    candidates.sort(key=lambda path: (-fused.get(path, 0), position.get(path, len(eligible)), number(path), path))
    return tuple(candidates[:cap])


def unfiltered_hybrid(capture: Capture, cap: int) -> tuple[str, ...]:
    """Story 0275 D3: the hybrid order every lexical match would give (no cut-off).

    Mirrors DocumentBodyCollector: RRF of the lexical top FUSION_LEXICAL_DEPTH with the semantic
    ranking, then fused score, lexical rank, ADR number. Assumes the fair-share budget admits the
    first ``cap`` candidates (true for question-only requests since Story 0274); the semantic floor
    is not replayed.
    """
    lexical = list(capture.lexical)
    semantic = [path for path, _ in capture.semantic]
    fused: dict[str, float] = {}
    if semantic:
        lexical_rank = {path: i for i, path in reversed(list(enumerate(lexical[:FUSION_LEXICAL_DEPTH], 1)))}
        semantic_rank = {path: i for i, path in reversed(list(enumerate(semantic, 1)))}
        maximum = 2 / (FUSION_K + 1)
        for path in dict.fromkeys(lexical[:FUSION_LEXICAL_DEPTH] + semantic):
            raw = (1 / (FUSION_K + lexical_rank[path]) if path in lexical_rank else 0.0) \
                + (1 / (FUSION_K + semantic_rank[path]) if path in semantic_rank else 0.0)
            fused[path] = round(min(100.0, raw / maximum * 100))
    position = {path: i for i, path in enumerate(lexical)}

    def number(path: str) -> int:
        digits = "".join(ch for ch in path.rsplit("/", 1)[-1] if ch.isdigit())
        return int(digits) if digits else 0

    candidates = list(dict.fromkeys(lexical + semantic))
    candidates.sort(key=lambda path: (-fused.get(path, 0), position.get(path, len(lexical)), number(path), path))
    return tuple(candidates[:cap])


def score(question: GoldQuestion, ranked: tuple[str, ...]) -> dict[str, float]:
    hits = [path for path in ranked if path in question.expected]
    if question.question_class == "NEGATIVE":
        return {"falsePositive": 1.0 if ranked else 0.0, "returned": float(len(ranked))}
    first = next((index for index, path in enumerate(ranked, start=1) if path in question.expected), None)
    return {
        "recall": len(set(hits)) / len(question.expected),
        "mrr": 1.0 / first if first else 0.0,
        "noise": (len(ranked) - len(hits)) / len(ranked) if ranked else 0.0,
    }


def evaluate(gold: tuple[GoldQuestion, ...], captures: dict[str, Capture], cap: int) -> dict[str, Any]:
    per_question = []
    for question in gold:
        capture = captures[question.question]
        rankings = {condition: ranking(capture, condition, cap) for condition in CONDITIONS}
        lexical, semantic = set(rankings["LEXICAL"]), set(rankings["SEMANTIC"])
        per_question.append({
            "id": question.question_id,
            "class": question.question_class,
            "rankings": {condition: list(value) for condition, value in rankings.items()},
            "scores": {condition: score(question, value) for condition, value in rankings.items()},
            "semanticOnly": sorted(question.expected & (semantic - lexical)),
            "lexicalOnly": sorted(question.expected & (lexical - semantic)),
            "expectedDistances": [d for path, d in capture.semantic if path in question.expected],
            "unexpectedDistances": [d for path, d in capture.semantic if path not in question.expected],
            "latencyMs": capture.latency_ms,
            "warnings": list(capture.warnings),
            "admissions": dict(capture.admissions),  # Story 0273 D1
            "semanticFloorApplied": capture.semantic_floor_applied,  # Story 0273 D3
            "lexicalCutoffApplied": capture.lexical_cutoff_applied,  # Story 0275 D2
            "lexicalCount": len(capture.lexical),
            "lexicalEligibleCount": len(capture.lexical if capture.lexical_eligible is None
                                        else capture.lexical_eligible),
        })

    summary: dict[str, Any] = {}
    for question_class in CLASSES:
        rows = [row for row in per_question if row["class"] == question_class]
        summary[question_class] = {
            condition: {
                metric: round(mean(row["scores"][condition][metric] for row in rows), 6)
                for metric in rows[0]["scores"][condition]
            } if rows else {}
            for condition in CONDITIONS
        }
    expected_distances = [d for row in per_question for d in row["expectedDistances"]]
    unexpected_distances = [d for row in per_question for d in row["unexpectedDistances"]]
    latencies = [row["latencyMs"] for row in per_question if row["latencyMs"] is not None]
    return {
        "admissionCap": cap,
        "questions": per_question,
        "summary": summary,
        "distances": {
            "expected": summarize(expected_distances),
            "unexpected": summarize(unexpected_distances),
        },
        "latencyMs": summarize(latencies),
        "recommendation": recommend(summary),
    }


def summarize(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "min": None, "mean": None, "max": None}
    return {"count": len(values), "min": round(min(values), 6), "mean": round(mean(values), 6),
            "max": round(max(values), 6)}


def recommend(summary: dict[str, Any]) -> dict[str, Any]:
    """Story 0272 D4, fixed before the run. Points = differences of mean rates x 100."""
    paraphrase, keyword = summary["PARAPHRASE"], summary["KEYWORD"]
    if not paraphrase.get("LEXICAL") or not keyword.get("LEXICAL"):
        # Story 0273: a paraphrase-only (held-out) set has no keyword control; no D4 verdict.
        return {"verdict": None, "reason": "PARAPHRASE_AND_KEYWORD_CLASSES_REQUIRED"}
    gain = (paraphrase["HYBRID"]["recall"] - paraphrase["LEXICAL"]["recall"]) * 100
    noise_rise = (paraphrase["HYBRID"]["noise"] - paraphrase["LEXICAL"]["noise"]) * 100
    keyword_drop = (keyword["LEXICAL"]["recall"] - keyword["HYBRID"]["recall"]) * 100
    if gain >= KEEP_MIN_PARAPHRASE_GAIN and noise_rise <= MAX_NOISE_RISE and keyword_drop <= 0:
        verdict = "KEEP_HYBRID"
    elif gain < LEXICAL_SUFFICIENT_MAX_GAIN:
        verdict = "LEXICAL_SUFFICIENT"
    else:
        verdict = "TUNE_BOUNDS"
    return {
        "verdict": verdict,
        "paraphraseRecallGainPoints": round(gain, 3),
        "paraphraseNoiseRisePoints": round(noise_rise, 3),
        "keywordRecallDropPoints": round(keyword_drop, 3),
    }


def markdown(result: dict[str, Any]) -> str:
    lines = ["| Class | Condition | Recall@5 | MRR | Noise | False positives |", "|---|---|---|---|---|---|"]
    for question_class in CLASSES:
        for condition in CONDITIONS:
            values = result["summary"][question_class][condition]
            lines.append("| {} | {} | {} | {} | {} | {} |".format(
                question_class, condition,
                values.get("recall", "—"), values.get("mrr", "—"), values.get("noise", "—"),
                values.get("falsePositive", "—")))
    recommendation = result["recommendation"]
    if recommendation.get("verdict") is None:
        return "\n".join(lines + ["", "No D4 verdict: " + recommendation["reason"] + "."]) + "\n"
    lines += ["", f"**Recommendation: `{recommendation['verdict']}`** "
              f"(paraphrase recall gain {recommendation['paraphraseRecallGainPoints']} points, "
              f"noise rise {recommendation['paraphraseNoiseRisePoints']} points, "
              f"keyword recall drop {recommendation['keywordRecallDropPoints']} points)."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--captures", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--gold", type=Path, default=GOLD_PATH)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args(argv)
    gold, cap = load_gold(args.gold)
    result = evaluate(gold, match(gold, load_captures(args.captures), args.revision), cap)
    result["revision"] = args.revision
    if args.out:
        args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(markdown(result), encoding="utf-8")
    print(json.dumps(result["recommendation"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
