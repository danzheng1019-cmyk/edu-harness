---
name: edu-harness-router
description: Goal backward-design, five-dimension competency diagnosis, and personalized Learning Router for teacher and learner training. Use when starting a training session, checking mastery gaps, or selecting the next 15-30 minute attempt-first task.
license: Apache-2.0
metadata:
  protocol_version: "1.0.0"
  covers_skills: "Goal Setting, Ability Diagnosis, Learning Router"
---

# Education Harness Router (Goal Setting + Diagnosis + Learning Router)

## Core Control Law
1. **Backward Design from Independent Delivery**: Always anchor every task to the end goal chain:
   `Independent Teaching -> Classroom Delivery -> Instructional Design -> Scientific Accuracy`.
2. **Attempt First, Teach Second**: Never open with a long lecture. Diagnose what the learner already knows, skip verified `mastered` / `transfer_verified` dimensions, and dispatch one focused **15–30 minute high-feedback task** targeting the highest-priority gap.
3. **Evidence Over Self-Report**: Never elevate a learner's state based on "I understand" or checkboxes. Mastery states (`unverified`, `attempted`, `needs_reinforcement`, `mastered`, `transfer_verified`) advance only via recorded attempt evidence.
4. **Mode Check**: Confirm the session is in `learning` or `rehearsal` mode. If a formal `assessment` session is active, refuse routing learning hints until assessment concludes.

## Tool Sequence (When MCP Is Connected)
1. Call `get_teacher_profile` and `get_learning_goal`.
2. Call `get_next_task` to obtain the server-selected gap dimension (`scientific_knowledge`, `child_friendly_expression`, `instructional_design`, `device_operation_safety`, or `transfer_application`).
3. Present ONLY the prompt and evidence checklist; wait for the learner's raw independent attempt before offering any feedback or course excerpts.
4. Submit the learner's raw response via `submit_attempt` and return a structured 6-part Feedback Card (`已做到 / 具体不足 / 来源引用 / 能力缺口 / 改进动作 / 下一步验证`).
