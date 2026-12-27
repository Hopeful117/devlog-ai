"""Story 0315: applies the thresholds validated on 2026-12-27 to a measurement, without any judgment."""

from __future__ import annotations

from typing import Any

CONDITIONS = ("GAP_WORDS", "GAP_OFF", "GAP_ON")
WITHOUT_ANSWER = ("NO_EVIDENCE_NEAR", "NO_EVIDENCE_FAR")


def verdict(measurement: dict, questions: dict[tuple[str, str], dict], calls: int, ceiling: int) -> dict[str, Any]:
    rows = {(name, row["corpusId"], row["id"]): row
            for name, condition in measurement["results"].items() for row in condition}
    answered = [key for key, question in questions.items() if question["expectedStoryPaths"]]
    unanswered = [key for key, question in questions.items() if question["class"] in WITHOUT_ANSWER]
    if len(answered) + len(unanswered) != len(questions):
        raise ValueError("Every question expects a Story or belongs to a group without an answer")

    def delivered(condition: str, key: tuple[str, str]) -> list[str]:
        return rows[(condition, *key)]["deliveredStories"]

    def found(condition: str, key: tuple[str, str]) -> bool:
        return any(path in delivered(condition, key) for path in questions[key]["expectedStoryPaths"])

    def identifiers(keys: list[tuple[str, str]]) -> list[str]:
        return [identifier for _, identifier in keys]

    noise = {name: [key for key in unanswered if delivered(name, key)] for name in CONDITIONS}
    right = {name: [key for key in answered if found(name, key)] for name in CONDITIONS}
    wrong = {name: [key for key in answered if delivered(name, key) and not found(name, key)] for name in CONDITIONS}
    checks: list[dict[str, Any]] = []

    def check(name: str, counts: dict[str, list] | None, value: Any, required: str, passed: bool) -> None:
        checks.append({"measure": name, "words": len(counts["GAP_WORDS"]) if counts else None,
                       "ruleOff": len(counts["GAP_OFF"]) if counts else None,
                       "ruleOn": len(counts["GAP_ON"]) if counts else value, "required": required, "passed": passed})

    check(f"Story delivered without an answer, {len(unanswered)} questions", noise, None,
          "at most 4, and not more than words only", len(noise["GAP_ON"]) <= min(4, len(noise["GAP_WORDS"])))
    check(f"Expected Story found, {len(answered)} questions", right, None,
          "at least 10, and at most 4 fewer than without the rule",
          len(right["GAP_ON"]) >= max(10, len(right["GAP_OFF"]) - 4))
    check(f"Wrong Story, {len(answered)} questions with an answer", wrong, None,
          "not more than without the rule", len(wrong["GAP_ON"]) <= len(wrong["GAP_OFF"]))

    every = [row for condition in measurement["results"].values() for row in condition]
    vectors = max(row["questionVectors"] for row in every)
    check("Provider calls per question", None, vectors, "at most 1", vectors <= 1)
    latency = measurement["latency"]["addedOverNoStorySearch"]["p95Ms"]
    check("Added latency, p95", None, round(latency, 1), "at most 150 ms", latency <= 150)
    failures = [row for row in every if not row["withinLimits"] or not row["provenanceVerified"]]
    check("Limits and provenance", None, f"{len(every) - len(failures)}/{len(every)}", "100 %", not failures)
    omissions = [row for row in every if row["omissions"]]
    check("Semantic search available for every question", None, len(omissions), "no omission", not omissions)
    silent = [row for row in measurement["results"]["GAP_ON"] if row.get("withheld") != row.get("warned")]
    check("Agent told each time a Story is withheld", None, len(silent), "no difference", not silent)
    check("Provider calls of the whole measurement", None, calls, f"at most {ceiling}", calls <= ceiling)

    groups: dict[str, dict[str, str]] = {}
    for category in dict.fromkeys(question["class"] for question in questions.values()):
        keys = [key for key, question in questions.items() if question["class"] == category]
        groups[category] = {name: "/".join(str(len([key for key in keys if key in group[name]]))
                                           for group in (right, wrong, noise)) + f"/{len(keys)}" for name in CONDITIONS}
    return {
        "allThresholdsMet": all(item["passed"] for item in checks),
        "minDistanceGap": measurement["minDistanceGap"],
        "checks": checks,
        "deliveredWithoutAnswer": {name: identifiers(keys) for name, keys in noise.items()},
        "lostByTheRule": identifiers([key for key in right["GAP_OFF"] if key not in right["GAP_ON"]]),
        "wrongRemovedByTheRule": identifiers([key for key in wrong["GAP_OFF"] if key not in wrong["GAP_ON"]]),
        "groups": {"format": "found/wrong/delivered without an answer/questions", **groups},
    }


def markdown(result: dict[str, Any]) -> str:
    lines = ["| Measure | Words only | Semantics, no rule | Semantics with the rule | Required | Met |",
             "|---|---|---|---|---|---|"]
    lines += ["| " + " | ".join([item["measure"], *("—" if item[name] is None else str(item[name])
                                                    for name in ("words", "ruleOff", "ruleOn")),
                                 item["required"], "yes" if item["passed"] else "**no**"]) + " |"
              for item in result["checks"]]
    return "\n".join(lines) + "\n"
