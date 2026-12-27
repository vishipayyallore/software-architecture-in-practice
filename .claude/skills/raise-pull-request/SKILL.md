---
name: raise-pull-request
description: Use when Swamy asks to raise or merge the pull request for a work branch, using tools/py/pr_flow.py.
---

# Raise the pull request

1. Run `uv run python tools/py/pr_flow.py raise`. It runs the local checks, pushes the commits Swamy made, opens the
   pull request and waits for the GitHub checks.
2. Report the pull request link and the check results. Then ask: "Merge pull request NUMBER into main?"
3. Only after his yes to that number, run `uv run python tools/py/pr_flow.py merge --confirm NUMBER`.

On `STOPPED`, give him the reason and wait. Never commit for him, never merge without that yes, and never work around a
failed or pending check. A yes covers one pull request only.
