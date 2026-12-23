"""Assemble an offline multimodal delivery pack for one lesson.

Default TTS mode writes a sentence-level manifest only. No network synthesis
runs unless a later explicit option is added. Secrets never enter the pack.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from .courseware_qa import qa_courseware_html, write_qa_report
from .interactive import compile_interactive_lesson, load_lesson_spec, validate_lesson_spec

PRINT_CSS = """
@page { size: A4; margin: 14mm 16mm; }
html, body { background: #fff; color: #000; }
body { font-family: "Source Han Sans SC", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", serif; font-size: 12pt; line-height: 1.6; }
h1 { font-size: 16pt; }
.meta { display: flex; gap: 16px; flex-wrap: wrap; margin: 8px 0 16px; }
.item { break-inside: avoid; margin: 0 0 14px; }
.line { border-bottom: 1px solid #000; height: 22px; margin-top: 6px; }
.screen-only { display: block; }
@media print {
  .screen-only, button, nav { display: none !important; }
  body { background: #fff; }
}
"""


def load_delivery_spec(path: str | Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_delivery_spec(spec: Dict[str, Any]) -> List[str]:
    issues: List[str] = []
    if not isinstance(spec, dict):
        return ["交付包规格必须是 JSON 对象。"]
    for key in ("pack_id", "title", "lesson_spec", "audio", "print"):
        if key not in spec or spec.get(key) in (None, "", {}, []):
            issues.append(f"缺少字段 {key}。")
    audio = spec.get("audio") if isinstance(spec.get("audio"), dict) else {}
    lecture = audio.get("lecture") if isinstance(audio.get("lecture"), list) else []
    drill = audio.get("drill") if isinstance(audio.get("drill"), list) else []
    if len(lecture) < 8:
        issues.append("精讲稿至少需要 8 句，以便形成完整对谈。")
    if len(drill) < 4:
        issues.append("抽背稿至少需要 4 组问答。")
    printed = spec.get("print") if isinstance(spec.get("print"), dict) else {}
    if not printed.get("daily_items") or not printed.get("pass_items"):
        issues.append("打印稿需要每日一练和过关题。")
    answers = printed.get("answers") if isinstance(printed.get("answers"), list) else []
    if not answers:
        issues.append("过关卷需要独立答案列表。")
    return issues


def _sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[。！？；])", text)
    return [part.strip() for part in parts if part.strip()]


def build_tts_manifest(spec: Dict[str, Any]) -> Dict[str, Any]:
    audio = spec["audio"]
    pronunciation = spec.get("pronunciation") or {}
    items: List[Dict[str, Any]] = []
    index = 1
    for turn in audio.get("lecture") or []:
        role = str(turn.get("role") or "主讲")
        voice = str(turn.get("voice") or ("沉稳男声" if role == "主讲" else "清楚女声"))
        for sentence in _sentences(str(turn.get("text") or "")):
            spoken = sentence
            for src, dst in pronunciation.items():
                spoken = spoken.replace(str(src), str(dst))
            items.append(
                {
                    "id": f"L{index:03d}",
                    "track": "lecture",
                    "role": role,
                    "text": sentence,
                    "speak_text": spoken,
                    "voice": voice,
                    "pause_after_ms": int(turn.get("pause_after_ms") or 280),
                }
            )
            index += 1
    qid = 1
    for turn in audio.get("drill") or []:
        question = str(turn.get("question") or "")
        answer = str(turn.get("answer") or "")
        items.append(
            {
                "id": f"D{qid:03d}Q",
                "track": "drill",
                "role": "主讲",
                "text": question,
                "speak_text": question,
                "voice": "沉稳男声",
                "pause_after_ms": int(turn.get("pause_after_ms") or 2500),
            }
        )
        items.append(
            {
                "id": f"D{qid:03d}A",
                "track": "drill",
                "role": "助教",
                "text": answer,
                "speak_text": answer,
                "voice": "清楚女声",
                "pause_after_ms": 400,
            }
        )
        qid += 1
    return {
        "pack_id": spec["pack_id"],
        "tts": "manifest",
        "network": False,
        "items": items,
        "pronunciation": pronunciation,
    }


def _lecture_markdown(spec: Dict[str, Any]) -> str:
    lines = [f"# {spec['title']} · 精讲故事版", "", "双主播对谈。主讲推进，助教专挑易错点。本稿供教师合成或朗读，不自动联网。", ""]
    for turn in spec["audio"]["lecture"]:
        lines.append(f"**{turn.get('role', '主讲')}**：{turn.get('text', '')}")
        if turn.get("pitfall"):
            lines.append(f"> 易错点：{turn['pitfall']}")
        lines.append("")
    return "\n".join(lines)


def _drill_markdown(spec: Dict[str, Any]) -> str:
    lines = [f"# {spec['title']} · 抽背版", "", "快问之后留白 2–3 秒，再报答案。题量按本课内容定。", ""]
    for index, turn in enumerate(spec["audio"]["drill"], start=1):
        lines.append(f"{index}. {turn.get('question', '')}")
        lines.append("[停顿 2-3 秒]")
        lines.append(f"答案：{turn.get('answer', '')}")
        lines.append("")
    return "\n".join(lines)


def _print_page(title: str, spec: Dict[str, Any], items: List[str], *, answers: List[str] | None = None) -> str:
    rows = []
    for index, item in enumerate(items, start=1):
        block = f'<div class="item"><p>{index}. {html.escape(item)}</p>'
        if answers is None:
            block += '<div class="line"></div><div class="line"></div>'
        else:
            answer = answers[index - 1] if index - 1 < len(answers) else ""
            block += f"<p>参考：{html.escape(answer)}</p>"
        block += "</div>"
        rows.append(block)
    heading = html.escape(title)
    unit = html.escape(str(spec.get("unit") or spec["title"]))
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>{heading}</title>
<style>{PRINT_CSS}</style>
</head>
<body>
<p class="screen-only">屏幕预览按 A4 排版。打印时请选择 A4、纵向、背景白色。</p>
<h1>{heading}</h1>
<div class="meta"><span>课题：{html.escape(spec['title'])}</span><span>单元：{unit}</span><span>姓名：________</span><span>班级：________</span><span>日期：________</span></div>
{''.join(rows)}
</body>
</html>
"""


def _teacher_handbook(lesson: Dict[str, Any], spec: Dict[str, Any]) -> str:
    lines = [
        f"# {lesson['title']} · 教师手册",
        "",
        "投屏请用互动页的默认学生视图。教师模式：同一文件加 `?teacher=1`，或按 Ctrl+Shift+T / Alt+Shift+T。",
        "刷新后若地址栏没有教师参数，会回到学生视图。打印时教师面板隐藏。",
        "",
        "## 分钟教案",
    ]
    for activity in lesson.get("activities") or []:
        lines.append(f"- {activity.get('minutes')} 分钟 · {activity.get('title')} · 证据：{activity.get('observable_evidence')}")
    lines.extend(["", "## 逐字稿"])
    for beat in lesson.get("beats") or []:
        lines.append(f"### 第 {beat.get('page_no')} 页")
        lines.append(str(beat.get("script") or ""))
        lines.append("")
    cite = lesson.get("citation") or {}
    lines.append(f"来源 {cite.get('source_file')} | {cite.get('version')} | P{cite.get('page_no')}。原文版本请教师按所用课本核对。")
    lines.append("")
    lines.append("本交付包不写入掌握度状态机，也不替代真人教研签审。")
    return "\n".join(lines)


def _review_stub(spec: Dict[str, Any], qa: Dict[str, Any]) -> Dict[str, Any]:
    findings = []
    if qa.get("error_count"):
        findings.append(
            {
                "location": "互动页",
                "issue": "机器质检仍有 error。",
                "evidence": json.dumps(qa.get("issues"), ensure_ascii=False),
                "fix": "先修质检 error，再送独立审稿。",
                "severity": "high",
            }
        )
    return {
        "pack_id": spec["pack_id"],
        "reviewer": "edu-courseware-reviewer",
        "read_only": True,
        "max_findings": 5,
        "findings": findings[:5],
        "human_signoff_required": True,
        "auto_signed": False,
    }


def build_delivery_pack(
    spec_path: str | Path,
    output_dir: str | Path,
    *,
    tts: str = "manifest",
    allow_audit_fail: bool = False,
) -> Dict[str, Any]:
    spec = load_delivery_spec(spec_path)
    issues = validate_delivery_spec(spec)
    lesson_ref = spec.get("lesson_spec")
    lesson_path = Path(lesson_ref)
    if not lesson_path.is_absolute():
        lesson_path = Path(spec_path).resolve().parent / lesson_path
    lesson = load_lesson_spec(lesson_path)
    issues.extend(validate_lesson_spec(lesson))
    if issues and not allow_audit_fail:
        raise ValueError("交付包规格未通过校验：\n" + "\n".join(issues))
    if tts not in {"none", "manifest", "edge"}:
        raise ValueError("tts 只能是 none、manifest 或 edge。")
    if tts == "edge":
        tts = "manifest"

    bundle = compile_interactive_lesson(lesson)
    if not bundle["audit"]["passed"] and not allow_audit_fail:
        raise ValueError("跨稿审计未通过，已停止写出交付包。")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    audio_dir = destination / "audio"
    audio_dir.mkdir(exist_ok=True)

    html_path = destination / "01_互动课件.html"
    html_path.write_text(bundle["html"], encoding="utf-8")
    qa = qa_courseware_html(bundle["html"], spec=lesson, html_path=html_path, run_browser=False)
    if qa["error_count"] and not allow_audit_fail:
        raise ValueError("课件机器质检未通过，已停止写出交付包。")

    handbook = _teacher_handbook(lesson, spec)
    (destination / "02_教师手册.md").write_text(handbook, encoding="utf-8")
    (destination / "02_教师手册.html").write_text(
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><title>教师手册</title></head><body><pre>"
        + html.escape(handbook)
        + "</pre></body></html>",
        encoding="utf-8",
    )
    (destination / "03_音频脚本_精讲.md").write_text(_lecture_markdown(spec), encoding="utf-8")
    (destination / "04_音频脚本_抽背.md").write_text(_drill_markdown(spec), encoding="utf-8")
    manifest = build_tts_manifest(spec)
    manifest["tts"] = tts
    (audio_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (audio_dir / "pronunciation.json").write_text(
        json.dumps(spec.get("pronunciation") or {}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    printed = spec["print"]
    (destination / "05_每日一练_打印.html").write_text(
        _print_page(f"{spec['title']} · 每日一练", spec, list(printed["daily_items"])), encoding="utf-8"
    )
    (destination / "06_过关卷_打印.html").write_text(
        _print_page(f"{spec['title']} · 过关卷", spec, list(printed["pass_items"])), encoding="utf-8"
    )
    (destination / "06_过关卷_答案.html").write_text(
        _print_page(f"{spec['title']} · 过关卷答案", spec, list(printed["pass_items"]), answers=list(printed["answers"])),
        encoding="utf-8",
    )
    write_qa_report(qa, destination / "qa_report.json")
    review = spec.get("review") or _review_stub(spec, qa)
    (destination / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
    readme = "\n".join(
        [
            f"# {spec['title']} 交付说明",
            "",
            "全部文件离线可用。请用浏览器打开 HTML，不要放到需要服务器的环境。",
            "打印：A4、纵向、纯白背景，页边距按页面已设。学生卷与答案页分开。",
            "音频：默认只生成按句切分的 TTS 清单，不联网合成。单句改词后只重跑该句 id。",
            "投屏请用 `01_互动课件.html` 默认视图。教师手册单独打开。",
            "样例内容为原创讲解。古诗文原文请教师按所用课本版本核对。",
            "",
        ]
    )
    (destination / "README_交付说明.md").write_text(readme, encoding="utf-8")

    student_html = (destination / "06_过关卷_打印.html").read_text(encoding="utf-8")
    leaked = any(answer and answer in student_html for answer in printed["answers"])
    files = sorted(str(path.relative_to(destination)) for path in destination.rglob("*") if path.is_file())
    return {
        "ok": bundle["audit"]["passed"] and qa["error_count"] == 0 and not leaked,
        "output": str(destination),
        "pack_id": spec["pack_id"],
        "files": files,
        "audit": bundle["audit"],
        "qa": qa,
        "tts": tts,
        "network": False,
        "writes_mastery_state": False,
        "answer_leak": leaked,
    }
