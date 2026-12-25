"""Multi-agent adversarial roundtable engine using pure Python stdlib."""
from __future__ import annotations

import concurrent.futures
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from config import (
    DATA_DIR,
    DOCS_DATA_DIR,
    OUT_DIR,
    PERSONAS,
    PERSONA_MAP,
    PRICE_INPUT_PER_M,
    PRICE_OUTPUT_PER_M,
    get_llm_config,
)


def calc_cost_rmb(prompt_tokens: int, completion_tokens: int) -> float:
    return round(
        (prompt_tokens / 1_000_000) * PRICE_INPUT_PER_M
        + (completion_tokens / 1_000_000) * PRICE_OUTPUT_PER_M,
        6,
    )


def extract_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


def call_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float = 0.7,
    max_tokens: int = 500,
    timeout: int = 60,
) -> dict[str, Any]:
    cfg = get_llm_config()
    if not cfg["api_key"]:
        raise RuntimeError("Missing LLM_API_KEY in .env or environment")

    url = f"{cfg['base_url']}/chat/completions"
    payload = {
        "model": cfg["model"],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg['api_key']}",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="ignore")[:300]
        raise RuntimeError(f"LLM HTTP {err.code}: {detail}") from err
    elapsed = round(time.perf_counter() - t0, 2)
    content = body["choices"][0]["message"]["content"]
    usage = body.get("usage") or {}
    pt = int(usage.get("prompt_tokens") or 0)
    ct = int(usage.get("completion_tokens") or 0)
    return {
        "data": extract_json(content),
        "usage": {
            "prompt_tokens": pt,
            "completion_tokens": ct,
            "total_tokens": pt + ct,
            "cost_rmb": calc_cost_rmb(pt, ct),
            "elapsed_sec": elapsed,
        },
    }


def _critique_prompt(persona: dict[str, Any], topic: str, mode: str) -> tuple[str, str]:
    if mode == "polite":
        sys_p = (
            f"你是圆桌成员「{persona['name']}」，职责：{persona['role']}\n"
            "请温和、鼓励式地点评用户提案，重点肯定亮点并温和建议。\n"
            '严格输出JSON：{"verdict":"PASS|CAUTION|VETO","score":1到10整数,'
            '"sharp_quote":"15-26字简短表态","fatal_flaw":"轻度不足（20-45字）",'
            '"fix_proposal":"温和建议（25-55字）"}'
        )
    else:
        sys_p = (
            f"你是圆桌成员「{persona['name']}（{persona['tag']}）」，职责：{persona['role']}\n"
            f"硬规则：{persona['rule']}\n"
            "严禁客套、严禁先夸后贬、严禁空泛大词，说人话，一针见血。\n"
            '严格输出JSON：{"verdict":"VETO|CAUTION|PASS","score":1到10整数,'
            '"sharp_quote":"14-24字一针见血的打断金句","fatal_flaw":"具体致命硬伤（25-60字）",'
            '"fix_proposal":"具体可执行的硬核改法（25-65字）"}'
        )
    user_p = f"待审提案：\n{topic}\n\n请按角色立场立刻给出你的首轮评审与亮灯结论。"
    return sys_p, user_p


def _director_prompt(topic: str, r1_cards: list[dict[str, Any]]) -> tuple[str, str]:
    summary_lines = []
    for c in r1_cards:
        summary_lines.append(
            f"- {c['name']} [{c['verdict']} · {c['score']}分]：{c['sharp_quote']}｜硬伤：{c['fatal_flaw']}｜建议：{c['fix_proposal']}"
        )
    sys_p = (
        "你是「总导演」，负责吸收四位毒舌专家的全部炮火和 VETO 红灯，禁止和稀泥。\n"
        "你必须砍掉原提案至少 2 个致命毛病，重构出一个 0-3 秒极强、可执行、无虚假承诺的新方案。\n"
        '严格输出JSON：{"sharp_quote":"16-26字总导演拍板句","cuts":["砍掉的毛病1","砍掉的毛病2"],'
        '"new_title":"改版后的清晰标题（14-28字）","hook_3s":"改版后0-3秒首帧画面与台词（30-60字）",'
        '"execution_steps":["步骤1","步骤2","步骤3"],"ending_hook":"结尾评论区互动征集句（18-35字）"}'
    )
    user_p = f"原始提案：\n{topic}\n\n首轮四位专家评审：\n" + "\n".join(summary_lines)
    return sys_p, user_p


