"""Offline single-file class workbench for scores, comments, and 16:9 screens.

All sample names are fictional. The page stores data in localStorage when
available and falls back to memory. It does not call the mastery engine.
"""

from __future__ import annotations

import csv
import html
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ABSENT = "缺"
DEFAULT_THRESHOLDS = {"pass": 60, "good": 85, "low": 40, "rank_shift": 5}


def load_workbench_spec(path: str | Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _require(issues: List[str], ok: bool, message: str) -> None:
    if not ok:
        issues.append(message)


def validate_workbench_spec(spec: Dict[str, Any]) -> List[str]:
    issues: List[str] = []
    if not isinstance(spec, dict):
        return ["工作台规格必须是 JSON 对象。"]
    for key in ("workbench_id", "title", "school_label", "term", "grade_band", "classes", "students", "exams"):
        _require(issues, key in spec and spec.get(key) not in (None, "", [], {}), f"缺少字段 {key}。")
    classes = spec.get("classes") if isinstance(spec.get("classes"), list) else []
    students = spec.get("students") if isinstance(spec.get("students"), list) else []
    exams = spec.get("exams") if isinstance(spec.get("exams"), list) else []
    class_ids = {str(item.get("id")) for item in classes if isinstance(item, dict)}
    _require(issues, any(item.get("homeroom") for item in classes if isinstance(item, dict)), "至少需要一个班主任班。")
    seen_students = set()
    for student in students:
        if not isinstance(student, dict):
            issues.append("学生条目不是对象。")
            continue
        sid = str(student.get("id", "")).strip()
        _require(issues, bool(sid), "学生缺少 id。")
        _require(issues, sid not in seen_students, f"学生 id 重复：{sid}。")
        seen_students.add(sid)
        _require(issues, str(student.get("class_id")) in class_ids, f"学生 {sid} 的班级不存在。")
        _require(issues, bool(str(student.get("student_no", "")).strip()), f"学生 {sid} 缺少学号。")
        _require(issues, bool(str(student.get("name", "")).strip()), f"学生 {sid} 缺少姓名。")
    for exam in exams:
        if not isinstance(exam, dict):
            issues.append("考试条目不是对象。")
            continue
        _require(issues, bool(str(exam.get("id", "")).strip()), "考试缺少 id。")
        _require(issues, isinstance(exam.get("full_scores"), dict) and exam.get("full_scores"), f"考试 {exam.get('id')} 缺少满分。")
        _require(issues, isinstance(exam.get("scores"), dict), f"考试 {exam.get('id')} 缺少成绩表。")
    comments = spec.get("comments") if isinstance(spec.get("comments"), list) else []
    for comment in comments:
        text = str(comment.get("text", ""))
        if any(token in text for token in ("第", "名", "分")) and any(ch.isdigit() for ch in text):
            issues.append("评语草稿不得出现具体名次或分数。")
            break
    return issues


def _score_value(raw: Any) -> Optional[float]:
    if raw in (None, "", ABSENT, "缺考"):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def exam_total(exam: Dict[str, Any], student_id: str) -> Optional[float]:
    row = (exam.get("scores") or {}).get(student_id) or {}
    subjects = list((exam.get("full_scores") or {}).keys())
    values = [_score_value(row.get(subject)) for subject in subjects]
    present = [value for value in values if value is not None]
    if not present or len(present) != len(subjects):
        if not present:
            return None
        return sum(present)
    return sum(present)


def exam_full_total(exam: Dict[str, Any]) -> float:
    return float(sum(float(v) for v in (exam.get("full_scores") or {}).values()))


def class_students(spec: Dict[str, Any], class_id: str) -> List[Dict[str, Any]]:
    return [student for student in spec.get("students") or [] if student.get("class_id") == class_id]


def ranked_totals(spec: Dict[str, Any], exam: Dict[str, Any], class_id: str) -> List[Tuple[str, float, int]]:
    rows: List[Tuple[str, float]] = []
    for student in class_students(spec, class_id):
        total = exam_total(exam, student["id"])
        if total is None:
            continue
        rows.append((student["id"], total))
    rows.sort(key=lambda item: (-item[1], item[0]))
    ranked: List[Tuple[str, float, int]] = []
    last_score = None
    last_rank = 0
    for index, (sid, total) in enumerate(rows, start=1):
        rank = last_rank if last_score == total else index
        ranked.append((sid, total, rank))
        last_score = total
        last_rank = rank
    return ranked


def rank_map(spec: Dict[str, Any], exam: Dict[str, Any], class_id: str) -> Dict[str, int]:
    return {sid: rank for sid, _total, rank in ranked_totals(spec, exam, class_id)}


def class_metrics(spec: Dict[str, Any], exam: Dict[str, Any], class_id: str) -> Dict[str, Any]:
    thresholds = dict(DEFAULT_THRESHOLDS)
    thresholds.update(spec.get("thresholds") or {})
    full = exam_full_total(exam) or 1.0
    totals = []
    for student in class_students(spec, class_id):
        total = exam_total(exam, student["id"])
        if total is not None:
            totals.append(total)
    if not totals:
        return {"count": 0, "average": None, "pass_rate": None, "good_rate": None, "absent": len(class_students(spec, class_id))}
    percents = [total / full * 100 for total in totals]
    return {
        "count": len(totals),
        "average": round(sum(totals) / len(totals), 1),
        "pass_rate": round(sum(1 for p in percents if p >= thresholds["pass"]) / len(percents) * 100, 1),
        "good_rate": round(sum(1 for p in percents if p >= thresholds["good"]) / len(percents) * 100, 1),
        "absent": len(class_students(spec, class_id)) - len(totals),
        "full": full,
    }


def attention_lists(spec: Dict[str, Any], class_id: str) -> Dict[str, List[Dict[str, Any]]]:
    exams = list(spec.get("exams") or [])
    thresholds = dict(DEFAULT_THRESHOLDS)
    thresholds.update(spec.get("thresholds") or {})
    shift = int(thresholds.get("rank_shift") or 5)
    result = {"dropped": [], "rising": [], "streak_drop": []}
    if len(exams) < 2:
        return result
    latest = exams[-1]
    previous = exams[-2]
    latest_ranks = rank_map(spec, latest, class_id)
    previous_ranks = rank_map(spec, previous, class_id)
    names = {student["id"]: student for student in class_students(spec, class_id)}
    for sid, rank in latest_ranks.items():
        if sid not in previous_ranks:
            continue
        delta = previous_ranks[sid] - rank
        entry = {
            "student_id": sid,
            "student_no": names[sid]["student_no"],
            "name": names[sid]["name"],
            "rank_delta": delta,
        }
        if delta <= -shift:
            result["dropped"].append(entry)
        if delta >= shift:
            result["rising"].append(entry)
    if len(exams) >= 3:
        first_ranks = rank_map(spec, exams[-3], class_id)
        for sid, rank in latest_ranks.items():
            if sid not in previous_ranks or sid not in first_ranks:
                continue
            drop1 = previous_ranks[sid] - first_ranks[sid]
            drop2 = rank - previous_ranks[sid]
            if drop1 > 0 and drop2 > 0 and (rank - first_ranks[sid]) >= shift:
                result["streak_drop"].append(
                    {
                        "student_id": sid,
                        "student_no": names[sid]["student_no"],
                        "name": names[sid]["name"],
                        "rank_delta": first_ranks[sid] - rank,
                    }
                )
    return result


def comment_prompt(student: Dict[str, Any], evidence: str) -> str:
    return (
        f"请为虚构样例学生写一段期末评语。依据：{evidence}。"
        "先肯定 1 到 2 个具体课堂或作业细节，再提 1 条可执行期望。"
        "不要出现排名、分数，不要套话。写完后由教师审阅，不自动发给家长。"
    )


def draft_comment(student: Dict[str, Any], rising: bool, dropped: bool) -> str:
    detail = "、".join(student.get("tags") or ["课堂练习"])
    if rising:
        lead = f"{student['name']}最近更能把{detail}上的订正自己讲清楚。"
    elif dropped:
        lead = f"{student['name']}在{detail}上仍愿意完成当天任务。"
    else:
        lead = f"{student['name']}这学期在{detail}上能按约定完成练习。"
    return lead + "希望寒假每天留一小段时间，把一道错题重新讲给自己听。教师可再改具体细节。"


def analyze_workbench(spec: Dict[str, Any]) -> Dict[str, Any]:
    issues = validate_workbench_spec(spec)
    if issues:
        raise ValueError("工作台规格未通过校验：\n" + "\n".join(issues))
    homeroom = next(item for item in spec["classes"] if item.get("homeroom"))
    latest = spec["exams"][-1]
    previous = spec["exams"][-2] if len(spec["exams"]) > 1 else None
    metrics = class_metrics(spec, latest, homeroom["id"])
    previous_metrics = class_metrics(spec, previous, homeroom["id"]) if previous else None
    attention = attention_lists(spec, homeroom["id"])
    comments = []
    rising_ids = {item["student_id"] for item in attention["rising"]}
    dropped_ids = {item["student_id"] for item in attention["dropped"] + attention["streak_drop"]}
    existing = {item.get("student_id"): item for item in spec.get("comments") or []}
    for student in class_students(spec, homeroom["id"]):
        evidence = "成绩变化只作教师内部依据，评语正文不写分数和名次。"
        text = (existing.get(student["id"]) or {}).get("text") or draft_comment(
            student, student["id"] in rising_ids, student["id"] in dropped_ids
        )
        comments.append(
            {
                "student_id": student["id"],
                "text": text,
                "reviewed": bool((existing.get(student["id"]) or {}).get("reviewed")),
                "prompt": comment_prompt(student, evidence),
            }
        )
    return {
        "homeroom_id": homeroom["id"],
        "latest_exam_id": latest["id"],
        "metrics": metrics,
        "previous_metrics": previous_metrics,
        "attention": attention,
        "comments": comments,
        "writes_mastery_state": False,
    }


def export_scores_csv(spec: Dict[str, Any], exam_id: str) -> str:
    exam = next(item for item in spec["exams"] if item["id"] == exam_id)
    subjects = list(exam["full_scores"].keys())
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["student_no", "name", *subjects, "total"])
    students = {student["id"]: student for student in spec["students"]}
    for sid, row in (exam.get("scores") or {}).items():
        student = students[sid]
        values = [row.get(subject, ABSENT) for subject in subjects]
        total = exam_total(exam, sid)
        writer.writerow([student["student_no"], student["name"], *values, "" if total is None else total])
    return buffer.getvalue()


