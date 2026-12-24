---
name: governance-audit
description: Check Claude Code and GitHub Copilot governance parity, launcher behavior and live discovery without editing settings.
---

# Governance audit

1. From the root, run the read-only checks in `ci-checks`. For a targeted launcher check use
   `uv run python -m pytest -q tests/unit/test_verify_governance.py -k hook_launcher`.
2. Compare the active client's discovered roles, skills and instructions with the inventory in `docs/ai/governance.md`.
   Report duplicates by source and missing capabilities. Do not add another copy to compensate.
3. Follow the fresh-session checklist in that document. Run `git config --get core.hooksPath` to check local setup;
   an unset value does not activate the repository hook. Never change Git configuration or attempt a write.
4. Report static checks, synthetic launcher results and actual client observations separately. Mark unavailable
   clients and unobserved enforcement unverified. Stop and report any unexpected block.