def _revote_prompt(persona: dict[str, Any], topic: str, r1_card: dict[str, Any], rewrite: dict[str, Any]) -> tuple[str, str]:
    sys_p = (
        f"你是「{persona['name']}（{persona['tag']}）」。你首轮给了 {r1_card['verdict']}（{r1_card['score']}分），指出硬伤：{r1_card['fatal_flaw']}。\n"
        "现在审查总导演的重构新方案：只有真解决了你的硬伤才改绿灯 PASS，否则保持 CAUTION 或 VETO。\n"
        '严格输出JSON：{"verdict":"PASS|CAUTION|VETO","score":1到10整数,"comment":"16-36字终轮表决理由"}'
    )
    user_p = (
        f"原提案：{topic}\n"
        f"总导演改版标题：{rewrite.get('new_title')}\n"
        f"砍掉的问题：{'; '.join(rewrite.get('cuts') or [])}\n"
        f"新0-3秒钩子：{rewrite.get('hook_3s')}\n"
        f"执行步骤：{' -> '.join(rewrite.get('execution_steps') or [])}\n"
        f"结尾互动：{rewrite.get('ending_hook')}\n"
        "请给出终轮亮灯与打分。"
    )
    return sys_p, user_p


def normalize_verdict(v: str) -> str:
    up = str(v or "").strip().upper()
    if up in ("VETO", "CAUTION", "PASS"):
        return up
    return "CAUTION"


