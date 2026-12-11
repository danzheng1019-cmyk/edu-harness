"""Pluggable Domain Packs loader and validator for Wenxue · EduHarness.

Architecture: Lean universal control-plane core + 6 modular domain packs:
1. teacher-training      (岗前培训 & 继续教育/在职研修)
2. courseware-authoring  (教学设计 / 教案 / PPT / 逐字稿 / 学习单 全套生产)
3. k12-subjects          (K12 全年龄段学科教育)
4. science-pbl           (科学教育 / STEM / 具身智能与工程安全)
5. adult-vocational      (高校与成人/职业教育实训)
6. multilingual          (多语言与双语 CLIL 教学)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

REQUIRED_PACK_FIELDS = {
    "pack_id",
    "version",
    "name_zh",
    "name_en",
    "summary_zh",
    "summary_en",
    "target_learners",
    "supported_locales",
    "core_workflows",
    "safety_redlines",
    "human_gates",
}


def default_packs_root() -> Path:
    return Path(__file__).resolve().parents[2] / "packs"


def list_domain_packs(packs_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    root = packs_root or default_packs_root()
    if not root.exists():
        return []
    packs: List[Dict[str, Any]] = []
    for pdir in sorted(p for p in root.iterdir() if p.is_dir()):
        manifest_path = pdir / "pack.json"
        if not manifest_path.exists():
            continue
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        missing = REQUIRED_PACK_FIELDS - set(data.keys())
        if missing:
            raise ValueError(f"Domain pack '{pdir.name}' missing required fields: {sorted(missing)}")
        if data["pack_id"] != pdir.name:
            raise ValueError(f"Domain pack folder '{pdir.name}' must match pack_id '{data['pack_id']}'.")
        data["has_skill_md"] = (pdir / "SKILL.md").exists()
        packs.append(data)
    return packs


def get_domain_pack(pack_id: str, packs_root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    for pack in list_domain_packs(packs_root):
        if pack["pack_id"] == pack_id:
            return pack
    return None
