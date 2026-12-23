"""Tests for V2 Chinese-first i18n, 6 Domain Packs, Courseware Authoring Harness, and Web Server API."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HARNESS_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = HARNESS_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from education_harness.authoring import audit_courseware_package, sample_authoring_package
from education_harness.i18n import get_bilingual_glossary, list_locales, register_locale, t
from education_harness.packs import get_domain_pack, list_domain_packs
from education_harness.web import create_server


class V2FeaturesTest(unittest.TestCase):
    def test_01_chinese_first_i18n_and_bcp47_extensibility(self) -> None:
        self.assertIn("问学", t("brand_name", "zh-CN"))
        self.assertIn("EduHarness", t("brand_name", "en-US"))
        locales = [l["code"] for l in list_locales()]
        for code in ("zh-CN", "en-US", "zh-TW", "ja-JP", "es-ES"):
            self.assertIn(code, locales)
        reg = register_locale("fr-FR", "Français", "French", {"brand_name": "Wenxue · EduHarness FR"})
        self.assertEqual(reg["code"], "fr-FR")
        self.assertEqual(t("brand_name", "fr-FR"), "Wenxue · EduHarness FR")
        self.assertGreaterEqual(len(get_bilingual_glossary()), 3)

    def test_02_six_domain_packs_manifest_and_skills(self) -> None:
        packs = list_domain_packs()
        ids = {p["pack_id"] for p in packs}
        expected = {
            "teacher-training",
            "courseware-authoring",
            "k12-subjects",
            "science-pbl",
            "adult-vocational",
            "multilingual",
        }
        self.assertEqual(ids, expected)
        for pid in expected:
            pack = get_domain_pack(pid)
            self.assertIsNotNone(pack)
            self.assertTrue(pack["has_skill_md"])
            self.assertIn("zh-CN", pack["supported_locales"])

    def test_03_courseware_authoring_six_artifact_audit(self) -> None:
        clean = audit_courseware_package(sample_authoring_package())
        self.assertTrue(clean["passed"])
        self.assertTrue(clean["ready_for_school_release"])

        dirty_pkg = sample_authoring_package()
        dirty_pkg["slides"][1]["screen_text"] = "二审修订稿：电风扇会动就是智能"
        dirty_pkg["worksheet"]["contains_teacher_script_table"] = True
        dirty = audit_courseware_package(dirty_pkg)
        self.assertFalse(dirty["passed"])
        rules = {i["rule"] for i in dirty["issues"]}
        self.assertIn("internal_review_text_leak", rules)
        self.assertIn("scientific_or_safety_redline_violation", rules)
        self.assertIn("teacher_table_leaked_to_worksheet", rules)

    def test_04_web_console_end_to_end_http_api(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            server = create_server("127.0.0.1", 0, Path(td) / "web.sqlite")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                html = urlopen(base + "/").read().decode("utf-8")
                self.assertIn("问学 · EduHarness", html)
                self.assertIn("课堂双屏授课", html)

                boot = json.loads(urlopen(base + "/api/bootstrap?locale=zh-CN").read().decode("utf-8"))
                self.assertEqual(len(boot["packs"]), 6)
                self.assertEqual(boot["qa_summary"]["audit_findings"], 0)

                # Start isolated exam -> probe search must return 403 blocked
                req_start = Request(base + "/api/assessment/start", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
                exam = json.loads(urlopen(req_start).read().decode("utf-8"))
                self.assertTrue(exam["started"])

                req_probe = Request(
                    base + "/api/assessment/probe-search",
                    data=json.dumps({"query": "电风扇"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as ctx_err:
                    urlopen(req_probe)
                self.assertEqual(ctx_err.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()

    def test_05_one_command_multi_platform_installer(self) -> None:
        from education_harness.installer import install_for_targets

        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            res = install_for_targets(["all"], home_dir=home)
            self.assertEqual(res["installed"]["codex"]["skills_count"], 20)
            self.assertEqual(res["installed"]["workbuddy"]["skills_count"], 20)
            self.assertTrue((home / ".agents" / "skills" / "edu-interactive-courseware" / "SKILL.md").exists())
            self.assertTrue((home / ".agents" / "skills" / "edu-grill-me" / "SKILL.md").exists())
            self.assertTrue((home / ".workbuddy" / "skills" / "pack-teacher-training" / "SKILL.md").exists())
            self.assertTrue((home / ".edu-harness" / "doubao" / "DOUBAO_FALLBACK_PROMPT_PACK.md").exists())


if __name__ == "__main__":
    unittest.main()
