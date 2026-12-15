#!/usr/bin/env python3
"""Verify legal-status batch 37 (2026-12-15): the 性別平等工作法 law-watch flags.

On 2026-12-14 the weekly MOJ law watch flagged 10 rows of legal batch 13 as
`changed` because 性別平等工作法 was amended on 2026-12-02 (第2、3、15至17、21、
40條; new 第16-1、23-1條). The MOJ database marks that amendment 尚未生效: the
Executive Yuan sets the effective date, so the 2023-08-16 text stays in force.
Each row was re-read against the promulgated new text and the 2023-08-16
version and returns to its batch-13 verdict (nine verified_current,
SP107-1-29 changed), with a note on what the new text changes once in force.

Only the four legal_* columns change. The before-image of every row is the
exact flag sync-legal-watch writes; the after-image is the reviewed state.
Batch 37 is prod-first like batch 36: the weekly publish carries it into the
shards, so a shard row may hold the flag (not published yet), the reviewed
state, or a newer law-watch flag. The earlier chain is replayed through
batch 36, whose own guards accept this batch's rows as later re-reviews
(scripts/legal_live_transitions.py).
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import tempfile
from pathlib import Path

from legal_live_transitions import is_monitor_flip, same_legal, watched_law_names

ROOT = Path(__file__).resolve().parents[1]
PROOF = 'audit/legal_status_batch37_20261215.json'
COUNT = 10
STATUS = {'verified_current': 9, 'changed': 1}
LEGAL_FIELDS = ('legal_status', 'legal_checked_at', 'legal_note', 'legal_source_url')
LAW = '性別平等工作法'
URL = 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=N0030014'
PENDING = ('2026-12-02 修正公布第2、3、15至17、21、40條並增訂第16-1、23-1條，施行日期由行政院定之，'
           '查核時尚未施行，現行有效條文仍為 2023-08-16 版本。')


def require(test, reason):
    if not test:
        raise SystemExit('LEGAL STATUS BATCH37 GUARD FAILED: ' + reason)


def check_record(ident, record, watched):
    before, after = record['before'], record['after']
    require(set(before) == set(LEGAL_FIELDS) and set(after) == set(LEGAL_FIELDS), 'record must hold exactly the legal fields ' + ident)
    require(is_monitor_flip(before, watched) and before['legal_source_url'] == URL and LAW in before['legal_note'],
            'preimage is not the 性別平等工作法 law-watch flag ' + ident)
    status = after['legal_status']
    require(status in ('verified_current', 'changed'), 'status transition ' + ident)
    note = after['legal_note'] or ''
    require(note.startswith('考試時點法規核對（逐條人工核對）：本題考試日 ' + record['exam_date'] + '。'), 'note header ' + ident)
    require(note.count(PENDING) == 1, 'note lacks the not-yet-in-force statement ' + ident)
    require('法務部全國法規資料庫' in note and '生效狀態' in note, 'note lacks review evidence ' + ident)
    if status == 'changed':
        require('考試時' in note and '現行條文' in note and '官方答案依現行條文仍正確' not in note,
                'changed note lacks exam-time/current rule ' + ident)
    else:
        require(note.count('官方答案依現行條文仍正確。') == 1, 'verified note lacks the current-answer statement ' + ident)
    require(after['legal_source_url'] == URL, 'source must be the MOJ 性別平等工作法 page ' + ident)
    require(after['legal_checked_at'] == '2026-12-15T06:00:00+00:00', 'checked time ' + ident)
    require(record['laws'] == [LAW], 'law evidence ' + ident)
    for law, articles in record['articles'].items():
        require(law == LAW and articles and all(('第' + a + '條') in note for a in articles), 'note lacks article ' + ident)
    require(record['amendment'] == {'promulgated': '2026-12-02', 'in_force': False, 'effective_date': '由行政院定之（查核時未定）'},
            'amendment record ' + ident)


def load_proof(root: Path = ROOT) -> dict:
    proof = json.loads((root / PROOF).read_text(encoding='utf-8'))
    require(proof['owner_approved'] is True, 'owner approval missing')
    rows = proof['rows']
    require(sorted(rows) == proof['ids'] and len(rows) == COUNT, 'release size drift')
    watched = watched_law_names(ROOT)
    counts = {}
    for ident, record in rows.items():
        check_record(ident, record, watched)
        counts[record['after']['legal_status']] = counts.get(record['after']['legal_status'], 0) + 1
    require(counts == STATUS, 'status counts drift ' + str(counts))
    # Same digest the SQL checks: md5(string_agg(concat_ws(chr(31), id, status, note, url), chr(30) ORDER BY id)).
    post = chr(30).join(chr(31).join((i, rows[i]['after']['legal_status'], rows[i]['after']['legal_note'], rows[i]['after']['legal_source_url'])) for i in proof['ids']).encode()
    require(hashlib.md5(post).hexdigest() == proof['postimage_md5'], 'postimage digest drift')
    earlier = {}
    for path in sorted((root / 'audit').glob('legal_status_batch*_2026*.json')):
        if path.name != Path(PROOF).name:
            for ident in json.loads(path.read_text(encoding='utf-8')).get('ids') or []:
                earlier[ident] = path.name
    require(all(earlier.get(i) == 'legal_status_batch13_20261125.json' for i in rows),
            'every row must be a batch-13 row being re-reviewed')
    require(proof['official_text_changes'] == 0, 'official text changed')
    return proof


def shard_rows(root: Path) -> dict:
    manifest = json.loads((root / 'cdn/question-shards/manifest.json').read_text(encoding='utf-8'))
    rows = {}
    for entry in manifest['shards']:
        payload = json.loads((root / 'cdn/question-shards' / entry['file']).read_text(encoding='utf-8'))
        for row in payload['questions']:
            rows[row['id']] = row
    return rows


def check_shards(root: Path, proof: dict) -> str:
    rows = shard_rows(root)
    watched = watched_law_names(ROOT)
    published = pending = flagged = 0
    for ident, record in proof['rows'].items():
        require(ident in rows, 'batch row missing from shards ' + ident)
        legal = {k: rows[ident].get(k) for k in LEGAL_FIELDS}
        if same_legal(legal, record['after']):
            published += 1
        elif same_legal(legal, record['before']):
            pending += 1
        elif is_monitor_flip(legal, watched):
            flagged += 1
        else:
            require(False, 'shard legal fields differ from both recorded images ' + ident)
    state = f'{published} published, {pending} awaiting the weekly publish'
    return state + (f', {flagged} flagged again by the MOJ law watch' if flagged else '')


def live_state(rows_live: list) -> str:
    rows = load_proof(ROOT)['rows']
    require(sorted(r['id'] for r in rows_live) == sorted(rows), 'live row set mismatch')
    if all(same_legal(r, rows[r['id']]['after']) for r in rows_live):
        return 'LIVE_RELEASED_POSTIMAGES'
    if all(same_legal(r, rows[r['id']]['before']) for r in rows_live):
        return 'LIVE_NOT_YET_APPLIED'
    from legal_live_transitions import released_with_transitions
    transitions = released_with_transitions(PROOF, rows_live, rows)
    if transitions:
        return transitions
    require(False, 'production differs from both the recorded preimage and the approved postimage')


def live_rows() -> list:
    import requests
    from build_question_shards import frontend_config
    proof = load_proof(ROOT)
    base, key = frontend_config()
    response = requests.get(
        base + '/rest/v1/questions',
        headers={'apikey': key, 'Authorization': 'Bearer ' + key, 'Accept': 'application/json',
                 'User-Agent': 'SWSI-Legal-Batch37-GET/1.0'},
        params={'select': ','.join(('id',) + LEGAL_FIELDS), 'id': 'in.(' + ','.join(proof['ids']) + ')',
                'order': 'id.asc', 'limit': str(len(proof['ids']))},
        timeout=30,
    )
    response.raise_for_status()
    rows = response.json()
    require(isinstance(rows, list), 'malformed live rows')
    return rows


def negative_selftest() -> None:
    proof = load_proof(ROOT)
    ident = next(i for i, r in proof['rows'].items() if r['after']['legal_status'] == 'verified_current')
    changed = next(i for i, r in proof['rows'].items() if r['after']['legal_status'] == 'changed')
    cases = [
        lambda p: p['rows'][ident]['after'].update(legal_source_url='https://example.com/'),
        lambda p: p['rows'][ident]['after'].update(legal_note=p['rows'][ident]['after']['legal_note'].replace('尚未施行', '已施行')),
        lambda p: p['rows'][ident]['after'].update(legal_note=p['rows'][ident]['after']['legal_note'].replace('第', '')),
        lambda p: p['rows'][ident]['after'].update(legal_status='not_applicable'),
        lambda p: p['rows'][changed]['after'].update(legal_status='verified_current'),
        lambda p: p['rows'][ident]['before'].update(legal_note='其他備註'),
        lambda p: p['rows'][ident]['after'].update(legal_checked_at='2026-12-16T06:00:00+00:00'),
        lambda p: p['rows'][ident]['amendment'].update(in_force=True),
        lambda p: p.update(postimage_md5='0' * 32),
        lambda p: p.update(official_text_changes=1),
        lambda p: p.update(owner_approved=False),
    ]
    rejected = 0
    for n, mutate in enumerate(cases):
        with tempfile.TemporaryDirectory(prefix='swsi-legal-batch37-negative-') as tmp:
            work = Path(tmp)
            (work / 'audit').mkdir()
            for path in (ROOT / 'audit').glob('legal_status_batch*_2026*.json'):
                if path.name != Path(PROOF).name:
                    (work / 'audit' / path.name).symlink_to(path)
            tampered = json.loads(json.dumps(proof))
            mutate(tampered)
            (work / PROOF).write_text(json.dumps(tampered, ensure_ascii=False), encoding='utf-8')
            try:
                load_proof(work)
            except SystemExit:
                rejected += 1
                continue
            raise AssertionError('tamper accepted: case ' + str(n))
    released = [dict(r['after'], id=i) for i, r in proof['rows'].items()]
    require(live_state(released) == 'LIVE_RELEASED_POSTIMAGES', 'released live rows not recognised')
    before = [dict(r['before'], id=i) for i, r in proof['rows'].items()]
    require(live_state(before) == 'LIVE_NOT_YET_APPLIED', 'flagged live rows not recognised')
    flag = dict(proof['rows'][ident]['before'])
    reflagged = [dict(r, **flag) if r['id'] == ident else r for r in released]
    require(live_state(reflagged).startswith('LIVE_RELEASED_WITH_TRANSITIONS (1 flagged'), 'new law-watch flag rejected live')
    for edit in ({'legal_note': 'unrecorded edit'}, {'legal_checked_at': '2026-12-20T00:00:00+00:00'}):
        try:
            live_state([{**r, **edit} if r['id'] == ident else r for r in released])
        except SystemExit:
            rejected += 1
        else:
            raise AssertionError('unrecorded live edit accepted')
    print(f'LEGAL STATUS BATCH37 NEGATIVES PASS: {rejected} unauthorized changes rejected; '
          'flag, reviewed state and a later law-watch flag are accepted live')


def replay(selftest: bool) -> None:
    import legal_status_batch36_release_guard as previous
    proof = load_proof(ROOT)
    previous.replay(ROOT, selftest)
    if selftest:
        previous.negative_selftest()
    print('LEGAL STATUS BATCH37 WORKING TREE:', check_shards(ROOT, proof))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--selftest', action='store_true')
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args()
    if args.live:
        print('LEGAL STATUS BATCH37 LIVE STATE:', live_state(live_rows()))
        raise SystemExit(0)
    replay(args.selftest)
    if args.selftest:
        negative_selftest()
    print('LEGAL STATUS BATCH37 RELEASE PASS: 10 性別平等工作法 rows flagged by the 2026-12-14 law watch re-reviewed '
          '(9 verified_current, 1 changed); the 2026-12-02 amendment is not yet in force; only legal metadata changed')
