---
paths:
  - "src/**/*.py"
  - "tests/**/*.py"
  - "tools/**/*.py"
  - "projects/**/*.py"
---

# Python code

- Manage everything with uv; never call `pip install`. Run tools as `uv run python -m <tool>`.
- Follow ruff as configured in `pyproject.toml`; do not override it.
- Use meaningful names and type hints on function signatures. Comments explain why, not what.
- Use `pathlib` and repository-relative paths; no absolute personal paths.
- Code in `src/` is test first. Tests use pytest, live under `tests/unit/` or `tests/integration/` and are named
  `test_<module>.py`.
- Scripts in `tools/py/` use the standard library only, and a script that guards a rule fails closed.
- Pattern implementations go through the skill `pattern-to-module`.
