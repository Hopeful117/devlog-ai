"""Story 0314: applies the thresholds validated on 2026-12-26 to a measurement, without any judgment."""

from __future__ import annotations

from typing import Any

STORY_CORPUS = "story-0311-story-lexical-v1"
INFORMATION_CORPUS = "story-0314-paraphrase-information-v1"
SAME_AS_0311 = ("deliveredStories", "deliveredAdrs", "storyMetadata", "eligibleCount", "admissions",
                "expectedRanks", "otherFilesWithText", "usedTokens")

# Two published rows were taken while production's 500 ms Java parsing limit was exceeded for one file.
# Slowing that file down reproduces the published values exactly; these are the values without it.
# The delivered documents are the same. Everything else is compared strictly.
CORRECTED_0311 = {
    ("story-0275-adr-retrieval-heldout-v2", "V05", 0): {"otherFilesWithText": 0, "usedTokens": 3609},
    ("story-0277-adr-excerpt-heldout-v3", "T06", 0): {"usedTokens": 4015},
}


def differences_with_0311(measured: list[dict], published: dict) -> list[str]:
    """Rows of the words-only replay that differ from the published results of Story 0311."""
    rows = {(row["corpusId"], row["id"], row["maxDiscovered"]): row for row in measured}
    different = []
    for expected in (row for run in published["runs"] for row in run["results"]):
        key = (expected["corpusId"], expected["id"], expected["maxDiscovered"])
        expected = expected | CORRECTED_0311.get(key, {})
        actual = rows.get(key)
        fields = ["missing"] if actual is None else [
            field for field in SAME_AS_0311 if actual.get(field) != expected.get(field)]
        if fields:
            different.append(f"{'/'.join(map(str, key))}: {', '.join(fields)}")
    return different


def found(row: dict, question: dict) -> bool:
    return any(path in row["deliveredStories"] for path in question["expectedStoryPaths"])


