#!/usr/bin/env python3
"""Read-only public availability sentinel for SWSI.

No secrets, browser automation, model calls, database writes, or user data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

PRIMARY = "https://wandering-wave-4418.c022050333.workers.dev"
BACKUP = "https://swsi-quiznetlify.netlify.app"
FEEDBACK = "https://yumjtrdctaxyczpspuyo.supabase.co/functions/v1/swsi-feedback"
UA = "SWSI-Uptime-Sentinel/1.0"
TIMEOUT = 12


def request(url: str, method: str = "GET", headers: dict[str, str] | None = None):
    merged = {"User-Agent": UA, "Cache-Control": "no-cache"}
    if headers:
        merged.update(headers)
    req = urllib.request.Request(url, method=method, headers=merged)
    try:
        return urllib.request.urlopen(req, timeout=TIMEOUT)
    except urllib.error.HTTPError as exc:
        return exc


def require_status(label: str, url: str, expected: int = 200, *, method: str = "GET", headers=None):
    with request(url, method=method, headers=headers) as res:
        status = int(res.status)
        if status != expected:
            raise AssertionError(f"{label}: expected HTTP {expected}, got {status}")
        return res.read(), res.headers



def checked_question_manifest(value: object) -> tuple[int, int]:
    """Current approved shape is 200 MCQs/session; historical 24 must remain.

    Do not reject ROC 116+ just because the confirmed corpus grows beyond 4800.
    This is a metadata check; publish QA independently hashes every shard.
    """
    if not isinstance(value, dict):
        raise AssertionError("Question manifest: JSON object required")
    shards = value.get("shards")
    if not isinstance(shards, list) or len(shards) < 24:
        raise AssertionError("Question manifest: historical shards missing")
    if value.get("schema_version") != 1 or value.get("shard_count") != len(shards):
        raise AssertionError("Question manifest: schema/shard_count mismatch")
    if value.get("baseline_shard_count") != 24:
        raise AssertionError("Question manifest: historical baseline count changed")
    seen = set()
    count = 0
    for shard in shards:
        if not isinstance(shard, dict):
            raise AssertionError("Question manifest: shard record invalid")
        name = shard.get("file")
        if not isinstance(name, str) or not re.fullmatch(r"\d{3}-[12]\.json", name) or name in seen:
            raise AssertionError("Question manifest: duplicate/invalid shard filename")
        seen.add(name)
        if shard.get("question_count") != 200:
            raise AssertionError(f"Question manifest: incomplete approved session {name}")
        count += 200
    baseline = {f"{y}-{n}.json" for y in range(104, 116) for n in (1, 2)}
    if not baseline.issubset(seen):
        raise AssertionError("Question manifest: missing historical session")
    if value.get("total_questions") != count or count < 4800:
        raise AssertionError("Question manifest: total_questions/record count mismatch")
    return count, len(shards)


def expected_netlify_release_marker() -> str:
    source = Path(__file__).resolve().parents[1] / "index.html"
    html = source.read_text(encoding="utf-8")
    match = re.search(
        r'<meta\s+name=["\']swsi-netlify-release["\']\s+content=["\']([^"\']+)["\']',
        html,
        flags=re.IGNORECASE,
    )
    if not match or not match.group(1).strip():
        raise AssertionError("Local release source: swsi-netlify-release marker missing")
    return match.group(1).strip()

def expected_netlify_runtime() -> tuple[bytes, str, bytes]:
    root = Path(__file__).resolve().parents[1]
    parts = sorted((root / "monthly_patch_parts").glob("*.part"))
    if not parts:
        raise AssertionError("Local release source: monthly_patch_parts is empty")
    patch = b"".join(path.read_bytes() for path in parts)
    patch_sha = hashlib.sha256(patch).hexdigest()
    sw = (root / "sw.js").read_bytes()
    return patch, patch_sha, sw

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--monitoring-v2",
        action="store_true",
        help="Require Monitoring V2 public snapshots. Use after V2 is deployed, not while a PR still targets old production.",
    )
    ap.add_argument(
        "--fallback-parity",
        action="store_true",
        help="Require Netlify fallback to match the checked-out release marker and critical runtime contracts.",
    )
    scope = ap.add_mutually_exclusive_group()
    scope.add_argument("--primary-only", action="store_true",
                       help="Verify Cloudflare primary only; backup status cannot fail primary uptime.")
    scope.add_argument("--backup-only", action="store_true",
                       help="Verify Netlify backup only; Cloudflare status cannot fail backup uptime.")
    args = ap.parse_args()
    if args.primary_only and args.fallback_parity:
        ap.error("--fallback-parity is a backup check; incompatible with --primary-only")
    if args.backup_only and args.monitoring_v2:
        ap.error("--monitoring-v2 checks primary snapshots; incompatible with --backup-only")
    checks: list[str] = []

    if not args.backup_only:
        body, _ = require_status("Cloudflare home", PRIMARY + "/")
        html = body.decode("utf-8", "replace")
        if "SWSI" not in html:
            raise AssertionError("Cloudflare home: SWSI marker missing")
        checks.append("primary-home")

        body, _ = require_status("PWA manifest", PRIMARY + "/manifest.json")
        pwa = json.loads(body)
        if pwa.get("display") != "standalone" or not pwa.get("start_url"):
            raise AssertionError("PWA manifest: contract mismatch")
        body, _ = require_status("Service Worker", PRIMARY + "/sw.js")
        sw = body.decode("utf-8", "replace")
        if "const VERSION = 'v7';" not in sw:
            raise AssertionError("Service Worker: expected VERSION v7")
        checks.append("pwa-sw-v7")

        body, _ = require_status("Question manifest", PRIMARY + "/question-shards/manifest.json")
        questions = json.loads(body)
        question_total, session_total = checked_question_manifest(questions)
        checks.append(f"questions-{question_total}-{session_total}")

        if args.monitoring_v2:
            body, _ = require_status("Current-affairs snapshot", PRIMARY + "/auto/current_affairs.json")
            news = json.loads(body)
            news_items = news.get("items") or []
            if int(news.get("schema_version", -1)) != 2 or not news_items:
                raise AssertionError("Current-affairs snapshot: contract mismatch")
            source_feed_count = int(news.get("source_feed_count", -1))
            feed_error_count = int(news.get("feed_error_count", -1))
            if source_feed_count < 17:
                raise AssertionError(f"Current-affairs snapshot: expected at least 17 feeds, got {source_feed_count}")
            if feed_error_count != 0:
                raise AssertionError(f"Current-affairs snapshot: expected 0 feed errors, got {feed_error_count}")
            checks.append(f"sources-{source_feed_count}/errors-{feed_error_count}")
            checks.append(f"news-{len(news_items)}")

            body, _ = require_status("Current-affairs signals", PRIMARY + "/auto/current_affairs_signals.json")
            signals = json.loads(body)
            signal_items = signals.get("items") or []
            if int(signals.get("schema_version", -1)) != 1:
                raise AssertionError("Current-affairs signals: schema_version != 1")
            if int(signals.get("item_count", -1)) != len(signal_items) or not signal_items:
                raise AssertionError("Current-affairs signals: item_count mismatch or empty")
            signal_count = int(signals.get("questions_loaded", -1))
            if not 4800 <= signal_count <= question_total:
                raise AssertionError("Current-affairs signals: historical baseline/available question count invalid")
            if signals.get("question_source") != "cdn/question-shards":
                raise AssertionError("Current-affairs signals: unexpected question_source")
            if "不代表命題保證" not in str(signals.get("note") or ""):
                raise AssertionError("Current-affairs signals: non-guarantee note missing")
            for item in signal_items:
                if item.get("signal_confidence") not in {"low", "medium", "high"}:
                    raise AssertionError("Current-affairs signals: invalid signal_confidence")
                if not str(item.get("essay_direction") or "").strip():
                    raise AssertionError("Current-affairs signals: essay_direction missing")
                if not isinstance(item.get("mcq_focus"), list):
                    raise AssertionError("Current-affairs signals: mcq_focus must be a list")
                if not isinstance(item.get("related_exam_questions"), list):
                    raise AssertionError("Current-affairs signals: related_exam_questions must be a list")
                hist = item.get("historical_exam_stats") or {}
                if hist.get("matching_method") != "event-evidence-v2.2":
                    raise AssertionError("Current-affairs signals: historical matching method != event-evidence-v2.2")
                raw_count = int(hist.get("matched_question_count") or 0)
                weighted_count = float(hist.get("weighted_match_count") or 0)
                if not 0 <= weighted_count <= raw_count:
                    raise AssertionError("Current-affairs signals: invalid weighted historical count")
                breakdown = hist.get("match_breakdown") or {}
                if set(breakdown) != {"strong", "medium", "concept"}:
                    raise AssertionError("Current-affairs signals: invalid historical match breakdown")
            checks.append(f"signals-{len(signal_items)}/{signal_count}")

            body, _ = require_status("Current-affairs events", PRIMARY + "/auto/current_affairs_events.json")
            events = json.loads(body)
            event_items = events.get("events") or []
            if int(events.get("schema_version", -1)) != 1:
                raise AssertionError("Current-affairs events: schema_version != 1")
            if int(events.get("event_count", -1)) != len(event_items) or not event_items:
                raise AssertionError("Current-affairs events: event_count mismatch or empty")
            if "不代表命題保證" not in str(events.get("note") or ""):
                raise AssertionError("Current-affairs events: non-guarantee note missing")
            event_ids = set()
            for item in event_items:
                event_id = str(item.get("canonical_event_id") or "")
                if not event_id or event_id in event_ids:
                    raise AssertionError("Current-affairs events: invalid or duplicate canonical_event_id")
                event_ids.add(event_id)
                evidence = item.get("evidence") or []
                if not evidence:
                    raise AssertionError("Current-affairs events: evidence missing")
                if any(not str(x.get("source_url") or "").startswith("https://") for x in evidence):
                    raise AssertionError("Current-affairs events: invalid evidence URL")
                hist = item.get("historical_exam_stats") or {}
                if hist.get("matching_method") != "event-evidence-v2.2":
                    raise AssertionError("Current-affairs events: historical matching method != event-evidence-v2.2")
                if hist.get("aggregation_method") != "max-quality-member-plus-year-union-v2.2":
                    raise AssertionError("Current-affairs events: historical aggregation method != v2.2")
                raw_count = int(hist.get("matched_question_count") or 0)
                weighted_count = float(hist.get("weighted_match_count") or 0)
                if not 0 <= weighted_count <= raw_count:
                    raise AssertionError("Current-affairs events: invalid weighted historical count")
            checks.append(f"events-{len(event_items)}")

            body, _ = require_status("Current-affairs trends", PRIMARY + "/auto/current_affairs_trends.json")
            trends = json.loads(body)
            trend_items = trends.get("trends") or []
            if int(trends.get("schema_version", -1)) != 1:
                raise AssertionError("Current-affairs trends: schema_version != 1")
            if int(trends.get("event_count", -1)) != len(trend_items) or not trend_items:
                raise AssertionError("Current-affairs trends: event_count mismatch or empty")
            if trends.get("method") != "deterministic-v2.2":
                raise AssertionError("Current-affairs trends: method != deterministic-v2.2")
            if "不代表命題保證" not in str(trends.get("note") or ""):
                raise AssertionError("Current-affairs trends: non-guarantee note missing")
            for item in trend_items:
                if str(item.get("canonical_event_id") or "") not in event_ids:
                    raise AssertionError("Current-affairs trends: orphan event reference")
                if item.get("trend_state") not in {"rising", "sustained", "cooling", "one-off"}:
                    raise AssertionError("Current-affairs trends: invalid trend_state")
                score = float(item.get("trend_score", -1))
                if score < 0 or score > 10:
                    raise AssertionError("Current-affairs trends: trend_score out of range")
                if not isinstance(item.get("why"), list) or not item.get("why"):
                    raise AssertionError("Current-affairs trends: explanation missing")
                if item.get("historical_stats_method") != "max-quality-member-plus-year-union-v2.2":
                    raise AssertionError("Current-affairs trends: historical stats method != v2.2")
                raw_count = int(item.get("historical_question_count") or 0)
                weighted_count = float(item.get("historical_weighted_match_count") or 0)
                if not 0 <= weighted_count <= raw_count:
                    raise AssertionError("Current-affairs trends: invalid weighted historical count")
                breakdown = item.get("historical_match_breakdown") or {}
                if set(breakdown) != {"strong", "medium", "concept"}:
                    raise AssertionError("Current-affairs trends: invalid historical match breakdown")
            checks.append(f"trends-{len(trend_items)}/history-v2.2")

            if "目前 3 個國考重點" not in html:
                raise AssertionError("Current-affairs focused UI: canonical study priorities missing from production home")
            if "current_affairs_events.json" not in html or "current_affairs_trends.json" not in html:
                raise AssertionError("Current-affairs V2 UI: event/trend feed loader missing from production home")
            checks.append("focused-study-priorities-ui")

            body, _ = require_status("Legal-watch snapshot", PRIMARY + "/auto/legal_watch.json")
            laws = json.loads(body)
            law_watch = int(laws.get("watch_count", -1))
            law_matched = int(laws.get("matched_count", -1))
            law_changed = int(laws.get("changed_count", -1))
            if law_watch < 20 or law_matched < 20 or law_changed != len(laws.get("changes") or []):
                raise AssertionError("Legal-watch snapshot: contract mismatch")
            checks.append(f"laws-{law_matched}/{law_watch}")

            body, _ = require_status("Question health", PRIMARY + "/auto/health.json")
            qhealth = json.loads(body)
            if qhealth.get("status") != "ok" or int(qhealth.get("expected_total_questions", -1)) != question_total:
                raise AssertionError("Question health: contract mismatch")
            checks.append("question-health")

        cors_headers = {
            "Origin": PRIMARY,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        }
        _, ai_headers = require_status("AI preflight", PRIMARY + "/api/ai", 204, method="OPTIONS", headers=cors_headers)
        if ai_headers.get("Access-Control-Allow-Origin") != PRIMARY:
            raise AssertionError("AI preflight: ACAO mismatch")
        checks.append("ai-preflight")

        _, fb_headers = require_status("Feedback preflight", FEEDBACK, 204, method="OPTIONS", headers=cors_headers)
        if fb_headers.get("Access-Control-Allow-Origin") != PRIMARY:
            raise AssertionError("Feedback preflight: ACAO mismatch")
        checks.append("feedback-preflight")

    if not args.primary_only:
        body, _ = require_status("Netlify fallback", BACKUP + "/")
        fallback_html = body.decode("utf-8", "replace")
        if "SWSI" not in fallback_html and "社工師" not in fallback_html:
            raise AssertionError("Netlify fallback: expected social-work-study marker missing")
        checks.append("netlify-fallback")

        if args.fallback_parity:
            expected_marker = expected_netlify_release_marker()
            marker_match = re.search(
                r'<meta\s+name=["\']swsi-netlify-release["\']\s+content=["\']([^"\']+)["\']',
                fallback_html,
                flags=re.IGNORECASE,
            )
            actual_marker = marker_match.group(1).strip() if marker_match else ""
            if actual_marker != expected_marker:
                raise AssertionError(
                    f"Netlify fallback: release marker mismatch (expected {expected_marker!r}, got {actual_marker!r})"
                )

            expected_patch, expected_patch_sha, expected_sw = expected_netlify_runtime()
            expected_patch_tag = f'<script src="monthly_patch.js?v={expected_patch_sha[:16]}"></script>'
            if expected_patch_tag not in fallback_html:
                raise AssertionError(
                    "Netlify fallback: monthly_patch cache-bust does not match current canonical runtime "
                    f"(expected {expected_patch_sha[:16]})"
                )

            body, _ = require_status("Netlify fallback monthly patch", BACKUP + "/monthly_patch.js")
            if body != expected_patch:
                raise AssertionError(
                    "Netlify fallback: monthly_patch.js bytes differ from current canonical runtime "
                    f"(expected sha256={expected_patch_sha[:16]}, got sha256={hashlib.sha256(body).hexdigest()[:16]})"
                )
            fallback_patch = body.decode("utf-8", "replace")
            for runtime_marker in (
                ".swsi-exam-date-label",
                'for="swsi-exam-date-input">考試日期</label>',
                ".swsi-report-help{display:flex",
                "color:#6E746E",
            ):
                if runtime_marker not in fallback_patch:
                    raise AssertionError(
                        f"Netlify fallback: verified accessibility runtime marker missing: {runtime_marker}"
                    )

            body, _ = require_status("Netlify fallback Service Worker", BACKUP + "/sw.js")
            if body != expected_sw:
                raise AssertionError(
                    "Netlify fallback: Service Worker bytes differ from current canonical sw.js "
                    f"(expected sha256={hashlib.sha256(expected_sw).hexdigest()[:16]}, "
                    f"got sha256={hashlib.sha256(body).hexdigest()[:16]})"
                )
            fallback_sw = body.decode("utf-8", "replace")
            if "const VERSION = 'v7';" not in fallback_sw:
                raise AssertionError("Netlify fallback: expected Service Worker VERSION v7")
            checks.append(f"netlify-runtime-{expected_patch_sha[:16]}/sw-exact")

            body, _ = require_status("Netlify fallback current-affairs", BACKUP + "/auto/current_affairs.json")
            fallback_news = json.loads(body)
            fallback_items = fallback_news.get("items") or []
            fallback_sources = int(fallback_news.get("source_feed_count", -1))
            fallback_errors = int(fallback_news.get("feed_error_count", -1))
            if int(fallback_news.get("schema_version", -1)) != 2 or not fallback_items:
                raise AssertionError("Netlify fallback current-affairs: contract mismatch")
            if fallback_sources < 17 or fallback_errors != 0:
                raise AssertionError(
                    f"Netlify fallback current-affairs: expected >=17 sources / 0 errors, got {fallback_sources}/{fallback_errors}"
                )
            if "目前 3 個國考重點" not in fallback_html:
                raise AssertionError("Netlify fallback: canonical study-priorities UI missing")

            body, _ = require_status(
                "Netlify fallback current-affairs signals",
                BACKUP + "/auto/current_affairs_signals.json",
            )
            fallback_signals = json.loads(body)
            fallback_signal_items = fallback_signals.get("items") or []
            fallback_count = int(fallback_signals.get("questions_loaded", -1))
            if not 4800 <= fallback_count <= question_total or fallback_count % 200:
                raise AssertionError("Netlify fallback signals: historical baseline/available question count invalid")
            if int(fallback_signals.get("item_count", -1)) != len(fallback_signal_items) or not fallback_signal_items:
                raise AssertionError("Netlify fallback signals: item_count mismatch or empty")

            body, _ = require_status(
                "Netlify fallback current-affairs events",
                BACKUP + "/auto/current_affairs_events.json",
            )
            fallback_events = json.loads(body)
            fallback_event_items = fallback_events.get("events") or []
            if int(fallback_events.get("event_count", -1)) != len(fallback_event_items) or not fallback_event_items:
                raise AssertionError("Netlify fallback events: event_count mismatch or empty")

            body, _ = require_status(
                "Netlify fallback current-affairs trends",
                BACKUP + "/auto/current_affairs_trends.json",
            )
            fallback_trends = json.loads(body)
            fallback_trend_items = fallback_trends.get("trends") or []
            if int(fallback_trends.get("event_count", -1)) != len(fallback_trend_items) or not fallback_trend_items:
                raise AssertionError("Netlify fallback trends: event_count mismatch or empty")
            if fallback_trends.get("method") != "deterministic-v2.2":
                raise AssertionError("Netlify fallback trends: method != deterministic-v2.2")

            checks.append(f"netlify-parity-{expected_marker}/runtime-signals-events-trends")

    mode = ("backup-parity" if args.fallback_parity else "backup-availability") if args.backup_only else ("primary" if args.primary_only else ("monitoring-v2" if args.monitoring_v2 else "baseline"))
    print(f"SWSI PUBLIC UPTIME SENTINEL OK [{mode}]: " + ", ".join(checks))
    print("No model call, no database write, no user data collected.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"SWSI PUBLIC UPTIME SENTINEL FAILED: {exc}", file=sys.stderr)
        raise
