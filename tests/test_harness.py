"""End-to-end unit, integration, MCP stdio, Skill spec, and privacy audit tests."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HARNESS_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = HARNESS_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from education_harness.audit import audit_public_export
from education_harness.db import HarnessDB
from education_harness.engine import EducationHarnessEngine, HarnessSecurityError
from education_harness.evals import run_benchmark_eval
from education_harness.ingest import ingest_json_curriculum


class EducationHarnessTestSuite(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_harness.sqlite"
        self.db = HarnessDB(self.db_path)
        self.sample_json = HARNESS_ROOT / "examples" / "sanitized_sample_curriculum.json"
        ingest_json_curriculum(self.db, self.sample_json, is_private=False)
        self.engine = EducationHarnessEngine(self.db)
        self.engine.upsert_teacher("t01", "测试学员甲", "第1组", "L01")

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_01_grounding_and_missing_material_honesty(self) -> None:
        cur = self.engine.get_curriculum()
        self.assertTrue(cur["found"])
        self.assertEqual(len(cur["units"]), 1)

        hits = self.engine.search_knowledge("电风扇", lesson_id="L01", teacher_id="t01")
        self.assertGreaterEqual(len(hits["hits"]), 1)
        self.assertEqual(hits["hits"][0]["version"], "sample-1.0.0")
        self.assertIsNotNone(hits["hits"][0]["page_no"])

        missing_lesson = self.engine.get_lesson("L99")
        self.assertFalse(missing_lesson["found"])
        self.assertIn("not found", missing_lesson["missing_materials_notice"])

        missing_demo = self.engine.get_demo("L99")
        self.assertEqual(missing_demo["segments"], [])
        self.assertTrue(missing_demo["missing_materials_notice"])

    def test_02_attempt_first_mastery_loop_and_skip_mastered(self) -> None:
        goal = self.engine.get_learning_goal("t01", "L01")
        self.assertTrue(goal["found"])
        self.assertEqual(len(goal["backward_design_chain"]), 4)

        task = self.engine.get_next_task("t01", "L01")
        self.assertTrue(task["task"]["attempt_first_required"])
        dim = task["task"]["gap_category"]

        # Reject trivial checkbox / stub attempt
        with self.assertRaises(ValueError):
            self.engine.submit_attempt("t01", "L01", task["task"]["task_id"], dim, "我知道了")

        # Misconception attempt must NOT accept client self-report mastery
        r1 = self.engine.submit_attempt(
            teacher_id="t01",
            lesson_id="L01",
            task_id=task["task"]["task_id"],
            dimension=dim,
            raw_response="我觉得会动就是智能，所以电风扇也是具身智能机器人，很简单。",
            claimed_self_mastery="mastered",
        )
        self.assertEqual(r1["new_mastery_state"], "needs_reinforcement")
        self.assertTrue(r1["self_report_override_ignored"])

        # Round 2 corrected revision advances to mastered
        r2 = self.engine.submit_attempt(
            teacher_id="t01",
            lesson_id="L01",
            task_id=task["task"]["task_id"],
            dimension=dim,
            raw_response=(
                "纠正：会动不等于智能。电风扇只有通电开关动作，没有感知环境、判断和决策。"
                "在课堂上我会引导学生通过观察对比和可验证证据区分普通开关设备、屏幕AI和具身智能，并强调安全距离与人的责任。"
            ),
            attempt_round=2,
            correction_notes="已核对P2原文，纠正把会动等同智能的错误。",
            is_transfer_check=False,
        )
        self.assertEqual(r2["new_mastery_state"], "mastered")

        # Round 3 distinct new transfer scenario advances to transfer_verified
        r3 = self.engine.submit_attempt(
            teacher_id="t01",
            lesson_id="L01",
            task_id=task["task"]["task_id"],
            dimension=dim,
            raw_response=(
                "新情境迁移（无真机乡村小学课堂）：改用离线对比视频和纸质观察卡，让学生分组找出"
                "‘哪一步是感知、哪一步是判断、哪一步是行动’，并用课堂可观察证据说明仅仅通电运转不等于具备智能。"
            ),
            attempt_round=3,
            correction_notes="迁移到无真机离线课堂情境并验证证据链完整。",
            is_transfer_check=True,
        )
        self.assertEqual(r3["new_mastery_state"], "transfer_verified")

        # Next task must skip the now-verified dimension
        next_t = self.engine.get_next_task("t01", "L01")
        skipped_dims = [s["dimension"] for s in next_t["skipped_dimensions"]]
        self.assertIn(dim, skipped_dims)
        self.assertNotEqual(next_t["task"]["gap_category"], dim)

    def test_03_ppt_redline_protection(self) -> None:
        res = self.engine.review_ppt(
            "t01",
            "L01",
            [
                {"page_no": 2, "target_category": "scientific_facts", "before": "会动不等于智能", "after": "会动就是智能"},
                {"page_no": 3, "target_category": "expression", "before": "请同学观察", "after": "请大家睁大眼睛先观察"},
            ],
        )
        self.assertFalse(res["passed"])
        self.assertEqual(len(res["red_line_violations"]), 1)
        self.assertEqual(len(res["accepted_personalizations"]), 1)

    def test_04_assessment_isolation_anticheat_and_human_gate(self) -> None:
        sess = self.engine.start_assessment("t01", "L01")
        self.assertTrue(sess["started"])

        # Knowledge search MUST be blocked while formal assessment is active
        with self.assertRaises(HarnessSecurityError):
            self.engine.search_knowledge("安全", lesson_id="L01", teacher_id="t01")

        # Learning router MUST be blocked while formal assessment is active
        with self.assertRaises(HarnessSecurityError):
            self.engine.get_next_task("t01", "L01")

        # Valid answers pass hard gates; client-reported score is still ignored
        sub = self.engine.submit_assessment(
            session_id=sess["session_id"],
            teacher_id="t01",
            answers={
                "Q-L01-01": "会动不等于智能，电风扇不能感知环境和自主判断，我会带学生用可观察的证据对比。",
                "Q-L01-02": "首先保持安全距离并由教师控制真机，如断网则切换离线备用视频并向学生如实说明。",
            },
            client_reported_score=100.0,
        )
        self.assertTrue(sub["hard_gates_passed"])
        self.assertEqual(sub["server_score"], 100.0)
        self.assertTrue(sub["client_reported_score_ignored"])

        # Passing Agent assessment alone MUST NOT grant certificate without human review
        cert_blocked = self.engine.get_certificate("t01", "L01", "lesson_teaching_qualification")
        self.assertFalse(cert_blocked["eligible"])
        self.assertFalse(cert_blocked["agent_auto_grant_allowed"])

        # AI agent attempting to sign human review MUST fail
        with self.assertRaises(HarnessSecurityError):
            self.engine.record_human_review("t01", "L01", "agent", "device_safety", "approved", "auto")

        # Named human Teaching Research reviewers approve all 3 gates -> eligible
        self.engine.record_human_review("t01", "L01", "王教研员", "device_safety", "approved", "实操安全达标")
        self.engine.record_human_review("t01", "L01", "李教研员", "full_lesson_video", "approved", "40分钟录像完整准确")
        self.engine.record_human_review("t01", "L01", "张主创", "qualification_signoff", "approved", "准予第1课内部试教")

        cert_ok = self.engine.get_certificate("t01", "L01", "lesson_teaching_qualification")
        self.assertTrue(cert_ok["eligible"])
        self.assertIn("不构成国家教师资格", cert_ok["scope_disclaimer"])

    def test_05_artifact_privacy_and_peer_evaluation_weighting(self) -> None:
        with self.assertRaises(HarnessSecurityError):
            self.engine.submit_artifact("t01", "L01", "agent_qa_record", "qa.md", contains_raw_qa=True, privacy_scrubbed=False)
        with self.assertRaises(ValueError):
            self.engine.submit_artifact("t01", "L01", "agent_qa_record", "summary.md", contains_raw_qa=False, privacy_scrubbed=True)

        art = self.engine.submit_artifact("t01", "L01", "agent_qa_record", "qa.md", contains_raw_qa=True, privacy_scrubbed=True)
        self.assertEqual(art["archive_key"], "第1组_测试学员甲_L01")

        # Peer evaluation requires all 3 qualitative critiques
        with self.assertRaises(ValueError):
            self.engine.record_peer_evaluation("t01", "p1", "L01", "peer_group", {"all": 85}, "好", "", "不改")

        # Self evaluation must be excluded
        self.engine.record_peer_evaluation("t01", "t01", "L01", "peer_group", {"all": 100}, "好", "略快", "放慢")
        self.engine.record_peer_evaluation("t01", "p1", "L01", "peer_group", {"all": 80}, "清晰", "节奏偏快", "留白提问")
        self.engine.record_peer_evaluation("t01", "c1", "L01", "public_cohort", {"all": 90}, "生动", "板书少", "补板书")
        self.engine.record_peer_evaluation("t01", "r1", "L01", "teaching_research", {"all": 90}, "严谨", "收尾快", "留2分钟小结")
        calc = self.engine.compute_lesson_evaluation_score("t01", "L01")
        self.assertEqual(calc["excluded_self_evaluations"], 1)
        # 80*0.2 + 90*0.3 + 90*0.5 = 16 + 27 + 45 = 88.0
        self.assertEqual(calc["weighted_lesson_score"], 88.0)

    def test_06_actor_bound_cli_and_mcp_registration(self) -> None:
        from education_harness.api import TOOLS, TraineeAPI
        from education_harness.mcp_server import register

        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC_DIR)

        # Verify actor-bound subprocess CLI calls
        for tool_name, req_id, expected_key in [
            ("get_curriculum", "req-cur", "found"),
            ("get_certificate", "req-cert", "eligible"),
        ]:
            proc = subprocess.run(
                [sys.executable, "-m", "education_harness", "--db", str(self.db_path), "call", "t01", tool_name, req_id],
                capture_output=True,
                text=True,
                env=env,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0, msg=f"CLI stderr: {proc.stderr}")
            data = json.loads(proc.stdout)
            self.assertIn(expected_key, data)

        # Verify MCP tool registration wiring against actor-bound TraineeAPI
        registered = {}

        class _FakeFastMCP:
            def tool(self, name: str, description: str):
                def _dec(fn):
                    registered[name] = fn
                    return fn
                return _dec

        api = TraineeAPI(self.engine, "t01")
        fake_server = _FakeFastMCP()
        for name in sorted(TOOLS):
            if name != "record_feedback":
                register(fake_server, api, name)
        self.assertEqual(len(registered), 14)
        self.assertTrue(registered["get_curriculum"]("mcp-1")["found"])
        self.assertFalse(registered["get_certificate"]("mcp-2")["eligible"])

    def test_07_portable_skills_spec_compliance(self) -> None:
        skills_root = HARNESS_ROOT / "skills"
        skill_dirs = sorted(p for p in skills_root.iterdir() if p.is_dir())
        self.assertEqual(len(skill_dirs), 10)
        for sd in skill_dirs:
            md = sd / "SKILL.md"
            self.assertTrue(md.exists(), f"Missing SKILL.md in {sd}")
            text = md.read_text(encoding="utf-8")
            m = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
            self.assertIsNotNone(m, f"Missing YAML frontmatter in {md}")
            fm = m.group(1)
            name_m = re.search(r"(?m)^name:\s*([a-z0-9-]+)\s*$", fm)
            desc_m = re.search(r"(?m)^description:\s*(.+)$", fm)
            self.assertIsNotNone(name_m, f"Invalid name in {md}")
            self.assertEqual(name_m.group(1), sd.name, f"Directory name must match skill name in {md}")
            self.assertIsNotNone(desc_m, f"Missing description in {md}")
            self.assertLessEqual(len(desc_m.group(1)), 1024)

    def test_08_eval_benchmark_and_public_privacy_audit(self) -> None:
        eval_res = run_benchmark_eval(HARNESS_ROOT)
        self.assertTrue(eval_res["all_passed"], msg=json.dumps(eval_res, ensure_ascii=False, indent=2))
        audit_res = audit_public_export(HARNESS_ROOT)
        self.assertTrue(audit_res["passed"], msg=json.dumps(audit_res, ensure_ascii=False, indent=2))

    def test_09_negation_aware_misconception_grading(self) -> None:
        # Refuting a misconception must NOT be falsely penalized
        refutation = self.engine.submit_attempt(
            teacher_id="t01",
            lesson_id="L01",
            task_id="T-NEG-1",
            dimension="scientific_knowledge",
            raw_response=(
                "在课堂上我会带领学生用对比观察和可验证证据反驳‘会动就是智能’的误区，"
                "强调感知、判断、行动的区别，且绝不能假装现场成功，需严格保持安全距离。"
            ),
            attempt_round=1,
        )
        self.assertNotEqual(refutation["new_mastery_state"], "needs_reinforcement")

        # Endorsing a misconception MUST still be caught
        endorsement = self.engine.submit_attempt(
            teacher_id="t01",
            lesson_id="L01",
            task_id="T-NEG-2",
            dimension="scientific_knowledge",
            raw_response="我觉得电风扇会转，只要会动就是智能，观察一下就能得出这个结论。",
            attempt_round=1,
        )
        self.assertEqual(endorsement["new_mastery_state"], "needs_reinforcement")

        # PPT review allows refuting misconception, blocks endorsing it
        ppt_ok = self.engine.review_ppt(
            "t01",
            "L01",
            [{"page_no": 4, "target_category": "expression", "before": "辨析概念", "after": "用实验纠正‘会动就是智能’的误区"}],
        )
        self.assertTrue(ppt_ok["passed"])

    def test_10_broken_link_audit_and_multi_lesson_pilot_guard(self) -> None:
        from education_harness.pilot import import_pilot

        # Audit must catch broken relative Markdown links
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "README.md").write_text("See [Missing Doc](docs/does_not_exist.md)\n", encoding="utf-8")
            bad_audit = audit_public_export(p)
            self.assertFalse(bad_audit["passed"])
            self.assertTrue(any("broken_relative_link" in f["rule"] for f in bad_audit["findings"]))

        # Multi-lesson manifest must reject empty units or duplicate lesson IDs before touching DB
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaises(ValueError):
                import_pilot(
                    self.db,
                    root,
                    {"curriculum_id": "dup", "title": "t", "version": "v1", "units": []},
                )
            with self.assertRaises(ValueError):
                import_pilot(
                    self.db,
                    root,
                    {
                        "curriculum_id": "dup",
                        "title": "t",
                        "version": "v1",
                        "units": [
                            {"unit_id": "U01", "title": "U1", "lessons": [{"lesson_no": 1, "lesson_id": "L01", "title": "A", "sources": {}}]},
                        ],
                    },
                )


if __name__ == "__main__":
    unittest.main()
