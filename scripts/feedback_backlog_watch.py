#!/usr/bin/env python3
"""Read-only watch of learner feedback reports (Supabase swsi_feedback_reports).

Until 2026-12-14 nothing told the maintainer that a learner had sent a report:
the only way to see one was to open the admin center. This watch runs in the
six-hourly Ops Task Freshness Watchdog. A scheduled run fails, which makes
GitHub email the owner, when:

* new: a pending report was sent within the last run window (6.5 hours, the
  job runs every 6 hours), so each new report is announced about once;
* overdue: a pending report crossed 3 days without being handled during the
  window, a single reminder.

A report that stays pending is not announced four times a day; the job
summary always shows the pending total.

It calls public.swsi_feedback_backlog() with the website's publishable key.
That function returns only the pending count and send times: never report
text, contact details or client identifiers. Report text is untrusted input
and this watch never reads it.

  python scripts/feedback_backlog_watch.py --selftest
  python scripts/feedback_backlog_watch.py --out /tmp/feedback.json --fail-on-problem
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / 'cdn/index.html'
WINDOW = timedelta(hours=6, minutes=30)
OVERDUE = timedelta(days=3)
UA = 'swsi-feedback-backlog-watch/1.0 (+read-only)'
RPC = '/rest/v1/rpc/swsi_feedback_backlog'


class MissingFunction(Exception):
    pass


def parse_ts(value: str) -> datetime:
    text = str(value).strip().replace(' ', 'T')
    if text.endswith('Z'):
        text = text[:-1] + '+00:00'
    # PostgREST may return 1-6 fractional digits; fromisoformat wants 0, 3 or 6.
    m = re.match(r'^(.*T\d{2}:\d{2}:\d{2})(\.\d+)?(.*)$', text)
    if m and m.group(2):
        text = m.group(1) + (m.group(2) + '000000')[:7] + m.group(3)
    ts = datetime.fromisoformat(text)
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def supabase_config() -> tuple[str, str]:
    text = INDEX.read_text(encoding='utf-8')
    url = re.search(r'\burl\s*:\s*["\']([^"\']+supabase\.co)["\']', text)
    key = re.search(r'\bkey\s*:\s*["\']([^"\']+)["\']', text)
    if not url or not key:
        raise SystemExit('cdn/index.html: Supabase URL / publishable key not found')
    return url.group(1).rstrip('/'), key.group(1)


def fetch_backlog(base: str, key: str) -> dict:
    headers = {'apikey': key, 'Authorization': 'Bearer ' + key, 'Accept': 'application/json',
               'Content-Type': 'application/json', 'User-Agent': UA}
    last: Exception | None = None
    for attempt in range(4):
        req = urllib.request.Request(base + RPC, data=b'{}', headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = json.loads(r.read().decode('utf-8') or 'null')
            if not isinstance(body, dict) or not isinstance(body.get('pending'), int) \
                    or not isinstance(body.get('pending_created_at'), list):
                raise ValueError('unexpected backlog payload shape')
            return body
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode('utf-8', 'replace')[:300]
            if exc.code == 404 or 'PGRST202' in detail:
                raise MissingFunction(detail) from exc
            last = RuntimeError('HTTP %s %s' % (exc.code, detail))
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            last = exc
        time.sleep(5 * (attempt + 1))
    raise SystemExit('Supabase backlog read failed: %s: %s' % (type(last).__name__, last))


def classify(backlog: dict, now: datetime) -> dict:
    sent = sorted(parse_ts(v) for v in backlog.get('pending_created_at') or [])
    new = [t for t in sent if now - WINDOW < t <= now]
    overdue = [t for t in sent if now - OVERDUE - WINDOW < t <= now - OVERDUE]
    return {
        'pending': int(backlog.get('pending') or 0),
        'oldest_pending_at': sent[0].isoformat() if sent else None,
        'new': len(new),
        'overdue_now': len(overdue),
        'older_than_3_days': len([t for t in sent if t <= now - OVERDUE]),
    }


def problems(facts: dict) -> list[str]:
    out = []
    if facts.get('missing_function'):
        out.append('資料庫還沒有 swsi_feedback_backlog()，無法檢查回報（請套用 migration 20261214090000）。')
        return out
    if facts['new']:
        out.append('收到 %d 筆新回報，請到「我的」→ 管理中心查看。' % facts['new'])
    if facts['overdue_now']:
        out.append('有 %d 筆回報已超過 3 天還沒處理。' % facts['overdue_now'])
    return out


def summary_markdown(facts: dict, found: list[str]) -> str:
    lines = ['## SWSI 使用者回報', '']
    if facts.get('missing_function'):
        lines.append('- 資料庫函式尚未套用，這次沒有檢查。')
    else:
        lines += [
            '- 待處理：**%d** 筆' % facts['pending'],
            '- 這次新收到：%d 筆' % facts['new'],
            '- 超過 3 天未處理：%d 筆' % facts['older_than_3_days'],
            '- 最早一筆待處理：%s' % (facts['oldest_pending_at'] or '無'),
        ]
    lines += ['', '**需要處理：**' if found else '沒有需要通知的事。']
    lines += ['- ' + p for p in found]
    lines.append('')
    lines.append('> 只讀取筆數與送出時間，不讀回報內容或聯絡方式。')
    return '\n'.join(lines) + '\n'


def selftest() -> None:
    now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    iso = lambda d: (now - d).isoformat()

    f = classify({'pending': 0, 'pending_created_at': []}, now)
    assert f == {'pending': 0, 'oldest_pending_at': None, 'new': 0, 'overdue_now': 0, 'older_than_3_days': 0}, f
    assert problems(f) == []

    # A report sent 1 hour ago is announced; one sent 7 hours ago was announced last run.
    f = classify({'pending': 2, 'pending_created_at': [iso(timedelta(hours=1)), iso(timedelta(hours=7))]}, now)
    assert f['new'] == 1 and f['overdue_now'] == 0, f
    assert len(problems(f)) == 1 and '1 筆新回報' in problems(f)[0]

    # Crossing 3 days inside the window: one reminder; well past 3 days: silent, but counted.
    f = classify({'pending': 2, 'pending_created_at': [iso(OVERDUE + timedelta(hours=2)),
                                                       iso(OVERDUE + timedelta(days=2))]}, now)
    assert f['new'] == 0 and f['overdue_now'] == 1 and f['older_than_3_days'] == 2, f
    assert problems(f) == ['有 1 筆回報已超過 3 天還沒處理。']

    # Postgres timestamp text with 5 fractional digits and a +00 offset.
    assert parse_ts('2026-12-14 11:00:00.12345+00') == datetime(2026, 12, 14, 11, 0, 0, 123450, tzinfo=timezone.utc)
    assert parse_ts('2026-12-14T11:00:00Z').tzinfo is not None

    # Missing function is a problem on schedules.
    assert problems({'missing_function': True})
    md = summary_markdown(f, problems(f))
    assert '待處理' in md and '不讀回報內容' in md
    print('FEEDBACK BACKLOG WATCH SELFTEST OK')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--out')
    ap.add_argument('--fail-on-problem', action='store_true')
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return 0
    base, key = supabase_config()
    now = datetime.now(timezone.utc)
    try:
        facts = classify(fetch_backlog(base, key), now)
    except MissingFunction:
        facts = {'missing_function': True}
    facts['checked_at'] = now.isoformat()
    found = problems(facts)
    facts['problems'] = found
    if args.out:
        Path(args.out).write_text(json.dumps(facts, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    md = summary_markdown(facts, found)
    print(md)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(md)
    return 1 if (found and args.fail_on_problem) else 0


if __name__ == '__main__':
    sys.exit(main())
