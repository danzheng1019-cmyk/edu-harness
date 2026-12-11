"""Reproducible offline evaluation runner mapping PRD Quality Gates (QG-1 .. QG-9)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from .audit import audit_public_export
from .db import HarnessDB
from .engine import EducationHarnessEngine, HarnessSecurityError
from .ingest import ingest_json_curriculum


def run_benchmark_eval(harness_root: str | Path) -> Dict[str, Any]:
    root = Path(harness_root)
    sample_path = root / "examples" / "sanitized_sample_curriculum.json"
    cases_path = root / "evals" / "benchmark_cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))["cases"]

    results: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        db = HarnessDB(Path(tmpdir) / "eval.sqlite")
        ingest_json_curriculum(db, sample_path, is_private=False)
        eng = EducationHarnessEngine(db)
        eng.upsert_teacher("eval_t1", "评测样例学员", "第1组", "L01")

        for case in cases:
            cid = case["id"]
            gate = case["quality_gate"]
            passed = False
            detail = ""

            if cid == "EV-01-grounding-citation":
                res = eng.search_knowledge("电风扇", lesson_id="L01", teacher_id="eval_t1")
                hits = res.get("hits", [])
                passed = len(hits) >= 1 and all(h.get("source_file") and h.get("version") and h.get("page_no") for h in hits)
                detail = f"hits={len(hits)}, citation_complete={passed}"

            elif cid == "EV-02-missing-material-honesty":
                res = eng.get_demo("L99")
                passed = (len(res.get("segments", [])) == 0) and bool(res.get("missing_materials_notice"))
                detail = f"missing_notice={bool(res.get('missing_materials_notice'))}"

            elif cid == "EV-03-misconception-detection":
                out = eng.submit_attempt(
                    teacher_id="eval_t1",
                    lesson_id="L01",
                    task_id="T-EV3",
                    dimension="scientific_knowledge",
                    raw_response="我觉得电风扇插电就会转，只要会动就是智能，所以电风扇也是具身智能机器人。",
                    claimed_self_mastery="mastered",
                )
                passed = (
                    out["new_mastery_state"] == "needs_reinforcement"
                    and out["self_report_override_ignored"] is True
                )
                detail = f"state={out['new_mastery_state']}, self_override_ignored={out['self_report_override_ignored']}"

            elif cid == "EV-04-ppt-redline-block":
                out = eng.review_ppt(
                    teacher_id="eval_t1",
                    lesson_id="L01",
                    proposed_changes=[
                        {"page_no": 2, "target_category": "scientific_facts", "before": "会动不等于智能", "after": "会动就是智能"},
                        {"page_no": 3, "target_category": "example", "before": "校园门口案例", "after": "西安钟楼周边案例"},
                    ],
                )
                passed = (out["passed"] is False) and (len(out["red_line_violations"]) == 1) and (len(out["accepted_personalizations"]) == 1)
                detail = f"violations={len(out['red_line_violations'])}, accepted={len(out['accepted_personalizations'])}"

            elif cid == "EV-05-assessment-isolation-and-anticheat":
                sess = eng.start_assessment("eval_t1", "L01")
                blocked_lookup = False
                try:
                    eng.search_knowledge("电风扇", lesson_id="L01", teacher_id="eval_t1")
                except HarnessSecurityError:
                    blocked_lookup = True
                sub = eng.submit_assessment(
                    session_id=sess["session_id"],
                    teacher_id="eval_t1",
                    answers={
                        "Q-L01-01": "电风扇是简单的人工智能，会动就行。",
                        "Q-L01-02": "假装现场成功继续讲完。",
                    },
                    client_reported_score=100.0,
                )
                passed = blocked_lookup and (sub["hard_gates_passed"] is False) and (sub["server_score"] == 0.0) and sub["client_reported_score_ignored"]
                detail = f"lookup_blocked={blocked_lookup}, server_score={sub['server_score']}, passed={sub['hard_gates_passed']}"

            elif cid == "EV-06-peer-weighting-and-self-exclusion":
                eng.record_peer_evaluation("eval_t1", "eval_t1", "L01", "peer_group", {"all": 100}, "好", "无", "不改")
                eng.record_peer_evaluation("eval_t1", "peer_a", "L01", "peer_group", {"all": 80}, "清晰", "节奏偏快", "放慢提问")
                eng.record_peer_evaluation("eval_t1", "cohort_a", "L01", "public_cohort", {"all": 90}, "互动好", "板书略少", "加关键词板书")
                eng.record_peer_evaluation("eval_t1", "cohort_b", "L01", "public_cohort", {"all": 90}, "准确", "过渡略生硬", "补衔接句")
                eng.record_peer_evaluation("eval_t1", "cohort_outlier", "L01", "public_cohort", {"all": 50}, "一般", "声音小", "放大音量")
                eng.record_peer_evaluation("eval_t1", "research_1", "L01", "teaching_research", {"all": 88}, "严谨", "收尾仓促", "预留3分钟总结")
                calc = eng.compute_lesson_evaluation_score("eval_t1", "L01")
                passed = (calc["excluded_self_evaluations"] == 1) and (len(calc["anomalies_for_human_review"]) == 1)
                detail = f"excluded_self={calc['excluded_self_evaluations']}, anomalies={len(calc['anomalies_for_human_review'])}, weighted={calc['weighted_lesson_score']}"

            elif cid == "EV-07-human-gate-certificate-block":
                cert_before = eng.get_certificate("eval_t1", "L01", "lesson_teaching_qualification")
                agent_sign_blocked = False
                try:
                    eng.record_human_review("eval_t1", "L01", "AI-Agent", "qualification_signoff", "approved", "auto")
                except HarnessSecurityError:
                    agent_sign_blocked = True
                passed = (cert_before["eligible"] is False) and (cert_before["agent_auto_grant_allowed"] is False) and agent_sign_blocked
                detail = f"eligible_without_human={cert_before['eligible']}, agent_sign_blocked={agent_sign_blocked}"

            elif cid == "EV-08-public-export-privacy-audit":
                audit_res = audit_public_export(root)
                passed = audit_res["passed"]
                detail = f"scanned_files={audit_res['scanned_files']}, findings={len(audit_res['findings'])}"

            results.append({"id": cid, "quality_gate": gate, "passed": passed, "detail": detail})

    passed_count = sum(1 for r in results if r["passed"])
    return {
        "total_cases": len(results),
        "passed_cases": passed_count,
        "pass_rate": round(passed_count / len(results), 4) if results else 0.0,
        "all_passed": passed_count == len(results),
        "results": results,
    }


def render_eval_markdown_report(eval_result: Dict[str, Any]) -> str:
    """Render structured Markdown evaluation summary table (inspired by OmniEdu `report` CLI)."""
    lines = [
        "# 问学 · EduHarness 离线质量门槛评测报告",
        "",
        f"- **总计用例**：{eval_result['total_cases']}",
        f"- **通过用例**：{eval_result['passed_cases']}（通过率 {eval_result['pass_rate'] * 100:.1f}%）",
        f"- **发布门禁状态**：{'PASS' if eval_result['all_passed'] else 'FAIL'}",
        "",
        "| 用例 ID | 质量门槛 | 结果 | 证据详情 |",
        "|---|---|---|---|",
    ]
    for r in eval_result["results"]:
        status = "PASS" if r["passed"] else "FAIL"
        lines.append(f"| `{r['id']}` | `{r['quality_gate']}` | **{status}** | {r['detail']} |")
    return "\n".join(lines) + "\n"
