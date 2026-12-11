"""Load page-level evidence from an operator-selected PDF manifest."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .ingest import ingest_json_curriculum

SOURCE_TYPES = {
    "slides", "instructional_design", "lesson_plan", "transcript",
    "worksheet", "operations_manual", "unit_guide",
}


def _extract_seven_sources(directory: Path, sources: dict):
    import fitz

    if set(sources) != SOURCE_TYPES or len(set(sources.values())) != len(SOURCE_TYPES):
        raise ValueError("Supply one distinct PDF for each of the seven source types.")
    pages, records = [], []
    for category, relative_file in sources.items():
        path = (directory / relative_file).resolve(strict=True)
        if not path.is_relative_to(directory) or path.suffix.lower() != ".pdf":
            raise ValueError(f"Invalid source PDF for {category}.")
        binary = path.read_bytes()
        before = len(pages)
        with fitz.open(stream=binary, filetype="pdf") as document:
            for index, page in enumerate(document, 1):
                page_text = page.get_text().strip()
                if page_text:
                    pages.append({
                        "page_no": index, "source_file": path.relative_to(directory).as_posix(),
                        "heading": f"{category} · 第 {index} 页", "content": page_text,
                    })
            if len(pages) == before:
                raise ValueError(f"No extractable page text for {category}.")
            records.append({
                "category": category, "sha256": hashlib.sha256(binary).hexdigest(),
                "pages": len(document), "indexed_pages": len(pages) - before,
            })
    return pages, records


def import_pilot(db, directory: Path, manifest: dict):
    directory = directory.resolve(strict=True)
    data = {key: manifest[key] for key in ("curriculum_id", "title", "version")}
    all_records = []

    if "units" in manifest:
        units_out = []
        seen_lesson_ids = set()
        for u_idx, unit in enumerate(manifest["units"], 1):
            lessons_out = []
            for lesson in unit.get("lessons", []):
                lesson_id = lesson["lesson_id"]
                if lesson_id in seen_lesson_ids:
                    raise ValueError(f"Duplicate lesson_id in manifest: {lesson_id}")
                seen_lesson_ids.add(lesson_id)
                pages, records = _extract_seven_sources(directory, lesson["sources"])
                for r in records:
                    all_records.append({"lesson_id": lesson_id, **r})
                lessons_out.append({
                    "lesson_no": lesson["lesson_no"],
                    "lesson_id": lesson_id,
                    "title": lesson["title"],
                    "pages": pages,
                })
            if not lessons_out:
                raise ValueError(f"Unit {unit.get('unit_id', u_idx)} has no lessons.")
            units_out.append({
                "unit_no": unit.get("unit_no", u_idx),
                "unit_id": unit.get("unit_id", f"U{u_idx:02d}"),
                "title": unit["title"],
                "lessons": lessons_out,
            })
        if not units_out:
            raise ValueError("Multi-lesson pilot manifest must include at least one unit.")
        data["units"] = units_out
    else:
        pages, all_records = _extract_seven_sources(directory, manifest["sources"])
        data["units"] = [{
            "unit_no": 1, "unit_id": "U01", "title": manifest["unit_title"],
            "lessons": [{"lesson_no": 1, "lesson_id": "L01", "title": manifest["lesson_title"], "pages": pages}],
        }]

    with TemporaryDirectory(prefix="education-pilot-") as temporary:
        package = Path(temporary) / "pilot.json"
        package.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        result = ingest_json_curriculum(db, package, is_private=True)
    return {**result, "files": all_records, "approved_for_training": False}
