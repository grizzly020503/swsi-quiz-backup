#!/usr/bin/env python3
"""Self-test: essay_release_gate must reject loosened policies and permissive stored decisions."""
import copy, importlib.util, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("g", ROOT / "scripts" / "essay_release_gate.py")
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
policy, golden = g.load(g.POLICY), g.load(g.GOLDEN)
assert g.check_policy(policy, golden) == [], g.check_policy(policy, golden)
def bad(mut):
    p = copy.deepcopy(policy); mut(p); return g.check_policy(p, golden)
assert bad(lambda p: p.update(human_professional_review_completed=True))
assert bad(lambda p: p.update(review_basis="human_expert_review"))
assert bad(lambda p: p["rubric_floor"].update(mean_pass_total=7.0))
assert bad(lambda p: p.update(vetoes=p["vetoes"][1:]))
assert bad(lambda p: p["tiers"]["high"]["gate"].update(max_vetoes_after_filter=1))
assert bad(lambda p: p["tiers"]["medium"]["gate"].update(max_confirmed_factual_errors_after_filter=2))
assert bad(lambda p: p["tiers"]["low"]["gate"].update(min_holdout_case_pass_rate=0.5))
mk = lambda **k: dict({"id": "x", "tier": "low", "split": "holdout", "case_pass": True, "veto_after_filter": None, "confirmed_factual_errors_after_filter": [], "pending_verification": []}, **k)
res = {"cases": [mk(), mk(tier="medium"), mk(tier="high")]}
d = g.decide(policy, res)
assert d["low"]["decision"] == "release_with_notice" and d["high"]["decision"] == "restricted", d
res["cases"].append(mk(tier="high", veto_after_filter="fabricated_law_content"))
assert g.decide(policy, res)["high"]["decision"] == "not_fit_for_release"
res["cases"].append(mk(tier="medium", confirmed_factual_errors_after_filter=["x"]))
assert g.decide(policy, res)["medium"]["decision"] == "restricted"
res["cases"] = [mk(case_pass=False)] * 2 + [mk()] * 8
assert g.decide(policy, res)["low"]["decision"] == "not_fit_for_release"
print("ESSAY RELEASE GATE SELFTEST OK")
