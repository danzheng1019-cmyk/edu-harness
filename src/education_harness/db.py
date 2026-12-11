"""SQLite + FTS5 Three-Bank Storage for AI Education Harness.

Three Banks:
1. Curriculum Knowledge Bank: curricula, units, lessons, knowledge_chunks (FTS5), demo_segments, assessment_items
2. Teaching Practice Bank: teachers, learning_goals, attempts, feedback_records, ppt_reviews, artifacts, peer_reviews
3. Competency & Assessment Bank: mastery_states, assessment_sessions, human_reviews, certificates, audit_events
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

-- 1. Curriculum Knowledge Bank
CREATE TABLE IF NOT EXISTS curricula (
    curriculum_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    version TEXT NOT NULL,
    license TEXT NOT NULL,
    is_private INTEGER NOT NULL DEFAULT 1,
    source_root TEXT,
    ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS units (
    unit_id TEXT PRIMARY KEY,
    curriculum_id TEXT NOT NULL REFERENCES curricula(curriculum_id) ON DELETE CASCADE,
    unit_no INTEGER NOT NULL,
    title TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lessons (
    lesson_id TEXT PRIMARY KEY,
    curriculum_id TEXT NOT NULL REFERENCES curricula(curriculum_id) ON DELETE CASCADE,
    unit_id TEXT NOT NULL REFERENCES units(unit_id) ON DELETE CASCADE,
    lesson_no INTEGER NOT NULL,
    title TEXT NOT NULL,
    version TEXT NOT NULL,
    learning_objectives_json TEXT NOT NULL DEFAULT '[]',
    key_concepts_json TEXT NOT NULL DEFAULT '[]',
    core_experiments_json TEXT NOT NULL DEFAULT '[]',
    devices_json TEXT NOT NULL DEFAULT '[]',
    safety_rules_json TEXT NOT NULL DEFAULT '[]',
    assessment_criteria_json TEXT NOT NULL DEFAULT '[]',
    source_files_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    chunk_id TEXT PRIMARY KEY,
    curriculum_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    version TEXT NOT NULL,
    source_file TEXT NOT NULL,
    page_no INTEGER,
    timestamp_range TEXT,
    heading TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_chunks_fts USING fts5(
    chunk_id UNINDEXED,
    lesson_id UNINDEXED,
    heading,
    content,
    tokenize='unicode61'
);

CREATE TABLE IF NOT EXISTS demo_segments (
    segment_id TEXT PRIMARY KEY,
    lesson_id TEXT NOT NULL,
    version TEXT NOT NULL,
    source_file TEXT NOT NULL,
    timestamp_range TEXT NOT NULL,
    title TEXT NOT NULL,
    transcript_summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assessment_items (
    item_id TEXT PRIMARY KEY,
    lesson_id TEXT NOT NULL,
    category TEXT NOT NULL,
    hard_gate INTEGER NOT NULL DEFAULT 1,
    prompt TEXT NOT NULL,
    required_concepts_json TEXT NOT NULL,
    forbidden_misconceptions_json TEXT NOT NULL,
    reference_citations_json TEXT NOT NULL
);

-- 2. Teaching Practice Bank
CREATE TABLE IF NOT EXISTS teachers (
    teacher_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    group_id TEXT NOT NULL,
    claimed_lesson_id TEXT,
    role TEXT NOT NULL DEFAULT 'trainee',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS learning_goals (
    goal_id TEXT PRIMARY KEY,
    teacher_id TEXT NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    lesson_id TEXT NOT NULL,
    target_statement TEXT NOT NULL,
    backward_chain_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (
    attempt_id TEXT PRIMARY KEY,
    teacher_id TEXT NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    lesson_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    attempt_round INTEGER NOT NULL DEFAULT 1,
    raw_response TEXT NOT NULL,
    correction_notes TEXT,
    is_transfer_check INTEGER NOT NULL DEFAULT 0,
    citations_used_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempt_requests (
    teacher_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    PRIMARY KEY (teacher_id, request_id)
);

CREATE TABLE IF NOT EXISTS feedback_records (
    feedback_id TEXT PRIMARY KEY,
    attempt_id TEXT NOT NULL REFERENCES attempts(attempt_id) ON DELETE CASCADE,
    teacher_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    feedback_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ppt_reviews (
    review_id TEXT PRIMARY KEY,
    teacher_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    diff_summary_json TEXT NOT NULL,
    red_line_violations_json TEXT NOT NULL,
    passed INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id TEXT PRIMARY KEY,
    teacher_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    artifact_type TEXT NOT NULL,
    file_path_or_ref TEXT NOT NULL,
    archive_key TEXT NOT NULL,
    contains_raw_qa INTEGER NOT NULL DEFAULT 0,
    privacy_scrubbed INTEGER NOT NULL DEFAULT 0,
    authorization_scope TEXT NOT NULL DEFAULT 'internal_training_only',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS peer_reviews (
    peer_review_id TEXT PRIMARY KEY,
    trainee_id TEXT NOT NULL,
    evaluator_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    channel TEXT NOT NULL, -- 'peer_group' | 'public_cohort' | 'teaching_research'
    scores_json TEXT NOT NULL,
    total_score REAL NOT NULL,
    strengths TEXT NOT NULL,
    gaps TEXT NOT NULL,
    improvement_if_teaching TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- 3. Competency & Assessment Bank
CREATE TABLE IF NOT EXISTS mastery_states (
    teacher_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    dimension TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'unverified',
    evidence_ids_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (teacher_id, lesson_id, dimension)
);

CREATE TABLE IF NOT EXISTS assessment_sessions (
    session_id TEXT PRIMARY KEY,
    teacher_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    status TEXT NOT NULL, -- 'in_progress' | 'submitted'
    item_ids_json TEXT NOT NULL,
    answers_json TEXT,
    server_score REAL,
    hard_gates_passed INTEGER,
    grading_detail_json TEXT,
    started_at TEXT NOT NULL,
    submitted_at TEXT
);

CREATE TABLE IF NOT EXISTS human_reviews (
    human_review_id TEXT PRIMARY KEY,
    teacher_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    reviewer_name TEXT NOT NULL,
    review_scope TEXT NOT NULL, -- 'device_safety' | 'full_lesson_video' | 'qualification_signoff'
    decision TEXT NOT NULL, -- 'pending_human_review' | 'needs_revision' | 'approved' | 'rejected'
    comments TEXT NOT NULL,
    reviewed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS certificates (
    certificate_id TEXT PRIMARY KEY,
    teacher_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    certificate_type TEXT NOT NULL,
    status TEXT NOT NULL, -- 'ineligible' | 'pending_human_signoff' | 'issued'
    scope_disclaimer TEXT NOT NULL,
    approved_by TEXT,
    issued_at TEXT
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    mode TEXT,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class HarnessDB:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            with conn:
                yield conn

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def log_event(self, actor: str, action: str, payload: Dict[str, Any], mode: Optional[str] = None) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO audit_events (actor, action, mode, payload_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (actor, action, mode, json.dumps(payload, ensure_ascii=False), utc_now()),
            )
