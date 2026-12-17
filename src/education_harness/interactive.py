"""Single-file interactive courseware for classroom practice.

The renderer turns a teacher-authored lesson spec into one HTML file that
opens without a server, and into the six-artifact package already audited
by ``authoring.audit_courseware_package``. Scoring a practice item recommends
the next unmastered activity. It does not write mastery on the engine.

Public product descriptions consulted while choosing the capability (no
third-party source, example courseware, dictionaries, or media are copied):

- one HTML file with match, classify, order, and cloze practice, plus a
  teacher script and minute-by-minute plan
- a stepwise visual explanation that reveals one move at a time
- picture-book pages with a short target-language line
- a next activity chosen from the first missed skill

Kept out of this Apache-2.0 tree: CC BY-NC and CC BY-NC-SA example lessons,
CC BY-SA skill text, AGPL programs, and repositories that do not ship a
LICENSE file.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .authoring import (
    INTERNAL_LEAK_MARKERS,
    MISCONCEPTION_REDLINES,
    _has_unnegated_redline,
    audit_courseware_package,
)

INTERACTION_TYPES = ("match", "classify", "order", "cloze")
KNOWN_PACKS = {
    "teacher-training",
    "courseware-authoring",
    "k12-subjects",
    "science-pbl",
    "adult-vocational",
    "multilingual",
}
SHORT_SENTENCE_GRADES = {"学前语言启蒙", "小学低段"}
DEFAULT_TRANSFER_PROMPT = "四项都对了。请换一个新现象，只用一句话写下你看见的，先不要解释原因。"


def _normalize_answer(text: str) -> str:
    return "".join(str(text).split()).lower()


def _as_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def recommend_practice_path(spec: Dict[str, Any], outcomes: Dict[str, Any]) -> Dict[str, Any]:
    """Pick the next practice item without writing the mastery state machine.

    An item counts as mastered only when its outcome is exactly ``True``.
    Unattempted and incorrect items stay on the path. The first such item in
    spec order is the next activity. When every item is mastered, the lesson
    transfer prompt is returned instead.
    """
    items = _as_list(spec.get("interactions"))
    skipped: List[str] = []
    missed: List[Dict[str, str]] = []
    nxt: Optional[Dict[str, str]] = None
    for item in items:
        item_id = str(item.get("id", ""))
        if outcomes.get(item_id) is True:
            skipped.append(item_id)
            continue
        reason = "未作答" if item_id not in outcomes else "答错"
        missed.append({"item_id": item_id, "skill_tag": str(item.get("skill_tag", "")), "reason": reason})
        if nxt is None:
            nxt = {
                "item_id": item_id,
                "skill_tag": str(item.get("skill_tag", "")),
                "remediation": str(item.get("remediation", "")),
                "reason": reason,
            }
    transfer_ready = nxt is None and len(items) > 0
    transfer_prompt = str(spec.get("transfer_prompt") or DEFAULT_TRANSFER_PROMPT)
    return {
        "transfer_ready": transfer_ready,
        "skipped_mastered": skipped,
        "missed": missed,
        "next_activity": nxt,
        "learner_message": transfer_prompt if transfer_ready else (nxt or {}).get("remediation", ""),
        "writes_mastery_state": False,
    }


def _student_texts(spec: Dict[str, Any]) -> List[str]:
    texts: List[str] = [
        str(spec.get("title", "")),
        str(spec.get("subject", "")),
        str(spec.get("grade_band", "")),
        str(spec.get("transfer_prompt", "")),
    ]
    texts.extend(str(x) for x in _as_list(spec.get("objectives")))
    texts.extend(str(x) for x in _as_list(spec.get("visual_steps")))
    texts.extend(str(x) for x in _as_list(spec.get("worksheet_tasks")))
    for page in _as_list(spec.get("story_pages")):
        texts.extend(
            [
                str(page.get("narration_zh", "")),
                str(page.get("line_target", "")),
                str(page.get("read_aloud", "")),
            ]
        )
    for beat in _as_list(spec.get("beats")):
        texts.extend([str(beat.get("screen_text", "")), str(beat.get("speaker_notes", "")), str(beat.get("script", ""))])
    for activity in _as_list(spec.get("activities")):
        texts.extend([str(activity.get("title", "")), str(activity.get("observable_evidence", ""))])
    ops = spec.get("operations") or {}
    texts.extend(str(x) for x in _as_list(ops.get("safety_checklist")))
    texts.extend(str(x) for x in _as_list(ops.get("offline_fallback")))
    for item in _as_list(spec.get("interactions")):
        texts.extend(
            [
                str(item.get("prompt", "")),
                str(item.get("remediation", "")),
                str(item.get("stem", "")),
            ]
        )
        texts.extend(str(x) for x in _as_list(item.get("answers")))
        texts.extend(str(x) for x in _as_list(item.get("steps")))
        texts.extend(str(x) for x in _as_list(item.get("display_steps")))
        texts.extend(str(x) for x in _as_list(item.get("bins")))
        texts.extend(str(x) for x in _as_list(item.get("choice_order")))
        for pair in _as_list(item.get("pairs")):
            texts.extend([str(pair.get("left", "")), str(pair.get("right", ""))])
        for card in _as_list(item.get("cards")):
            texts.extend([str(card.get("text", "")), str(card.get("bin", ""))])
    return texts


def _require(issues: List[str], ok: bool, message: str) -> None:
    if not ok:
        issues.append(message)


def _is_perm(source: List[str], displayed: List[str]) -> bool:
    return sorted(source) == sorted(displayed) and len(source) == len(set(source)) and len(displayed) == len(source)


def validate_lesson_spec(spec: Dict[str, Any]) -> List[str]:
    """Return human-readable problems. An empty list means the spec can render."""
    issues: List[str] = []
    if not isinstance(spec, dict):
        return ["课时规格必须是 JSON 对象。"]

    for key in (
        "lesson_id",
        "title",
        "grade_band",
        "subject",
        "locale",
        "target_duration_minutes",
        "packs",
        "citation",
        "objectives",
        "activities",
        "beats",
        "interactions",
        "worksheet_tasks",
        "operations",
        "transfer_prompt",
    ):
        _require(issues, key in spec and spec.get(key) not in (None, "", [], {}), f"缺少字段 {key}。")

    packs = spec.get("packs")
    if isinstance(packs, list):
        unknown = [p for p in packs if p not in KNOWN_PACKS]
        _require(issues, not unknown, f"未知领域包：{', '.join(map(str, unknown))}。")
    else:
        packs = []

    citation = spec.get("citation") if isinstance(spec.get("citation"), dict) else {}
    _require(issues, bool(str(citation.get("source_file", "")).strip()), "引用缺少 source_file。")
    _require(issues, bool(str(citation.get("version", "")).strip()), "引用缺少 version。")
    _require(issues, isinstance(citation.get("page_no"), int), "引用缺少整数 page_no。")

    grade = str(spec.get("grade_band", ""))
    short_grade = grade in SHORT_SENTENCE_GRADES
    prompt_limit = 80 if short_grade else 180
    narration_limit = 90 if short_grade else 240

    interactions = spec.get("interactions") if isinstance(spec.get("interactions"), list) else []
    seen_ids = set()
    for index, item in enumerate(interactions, start=1):
        if not isinstance(item, dict):
            issues.append(f"第 {index} 个互动不是对象。")
            continue
        item_id = str(item.get("id", "")).strip()
        kind = item.get("type")
        _require(issues, bool(item_id), f"第 {index} 个互动缺少 id。")
        _require(issues, item_id not in seen_ids, f"互动 id 重复：{item_id}。")
        seen_ids.add(item_id)
        _require(issues, kind in INTERACTION_TYPES, f"互动 {item_id or index} 的类型不受支持。")
        prompt = str(item.get("prompt", "")).strip()
        remediation = str(item.get("remediation", "")).strip()
        _require(issues, bool(prompt), f"互动 {item_id} 缺少学生提示。")
        _require(issues, bool(remediation), f"互动 {item_id} 缺少错因后的下一练提示。")
        _require(issues, bool(str(item.get("skill_tag", "")).strip()), f"互动 {item_id} 缺少 skill_tag。")
        _require(issues, len(prompt) <= prompt_limit, f"互动 {item_id} 的提示超过 {prompt_limit} 字，和学段不匹配。")

        if kind == "match":
            pairs = item.get("pairs") if isinstance(item.get("pairs"), list) else []
            lefts = [str(p.get("left", "")).strip() for p in pairs if isinstance(p, dict)]
            rights = [str(p.get("right", "")).strip() for p in pairs if isinstance(p, dict)]
            choice_order = [str(x) for x in _as_list(item.get("choice_order"))]
            _require(issues, len(pairs) >= 2 and all(lefts) and all(rights), f"连线 {item_id} 至少需要两对完整搭配。")
            _require(issues, len(lefts) == len(set(lefts)), f"连线 {item_id} 的左侧不能重复。")
            _require(issues, _is_perm(sorted(set(rights)), choice_order), f"连线 {item_id} 的 choice_order 必须是右侧词的一个排列。")
        elif kind == "classify":
            bins = [str(x) for x in _as_list(item.get("bins"))]
            cards = item.get("cards") if isinstance(item.get("cards"), list) else []
            texts = [str(c.get("text", "")).strip() for c in cards if isinstance(c, dict)]
            display_order = [str(x) for x in _as_list(item.get("display_order"))]
            _require(issues, len(bins) >= 2 and len(set(bins)) == len(bins), f"分类 {item_id} 至少需要两个不同的类别。")
            _require(issues, len(cards) >= 2 and all(texts), f"分类 {item_id} 至少需要两张卡片。")
            _require(issues, all(str(c.get("bin", "")) in bins for c in cards if isinstance(c, dict)), f"分类 {item_id} 有卡片掉进了未知类别。")
            _require(issues, _is_perm(texts, display_order), f"分类 {item_id} 的 display_order 必须是卡片原文的一个排列。")
        elif kind == "order":
            steps = [str(x).strip() for x in _as_list(item.get("steps"))]
            display_steps = [str(x).strip() for x in _as_list(item.get("display_steps"))]
            _require(issues, len(steps) >= 2 and all(steps), f"排序 {item_id} 至少需要两个步骤。")
            _require(issues, _is_perm(steps, display_steps), f"排序 {item_id} 的 display_steps 必须是步骤的一个排列。")
            _require(issues, display_steps != steps, f"排序 {item_id} 的初始顺序不能已经是正确顺序。")
            _require(issues, "→".join(steps) not in prompt, f"排序 {item_id} 的学生提示里写了正确顺序。")
        elif kind == "cloze":
            stem = str(item.get("stem", ""))
            answers = [str(x).strip() for x in _as_list(item.get("answers"))]
            _require(issues, "____" in stem, f"填空 {item_id} 的题干需要用 ____ 标出空位。")
            _require(issues, bool(answers) and all(answers), f"填空 {item_id} 缺少可接受答案。")
            haystacks = (prompt, remediation, stem.replace("____", ""))
            for answer in answers:
                if any(answer and answer in hay for hay in haystacks):
                    issues.append(f"填空 {item_id} 的答案出现在学生可见题干或提示里。")
                    break

    if "science-pbl" in packs:
        tags = {str(item.get("skill_tag", "")) for item in interactions if isinstance(item, dict)}
        _require(issues, "observe_vs_guess" in tags, "科学课规格需要至少一个观察/猜测互动。")
        _require(issues, len(_as_list(spec.get("visual_steps"))) >= 3, "科学课规格需要至少三步可视化讲解。")

    if "multilingual" in packs:
        glossary = spec.get("glossary") if isinstance(spec.get("glossary"), list) else []
        _require(issues, bool(glossary), "多语言课规格需要双语术语表。")
        _require(
            issues,
            all(str(g.get("source_term", "")).strip() and str(g.get("target_term", "")).strip() for g in glossary if isinstance(g, dict))
            and len(glossary) == len([g for g in glossary if isinstance(g, dict)]),
            "双语术语表每一项都要有 source_term 和 target_term。",
        )
        pages = spec.get("story_pages") if isinstance(spec.get("story_pages"), list) else []
        _require(issues, bool(pages), "语言启蒙规格需要至少一页原创绘本。")
        for page_no, page in enumerate(pages, start=1):
            if not isinstance(page, dict):
                issues.append(f"绘本第 {page_no} 页不是对象。")
                continue
            narration = str(page.get("narration_zh", "")).strip()
            _require(issues, bool(narration), f"绘本第 {page_no} 页缺少中文讲述。")
            _require(issues, len(narration) <= narration_limit, f"绘本第 {page_no} 页讲述超过 {narration_limit} 字。")
            _require(issues, bool(str(page.get("line_target", "")).strip()), f"绘本第 {page_no} 页缺少目标语短句。")

    for text in _student_texts(spec):
        for marker in INTERNAL_LEAK_MARKERS:
            if marker in text:
                issues.append(f"正文含内部制作或审阅残留：{marker}。")
        for redline in MISCONCEPTION_REDLINES:
            if _has_unnegated_redline(text, redline):
                issues.append(f"正文触发科学或安全红线：{redline}。")
    # de-duplicate while keeping order
    deduped: List[str] = []
    for issue in issues:
        if issue not in deduped:
            deduped.append(issue)
    return deduped


def build_authoring_package(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Map a lesson spec onto the existing six-artifact authoring package."""
    issues = validate_lesson_spec(spec)
    if issues:
        raise ValueError("课时规格未通过校验：\n" + "\n".join(issues))
    beats = spec["beats"]
    return {
        "lesson_title": spec["title"],
        "locale": spec.get("locale", "zh-CN"),
        "target_locale": spec.get("target_locale", "en-US"),
        "target_duration_minutes": int(spec["target_duration_minutes"]),
        "instructional_design": {
            "grade_or_audience": spec["grade_band"],
            "learning_objectives": list(spec["objectives"]),
        },
        "lesson_plan": {"activities": list(spec["activities"])},
        "slides": [
            {
                "page_no": beat["page_no"],
                "screen_text": beat["screen_text"],
                "speaker_notes": beat["speaker_notes"],
            }
            for beat in beats
        ],
        "transcript_pages": [{"page_no": beat["page_no"], "script": beat["script"]} for beat in beats],
        "worksheet": {
            "contains_teacher_script_table": False,
            "student_tasks": list(spec["worksheet_tasks"]),
        },
        "operations_manual": {
            "safety_checklist": list(spec["operations"]["safety_checklist"]),
            "offline_fallback": list(spec["operations"]["offline_fallback"]),
        },
        "bilingual_glossary": list(spec.get("glossary") or []),
    }


