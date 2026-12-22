"""Tests for v0.6 teacher-mode hiding, workbench, live sheets, QA, and delivery packs."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from education_harness.courseware_qa import qa_courseware_html, run_selftest  # noqa: E402
from education_harness.delivery import build_delivery_pack  # noqa: E402
from education_harness.interactive import (  # noqa: E402
    compile_interactive_lesson,
    load_lesson_spec,
    recommend_practice_path,
    render_single_file_html,
    validate_lesson_spec,
)
from education_harness.workbench import (  # noqa: E402
    analyze_workbench,
    attention_lists,
    class_metrics,
    export_scores_csv,
    load_workbench_spec,
    render_workbench_html,
    validate_workbench_spec,
)

PAPER = ROOT / "examples" / "interactive_paper_boat.json"
WORKBENCH = ROOT / "examples" / "workbench_grade8_final.json"
MATH = ROOT / "examples" / "live_linear_function.json"
PHYSICS = ROOT / "examples" / "live_convex_lens.json"
PHYSICS_WRONG = ROOT / "examples" / "live_convex_lens_wrong.json"
DELIVERY = ROOT / "examples" / "delivery_poem_winter.json"


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "education_harness.cli", *args],
        cwd=str(ROOT),
        env={"PYTHONPATH": str(ROOT / "src"), "PATH": ""},
        capture_output=True,
        text=True,
        check=False,
    )


class TeacherModeAndLiveSheetTest(unittest.TestCase):
    def test_01_default_student_view_hides_teacher_entry(self) -> None:
        page = render_single_file_html(load_lesson_spec(PAPER))
        self.assertIn('id="teacher-toggle"', page)
        self.assertIn("hidden", page.split('id="teacher-toggle"', 1)[1][:180])
        self.assertIn('tabindex="-1"', page.split('id="teacher-toggle"', 1)[1][:180])
        self.assertIn('params.get("teacher") === "1"', page)
        self.assertIn("altKey", page)
        self.assertIn("@media print", page)
        qa = qa_courseware_html(page, spec=load_lesson_spec(PAPER), run_browser=False)
        self.assertEqual(qa["error_count"], 0, qa)

    def test_02_predict_is_not_on_the_practice_path(self) -> None:
        spec = load_lesson_spec(MATH)
        self.assertEqual(validate_lesson_spec(spec), [])
        path = recommend_practice_path(spec, {})
        self.assertNotEqual(path["next_activity"]["item_id"], "p1")
        self.assertFalse(path["writes_mastery_state"])

    def test_03_live_sheets_render_and_pass_qa(self) -> None:
        for spec_path in (MATH, PHYSICS):
            spec = load_lesson_spec(spec_path)
            self.assertEqual(validate_lesson_spec(spec), [], spec_path.name)
            bundle = compile_interactive_lesson(spec)
            self.assertTrue(bundle["audit"]["passed"], bundle["audit"])
            page = bundle["html"]
            self.assertIn("live-sheet", page)
            self.assertNotIn("http://", page)
            self.assertNotIn("https://", page)
            qa = qa_courseware_html(page, spec=spec, run_browser=False)
            self.assertEqual(qa["error_count"], 0, qa)

    def test_04_wrong_conclusion_is_caught(self) -> None:
        spec = load_lesson_spec(PHYSICS_WRONG)
        page = render_single_file_html(spec)
        qa = qa_courseware_html(page, spec=spec, run_browser=False)
        self.assertGreater(qa["error_count"], 0)
        self.assertTrue(any(item["rule"] == "wrong_conclusion" for item in qa["issues"]))
        review = json.loads((ROOT / "examples" / "reviews" / "live_convex_lens_wrong.review.json").read_text(encoding="utf-8"))
        self.assertLessEqual(len(review["findings"]), 5)
        self.assertEqual(review["findings"][0]["severity"], "high")
        self.assertFalse(review["auto_signed"])


class WorkbenchTest(unittest.TestCase):
    def test_05_sample_analysis_absent_and_attention(self) -> None:
        spec = load_workbench_spec(WORKBENCH)
        self.assertEqual(validate_workbench_spec(spec), [])
        self.assertEqual(len(spec["students"]), 40)
        analysis = analyze_workbench(spec)
        self.assertFalse(analysis["writes_mastery_state"])
        metrics = class_metrics(spec, spec["exams"][-1], "c8-3")
        self.assertIsNotNone(metrics["average"])
        month = class_metrics(spec, spec["exams"][1], "c8-3")
        self.assertGreaterEqual(month["absent"], 1)
        attention = attention_lists(spec, "c8-3")
        self.assertTrue(attention["dropped"] or attention["rising"] or attention["streak_drop"])
        csv_text = export_scores_csv(spec, "final")
        self.assertIn("student_no", csv_text)
        page = render_workbench_html(spec, anonymize=True)
        self.assertIn("localStorage", page)
        self.assertIn("只显示学号", page)
        self.assertNotIn("https://", page)
        for comment in analysis["comments"]:
            self.assertNotRegex(comment["text"], r"\d+\s*分")
            self.assertNotRegex(comment["text"], r"第\s*\d+\s*名")


class DeliveryAndCliTest(unittest.TestCase):
    def test_06_selftest_detects_broken_html(self) -> None:
        result = run_selftest()
        self.assertTrue(result["ok"], result)

    def test_07_cli_renders_three_samples_offline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            paper = tmp / "paper.html"
            proc = _run(["render-interactive", str(PAPER), "-o", str(paper)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["qa"]["error_count"], 0)
            html = paper.read_text(encoding="utf-8")
            self.assertIn('tabindex="-1"', html)

            math_html = tmp / "math.html"
            proc = _run(["render-interactive", str(MATH), "-o", str(math_html)])
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            qa_out = tmp / "math.qa.json"
            proc = _run(["qa-courseware", str(math_html), "--spec", str(MATH), "-o", str(qa_out), "--skip-browser"])
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

            wb = tmp / "workbench.html"
            proc = _run(["render-class-workbench", str(WORKBENCH), "-o", str(wb), "--anonymize"])
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertTrue(json.loads(proc.stdout)["ok"])

            pack = tmp / "pack"
            proc = _run(["build-delivery-pack", str(DELIVERY), "-o", str(pack), "--tts", "manifest"])
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            result = json.loads(proc.stdout)
            self.assertTrue(result["ok"], result)
            self.assertFalse(result["network"])
            self.assertTrue((pack / "01_互动课件.html").exists())
            self.assertTrue((pack / "audio" / "manifest.json").exists())
            student = (pack / "06_过关卷_打印.html").read_text(encoding="utf-8")
            answers = (pack / "06_过关卷_答案.html").read_text(encoding="utf-8")
            self.assertIn("@page", student)
            self.assertNotIn("疑是地上霜", student)
            self.assertIn("疑是地上霜", answers)
            manifest = json.loads((pack / "audio" / "manifest.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(manifest["items"]), 10)
            self.assertTrue(all("id" in item and "text" in item for item in manifest["items"]))

    def test_08_delivery_builder_direct(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            result = build_delivery_pack(DELIVERY, Path(td) / "pack", tts="none")
            self.assertTrue(result["ok"], result)
            self.assertFalse(result["answer_leak"])


if __name__ == "__main__":
    unittest.main()
