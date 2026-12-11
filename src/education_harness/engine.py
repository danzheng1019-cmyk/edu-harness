"""Core Education Harness Control Engine.

Implements:
- Goal -> Attempt -> Feedback -> Correction -> Retry -> Transfer closed loop
- Mode isolation (learning / rehearsal / assessment / classroom_live)
- Learning Router based on diagnosed competency gaps (skipping mastered items)
- Source-level knowledge retrieval with explicit missing-material reporting
- PPT red-line invariant protection diff
- Server-side assessment proctoring (zero hints during active attempt, anti-cheat)
- Peer/public/teaching-research 20/30/50 weighted evaluation with self-eval exclusion & anomaly flagging
- Human-gate certificate & internal qualification protection (agent cannot auto-grant)
"""

from __future__ import annotations

import json
import re
import statistics
import uuid
from typing import Any, Dict, List, Optional

from .db import HarnessDB, utc_now
from .models import (
    Citation,
    FeedbackCard,
    GapCategory,
    LearningTask,
    MasteryState,
    ReviewDecision,
    SessionMode,
)

ALL_DIMENSIONS = [
    GapCategory.SCIENTIFIC_KNOWLEDGE.value,
    GapCategory.CHILD_FRIENDLY_EXPRESSION.value,
    GapCategory.INSTRUCTIONAL_DESIGN.value,
    GapCategory.DEVICE_OPERATION_SAFETY.value,
    GapCategory.TRANSFER_APPLICATION.value,
]

DIMENSION_TO_SKILL = {
    GapCategory.SCIENTIFIC_KNOWLEDGE.value: "edu-knowledge-challenge",
    GapCategory.CHILD_FRIENDLY_EXPRESSION.value: "edu-student-simulator",
    GapCategory.INSTRUCTIONAL_DESIGN.value: "edu-ppt-workshop",
    GapCategory.DEVICE_OPERATION_SAFETY.value: "edu-practice-safety",
    GapCategory.TRANSFER_APPLICATION.value: "edu-grill-me",
}


class HarnessSecurityError(PermissionError):
    """Raised when a caller attempts to violate mode isolation or server-side integrity."""


