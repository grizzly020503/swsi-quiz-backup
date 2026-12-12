#!/usr/bin/env python3
"""Shared shape rule for the published question bank.

ROC 104–115 (24 sessions x 200 questions = 4,800) is the immutable historical
baseline. Newer complete sessions (116-1, 116-2, ...) are added automatically by
scripts/build_question_shards.py, so checks must not require exactly 4,800.

The rule below is not looser than the old exact check for the baseline itself:
every baseline session must still be present, every session must still hold
exactly 200 questions, and the manifest totals must agree with each other.
"""

from __future__ import annotations

BASELINE_YEARS = range(104, 116)
BASELINE_ROUNDS = ("第一次", "第二次")
BASELINE_SESSIONS = frozenset(
    (str(y), r) for y in BASELINE_YEARS for r in BASELINE_ROUNDS
)
BASELINE_SHARDS = len(BASELINE_SESSIONS)  # 24
BASELINE_QUESTIONS = BASELINE_SHARDS * 200  # 4800
SESSION_SIZE = 200


def manifest_total(manifest: dict) -> int:
    """Validate a question-shards manifest and return its question total.

    Raises ValueError when the manifest is not a complete, self-consistent
    bank that contains the whole 104–115 baseline.
    """
    shards = manifest.get("shards")
    if not isinstance(shards, list):
        raise ValueError("manifest shards missing")
    count = int(manifest.get("shard_count", -1))
    total = int(manifest.get("total_questions", -1))
    if count != len(shards):
        raise ValueError(f"shard_count {count} != listed shards {len(shards)}")
    if int(manifest.get("baseline_shard_count", BASELINE_SHARDS)) != BASELINE_SHARDS:
        raise ValueError("historical baseline shard count changed")
    sessions = set()
    for row in shards:
        key = (str(row.get("year")), str(row.get("round")))
        if key in sessions:
            raise ValueError(f"duplicate session {key}")
        sessions.add(key)
        if int(row.get("question_count", -1)) != SESSION_SIZE:
            raise ValueError(f"incomplete session {key}: {row.get('question_count')}")
    missing = BASELINE_SESSIONS - sessions
    if missing:
        raise ValueError(f"historical baseline sessions missing: {sorted(missing)}")
    if total != count * SESSION_SIZE:
        raise ValueError(f"total_questions {total} != {count} sessions x {SESSION_SIZE}")
    if total < BASELINE_QUESTIONS:
        raise ValueError(f"total_questions {total} below baseline {BASELINE_QUESTIONS}")
    return total


def question_count_ok(value: object, expected_total: int | None = None) -> bool:
    """True when a reported question count covers the baseline and, if known,
    matches the published total exactly."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return False
    if n < BASELINE_QUESTIONS or n % SESSION_SIZE:
        return False
    return expected_total is None or n == expected_total


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    path = Path(sys.argv[1] if len(sys.argv) > 1 else "cdn/question-shards/manifest.json")
    total = manifest_total(json.loads(path.read_text(encoding="utf-8")))
    print(f"QUESTION BANK SHAPE OK: {total} questions")
