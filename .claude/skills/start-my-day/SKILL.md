---
name: start-my-day
description: Use when Swamy says "start my day" - fetch, update main and create today's work branch with tools/py/pr_flow.py.
---

# Start my day

1. Run `uv run python tools/py/pr_flow.py start --preview` and read the result.
2. If it does not say `STOPPED`, run `uv run python tools/py/pr_flow.py start`.
3. Report the branch you are now on and any old branch deleted.

On `STOPPED`, give Swamy the reason and wait. Never commit, stash or discard his changes. Use `--from BRANCH` only when
he names the branch to build on. For an older branch with no pull request, offer the skill `raise-pull-request`.
