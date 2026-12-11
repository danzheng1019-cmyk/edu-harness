"""Core domain models for AI Education Harness."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class SessionMode(str, Enum):
    LEARNING = "learning"
    REHEARSAL = "rehearsal"
    ASSESSMENT = "assessment"
    CLASSROOM_LIVE = "classroom_live"


class MasteryState(str, Enum):
    UNVERIFIED = "unverified"
    ATTEMPTED = "attempted"
    NEEDS_REINFORCEMENT = "needs_reinforcement"
    MASTERED = "mastered"
    TRANSFER_VERIFIED = "transfer_verified"


class GapCategory(str, Enum):
    SCIENTIFIC_KNOWLEDGE = "scientific_knowledge"
    CHILD_FRIENDLY_EXPRESSION = "child_friendly_expression"
    INSTRUCTIONAL_DESIGN = "instructional_design"
    DEVICE_OPERATION_SAFETY = "device_operation_safety"
    TRANSFER_APPLICATION = "transfer_application"


class ReviewDecision(str, Enum):
    PENDING_HUMAN_REVIEW = "pending_human_review"
    NEEDS_REVISION = "needs_revision"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass
class Citation:
    source_file: str
    version: str
    page_no: Optional[int] = None
    timestamp_range: Optional[str] = None
    excerpt: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FeedbackCard:
    """Structured pedagogical feedback required by the Education Harness control law."""

    what_was_achieved: List[str]
    specific_gaps: List[str]
    evidence_citations: List[Citation]
    gap_categories: List[str]
    actionable_improvements: List[str]
    next_verification_task: str
    missing_materials_notice: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["evidence_citations"] = [c.to_dict() for c in self.evidence_citations]
        return data


@dataclass
class LearningTask:
    task_id: str
    lesson_id: str
    mode: str
    skill_name: str
    gap_category: str
    estimated_minutes: int
    prompt: str
    attempt_first_required: bool = True
    evidence_required: List[str] = field(default_factory=list)
    citations: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
