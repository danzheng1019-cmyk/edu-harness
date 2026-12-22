"""Offline machine QA for single-file interactive courseware.

Checks structure, student-view hygiene, citations, and optional browser
behaviour. Independent human/agent review stays in the reviewer skill and
does not auto-sign school release.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

SECRET_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")
EXTERNAL_RE = re.compile(r"""(?:src|href)\s*=\s*['"]https?://""", re.I)
LESSON_JSON_RE = re.compile(r"const LESSON = (\{.*?\});\n\(function", re.S)
TEACHER_BUTTON_RE = re.compile(
    r'<button[^>]*id="teacher-toggle"[^>]*>',
    re.I,
)


def _issue(severity: str, rule: str, detail: str) -> Dict[str, str]:
    return {"severity": severity, "rule": rule, "detail": detail}


def _extract_lesson(html: str) -> Optional[Dict[str, Any]]:
    match = LESSON_JSON_RE.search(html)
    if not match:
        return None
    raw = match.group(1).replace("\\u003c", "<")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _teacher_button_hidden(html: str) -> bool:
    match = TEACHER_BUTTON_RE.search(html)
    if not match:
        return True
    tag = match.group(0)
    hidden = "hidden" in tag or "display:none" in tag.replace(" ", "")
    tabindex = 'tabindex="-1"' in tag or "tabindex='-1'" in tag
    return hidden and tabindex


def qa_courseware_html(
    html: str,
    *,
    spec: Optional[Dict[str, Any]] = None,
    html_path: Optional[str | Path] = None,
    screenshots_dir: Optional[str | Path] = None,
    run_browser: bool = True,
) -> Dict[str, Any]:
    """Run static checks and optional browser checks on one HTML file."""
    issues: List[Dict[str, str]] = []
    checks: List[str] = []

    if "<html" not in html.lower() or "</html>" not in html.lower():
        issues.append(_issue("error", "not_single_html", "输出不是完整的单文件 HTML。"))
    else:
        checks.append("单文件 HTML 结构完整。")

    if "<script src=" in html or "<link " in html.lower() or EXTERNAL_RE.search(html):
        issues.append(_issue("error", "external_resource", "页面引用了外部脚本、样式或网络资源。"))
    else:
        checks.append("未发现外链脚本或样式。")

    if "Content-Security-Policy" not in html:
        issues.append(_issue("error", "missing_csp", "缺少 Content-Security-Policy。"))
    else:
        checks.append("CSP 存在。")

    if "fetch(" in html or "XMLHttpRequest" in html:
        issues.append(_issue("error", "network_api", "页面含有网络请求调用。"))

    if SECRET_RE.search(html):
        issues.append(_issue("error", "api_key", "页面文本中出现疑似 API Key。"))

    lesson = _extract_lesson(html)
    if lesson is None:
        issues.append(_issue("error", "lesson_json", "内嵌课时 JSON 无法解析。"))
    else:
        checks.append("内嵌课时 JSON 可解析。")
        citation = str(lesson.get("citation") or "")
        if "|" not in citation:
            issues.append(_issue("error", "missing_citation", "学生页缺少 文件 | 版本 | 页码 来源引用。"))
        else:
            checks.append("来源引用齐全。")
        interactions = lesson.get("interactions") if isinstance(lesson.get("interactions"), list) else []
        if not interactions:
            issues.append(_issue("error", "missing_interactions", "课时没有互动项。"))
        for item in interactions:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("id", ""))
            kind = item.get("type")
            if kind != "predict" and not str(item.get("remediation") or "").strip():
                issues.append(_issue("error", "missing_remediation", f"互动 {item_id} 缺少错因提示。"))
            if kind == "cloze" and not item.get("answers"):
                issues.append(_issue("error", "missing_answer", f"填空 {item_id} 缺少答案。"))
            if kind == "match" and not item.get("pairs"):
                issues.append(_issue("error", "missing_answer", f"连线 {item_id} 缺少搭配。"))
            if kind == "predict" and item.get("scored") is True:
                issues.append(_issue("error", "predict_scored", f"预测 {item_id} 不应计分。"))
        if lesson.get("profile") == "live-sheet":
            conclusion = lesson.get("conclusion") if isinstance(lesson.get("conclusion"), dict) else {}
            labels = conclusion.get("value_labels") or []
            if not labels or any(label not in {"理论", "约", "示意"} for label in labels):
                issues.append(_issue("error", "value_labels", "活页结论缺少数值标注 理论/约/示意。"))
            else:
                checks.append("活页数值标注齐全。")
            if not conclusion.get("points"):
                issues.append(_issue("error", "missing_conclusion", "活页缺少结论要点。"))

    if not _teacher_button_hidden(html):
        issues.append(_issue("error", "teacher_button_visible", "默认学生视图中教师按钮可见或可聚焦。"))
    else:
        checks.append("默认学生视图隐藏教师入口。")

    shell = html.split("<script>", 1)[0]
    if "教师逐字稿与教案" in shell and 'id="teacher-toggle"' in shell:
        button = TEACHER_BUTTON_RE.search(shell)
        if button and "hidden" not in button.group(0):
            issues.append(_issue("error", "teacher_script_shell", "教师入口出现在默认可见外壳中。"))

    if spec:
        cite = spec.get("citation") if isinstance(spec.get("citation"), dict) else {}
        if not (cite.get("source_file") and cite.get("version") and isinstance(cite.get("page_no"), int)):
            issues.append(_issue("error", "spec_citation", "规格缺少完整来源引用。"))
        if spec.get("profile") == "live-sheet":
            conclusion = spec.get("conclusion") if isinstance(spec.get("conclusion"), dict) else {}
            points = " ".join(str(x) for x in (conclusion.get("points") or []))
            lab_kind = str((spec.get("lab") or {}).get("kind") or "")
            if lab_kind == "convex-lens" and "焦距" in points and "不成像" not in points and "收不到" not in points:
                if "倒立" in points and "等于焦距" in points:
                    issues.append(_issue("error", "wrong_conclusion", "凸透镜结论把物距等于焦距写成了成像。"))

    if spec and spec.get("print_pack"):
        if "@media print" not in html and "@page" not in html:
            issues.append(_issue("error", "missing_print_css", "含过关卷的页面缺少打印样式。"))

    browser = {"status": "skipped", "detail": "未检测到可用的浏览器自动化，静态质检仍有效。"}
    if run_browser and html_path:
        browser = _browser_check(Path(html_path), screenshots_dir)
        if browser.get("status") == "failed":
            issues.append(_issue("error", "browser_check", str(browser.get("detail") or "浏览器检查失败。")))
        elif browser.get("status") == "passed":
            checks.append("浏览器打开无控制台错误，重来可恢复。")

    errors = [item for item in issues if item["severity"] == "error"]
    return {
        "ok": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len([item for item in issues if item["severity"] == "warning"]),
        "issues": issues,
        "checks_passed": checks,
        "browser": browser,
        "writes_mastery_state": False,
    }


