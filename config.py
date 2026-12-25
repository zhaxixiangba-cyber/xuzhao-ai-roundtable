"""Configuration and 5 adversarial AI persona definitions for Xuzhao Ep.11."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "sessions"
OUT_DIR = BASE_DIR / "output"
DOCS_DIR = BASE_DIR / "docs"
DOCS_DATA_DIR = DOCS_DIR / "data"

# DeepSeek official chat reference pricing (RMB per 1M tokens)
PRICE_INPUT_PER_M = 2.0
PRICE_OUTPUT_PER_M = 3.0


def load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def get_llm_config() -> dict[str, str]:
    """Load LLM config from local .env, env vars, or Ep.10 fallback (never log key)."""
    merged: dict[str, str] = {}
    fallback_env = BASE_DIR.parent.parent / "10" / "ai-daily-assistant" / ".env"
    merged.update(load_env_file(fallback_env))
    merged.update(load_env_file(BASE_DIR / ".env"))
    for k in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY"):
        if os.environ.get(k):
            merged[k] = os.environ[k]
    return {
        "base_url": merged.get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/"),
        "model": merged.get("LLM_MODEL", "deepseek-chat"),
        "api_key": merged.get("LLM_API_KEY", ""),
    }


PERSONAS = [
    {
        "id": "roaster",
        "name": "毒舌观众",
        "tag": "3秒划走党",
        "color": "#D95D39",
        "avatar": "毒",
        "has_veto": True,
        "role": "挑剔的短视频普通观众，没耐心、反感说教和自嗨，前3秒没钩子直接划走。",
        "rule": "必须先指出1个让普通观众3秒划走的致命硬伤；只要前3秒无悬念或自嗨，直接给 VETO（一票否决红灯）。",
    },
    {
        "id": "algo",
        "name": "算法顾问",
        "tag": "完播与分发",
        "color": "#38BDF8",
        "avatar": "算",
        "has_veto": False,
        "role": "专注抖音/视频号/B站推荐机制，只看3秒停留、完播钩子、转发诱因与评论区互动设计。",
        "rule": "必须先指出1个拉低完播率或互动率的结构漏洞，再给可量化的留存改造动作。",
    },
    {
        "id": "fact",
        "name": "硬核考据",
        "tag": "证据与合规",
        "color": "#A78BFA",
        "avatar": "考",
        "has_veto": True,
        "role": "专抓事实错误、夸张宣传、版权商标隐患、AI虚构数据与技术不可落地之处。",
        "rule": "必须先指出1个真实性、版权或可验证性漏洞；存在虚假承诺或不可落地的画饼时给 VETO。",
    },
    {
        "id": "biz",
        "name": "商业变现",
        "tag": "标签与ROI",
        "color": "#E5A93B",
        "avatar": "商",
        "has_veto": False,
        "role": "盯紧制作成本、账号标签纯度、粉丝沉淀与后续接单/开源/产品转化效率。",
        "rule": "必须先指出1个投入产出比过低或冲乱账号标签的风险，再给更省成本的变现切口。",
    },
    {
        "id": "director",
        "name": "总导演",
        "tag": "重构与拍板",
        "color": "#38B27A",
        "avatar": "导",
        "has_veto": False,
        "role": "吸收四位专家的全部红灯与挑刺，大刀阔斧砍掉废设定，重构出立刻能拍的执行方案。",
        "rule": "禁止和稀泥，必须逐条回应每个 VETO 红灯，砍掉原案至少2个毛病，输出新的标题、0-3秒钩子、核心结构与互动结尾。",
    },
]

PERSONA_MAP = {p["id"]: p for p in PERSONAS}