def _answer_key(spec: Dict[str, Any]) -> List[str]:
    lines: List[str] = []
    for item in spec["interactions"]:
        kind = item["type"]
        if kind == "match":
            joined = "；".join(f"{pair['left']} → {pair['right']}" for pair in item["pairs"])
            lines.append(f"连线 {item['id']}：{joined}")
        elif kind == "classify":
            joined = "；".join(f"{card['text']} → {card['bin']}" for card in item["cards"])
            lines.append(f"分类 {item['id']}：{joined}")
        elif kind == "order":
            lines.append(f"排序 {item['id']}：" + " → ".join(item["steps"]))
        elif kind == "cloze":
            lines.append(f"填空 {item['id']}：{' / '.join(item['answers'])}")
    return lines


def _payload(spec: Dict[str, Any]) -> Dict[str, Any]:
    citation = spec["citation"]
    interactions: List[Dict[str, Any]] = []
    for item in spec["interactions"]:
        public: Dict[str, Any] = {
            "id": item["id"],
            "type": item["type"],
            "prompt": item["prompt"],
            "skill_tag": item["skill_tag"],
            "remediation": item["remediation"],
        }
        if item["type"] == "match":
            public["pairs"] = item["pairs"]
            public["choices"] = item["choice_order"]
        elif item["type"] == "classify":
            bins_by_text = {card["text"]: card["bin"] for card in item["cards"]}
            public["bins"] = item["bins"]
            public["cards"] = [{"text": text, "bin": bins_by_text[text]} for text in item["display_order"]]
        elif item["type"] == "order":
            public["steps"] = item["steps"]
            public["display_steps"] = item["display_steps"]
        elif item["type"] == "cloze":
            public["stem"] = item["stem"]
            public["answers"] = item["answers"]
        interactions.append(public)
    return {
        "title": spec["title"],
        "grade_band": spec["grade_band"],
        "subject": spec["subject"],
        "citation": f"{citation['source_file']} | {citation['version']} | P{citation['page_no']}",
        "visual_steps": list(spec.get("visual_steps") or []),
        "story_pages": [
            {
                "narration_zh": page["narration_zh"],
                "line_target": page.get("line_target") or "",
                "read_aloud": page.get("read_aloud") or "",
            }
            for page in spec.get("story_pages") or []
        ],
        "interactions": interactions,
        "transfer_prompt": spec["transfer_prompt"],
        "teacher": {
            "notice": "教师视图含逐字稿、分钟教案和练习答案。学生默认视图不展示这些内容。本页不写入掌握度；正式掌握度与正式考核仍走 EduHarness 状态机。",
            "beats": [
                {"page_no": beat["page_no"], "speaker_notes": beat["speaker_notes"], "script": beat["script"]}
                for beat in spec["beats"]
            ],
            "activities": spec["activities"],
            "answer_key": _answer_key(spec),
        },
    }