class EducationHarnessEngine:
    def __init__(self, db: HarnessDB) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # 1. Curriculum & Knowledge Retrieval (Source-level provenance)
    # ------------------------------------------------------------------
    def get_curriculum(self, curriculum_id: Optional[str] = None) -> Dict[str, Any]:
        with self.db.connect() as conn:
            if curriculum_id:
                cur = conn.execute(
                    "SELECT * FROM curricula WHERE curriculum_id = ?", (curriculum_id,)
                ).fetchone()
            else:
                cur = conn.execute(
                    "SELECT * FROM curricula ORDER BY ingested_at DESC LIMIT 1"
                ).fetchone()
            if not cur:
                return {
                    "found": False,
                    "missing_materials_notice": "No curriculum ingested in local database. Run ingest-sample or ingest-r42 first.",
                }
            units = conn.execute(
                "SELECT * FROM units WHERE curriculum_id = ? ORDER BY unit_no", (cur["curriculum_id"],)
            ).fetchall()
            lessons = conn.execute(
                "SELECT lesson_id, unit_id, lesson_no, title, version FROM lessons WHERE curriculum_id = ? ORDER BY lesson_no",
                (cur["curriculum_id"],),
            ).fetchall()
            lessons_by_unit: Dict[str, List[Dict[str, Any]]] = {}
            for l in lessons:
                lessons_by_unit.setdefault(l["unit_id"], []).append(dict(l))
            return {
                "found": True,
                "curriculum_id": cur["curriculum_id"],
                "title": cur["title"],
                "version": cur["version"],
                "license": cur["license"],
                "is_private": bool(cur["is_private"]),
                "units": [
                    {**dict(u), "lessons": lessons_by_unit.get(u["unit_id"], [])}
                    for u in units
                ],
            }

    def get_lesson(self, lesson_id: str) -> Dict[str, Any]:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM lessons WHERE lesson_id = ?", (lesson_id,)).fetchone()
            if not row:
                return {
                    "found": False,
                    "lesson_id": lesson_id,
                    "missing_materials_notice": f"Lesson '{lesson_id}' not found in indexed curriculum. Do not fabricate lesson details.",
                }
            chunks = conn.execute(
                "SELECT source_file, version, page_no, heading FROM knowledge_chunks WHERE lesson_id = ? ORDER BY page_no",
                (lesson_id,),
            ).fetchall()
            return {
                "found": True,
                "lesson_id": row["lesson_id"],
                "curriculum_id": row["curriculum_id"],
                "unit_id": row["unit_id"],
                "lesson_no": row["lesson_no"],
                "title": row["title"],
                "version": row["version"],
                "learning_objectives": json.loads(row["learning_objectives_json"]),
                "key_concepts": json.loads(row["key_concepts_json"]),
                "core_experiments": json.loads(row["core_experiments_json"]),
                "devices": json.loads(row["devices_json"]),
                "safety_rules": json.loads(row["safety_rules_json"]),
                "assessment_criteria": json.loads(row["assessment_criteria_json"]),
                "source_files": json.loads(row["source_files_json"]),
                "indexed_pages": [dict(c) for c in chunks],
            }

    def _has_active_assessment(self, teacher_id: Optional[str]) -> bool:
        if not teacher_id:
            return False
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT session_id FROM assessment_sessions WHERE teacher_id = ? AND status = 'in_progress' LIMIT 1",
                (teacher_id,),
            ).fetchone()
            return row is not None

    def search_knowledge(
        self,
        query: str,
        lesson_id: Optional[str] = None,
        limit: int = 5,
        teacher_id: Optional[str] = None,
        mode: str = SessionMode.LEARNING.value,
    ) -> Dict[str, Any]:
        if mode == SessionMode.ASSESSMENT.value or self._has_active_assessment(teacher_id):
            raise HarnessSecurityError(
                "Mode isolation violation: knowledge retrieval is locked during active formal assessment."
            )
        cleaned = re.sub(r"[^\w\u4e00-\u9fff\s]", " ", query).strip()
        results: List[Dict[str, Any]] = []
        with self.db.connect() as conn:
            if cleaned:
                # Primary LIKE fallback + FTS5 hybrid for CJK robustness in SQLite unicode61
                tokens = [t for t in cleaned.split() if t]
                fts_query = " OR ".join(f'"{t}"' for t in tokens)
                sql_fts = """
                    SELECT k.chunk_id, k.lesson_id, k.version, k.source_file, k.page_no,
                           k.timestamp_range, k.heading, k.content
                    FROM knowledge_chunks_fts f
                    JOIN knowledge_chunks k ON k.chunk_id = f.chunk_id
                    WHERE knowledge_chunks_fts MATCH ?
                """
                params: List[Any] = [fts_query]
                if lesson_id:
                    sql_fts += " AND k.lesson_id = ?"
                    params.append(lesson_id)
                sql_fts += " LIMIT ?"
                params.append(limit)
                try:
                    rows = conn.execute(sql_fts, params).fetchall()
                except Exception:
                    rows = []
                if not rows:
                    like_clauses = " OR ".join(["(heading LIKE ? OR content LIKE ?)"] * len(tokens))
                    like_params: List[Any] = []
                    for t in tokens:
                        like_params.extend([f"%{t}%", f"%{t}%"])
                    sql_like = f"""
                        SELECT chunk_id, lesson_id, version, source_file, page_no,
                               timestamp_range, heading, content
                        FROM knowledge_chunks
                        WHERE ({like_clauses})
                    """
                    if lesson_id:
                        sql_like += " AND lesson_id = ?"
                        like_params.append(lesson_id)
                    sql_like += " LIMIT ?"
                    like_params.append(limit)
                    rows = conn.execute(sql_like, like_params).fetchall()
                for r in rows:
                    results.append(
                        {
                            "chunk_id": r["chunk_id"],
                            "lesson_id": r["lesson_id"],
                            "version": r["version"],
                            "source_file": r["source_file"],
                            "page_no": r["page_no"],
                            "timestamp_range": r["timestamp_range"],
                            "heading": r["heading"],
                            "excerpt": r["content"][:320],
                        }
                    )
        if not results:
            return {
                "query": query,
                "lesson_id": lesson_id,
                "hits": [],
                "missing_materials_notice": (
                    f"No verified curriculum evidence found for query '{query}'"
                    + (f" in {lesson_id}" if lesson_id else "")
                    + ". Explicitly state missing material instead of inventing facts."
                ),
            }
        return {"query": query, "lesson_id": lesson_id, "hits": results, "missing_materials_notice": None}

    def get_demo(self, lesson_id: str) -> Dict[str, Any]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM demo_segments WHERE lesson_id = ? ORDER BY timestamp_range",
                (lesson_id,),
            ).fetchall()
        if not rows:
            return {
                "lesson_id": lesson_id,
                "segments": [],
                "missing_materials_notice": (
                    f"Demo video segments for {lesson_id} are not yet recorded/indexed. "
                    "Do not fabricate timestamps or transcript lines."
                ),
            }
        return {"lesson_id": lesson_id, "segments": [dict(r) for r in rows], "missing_materials_notice": None}

    # ------------------------------------------------------------------
    # 2. Teacher Profile, Goal Backward-Design & Learning Router
    # ------------------------------------------------------------------
    def upsert_teacher(
        self, teacher_id: str, display_name: str, group_id: str, claimed_lesson_id: str
    ) -> Dict[str, Any]:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO teachers (teacher_id, display_name, group_id, claimed_lesson_id, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(teacher_id) DO UPDATE SET
                    display_name=excluded.display_name, group_id=excluded.group_id,
                    claimed_lesson_id=excluded.claimed_lesson_id
                """,
                (teacher_id, display_name, group_id, claimed_lesson_id, utc_now()),
            )
            for dim in ALL_DIMENSIONS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO mastery_states (teacher_id, lesson_id, dimension, state, evidence_ids_json, updated_at)
                    VALUES (?, ?, ?, ?, '[]', ?)
                    """,
                    (teacher_id, claimed_lesson_id, dim, MasteryState.UNVERIFIED.value, utc_now()),
                )
        return self.get_teacher_profile(teacher_id)

    def get_teacher_profile(self, teacher_id: str) -> Dict[str, Any]:
        with self.db.connect() as conn:
            t = conn.execute("SELECT * FROM teachers WHERE teacher_id = ?", (teacher_id,)).fetchone()
            if not t:
                return {"found": False, "teacher_id": teacher_id}
            states = conn.execute(
                "SELECT lesson_id, dimension, state, evidence_ids_json, updated_at FROM mastery_states WHERE teacher_id = ?",
                (teacher_id,),
            ).fetchall()
            attempts_count = conn.execute(
                "SELECT COUNT(*) AS c FROM attempts WHERE teacher_id = ?", (teacher_id,)
            ).fetchone()["c"]
        return {
            "found": True,
            **dict(t),
            "attempts_count": attempts_count,
            "mastery_map": [
                {
                    "lesson_id": s["lesson_id"],
                    "dimension": s["dimension"],
                    "state": s["state"],
                    "evidence_ids": json.loads(s["evidence_ids_json"]),
                    "updated_at": s["updated_at"],
                }
                for s in states
            ],
        }

    def get_learning_goal(self, teacher_id: str, lesson_id: Optional[str] = None) -> Dict[str, Any]:
        profile = self.get_teacher_profile(teacher_id)
        if not profile.get("found"):
            return {"found": False, "error": f"Teacher '{teacher_id}' not registered."}
        target_lesson_id = lesson_id or profile["claimed_lesson_id"]
        lesson = self.get_lesson(target_lesson_id)
        backward_chain = [
            "1. 独立授课（20分钟代表试讲 + 40分钟完整标准课时录像通过人工审核）",
            "2. 课堂实施（设备安全操作、互动引导、课堂节奏与离线应急）",
            "3. 教学设计（目标—活动—证据对齐，课件个性优化不触碰科学/安全红线）",
            "4. 科学知识（准确区分AI与具身智能，基于课程知识库原文与实证证据讲解）",
        ]
        with self.db.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM learning_goals WHERE teacher_id = ? AND lesson_id = ? ORDER BY created_at DESC LIMIT 1",
                (teacher_id, target_lesson_id),
            ).fetchone()
            if not existing:
                goal_id = f"GOAL-{uuid.uuid4().hex[:8]}"
                stmt = f"能够独立备课、安全操控设备并完成 {target_lesson_id}（{lesson.get('title', '未索引课时')}）完整标准课时试讲与录像验收。"
                conn.execute(
                    """
                    INSERT INTO learning_goals (goal_id, teacher_id, lesson_id, target_statement, backward_chain_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (goal_id, teacher_id, target_lesson_id, stmt, json.dumps(backward_chain, ensure_ascii=False), utc_now()),
                )
            else:
                goal_id = existing["goal_id"]
                stmt = existing["target_statement"]
                backward_chain = json.loads(existing["backward_chain_json"])
        return {
            "found": True,
            "goal_id": goal_id,
            "teacher_id": teacher_id,
            "lesson_id": target_lesson_id,
            "target_statement": stmt,
            "backward_design_chain": backward_chain,
        }

    def get_next_task(self, teacher_id: str, lesson_id: Optional[str] = None) -> Dict[str, Any]:
        """Learning Router: diagnose lowest non-mastered competency and issue a 15-30 min attempt-first task."""
        if self._has_active_assessment(teacher_id):
            raise HarnessSecurityError(
                "Cannot dispatch learning task while a formal assessment session is in progress."
            )
        profile = self.get_teacher_profile(teacher_id)
        if not profile.get("found"):
            return {"found": False, "error": f"Teacher '{teacher_id}' not registered."}
        target_lesson_id = lesson_id or profile["claimed_lesson_id"]
        lesson = self.get_lesson(target_lesson_id)

        state_by_dim = {
            m["dimension"]: m["state"]
            for m in profile["mastery_map"]
            if m["lesson_id"] == target_lesson_id
        }
        # Priority order: needs_reinforcement -> unverified -> attempted -> mastered (skip!) -> transfer_verified (skip!)
        priority = {
            MasteryState.NEEDS_REINFORCEMENT.value: 0,
            MasteryState.UNVERIFIED.value: 1,
            MasteryState.ATTEMPTED.value: 2,
            MasteryState.MASTERED.value: 99,
            MasteryState.TRANSFER_VERIFIED.value: 100,
        }
        candidates = []
        skipped = []
        for dim in ALL_DIMENSIONS:
            st = state_by_dim.get(dim, MasteryState.UNVERIFIED.value)
            if st in (MasteryState.MASTERED.value, MasteryState.TRANSFER_VERIFIED.value):
                skipped.append({"dimension": dim, "state": st, "reason": "Verified mastery achieved; skipped."})
            else:
                candidates.append((priority[st], dim, st))

        if not candidates:
            return {
                "found": True,
                "all_learning_dimensions_mastered": True,
                "skipped_dimensions": skipped,
                "recommended_next_action": "Ready to start isolated formal Agent Assessment (start_assessment) and schedule human-reviewed full rehearsal.",
            }

        candidates.sort(key=lambda x: x[0])
        _, chosen_dim, current_state = candidates[0]
        skill_name = DIMENSION_TO_SKILL[chosen_dim]
        prompts = {
            GapCategory.SCIENTIFIC_KNOWLEDGE.value: (
                f"【先尝试再教学｜{target_lesson_id} 科学原理】在不查看参考答案的前提下，请用自己的话写一段2分钟讲解："
                f"本课《{lesson.get('title', target_lesson_id)}》核心科学概念是什么？如何向小学生说明“会动不等于智能”并给出可观察证据？"
            ),
            GapCategory.CHILD_FRIENDLY_EXPRESSION.value: (
                f"【先尝试再教学｜{target_lesson_id} 儿童化表达】假设三年级学生打断你问‘机器狗是不是自己长了脑子？’，"
                "请直接写出你的课堂原话回应（不超过120字），要求零术语堆砌、有生活类比与验证追问。"
            ),
            GapCategory.INSTRUCTIONAL_DESIGN.value: (
                f"【先尝试再教学｜{target_lesson_id} 教学设计】请列出本课40分钟的‘目标—活动—可观察学生表现—评价证据’四列对齐表，"
                "并指出你打算个性优化的1页课件及保护不变的科学/安全红线。"
            ),
            GapCategory.DEVICE_OPERATION_SAFETY.value: (
                f"【先尝试再教学｜{target_lesson_id} 设备安全与应急】请写出真机演示前安全检查清单（含安全距离与师生操控边界），"
                "以及现场断网/无响应时的离线备用切换话术（须保持科学诚信）。"
            ),
            GapCategory.TRANSFER_APPLICATION.value: (
                f"【迁移验证｜{target_lesson_id} 新情境迁移】如果把本课迁移到没有真机、只有离线视频与纸质学单的乡村小学教室，"
                "你如何重新组织互动并保证学生仍能基于可观察证据得出正确结论？"
            ),
        }
        task = LearningTask(
            task_id=f"TASK-{uuid.uuid4().hex[:8]}",
            lesson_id=target_lesson_id,
            mode=SessionMode.LEARNING.value,
            skill_name=skill_name,
            gap_category=chosen_dim,
            estimated_minutes=20,
            prompt=prompts[chosen_dim],
            attempt_first_required=True,
            evidence_required=[
                "原始独立作答（不得直接粘贴AI总结）",
                "课程知识库核对来源（文件/版本/页码）",
                "针对反馈的纠错与二次作答",
            ],
            citations=[
                {"source_file": f, "version": lesson.get("version", "unknown")}
                for f in lesson.get("source_files", [])[:3]
            ],
        )
        return {
            "found": True,
            "current_state": current_state,
            "skipped_dimensions": skipped,
            "task": task.to_dict(),
        }

    # ------------------------------------------------------------------
    # 3. Attempt Evidence, Feedback & Mastery Progression
    # ------------------------------------------------------------------
    def submit_attempt(
        self,
        teacher_id: str,
        lesson_id: str,
        task_id: str,
        dimension: str,
        raw_response: str,
        mode: str = SessionMode.LEARNING.value,
        attempt_round: int = 1,
        correction_notes: Optional[str] = None,
        is_transfer_check: bool = False,
        claimed_self_mastery: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Record verifiable attempt evidence and compute evidence-backed feedback & mastery state.

        Client-side self-report (claimed_self_mastery) is explicitly ignored for mastery elevation.
        """
        if mode == SessionMode.ASSESSMENT.value:
            raise HarnessSecurityError("Use submit_assessment for formal assessment mode, not submit_attempt.")
        if dimension not in ALL_DIMENSIONS:
            raise ValueError(f"Invalid competency dimension: {dimension}")
        if not raw_response or len(raw_response.strip()) < 20:
            raise ValueError("Attempt rejected: raw_response must be a substantive independent attempt (>= 20 chars), not a checkbox or stub.")

        if attempt_round < 1 or (attempt_round > 1 and not (correction_notes or "").strip()):
            raise ValueError("Revisions and transfer checks require correction notes.")
        payload_json = json.dumps(
            [lesson_id, task_id, dimension, raw_response, mode, attempt_round, correction_notes, is_transfer_check],
            ensure_ascii=False,
        )

        attempt_id = f"ATT-{uuid.uuid4().hex[:8]}"
        lesson = self.get_lesson(lesson_id)
        search_res = self.search_knowledge(
            query=f"{lesson.get('title', '')} {dimension} " + " ".join(lesson.get("key_concepts", []))[:360],
            lesson_id=lesson_id,
            limit=3,
            teacher_id=teacher_id,
            mode=mode,
        )
        citations = [
            Citation(
                source_file=h["source_file"],
                version=h["version"],
                page_no=h["page_no"],
                timestamp_range=h["timestamp_range"],
                excerpt=h["excerpt"][:140],
            )
            for h in search_res.get("hits", [])
        ]

        # Deterministic pedagogical diagnostics (negation-aware so refuting a misconception is not penalized)
        def _has_unnegated_phrase(text: str, phrase: str) -> bool:
            neg_before = ("不是", "并非", "不等于", "不能", "绝不", "不要", "不可", "禁止", "不得", "反驳", "纠正", "驳斥", "避免", "破除", "澄清", "批判")
            neg_after = ("是错", "的误区", "错误观点", "不成立", "不对", "的说法不对")
            start = 0
            while True:
                idx = text.find(phrase, start)
                if idx == -1:
                    return False
                before_win = text[max(0, idx - 14):idx]
                after_win = text[idx + len(phrase):idx + len(phrase) + 8]
                if not any(c in before_win for c in neg_before) and not any(c in after_win for c in neg_after):
                    return True
                start = idx + len(phrase)

        misconceptions = []
        if any(_has_unnegated_phrase(raw_response, p) for p in ("会动就是智能", "风扇是具身智能", "风扇也是具身智能")):
            misconceptions.append("科学概念错误：将‘会动/通电运转’等同于‘人工智能/具身智能’。")
        if any(_has_unnegated_phrase(raw_response, p) for p in ("假装现场成功", "让学生直接遥控", "让学生随便操作真机")):
            misconceptions.append("设备安全/科学诚信红线违规：不得假装现场演示成功或违反师生真机控制边界。")

        evidence_signals = ["证据", "观察", "感知", "判断", "行动", "安全", "离线", "对比", "提问", "互动", "目标"]
        matched_signals = [kw for kw in evidence_signals if kw in raw_response]

        achieved: List[str] = []
        gaps: List[str] = []
        improvements: List[str] = []

        if len(raw_response.strip()) >= 40:
            achieved.append("已完成独立原始作答（保留真实思考过程，非空壳勾选）。")
        if matched_signals:
            achieved.append(f"回答涵盖关键教学/科学要素：{', '.join(matched_signals[:6])}。")
        if misconceptions:
            gaps.extend(misconceptions)
            improvements.append("回到课程原件核对 AI vs 具身智能定义及设备安全红线，写明纠错说明并重新作答。")
        if len(matched_signals) < 3:
            gaps.append("可观察课堂证据或科学原理链条（感知—判断—行动—人的责任）不够具体。")
            improvements.append("补充至少 1 个小学生能亲眼观察并复核的具体课堂证据与提问话术。")

        if misconceptions or len(matched_signals) < 3:
            new_state = MasteryState.NEEDS_REINFORCEMENT.value
            next_verify = "请针对上述不足修改后提交第 2 轮纠错作答（保留原始作答与纠错对照）。"
        elif not citations:
            new_state = MasteryState.ATTEMPTED.value
            next_verify = "补齐可核对课程来源后再评定掌握或迁移。语句匹配仅供诊断。"
        elif is_transfer_check and attempt_round >= 3 and correction_notes and citations:
            new_state = MasteryState.TRANSFER_VERIFIED.value
            next_verify = "本维度已通过新情境迁移验证，可进入下一未掌握维度或预约正式考核。"
        elif attempt_round >= 2 and correction_notes and citations:
            new_state = MasteryState.MASTERED.value
            next_verify = "请在新情境中完成一次迁移验证（is_transfer_check=true）以升级为 transfer_verified。"
        else:
            new_state = MasteryState.ATTEMPTED.value
            next_verify = "已完成首次尝试；请结合课程引用原文补充一轮追问/纠错后再次验证。"

        feedback = FeedbackCard(
            what_was_achieved=achieved or ["已提交独立尝试文本。"],
            specific_gaps=gaps or ["未发现明显概念或安全红线错误，可进一步通过新情境迁移验证巩固。"],
            evidence_citations=citations,
            gap_categories=[dimension] if gaps else [],
            actionable_improvements=improvements or ["尝试将该讲解迁移到无真机离线情境或不同年级班情。"],
            next_verification_task=next_verify,
            missing_materials_notice=search_res.get("missing_materials_notice"),
        )

        feedback_id = f"FB-{uuid.uuid4().hex[:8]}"
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute(
                "SELECT 1 FROM assessment_sessions WHERE teacher_id=? AND status='in_progress'", (teacher_id,)
            ).fetchone():
                raise HarnessSecurityError("Learning evidence is locked during formal assessment.")
            if request_id:
                prior = conn.execute(
                    "SELECT payload_json, result_json FROM attempt_requests WHERE teacher_id=? AND request_id=?",
                    (teacher_id, request_id),
                ).fetchone()
                if prior:
                    if prior["payload_json"] != payload_json:
                        raise ValueError("Request ID already used with a different payload.")
                    return json.loads(prior["result_json"])
            prior_round = conn.execute(
                """SELECT attempt_round, mode, raw_response FROM attempts
                   WHERE teacher_id=? AND lesson_id=? AND task_id=?
                   ORDER BY attempt_round DESC LIMIT 1""", (teacher_id, lesson_id, task_id),
            ).fetchone()
            if attempt_round != (prior_round["attempt_round"] + 1 if prior_round else 1):
                raise ValueError("Attempt rounds must be submitted sequentially.")
            if prior_round and prior_round["mode"] != mode:
                raise ValueError("Retry must use the original mode.")
            if is_transfer_check:
                if attempt_round < 3 or raw_response.strip() == prior_round["raw_response"].strip():
                    raise ValueError("Transfer requires a revision and a distinct response to a new scenario.")
            conn.execute(
                """
                INSERT INTO attempts (
                    attempt_id, teacher_id, lesson_id, task_id, mode, attempt_round,
                    raw_response, correction_notes, is_transfer_check, citations_used_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    attempt_id,
                    teacher_id,
                    lesson_id,
                    task_id,
                    mode,
                    attempt_round,
                    raw_response,
                    correction_notes,
                    1 if is_transfer_check else 0,
                    json.dumps([c.to_dict() for c in citations], ensure_ascii=False),
                    utc_now(),
                ),
            )
            conn.execute(
                """
                INSERT INTO feedback_records (feedback_id, attempt_id, teacher_id, lesson_id, feedback_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (feedback_id, attempt_id, teacher_id, lesson_id, json.dumps(feedback.to_dict(), ensure_ascii=False), utc_now()),
            )
            existing = conn.execute(
                "SELECT evidence_ids_json FROM mastery_states WHERE teacher_id = ? AND lesson_id = ? AND dimension = ?",
                (teacher_id, lesson_id, dimension),
            ).fetchone()
            ev_ids = json.loads(existing["evidence_ids_json"]) if existing else []
            ev_ids.append(attempt_id)
            conn.execute(
                """
                INSERT OR REPLACE INTO mastery_states (teacher_id, lesson_id, dimension, state, evidence_ids_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (teacher_id, lesson_id, dimension, new_state, json.dumps(ev_ids), utc_now()),
            )

            result = {
                "attempt_id": attempt_id, "feedback_id": feedback_id, "dimension": dimension,
                "new_mastery_state": new_state,
                "self_report_override_ignored": bool(claimed_self_mastery),
                "feedback": feedback.to_dict(),
            }
            if request_id:
                conn.execute("INSERT INTO attempt_requests VALUES (?, ?, ?, ?)", (
                    teacher_id, request_id, payload_json, json.dumps(result, ensure_ascii=False),
                ))
        return result

    def record_feedback(
        self, attempt_id: str, teacher_id: str, lesson_id: str, feedback_card: Dict[str, Any]
    ) -> Dict[str, Any]:
        required_keys = [
            "what_was_achieved",
            "specific_gaps",
            "evidence_citations",
            "gap_categories",
            "actionable_improvements",
            "next_verification_task",
        ]
        missing = [k for k in required_keys if k not in feedback_card]
        if missing:
            raise ValueError(f"FeedbackCard missing required structured fields: {missing}")
        feedback_id = f"FB-{uuid.uuid4().hex[:8]}"
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO feedback_records (feedback_id, attempt_id, teacher_id, lesson_id, feedback_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (feedback_id, attempt_id, teacher_id, lesson_id, json.dumps(feedback_card, ensure_ascii=False), utc_now()),
            )
        return {"feedback_id": feedback_id, "attempt_id": attempt_id, "recorded": True}

    # ------------------------------------------------------------------
    # 4. PPT / Lesson Plan Red-Line Protection Review
    # ------------------------------------------------------------------
    def review_ppt(
        self,
        teacher_id: str,
        lesson_id: str,
        proposed_changes: List[Dict[str, str]],
    ) -> Dict[str, Any]:
        """Inspect slide/lesson edits: allow expression/example/interaction/visual personalization,
        block modifications that corrupt scientific facts, objectives, core experiments, rubrics, or safety rules.
        """
        protected_fields = {
            "scientific_facts",
            "learning_objectives",
            "core_experiments",
            "assessment_criteria",
            "device_safety_rules",
        }
        allowed_fields = {"expression", "example", "interaction", "visual_layout", "transition"}
        forbidden_phrases = [
            "会动就是智能",
            "电风扇也是人工智能",
            "让学生自由操控真机",
            "删除安全距离",
            "跳过离线说明",
            "假装现场演示成功",
        ]

        violations: List[Dict[str, Any]] = []
        accepted: List[Dict[str, Any]] = []
        for idx, ch in enumerate(proposed_changes):
            field = ch.get("target_category", "")
            before = ch.get("before", "")
            after = ch.get("after", "")
            page = ch.get("page_no", "unknown")

            if field in protected_fields and before.strip() != after.strip():
                violations.append(
                    {
                        "change_index": idx,
                        "page_no": page,
                        "reason": f"Attempted to alter protected invariant '{field}'. Scientific facts, objectives, core experiments, assessment criteria, and safety rules must remain intact.",
                    }
                )
                continue
            def _ppt_unnegated(text: str, phrase: str) -> bool:
                neg_before = ("不是", "并非", "不等于", "不能", "绝不", "不要", "不可", "禁止", "不得", "反驳", "纠正", "破除")
                neg_after = ("是错", "的误区", "错误观点", "不成立")
                pos = 0
                while True:
                    i = text.find(phrase, pos)
                    if i == -1:
                        return False
                    bw = text[max(0, i - 14):i]
                    aw = text[i + len(phrase):i + len(phrase) + 8]
                    if not any(c in bw for c in neg_before) and not any(c in aw for c in neg_after):
                        return True
                    pos = i + len(phrase)

            hit_bad = [p for p in forbidden_phrases if _ppt_unnegated(after, p)]
            if hit_bad:
                violations.append(
                    {
                        "change_index": idx,
                        "page_no": page,
                        "reason": f"Red-line content violation detected in personalized text: {hit_bad}",
                    }
                )
                continue
            if field not in allowed_fields:
                violations.append(
                    {
                        "change_index": idx,
                        "page_no": page,
                        "reason": f"Unrecognized edit category '{field}'. Must explicitly declare one of {sorted(allowed_fields)}.",
                    }
                )
                continue
            accepted.append({"change_index": idx, "page_no": page, "target_category": field, "status": "allowed_with_diff_logged"})

        passed = len(violations) == 0
        review_id = f"PPTR-{uuid.uuid4().hex[:8]}"
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO ppt_reviews (review_id, teacher_id, lesson_id, diff_summary_json, red_line_violations_json, passed, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review_id,
                    teacher_id,
                    lesson_id,
                    json.dumps(accepted, ensure_ascii=False),
                    json.dumps(violations, ensure_ascii=False),
                    1 if passed else 0,
                    utc_now(),
                ),
            )
        return {
            "review_id": review_id,
            "lesson_id": lesson_id,
            "passed": passed,
            "accepted_personalizations": accepted,
            "red_line_violations": violations,
        }

    # ------------------------------------------------------------------
    # 5. Isolated Formal Assessment (Anti-Cheat, Server-Side Scoring)
    # ------------------------------------------------------------------
    def start_assessment(self, teacher_id: str, lesson_id: str) -> Dict[str, Any]:
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute(
                "SELECT 1 FROM assessment_sessions WHERE teacher_id=? AND status='in_progress'", (teacher_id,)
            ).fetchone():
                raise HarnessSecurityError("An assessment is already active.")
            items = conn.execute(
                "SELECT item_id, category, hard_gate, prompt FROM assessment_items WHERE lesson_id = ? ORDER BY item_id",
                (lesson_id,),
            ).fetchall()
            if not items:
                return {
                    "started": False,
                    "missing_materials_notice": f"No assessment items configured for {lesson_id}.",
                }
            session_id = f"ASSESS-{uuid.uuid4().hex[:8]}"
            item_ids = [i["item_id"] for i in items]
            conn.execute(
                """
                INSERT INTO assessment_sessions (session_id, teacher_id, lesson_id, status, item_ids_json, started_at)
                VALUES (?, ?, ?, 'in_progress', ?, ?)
                """,
                (session_id, teacher_id, lesson_id, json.dumps(item_ids), utc_now()),
            )
        self.db.log_event(
            actor=teacher_id,
            action="start_assessment",
            mode=SessionMode.ASSESSMENT.value,
            payload={"session_id": session_id, "lesson_id": lesson_id},
        )
        return {
            "started": True,
            "session_id": session_id,
            "mode": SessionMode.ASSESSMENT.value,
            "proctoring_rules": [
                "正式考核模式已锁定：作答期间禁止提示答案、禁止调用知识库检索解题。",
                "得分由服务端依据课程标准与硬性安全/科学红线独立判定，不采信客户端自报分数。",
                "通过 Agent 专项考核不等于自动获得授课资质，仍须通过人工实操与完整录像审核。",
            ],
            "items": [dict(i) for i in items],
        }

    def submit_assessment(
        self,
        session_id: str,
        teacher_id: str,
        answers: Dict[str, str],
        client_reported_score: Optional[float] = None,
    ) -> Dict[str, Any]:
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            sess = conn.execute(
                "SELECT * FROM assessment_sessions WHERE session_id = ? AND teacher_id = ?",
                (session_id, teacher_id),
            ).fetchone()
            if not sess:
                raise ValueError(f"Assessment session '{session_id}' not found for teacher '{teacher_id}'.")
            if sess["status"] != "in_progress":
                raise HarnessSecurityError("Assessment session already submitted and locked.")

            item_ids = json.loads(sess["item_ids_json"])
            if set(answers) != set(item_ids) or any(
                not isinstance(answer, str) or not answer.strip() for answer in answers.values()
            ):
                raise ValueError("Submit one substantive answer for every assessment item.")
            details: List[Dict[str, Any]] = []
            total_points = 0.0
            all_hard_gates_passed = True

            for iid in item_ids:
                item = conn.execute("SELECT * FROM assessment_items WHERE item_id = ?", (iid,)).fetchone()
                ans = (answers.get(iid) or "").strip()
                req = json.loads(item["required_concepts_json"])
                forb = json.loads(item["forbidden_misconceptions_json"])
                refs = json.loads(item["reference_citations_json"])

                matched = [c for c in req if c in ans]
                hit_forb = [f for f in forb if f in ans]
                coverage = (len(matched) / len(req)) if req else 1.0
                item_score = 0.0 if hit_forb else round(coverage * 100.0, 2)
                item_passed = (not hit_forb) and (coverage >= 0.75)
                if item["hard_gate"] and not item_passed:
                    all_hard_gates_passed = False
                total_points += item_score
                details.append(
                    {
                        "item_id": iid,
                        "category": item["category"],
                        "hard_gate": bool(item["hard_gate"]),
                        "server_item_score": item_score,
                        "passed": item_passed,
                        "matched_concepts": matched,
                        "missing_concepts": [c for c in req if c not in ans],
                        "forbidden_misconceptions_triggered": hit_forb,
                        "reference_citations": refs,
                    }
                )

            final_score = round(total_points / len(item_ids), 2) if item_ids else 0.0
            overall_passed = all_hard_gates_passed and final_score >= 80.0
            conn.execute(
                """
                UPDATE assessment_sessions
                SET status = 'submitted', answers_json = ?, server_score = ?,
                    hard_gates_passed = ?, grading_detail_json = ?, submitted_at = ?
                WHERE session_id = ?
                """,
                (
                    json.dumps(answers, ensure_ascii=False),
                    final_score,
                    1 if overall_passed else 0,
                    json.dumps(details, ensure_ascii=False),
                    utc_now(),
                    session_id,
                ),
            )

        self.db.log_event(
            actor=teacher_id,
            action="submit_assessment",
            mode=SessionMode.ASSESSMENT.value,
            payload={
                "session_id": session_id,
                "server_score": final_score,
                "passed": overall_passed,
                "client_reported_score_ignored": client_reported_score is not None,
            },
        )
        return {
            "session_id": session_id,
            "server_score": final_score,
            "hard_gates_passed": overall_passed,
            "client_reported_score_ignored": client_reported_score is not None,
            "human_qualification_notice": "Agent 专项考核结果仅作为结业与准入前置条件之一；真实教学能力与授课资质必须由教研组人工审核授予。",
            "grading_detail": details,
        }

    # ------------------------------------------------------------------
    # 6. Artifact Submission, Peer/Cohort/Research Evaluation & Human Gates
    # ------------------------------------------------------------------
    def submit_artifact(
        self,
        teacher_id: str,
        lesson_id: str,
        artifact_type: str,
        file_path_or_ref: str,
        contains_raw_qa: bool = False,
        privacy_scrubbed: bool = False,
        authorization_scope: str = "internal_training_only",
    ) -> Dict[str, Any]:
        profile = self.get_teacher_profile(teacher_id)
        if not profile.get("found"):
            raise ValueError(f"Teacher '{teacher_id}' not registered.")
        if not privacy_scrubbed:
            raise HarnessSecurityError(
                "Artifact submission blocked: must confirm keys/credentials/private chat removed (privacy_scrubbed=True)."
            )
        if artifact_type == "agent_qa_record" and not contains_raw_qa:
            raise ValueError(
                "Agent QA artifact must retain original raw Q&A / attempt / feedback / correction (contains_raw_qa=True), not AI summary only."
            )
        archive_key = f"{profile['group_id']}_{profile['display_name']}_{lesson_id}"
        artifact_id = f"ART-{uuid.uuid4().hex[:8]}"
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO artifacts (
                    artifact_id, teacher_id, lesson_id, artifact_type, file_path_or_ref,
                    archive_key, contains_raw_qa, privacy_scrubbed, authorization_scope, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    artifact_id,
                    teacher_id,
                    lesson_id,
                    artifact_type,
                    file_path_or_ref,
                    archive_key,
                    1 if contains_raw_qa else 0,
                    1 if privacy_scrubbed else 0,
                    authorization_scope,
                    utc_now(),
                ),
            )
        return {
            "artifact_id": artifact_id,
            "archive_key": archive_key,
            "artifact_type": artifact_type,
            "authorization_scope": authorization_scope,
            "status": "submitted_pending_human_review",
        }

    def record_peer_evaluation(
        self,
        trainee_id: str,
        evaluator_id: str,
        lesson_id: str,
        channel: str,
        scores: Dict[str, float],
        strengths: str,
        gaps: str,
        improvement_if_teaching: str,
    ) -> Dict[str, Any]:
        if channel not in ("peer_group", "public_cohort", "teaching_research"):
            raise ValueError(f"Invalid evaluation channel: {channel}")
        if not strengths.strip() or not gaps.strip() or not improvement_if_teaching.strip():
            raise ValueError("Peer critique must include all 3 mandatory items: 值得学习的地方 / 欠缺的点 / 如果是我讲怎么改.")
        total = round(sum(float(v) for v in scores.values()), 2)
        if total < 0 or total > 100:
            raise ValueError(f"Total score must be in [0, 100], got {total}")
        rid = f"REV-{uuid.uuid4().hex[:8]}"
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO peer_reviews (
                    peer_review_id, trainee_id, evaluator_id, lesson_id, channel,
                    scores_json, total_score, strengths, gaps, improvement_if_teaching, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    trainee_id,
                    evaluator_id,
                    lesson_id,
                    channel,
                    json.dumps(scores, ensure_ascii=False),
                    total,
                    strengths.strip(),
                    gaps.strip(),
                    improvement_if_teaching.strip(),
                    utc_now(),
                ),
            )
        return {"peer_review_id": rid, "excluded_as_self_eval": trainee_id == evaluator_id, "total_score": total}

    def compute_lesson_evaluation_score(self, trainee_id: str, lesson_id: str) -> Dict[str, Any]:
        """Compute proposed 20% peer_group + 30% public_cohort + 50% teaching_research score.
        Excludes self-evaluations and flags anomalous scores (>15 pts from channel median).
        """
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM peer_reviews WHERE trainee_id = ? AND lesson_id = ?",
                (trainee_id, lesson_id),
            ).fetchall()

        by_channel: Dict[str, List[Dict[str, Any]]] = {
            "peer_group": [],
            "public_cohort": [],
            "teaching_research": [],
        }
        excluded_self_count = 0
        for r in rows:
            if r["evaluator_id"] == trainee_id:
                excluded_self_count += 1
                continue
            by_channel[r["channel"]].append(dict(r))

        anomalies: List[Dict[str, Any]] = []
        channel_avg: Dict[str, Optional[float]] = {}
        for ch, items in by_channel.items():
            if not items:
                channel_avg[ch] = None
                continue
            vals = [float(i["total_score"]) for i in items]
            med = statistics.median(vals)
            for i in items:
                if abs(float(i["total_score"]) - med) > 15.0:
                    anomalies.append(
                        {
                            "peer_review_id": i["peer_review_id"],
                            "channel": ch,
                            "evaluator_id": i["evaluator_id"],
                            "score": i["total_score"],
                            "channel_median": med,
                            "reason": "Score deviates > 15 points from channel median; requires human review.",
                        }
                    )
            channel_avg[ch] = round(statistics.mean(vals), 2)

        weighted = None
        if all(channel_avg[c] is not None for c in ("peer_group", "public_cohort", "teaching_research")):
            weighted = round(
                channel_avg["peer_group"] * 0.20
                + channel_avg["public_cohort"] * 0.30
                + channel_avg["teaching_research"] * 0.50,
                2,
            )
        return {
            "trainee_id": trainee_id,
            "lesson_id": lesson_id,
            "excluded_self_evaluations": excluded_self_count,
            "channel_averages": channel_avg,
            "weighted_lesson_score": weighted,
            "anomalies_for_human_review": anomalies,
            "policy_note": "Lesson evaluation weighting (20/30/50) is distinct from graduation composite scoring; never double-count.",
        }

    def record_human_review(
        self,
        teacher_id: str,
        lesson_id: str,
        reviewer_name: str,
        review_scope: str,
        decision: str,
        comments: str,
    ) -> Dict[str, Any]:
        if not reviewer_name.strip() or re.fullmatch(r"(?:ai[-_ ]?)?(?:agent|bot|auto|system|ai)", reviewer_name.strip(), re.I):
            raise HarnessSecurityError(
                "Human-in-the-loop gate violation: an AI agent cannot sign off device safety, video review, or teaching qualification."
            )
        if decision not in [d.value for d in ReviewDecision]:
            raise ValueError(f"Invalid decision: {decision}")
        hr_id = f"HR-{uuid.uuid4().hex[:8]}"
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO human_reviews (human_review_id, teacher_id, lesson_id, reviewer_name, review_scope, decision, comments, reviewed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (hr_id, teacher_id, lesson_id, reviewer_name, review_scope, decision, comments, utc_now()),
            )
        return {"human_review_id": hr_id, "reviewer_name": reviewer_name, "review_scope": review_scope, "decision": decision}

    def get_review_status(self, teacher_id: str, lesson_id: Optional[str] = None) -> Dict[str, Any]:
        profile = self.get_teacher_profile(teacher_id)
        if not profile.get("found"):
            return {"found": False, "teacher_id": teacher_id}
        target_lesson = lesson_id or profile["claimed_lesson_id"]
        with self.db.connect() as conn:
            assess = conn.execute(
                """
                SELECT session_id, server_score, hard_gates_passed, submitted_at
                FROM assessment_sessions
                WHERE teacher_id = ? AND lesson_id = ? AND status = 'submitted'
                ORDER BY submitted_at DESC LIMIT 1
                """,
                (teacher_id, target_lesson),
            ).fetchone()
            arts = conn.execute(
                "SELECT artifact_id, artifact_type, archive_key, authorization_scope FROM artifacts WHERE teacher_id = ? AND lesson_id = ?",
                (teacher_id, target_lesson),
            ).fetchall()
            hrevs = conn.execute(
                "SELECT human_review_id, reviewer_name, review_scope, decision, comments, reviewed_at FROM human_reviews WHERE teacher_id = ? AND lesson_id = ? ORDER BY reviewed_at, rowid",
                (teacher_id, target_lesson),
            ).fetchall()
        return {
            "found": True,
            "teacher_id": teacher_id,
            "lesson_id": target_lesson,
            "agent_assessment": dict(assess) if assess else None,
            "submitted_artifacts": [dict(a) for a in arts],
            "human_reviews": [dict(h) for h in hrevs],
            "lesson_evaluation": self.compute_lesson_evaluation_score(teacher_id, target_lesson),
        }

    def get_certificate(
        self, teacher_id: str, lesson_id: str, certificate_type: str = "pre_service_completion"
    ) -> Dict[str, Any]:
        """Verify eligibility for internal certificate. Strictly requires human sign-off; Agent NEVER auto-grants."""
        status = self.get_review_status(teacher_id, lesson_id)
        if not status.get("found"):
            return {"eligible": False, "status": "teacher_not_found"}

        blockers: List[str] = []
        assess = status.get("agent_assessment")
        if not assess or not assess.get("hard_gates_passed"):
            blockers.append("Agent 专项考核（硬性科学知识与设备安全门槛）尚未通过。")

        latest_reviews = {h["review_scope"]: h for h in status.get("human_reviews", [])}
        approved_scopes = {
            scope: review["reviewer_name"] for scope, review in latest_reviews.items()
            if review["decision"] == ReviewDecision.APPROVED.value
        }
        for required_scope, label in [
            ("device_safety", "设备安全实操人工审核"),
            ("full_lesson_video", "完整标准课时录像人工审核"),
            ("qualification_signoff", "教研组最终人工签审"),
        ]:
            if required_scope not in approved_scopes:
                blockers.append(f"缺少教研人工验收：{label}（Agent 不得自动授予资质）。")

        disclaimer = (
            "本证书仅用于本项目内部岗前培训结业或指定课时内部教学准入参考，"
            "不构成国家教师资格、职业资格认证或高校学分认证。"
        )
        if blockers:
            return {
                "eligible": False,
                "certificate_type": certificate_type,
                "status": "pending_human_signoff" if (assess and assess.get("hard_gates_passed")) else "ineligible",
                "blockers": blockers,
                "agent_auto_grant_allowed": False,
                "scope_disclaimer": disclaimer,
            }

        return {
            "eligible": True,
            "certificate_type": certificate_type,
            "status": "approved_by_human_review",
            "teacher_id": teacher_id,
            "lesson_id": lesson_id,
            "approved_by": approved_scopes,
            "agent_auto_grant_allowed": False,
            "scope_disclaimer": disclaimer,
        }
