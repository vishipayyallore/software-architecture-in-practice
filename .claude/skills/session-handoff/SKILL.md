---
name: session-handoff
description: Start and end a session the same way in Claude and Copilot - check the work branch, read state and memory, then save state at the end.
---

# Session handoff

## Start

1. Run `git branch --show-current`. Edits need today's `swamy/<ddmmm>-work`.
2. If it is `main` or an older branch, run `git fetch`, then create today's branch using the exceptions in
   `AGENTS.md` section 1. Start from `origin/main` if `git diff --stat origin/main <older>` is empty; from `<older>`
   if `git log <older>..origin/main --oneline` is empty; otherwise stop and ask Swamy.
3. Read `docs/ai/state/STATE.md`, `docs/ai/memory/MEMORY.md`, `CONVENTIONS.md` and `CORRECTIONS.md`.
4. State the focus in one line.

## End

1. Overwrite `docs/ai/state/STATE.md` (60 lines at most): Focus, Last completed, Next step, Open questions.
2. Save each new durable fact as one file in `docs/ai/memory/` and add one line to `MEMORY.md`.

Never store secrets, anything the repository already records, or one-session details.
