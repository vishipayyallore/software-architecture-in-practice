"""Shared helpers for the governance scripts (rules and hook launchers). Standard library only."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


def hook_command(script_name: str, *, prefix: tuple[str, ...] = ()) -> str:
    """Launch a standard-library hook without requiring shell-specific environment expansion."""
    if script_name not in {"block_git_writes.py"}:
        raise ValueError("unsupported governance hook script")
    if any(re.fullmatch(r"[A-Za-z0-9_-]+", part) is None for part in prefix):
        raise ValueError("unsupported governance hook directory")
    parts = ", ".join(repr(part) for part in (*prefix, "tools", "py", script_name))
    code = [
        "import os, runpy, sys",
        "from pathlib import Path",
        "try:",
        "    root = Path(os.environ.get('CLAUDE_PROJECT_DIR') or Path.cwd()).resolve()",
        f"    script = next(p.joinpath({parts}) for p in (root, *root.parents) if p.joinpath({parts}).is_file())",
    ]
    if not prefix:
        code.append("    root = script.parents[2]")
    code += [
        "    sys.path.insert(0, str(script.parent))",
        "    sys.argv = [str(script)]",
        "    runpy.run_path(str(script), run_name='__main__')",
        "except SystemExit as error:",
        "    if error.code in (0, 2):",
        "        raise",
        "    print('Governance hook returned an unexpected exit code', file=sys.stderr)",
        "    sys.exit(2)",
        "except BaseException as error:",
        "    print(f'Governance hook failed ({type(error).__name__})', file=sys.stderr)",
        "    sys.exit(2)",
    ]
    return 'uv run --no-project python -c "' + "\n".join(code) + '"'


# `pwsh -Command` turns a native exit code other than 0 or 1 into 1 unless the command ends with this (about_Pwsh,
# PowerShell 7.6), and Claude Code and VS Code read 1 as a non-blocking error. In bash or sh the unset variable leaves
# a bare `exit`, which keeps the last command's status. Review 2026-10-06 third pass, I6.
EXIT_CODE_SUFFIX = "; exit $LASTEXITCODE"


def hook_shell_command(script_name: str, *, prefix: tuple[str, ...] = ()) -> str:
    """The hook launcher as a shell runs it: exit code 2 survives Git Bash, sh and PowerShell alike."""
    return hook_command(script_name, prefix=prefix) + EXIT_CODE_SUFFIX


# For fields that only PowerShell reads. A program that is not found leaves $LASTEXITCODE unset, so a bare `exit` would
# report success and the call would go ahead unguarded. Not valid in bash or sh. Review 2026-12-17, F9.
POWERSHELL_EXIT_SUFFIX = "; if ($null -eq $LASTEXITCODE) { exit 2 }" + EXIT_CODE_SUFFIX


def hook_powershell_command(script_name: str, *, prefix: tuple[str, ...] = ()) -> str:
    """The hook launcher for a PowerShell-only field: it blocks when the launcher cannot start."""
    return hook_command(script_name, prefix=prefix) + POWERSHELL_EXIT_SUFFIX


@dataclass(frozen=True)
class Rule:
    name: str
    paths: list[str]
    body: str


def normalize_lf(text: str) -> str:
    """Normalise CRLF and lone CR to LF so Windows checkouts compare equal to generated output."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_rule(path: Path) -> Rule:
    """Parse ``.claude/rules/NN-name.md``: frontmatter with a ``paths:`` list, then the body."""
    text = normalize_lf(path.read_text(encoding="utf-8"))
    if not text.startswith("---\n"):
        raise ValueError(f"{path.name}: missing frontmatter (expected a leading '---' block with 'paths:')")
    end = text.find("\n---\n", 3)
    if end == -1:
        raise ValueError(f"{path.name}: frontmatter is not closed with '---'")
    front, body = text[4:end], text[end + 5 :]
    paths: list[str] = []
    seen_paths_key = False
    for line in front.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped == "paths:":
            seen_paths_key = True
        elif seen_paths_key and stripped.startswith("- "):
            paths.append(stripped[2:].strip().strip("\"'"))
        else:
            raise ValueError(f"{path.name}: unsupported frontmatter line '{stripped}' (only a 'paths:' list is allowed)")
    if not seen_paths_key or not paths:
        raise ValueError(f"{path.name}: 'paths:' must list at least one glob")
    return Rule(name=path.stem, paths=paths, body=body.lstrip("\n"))
