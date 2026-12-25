"""CLI runner and self-tests for Xuzhao Ep.11 5-AI Roundtable."""
from __future__ import annotations

import argparse
import json
import sys

from roundtable_engine import build_markdown, calc_cost_rmb, extract_json, normalize_verdict, run_debate


def run_tests() -> None:
    assert calc_cost_rmb(1000, 1000) == 0.005
    assert extract_json('```json\n{"verdict":"VETO","score":3}\n```') == {"verdict": "VETO", "score": 3}
    assert normalize_verdict("veto") == "VETO"
    assert normalize_verdict("unknown") == "CAUTION"
    md = build_markdown({
        "session_id": "test_01",
        "topic": "测试选题",
        "mode": "adversarial",
        "model": "deepseek-chat",
        "r1_avg_score": 3.5,
        "final_avg_score": 8.2,
        "final_decision": "高票通过（5/5 绿灯）",
        "round1": [{"name": "毒舌观众", "tag": "3秒划走党", "verdict": "VETO", "score": 3, "sharp_quote": "太慢了", "fatal_flaw": "没钩子", "fix_proposal": "首秒上冲突"}],
        "rewrite": {"sharp_quote": "全改", "new_title": "新标题", "cuts": ["废话开场"], "hook_3s": "首帧爆点", "execution_steps": ["第一步"], "ending_hook": "你怎么看？"},
        "round2_votes": [{"name": "毒舌观众", "verdict": "PASS", "score": 8, "comment": "可以看了"}],
        "billing": {"elapsed_sec": 12.4, "total_tokens": 3200, "prompt_tokens": 2000, "completion_tokens": 1200, "cost_rmb": 0.0076},
    })
    assert "新标题" in md and "VETO" in md and "¥0.0076" in md
    print("ai-roundtable tests: all assertions passed")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--topic", default="")
    ap.add_argument("--mode", choices=["adversarial", "polite"], default="adversarial")
    ap.add_argument("--session-id", default=None)
    args = ap.parse_args()
    if args.test:
        run_tests()
        return 0
    if not args.topic:
        print("Provide --topic or --test", file=sys.stderr)
        return 2
    session = run_debate(args.topic, mode=args.mode, session_id=args.session_id)
    print(json.dumps({
        "session_id": session["session_id"],
        "mode": session["mode"],
        "r1_veto_count": session["r1_veto_count"],
        "r1_avg_score": session["r1_avg_score"],
        "final_avg_score": session["final_avg_score"],
        "final_decision": session["final_decision"],
        "billing": session["billing"],
        "files": session["files"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
