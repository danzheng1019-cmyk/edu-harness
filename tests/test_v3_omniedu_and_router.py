"""Tests for v0.3 OmniEdu provider bridge, GenMentor-style prerequisite router, and Markdown eval report."""

from __future__ import annotations

import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HARNESS_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = HARNESS_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from education_harness.evals import render_eval_markdown_report, run_benchmark_eval
from education_harness.providers import EDUCATIONAL_TASKS, OpenAICompatibleEduProvider, ProviderConfig
from education_harness.router import SkillNode, default_teacher_skill_graph, schedule_learning_path


class V3OmniEduAndRouterTest(unittest.TestCase):
    def test_01_omniedu_payload_multimodal_and_assessment_lock(self) -> None:
        provider = OpenAICompatibleEduProvider(ProviderConfig(model="OmniEdu-9B"))
        payload = provider.build_payload(
            user_text="请诊断这份作业中的概念误区",
            task="diagnose_and_correct",
            image_urls=["https://example.invalid/homework.png"],
            context_citations=["sample_L01_slides.txt | sample-1.0.0 | P2"],
        )
        self.assertEqual(payload["model"], "OmniEdu-9B")
        self.assertEqual(payload["metadata"]["edu_pillar"], "diagnostic_reasoning")
        self.assertIsInstance(payload["messages"][1]["content"], list)
        self.assertEqual(payload["messages"][1]["content"][1]["type"], "image_url")
        self.assertIn("sample_L01_slides.txt", payload["messages"][0]["content"])

        # Formal assessment lock MUST block hint / solution generation
        with self.assertRaises(PermissionError):
            provider.build_payload("给个提示", task="multihint", assessment_locked=True)
        with self.assertRaises(PermissionError):
            provider.build_payload("帮我解", task="solve_reasoned", assessment_locked=True)

        # Invalid task rejected
        with self.assertRaises(ValueError):
            provider.build_payload("hi", task="nonexistent_task")
        self.assertGreaterEqual(len(EDUCATIONAL_TASKS), 6)

    def test_02_openai_compatible_chat_roundtrip_mock(self) -> None:
        class _MockHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(length).decode("utf-8"))
                resp = {
                    "choices": [{"message": {"content": f"mock-reply:{req['model']}:{req['metadata']['edu_task']}"}}],
                    "usage": {"total_tokens": 42},
                }
                raw = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = HTTPServer(("127.0.0.1", 0), _MockHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            provider = OpenAICompatibleEduProvider(
                ProviderConfig(base_url=f"http://127.0.0.1:{port}/v1", model="OmniEdu-4B")
            )
            out = provider.chat("电风扇算智能吗？", task="multiturn_socratic")
            self.assertEqual(out["content"], "mock-reply:OmniEdu-4B:multiturn_socratic")
            self.assertEqual(out["pillar"], "pedagogical_action")
        finally:
            server.shutdown()
            server.server_close()

    def test_03_genmentor_prerequisite_skill_graph_scheduler(self) -> None:
        graph = default_teacher_skill_graph()
        # Initially only scientific_knowledge is unlocked
        s0 = schedule_learning_path(graph, {})
        self.assertEqual(s0["next_recommended"]["node_id"], "scientific_knowledge")
        self.assertEqual(len(s0["unlocked_frontier"]), 1)
        self.assertEqual(len(s0["locked_downstream"]), 4)

        # Once scientific_knowledge is mastered, it is skipped & downstream unlocks;
        # needs_reinforcement takes priority over unverified
        s1 = schedule_learning_path(
            graph,
            {
                "scientific_knowledge": "mastered",
                "instructional_design": "needs_reinforcement",
            },
        )
        self.assertEqual(s1["skipped_mastered"][0]["node_id"], "scientific_knowledge")
        self.assertEqual(s1["next_recommended"]["node_id"], "instructional_design")

        # Cycle detection
        cyclic = [
            SkillNode("a", "A", "p", prerequisites=["b"]),
            SkillNode("b", "B", "p", prerequisites=["a"]),
        ]
        with self.assertRaises(ValueError):
            schedule_learning_path(cyclic, {})

    def test_04_eval_markdown_report(self) -> None:
        res = run_benchmark_eval(HARNESS_ROOT)
        md = render_eval_markdown_report(res)
        self.assertIn("# 问学 · EduHarness 离线质量门槛评测报告", md)
        self.assertIn("PASS", md)
        self.assertIn("EV-01-grounding-citation", md)


if __name__ == "__main__":
    unittest.main()
