"""Run the pilot and administer it on a trusted workstation."""

import argparse
import json
from pathlib import Path
import sys

from .api import TOOLS, TraineeAPI
from .db import HarnessDB
from .engine import EducationHarnessEngine
from .ingest import ingest_json_curriculum
from .pilot import import_pilot


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True, type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("seed-sample", "import-pilot"):
        load = sub.add_parser(command)
        load.add_argument("manifest", type=Path)
        if command == "import-pilot":
            load.add_argument("root", type=Path)
    provision = sub.add_parser("provision")
    for field in ("actor", "display_name", "group", "lesson"):
        provision.add_argument(field)
    review = sub.add_parser("human-review")
    for field in ("actor", "lesson", "reviewer", "scope", "decision", "comments"):
        review.add_argument(field)
    call = sub.add_parser("call")
    call.add_argument("actor")
    call.add_argument("tool", choices=sorted(TOOLS))
    call.add_argument("request_id")
    call.add_argument("arguments", type=json.loads, nargs="?", default={})
    mcp = sub.add_parser("mcp")
    mcp.add_argument("actor")
    args = parser.parse_args()
    if args.command == "import-pilot":
        package_dir = Path(__file__).resolve().parents[2]
        if args.db.resolve().is_relative_to(package_dir):
            parser.error("Store private course data outside the Harness package.")
    if args.command == "seed-sample" and args.manifest.resolve().name != "sanitized_sample_curriculum.json":
        parser.error("Use the supplied synthetic sample file.")
    db = HarnessDB(args.db)
    engine = EducationHarnessEngine(db)
    try:
        if args.command == "seed-sample":
            result = ingest_json_curriculum(db, args.manifest)
        elif args.command == "import-pilot":
            result = import_pilot(db, args.root, json.loads(args.manifest.read_text(encoding="utf-8")))
        elif args.command == "provision":
            if not engine.get_lesson(args.lesson).get("found"):
                raise ValueError("Assigned lesson does not exist.")
            result = engine.upsert_teacher(args.actor, args.display_name, args.group, args.lesson)
        elif args.command == "human-review":
            if not engine.get_teacher_profile(args.actor).get("found"):
                raise ValueError("Unknown trainee.")
            result = engine.record_human_review(
                args.actor, args.lesson, args.reviewer, args.scope, args.decision, args.comments,
            )
        elif args.command == "mcp":
            from .mcp_server import serve
            serve(TraineeAPI(engine, args.actor))
            return
        else:
            result = TraineeAPI(engine, args.actor).call(args.tool, args.arguments, args.request_id)
    except (ValueError, PermissionError, TypeError, FileNotFoundError, ModuleNotFoundError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1) from exc
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
