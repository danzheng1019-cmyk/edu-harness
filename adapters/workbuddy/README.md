# WorkBuddy Adapter (Tier 2 — Light Adapter)

Verified against Tencent WorkBuddy / CodeBuddy official docs (`workbuddy.tencent.com`, `cloud.tencent.com`) and local `WorkBuddy.app v5.11.3` (`~/.workbuddy/skills/`).

## 1. Install Skills (Two Options)

- **Option A (CLI copy into `~/.workbuddy/skills/`)**:
  ```bash
  bash education_harness/adapters/workbuddy/install_workbuddy.sh
  ```
- **Option B (UI ZIP Upload)**:
  Zip any folder under `education_harness/skills/<skill-name>/` (all 10 bundled skills are **pure Markdown `SKILL.md` with zero risky shell scripts**, designed to pass WorkBuddy's automated upload security scan) and use 专家·技能·连接器 → 技能 → 添加技能 → 上传技能. The upload entry is visible in WorkBuddy 5.11.3. Native import and conversation invocation require a host acceptance run.

## 2. Mirror Workspace Rules (`CODEBUDDY.md`)

Because Tencent WorkBuddy natively prioritizes `CODEBUDDY.md` / `.codebuddy/rules/` (native `AGENTS.md` auto-load is unverified on WorkBuddy Desktop), copy `CODEBUDDY.template.md` in this folder to your workspace root as `CODEBUDDY.md`.

> **Critical Caveat**: After installing skills or editing `CODEBUDDY.md`, you **MUST start a New Session** in WorkBuddy — rules do not hot-reload inside an open chat.

## 3. MCP Connector Template (`mcp-config.example.json`)

Add `education_harness` via WorkBuddy Connectors UI or `~/.codebuddy/.mcp.json` using the JSON template in `mcp-config.example.json` (set the Harness path, SDK Python, synthetic database path, and demo actor).

## 4. Fallback If MCP Is Unavailable

If a trainee's machine cannot run local stdio MCP, load the portable instructions and use the included synthetic materials for a rehearsal. Course files stay in the private approved workflow.
