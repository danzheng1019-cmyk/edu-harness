import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from education_harness.api import TOOLS, TraineeAPI
from education_harness.db import HarnessDB
from education_harness.engine import EducationHarnessEngine, HarnessSecurityError
from education_harness.ingest import ingest_json_curriculum

SAMPLE = Path(__file__).resolve().parents[1] / "examples/sanitized_sample_curriculum.json"


class PilotFlowTest(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.db = HarnessDB(Path(self.directory.name) / "pilot.sqlite")
        ingest_json_curriculum(self.db, SAMPLE)
        self.engine = EducationHarnessEngine(self.db)
        for actor in ("trainee", "other"):
            self.engine.upsert_teacher(actor, actor, "group", "L01")
        self.api = TraineeAPI(self.engine, "trainee")

    def test_learning_evidence_from_attempt_through_transfer(self):
        task = self.api.call("get_next_task", {}, "task")["task"]
        args = {
            "task_id": task["task_id"],
            "dimension": task["gap_category"],
            "raw_response": "我觉得电风扇插电就会转，只要会动就是智能，所以这就是一台具身智能机器人。",
        }
        first = self.api.call("submit_attempt", args, "attempt")
        self.assertEqual(first["new_mastery_state"], "needs_reinforcement")
        self.assertEqual(self.api.call("submit_attempt", args, "attempt"), first)
        with self.assertRaises(ValueError):
            self.api.call("submit_attempt", {**args, "raw_response": args["raw_response"] + "改"}, "attempt")
        revised = {
            **args, "attempt_round": 2, "correction_notes": "把会动改为基于传感器的证据",
            "raw_response": "先观察物体能否感知障碍，再对比控制开关的固定行为，以判断与行动作为证据。",
        }
        second = self.api.call("submit_attempt", revised, "revision")
        self.assertEqual(second["new_mastery_state"], "mastered")
        citations = second["feedback"]["evidence_citations"]
        self.assertTrue(citations and all(c["version"] and c["page_no"] for c in citations))
        transfer = {
            **revised, "attempt_round": 3, "is_transfer_check": True,
            "raw_response": "换成离线课堂，用纸卡模拟条件变化并观察不同动作，让孩子写下感知、判断和行动证据。",
        }
        self.assertEqual(self.api.call("submit_attempt", transfer, "transfer")["new_mastery_state"], "transfer_verified")
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM attempts").fetchone()[0], 3)
        self.engine.upsert_teacher("trainee", "update name", "group", "L01")
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM attempts").fetchone()[0], 3)

    def test_source_absence_and_invalid_import_rollback(self):
        result = self.api.call("search_knowledge", {"query": "完全没有这个专有词条"}, "missing")
        self.assertEqual(result["hits"], [])
        self.assertTrue(result["missing_materials_notice"])
        wrong = json.loads(SAMPLE.read_text())
        lesson = wrong["units"][0]["lessons"][0]
        lesson["pages"].append(lesson["pages"][0])
        path = Path(self.directory.name) / "invalid.json"
        path.write_text(json.dumps(wrong))
        other_db = HarnessDB(Path(self.directory.name) / "other.sqlite")
        from sqlite3 import IntegrityError
        with self.assertRaises(IntegrityError):
            ingest_json_curriculum(other_db, path)
        with other_db.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM curricula").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM knowledge_chunks_fts").fetchone()[0], 0)
        with self.assertRaises(ValueError):
            ingest_json_curriculum(self.db, SAMPLE)

    def test_assessment_blocks_learning_and_foreign_actor(self):
        exam = self.api.call("start_assessment", {}, "start")
        self.assertTrue(exam["started"])
        for item in exam["items"]:
            self.assertNotIn("required_concepts", item)
        for tool in TOOLS - {"submit_assessment"}:
            with self.subTest(tool=tool), self.assertRaises(HarnessSecurityError):
                self.api.call(tool, {}, tool)
        answers = {
            "Q-L01-01": "会动不等于智能，要观察感知和判断的证据。",
            "Q-L01-02": "教师控制设备，留出安全距离，采用离线备用并如实说明。",
        }
        args = {"session_id": exam["session_id"], "answers": answers}
        with self.assertRaises(ValueError):
            TraineeAPI(self.engine, "other").call("submit_assessment", args, "cross")
        with self.assertRaises(HarnessSecurityError):
            self.api.call("submit_assessment", {**args, "client_reported_score": 100}, "claim")
        with self.assertRaises(ValueError):
            self.api.call("submit_assessment", {**args, "answers": {}}, "empty")
        self.assertTrue(self.api.call("submit_assessment", args, "submit")["hard_gates_passed"])
        self.assertFalse(self.api.call("get_certificate", {}, "cert")["eligible"])
        with self.assertRaises(HarnessSecurityError):
            self.api.call("record_human_review", {}, "spoof")
        for scope in ("device_safety", "full_lesson_video", "qualification_signoff"):
            self.engine.record_human_review("trainee", "L01", "Sample Reviewer", scope, "approved", "Synthetic scenario")
        self.assertTrue(self.api.call("get_certificate", {}, "reviewed")["eligible"])
        self.engine.record_human_review("trainee", "L01", "Sample Reviewer", "device_safety", "rejected", "Reopened")
        self.assertFalse(self.api.call("get_certificate", {}, "rejected")["eligible"])

    def test_input_cannot_choose_identity_or_skip_rounds(self):
        with self.assertRaises(HarnessSecurityError):
            self.api.call("get_teacher_profile", {"teacher_id": "other"}, "spoof")
        with self.assertRaises(ValueError):
            self.api.call("submit_attempt", {
                "task_id": "fake", "dimension": "scientific_knowledge", "attempt_round": 3,
                "correction_notes": "跳过前置作答", "is_transfer_check": True,
                "raw_response": "观察感知和行动，再分析比较之后记录证据，给出不同情境下的理由。",
            }, "skip")
