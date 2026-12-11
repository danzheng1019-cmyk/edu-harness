"""Goal-Oriented Prerequisite Skill-Graph Scheduler.

Inspired by `GeminiLight/gen-mentor` (WWW 2025 Oral, CC0-1.0) and `oppia/oppia`
mastery prerequisites. Complements EducationHarnessEngine without replacing existing
Learning Router methods: refines a learner's goal into an ordered prerequisite graph,
skips verified-mastered nodes, and schedules the next unlocked frontier skill.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Set

MASTERED_STATES = {"mastered", "transfer_verified"}


@dataclass
class SkillNode:
    node_id: str
    title: str
    pillar: str
    prerequisites: List[str] = field(default_factory=list)
    estimated_minutes: int = 20
    recommended_task_type: str = "multiturn_socratic"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def default_teacher_skill_graph() -> List[SkillNode]:
    """Standard backward-designed prerequisite DAG for teacher readiness."""
    return [
        SkillNode(
            node_id="scientific_knowledge",
            title="核心科学概念与误区辨析",
            pillar="subject_competence",
            prerequisites=[],
            estimated_minutes=20,
            recommended_task_type="diagnose_and_correct",
        ),
        SkillNode(
            node_id="child_friendly_expression",
            title="学段适配表达与提问链",
            pillar="pedagogical_action",
            prerequisites=["scientific_knowledge"],
            estimated_minutes=20,
            recommended_task_type="multiturn_socratic",
        ),
        SkillNode(
            node_id="instructional_design",
            title="目标—活动—证据教学设计与课件红线",
            pillar="curriculum_grounding",
            prerequisites=["scientific_knowledge"],
            estimated_minutes=25,
            recommended_task_type="knowledge_point",
        ),
        SkillNode(
            node_id="device_operation_safety",
            title="实验/设备安全规范与离线应急诚信",
            pillar="pedagogical_action",
            prerequisites=["instructional_design"],
            estimated_minutes=20,
            recommended_task_type="diagnose_and_correct",
        ),
        SkillNode(
            node_id="transfer_application",
            title="新情境独立迁移与完整试讲准备",
            pillar="pedagogical_action",
            prerequisites=["child_friendly_expression", "instructional_design", "device_operation_safety"],
            estimated_minutes=30,
            recommended_task_type="transfer_probe",
        ),
    ]


def schedule_learning_path(
    nodes: List[SkillNode],
    mastery_by_node: Dict[str, str],
) -> Dict[str, Any]:
    """Compute a personalized prerequisite-respecting learning schedule.

    - Skips any node already in `mastered` or `transfer_verified`.
    - Prioritizes unlocked `needs_reinforcement` nodes before `unverified`/`attempted`.
    - Detects prerequisite cycles cleanly instead of looping infinitely.
    """
    node_map = {n.node_id: n for n in nodes}
    # Cycle check via DFS
    visiting: Set[str] = set()
    visited: Set[str] = set()

    def _check_cycle(nid: str) -> None:
        if nid in visiting:
            raise ValueError(f"Prerequisite cycle detected involving '{nid}'.")
        if nid in visited:
            return
        visiting.add(nid)
        for pre in node_map[nid].prerequisites:
            if pre not in node_map:
                raise ValueError(f"Unknown prerequisite '{pre}' referenced by '{nid}'.")
            _check_cycle(pre)
        visiting.remove(nid)
        visited.add(nid)

    for nid in node_map:
        _check_cycle(nid)

    skipped: List[Dict[str, str]] = []
    unlocked_frontier: List[Dict[str, Any]] = []
    locked_downstream: List[Dict[str, Any]] = []

    priority = {"needs_reinforcement": 0, "unverified": 1, "attempted": 2}

    for node in nodes:
        st = mastery_by_node.get(node.node_id, "unverified")
        if st in MASTERED_STATES:
            skipped.append({"node_id": node.node_id, "title": node.title, "state": st})
            continue
        unmet = [p for p in node.prerequisites if mastery_by_node.get(p, "unverified") not in MASTERED_STATES]
        if unmet:
            locked_downstream.append(
                {**node.to_dict(), "state": st, "waiting_on_prerequisites": unmet}
            )
        else:
            unlocked_frontier.append({**node.to_dict(), "state": st, "_prio": priority.get(st, 3)})

    unlocked_frontier.sort(key=lambda x: x["_prio"])
    for item in unlocked_frontier:
        item.pop("_prio", None)

    return {
        "next_recommended": unlocked_frontier[0] if unlocked_frontier else None,
        "unlocked_frontier": unlocked_frontier,
        "locked_downstream": locked_downstream,
        "skipped_mastered": skipped,
        "all_mastered": len(unlocked_frontier) == 0 and len(locked_downstream) == 0,
    }
