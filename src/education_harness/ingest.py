"""Import a versioned structured curriculum into the local index."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict

from .db import HarnessDB, utc_now


def ingest_json_curriculum(db: HarnessDB, json_path: str | Path, is_private: bool = False) -> Dict[str, Any]:
    """Ingest a structured JSON curriculum package (e.g., public sanitized sample)."""
    path = Path(json_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    curriculum_id = data["curriculum_id"]
    version = data["version"]

    unit_count = 0
    lesson_count = 0
    chunk_count = 0
    demo_count = 0
    item_count = 0

    input_digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM curricula").fetchall()
        if existing:
            raise ValueError("A curriculum is already present. Use a new database for each published version.")
        conn.execute(
            """
            INSERT INTO curricula
            (curriculum_id, title, version, license, is_private, source_root, ingested_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                curriculum_id, data["title"], version,
                data.get("license", "proprietary-internal"), int(is_private),
                str(path.name), utc_now(),
            ),
        )

        for unit in data.get("units", []):
            unit_count += 1
            conn.execute(
                "INSERT OR REPLACE INTO units (unit_id, curriculum_id, unit_no, title) VALUES (?, ?, ?, ?)",
                (unit["unit_id"], curriculum_id, unit["unit_no"], unit["title"]),
            )
            for lesson in unit.get("lessons", []):
                lesson_count += 1
                lesson_id = lesson["lesson_id"]
                source_files = sorted({p["source_file"] for p in lesson.get("pages", [])})
                conn.execute(
                    """
                    INSERT OR REPLACE INTO lessons (
                        lesson_id, curriculum_id, unit_id, lesson_no, title, version,
                        learning_objectives_json, key_concepts_json, core_experiments_json,
                        devices_json, safety_rules_json, assessment_criteria_json, source_files_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        lesson_id,
                        curriculum_id,
                        unit["unit_id"],
                        lesson["lesson_no"],
                        lesson["title"],
                        version,
                        json.dumps(lesson.get("learning_objectives", []), ensure_ascii=False),
                        json.dumps(lesson.get("key_concepts", []), ensure_ascii=False),
                        json.dumps(lesson.get("core_experiments", []), ensure_ascii=False),
                        json.dumps(lesson.get("devices", []), ensure_ascii=False),
                        json.dumps(lesson.get("safety_rules", []), ensure_ascii=False),
                        json.dumps(lesson.get("assessment_criteria", []), ensure_ascii=False),
                        json.dumps(source_files, ensure_ascii=False),
                    ),
                )
                for page in lesson.get("pages", []):
                    chunk_count += 1
                    chunk_id = f"{curriculum_id}:{lesson_id}:{page['source_file']}:P{page['page_no']:02d}"
                    conn.execute(
                        """
                        INSERT INTO knowledge_chunks
                        (chunk_id, curriculum_id, lesson_id, version, source_file, page_no, timestamp_range, heading, content)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            chunk_id,
                            curriculum_id,
                            lesson_id,
                            version,
                            page["source_file"],
                            page.get("page_no"),
                            page.get("timestamp_range"),
                            page.get("heading", ""),
                            page["content"],
                        ),
                    )
                    conn.execute(
                        "INSERT INTO knowledge_chunks_fts (chunk_id, lesson_id, heading, content) VALUES (?, ?, ?, ?)",
                        (chunk_id, lesson_id, page.get("heading", ""), page["content"]),
                    )
                for seg in lesson.get("demo_segments", []):
                    demo_count += 1
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO demo_segments
                        (segment_id, lesson_id, version, source_file, timestamp_range, title, transcript_summary)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            seg["segment_id"],
                            lesson_id,
                            version,
                            seg.get("source_file", "demo_video_reference"),
                            seg["timestamp_range"],
                            seg["title"],
                            seg["transcript_summary"],
                        ),
                    )
                for item in lesson.get("assessment_items", []):
                    item_count += 1
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO assessment_items
                        (item_id, lesson_id, category, hard_gate, prompt,
                         required_concepts_json, forbidden_misconceptions_json, reference_citations_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            item["item_id"],
                            lesson_id,
                            item["category"],
                            1 if item.get("hard_gate", True) else 0,
                            item["prompt"],
                            json.dumps(item.get("required_concepts", []), ensure_ascii=False),
                            json.dumps(item.get("forbidden_misconceptions", []), ensure_ascii=False),
                            json.dumps(item.get("reference_citations", []), ensure_ascii=False),
                        ),
                    )

    db.log_event(
        actor="ingest",
        action="ingest_json_curriculum",
        payload={
            "curriculum_id": curriculum_id,
            "version": version,
            "units": unit_count,
            "lessons": lesson_count,
            "chunks": chunk_count,
            "demos": demo_count,
            "assessment_items": item_count,
        },
    )
    return {
        "curriculum_id": curriculum_id,
        "version": version,
        "units": unit_count,
        "lessons": lesson_count,
        "chunks": chunk_count,
        "input_sha256": input_digest,
        "demos": demo_count,
        "assessment_items": item_count,
    }