_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>__TITLE__</title>
<style>
  :root {
    --ink: #1c1917;
    --muted: #57534e;
    --paper: #f7f4ee;
    --card: #fffdf8;
    --line: #e7e5e4;
    --accent: #0f766e;
    --accent-ink: #ffffff;
    --good: #166534;
    --bad: #9f1239;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    color: var(--ink);
    background: var(--paper);
    font-family: "Source Han Sans SC", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    line-height: 1.55;
  }
  main { max-width: 880px; margin: 0 auto; padding: 28px 20px 64px; }
  header h1 { font-size: 32px; line-height: 1.25; margin: 8px 0; }
  .eyebrow { margin: 0; color: var(--accent); font-size: 13px; letter-spacing: 0.04em; }
  .meta, .note, footer p { color: var(--muted); }
  button, .choice, .card {
    font: inherit;
    min-height: 44px;
  }
  button {
    border: 1px solid var(--line);
    background: var(--card);
    color: var(--ink);
    border-radius: 999px;
    padding: 8px 14px;
    cursor: pointer;
  }
  button.primary { background: var(--accent); color: var(--accent-ink); border-color: var(--accent); }
  button[aria-pressed="true"] { outline: 2px solid var(--accent); }
  section {
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 18px;
    padding: 18px;
    margin-top: 16px;
  }
  h2 { font-size: 20px; margin: 0 0 10px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .row .step-line { width: auto; flex: 1; margin: 0; }
  .row [data-order-index] { width: auto; margin: 0; }
  .split { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .choice, .card, .step-line {
    display: block;
    width: 100%;
    text-align: left;
    border-radius: 12px;
    padding: 10px 12px;
    margin: 6px 0;
  }
  [data-classify-card], [data-order-index] { touch-action: none; cursor: grab; user-select: none; }
  article[data-state="ok"] { box-shadow: inset 4px 0 0 var(--good); }
  article[data-state="bad"] { box-shadow: inset 4px 0 0 var(--bad); }
  article + article { margin-top: 16px; padding-top: 8px; border-top: 1px dashed var(--line); }
  input[type="text"] {
    width: 100%;
    font: inherit;
    padding: 10px 12px;
    border-radius: 12px;
    border: 1px solid var(--line);
    margin-top: 8px;
  }
  footer { margin-top: 18px; font-size: 13px; }
  @media (max-width: 720px) {
    header h1 { font-size: 26px; }
    .split { grid-template-columns: 1fr; }
    main { padding: 18px 14px 48px; }
  }
</style>
</head>
<body>
<main>
  <header>
    <p class="eyebrow">问学 · EduHarness · 单文件互动课件</p>
    <h1>__TITLE__</h1>
    <p class="meta">__META__</p>
    <p class="note">双击即可打开，不需要服务器、账号或外网。这是课堂练习，不是正式考核。</p>
    <button type="button" id="teacher-toggle" data-action="teacher-toggle" aria-expanded="false">教师逐字稿与教案</button>
  </header>
  <section id="teacher-panel" data-role="teacher-panel" hidden></section>
  <section id="story" data-role="story" hidden></section>
  <section id="steps" data-role="steps"></section>
  <section id="stage" data-role="stage"></section>
  <section id="result" data-role="result">
    <h2>核对与下一练</h2>
    <p data-role="score">先做完下面的互动，再核对。</p>
    <p data-role="next-path"></p>
    <button type="button" class="primary" data-action="check">核对并给出下一练</button>
  </section>
  <footer><p>__CITATION__</p></footer>
</main>
<noscript><p>请用浏览器打开本文件。互动需要 JavaScript，仍然不需要服务器。</p></noscript>
<script>
const LESSON = __LESSON_JSON__;
(function () {
  const state = { step: 0, story: 0, teacherOpen: false, matchPick: {}, match: {}, classify: {}, order: {}, cloze: {}, checked: null, pointer: null };

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    attrs = attrs || {};
    Object.keys(attrs).forEach(function (key) {
      if (key === "dataset") {
        Object.keys(attrs.dataset).forEach(function (name) { node.dataset[name] = String(attrs.dataset[name]); });
      } else if (key === "hidden") {
        node.hidden = !!attrs.hidden;
      } else {
        node.setAttribute(key, String(attrs[key]));
      }
    });
    if (text != null) node.textContent = text;
    return node;
  }

  function normalize(value) {
    return String(value || "").replace(/\\s+/g, "").toLowerCase();
  }

  function scoreItem(item) {
    if (item.type === "match") {
      const links = state.match[item.id] || {};
      return item.pairs.every(function (pair) { return links[pair.left] === pair.right; });
    }
    if (item.type === "classify") {
      const assigned = state.classify[item.id] || {};
      return item.cards.every(function (card, index) { return assigned[index] === card.bin; });
    }
    if (item.type === "order") {
      const current = state.order[item.id] || [];
      return current.length === item.steps.length && current.every(function (step, index) { return step === item.steps[index]; });
    }
    const typed = normalize(state.cloze[item.id] || "");
    return item.answers.some(function (answer) { return normalize(answer) === typed && typed !== ""; });
  }

  function recommend(outcomes) {
    for (let i = 0; i < LESSON.interactions.length; i += 1) {
      const item = LESSON.interactions[i];
      if (outcomes[item.id] !== true) {
        return { transfer_ready: false, message: item.remediation, skill_tag: item.skill_tag, item_id: item.id };
      }
    }
    return { transfer_ready: true, message: LESSON.transfer_prompt, skill_tag: "", item_id: "" };
  }

  function syncCloze() {
    document.querySelectorAll("[data-cloze-input]").forEach(function (input) {
      state.cloze[input.dataset.itemId] = input.value;
    });
  }

  function paintStory() {
    const section = document.getElementById("story");
    const pages = LESSON.story_pages || [];
    section.textContent = "";
    if (!pages.length) {
      section.hidden = true;
      return;
    }
    section.hidden = false;
    const page = pages[state.story];
    section.appendChild(el("h2", null, "绘本 " + (state.story + 1) + " / " + pages.length));
    section.appendChild(el("p", { "data-role": "story-zh" }, page.narration_zh));
    if (page.line_target) section.appendChild(el("p", { "data-role": "story-target" }, page.line_target));
    const row = el("div", { class: "row" });
    row.appendChild(el("button", { type: "button", "data-action": "story-prev" }, "上一页"));
    row.appendChild(el("button", { type: "button", "data-action": "story-next" }, "下一页"));
    section.appendChild(row);
  }

  function paintSteps() {
    const section = document.getElementById("steps");
    const steps = LESSON.visual_steps || [];
    section.textContent = "";
    if (!steps.length) {
      section.hidden = true;
      return;
    }
    section.hidden = false;
    section.appendChild(el("h2", null, "分步看 " + (state.step + 1) + " / " + steps.length));
    section.appendChild(el("p", { "data-role": "visual-step" }, steps[state.step]));
    const row = el("div", { class: "row" });
    row.appendChild(el("button", { type: "button", "data-action": "step-prev" }, "上一步"));
    row.appendChild(el("button", { type: "button", "data-action": "step-next" }, "下一步"));
    section.appendChild(row);
  }

  function paintStage() {
    syncCloze();
    const stage = document.getElementById("stage");
    stage.textContent = "";
    stage.appendChild(el("h2", null, "互动练习"));
    LESSON.interactions.forEach(function (item) {
      const article = el("article", { "data-item-id": item.id });
      if (state.checked) article.dataset.state = state.checked[item.id] ? "ok" : "bad";
      article.appendChild(el("h3", null, item.prompt));
      if (item.type === "match") paintMatch(article, item);
      if (item.type === "classify") paintClassify(article, item);
      if (item.type === "order") paintOrder(article, item);
      if (item.type === "cloze") paintCloze(article, item);
      stage.appendChild(article);
    });
  }

  function paintMatch(article, item) {
    const links = state.match[item.id] || {};
    const picked = state.matchPick[item.id] || "";
    const linkedCount = item.pairs.filter(function (pair) { return links[pair.left]; }).length;
    const split = el("div", { class: "split" });
    const left = el("div");
    const right = el("div");
    item.pairs.forEach(function (pair) {
      const label = links[pair.left] ? pair.left + " → " + links[pair.left] : pair.left;
      left.appendChild(el("button", {
        type: "button",
        class: "choice",
        "data-action": "match-left",
        "data-item-id": item.id,
        "data-value": pair.left,
        "aria-pressed": picked === pair.left ? "true" : "false"
      }, label));
    });
    item.choices.forEach(function (choice) {
      right.appendChild(el("button", {
        type: "button",
        class: "choice",
        "data-action": "match-right",
        "data-item-id": item.id,
        "data-value": choice
      }, choice));
    });
    split.appendChild(left);
    split.appendChild(right);
    article.appendChild(split);
    const hint = linkedCount === item.pairs.length
      ? "连线已完成，可以核对。"
      : (picked ? "已选左侧，再点右侧完成连线。" : "先点左侧，再点右侧。");
    article.appendChild(el("p", { class: "note", "data-role": "match-hint" }, hint));
  }

  function paintClassify(article, item) {
    const assigned = state.classify[item.id] || {};
    item.cards.forEach(function (card, index) {
      const block = el("div", { class: "card", "data-classify-card": String(index), "data-item-id": item.id });
      block.appendChild(el("p", null, card.text + (assigned[index] ? " · 已放入「" + assigned[index] + "」" : "")));
      const row = el("div", { class: "row" });
      item.bins.forEach(function (bin) {
        row.appendChild(el("button", {
          type: "button",
          "data-action": "classify",
          "data-item-id": item.id,
          "data-index": String(index),
          "data-bin": bin,
          "aria-pressed": assigned[index] === bin ? "true" : "false"
        }, "放入" + bin));
      });
      block.appendChild(row);
      article.appendChild(block);
    });
    const zones = el("div", { class: "split" });
    item.bins.forEach(function (bin) {
      zones.appendChild(el("div", { class: "card", "data-drop-bin": bin, "data-item-id": item.id }, "拖到这里：" + bin));
    });
    article.appendChild(zones);
  }

  function paintOrder(article, item) {
    const current = state.order[item.id] || item.display_steps.slice();
    state.order[item.id] = current;
    current.forEach(function (step, index) {
      const row = el("div", { class: "row" });
      row.appendChild(el("span", { class: "step-line" }, (index + 1) + ". " + step));
      row.appendChild(el("button", { type: "button", "data-action": "order-up", "data-item-id": item.id, "data-index": String(index) }, "上移"));
      row.appendChild(el("button", { type: "button", "data-action": "order-down", "data-item-id": item.id, "data-index": String(index) }, "下移"));
      const handle = el("span", { class: "card", "data-order-index": String(index), "data-item-id": item.id }, "拖动");
      row.appendChild(handle);
      article.appendChild(row);
    });
  }

  function paintCloze(article, item) {
    article.appendChild(el("p", null, item.stem));
    const input = el("input", { type: "text", "data-cloze-input": "1", "data-item-id": item.id, "aria-label": item.prompt });
    input.value = state.cloze[item.id] || "";
    article.appendChild(input);
  }

  function paintTeacher() {
    const panel = document.getElementById("teacher-panel");
    const toggle = document.getElementById("teacher-toggle");
    toggle.setAttribute("aria-expanded", state.teacherOpen ? "true" : "false");
    panel.textContent = "";
    if (!state.teacherOpen) {
      panel.hidden = true;
      return;
    }
    panel.hidden = false;
    const teacher = LESSON.teacher;
    panel.appendChild(el("h2", null, "教师逐字稿与教案"));
    panel.appendChild(el("p", null, teacher.notice));
    teacher.activities.forEach(function (activity) {
      panel.appendChild(el("p", { "data-role": "lesson-plan" }, activity.minutes + " 分钟 · " + activity.title + " · 证据：" + activity.observable_evidence));
    });
    teacher.beats.forEach(function (beat) {
      panel.appendChild(el("h3", null, "第 " + beat.page_no + " 页逐字稿"));
      panel.appendChild(el("p", { "data-role": "speaker-notes" }, beat.speaker_notes));
      panel.appendChild(el("p", { "data-role": "script" }, beat.script));
    });
    (LESSON.story_pages || []).forEach(function (page, index) {
      if (!page.read_aloud) return;
      panel.appendChild(el("p", { "data-role": "read-aloud" }, "绘本第 " + (index + 1) + " 页领读：" + page.read_aloud));
    });
    teacher.answer_key.forEach(function (line) {
      panel.appendChild(el("p", { "data-role": "answer-key" }, line));
    });
  }

  function moveOrder(itemId, index, direction) {
    const current = (state.order[itemId] || []).slice();
    const target = index + direction;
    if (target < 0 || target >= current.length) return;
    const saved = current[index];
    current[index] = current[target];
    current[target] = saved;
    state.order[itemId] = current;
  }

  function fromPoint(target) {
    if (!target) return null;
    return target.nodeType === 1 ? target : target.parentElement;
  }

  function onClick(event) {
    const origin = fromPoint(event.target);
    const button = origin && origin.closest("[data-action]");
    if (!button) return;
    const action = button.dataset.action;
    const itemId = button.dataset.itemId;
    if (action === "teacher-toggle") state.teacherOpen = !state.teacherOpen;
    if (action === "story-prev") state.story = Math.max(0, state.story - 1);
    if (action === "story-next") state.story = Math.min(LESSON.story_pages.length - 1, state.story + 1);
    if (action === "step-prev") state.step = Math.max(0, state.step - 1);
    if (action === "step-next") state.step = Math.min(LESSON.visual_steps.length - 1, state.step + 1);
    if (action === "match-left") state.matchPick[itemId] = button.dataset.value;
    if (action === "match-right") {
      const left = state.matchPick[itemId];
      if (left) {
        state.match[itemId] = Object.assign({}, state.match[itemId], {});
        state.match[itemId][left] = button.dataset.value;
        state.matchPick[itemId] = "";
      }
    }
    if (action === "classify") {
      state.classify[itemId] = Object.assign({}, state.classify[itemId]);
      state.classify[itemId][button.dataset.index] = button.dataset.bin;
    }
    if (action === "order-up") moveOrder(itemId, Number(button.dataset.index), -1);
    if (action === "order-down") moveOrder(itemId, Number(button.dataset.index), 1);
    if (action === "check") {
      syncCloze();
      const outcomes = {};
      let correct = 0;
      LESSON.interactions.forEach(function (item) {
        outcomes[item.id] = scoreItem(item);
        if (outcomes[item.id]) correct += 1;
      });
      state.checked = outcomes;
      const path = recommend(outcomes);
      document.querySelector("[data-role='score']").textContent = "做对 " + correct + " / " + LESSON.interactions.length + "。";
      const next = document.querySelector("[data-role='next-path']");
      next.textContent = path.message;
      next.dataset.transferReady = path.transfer_ready ? "true" : "false";
      next.dataset.skillTag = path.skill_tag || "";
    }
    paint();
  }

  function paint() {
    paintStory();
    paintSteps();
    paintStage();
    paintTeacher();
  }

  LESSON.interactions.forEach(function (item) {
    if (item.type === "order") state.order[item.id] = item.display_steps.slice();
  });
  function applyDrop(payload, origin) {
    if (!origin || !payload) return false;
    if (payload.kind === "classify") {
      const zone = origin.closest("[data-drop-bin]");
      if (!zone || zone.dataset.itemId !== payload.itemId) return false;
      state.classify[payload.itemId] = Object.assign({}, state.classify[payload.itemId]);
      state.classify[payload.itemId][payload.index] = zone.dataset.dropBin;
      return true;
    }
    const handle = origin.closest("[data-order-index]");
    if (!handle || handle.dataset.itemId !== payload.itemId) return false;
    const from = Number(payload.index);
    const to = Number(handle.dataset.orderIndex);
    if (from === to) return false;
    const current = state.order[payload.itemId].slice();
    const moved = current.splice(from, 1)[0];
    current.splice(to, 0, moved);
    state.order[payload.itemId] = current;
    return true;
  }

  function onPointerDown(event) {
    const origin = fromPoint(event.target);
    if (!origin || origin.closest("button, input, a")) return;
    const card = origin.closest("[data-classify-card], [data-order-index]");
    if (!card) return;
    event.preventDefault();
    state.pointer = {
      kind: card.hasAttribute("data-classify-card") ? "classify" : "order",
      itemId: card.dataset.itemId,
      index: card.dataset.classifyCard || card.dataset.orderIndex
    };
    if (card.setPointerCapture) card.setPointerCapture(event.pointerId);
  }

  function onPointerUp(event) {
    if (!state.pointer) return;
    const payload = state.pointer;
    state.pointer = null;
    const hit = document.elementFromPoint(event.clientX, event.clientY);
    if (applyDrop(payload, fromPoint(hit))) paint();
  }

  document.body.addEventListener("click", onClick);
  document.body.addEventListener("pointerdown", onPointerDown);
  document.body.addEventListener("pointerup", onPointerUp);
  paint();
})();
</script>
</body>
</html>
"""


def render_single_file_html(spec: Dict[str, Any]) -> str:
    """Render a self-contained HTML file. Raises ValueError when the spec is unfit."""
    issues = validate_lesson_spec(spec)
    if issues:
        raise ValueError("课时规格未通过校验：\n" + "\n".join(issues))
    payload = json.dumps(_payload(spec), ensure_ascii=False).replace("<", "\\u003c")
    citation = spec["citation"]
    citation_line = f"来源 {citation['source_file']} | {citation['version']} | P{citation['page_no']}"
    meta = f"{spec['grade_band']} · {spec['subject']}"
    return (
        _HTML_TEMPLATE.replace("__TITLE__", html.escape(str(spec["title"])))
        .replace("__META__", html.escape(meta))
        .replace("__CITATION__", html.escape(citation_line))
        .replace("__LESSON_JSON__", payload)
    )


def compile_interactive_lesson(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Render HTML and audit the synchronized teacher package."""
    package = build_authoring_package(spec)
    audit = audit_courseware_package(package)
    page = render_single_file_html(spec)
    counts: Dict[str, int] = {kind: 0 for kind in INTERACTION_TYPES}
    for item in spec["interactions"]:
        counts[item["type"]] += 1
    return {
        "lesson_id": spec["lesson_id"],
        "html": page,
        "package": package,
        "audit": audit,
        "interaction_counts": counts,
        "writes_mastery_state": False,
    }


def load_lesson_spec(path: str | Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def render_interactive_file(spec_path: str | Path, output_path: str | Path, *, allow_audit_fail: bool = False) -> Dict[str, Any]:
    spec = load_lesson_spec(spec_path)
    bundle = compile_interactive_lesson(spec)
    if not bundle["audit"]["passed"] and not allow_audit_fail:
        raise ValueError("跨稿审计未通过，已停止写出 HTML。")
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(bundle["html"], encoding="utf-8")
    return {
        "ok": bundle["audit"]["passed"],
        "output": str(destination),
        "lesson_id": bundle["lesson_id"],
        "interaction_counts": bundle["interaction_counts"],
        "audit": bundle["audit"],
        "authoring_package": bundle["package"],
        "writes_mastery_state": False,
    }
