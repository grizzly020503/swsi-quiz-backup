#!/usr/bin/env python3
"""Rehearse the arrival of a new exam session (e.g. 116-1) on a scratch copy.

ROC 104–115 is the 4,800-question baseline. When MOEX publishes the next exam,
the scheduled sync + scripts/build_question_shards.py add a 25th complete
200-question shard automatically. This rehearsal proves the published bank,
monitoring snapshots and offline checks keep working at 5,000 questions,
without touching Supabase, production or this checkout.

Usage:
  git worktree add --detach /tmp/swsi-rehearsal HEAD
  python scripts/future_session_rehearsal.py --target /tmp/swsi-rehearsal

The synthetic session clones 115-1 rows with new IDs, year 116 and pending
analysis, exactly like a freshly synced exam before AI enrichment. It is test
data only and must never be published.
"""

from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SESSION = ("115", "第一次")
NEW_YEAR = "116"
NEW_EXAM_CODE = "116030"
ENRICHMENT_FIELDS = (
    "exp_why", "exp_others", "exp_trap", "exp_raw", "mnemonic", "extension",
    "mistake", "major", "topic", "keywords", "legal_status", "legal_checked_at",
    "legal_note", "legal_source_url",
)

# Offline checks that read the published bank or its snapshots. Each must pass
# at 5,000 questions exactly as it does at 4,800.
CHECKS = (
    ["python", "scripts/question_bank_shape.py"],
    ["python", "scripts/disaster_recovery_repo_inventory.py"],
    ["python", "scripts/public_monitoring_v2_smoke.py"],
    ["python", "scripts/official_option_scenario_guard_selftest.py"],
    ["python", "scripts/official_live_snapshot_parity_selftest.py"],
    ["python", "scripts/historical_source_url_repair_plan_selftest.py"],
    ["python", "scripts/law_question_links_priority10_smoke.py"],
    ["python", "scripts/current_affairs_degraded_guard.py", "--selftest"],
    ["python", "scripts/current_affairs_live_snapshot_parity.py", "--selftest"],
    ["python", "scripts/official_option_scenario_guard.py",
     "--out", "{tmp}/option-scenario.json", "--fail-on-blocked"],
    ["node", "scripts/manifest_fallback_smoke.js"],
)


def add_synthetic_session(target: Path) -> int:
    sys.path.insert(0, str(target / "scripts"))
    import build_question_shards as builder  # noqa: E402  (target's own copy)

    shard_dir = target / "cdn/question-shards"
    manifest = json.loads((shard_dir / "manifest.json").read_text(encoding="utf-8"))
    rows: list[dict] = []
    for meta in manifest["shards"]:
        rows += json.loads((shard_dir / meta["file"]).read_text(encoding="utf-8"))["questions"]
    if any(str(r.get("year")) == NEW_YEAR for r in rows):
        raise SystemExit(f"{NEW_YEAR} already present; rehearsal target is not a clean baseline")

    year, round_name = SOURCE_SESSION
    new_rows = []
    for row in rows:
        if row["year"] != year or row["round"] != round_name:
            continue
        clone = copy.deepcopy(row)
        clone["id"] = row["id"].replace(f"{year}-1", f"{NEW_YEAR}-1")
        clone["year"] = NEW_YEAR
        clone["source_exam_code"] = NEW_EXAM_CODE
        clone["source_url"] = str(row["source_url"]).replace(f"code={row['source_exam_code']}",
                                                             f"code={NEW_EXAM_CODE}")
        for field in ENRICHMENT_FIELDS:
            clone[field] = None
        clone["analysis_status"] = "pending"
        new_rows.append(clone)
    if len(new_rows) != 200:
        raise SystemExit(f"source session {SOURCE_SESSION} has {len(new_rows)} rows, expected 200")

    all_rows = rows + new_rows
    grouped = builder.validate(all_rows)
    built = builder.build(all_rows, grouped, shard_dir)
    total = int(built["total_questions"])

    # Mirror what health_check.py / the signals builder publish for a bigger bank.
    for prefix in ("auto", "cdn/auto"):
        health = target / prefix / "health.json"
        data = json.loads(health.read_text(encoding="utf-8"))
        data["expected_total_questions"] = total
        health.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        signals = target / prefix / "current_affairs_signals.json"
        data = json.loads(signals.read_text(encoding="utf-8"))
        data["questions_loaded"] = total
        signals.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return total


def run_checks(target: Path, tmp: Path) -> list[tuple[str, int, str]]:
    results = []
    for cmd in CHECKS:
        argv = [part.replace("{tmp}", str(tmp)) for part in cmd]
        proc = subprocess.run(argv, cwd=target, capture_output=True, text=True, timeout=600)
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-1:] or [""]
        results.append((" ".join(cmd[1:]), proc.returncode, tail[0][:200]))
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--target", required=True, help="scratch worktree to modify (never this checkout)")
    ap.add_argument("--no-checks", action="store_true", help="only add the synthetic session")
    args = ap.parse_args()

    target = Path(args.target).resolve()
    if target == ROOT:
        raise SystemExit("refusing to modify the working checkout; pass a scratch worktree")
    if not (target / "cdn/question-shards/manifest.json").exists():
        raise SystemExit(f"{target} is not a SWSI checkout")

    total = add_synthetic_session(target)
    print(f"synthetic {NEW_YEAR}-1 added: bank now {total} questions")
    if args.no_checks:
        return 0
    failed = 0
    # Reports go outside the checkout: audit scripts refuse in-repo output.
    with tempfile.TemporaryDirectory(prefix="swsi-rehearsal-") as tmpdir:
        results = run_checks(target, Path(tmpdir))
    for name, code, tail in results:
        print(f"{'PASS' if code == 0 else 'FAIL'}  {name}  ::  {tail}")
        failed += code != 0
    print(f"FUTURE SESSION REHEARSAL {'OK' if not failed else 'FAILED'}: "
          f"{len(CHECKS) - failed}/{len(CHECKS)} checks pass at {total} questions")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