def verdict(measurement: dict, questions: dict[tuple[str, str], dict], published_0311: dict,
            calls: int, ceiling: int) -> dict[str, Any]:
    rows = {(name, row["corpusId"], row["id"]): row
            for name, condition in measurement["results"].items()
            for row in condition if name != "WORDS_0311" and row["maxDiscovered"] in (0, 1)}
    stories = {identifier: question for (corpus, identifier), question in questions.items()
               if corpus == STORY_CORPUS}

    def delivered(condition: str, category: str, split: str) -> list[str]:
        return [identifier for identifier, question in stories.items()
                if question["class"] == category and question["split"] == split
                and found(rows[condition, STORY_CORPUS, identifier], question)]

    def total(category: str, split: str) -> int:
        return sum(question["class"] == category and question["split"] == split for question in stories.values())

    checks: list[dict[str, Any]] = []

    def check(name: str, words: Any, semantics: Any, required: str, passed: bool) -> None:
        checks.append({"measure": name, "words": words, "wordsAndSemantics": semantics,
                       "required": required, "passed": passed})

    close = {condition: set(delivered(condition, "CLOSE_VOCABULARY", "MAIN")
                            + delivered(condition, "CLOSE_VOCABULARY", "HELD_OUT"))
             for condition in ("WORDS", "WORDS_AND_SEMANTICS")}
    lost = sorted(close["WORDS"] - close["WORDS_AND_SEMANTICS"])
    check("Close vocabulary, main and held-out", len(close["WORDS"]), len(close["WORDS_AND_SEMANTICS"]),
          "at most 1 question lost", len(lost) <= 1)
    for split, minimum in (("MAIN", 3), ("HELD_OUT", 1)):
        counts = [len(delivered(condition, "PARAPHRASE", split)) for condition in ("WORDS", "WORDS_AND_SEMANTICS")]
        check(f"Paraphrase, {split}", *counts, f"at least {minimum}/{total('PARAPHRASE', split)}",
              counts[1] >= minimum)

    both = [identifier for identifier, question in stories.items() if question["expectedStoryPaths"]
            and all(found(rows[condition, STORY_CORPUS, identifier], question)
                    for condition in ("WORDS", "WORDS_AND_SEMANTICS"))]
    passages = [sum(rows[condition, STORY_CORPUS, identifier]["passageDelivered"] for identifier in both)
                for condition in ("WORDS", "WORDS_AND_SEMANTICS")]
    check(f"Expected passage, {len(both)} questions where both deliver the Story", *passages,
          "not lower", passages[1] >= passages[0])

    for split in ("MAIN", "HELD_OUT"):
        noise = [sum(bool(rows[condition, STORY_CORPUS, identifier]["deliveredStories"])
                     for identifier, question in stories.items()
                     if question["class"] == "NO_EVIDENCE" and question["split"] == split)
                 for condition in ("WORDS", "WORDS_AND_SEMANTICS")]
        # Fixed to the validated table (1/3 and 1/1), and never above what words alone give today.
        check(f"Story without relevant evidence, {split}", *noise, "not higher, 1 at most",
              noise[1] <= min(1, noise[0]))

    adr_questions = [(key, question["expectedAdrPaths"]) for key, question in questions.items()
                     if key[0] not in (STORY_CORPUS, INFORMATION_CORPUS) and question["expectedAdrPaths"]]

    def adr_found(condition: str, key: tuple[str, str], expected: list[str]) -> bool:
        return any(path in rows[(condition, *key)]["deliveredAdrs"] for path in expected)

    without = {key for key, expected in adr_questions if adr_found("OFF", key, expected)}
    with_stories = {key for key, expected in adr_questions if adr_found("WORDS_AND_SEMANTICS", key, expected)}
    lost_adrs = sorted("/".join(key) for key in without - with_stories)
    check(f"Expected ADR, {len(adr_questions)} questions (left: Story search off)", len(without), len(with_stories),
          "at most 1 question lost", len(lost_adrs) <= 1)

    every = [row for name, condition in measurement["results"].items() for row in condition]
    failures = sorted({f"{row['corpusId']}/{row['id']}" for row in every
                       if not row["withinLimits"] or not row["provenanceVerified"]})
    check("Limits and provenance", None, len(every) - len(failures), "100 %", not failures)
    omissions = sorted({omission for name in ("OFF", "WORDS", "WORDS_AND_SEMANTICS")
                        for row in measurement["results"][name] for omission in row["omissions"]})
    check("Semantic search available for every question", None, len(omissions), "no omission", not omissions)
    vectors = max(row["questionVectors"] for row in every)
    check("Provider calls per question", None, vectors, "1 at most", vectors <= 1)
    latency = measurement["latency"]["addedOverNoStorySearch"]["p95Ms"]
    check("Added latency, p95", None, round(latency, 1), "150 ms at most", latency <= 150)
    check("Provider calls of the whole measurement", None, calls, f"{ceiling} at most", calls <= ceiling)

    different = differences_with_0311(measurement["results"]["WORDS_0311"], published_0311)
    return {
        "sameAsStory0311": not different,
        "differencesWithStory0311": different,
        "allThresholdsMet": not different and all(item["passed"] for item in checks),
        "checks": checks,
        "lostCloseVocabulary": lost,
        "lostAdrQuestions": lost_adrs,
        "information": information(measurement, questions),
    }


def information(measurement: dict, questions: dict[tuple[str, str], dict]) -> dict[str, dict[str, str]]:
    """Counts without a threshold: every category, the 12 added questions, and two Stories per question."""
    table: dict[str, dict[str, str]] = {}
    for (corpus, identifier), question in questions.items():
        if corpus not in (STORY_CORPUS, INFORMATION_CORPUS) or not question["expectedStoryPaths"]:
            continue
        added = "added " if corpus == INFORMATION_CORPUS else ""
        cell = table.setdefault(f"{added}{question['class']} {question['split']}", {})
        for name in ("WORDS", "WORDS_AND_SEMANTICS"):
            for row in measurement["results"][name]:
                if (row["corpusId"], row["id"]) == (corpus, identifier):
                    column = f"{name} max {row['maxDiscovered']}"
                    hits, passages, size = map(int, cell.get(column, "0/0/0").split("/"))
                    cell[column] = (f"{hits + found(row, question)}/"
                                    f"{passages + bool(row.get('passageDelivered'))}/{size + 1}")
    return {"format": {"cell": "Stories found/passages delivered/questions"}, **table}


def markdown(result: dict[str, Any]) -> str:
    lines = ["| Measure | Words only | Words and semantics | Required | Met |", "|---|---|---|---|---|"]
    lines += [f"| {item['measure']} | {'—' if item['words'] is None else item['words']} "
              f"| {item['wordsAndSemantics']} | {item['required']} | {'yes' if item['passed'] else '**no**'} |"
              for item in result["checks"]]
    lines.append(f"| Words only identical to Story 0311 | — | {len(result['differencesWithStory0311'])} differences "
                 f"| identical | {'yes' if result['sameAsStory0311'] else '**no**'} |")
    return "\n".join(lines) + "\n"
