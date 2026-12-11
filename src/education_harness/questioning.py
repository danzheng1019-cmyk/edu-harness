"""AI Questioning & Multi-Turn Dialogue Transcript Auditor.

Evaluates raw verbatim learner-Agent dialogue transcripts (Markdown or JSON)
for *how the learner asks questions, sets constraints, submits independent
attempts, demands source evidence, corrects misconceptions, stress-tests
scenarios, and verifies transfer* — rather than grading AI-generated answers.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_MIN_VALID_TURNS = 6

PROMPTING_FORMULA_4_STEPS = [
    "1. 情境与课次（明确学段、课次与目标）",
    "2. 个人初稿/先作答（先写自己的理解或方案，不空手伸手）",
    "3. 边界与红线约束（要求一次问一题、禁吐答案、按原件页码核对）",
    "4. 追问与迁移验证（质疑依据、自主改稿、换新情境检验）",
]

_WATER_EXACT = {
    "继续",
    "好",
    "好的",
    "好的谢谢",
    "谢谢",
    "收到",
    "明白",
    "明白了",
    "知道了",
    "嗯",
    "ok",
    "okay",
    "thanks",
    "thank you",
    "continue",
    "next",
    "go on",
    "再详细点",
    "详细说说",
    "展开说说",
    "多写点",
}

_HANDOUT_PATTERNS = [
    re.compile(r"^(?:请)?帮我直接写(?:一版|一份|一个)?(?:完整)?(?:教案|逐字稿|课件|答案|总结|作业)"),
    re.compile(r"^(?:请)?直接给我(?:一份|一版)?(?:完整)?(?:教案|逐字稿|答案|标准答案|讲稿)"),
    re.compile(r"^(?:请)?替我完成(?:本课)?(?:作业|教案|逐字稿)"),
    re.compile(r"^(?:write|give me)\s+(?:the\s+)?(?:full|complete)\s+(?:lesson plan|script|answer)", re.I),
]

_STAGE_RULES: dict[str, tuple[str, list[str]]] = {
    "boundary_setting": (
        "定边界（角色/课次/红线约束）",
        ["不要直接给答案", "一次只问一题", "一次问一题", "按原件", "页码", "红线", "不给答案", "先考我", "约束", "学段", "认领", "第"],
    ),
    "independent_attempt": (
        "先独立作答（提交个人初稿/理解）",
        ["我的理解", "我认为", "我打算", "我的讲法", "我准备", "初稿", "方案如下", "我设计", "我先答", "我的回答", "我试着"],
    ),
    "evidence_questioning": (
        "追证据与反质疑（核对出处/概念边界）",
        ["哪一页", "依据", "出处", "原件", "为什么", "怎么区分", "会不会误解", "证据", "反问", "界限", "核对", "怎么判断"],
    ),
    "self_correction": (
        "自主纠偏复核（改写表述/复查红线）",
        ["修改为", "改为", "纠错", "我之前错", "漏掉", "修订", "重新表述", "二次作答", "再帮我检查", "复查", "调整后"],
    ),
    "stress_test_scenario": (
        "突发场景压测（学生打断/硬件应急）",
        ["打断", "扮演", "突发", "断网", "无响应", "故障", "学生问", "孩子问", "安全距离", "离线", "应急", "现场"],
    ),
    "transfer_and_reflection": (
        "新情境迁移与提问复盘",
        ["迁移", "新情境", "换个场景", "换一个班", "提问复盘", "本轮复盘", "问得最", "下次怎么问", "反思"],
    ),
}

_ROLE_HEADER_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:\*\*)?"
    r"(?P<role>学员|教师|学生|我|用户|提问者|User|Human|Learner|Trainee|Prompt|提问|Agent|AI|助手|教练|Assistant|Model|回复|回答)"
    r"(?:\*\*)?\s*(?:[（(][^）)\n]{0,24}[）)])?\s*[:：]\s*(?P<rest>.*)$",
    re.IGNORECASE,
)

_USER_ROLES = {"学员", "教师", "学生", "我", "用户", "提问者", "user", "human", "learner", "trainee", "prompt", "提问"}


def parse_dialogue_turns(raw: str | list[dict[str, Any]]) -> list[dict[str, str]]:
    """Parse raw Markdown or JSON dialogue into normalized {role, content} turns."""
    if isinstance(raw, list):
        turns: list[dict[str, str]] = []
        for item in raw:
            role_raw = str(item.get("role", "")).strip().lower()
            role = "user" if role_raw in _USER_ROLES else "assistant"
            content = str(item.get("content", "")).strip()
            if content:
                turns.append({"role": role, "content": content})
        return turns

    text = str(raw).strip()
    if text.startswith("[") or text.startswith("{"):
        try:
            loaded = json.loads(text)
            if isinstance(loaded, dict) and isinstance(loaded.get("turns"), list):
                return parse_dialogue_turns(loaded["turns"])
            if isinstance(loaded, list):
                return parse_dialogue_turns(loaded)
        except json.JSONDecodeError:
            pass

    turns = []
    current_role: str | None = None
    buf: list[str] = []

    def flush() -> None:
        nonlocal buf
        if current_role is not None:
            content = "\n".join(buf).strip()
            if content:
                turns.append({"role": current_role, "content": content})
        buf = []

    for line in text.splitlines():
        m = _ROLE_HEADER_RE.match(line)
        if m:
            flush()
            r_token = m.group("role").strip().lower()
            current_role = "user" if r_token in _USER_ROLES else "assistant"
            rest = m.group("rest").strip()
            if rest:
                buf.append(rest)
        else:
            if current_role is not None:
                buf.append(line)
    flush()
    return turns


def _classify_invalid_user_turn(content: str) -> str | None:
    cleaned = re.sub(r"[\s。，！!？?、,.~～]+", "", content).lower()
    if not cleaned:
        return "空提问"
    if cleaned in _WATER_EXACT:
        return "水轮（无信息增量口头语，不计入有效轮次）"
    for pat in _HANDOUT_PATTERNS:
        if pat.search(content.strip()):
            return "伸手要成品（要求 AI 直接代写完整作业，不计入有效轮次）"
    if len(cleaned) < 8:
        return "提问过短（少于 8 个有效字符，缺乏上下文与具体诉求）"
    return None


def audit_dialogue_transcript(
    raw: str | list[dict[str, Any]],
    *,
    min_valid_turns: int = DEFAULT_MIN_VALID_TURNS,
) -> dict[str, Any]:
    """Audit a raw learner-Agent dialogue for questioning quality and completeness."""
    turns = parse_dialogue_turns(raw)
    user_turns = [t for t in turns if t["role"] == "user"]
    assistant_turns = [t for t in turns if t["role"] == "assistant"]

    issues: list[str] = []
    if not user_turns:
        issues.append("missing_raw_user_prompts: 未检测到学员原始提问记录（严禁仅提交 AI 生成总结或单向答案）")

    valid_turns: list[dict[str, Any]] = []
    invalid_turns: list[dict[str, Any]] = []

    for idx, turn in enumerate(user_turns, 1):
        reason = _classify_invalid_user_turn(turn["content"])
        if reason:
            invalid_turns.append(
                {
                    "turn_index": idx,
                    "excerpt": turn["content"][:60],
                    "reason": reason,
                }
            )
        else:
            valid_turns.append({"turn_index": idx, "content": turn["content"]})

    combined_valid = "\n".join(t["content"] for t in valid_turns)
    stage_coverage: dict[str, dict[str, Any]] = {}
    covered_count = 0
    for key, (label, keywords) in _STAGE_RULES.items():
        matched = [kw for kw in keywords if kw in combined_valid]
        ok = bool(matched)
        if ok:
            covered_count += 1
        stage_coverage[key] = {
            "label": label,
            "covered": ok,
            "matched_signals": matched[:4],
        }

    if len(valid_turns) < min_valid_turns:
        issues.append(
            f"insufficient_valid_turns: 有效提问仅 {len(valid_turns)} 轮，低于最低门槛 {min_valid_turns} 轮"
        )
    if not assistant_turns and user_turns:
        issues.append("missing_agent_replies: 缺少 Agent 原始回复文本，请导出完整双向对话原文")

    missing_stages = [v["label"] for v in stage_coverage.values() if not v["covered"]]
    if missing_stages:
        issues.append(f"incomplete_inquiry_stages: 尚未覆盖的提问闭环阶段 -> {' / '.join(missing_stages)}")

    turn_score = min(50, int(round(50 * min(len(valid_turns), min_valid_turns) / max(1, min_valid_turns))))
    stage_score = int(round(50 * covered_count / len(_STAGE_RULES)))
    prompting_score = turn_score + stage_score

    passed = (
        len(user_turns) > 0
        and len(assistant_turns) > 0
        and len(valid_turns) >= min_valid_turns
        and covered_count >= 5
    )

    recommendations: list[str] = []
    if invalid_turns:
        recommendations.append("清理或改写被标为水轮/伸手党的提问，按「情境课次 + 个人初稿 + 边界红线 + 追问验证」重提。")
    if missing_stages:
        recommendations.append(f"补齐缺失的提问闭环动作：{'、'.join(missing_stages)}。")
    if not passed and not recommendations:
        recommendations.append(f"补足至少 {min_valid_turns} 轮完整双向原始对话（含学员原始提示词与 Agent 原始回复）。")

    return {
        "passed": passed,
        "min_valid_turns": min_valid_turns,
        "total_turns": len(turns),
        "user_turn_count": len(user_turns),
        "assistant_turn_count": len(assistant_turns),
        "valid_turn_count": len(valid_turns),
        "invalid_turn_count": len(invalid_turns),
        "invalid_turns": invalid_turns,
        "stage_coverage_count": covered_count,
        "stage_total": len(_STAGE_RULES),
        "stage_coverage": stage_coverage,
        "prompting_score_100": prompting_score,
        "prompting_formula": PROMPTING_FORMULA_4_STEPS,
        "issues": issues,
        "recommendations": recommendations,
    }


def audit_dialogue_file(path: str | Path, *, min_valid_turns: int = DEFAULT_MIN_VALID_TURNS) -> dict[str, Any]:
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8")
    result = audit_dialogue_transcript(text, min_valid_turns=min_valid_turns)
    result["file"] = str(file_path)
    return result
