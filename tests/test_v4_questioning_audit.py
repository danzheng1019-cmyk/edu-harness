"""Tests for v0.4 AI Questioning Competence & 6-Turn Dialogue Transcript Auditor."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from education_harness.questioning import audit_dialogue_transcript  # noqa: E402


GOOD_TRANSCRIPT_MD = """# 第 1 课 Agent 原始对话汇总

学员：我认领了小学四年级第 1 课，请进入备课追问模式。约束条件：不要直接给答案，一次只问一题，必须按课程原件页码核对科学概念红线。
Agent：已锁定学习模式。第一题：请先独立说明普通自动门与具身智能机器人的本质区别。

学员：我的理解是普通自动门只能按固定感应开关门，而具身智能可以通过摄像头感知环境、结合模型判断情境并在物理空间采取行动，我打算用“能感知—会判断—能行动”给孩子讲。
Agent：已做到区分固定触发与感知判断；不足是缺少“不能把会动等同于智能”的反例，请核对课程原件第 4 页。

学员：请帮我核对这句表述在原件具体哪一页？如果学生反问“遥控车也会动、也会转弯，它是不是具身智能”，我该怎么给出小学生能观察到的判断证据？
Agent：见原件第 4 页；遥控车动作完全来自人的遥控指令，没有自主感知与判断环节。

学员：我之前漏掉了“自主判断”这个关键界限。我把课堂讲解修订为：先让学生对比遥控车和自主避障机器狗，指出“会动不等于智能，要看它能不能自己感知并做出判断”，请帮我复查是否触碰五大红线。
Agent：复查通过，未触碰科学事实与教学目标红线。进入课堂压测。

学员：请扮演四年级学生打断我的试讲，同时模拟现场机器狗断网无响应的突发故障，检验我的安全距离管理与离线应急话术。
Agent：学生问“老师它是不是坏了还是不听话了？”同时设备断网。

学员：换一个新情境迁移验证：如果在没有网络和真机的普通教室上课，我先明确告知学生“设备今天离线，我们改用预录真机视频做观察—对比—推理”，绝不假装现场演示成功，并引导学生记录感知与判断证据。本轮提问复盘：第 3 轮追问具体页码和学生反问最有效；第 1 轮可以更早写明学段认知负荷限制；下次我会先附带自己画的板书初稿再求诊断。
Agent：新情境迁移与科学诚信通过，提问复盘具体可执行。
"""

AI_SUMMARY_ONLY_MD = """# 本课学习总结（AI 生成）

本节课主要学习了人工智能与具身智能的区别，包括感知、判断、行动三个核心环节，以及设备安全注意事项。
"""

WATER_PADDED_MD = """学员：帮我直接写一版完整教案和逐字稿
Agent：请先提交你自己的初稿与理解，本模式禁止直接代写完整教案。

学员：继续
Agent：请说明你对本课科学概念的理解。

学员：再详细点
Agent：请给出你自己的课堂讲解草稿。

学员：好的谢谢
Agent：请完成独立作答。
"""


class TestQuestioningAuditor(unittest.TestCase):
    def test_01_good_six_turn_dialogue_passes(self) -> None:
        res = audit_dialogue_transcript(GOOD_TRANSCRIPT_MD, min_valid_turns=6)
        self.assertTrue(res["passed"], res)
        self.assertEqual(res["valid_turn_count"], 6)
        self.assertEqual(res["invalid_turn_count"], 0)
        self.assertEqual(res["stage_coverage_count"], 6)
        self.assertEqual(res["prompting_score_100"], 100)

    def test_02_ai_summary_only_rejected(self) -> None:
        res = audit_dialogue_transcript(AI_SUMMARY_ONLY_MD, min_valid_turns=6)
        self.assertFalse(res["passed"])
        self.assertEqual(res["user_turn_count"], 0)
        self.assertTrue(any("missing_raw_user_prompts" in item for item in res["issues"]))

    def test_03_water_and_handout_turns_excluded(self) -> None:
        res = audit_dialogue_transcript(WATER_PADDED_MD, min_valid_turns=6)
        self.assertFalse(res["passed"])
        self.assertEqual(res["valid_turn_count"], 0)
        self.assertEqual(res["invalid_turn_count"], 4)
        self.assertTrue(any("伸手要成品" in t["reason"] for t in res["invalid_turns"]))
        self.assertTrue(any("水轮" in t["reason"] for t in res["invalid_turns"]))

    def test_04_cli_audit_dialogue_command(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            md_path = Path(td) / "dialogue.md"
            md_path.write_text(GOOD_TRANSCRIPT_MD, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "education_harness.cli", "audit-dialogue", str(md_path), "--min-turns", "6"],
                cwd=str(ROOT),
                env={"PYTHONPATH": str(ROOT / "src"), "PATH": ""},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["valid_turn_count"], 6)


if __name__ == "__main__":
    unittest.main()
