"""One-command cross-platform installer for 问学 · EduHarness (Codex / WorkBuddy / Doubao)."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional


def _harness_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _copy_skill_tree(src_root: Path, dest_dir: Path) -> List[str]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    installed: List[str] = []
    # 1. Portable skills
    for sd in sorted((src_root / "skills").iterdir()):
        if sd.is_dir() and (sd / "SKILL.md").exists():
            target = dest_dir / sd.name
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(sd, target)
            installed.append(sd.name)
    # 2. 6 Domain Pack skills
    packs_dir = src_root / "packs"
    if packs_dir.exists():
        for pd in sorted(packs_dir.iterdir()):
            if pd.is_dir() and (pd / "SKILL.md").exists():
                skill_name = f"pack-{pd.name}"
                target = dest_dir / skill_name
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(pd, target)
                installed.append(skill_name)
    return installed


def install_for_targets(
    targets: List[str],
    home_dir: Optional[Path] = None,
    harness_root: Optional[Path] = None,
) -> Dict[str, Any]:
    root = (harness_root or _harness_root()).resolve()
    home = (home_dir or Path.home()).resolve()
    report: Dict[str, Any] = {"harness_root": str(root), "installed": {}}

    if "all" in targets:
        targets = ["codex", "workbuddy", "doubao"]

    if "codex" in targets:
        codex_skills = home / ".agents" / "skills"
        names = _copy_skill_tree(root, codex_skills)
        report["installed"]["codex"] = {
            "skills_dir": str(codex_skills),
            "skills_count": len(names),
            "mcp_snippet": f'args = ["-m", "education_harness", "--db", "<PRIVATE_DB>", "mcp", "<ACTOR_ID>"]',
        }

    if "workbuddy" in targets:
        wb_skills = home / ".workbuddy" / "skills"
        names = _copy_skill_tree(root, wb_skills)
        report["installed"]["workbuddy"] = {
            "skills_dir": str(wb_skills),
            "skills_count": len(names),
            "note": "安装后请在 WorkBuddy 中新建会话（New Session）生效。",
        }

    if "doubao" in targets:
        out_dir = home / ".edu-harness" / "doubao"
        out_dir.mkdir(parents=True, exist_ok=True)
        src_pack = root / "adapters" / "doubao" / "DOUBAO_FALLBACK_PROMPT_PACK.md"
        dst_pack = out_dir / "DOUBAO_FALLBACK_PROMPT_PACK.md"
        shutil.copy2(src_pack, dst_pack)
        report["installed"]["doubao"] = {
            "prompt_pack": str(dst_pack),
            "note": "个人版豆包桌面端可直接附件上传课程3件套并复制该提示词包，零阻塞使用。",
        }

    return report


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="edu-harness-install", description="一条命令安装问学 · EduHarness 到多端")
    parser.add_argument(
        "--target",
        choices=["all", "codex", "workbuddy", "doubao"],
        default="all",
        help="目标客户端（默认 all 同时安装 Codex / WorkBuddy / 豆包降级包）",
    )
    parser.add_argument("--home", type=Path, default=None, help="自定义安装根目录（测试或隔离用）")
    args = parser.parse_args(argv)
    result = install_for_targets([args.target], home_dir=args.home)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
