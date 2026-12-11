# Contributing to AI Education Harness

Thank you for contributing to **AI Education Harness**. We hold this open-source repository to high engineering and pedagogical rigor so that educators, researchers, and engineers can trust every control-loop invariant.

## Non-Negotiable Contribution Red Lines

1. **Zero Private IP or PII**: Never commit proprietary slides, copyrighted courseware, third-party training decks, real trainee chats/recordings, `.sqlite` databases, `.env` files, API keys, or local user paths. All test fixtures must be synthetic or permissively licensed.
2. **Permissive License Compatibility Only**: Core dependencies must use OSI-permissive licenses (`MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`, `ISC`). Do not introduce `AGPL-3.0`/`GPL-3.0` or commercial-restricted platforms into core dependencies. Preserve upstream attribution in `NOTICE` and file headers (e.g., Matt Pocock `MIT` attribution in `skills/edu-grill-me/SKILL.md`).
3. **Server-Side Security First**: Never move mode isolation, actor binding, round-skipping prevention, anti-cheat scoring, or human-gate certification checks into prompt text alone. Enforce invariants in Python (`api.py` / `engine.py` / `pilot.py`) and back every rule with automated tests.
4. **Python 3.9+ Compatibility**: Keep `from __future__ import annotations` in all modules so macOS/Linux system Python 3.9+ runs the zero-dependency core cleanly.

## Pre-PR Verification Checklist

Before opening a pull request, run all three gates locally from `education_harness/`:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m education_harness.cli eval
PYTHONPATH=src python3 -m education_harness.cli audit-public
```

If modifying MCP transport or `skills/`, also verify:
- Official MCP stdio transport test passes in an environment with `pip install -e ".[mcp]"`.
- Every `skills/<name>/SKILL.md` conforms to `agentskills.io` frontmatter rules (`name` matches directory name, concise `description`, explicit `license`).
- All relative links in `README.md` and `docs/*.md` resolve cleanly (verified automatically by `audit-public`).
