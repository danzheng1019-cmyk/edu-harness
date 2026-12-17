"""Tests for v0.5 single-file interactive courseware, teacher script, and next practice."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from education_harness.interactive import (  # noqa: E402
    compile_interactive_lesson,
    load_lesson_spec,
    recommend_practice_path,
    render_single_file_html,
    validate_lesson_spec,
)

SPEC_PATH = ROOT / "examples" / "interactive_paper_boat.json"
HTML_PATH = ROOT / "examples" / "interactive_paper_boat.html"
CLOZE_ANSWER = "看到的现象"


def _spec() -> dict:
    return load_lesson_spec(SPEC_PATH)


class InteractiveCoursewareTest(unittest.TestCase):
    def test_01_sample_passes_authoring_audit_and_stays_offline(self) -> None:
        spec = _spec()
        self.assertEqual(validate_lesson_spec(spec), [])
        bundle = compile_interactive_lesson(spec)
        self.assertTrue(bundle["audit"]["passed"], bundle["audit"])
        self.assertTrue(bundle["audit"]["ready_for_school_release"])
        self.assertFalse(bundle["writes_mastery_state"])
        self.assertEqual(bundle["interaction_counts"], {"match": 1, "classify": 1, "order": 1, "cloze": 1})
        self.assertFalse(bundle["package"]["worksheet"]["contains_teacher_script_table"])
        page = bundle["html"]
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        self.assertNotIn("fetch(", page)
        self.assertNotIn("localStorage", page)
        self.assertNotIn("<script src=", page)
        self.assertIn("Content-Security-Policy", page)
        shell, _script = page.split("<script>", 1)
        self.assertNotIn("请先安静看十秒，先不要解释原因。", shell)
        self.assertNotIn(CLOZE_ANSWER, shell)
        self.assertEqual(HTML_PATH.read_text(encoding="utf-8"), page)

    def test_02_practice_path_does_not_write_mastery(self) -> None:
        spec = _spec()
        untouched = recommend_practice_path(spec, {})
        self.assertFalse(untouched["transfer_ready"])
        self.assertFalse(untouched["writes_mastery_state"])
        self.assertEqual(untouched["next_activity"]["item_id"], "m1")
        self.assertEqual(untouched["next_activity"]["reason"], "未作答")
        self.assertNotIn(CLOZE_ANSWER, untouched["learner_message"])

        missed = recommend_practice_path(spec, {"m1": False, "c1": True, "o1": True, "z1": True})
        self.assertEqual(missed["next_activity"]["skill_tag"], "observe_vs_guess")
        self.assertEqual(missed["skipped_mastered"], ["c1", "o1", "z1"])
        self.assertNotIn(CLOZE_ANSWER, missed["learner_message"])

        ready = recommend_practice_path(spec, {"m1": True, "c1": True, "o1": True, "z1": True})
        self.assertTrue(ready["transfer_ready"])
        self.assertIsNone(ready["next_activity"])
        self.assertIn("换一个新现象", ready["learner_message"])

    def test_03_rejects_answer_leak_redline_and_unknown_type(self) -> None:
        leaked = _spec()
        leaked["interactions"][3]["remediation"] = f"答案是{CLOZE_ANSWER}"
        self.assertTrue(any("答案出现在" in item for item in validate_lesson_spec(leaked)))

        redline = _spec()
        redline["interactions"][0]["prompt"] = "会动就是智能"
        self.assertTrue(any("科学或安全红线" in item for item in validate_lesson_spec(redline)))

        leaked_review = _spec()
        leaked_review["interactions"][0]["prompt"] = "二审修订稿"
        self.assertTrue(any("内部制作" in item for item in validate_lesson_spec(leaked_review)))

        unknown = _spec()
        unknown["interactions"][0]["type"] = "whiteboard"
        self.assertTrue(any("类型不受支持" in item for item in validate_lesson_spec(unknown)))
        with self.assertRaises(ValueError):
            render_single_file_html(unknown)

    def test_04_renderer_does_not_touch_engine_state(self) -> None:
        source = (ROOT / "src" / "education_harness" / "interactive.py").read_text(encoding="utf-8")
        self.assertNotIn("HarnessDB", source)
        self.assertNotIn("submit_attempt", source)
        self.assertNotIn("start_assessment", source)

    def test_05_cli_render_interactive(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "paper-boat.html"
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "education_harness.cli",
                    "render-interactive",
                    str(SPEC_PATH),
                    "-o",
                    str(out),
                ],
                cwd=str(ROOT),
                env={"PYTHONPATH": str(ROOT / "src"), "PATH": ""},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertFalse(payload["writes_mastery_state"])
            self.assertTrue(payload["audit"]["passed"])
            self.assertTrue(out.exists())
            self.assertIn("问学 · EduHarness", out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
