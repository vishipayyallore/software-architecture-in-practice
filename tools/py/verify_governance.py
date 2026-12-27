"""Check the repository's AI governance files. Standard library only.

Usage: ``uv run python tools/py/verify_governance.py [--root PATH]``
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

from governance_lib import (
    EXIT_CODE_SUFFIX,
    POWERSHELL_EXIT_SUFFIX,
    hook_powershell_command,
    hook_shell_command,
    normalize_lf,
    read_rule,
)
from sync_governance import sync

AGENTS = ("ci-verify", "technical-review", "architecture-review", "security-review")
SKILLS = (
    "ci-checks",
    "new-learning-module",
    "pattern-to-module",
    "right-first-time",
    "session-handoff",
    "start-my-day",
    "raise-pull-request",
    "architecture-decision",
    "governance-audit",
    "source-material",
)
REQUIRED_FILES = (
    *(f".claude/agents/{name}.md" for name in AGENTS),
    *(f".claude/skills/{name}/SKILL.md" for name in SKILLS),
    "AGENTS.md",
    "CLAUDE.md",
    ".claude/settings.json",
    ".github/copilot-instructions.md",
    ".github/hooks/git-guard.json",
    ".vscode/settings.json",
    ".gitattributes",
    ".githooks/commit-msg",
    "docs/ai/governance.md",
    "docs/ai/memory/MEMORY.md",
    "docs/ai/state/STATE.md",
    "tools/py/block_git_writes.py",
    "tools/py/source_material_guard.py",
    "tools/py/governance_lib.py",
    "tools/py/sync_governance.py",
    "tools/py/transcript_to_md.py",
    "tools/py/verify_governance.py",
)
FORBIDDEN_VERBS = (
    "add",
    "commit",
    "push",
    "stash",
    "reset",
    "rebase",
    "merge",
    "cherry-pick",
    "revert",
    "tag",
    "clean",
    "restore",
    "checkout",
)
# `switch`, `pull` and `branch -d` are not denied: the guard hook allows only their narrow forms (AGENTS.md section 1).
FLAGGED_VARIANT_VERBS = ("add", "commit", "push")
# Order matters: the last pattern carves the template out of `.env.*`. A Read deny also stops Edit and Write
# (code.claude.com/docs/en/permissions, read 24 December 2026).
SECRET_READ_RULES = ("Read(.env)", "Read(.env.*)", "Read(!.env.example)", "Read(.ai-private/**)", "Read(~/.ai-private/**)")
UV_MANAGED_FILES = ("uv.lock", ".python-version")
HOOK_EVENT = "PreToolUse"
COPILOT_COMMAND = "uv run --no-project python tools/py/block_git_writes.py --any-tool"
TERMINAL_RULES = (
    r"/(^|[\s&;|(\\/])git(\.exe)?\s+(.*\s)?"
    r"(add|commit|push|pull|stash|reset|rebase|merge|cherry-pick|revert|tag|clean|restore|checkout|switch|rm|mv|am)(\s|$)/",
    r"/(^|[\s&;|(\\/])gh(\.exe)?\s+((pr|issue)\s+(create|merge|close|edit|ready|review|comment|reopen)"
    r"|release|repo\s+(create|delete|edit|fork|rename|archive)|api)(\s|$)/",
)
HOOK_MATCHER = "Bash|PowerShell|Monitor|mcp__terminal__run_in_terminal|mcp__workspace__bash|Write|Edit|MultiEdit|NotebookEdit"
ASK_PATHS = (
    ".claude/settings.json",
    ".vscode/settings.json",
    ".githooks/**",
    ".github/hooks/**",
    "tools/py/block_git_writes.py",
    "tools/py/source_material_guard.py",
)
BUDGET_AGENTS, BUDGET_COMBINED, BUDGET_RULE, BUDGET_MEMORY, BUDGET_STATE = 130, 200, 60, 50, 60
MAX_DESCRIPTION = 300
SELFTEST_BLOCKED = (
    "git commit -m x",
    "git -C . commit -m x",
    "git add .",
    "git push",
    "gh pr create",
    "git switch main",
    "git diff --ext-diff",
    "cat .env",
    "rm source-material/book.pdf",
    "echo x > source-material/book.pdf",
)
LINK_PATTERN = re.compile(r"\]\(([^)\s]+)\)")
SECRET_PATTERN = re.compile(r"(?<![A-Za-z0-9_-])sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}")
REPLACEMENT_CHARACTER = chr(0xFFFD)
BINARY_SUFFIXES = frozenset({".pdf", ".zip", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".docx", ".xlsx", ".pptx"})


def hook_entry() -> dict:
    """The one hook entry ``.claude/settings.json`` must register."""
    return {
        "matcher": HOOK_MATCHER,
        "hooks": [
            {
                "type": "command",
                "command": hook_shell_command("block_git_writes.py"),
                "powershell": hook_powershell_command("block_git_writes.py"),
                "cwd": ".",
                "onFailure": "block",
            }
        ],
    }


def expected_settings() -> dict:
    """The minimum valid ``.claude/settings.json``."""
    deny = []
    for tool in ("Bash", "PowerShell"):
        deny += [f"{tool}(git {verb} *)" for verb in FORBIDDEN_VERBS]
        for verb in FLAGGED_VARIANT_VERBS:
            deny += [f"{tool}(git -C * {verb} *)", f"{tool}(git -c * {verb} *)"]
    deny += [f"{tool}({name})" for tool in ("Edit", "Write") for name in UV_MANAGED_FILES]
    deny += SECRET_READ_RULES
    ask = [f"{tool}({path})" for tool in ("Edit", "Write") for path in ASK_PATHS]
    return {
        "autoMemoryEnabled": False,
        "permissions": {"deny": deny, "ask": ask},
        "hooks": {HOOK_EVENT: [hook_entry()]},
    }


def _read(root: Path, relative: str) -> str | None:
    path = root / relative
    return normalize_lf(path.read_text(encoding="utf-8", errors="replace")) if path.is_file() else None


def _files(root: Path) -> list[Path]:
    """Every file git does not ignore, tracked or not."""
    output = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=root, capture_output=True, check=True
    ).stdout
    paths = (root / name.decode("utf-8") for name in output.split(b"\0") if name)
    return sorted(path for path in paths if path.is_file())


def check_required_files(root: Path) -> list[str]:
    errors = []
    for relative in REQUIRED_FILES:
        path = root / relative
        if not path.is_file():
            errors.append(f"missing required file: {relative}")
        elif path.stat().st_size == 0:
            errors.append(f"required file is empty: {relative}")
    for pattern in (".claude/rules/*.md", ".claude/skills/*/SKILL.md", ".claude/agents/*.md"):
        if not list(root.glob(pattern)):
            errors.append(f"no files found under {pattern}")
    return errors


def check_claude_import(root: Path) -> list[str]:
    text = _read(root, "CLAUDE.md")
    if text is None or "@AGENTS.md" not in text.split():
        return ["CLAUDE.md must import AGENTS.md with a line containing @AGENTS.md"]
    return []


def check_rules(root: Path) -> list[str]:
    errors = []
    for rule in sorted((root / ".claude/rules").glob("*.md")):
        try:
            read_rule(rule)
        except ValueError as error:
            errors.append(str(error))
    return errors


def check_generated_parity(root: Path) -> list[str]:
    try:
        stale = sync(root, check_only=True)
    except (ValueError, OSError) as error:
        return [f"cannot check generated files: {error}"]
    return [f"generated file out of date (run sync_governance.py): {path}" for path in stale]


def _frontmatter(text: str) -> dict[str, str]:
    lines = normalize_lf(text).split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        return {}
    pairs = (line.split(":", 1) for line in lines[1 : lines.index("---", 1)] if ":" in line)
    return {key.strip(): value.strip() for key, value in pairs}


def check_skills_agents(root: Path) -> list[str]:
    errors = []
    items = [(path, path.parent.name) for path in sorted((root / ".claude/skills").glob("*/SKILL.md"))]
    items += [(path, path.stem) for path in sorted((root / ".claude/agents").glob("*.md"))]
    for path, expected_name in items:
        relative = path.relative_to(root).as_posix()
        fields = _frontmatter(path.read_text(encoding="utf-8"))
        if fields.get("name") != expected_name:
            errors.append(f"{relative}: frontmatter 'name' must be '{expected_name}'")
        errors += [
            f"{relative}: quote the '{key}' value, an unquoted ': ' is invalid YAML"
            for key, value in fields.items()
            if ": " in value and value[0] not in "\"'"
        ]
        description = fields.get("description", "")
        if not description:
            errors.append(f"{relative}: missing 'description' in frontmatter")
        elif len(description) > MAX_DESCRIPTION:
            errors.append(f"{relative}: description is {len(description)} chars (max {MAX_DESCRIPTION})")
    for folder, pattern, names in (("agents", "*.md", AGENTS), ("skills", "*/SKILL.md", SKILLS)):
        for path in (root / ".github" / folder).glob(pattern):
            default = path.parent.name if folder == "skills" else path.stem.removesuffix(".agent")
            name = _frontmatter(path.read_text(encoding="utf-8")).get("name", default).strip("\"'")
            if name in names:
                errors.append(f"{path.relative_to(root).as_posix()}: duplicate shared {folder} registration for {name}")
    return errors


def check_budgets(root: Path) -> list[str]:
    errors = []
    limits = [
        ("AGENTS.md", BUDGET_AGENTS),
        ("docs/ai/memory/MEMORY.md", BUDGET_MEMORY),
        ("docs/ai/state/STATE.md", BUDGET_STATE),
    ]
    limits += [(f".claude/rules/{rule.name}", BUDGET_RULE) for rule in sorted((root / ".claude/rules").glob("*.md"))]
    for relative, limit in limits:
        text = _read(root, relative)
        if text is not None and len(text.splitlines()) > limit:
            errors.append(f"{relative} has {len(text.splitlines())} lines (max {limit})")
    combined = sum(len((_read(root, name) or "").splitlines()) for name in ("AGENTS.md", "CLAUDE.md"))
    if combined > BUDGET_COMBINED:
        errors.append(f"AGENTS.md + CLAUDE.md have {combined} lines (max {BUDGET_COMBINED})")
    return errors


def _check_claude(data: dict) -> list[str]:
    expected = expected_settings()
    errors = []
    permissions = data.get("permissions", {})
    if not isinstance(permissions, dict):
        return [".claude/settings.json: invalid permissions"]
    for kind in ("deny", "ask"):
        present = permissions.get(kind, [])
        if not isinstance(present, list) or not all(isinstance(item, str) for item in present):
            errors.append(f".claude/settings.json: invalid {kind} list")
            continue
        errors += [
            f".claude/settings.json is missing {kind} rule: {rule}"
            for rule in expected["permissions"][kind]
            if rule not in present
        ]
    hooks = data.get("hooks")
    entries = hooks.get(HOOK_EVENT) if isinstance(hooks, dict) else None
    if not isinstance(entries, list) or hook_entry() not in entries:
        errors.append(f".claude/settings.json has no {HOOK_EVENT} hook with the required guard launcher")
    if data.get("autoMemoryEnabled") is not False:
        errors.append(".claude/settings.json must set autoMemoryEnabled to false")
    return errors


def copilot_hook_entry() -> dict:
    return {
        "type": "command",
        "command": COPILOT_COMMAND + EXIT_CODE_SUFFIX,
        "powershell": COPILOT_COMMAND + POWERSHELL_EXIT_SUFFIX,
        "cwd": ".",
        "timeout": 30,
    }


def _check_copilot(data: dict) -> list[str]:
    hooks = data.get("hooks")
    entries = hooks.get(HOOK_EVENT) if isinstance(hooks, dict) else None
    if type(data.get("version")) is not int or data["version"] != 1 or entries != [copilot_hook_entry()]:
        return [f".github/hooks/git-guard.json: expected version 1 and the {HOOK_EVENT} guard with --any-tool"]
    return []


def _check_vscode(data: dict) -> list[str]:
    required = {
        "chat.useAgentsMdFile": False,
        "chat.useClaudeMdFile": False,
        "chat.includeApplyingInstructions": True,
        "github.copilot.chat.codeGeneration.useInstructionFiles": True,
    }
    errors = [
        f".vscode/settings.json: expected {key} = {value}" for key, value in required.items() if data.get(key) is not value
    ]
    rules = data.get("chat.tools.terminal.autoApprove")
    if not isinstance(rules, dict) or any(rules.get(pattern) is not False for pattern in TERMINAL_RULES):
        errors.append(".vscode/settings.json: missing git or gh confirmation rule in chat.tools.terminal.autoApprove")
    return errors


def check_settings(root: Path) -> list[str]:
    errors = []
    for name, validate in (
        (".claude/settings.json", _check_claude),
        (".github/hooks/git-guard.json", _check_copilot),
        (".vscode/settings.json", _check_vscode),
    ):
        try:
            data = json.loads((root / name).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            errors.append(f"{name} cannot be read as JSON ({type(error).__name__})")
            continue
        if not isinstance(data, dict):
            errors.append(f"{name}: expected a JSON object")
            continue
        errors.extend(validate(data))
    return errors


def check_hook_selftest(root: Path) -> list[str]:
    try:
        spec = importlib.util.spec_from_file_location("_guard_selftest", root / "tools/py/block_git_writes.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        branch = module.work_branch()
        errors = [f"hook self-test: '{c}' must be blocked" for c in SELFTEST_BLOCKED if module.decide(c)[0]]
        allowed = ("git status", f"git switch {branch}", f"git switch -c {branch}")
        errors += [f"hook self-test: '{c}' must be allowed" for c in allowed if not module.decide(c)[0]]
        return errors
    except Exception as error:  # noqa: BLE001 - a guard that cannot load is itself a failure
        return [f"hook self-test could not run block_git_writes.py ({type(error).__name__})"]


def check_links(root: Path) -> list[str]:
    errors = []
    for path in (root / "AGENTS.md", root / "CLAUDE.md", *sorted((root / "docs/ai").rglob("*.md"))):
        if not path.is_file():
            continue
        for target in LINK_PATTERN.findall(path.read_text(encoding="utf-8", errors="replace")):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            if not (path.parent / target.split("#", 1)[0]).exists():
                errors.append(f"{path.relative_to(root).as_posix()}: broken link to {target}")
    return errors


def check_encoding(root: Path) -> list[str]:
    """No text file may be invalid UTF-8 or contain the replacement character."""
    errors = []
    for path in _files(root):
        if path.suffix.lower() in BINARY_SUFFIXES:
            continue
        relative = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"{relative} is not valid UTF-8")
            continue
        errors += [
            f"U+FFFD (replacement character) found at {relative}:{number}"
            for number, line in enumerate(text.splitlines(), start=1)
            if REPLACEMENT_CHARACTER in line
        ]
    return errors


def scan_secrets(root: Path) -> list[str]:
    """Positions of OpenAI-style keys in files git does not ignore. The key itself is never returned."""
    findings = []
    for path in _files(root):
        text = path.read_bytes().decode("utf-8", errors="replace")
        relative = path.relative_to(root).as_posix()
        findings += [
            f"{relative}:{number}: possible API key"
            for number, line in enumerate(text.splitlines(), start=1)
            if SECRET_PATTERN.search(line)
        ]
    return findings


CHECKS = (
    check_required_files,
    check_claude_import,
    check_rules,
    check_generated_parity,
    check_skills_agents,
    check_budgets,
    check_settings,
    check_hook_selftest,
    check_links,
    check_encoding,
    scan_secrets,
)


def run_checks(root: Path) -> list[str]:
    errors = []
    for check in CHECKS:
        try:
            errors += check(root)
        except (OSError, subprocess.SubprocessError) as error:
            errors.append(f"{check.__name__} could not run ({type(error).__name__})")
    return errors


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Verify the AI governance files.")
    parser.add_argument("--root", default=".", help="repository root (default: current directory)")
    errors = run_checks(Path(parser.parse_args(argv).root).resolve())
    for error in errors:
        print(error)
    if not errors:
        print("OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
