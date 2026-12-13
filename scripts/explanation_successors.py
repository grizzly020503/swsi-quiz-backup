#!/usr/bin/env python3
"""Recorded, owner-merged releases that rewrote only SWSI-authored explanation fields.

Older live release guards pin the exact explanation text their release left in
production. Later releases rewrote some of those explanations by hand. Each one
recorded exact before/after values and left Official Core unchanged. advance()
walks a row's pinned value through these records in date order. Every record's
"before" must equal the value it follows, so only the recorded chain is accepted:
any other text, or a skipped step, still fails the guard.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Date order matters: each record's "before" is the previous record's "after".
RECORDS = (
    'audit/explanation_placeholder_fix_20261205.json',
    'audit/explanation_wrong_option_reasons_20261205.json',
    'audit/review_explanations_20261206.json',
    'audit/all_credit_explanations_20261206.json',
    'audit/explanation_thin_expansion_20261209.json',
)
FIELDS = ('exp_why', 'exp_others', 'exp_trap', 'analysis_status')


def _rows(record: dict) -> list:
    rows = record.get('rows') or []
    if isinstance(rows, dict):
        return [dict(id=key, **value) for key, value in rows.items()]
    return rows


def advance(row_id: str, state: dict, root: Path = ROOT) -> dict:
    """Return `state` (explanation fields only) moved through every recorded successor."""
    state = dict(state)
    for path in RECORDS:
        for row in _rows(json.loads((root / path).read_text(encoding='utf-8'))):
            if row.get('id') != row_id:
                continue
            before, after = row.get('before') or {}, row.get('after') or {}
            fields = [k for k in FIELDS if k in state and (k in before or k in after)]
            for k in fields:
                if before.get(k) != state[k]:
                    raise SystemExit(f'EXPLANATION SUCCESSOR DRIFT: {row_id} {k} before {path} differs from its predecessor')
            for k in fields:
                state[k] = after.get(k)
    return state
