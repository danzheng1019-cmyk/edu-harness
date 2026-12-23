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
from .courseware_qa import qa_courseware_file, run_selftest, write_qa_report
from .delivery import build_delivery_pack
from .interactive import render_interactive_file
from .questioning import DEFAULT_MIN_VALID_TURNS, audit_dialogue_file
from .workbench import render_workbench_file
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
    p_html.add_argument("--allow-qa-fail", action="store_true", help="Write HTML even when machine QA reports errors")
    p_html.add_argument("--profile", choices=("practice", "live-sheet"), default=None, help="Optional profile override; live-sheet uses predict-lab-conclusion")

    p_wb = sub.add_parser("render-class-workbench", help="Render one offline class score workbench HTML file")
    p_wb.add_argument("spec", help="Path to a fictional class workbench spec JSON")
    p_wb.add_argument("-o", "--output", required=True, help="Output HTML path; keep private class data outside the repo")
    p_wb.add_argument("--anonymize", action="store_true", help="Show student numbers instead of names by default")
    p_wb.add_argument("--allow-audit-fail", action="store_true", help="Write HTML even when spec validation fails")

    p_qa = sub.add_parser("qa-courseware", help="Run offline machine QA on a rendered courseware HTML file")
    p_qa.add_argument("html", nargs="?", help="Path to a rendered HTML file")
    p_qa.add_argument("--spec", default=None, help="Optional lesson spec JSON")
    p_qa.add_argument("-o", "--output", default=None, help="Optional QA report JSON path")
    p_qa.add_argument("--screenshots", default=None, help="Optional screenshot directory when a browser is available")
    p_qa.add_argument("--selftest", action="store_true", help="Run QA against a deliberately broken sample")
    p_qa.add_argument("--skip-browser", action="store_true", help="Skip optional browser checks")

    p_pack = sub.add_parser("build-delivery-pack", help="Assemble an offline multimodal lesson delivery directory")
    p_pack.add_argument("spec", help="Path to a delivery pack spec JSON")
    p_pack.add_argument("-o", "--output", required=True, help="Output directory outside the repo")
    p_pack.add_argument("--tts", choices=("none", "manifest", "edge"), default="manifest")
    p_pack.add_argument("--allow-audit-fail", action="store_true")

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
            if args.profile:
                spec_obj = json.loads(Path(args.spec).read_text(encoding="utf-8"))
                spec_obj["profile"] = args.profile
                tmp_spec = Path(args.output).with_suffix(".spec.json")
                tmp_spec.parent.mkdir(parents=True, exist_ok=True)
                tmp_spec.write_text(json.dumps(spec_obj, ensure_ascii=False, indent=2), encoding="utf-8")
                spec_path = tmp_spec
            else:
                spec_path = args.spec
            res = render_interactive_file(
                spec_path,
                args.output,
                allow_audit_fail=args.allow_audit_fail,
                allow_qa_fail=args.allow_qa_fail,
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 1
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    if args.command == "render-class-workbench":
        try:
            res = render_workbench_file(
                args.spec,
                args.output,
                anonymize=args.anonymize,
                allow_audit_fail=args.allow_audit_fail,
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 1
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    if args.command == "qa-courseware":
        try:
            if args.selftest:
                res = run_selftest()
            else:
                if not args.html:
                    raise ValueError("qa-courseware 需要 HTML 路径，或改用 --selftest。")
                res = qa_courseware_file(
                    args.html,
                    spec_path=args.spec,
                    screenshots_dir=args.screenshots,
                    run_browser=not args.skip_browser,
                )
            if args.output:
                write_qa_report(res, args.output)
                res = dict(res)
                res["output"] = args.output
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 1
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "build-delivery-pack":
        try:
            res = build_delivery_pack(
                args.spec,
                args.output,
                tts=args.tts,
                allow_audit_fail=args.allow_audit_fail,
            )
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
