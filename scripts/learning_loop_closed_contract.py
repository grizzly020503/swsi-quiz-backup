#!/usr/bin/env python3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOP = (ROOT / "monthly_patch_parts" / "70.learning-loop.part").read_text(encoding="utf-8")
KNOW = (ROOT / "monthly_patch_parts" / "80.knowledge-path.part").read_text(encoding="utf-8")

# Preserve the existing wrong-answer reflection + spaced-review owners.
for marker in (
    "swsi_wrong_cause_v1",
    "這題你為什麼會錯？",
    "startDueReview()",
    "swsiPracticeReviewSet",
):
    assert marker in LOOP, f"learning-loop foundation disappeared: {marker}"

# Explainable trigger: lowest-accuracy major topic with enough answers, not a model recommendation.
# Per-question topic labels are nearly unique, so weak areas group by subject + major.
assert "MIN_AREA=5" in LOOP
assert "ranked=p.areas.filter(function(a){return a.t>=MIN_AREA;})" in LOOP
assert "return a.r<70;" in LOOP
assert "focusTopic=topTopics[0]||null" in LOOP
assert "q.topic||q.major" not in LOOP, "weak areas must not group by per-question topic labels"
assert "不是黑箱 AI 推薦" in LOOP

# Due spaced review stays higher priority than the new topic recommendation.
due_pos = LOOP.index("if(rv.dueCount)action=")
focus_pos = LOOP.index("else if(focusTopic)action=")
assert due_pos < focus_pos, "due review must remain higher priority than repeated-topic recommendation"

# Reuse the already-owned Knowledge Path global directly; do not grow another window API.
assert "window.swsiKnowledgeSearch=function(q)" in KNOW
assert "swsiKnowledgeSearch('+actionArg(focusTopic.major)+')" in LOOP
assert "swsiOpenTopicMaterial" not in LOOP
assert "先看相關教材" in LOOP

# Visible labels need HTML escaping, but action handlers must use an HTML-safe JS literal.
# The browser decodes HTML entities BEFORE interpreting inline event-handler JavaScript.
assert "function actionArg(v){return H(JSON.stringify(String(v==null?'':v)));}" in LOOP
assert "swsiPracticeSubject('+actionArg(weak.name)+',20)" in LOOP
assert "swsiPracticeSubject('+actionArg(s.name)+',20)" in LOOP
assert "q.subject===subj&&q.major===major" in LOOP

# The loop must end in a bounded same-topic retest, not an open-ended adaptive run.
assert ">練 10 題</button>" in LOOP
assert "swsiPracticeTopic('+actionArg(focusTopic.subject)+','+actionArg(focusTopic.major)+',10)" in LOOP
assert "swsiPracticeTopic('+actionArg(x.subject)+','+actionArg(x.major)+',10)" in LOOP

# This layer may use local learning history, but must not gain network/DB/model authority.
for forbidden in ("fetch(", "supabase", "service_role", "openai", "anthropic", "gemini"):
    assert forbidden not in LOOP.lower(), f"unexpected authority in local learning loop: {forbidden}"

print("LEARNING LOOP CLOSED CONTRACT OK: lowest-accuracy major topic -> existing knowledge path -> ten-question retest; due review remains first; no new window global")
