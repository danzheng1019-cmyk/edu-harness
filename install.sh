#!/usr/bin/env bash
set -euo pipefail

# 问学 · EduHarness 一键多端安装脚本（Codex / WorkBuddy / 豆包工作）
# 用法：
#   bash install.sh                  # 默认安装全部三端（16项可移植技能 + 豆包零阻塞包）
#   bash install.sh --target codex   # 仅安装 Codex
#   bash install.sh --target workbuddy

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHONPATH="${SCRIPT_DIR}/src" python3 -m education_harness.installer "$@"
