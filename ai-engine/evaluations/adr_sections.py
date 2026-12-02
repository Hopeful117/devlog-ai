"""Story 0276 D5: offline "section delivered@5" from live capture protocol v2.

Evaluation-only (ADR-066). It reads the owner-validated section gold, ``story-0272-adr-capture/v2``
captures and the ADR files passed in ``--adr-dir`` (the checkout at the pinned revision; each
file's SHA-256 is recorded), and derives two variants from each single live run:

- EXCERPT: the ranges actually admitted (Story 0276 excerpt ranges, else the prefix of the share);
- PREFIX: the prefix of each admitted ADR's share, i.e. the admission without excerpts.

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
VARIANTS = ("EXCERPT", "PREFIX")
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


def admitted_ranges(capture: SectionCapture, path: str, length: int, variant: str) -> tuple[tuple[int, int], ...]:
    if path not in capture.admitted:
        return ()
    if path not in capture.shares:
        raise ValueError(f"capture has no share for admitted {path}: not a Story 0276 capture")
    prefix = ((0, min(length, capture.shares[path])),)
    if variant == "PREFIX":
        return prefix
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
            ok = delivered(text, pair.headings, admitted_ranges(capture, pair.adr_path, len(text), variant))
            corpus[variant] += int(ok)
            row[variant] = ok
        corpus["details"].append(row)
    summary = {}
    for name, corpus in corpora.items():
        pairs_count = corpus["pairs"]
        summary[name] = {
            "pairs": pairs_count,
            "admitted": corpus["admitted"],
            "missingCaptures": corpus["missingCaptures"],
            **{f"sectionDelivered{variant.title()}": round(corpus[variant] / pairs_count, 3) if pairs_count else None
               for variant in VARIANTS},
            "details": corpus["details"],
        }
    return {"summary": summary, "adrSha256": dict(sorted(digests.items()))}


def markdown(result: dict[str, Any]) -> str:
    lines = ["| Corpus | Pairs | ADR admitted | Section delivered@5 (excerpt) | Section delivered@5 (prefix) |",
             "|---|---|---|---|---|"]
    for name, values in result["summary"].items():
        lines.append(f"| {name} | {values['pairs']} | {values['admitted']} | "
                     f"{values['sectionDeliveredExcerpt']} | {values['sectionDeliveredPrefix']} |")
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
