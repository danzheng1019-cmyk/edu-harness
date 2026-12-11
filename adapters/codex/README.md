# OpenAI Codex Adapter (Tier 1 — Native Support)

The MCP configuration was parsed by local Codex CLI 0.154.0. Keep live Skill discovery and host invocation as separate acceptance checks.

## 1. Install Portable Skills into Codex

Option A — Project-scoped (recommended when opening this repo in Codex):
```bash
mkdir -p .agents/skills
cp -R education_harness/skills/* .agents/skills/
```

Option B — User-global (`~/.agents/skills/`):
```bash
mkdir -p "$HOME/.agents/skills"
cp -R education_harness/skills/* "$HOME/.agents/skills/"
```

Optional upstream `grill-me` plugin (Matt Pocock, MIT):
```bash
codex plugin marketplace add mattpocock/skills
codex plugin add mattpocock-skills@mattpocock
```

## 2. Connect the Local Education Harness MCP Server

Add the following block to `~/.codex/config.toml` or `<repo>/.codex/config.toml` (replace `<HARNESS_ROOT>` with your absolute path to `education_harness`):

```toml
[mcp_servers.education_harness]
command = "<SDK_PYTHON>"
args = ["-m", "education_harness", "--db", "<SYNTHETIC_DB>", "mcp", "<ACTOR_ID>"]
env = { PYTHONPATH = "<HARNESS_ROOT>/src", PYTHONDONTWRITEBYTECODE = "1" }
```

> Note: Requires installing the optional official MCP Python SDK (`pip install -e ".[mcp]"`). Private curriculum DBs MUST be stored outside `education_harness/`.

## 3. Minimal End-to-End Verification

1. Restart Codex and open a new session in the project directory.
2. Verify `AGENTS.md` is loaded and `$edu-grill-me` / `$edu-harness-router` appear in skill search.
3. Ask: `"请调用 get_curriculum 确认当前已索引课程版本，并启动 edu-grill-me 围绕我认领的课时一次问我一个教学准备问题。"`
4. Export the complete raw Q&A transcript to Markdown and PDF (never submit only an AI summary).
