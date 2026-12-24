---
name: ci-checks
description: Run this repo's local checks (ruff, pytest, governance, markdownlint, lychee) and report real results. Use before saying work is done.
---

# CI checks

Run from the repository root and quote real output.

```powershell
uv run python -m ruff check .
uv run python -m ruff format --check .
uv run python -m pytest -q
uv run python tools/py/sync_governance.py --check
uv run python tools/py/verify_governance.py
npx --yes markdownlint-cli2@0.24.2
lychee --config lychee.toml "**/*.md" ".github/**/*.md" ".claude/**/*.md"
```

## Reading results

- pytest exit code 5 means no tests were collected, not a pass.
- If lychee is not installed, report "lychee: not run".
- Report a table of check and result, with file and line for each failure. Do not fix what was not asked for.
