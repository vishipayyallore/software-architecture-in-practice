---
name: pattern-to-module
description: Use when implementing an architecture or design pattern as tested code under src/software_architecture_in_practice.
---

# Pattern to module

1. State the problem the pattern solves here and the simpler alternative. If the simple version is enough, say so.
2. Choose the subpackage under `src/software_architecture_in_practice/`. Extend an existing module before adding one.
   New package folders need `__init__.py`.
3. Write a test in `tests/unit/` for the behavior and watch it fail for the expected reason. See rule `06-testing`.
4. Write the minimum code to pass, with type hints. Prefer the standard library over a new dependency.
5. Run the full tests and ruff. Link the module from its learning note.
6. Update `docs/01-folder-structure.md` if the layout changed.
