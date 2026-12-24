---
paths:
  - "AGENTS.md"
  - "CLAUDE.md"
  - ".claude/**"
  - ".github/**"
  - ".vscode/**"
  - ".githooks/**"
  - "docs/ai/**"
  - "tools/py/**"
---

# Governance files

These files control how every AI tool behaves here. Treat edits as high risk.

- Edit only when Swamy asks; the exception is `STATE.md` and memory files at the end of a session.
- Make small diffs and read the whole file first.
- Budgets: `AGENTS.md` 130 lines; with `CLAUDE.md` 200; each rule 60; memory index 50; `STATE.md` 60.
- `.claude/rules/` and the marked block in `AGENTS.md` are the sources. `.github/instructions/` and
  `.github/copilot-instructions.md` are generated; never hand-edit them. After a change run:

```powershell
uv run python tools/py/sync_governance.py
uv run python tools/py/verify_governance.py
```

- Never loosen a block in settings, hooks or the guard. If one gets in the way, stop and tell Swamy.
- Skill and agent descriptions stay at 300 characters or fewer.
