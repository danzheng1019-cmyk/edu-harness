#!/usr/bin/env bash
set -euo pipefail

# Installs portable AI Education Harness skills into local WorkBuddy (~/.workbuddy/skills/)
# Does NOT modify private curriculum data or credentials.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_SRC="${SCRIPT_DIR}/../../skills"
TARGET_DIR="${WORKBUDDY_SKILLS_DIR:-$HOME/.workbuddy/skills}"

mkdir -p "${TARGET_DIR}"

count=0
for skill_dir in "${SKILLS_SRC}"/*; do
  if [ -d "${skill_dir}" ] && [ -f "${skill_dir}/SKILL.md" ]; then
    name="$(basename "${skill_dir}")"
    if [[ -e "${TARGET_DIR}/${name}" || -L "${TARGET_DIR}/${name}" ]]; then
      printf 'Kept existing skill: %s\n' "${name}"
      continue
    fi
    cp -R "${skill_dir}" "${TARGET_DIR}/${name}"
    count=$((count + 1))
  fi
done

echo "Installed ${count} portable Education Harness skills to ${TARGET_DIR}."
echo "IMPORTANT: Start a NEW SESSION in WorkBuddy for newly installed skills/rules to load."
