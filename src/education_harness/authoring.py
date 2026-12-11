"""Full-Lifecycle Courseware Authoring Harness (全套教学资料生产与跨稿一致性引擎).

Validates and aligns the complete 6-artifact lesson package:
1. Instructional Design (教学设计)
2. Tabular Lesson Plan (表格式授课教案, with minute-by-minute time budget)
3. Slide Deck & Speaker Notes (PPT 课件屏显 + 讲者备注 + 红线保护)
4. Full Verbatim Script (完整逐字稿)
5. Student Worksheet (学生学习单)
6. Operations Manual & Unit Guide (设备与资源操作手册 / 单元指南)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

INTERNAL_LEAK_MARKERS = [
    "二审修订稿",
    "内部复核通过",
    "AI制作说明",
    "送审状态",
    "历史版本沿革",
    "仅供内部审阅",
]

MISCONCEPTION_REDLINES = [
    "会动就是智能",
    "电风扇也是人工智能",
    "让学生自由操控真机",
    "假装现场演示成功",
    "跳过安全检查",
]


def _has_unnegated_redline(text: str, phrase: str) -> bool:
    neg_before = ("不是", "并非", "不等于", "不能", "绝不", "不要", "不可", "禁止", "不得", "反驳", "纠正", "破除")
    neg_after = ("是错", "的误区", "错误观点", "不成立")
    start = 0
    while True:
        idx = text.find(phrase, start)
        if idx == -1:
            return False
        bw = text[max(0, idx - 14):idx]
        aw = text[idx + len(phrase):idx + len(phrase) + 8]
        if not any(c in bw for c in neg_before) and not any(c in aw for c in neg_after):
            return True
        start = idx + len(phrase)


def audit_courseware_package(package: Dict[str, Any]) -> Dict[str, Any]:
    """Run cross-document consistency, pacing, red-line, scrubbing, and bilingual term checks."""
    issues: List[Dict[str, str]] = []
    checks_passed: List[str] = []

    target_minutes = int(package.get("target_duration_minutes", 40))
    design = package.get("instructional_design") or {}
    lesson_plan = package.get("lesson_plan") or {}
    slides = package.get("slides") or []
    transcript_pages = package.get("transcript_pages") or []
    worksheet = package.get("worksheet") or {}
    operations_manual = package.get("operations_manual") or {}
    bilingual_terms = package.get("bilingual_glossary") or []

    # 1. Objective -> Activity -> Observable Evidence alignment
    objectives = design.get("learning_objectives") or []
    activities = lesson_plan.get("activities") or []
    if not objectives:
        issues.append({"rule": "missing_objectives", "severity": "HIGH", "detail": "教学设计缺少可观察的学习目标。"})
    if not activities:
        issues.append({"rule": "missing_activities", "severity": "HIGH", "detail": "表格式教案缺少教学活动步骤。"})
    else:
        missing_ev = [a.get("title", f"#{i+1}") for i, a in enumerate(activities) if not (a.get("observable_evidence") or "").strip()]
        if missing_ev:
            issues.append({
                "rule": "activity_missing_evidence",
                "severity": "HIGH",
                "detail": f"以下教学活动缺少可观察学习证据：{', '.join(missing_ev)}",
            })
        else:
            checks_passed.append(f"目标—活动—证据对齐通过（{len(objectives)} 项学习目标，{len(activities)} 项活动均含可观察证据）。")

    # 2. Minute-by-minute time budget validation
    total_minutes = sum(int(a.get("minutes", 0)) for a in activities)
    if activities and abs(total_minutes - target_minutes) > 2:
        issues.append({
            "rule": "time_budget_mismatch",
            "severity": "MEDIUM",
            "detail": f"教案活动总时长为 {total_minutes} 分钟，偏离目标课时 {target_minutes} 分钟（容差 ±2 分钟）。",
        })
    elif activities:
        checks_passed.append(f"课时预算校验通过（合计 {total_minutes} / 目标 {target_minutes} 分钟）。")

    # 3. Slides <-> Speaker Notes <-> Full Verbatim Transcript page alignment
    if not slides:
        issues.append({"rule": "missing_slides", "severity": "HIGH", "detail": "PPT 课件页面为空。"})
    else:
        empty_notes = [s.get("page_no", i + 1) for i, s in enumerate(slides) if not (s.get("speaker_notes") or "").strip()]
        if empty_notes:
            issues.append({
                "rule": "empty_speaker_notes",
                "severity": "MEDIUM",
                "detail": f"PPT 第 {empty_notes} 页缺少讲者备注，未与逐字稿同步。",
            })
        if len(transcript_pages) != len(slides):
            issues.append({
                "rule": "slide_transcript_count_mismatch",
                "severity": "HIGH",
                "detail": f"PPT 页数（{len(slides)}）与完整逐字稿分段数（{len(transcript_pages)}）不一致。",
            })
        else:
            checks_passed.append(f"PPT 屏显、讲者备注与完整逐字稿逐页同步校验通过（共 {len(slides)} 页）。")

    # 4. Student Worksheet independence & writing space check
    ws_tasks = worksheet.get("student_tasks") or []
    if not ws_tasks:
        issues.append({"rule": "missing_worksheet_tasks", "severity": "MEDIUM", "detail": "学生学习单缺少学生独立记录任务。"})
    elif worksheet.get("contains_teacher_script_table"):
        issues.append({"rule": "teacher_table_leaked_to_worksheet", "severity": "HIGH", "detail": "学生学习单不得混入教师备课长表。"})
    else:
        checks_passed.append(f"学生学习单独立性校验通过（{len(ws_tasks)} 项学生活动记录）。")

    # 5. Operations manual safety & offline fallback check
    if not operations_manual.get("safety_checklist") or not operations_manual.get("offline_fallback"):
        issues.append({
            "rule": "incomplete_operations_manual",
            "severity": "HIGH",
            "detail": "设备与资源操作手册必须同时包含安全检查清单与离线备用方案。",
        })
    else:
        checks_passed.append("设备安全检查清单与离线备用方案完备。")

    # 6. Scientific/safety red-line + external-release scrubbing check across all text
    all_texts: List[str] = []
    for s in slides:
        all_texts.append(str(s.get("screen_text", "")))
        all_texts.append(str(s.get("speaker_notes", "")))
    all_texts.extend(str(tp.get("script", "")) for tp in transcript_pages)
    all_texts.extend(str(o) for o in objectives)
    combined = "\n".join(all_texts)

    for marker in INTERNAL_LEAK_MARKERS:
        if marker in combined:
            issues.append({
                "rule": "internal_review_text_leak",
                "severity": "HIGH",
                "detail": f"对外教学正文检出内部制作/审阅残留词：'{marker}'，须执行外发清洗。",
            })

    for redline in MISCONCEPTION_REDLINES:
        if _has_unnegated_redline(combined, redline):
            issues.append({
                "rule": "scientific_or_safety_redline_violation",
                "severity": "HIGH",
                "detail": f"教学正文触发科学或安全红线表述：'{redline}'。",
            })

    # 7. Bilingual / CLIL glossary check (if multilingual mode is active)
    if bilingual_terms:
        missing_terms = [
            f"{bt.get('source_term')} / {bt.get('target_term')}"
            for bt in bilingual_terms
            if bt.get("source_term") not in combined and bt.get("target_term") not in combined
        ]
        if missing_terms:
            issues.append({
                "rule": "bilingual_glossary_unused",
                "severity": "LOW",
                "detail": f"双语术语表中有术语未在课件或逐字稿中落地：{', '.join(missing_terms)}",
            })
        else:
            checks_passed.append(f"多语言/双语 CLIL 术语对齐通过（{len(bilingual_terms)} 个核心术语）。")

    high_issues = [i for i in issues if i["severity"] == "HIGH"]
    return {
        "lesson_title": package.get("lesson_title", "未命名课时"),
        "locale": package.get("locale", "zh-CN"),
        "passed": len(high_issues) == 0,
        "ready_for_school_release": len(issues) == 0,
        "high_severity_count": len(high_issues),
        "total_issues": len(issues),
        "checks_passed": checks_passed,
        "issues": issues,
    }


def sample_authoring_package() -> Dict[str, Any]:
    """Synthetic public lesson package demonstrating all 6 synchronized artifacts (zero private IP)."""
    return {
        "lesson_title": "示例课：观察身边的智能伙伴（公开脱敏全套六件套样板）",
        "locale": "zh-CN",
        "target_locale": "en-US",
        "target_duration_minutes": 40,
        "instructional_design": {
            "grade_or_audience": "K12 小学中段（可扩展至全学段及双语 CLIL 课堂）",
            "learning_objectives": [
                "能用可观察证据区分普通开关设备、屏幕 AI 与具身智能伙伴。",
                "能说出人类在设计、核验与课堂安全中的人的责任。",
            ],
            "key_points": ["区分会动与智能", "感知—判断—行动—证据链"],
        },
        "lesson_plan": {
            "activities": [
                {"title": "1. 静默观察与预测", "minutes": 8, "observable_evidence": "学生写出1条观察预测卡"},
                {"title": "2. 三类设备实证对比", "minutes": 14, "observable_evidence": "学生用对比表说明电风扇不是具身智能"},
                {"title": "3. 人机安全与离线核验", "minutes": 10, "observable_evidence": "学生复述1米安全距离并标注离线回放来源"},
                {"title": "4. 双语关键词小结与迁移", "minutes": 8, "observable_evidence": "学生完成新场景分类并说出人的责任"},
            ]
        },
        "slides": [
            {
                "page_no": 1,
                "screen_text": "观察身边的智能伙伴 · 先看再猜（Observable Evidence）",
                "speaker_notes": "先保持教具安静，请学生观察外形并提出预测，强调可观察证据。",
            },
            {
                "page_no": 2,
                "screen_text": "电风扇会转，它是具身智能（Embodied Intelligence）吗？",
                "speaker_notes": "引导学生用对比实验纠正‘会动就是智能’的误区，说明感知、判断与行动。",
            },
            {
                "page_no": 3,
                "screen_text": "安全边界与人的责任（Human Responsibility）",
                "speaker_notes": "明确教师操控设备、保持1米安全距离；若切换离线视频须如实标明来源。",
            },
        ],
        "transcript_pages": [
            {"page_no": 1, "script": "同学们，请先不要急着猜答案，我们用可观察证据记录你看到的现象。"},
            {"page_no": 2, "script": "刚才有同学问电风扇会摇头是不是智能？我们通过实验来破除‘会动就是智能’的误区，认识真正的具身智能。"},
            {"page_no": 3, "script": "无论技术多强，核验结果与保障安全都是人的责任；离线备用视频要如实告诉大家来源。"},
        ],
        "worksheet": {
            "contains_teacher_script_table": False,
            "student_tasks": [
                "任务1：写下你对讲台设备的1个观察发现",
                "任务2：画勾区分普通开关设备、屏幕AI、具身智能并写1条理由",
                "任务3：写下1条保护教室安全的约定",
            ],
        },
        "operations_manual": {
            "safety_checklist": ["划定1米安全区", "检查电量与急停开关", "教师全程掌握物理遥控"],
            "offline_fallback": ["提前缓存本地对比视频", "切换时口头并板书注明‘离线录像’"],
        },
        "bilingual_glossary": [
            {"source_term": "具身智能", "target_term": "Embodied Intelligence"},
            {"source_term": "可观察证据", "target_term": "Observable Evidence"},
            {"source_term": "人的责任", "target_term": "Human Responsibility"},
        ],
    }
