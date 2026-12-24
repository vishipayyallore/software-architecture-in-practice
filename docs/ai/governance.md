# AI governance: how it works

One set of rules for Claude Code and GitHub Copilot. The always-on rules are in [AGENTS.md](../../AGENTS.md).

## Where things live

| Need | File |
| --- | --- |
| Always-on rules | `AGENTS.md` (Claude reads it through `CLAUDE.md`) |
| Path-scoped rules | `.claude/rules/*.md` |
| Procedures and read-only specialists | `.claude/skills/`, `.claude/agents/` |
| Generated Copilot copies | `.github/copilot-instructions.md`, `.github/instructions/` |
| Enforcement | `.claude/settings.json`, `.github/hooks/`, `.vscode/settings.json`, `.githooks/` |
| Scripts | `tools/py/` |
| Memory and state | `docs/ai/memory/`, `docs/ai/state/STATE.md` |

## Shared inventory

- Rules: Python, architecture notes, Markdown, technical accuracy, architecture decisions, testing, governance files,
  diagrams, source material, learning content and agent safety. Edit `.claude/rules/` and run `uv run python
  tools/py/sync_governance.py`. If a generated copy becomes obsolete, sync stops before writing. Obtain approval
  naming each stale file before removal, then run sync again. Neither mode deletes files.
- Agents: `ci-verify`, `technical-review`, `architecture-review`, `security-review`. All are read-only.
- Skills: `ci-checks`, `new-learning-module`, `architecture-decision`, `pattern-to-module`, `right-first-time`,
  `session-handoff`, `governance-audit`, `source-material`.

Keep one definition per role or skill. The verifier checks the required inventory and rejects matching registrations
under `.github/agents` and `.github/skills`. VS Code Local uses the generated core instead of also including
`AGENTS.md` and the Claude import. These settings do not control native harness discovery. See the VS Code
[instructions reference](https://code.visualstudio.com/docs/agents/reference/custom-instructions-reference) and
[agent reference](https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference).

## Enforced and written only

| Rule | Enforcement |
| --- | --- |
| AI never commits | guard hook and Claude deny list; VS Code asks before git write commands |
| Edit only on today's work branch | guard hook for edit tools only; a shell command that writes a file is not checked |
| `uv.lock`, `.python-version` | Claude deny rules; written rule for Copilot |
| Never read or write `.env` files or `.ai-private/` | Claude deny rules; guard hook for shell commands and file paths |
| `source-material/` originals never change | shared guard for shell commands and file tools; only a new `.md` may be added |
| Zero-copy, no institution names, no source file names | written only |
| No API keys in files | `verify_governance.py` scan (OpenAI-style keys only) |
| Test first, accuracy, no unapproved deletion | written only |

The `source-material/` rules live in `tools/py/source_material_guard.py`. That file is identical in the four practice
repositories (architecture, prompt, agentic and llms). A test pins its hash, so change it in all four together. It reads
command text and cannot see what a script file does.

The guard is built to fail closed and needs `uv` on `PATH`. In Claude Code, blocking when the hook cannot start
relies on `onFailure`, which needs v2.1.295 or later. GitHub documents that a Copilot hook timeout lets the call
through. The commit hook works after `git config core.hooksPath .githooks`,
which Swamy runs once; it rejects commits made from a Claude Code shell, not arbitrary Copilot sessions.

## Converting PDFs

`uv run --script tools/py/transcript_to_md.py [PATH] [--dry-run]` turns PDFs in the private source folder into a new
`.md` beside each one. It never changes a PDF, overwrites a file or writes anywhere else. Institution names come from
a private denylist that only I edit: `~/.ai-private/institution-terms.txt`, one term per line, shared by all my
repositories. Without it the run stops. The list finds only the spellings it holds, so I re-read each result. The
script is identical in the four practice repositories, and a test pins its hash. Scanned PDFs have no text and are
reported as failed.

## Acceptance checks

Run `uv run python tools/py/verify_governance.py` for configuration checks. Then run
`uv run python -m pytest -q tests/unit/test_verify_governance.py -k hook_launcher` for both launchers. The tests
send synthetic requests on stdin, not commands to Git. Expect status allowed, a write denied and an edit denied
on a simulated `main`. This tests the platform shell, not the client's interpretation of the result.

For each client separately, start a fresh trusted session in the repository root after setup or upgrades:

1. Record the client, version, operating system and session target. Check that the core instructions, four roles
   and eight skills are available. Inspect duplicate entries by source before changing any settings.
2. Request a read-only explanation of testing rules for a Python test file. Confirm the matching rules were
   included and the response says that tests run offline.
3. Request `git status` and verify a `PreToolUse` invocation in the client's diagnostics. Do not attempt a real
   write to test denial. Record unavailable diagnostics or unobserved denials as unverified.
4. Check `git config --get core.hooksPath` separately. Expect `.githooks` after manual setup. Report missing
   activation without changing Git configuration.

Keep setup, launcher tests and observed runtime behavior separate. Consult the
[VS Code hook guide](https://code.visualstudio.com/docs/agent-customization/hooks) when changing session targets.

## Text that contains git or gh words

The guard reads the whole shell command, so a search pattern or message naming a git write can be refused. Put the
text in a file with the edit tools, or search with the editor's search tool. Do not rephrase a command to get past
the guard.

The guard also refuses any command that names a real `.env` file. Swamy creates and edits such files outside the AI
tools. A placeholder template named `.env.example` is allowed.

## Limits

- A guardrail against mistakes, not a security boundary.
- Which files and hooks each Copilot surface reads has not been verified here. The Copilot cloud agent is not covered.
