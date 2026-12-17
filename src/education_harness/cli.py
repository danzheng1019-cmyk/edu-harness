"""Command-line interface for AI Education Harness."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .audit import audit_public_export
from .db import HarnessDB
from .engine import EducationHarnessEngine
from .evals import render_eval_markdown_report, run_benchmark_eval
from .ingest import ingest_json_curriculum
from .interactive import render_interactive_file
from .questioning import DEFAULT_MIN_VALID_TURNS, audit_dialogue_file
from .api import TraineeAPI
from .mcp_server import serve


def _default_harness_root() -> Path:
    return Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="education-harness", description="Portable AI Education Harness CLI")
    parser.add_argument(
        "--db",
        default=str(_default_harness_root() / ".local_data" / "harness.sqlite"),
        help="Path to local SQLite Three-Bank database",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_sample = sub.add_parser("ingest-sample", help="Ingest sanitized public sample curriculum")
    p_sample.add_argument(
        "--file",
        default=str(_default_harness_root() / "examples" / "sanitized_sample_curriculum.json"),
    )

    sub.add_parser("curriculum", help="Show indexed curriculum overview")

    p_search = sub.add_parser("search", help="Source-level knowledge search")
    p_search.add_argument("query")
    p_search.add_argument("--lesson-id", default=None)
    p_search.add_argument("--limit", type=int, default=5)

    p_reg = sub.add_parser("register-teacher", help="Register trainee/teacher and claimed lesson")
    p_reg.add_argument("--teacher-id", required=True)
    p_reg.add_argument("--name", required=True)
    p_reg.add_argument("--group", required=True)
    p_reg.add_argument("--lesson-id", required=True)

    p_next = sub.add_parser("next-task", help="Dispatch next personalized task from Learning Router")
    p_next.add_argument("--teacher-id", required=True)
    p_next.add_argument("--lesson-id", default=None)

    sub.add_parser("mcp-serve", help="Run actor-bound MCP on stdio").add_argument("--actor", required=True)

    p_eval = sub.add_parser("eval", help="Run reproducible offline evaluation suite")
    p_eval.add_argument("--root", default=str(_default_harness_root()))

    p_report = sub.add_parser("eval-report", help="Render Markdown benchmark evaluation table (OmniEdu-style)")
    p_report.add_argument("--root", default=str(_default_harness_root()))

    p_audit = sub.add_parser("audit-public", help="Audit public OSS export directory for secrets/private IP")
    p_audit.add_argument("--target", default=str(_default_harness_root()))

    p_dlg = sub.add_parser("audit-dialogue", help="Audit raw learner-Agent dialogue transcript for 6-turn AI questioning competence")
    p_dlg.add_argument("file", help="Path to raw Markdown or JSON dialogue transcript")
    p_dlg.add_argument("--min-turns", type=int, default=DEFAULT_MIN_VALID_TURNS)

    p_html = sub.add_parser("render-interactive", help="Render one offline HTML courseware file and audit its lesson plan")
    p_html.add_argument("spec", help="Path to a teacher-authored lesson spec JSON")
    p_html.add_argument("-o", "--output", required=True, help="Output HTML path; keep private courseware outside the repo")
    p_html.add_argument("--allow-audit-fail", action="store_true", help="Write HTML even when the six-artifact audit fails")

    args = parser.parse_args(argv)

    if args.command == "mcp-serve":
        serve(TraineeAPI(EducationHarnessEngine(HarnessDB(args.db)), args.actor))
        return 0

    if args.command == "eval":
        res = run_benchmark_eval(args.root)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["all_passed"] else 1

    if args.command == "eval-report":
        res = run_benchmark_eval(args.root)
        print(render_eval_markdown_report(res))
        return 0 if res["all_passed"] else 1

    if args.command == "audit-public":
        res = audit_public_export(args.target)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["passed"] else 1

    if args.command == "audit-dialogue":
        res = audit_dialogue_file(args.file, min_valid_turns=args.min_turns)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["passed"] else 1

    if args.command == "render-interactive":
        try:
            res = render_interactive_file(args.spec, args.output, allow_audit_fail=args.allow_audit_fail)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 1
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    db = HarnessDB(args.db)
    eng = EducationHarnessEngine(db)

    if args.command == "ingest-sample":
        out = ingest_json_curriculum(db, args.file, is_private=False)
    elif args.command == "curriculum":
        out = eng.get_curriculum()
    elif args.command == "search":
        out = eng.search_knowledge(args.query, lesson_id=args.lesson_id, limit=args.limit)
    elif args.command == "register-teacher":
        out = eng.upsert_teacher(args.teacher_id, args.name, args.group, args.lesson_id)
    elif args.command == "next-task":
        out = eng.get_next_task(args.teacher_id, args.lesson_id)
    else:
        parser.error(f"Unknown command: {args.command}")
        return 2

    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
