---
name: right-first-time
description: Use before any non-trivial change in this repo to restate, plan, act in small steps, test first for src/, and show evidence before claiming done.
---

# Right first time

The gate in `AGENTS.md` section 2, made concrete.

## 1. Reason

- Run `git branch --show-current`; edit only on today's `swamy/<ddmmm>-work`.
- Restate the task and list assumptions. Read the files the change touches and the matching rules.
- Ambiguity that changes the result: ask once.

## 2. Plan

Three to seven bullets: what changes, which files, which check proves it. Skip only for a one-line fix.

## 3. Act and observe

One small step at a time; read the result before the next. A surprise means stop, re-read, re-plan.

## 4. Verify

| Artifact | Minimum evidence |
| --- | --- |
| Code in `src/` | failing test seen first, then the tests and ruff output quoted |
| Governance files | `sync_governance.py` then `verify_governance.py` output quoted |
| Decision records | context, options, trade-offs and consequences all filled in |
| Documents | claims sourced, links resolve |

If a check cannot run, say "unverified" and why. Never write "should work".

## 5. Hand off

Change only what was asked and report anything else you noticed. End with "Ready for your review." and the files
created, changed and deleted.