_WORKBENCH_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>__TITLE__</title>
<style>
  :root {
    --bg: #f3f1eb;
    --side: #faf8f3;
    --panel: #fffdf8;
    --ink: #1c1917;
    --muted: #57534e;
    --line: #e7e5e4;
    --accent: #0f766e;
    --accent-soft: #ccfbf1;
    --warn: #9f1239;
    --good: #166534;
    --side-w: 220px;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; height: 100%; }
  body {
    color: var(--ink);
    background: var(--bg);
    font-family: "Source Han Sans SC", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif;
  }
  .app { display: grid; grid-template-columns: var(--side-w) 1fr; min-height: 100%; }
  .side { background: var(--side); border-right: 1px solid var(--line); padding: 18px 14px; }
  .brand { font-weight: 700; margin-bottom: 12px; }
  .side button, .toolbar button, .stage-bar button {
    font: inherit; width: 100%; text-align: left; margin: 4px 0;
    border: 1px solid var(--line); background: var(--panel); border-radius: 10px; padding: 8px 10px; cursor: pointer;
  }
  .side button[aria-current="page"] { background: var(--accent); color: #fff; border-color: var(--accent); }
  .main { padding: 20px 22px 48px; }
  h1 { margin: 0 0 8px; font-size: 28px; }
  .muted { color: var(--muted); }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }
  .card, table, .comment, .screen-thumb {
    background: var(--panel); border: 1px solid var(--line); border-radius: 16px; padding: 14px;
  }
  .metric { font-size: 28px; font-weight: 700; }
  table { width: 100%; border-collapse: collapse; margin-top: 12px; }
  th, td { border-bottom: 1px solid var(--line); padding: 6px; text-align: left; }
  input[type="text"], input[type="number"], textarea, select {
    font: inherit; width: 100%; border: 1px solid var(--line); border-radius: 8px; padding: 6px 8px;
  }
  td.over input { outline: 2px solid var(--warn); }
  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0; }
  .toolbar button, .stage-bar button { width: auto; }
  .spark { width: 100%; height: 72px; }
  .stage-wrap { display: none; position: fixed; inset: 0; background: #1c1917; z-index: 20; }
  .stage-wrap.open { display: grid; place-items: center; padding-bottom: 72px; }
  .stage {
    width: min(96vw, calc(96vh * 16 / 9));
    aspect-ratio: 16 / 9;
    background: #fffdf8; color: #1c1917; border-radius: 12px; padding: 4%;
    display: flex; flex-direction: column; justify-content: center;
  }
  .stage h2 { font-size: 42px; margin: 0 0 12px; }
  .stage-bar { position: absolute; left: 16px; right: 16px; bottom: 16px; display: flex; gap: 8px; }
  @media (max-width: 860px) {
    .app { grid-template-columns: 1fr; }
    .side { border-right: 0; border-bottom: 1px solid var(--line); }
  }
  @media print {
    .side, .toolbar, .stage-bar, button { display: none !important; }
    body { background: #fff; }
  }
</style>
</head>
<body>
<div class="app">
  <aside class="side">
    <div class="brand">问学 · 班级工作台</div>
    <p class="muted" id="school-line"></p>
    <input id="search" type="text" placeholder="搜索姓名或学号" aria-label="搜索学生">
    <nav id="nav"></nav>
    <p class="muted">样例数据全部虚构。换电脑前请导出备份。</p>
  </aside>
  <main class="main" id="main"></main>
</div>
<div class="stage-wrap" id="stage-wrap" hidden>
  <div class="stage" id="stage"></div>
  <div class="stage-bar">
    <button type="button" data-action="screen-prev">上一页</button>
    <button type="button" data-action="screen-next">下一页</button>
    <button type="button" data-action="screen-play">轮播</button>
    <button type="button" data-action="screen-full">全屏</button>
    <button type="button" data-action="screen-png">导出本页 PNG</button>
    <button type="button" data-action="screen-close">退出</button>
  </div>
</div>
<script>
const SPEC = __SPEC_JSON__;
const STORE_KEY = "edu-harness-workbench-" + SPEC.workbench_id;
const memoryStore = { data: null };
function storage() {
  try {
    const probe = "__probe__";
    localStorage.setItem(probe, "1");
    localStorage.removeItem(probe);
    return localStorage;
  } catch (err) {
    return null;
  }
}
function loadState() {
  const store = storage();
  if (store) {
    try {
      const raw = store.getItem(STORE_KEY);
      if (raw) return JSON.parse(raw);
    } catch (err) {}
  }
  if (memoryStore.data) return memoryStore.data;
  return JSON.parse(JSON.stringify(SPEC));
}
function saveState() {
  const store = storage();
  const raw = JSON.stringify(state.data);
  if (store) {
    clearTimeout(saveState.timer);
    saveState.timer = setTimeout(function () { store.setItem(STORE_KEY, raw); }, 180);
  } else {
    memoryStore.data = JSON.parse(raw);
  }
}
const state = {
  data: loadState(),
  view: "overview",
  classId: (SPEC.classes.find(function (item) { return item.homeroom; }) || SPEC.classes[0]).id,
  examId: SPEC.exams[SPEC.exams.length - 1].id,
  anonymize: !!SPEC.anonymize_default,
  screen: 0,
  playing: null
};
function studentsInClass() {
  return state.data.students.filter(function (student) { return student.class_id === state.classId; });
}
function examById(id) {
  return state.data.exams.find(function (exam) { return exam.id === id; });
}
function scoreValue(raw) {
  if (raw === "缺" || raw === "" || raw == null) return null;
  const number = Number(raw);
  return Number.isFinite(number) ? number : null;
}
function totalOf(exam, studentId) {
  const row = (exam.scores && exam.scores[studentId]) || {};
  const subjects = Object.keys(exam.full_scores || {});
  const values = subjects.map(function (subject) { return scoreValue(row[subject]); });
  if (values.every(function (value) { return value == null; })) return null;
  if (values.some(function (value) { return value == null; })) return values.reduce(function (sum, value) { return sum + (value || 0); }, 0);
  return values.reduce(function (sum, value) { return sum + value; }, 0);
}
function fullTotal(exam) {
  return Object.keys(exam.full_scores).reduce(function (sum, key) { return sum + Number(exam.full_scores[key]); }, 0);
}
function ranks(exam) {
  const rows = studentsInClass().map(function (student) {
    return { id: student.id, total: totalOf(exam, student.id) };
  }).filter(function (row) { return row.total != null; });
  rows.sort(function (a, b) { return b.total - a.total || a.id.localeCompare(b.id); });
  const map = {};
  let last = null, lastRank = 0;
  rows.forEach(function (row, index) {
    const rank = last === row.total ? lastRank : index + 1;
    map[row.id] = rank;
    last = row.total;
    lastRank = rank;
  });
  return map;
}
function metrics(exam) {
  const totals = studentsInClass().map(function (student) { return totalOf(exam, student.id); }).filter(function (value) { return value != null; });
  const full = fullTotal(exam) || 1;
  const thr = Object.assign({ pass: 60, good: 85, low: 40, rank_shift: 5 }, state.data.thresholds || {});
  if (!totals.length) return { average: "—", pass_rate: "—", good_rate: "—", count: 0 };
  const avg = totals.reduce(function (sum, value) { return sum + value; }, 0) / totals.length;
  const pass = totals.filter(function (value) { return value / full * 100 >= thr.pass; }).length / totals.length * 100;
  const good = totals.filter(function (value) { return value / full * 100 >= thr.good; }).length / totals.length * 100;
  return { average: avg.toFixed(1), pass_rate: pass.toFixed(1) + "%", good_rate: good.toFixed(1) + "%", count: totals.length };
}
function displayName(student) {
  return state.anonymize ? student.student_no : student.name;
}
function attention() {
  const exams = state.data.exams;
  const thr = Object.assign({ rank_shift: 5 }, state.data.thresholds || {});
  const latest = ranks(exams[exams.length - 1]);
  const prev = exams.length > 1 ? ranks(exams[exams.length - 2]) : {};
  const dropped = [], rising = [], streak = [];
  Object.keys(latest).forEach(function (sid) {
    if (prev[sid] == null) return;
    const delta = prev[sid] - latest[sid];
    if (delta <= -thr.rank_shift) dropped.push(sid);
    if (delta >= thr.rank_shift) rising.push(sid);
  });
  if (exams.length >= 3) {
    const first = ranks(exams[exams.length - 3]);
    Object.keys(latest).forEach(function (sid) {
      if (prev[sid] == null || first[sid] == null) return;
      if (prev[sid] > first[sid] && latest[sid] > prev[sid] && (latest[sid] - first[sid]) >= thr.rank_shift) streak.push(sid);
    });
  }
  return { dropped: dropped, rising: rising, streak: streak };
}
function nav() {
  const items = [
    ["overview", "班级总览"],
    ["entry", "成绩录入"],
    ["analysis", "成绩分析"],
    ["comments", "期末评语"],
    ["screens", "班级大屏"],
    ["data", "备份与显示"]
  ];
  const host = document.getElementById("nav");
  host.textContent = "";
  items.forEach(function (item) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.action = "view";
    button.dataset.view = item[0];
    button.textContent = item[1];
    if (state.view === item[0]) button.setAttribute("aria-current", "page");
    host.appendChild(button);
  });
}
function classSelect() {
  const wrap = document.createElement("div");
  wrap.className = "toolbar";
  state.data.classes.forEach(function (item) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.action = "class";
    button.dataset.classId = item.id;
    button.textContent = item.name + (item.homeroom ? " · 班主任班" : " · 任教班");
    wrap.appendChild(button);
  });
  return wrap;
}
function paintOverview(main) {
  const exam = examById(state.examId);
  const info = metrics(exam);
  main.appendChild(classSelect());
  const cards = document.createElement("div");
  cards.className = "cards";
  [["参考人数", info.count], ["平均总分", info.average], ["及格率", info.pass_rate], ["优秀率", info.good_rate]].forEach(function (pair) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = "<div class='muted'></div><div class='metric'></div>";
    card.firstChild.textContent = pair[0];
    card.lastChild.textContent = pair[1];
    cards.appendChild(card);
  });
  main.appendChild(cards);
  const list = document.createElement("div");
  list.className = "cards";
  const query = (document.getElementById("search").value || "").trim();
  studentsInClass().forEach(function (student) {
    if (query && displayName(student).indexOf(query) < 0 && student.student_no.indexOf(query) < 0 && student.name.indexOf(query) < 0) return;
    const card = document.createElement("div");
    card.className = "card";
    card.textContent = displayName(student) + " · " + student.student_no;
    list.appendChild(card);
  });
  main.appendChild(list);
}
function paintEntry(main) {
  const exam = examById(state.examId);
  main.appendChild(classSelect());
  const table = document.createElement("table");
  const subjects = Object.keys(exam.full_scores);
  table.innerHTML = "<thead><tr><th>学生</th>" + subjects.map(function (subject) { return "<th>" + subject + "</th>"; }).join("") + "</tr></thead>";
  const body = document.createElement("tbody");
  studentsInClass().forEach(function (student, rowIndex) {
    const tr = document.createElement("tr");
    const name = document.createElement("td");
    name.textContent = displayName(student);
    tr.appendChild(name);
    subjects.forEach(function (subject, colIndex) {
      const td = document.createElement("td");
      const input = document.createElement("input");
      input.type = "text";
      input.dataset.studentId = student.id;
      input.dataset.subject = subject;
      input.dataset.row = String(rowIndex);
      input.dataset.col = String(colIndex);
      const row = (exam.scores[student.id] || {});
      input.value = row[subject] == null ? "" : row[subject];
      const full = Number(exam.full_scores[subject]);
      const value = scoreValue(input.value);
      if (value != null && value > full) td.className = "over";
      input.addEventListener("keydown", function (event) {
        const key = event.key;
        let nextRow = rowIndex, nextCol = colIndex;
        if (key === "ArrowRight" || key === "Enter") nextCol += 1;
        else if (key === "ArrowLeft") nextCol -= 1;
        else if (key === "ArrowDown") nextRow += 1;
        else if (key === "ArrowUp") nextRow -= 1;
        else return;
        event.preventDefault();
        const next = table.querySelector("[data-row='" + nextRow + "'][data-col='" + nextCol + "']");
        if (next) next.focus();
      });
      input.addEventListener("change", function () {
        exam.scores[student.id] = exam.scores[student.id] || {};
        exam.scores[student.id][subject] = input.value.trim() === "" ? "缺" : input.value.trim();
        saveState();
        paint();
      });
      td.appendChild(input);
      tr.appendChild(td);
    });
    body.appendChild(tr);
  });
  table.appendChild(body);
  table.addEventListener("paste", function (event) {
    const text = (event.clipboardData || window.clipboardData).getData("text");
    if (!text) return;
    event.preventDefault();
    const lines = text.trim().split(/\n/);
    const start = event.target;
    const row0 = Number(start.dataset.row || 0);
    const col0 = Number(start.dataset.col || 0);
    lines.forEach(function (line, r) {
      line.split(/\t/).forEach(function (cell, c) {
        const input = table.querySelector("[data-row='" + (row0 + r) + "'][data-col='" + (col0 + c) + "']");
        if (!input) return;
        exam.scores[input.dataset.studentId] = exam.scores[input.dataset.studentId] || {};
        exam.scores[input.dataset.studentId][input.dataset.subject] = cell.trim() || "缺";
      });
    });
    saveState();
    paint();
  });
  const bar = document.createElement("div");
  bar.className = "toolbar";
  const csv = document.createElement("button");
  csv.type = "button";
  csv.dataset.action = "csv";
  csv.textContent = "导出 CSV";
  bar.appendChild(csv);
  main.appendChild(bar);
  main.appendChild(table);
}
function sparkline(values) {
  const svgNS = "http:" + "//www.w3.org/2000/svg";
  const svg = document.createElementNS(svgNS, "svg");
  svg.setAttribute("viewBox", "0 0 220 72");
  svg.setAttribute("class", "spark");
  if (!values.length) return svg;
  const min = Math.min.apply(null, values);
  const max = Math.max.apply(null, values);
  const span = Math.max(max - min, 1);
  const points = values.map(function (value, index) {
    const x = 10 + index * (200 / Math.max(values.length - 1, 1));
    const y = 62 - ((value - min) / span) * 50;
    return x + "," + y;
  }).join(" ");
  const poly = document.createElementNS(svgNS, "polyline");
  poly.setAttribute("fill", "none");
  poly.setAttribute("stroke", "#0f766e");
  poly.setAttribute("stroke-width", "2");
  poly.setAttribute("points", points);
  svg.appendChild(poly);
  return svg;
}
function paintAnalysis(main) {
  main.appendChild(classSelect());
  const latest = examById(state.examId);
  const info = metrics(latest);
  const cards = document.createElement("div");
  cards.className = "cards";
  [["平均总分", info.average], ["及格率", info.pass_rate], ["优秀率", info.good_rate]].forEach(function (pair) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = "<div class='muted'></div><div class='metric'></div>";
    card.firstChild.textContent = pair[0];
    card.lastChild.textContent = pair[1];
    cards.appendChild(card);
  });
  main.appendChild(cards);
  const table = document.createElement("table");
  table.innerHTML = "<thead><tr><th>考试</th><th>平均</th><th>及格率</th><th>优秀率</th></tr></thead>";
  const body = document.createElement("tbody");
  const averages = [];
  state.data.exams.forEach(function (exam) {
    const rowMetrics = metrics(exam);
    averages.push(Number(rowMetrics.average) || 0);
    const tr = document.createElement("tr");
    tr.innerHTML = "<td></td><td></td><td></td><td></td>";
    tr.children[0].textContent = exam.name;
    tr.children[1].textContent = rowMetrics.average;
    tr.children[2].textContent = rowMetrics.pass_rate;
    tr.children[3].textContent = rowMetrics.good_rate;
    body.appendChild(tr);
  });
  table.appendChild(body);
  main.appendChild(table);
  const trend = document.createElement("div");
  trend.className = "card";
  trend.appendChild(document.createTextNode("总分平均趋势"));
  trend.appendChild(sparkline(averages));
  main.appendChild(trend);
  const watch = attention();
  const box = document.createElement("div");
  box.className = "card";
  const names = {};
  studentsInClass().forEach(function (student) { names[student.id] = displayName(student); });
  box.textContent = "需要关注：退步 " + watch.dropped.map(function (sid) { return names[sid]; }).join("、")
    + "；连续退步 " + watch.streak.map(function (sid) { return names[sid]; }).join("、")
    + "；进步 " + watch.rising.map(function (sid) { return names[sid]; }).join("、");
  main.appendChild(box);
}
function paintComments(main) {
  const watch = attention();
  studentsInClass().forEach(function (student) {
    const card = document.createElement("div");
    card.className = "comment";
    const title = document.createElement("h2");
    title.textContent = displayName(student);
    card.appendChild(title);
    const evidence = document.createElement("p");
    evidence.className = "muted";
    const bits = [];
    if (watch.rising.indexOf(student.id) >= 0) bits.push("最近一次名次上升较明显");
    if (watch.dropped.indexOf(student.id) >= 0) bits.push("最近一次名次下降较明显");
    if (watch.streak.indexOf(student.id) >= 0) bits.push("连续两次回落");
    evidence.textContent = "依据：" + (bits.join("；") || "成绩整体平稳") + "。评语正文不写分数。";
    card.appendChild(evidence);
    const area = document.createElement("textarea");
    area.rows = 4;
    const existing = (state.data.comments || []).find(function (item) { return item.student_id === student.id; });
    area.value = existing ? existing.text : (student.name + "这学期能按约定完成练习。希望寒假把一道错题重新讲给自己听。");
    area.addEventListener("change", function () {
      state.data.comments = state.data.comments || [];
      const found = state.data.comments.find(function (item) { return item.student_id === student.id; });
      if (found) found.text = area.value;
      else state.data.comments.push({ student_id: student.id, text: area.value, reviewed: false });
      saveState();
    });
    card.appendChild(area);
    const copy = document.createElement("button");
    copy.type = "button";
    copy.dataset.action = "copy-prompt";
    copy.dataset.studentId = student.id;
    copy.textContent = "复制评语提示词";
    card.appendChild(copy);
    main.appendChild(card);
  });
}
function screenPages() {
  return state.data.screens && state.data.screens.length ? state.data.screens : [
    { id: "cover", title: "期末表彰", body: "把努力说清楚，把下一步写具体。" },
    { id: "rise", title: "进步之星", body: "这些同学最近一次进步明显。" },
    { id: "honor", title: "光荣榜", body: "总分与单科表现稳定的同学。" },
    { id: "overview", title: "班级成绩概况", body: "平均、及格与优秀只作班级内部对照。" },
    { id: "bands", title: "分数段分布", body: "按得分率看各段人数。" },
    { id: "winter", title: "寒假安排", body: "返校日与每日一小段复习提醒。" }
  ];
}
function paintScreens(main) {
  const grid = document.createElement("div");
  grid.className = "cards";
  screenPages().forEach(function (page, index) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "screen-thumb";
    card.dataset.action = "open-screen";
    card.dataset.index = String(index);
    card.textContent = page.title;
    grid.appendChild(card);
  });
  main.appendChild(grid);
}
function paintData(main) {
  const bar = document.createElement("div");
  bar.className = "toolbar";
  [["export", "导出备份"], ["import", "导入备份"], ["anon", state.anonymize ? "显示姓名" : "只显示学号"]].forEach(function (pair) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.action = pair[0];
    button.textContent = pair[1];
    bar.appendChild(button);
  });
  main.appendChild(bar);
  const note = document.createElement("p");
  note.className = "muted";
  note.textContent = storage() ? "当前写入本机浏览器。" : "本机存储不可用，已退回内存，关闭页面前请导出备份。";
  main.appendChild(note);
  const file = document.createElement("input");
  file.type = "file";
  file.accept = "application/json";
  file.id = "backup-file";
  file.hidden = true;
  file.addEventListener("change", function () {
    const chosen = file.files && file.files[0];
    if (!chosen) return;
    const reader = new FileReader();
    reader.onload = function () {
      state.data = JSON.parse(String(reader.result));
      saveState();
      paint();
    };
    reader.readAsText(chosen);
  });
  main.appendChild(file);
}
function paintStage() {
  const pages = screenPages();
  const page = pages[state.screen] || pages[0];
  const stage = document.getElementById("stage");
  stage.textContent = "";
  const title = document.createElement("h2");
  title.textContent = page.title;
  const body = document.createElement("p");
  body.textContent = page.body || "";
  stage.appendChild(title);
  stage.appendChild(body);
  const names = {};
  studentsInClass().forEach(function (student) { names[student.id] = displayName(student); });
  if (page.id === "rise" || page.title.indexOf("进步") >= 0) {
    const watch = attention();
    const list = document.createElement("p");
    list.textContent = watch.rising.map(function (sid) { return names[sid]; }).join("、") || "本次没有达到进步阈值的同学。";
    stage.appendChild(list);
  }
  if (page.id === "honor" || page.title.indexOf("光荣") >= 0) {
    const exam = examById(state.examId);
    const ranked = Object.keys(ranks(exam)).sort(function (a, b) { return ranks(exam)[a] - ranks(exam)[b]; }).slice(0, 5);
    const list = document.createElement("p");
    list.textContent = ranked.map(function (sid) { return names[sid]; }).join("、") || "暂无光荣榜名单。";
    stage.appendChild(list);
  }
  if (page.id === "overview" || page.title.indexOf("概况") >= 0) {
    const info = metrics(examById(state.examId));
    const list = document.createElement("p");
    list.textContent = "参考 " + info.count + " 人，平均 " + info.average + "，及格率 " + info.pass_rate + "，优秀率 " + info.good_rate + "。";
    stage.appendChild(list);
  }
  if (page.id === "bands" || page.title.indexOf("分数段") >= 0) {
    const exam = examById(state.examId);
    const full = fullTotal(exam) || 1;
    const bands = { "优秀": 0, "及格": 0, "待提高": 0 };
    studentsInClass().forEach(function (student) {
      const total = totalOf(exam, student.id);
      if (total == null) return;
      const pct = total / full * 100;
      if (pct >= 85) bands["优秀"] += 1;
      else if (pct >= 60) bands["及格"] += 1;
      else bands["待提高"] += 1;
    });
    const list = document.createElement("p");
    list.textContent = "优秀 " + bands["优秀"] + " 人，及格 " + bands["及格"] + " 人，待提高 " + bands["待提高"] + " 人。缺考不计入。";
    stage.appendChild(list);
  }
}
function download(filename, text, type) {
  const link = document.createElement("a");
  link.href = "data:" + (type || "text/plain") + ";charset=utf-8," + encodeURIComponent(text);
  link.download = filename;
  link.click();
}
function paint() {
  document.getElementById("school-line").textContent = state.data.school_label + " · " + state.data.term;
  nav();
  const main = document.getElementById("main");
  main.textContent = "";
  const title = document.createElement("h1");
  title.textContent = state.data.title;
  main.appendChild(title);
  if (state.view === "overview") paintOverview(main);
  if (state.view === "entry") paintEntry(main);
  if (state.view === "analysis") paintAnalysis(main);
  if (state.view === "comments") paintComments(main);
  if (state.view === "screens") paintScreens(main);
  if (state.view === "data") paintData(main);
}
document.body.addEventListener("click", function (event) {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const action = button.dataset.action;
  if (action === "view") state.view = button.dataset.view;
  if (action === "class") state.classId = button.dataset.classId;
  if (action === "anon") state.anonymize = !state.anonymize;
  if (action === "csv") {
    const exam = examById(state.examId);
    const subjects = Object.keys(exam.full_scores);
    const lines = [["student_no", "name"].concat(subjects).join(",")];
    studentsInClass().forEach(function (student) {
      const row = exam.scores[student.id] || {};
      lines.push([student.student_no, state.anonymize ? student.student_no : student.name].concat(subjects.map(function (subject) { return row[subject] == null ? "缺" : row[subject]; })).join(","));
    });
    download(exam.id + ".csv", lines.join("\n"), "text/csv");
  }
  if (action === "export") download(SPEC.workbench_id + "-backup.json", JSON.stringify(state.data, null, 2), "application/json");
  if (action === "import") document.getElementById("backup-file").click();
  if (action === "copy-prompt") {
    const student = state.data.students.find(function (item) { return item.id === button.dataset.studentId; });
    const text = "请为" + student.name + "写期末评语。先写具体细节，再提一条期望。不要出现排名和分数。";
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text);
    else window.prompt("复制提示词", text);
  }
  if (action === "open-screen") {
    state.screen = Number(button.dataset.index || 0);
    document.getElementById("stage-wrap").hidden = false;
    document.getElementById("stage-wrap").classList.add("open");
    paintStage();
  }
  if (action === "screen-close") {
    document.getElementById("stage-wrap").classList.remove("open");
    document.getElementById("stage-wrap").hidden = true;
    if (state.playing) { clearInterval(state.playing); state.playing = null; }
  }
  if (action === "screen-next") { state.screen = (state.screen + 1) % screenPages().length; paintStage(); }
  if (action === "screen-prev") { state.screen = (state.screen + screenPages().length - 1) % screenPages().length; paintStage(); }
  if (action === "screen-play") {
    if (state.playing) { clearInterval(state.playing); state.playing = null; }
    else state.playing = setInterval(function () { state.screen = (state.screen + 1) % screenPages().length; paintStage(); }, 8000);
  }
  if (action === "screen-full") {
    const node = document.getElementById("stage-wrap");
    if (node.requestFullscreen) node.requestFullscreen();
  }
  if (action === "screen-png") {
    const canvas = document.createElement("canvas");
    canvas.width = 1920; canvas.height = 1080;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fffdf8";
    ctx.fillRect(0, 0, 1920, 1080);
    ctx.fillStyle = "#1c1917";
    ctx.font = "64px sans-serif";
    ctx.fillText((screenPages()[state.screen] || {}).title || "", 80, 180);
    ctx.font = "32px sans-serif";
    ctx.fillText((screenPages()[state.screen] || {}).body || "", 80, 260);
    const link = document.createElement("a");
    link.href = canvas.toDataURL("image/png");
    link.download = "screen.png";
    link.click();
  }
  paint();
});
document.getElementById("search").addEventListener("input", paint);
document.addEventListener("keydown", function (event) {
  const wrap = document.getElementById("stage-wrap");
  if (wrap.hidden) return;
  if (event.key === "ArrowRight") { state.screen = (state.screen + 1) % screenPages().length; paintStage(); }
  if (event.key === "ArrowLeft") { state.screen = (state.screen + screenPages().length - 1) % screenPages().length; paintStage(); }
  if (event.key === "Escape") { wrap.hidden = true; wrap.classList.remove("open"); }
});
paint();
</script>
</body>
</html>
"""


def render_workbench_html(spec: Dict[str, Any], *, anonymize: bool = False) -> str:
    issues = validate_workbench_spec(spec)
    if issues:
        raise ValueError("工作台规格未通过校验：\n" + "\n".join(issues))
    payload = dict(spec)
    payload["anonymize_default"] = bool(anonymize)
    encoded = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    return _WORKBENCH_TEMPLATE.replace("__TITLE__", html.escape(str(spec["title"]))).replace("__SPEC_JSON__", encoded)


def render_workbench_file(
    spec_path: str | Path,
    output_path: str | Path,
    *,
    anonymize: bool = False,
    allow_audit_fail: bool = False,
) -> Dict[str, Any]:
    spec = load_workbench_spec(spec_path)
    issues = validate_workbench_spec(spec)
    analysis = None
    if not issues:
        analysis = analyze_workbench(spec)
    audit = {"passed": not issues, "issues": issues, "ready_for_school_release": not issues}
    if issues and not allow_audit_fail:
        raise ValueError("工作台规格未通过校验：\n" + "\n".join(issues))
    page = render_workbench_html(spec, anonymize=anonymize)
    if "http://" in page or "https://" in page:
        raise ValueError("工作台页面含有外部链接。")
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(page, encoding="utf-8")
    return {
        "ok": not issues,
        "output": str(destination),
        "workbench_id": spec.get("workbench_id"),
        "audit": audit,
        "analysis": analysis,
        "writes_mastery_state": False,
    }
