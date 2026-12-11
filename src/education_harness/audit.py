"""Public/Private boundary and secret audit scanner for safe open-source export."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

FORBIDDEN_FILENAME_PATTERNS = [
    r"\.sqlite",
    r"\.db$",
    r"\.env",
    r"\.pem$",
    r"\.key$",
    r"\.mp4$",
    r"\.mov$",
    r"K12.*58",
    r"学校交付修订_R4",
    r"按材料类型汇总包_R4",
    r"内部岗前培训实施方案",
]

SECRET_CONTENT_PATTERNS = [
    ("OpenAI/Provider API Key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("Private Key Header", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Local Absolute User Path Leak", re.compile(r"/Users/zhengdan/")),
]

PRIVATE_IP_CONTENT_PATTERNS = [
    ("Private K12 58-deck Reference", re.compile(r"李赵宏")),
    ("Private R4.2 Proprietary Marker", re.compile(r"PROPRIETARY-INTERNAL-DO-NOT-PUBLISH")),
]

SKIP_DIRS = {"__pycache__", ".git", ".pytest_cache", ".local_data", "node_modules", ".venv"}
ALLOWED_AUDIT_SELF_FILES = {"audit.py", "ingest.py", "test_harness.py"}


def audit_public_export(target_dir: str | Path) -> Dict[str, Any]:
    """Scan a candidate public OSS directory for secrets, private curriculum IP, PII, or local user paths."""
    root = Path(target_dir)
    findings: List[Dict[str, str]] = []
    scanned_files = 0

    for path in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_dir():
            continue
        scanned_files += 1
        rel = str(path.relative_to(root))

        for pat in FORBIDDEN_FILENAME_PATTERNS:
            if re.search(pat, rel, re.IGNORECASE):
                findings.append({"file": rel, "severity": "HIGH", "rule": f"forbidden_filename:{pat}"})

        if path.name in ALLOWED_AUDIT_SELF_FILES:
            continue
        if path.suffix.lower() not in {".py", ".md", ".json", ".toml", ".yaml", ".yml", ".txt", ".sh", ".mdc"}:
            continue

        text = path.read_text(encoding="utf-8", errors="ignore")
        for label, rx in SECRET_CONTENT_PATTERNS + PRIVATE_IP_CONTENT_PATTERNS:
            if rx.search(text):
                findings.append({"file": rel, "severity": "HIGH", "rule": label})

        if path.suffix.lower() == ".md":
            # Verify relative Markdown links inside README/docs/adapters resolve cleanly
            cleaned_md = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
            for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", cleaned_md):
                target_link = m.group(1).strip().split("#", 1)[0]
                if not target_link or re.match(r"^(https?://|mailto:|file://)", target_link):
                    continue
                resolved = (path.parent / target_link).resolve()
                if not resolved.exists():
                    findings.append({"file": rel, "severity": "HIGH", "rule": f"broken_relative_link:{target_link}"})

    return {
        "target_dir": str(root),
        "scanned_files": scanned_files,
        "findings": findings,
        "passed": len(findings) == 0,
    }