def build_markdown(session: dict[str, Any]) -> str:
    rw = session.get("rewrite") or {}
    bill = session.get("billing") or {}
    lines = [
        f"# 5人 AI 毒舌圆桌决议书 · {session['session_id']}",
        "",
        f"- **原始提案**：{session['topic']}",
        f"- **对抗模式**：{'严苛对抗（强制先找硬伤）' if session['mode'] == 'adversarial' else '普通客气对比'}",
        f"- **最终结果**：{session['final_decision']}（终轮均分 {session['final_avg_score']}/10，首轮均分 {session['r1_avg_score']}/10）",
        f"- **真实账单**：模型 `{session['model']}` ｜ 耗时 `{bill.get('elapsed_sec')}s` ｜ 总计 `{bill.get('total_tokens')} Tokens`（输入 {bill.get('prompt_tokens')} / 输出 {bill.get('completion_tokens')}）｜ 约 `¥{bill.get('cost_rmb'):.4f}`",
        "",
        "## 一、首轮交锋与红灯拦截",
        "",
    ]
    for c in session.get("round1") or []:
        lines.append(f"### {c['name']}（{c['tag']}）— `{c['verdict']}` · {c['score']}/10")
        lines.append(f"> 「{c['sharp_quote']}」")
        lines.append(f"- **致命硬伤**：{c['fatal_flaw']}")
        lines.append(f"- **硬核改法**：{c['fix_proposal']}")
        lines.append("")

    if rw:
        lines.extend([
            "## 二、总导演大刀重构方案",
            "",
            f"> 「{rw.get('sharp_quote', '')}」",
            "",
            f"- **新标题**：{rw.get('new_title', '')}",
            f"- **明确砍掉**：{'；'.join(rw.get('cuts') or [])}",
            f"- **0–3 秒新钩子**：{rw.get('hook_3s', '')}",
            "- **落地步骤**：",
        ])
        for idx, step in enumerate(rw.get("execution_steps") or [], 1):
            lines.append(f"  {idx}. {step}")
        lines.append(f"- **结尾互动钩子**：{rw.get('ending_hook', '')}")
        lines.append("")

    if session.get("round2_votes"):
        lines.append("## 三、终轮复核表决")
        lines.append("")
        for v in session["round2_votes"]:
            lines.append(f"- **{v['name']}**：`{v['verdict']}`（{v['score']}/10）— {v['comment']}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def run_debate(
    topic: str,
    *,
    mode: str = "adversarial",
    session_id: str | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run a full 2-round live multi-agent debate and persist JSON + Markdown."""
    t_total = time.perf_counter()
    cfg = get_llm_config()
    sid = session_id or datetime.now().strftime("%Y%m%d_%H%M%S")
    critics = [p for p in PERSONAS if p["id"] != "director"]

    def emit(ev: dict[str, Any]) -> None:
        if on_event:
            on_event(ev)

    emit({"type": "start", "session_id": sid, "topic": topic, "mode": mode})

    total_pt = 0
    total_ct = 0
    r1_results: dict[str, dict[str, Any]] = {}

    def _run_r1(p: dict[str, Any]) -> dict[str, Any]:
        sp, up = _critique_prompt(p, topic, mode)
        res = call_llm(sp, up, temperature=0.75, max_tokens=420)
        d = res["data"]
        return {
            "id": p["id"],
            "name": p["name"],
            "tag": p["tag"],
            "color": p["color"],
            "avatar": p["avatar"],
            "verdict": normalize_verdict(d.get("verdict")),
            "score": max(1, min(10, int(d.get("score") or 5))),
            "sharp_quote": str(d.get("sharp_quote") or "").strip(),
            "fatal_flaw": str(d.get("fatal_flaw") or "").strip(),
            "fix_proposal": str(d.get("fix_proposal") or "").strip(),
            "usage": res["usage"],
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(_run_r1, p): p for p in critics}
        for fut in concurrent.futures.as_completed(futs):
            card = fut.result()
            r1_results[card["id"]] = card
            total_pt += card["usage"]["prompt_tokens"]
            total_ct += card["usage"]["completion_tokens"]
            emit({"type": "round1_card", "card": card})

    round1 = [r1_results[p["id"]] for p in critics]
    veto_count = sum(1 for c in round1 if c["verdict"] == "VETO")
    r1_avg = round(sum(c["score"] for c in round1) / len(round1), 1)

    rewrite: dict[str, Any] = {}
    round2_votes: list[dict[str, Any]] = []
    final_avg = r1_avg
    final_decision = "通过（客气模式未触发对抗重构）"

    if mode == "adversarial":
        sp_d, up_d = _director_prompt(topic, round1)
        d_res = call_llm(sp_d, up_d, temperature=0.65, max_tokens=600)
        rewrite = d_res["data"]
        rewrite["usage"] = d_res["usage"]
        total_pt += d_res["usage"]["prompt_tokens"]
        total_ct += d_res["usage"]["completion_tokens"]
        emit({"type": "director_rewrite", "rewrite": rewrite})

        r2_map: dict[str, dict[str, Any]] = {}

        def _run_r2(p: dict[str, Any]) -> dict[str, Any]:
            sp2, up2 = _revote_prompt(p, topic, r1_results[p["id"]], rewrite)
            res2 = call_llm(sp2, up2, temperature=0.5, max_tokens=260)
            d2 = res2["data"]
            return {
                "id": p["id"],
                "name": p["name"],
                "tag": p["tag"],
                "color": p["color"],
                "avatar": p["avatar"],
                "verdict": normalize_verdict(d2.get("verdict")),
                "score": max(1, min(10, int(d2.get("score") or 7))),
                "comment": str(d2.get("comment") or "").strip(),
                "usage": res2["usage"],
            }

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futs2 = {pool.submit(_run_r2, p): p for p in critics}
            for fut in concurrent.futures.as_completed(futs2):
                v = fut.result()
                r2_map[v["id"]] = v
                total_pt += v["usage"]["prompt_tokens"]
                total_ct += v["usage"]["completion_tokens"]
                emit({"type": "round2_vote", "vote": v})

        round2_votes = [r2_map[p["id"]] for p in critics]
        # Director counts as 5th vote PASS once rewritten
        all_pass = sum(1 for v in round2_votes if v["verdict"] == "PASS") + 1
        final_vetos = sum(1 for v in round2_votes if v["verdict"] == "VETO")
        final_avg = round(sum(v["score"] for v in round2_votes) / len(round2_votes), 1)
        if final_vetos > 0:
            final_decision = f"仍有红灯否决（{all_pass}/5 赞成），建议继续打磨"
        elif all_pass >= 4:
            final_decision = f"高票通过（{all_pass}/5 绿灯），可直接立项开拍"
        else:
            final_decision = f"有条件通过（{all_pass}/5 绿灯），按黄灯提示微调"

    elapsed_total = round(time.perf_counter() - t_total, 2)
    session = {
        "session_id": sid,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "topic": topic,
        "mode": mode,
        "model": cfg["model"],
        "r1_veto_count": veto_count,
        "r1_avg_score": r1_avg,
        "final_avg_score": final_avg,
        "final_decision": final_decision,
        "round1": round1,
        "rewrite": rewrite,
        "round2_votes": round2_votes,
        "billing": {
            "prompt_tokens": total_pt,
            "completion_tokens": total_ct,
            "total_tokens": total_pt + total_ct,
            "cost_rmb": calc_cost_rmb(total_pt, total_ct),
            "elapsed_sec": elapsed_total,
            "api_calls": 4 if mode == "polite" else 9,
        },
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = DATA_DIR / f"{sid}.json"
    md_path = OUT_DIR / f"{sid}_决议书.md"
    json_path.write_text(json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(build_markdown(session), encoding="utf-8")
    sync_docs_data()
    session["files"] = {"json": str(json_path), "markdown": str(md_path)}
    emit({"type": "done", "session": session})
    return session


def sync_docs_data() -> int:
    """Export all saved sessions and persona definitions into docs/data/ for GitHub Pages."""
    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DATA_DIR / "personas.json").write_text(
        json.dumps({"personas": PERSONAS}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    index: list[dict[str, Any]] = []
    if DATA_DIR.exists():
        for p in sorted(DATA_DIR.glob("*.json"), reverse=True):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                sid = d["session_id"]
                (DOCS_DATA_DIR / f"{sid}.json").write_text(
                    json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                index.append({
                    "session_id": sid,
                    "created_at": d.get("created_at", ""),
                    "topic": d["topic"],
                    "mode": d["mode"],
                    "r1_veto_count": d.get("r1_veto_count", 0),
                    "r1_avg_score": d.get("r1_avg_score", 0),
                    "final_avg_score": d.get("final_avg_score", 0),
                    "final_decision": d.get("final_decision", ""),
                    "billing": d.get("billing", {}),
                })
            except Exception:
                continue
    (DOCS_DATA_DIR / "index.json").write_text(
        json.dumps({"sessions": index}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return len(index)


def list_sessions() -> list[dict[str, Any]]:
    if not DATA_DIR.exists():
        return []
    out = []
    for p in sorted(DATA_DIR.glob("*.json"), reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            out.append({
                "session_id": d["session_id"],
                "topic": d["topic"],
                "mode": d["mode"],
                "r1_veto_count": d.get("r1_veto_count", 0),
                "r1_avg_score": d.get("r1_avg_score", 0),
                "final_avg_score": d.get("final_avg_score", 0),
                "final_decision": d.get("final_decision", ""),
                "billing": d.get("billing", {}),
            })
        except Exception:
            continue
    return out


def load_session(session_id: str) -> dict[str, Any] | None:
    p = DATA_DIR / f"{Path(session_id).name}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))
