"""Story 0276 D5: offline "section delivered@5" from live capture protocol v2.

Evaluation-only (ADR-066). It reads the owner-validated section gold, ``story-0272-adr-capture/v2``
captures and the ADR files passed in ``--adr-dir`` (the checkout at the pinned revision; each
file's SHA-256 is recorded), and derives two variants from each single live run:

- EXCERPT: the ranges actually admitted (Story 0276 excerpt ranges, else the prefix of the share);
- PREFIX: the prefix of each admitted ADR's share, i.e. the admission without excerpts;
- R0 / D1 (Story 0277 D3): the Story 0276 and Story 0277 excerpt rules replayed from the traced
  chunk ranges; ``None`` for captures without chunk ranges;
- S4 (Story 0279 D2): best chunk first when chunk 0 is a hit but not the best one and not near-tied
  (distance gap above ``NEAR_TIE_DISTANCE``), else D1; replayed from the traced ranges and distances.

A section is delivered when its heading line and the first ``min(500, section length)`` characters
of its body are inside one admitted range. Pairs whose ADR is not admitted count as not delivered.
It never runs git, nor accesses a database, provider or production index.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CAPTURE_PROTOCOL = "story-0272-adr-capture/v2"
GOLD_PATH = Path(__file__).parent / "scenarios/story-0276-adr-section-gold-v1/manifest.json"
VARIANTS = ("EXCERPT", "PREFIX", "R0", "D1", "S4")
# Story 0279 D1 default (devlog.retrieval.adr-excerpt.near-tie-distance).
NEAR_TIE_DISTANCE = 0.007
# Mirrors AdrExcerptBuilder (Story 0276/0277).
SEPARATOR = "\n\n[… excerpt: lines omitted …]\n\n"
MAX_HEADER_CHARACTERS = 800
MIN_CHUNK_CHARACTERS = 200
EXCERPT_HEADING = re.compile(r"^ {0,3}#{1,3}[ \t]+(.*)$", re.MULTILINE)
STATUS = re.compile(r"^(?:\d+\.\s*)?Status\b", re.IGNORECASE)
BODY_CHARACTERS = 500
HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*$", re.MULTILINE)


@dataclass(frozen=True)
class SectionPair:
    question_id: str
    corpus: str
    question: str
    adr_path: str
    headings: tuple[str, ...]


@dataclass(frozen=True)
class SectionCapture:
    question: str
    revision: str
    admitted: tuple[str, ...]
    shares: dict[str, int]
    excerpts: dict[str, tuple[tuple[int, int], ...]]
    chunk_hits: dict[str, tuple[tuple[int, int, int], ...]] = None  # path -> (ordinal, start, end), best first
    chunk_distances: dict[str, dict[int, float]] = None  # path -> ordinal -> distance (Story 0279)


def load_section_gold(path: Path = GOLD_PATH) -> tuple[SectionPair, ...]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("status") != "OWNER_VALIDATED":
        raise ValueError("section gold is not owner-validated")
    pairs = []
    for question in raw["questions"]:
        for section in question["expectedSections"]:
            headings = tuple(section["acceptedHeadings"])
            if not headings:
                raise ValueError(f"{question['id']}: no accepted heading for {section['adrPath']}")
            pairs.append(SectionPair(str(question["id"]), str(question["sourceCorpus"]), str(question["question"]),
                                     str(section["adrPath"]), headings))
    return tuple(pairs)


def load_section_captures(directories: list[Path]) -> dict[str, SectionCapture]:
    captures: dict[str, SectionCapture] = {}
    for directory in directories:
        for file in sorted(directory.glob("*.json")):
            raw = json.loads(file.read_text(encoding="utf-8"))
            if raw.get("protocolVersion") != CAPTURE_PROTOCOL:
                continue
            trace = raw.get("adrDiscovery") or {}
            question = str(raw["question"])
            if question in captures:
                raise ValueError(f"duplicate capture for question: {question[:60]!r}")
            captures[question] = SectionCapture(
                question=question,
                revision=str(raw["revision"]),
                admitted=tuple(trace.get("admitted", [])),
                shares={str(path): int(limit) for path, limit in (trace.get("shares") or {}).items()},
                excerpts={str(path): tuple((int(r["start"]), int(r["end"])) for r in ranges)
                          for path, ranges in (trace.get("excerpts") or {}).items()},
                chunk_hits={str(hit["path"]): tuple((int(c["ordinal"]), int(c.get("start", -1)), int(c.get("end", -1)))
                                                    for c in hit.get("chunks") or [])
                            for hit in trace.get("semantic", [])},
                chunk_distances={str(hit["path"]): {int(c["ordinal"]): float(c["distance"])
                                                    for c in reversed(hit.get("chunks") or []) if "distance" in c}
                                 for hit in trace.get("semantic", [])},
            )
    return captures


def normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def section_span(text: str, heading: str) -> tuple[int, int]:
    """(start of the heading line, end of what must be delivered) for an exact heading."""
    headings = list(HEADING.finditer(text))
    for index, found in enumerate(headings):
        if found.group(2).strip() != heading:
            continue
        level = len(found.group(1))
        end = len(text)
        for following in headings[index + 1:]:
            if len(following.group(1)) <= level:
                end = following.start()
                break
        return found.start(), found.end() + min(BODY_CHARACTERS, end - found.end())
    raise KeyError(heading)


def header_end(text: str) -> int:
    headings = [(m.start(), bool(STATUS.match(m.group(1).strip()))) for m in EXCERPT_HEADING.finditer(text)]
    for index, (start, is_status) in enumerate(headings):
        if is_status:
            end = headings[index + 1][0] if index + 1 < len(headings) else len(text)
            return min(end, MAX_HEADER_CHARACTERS)
    return min(headings[1][0] if len(headings) > 1 else 0, MAX_HEADER_CHARACTERS)


def replay_excerpt(text: str, hits: tuple[tuple[int, int, int], ...], limit: int,
                   rule: str, distances: dict[int, float] | None = None,
                   near_tie: float = NEAR_TIE_DISTANCE) -> tuple[tuple[int, int], ...] | None:
    """Story 0277 D3 / Story 0279 D2: the excerpt ranges of rule R0 (Story 0276), D1 (Story 0277)
    or S4 (Story 0279); None = prefix."""
    hits = tuple(hit for hit in hits if hit[1] >= 0 and hit[2] > hit[1])
    if len(text) <= limit or not hits:
        return None
    header = header_end(text)
    if rule == "S4":
        if best_chunk_first(hits, distances or {}, near_tie):
            return best_first_ranges(hits, header, limit)
        rule = "D1"
    if rule == "R0":
        if hits[0][0] == 0:
            return None
        prefix_hit, head = False, header
        matched = [(o, max(s, head), e) for o, s, e in hits if o > 0]
    else:
        prefix_hit = any(o == 0 for o, _, _ in hits)
        head = 0 if prefix_hit else header
        matched = [(0, 0, e) if o == 0 else (o, max(s, head), e) for o, s, e in hits]
    seen: set[int] = set()
    matched = [m for m in matched if m[2] > m[1] and not (m[0] in seen or seen.add(m[0]))]
    if not any(o != 0 for o, _, _ in matched):
        return None
    document_order = sorted(matched, key=lambda m: m[1])
    remaining, allocation = limit - head, {}
    for ordinal, start, end in (document_order if prefix_hit else matched):
        cost = len(SEPARATOR) if allocation else (len(SEPARATOR) if start > head else 0) + len(SEPARATOR)
        available = remaining - cost
        if available < MIN_CHUNK_CHARACTERS:
            break
        allocation[ordinal] = min(end - start, available)
        remaining -= allocation[ordinal] + cost
    if not any(o != 0 for o in allocation):
        return None
    ranges = [(0, head)] if head > 0 else []
    ranges += [(start, start + allocation[o]) for o, start, _ in document_order if o in allocation]
    return tuple(ranges)


def best_chunk_first(hits: tuple[tuple[int, int, int], ...], distances: dict[int, float], near_tie: float) -> bool:
    """Story 0279 D1: chunk 0 is a hit, the best hit is another chunk, and the gap exceeds near_tie."""
    if near_tie < 0 or not hits or hits[0][0] == 0 or not any(o == 0 for o, _, _ in hits):
        return False
    best, prefix = distances.get(hits[0][0]), distances.get(0)
    return best is not None and prefix is not None and prefix - best > near_tie


def best_first_ranges(hits: tuple[tuple[int, int, int], ...], head: int,
                      limit: int) -> tuple[tuple[int, int], ...] | None:
    """Mirror of AdrExcerptBuilder.bestFirstExcerpt: header, other chunks best first, remainder
    extends the opening range toward the end of chunk 0; document-order ranges."""
    prefix_end, others, seen = 0, [], set()
    for ordinal, start, end in hits:
        if ordinal in seen:
            continue
        seen.add(ordinal)
        if ordinal == 0:
            prefix_end = end
            continue
        start = max(start, head)
        if start < end:
            others.append((ordinal, start, end))
    if not others:
        return None
    remaining, allocation = limit - head, {}
    for ordinal, start, end in others:
        cost = len(SEPARATOR) if allocation else (len(SEPARATOR) if start > head else 0) + len(SEPARATOR)
        available = remaining - cost
        if available < MIN_CHUNK_CHARACTERS:
            break
        allocation[ordinal] = min(end - start, available)
        remaining -= allocation[ordinal] + cost
    if not allocation:
        return None
    document_order = sorted((r for r in others if r[0] in allocation), key=lambda r: r[1])
    open_end = max(head, min(prefix_end, head + max(0, remaining)))
    open_end = min(open_end, document_order[0][1])
    ranges = [(0, open_end)] if open_end > 0 else []
    ranges += [(start, start + allocation[o]) for o, start, _ in document_order]
    return tuple(ranges)


def admitted_ranges(capture: SectionCapture, path: str, length: int, variant: str,
                    text: str = "") -> tuple[tuple[int, int], ...] | None:
    if path not in capture.admitted:
        return ()
    if path not in capture.shares:
        raise ValueError(f"capture has no share for admitted {path}: not a Story 0276 capture")
    prefix = ((0, min(length, capture.shares[path])),)
    if variant == "PREFIX":
        return prefix
    if variant in ("R0", "D1", "S4"):
        if length <= capture.shares[path]:
            return prefix  # admitted whole: no excerpt under any rule
        hits = (capture.chunk_hits or {}).get(path, ())
        if hits and not any(start >= 0 for _, start, _ in hits):
            return None  # truncated with hits but no traced ranges: captured before Story 0277
        distances = (capture.chunk_distances or {}).get(path, {})
        return replay_excerpt(text, hits, capture.shares[path], variant, distances) or prefix
    return capture.excerpts.get(path, prefix)


def delivered(text: str, headings: tuple[str, ...], ranges: tuple[tuple[int, int], ...]) -> bool:
    for heading in headings:
        start, need = section_span(text, heading)
        if any(begin <= start and need <= end for begin, end in ranges):
            return True
    return False


def evaluate(pairs: tuple[SectionPair, ...], captures: dict[str, SectionCapture], adr_dir: Path) -> dict[str, Any]:
    texts: dict[str, str] = {}
    digests: dict[str, str] = {}
    corpora: dict[str, dict[str, Any]] = {}
    for pair in pairs:
        corpus = corpora.setdefault(pair.corpus, {"pairs": 0, "admitted": 0, "missingCaptures": [],
                                                   **{variant: 0 for variant in VARIANTS},
                                                   "unreplayable": set(), "replayMismatches": [], "replayMismatchesS4": [],
                                                   "details": []})
        capture = captures.get(pair.question)
        if capture is None:
            if pair.question_id not in corpus["missingCaptures"]:
                corpus["missingCaptures"].append(pair.question_id)
            continue
        if pair.adr_path not in texts:
            raw = (adr_dir / Path(pair.adr_path).name).read_bytes()
            digests[pair.adr_path] = hashlib.sha256(raw).hexdigest()
            texts[pair.adr_path] = normalize(raw.decode("utf-8"))
        text = texts[pair.adr_path]
        corpus["pairs"] += 1
        corpus["admitted"] += int(pair.adr_path in capture.admitted)
        row = {"id": pair.question_id, "adr": pair.adr_path}
        for variant in VARIANTS:
            ranges = admitted_ranges(capture, pair.adr_path, len(text), variant, text)
            if ranges is None:
                corpus["unreplayable"].add(variant)
                row[variant] = None
                continue
            ok = delivered(text, pair.headings, ranges)
            corpus[variant] += int(ok)
            row[variant] = ok
            if variant in ("D1", "S4") and pair.adr_path in capture.admitted and ranges != admitted_ranges(
                    capture, pair.adr_path, len(text), "EXCERPT"):
                corpus["replayMismatches" if variant == "D1" else "replayMismatchesS4"].append(
                    f"{pair.question_id}:{pair.adr_path}")
        corpus["details"].append(row)
    summary = {}
    for name, corpus in corpora.items():
        pairs_count = corpus["pairs"]
        summary[name] = {
            "pairs": pairs_count,
            "admitted": corpus["admitted"],
            "missingCaptures": corpus["missingCaptures"],
            **{f"sectionDelivered{variant.title()}": (round(corpus[variant] / pairs_count, 3)
                                                       if pairs_count and variant not in corpus["unreplayable"] else None)
               for variant in VARIANTS},
            "replayMismatches": corpus["replayMismatches"] if "D1" not in corpus["unreplayable"] else None,
            "replayMismatchesS4": corpus["replayMismatchesS4"] if "S4" not in corpus["unreplayable"] else None,
            "details": corpus["details"],
        }
    return {"summary": summary, "adrSha256": dict(sorted(digests.items()))}


def markdown(result: dict[str, Any]) -> str:
    lines = ["| Corpus | Pairs | ADR admitted | Excerpt (live) | Prefix | R0 replay | D1 replay | S4 replay |",
             "|---|---|---|---|---|---|---|---|"]
    for name, values in result["summary"].items():
        lines.append(f"| {name} | {values['pairs']} | {values['admitted']} | {values['sectionDeliveredExcerpt']} | "
                     f"{values['sectionDeliveredPrefix']} | {values['sectionDeliveredR0']} | {values['sectionDeliveredD1']} | "
                     f"{values['sectionDeliveredS4']} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--captures", type=Path, action="append", required=True)
    parser.add_argument("--adr-dir", type=Path, required=True)
    parser.add_argument("--gold", type=Path, default=GOLD_PATH)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args(argv)
    result = evaluate(load_section_gold(args.gold), load_section_captures(args.captures), args.adr_dir)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(markdown(result), encoding="utf-8")
    print(json.dumps({name: {k: v for k, v in values.items() if k != "details"}
                      for name, values in result["summary"].items()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