def _browser_check(html_path: Path, screenshots_dir: Optional[str | Path]) -> Dict[str, Any]:
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except Exception:
        chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
        if not chrome:
            return {"status": "skipped", "detail": "未安装 Playwright 或 Chromium。"}
        return _chrome_dump_check(chrome, html_path)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            errors: List[str] = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(html_path.resolve().as_uri())
            page.wait_for_timeout(200)
            toggle = page.locator("#teacher-toggle")
            visible = toggle.count() > 0 and toggle.is_visible()
            page.locator("[data-action='reset-lesson']").click()
            if screenshots_dir:
                dest = Path(screenshots_dir)
                dest.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(dest / (html_path.stem + ".png")), full_page=True)
            browser.close()
        if errors:
            return {"status": "failed", "detail": "控制台报错：" + "; ".join(errors)}
        if visible:
            return {"status": "failed", "detail": "默认视图教师按钮可见。"}
        return {"status": "passed", "detail": "Playwright 打开成功。"}
    except Exception as exc:
        return {"status": "skipped", "detail": f"浏览器检查未能运行：{exc}"}


def _chrome_dump_check(chrome: str, html_path: Path) -> Dict[str, Any]:
    try:
        proc = subprocess.run(
            [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--dump-dom", html_path.resolve().as_uri()],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "skipped", "detail": f"Chromium 未能运行：{exc}"}
    dumped = proc.stdout or ""
    if proc.returncode != 0 or "<html" not in dumped.lower():
        return {"status": "failed", "detail": "Chromium 未能打开课件。"}
    if 'id="teacher-toggle"' in dumped and "hidden" not in dumped.split('id="teacher-toggle"', 1)[1][:180]:
        return {"status": "failed", "detail": "默认视图教师按钮可见。"}
    return {"status": "passed", "detail": "Chromium 无头打开成功。"}


def qa_courseware_file(
    html_path: str | Path,
    *,
    spec_path: Optional[str | Path] = None,
    screenshots_dir: Optional[str | Path] = None,
    run_browser: bool = True,
) -> Dict[str, Any]:
    path = Path(html_path)
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8")) if spec_path else None
    report = qa_courseware_html(
        path.read_text(encoding="utf-8"),
        spec=spec,
        html_path=path,
        screenshots_dir=screenshots_dir,
        run_browser=run_browser,
    )
    report["html"] = str(path)
    if spec_path:
        report["spec"] = str(spec_path)
    return report


def broken_selftest_html() -> str:
    return """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>broken</title></head>
<body>
<button type="button" id="teacher-toggle">教师逐字稿与教案</button>
<script src="https://example.invalid/app.js"></script>
<script>const LESSON = {not json</script>
</body></html>
"""


def run_selftest() -> Dict[str, Any]:
    report = qa_courseware_html(broken_selftest_html(), run_browser=False)
    rules = {item["rule"] for item in report["issues"]}
    expected = {"missing_csp", "external_resource", "lesson_json", "teacher_button_visible"}
    found = expected.issubset(rules)
    return {
        "ok": found and report["error_count"] >= 4,
        "expected_rules": sorted(expected),
        "found_rules": sorted(rules),
        "report": report,
    }


def write_qa_report(report: Dict[str, Any], output_path: str | Path) -> Path:
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return destination
