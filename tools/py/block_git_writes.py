"""PreToolUse hook: block AI git writes (spec 4.1) and edits off today's work branch. Standard library only.

Claude Code feeds the hook a JSON payload on stdin (``tool_input.command``, or ``tool_input.file_path`` for an edit
tool). Exit code 2 blocks the tool call; any other non-zero exit is a *non-blocking* error, so every failure path here
returns 2 (fail closed).

The decision is an allowlist: any ``git`` or ``gh`` use that is not explicitly read-only is blocked. Text that
merely mentions ``git commit`` inside a string is also blocked (fail-safe); use the file tools to write such text.

The one exception (Swamy, 24 October 2026): ``git switch -c`` and ``git switch`` may create and enter today's work
branch, ``swamy/<ddmmm>-work``. Edit tools (Write, Edit, MultiEdit, NotebookEdit) are allowed only in a repository
whose branch is that branch, so ``main`` and older work branches are never edited. Since 9 November 2026 (Swamy) the
start may also be the fetched ``origin/main``, only as ``git switch --no-track -c <today> origin/main``, so a repository
parked on an older branch that ``main`` already holds needs no switch to ``main``.

The second exception (Swamy, 25 October 2026): ``git fetch`` and ``git pull --ff-only`` may refresh ``main`` before
today's work branch is created. Only the exact forms in ``SYNC_FORMS`` pass and each must be the whole command. A fetch
may run in any repository, so one parked on an older work branch can be judged against ``origin/main``; a pull needs
the repository in the payload's ``cwd`` to be on ``main``. A missing or unreadable ``cwd`` blocks both. One leading
``Set-Location <absolute folder>;`` (Copilot's usual shape) may come first; that folder is then checked instead.

The third exception (Swamy, 25 October 2026): right after ``git switch -c <today> <older>``, ``git branch -d <older>``
may delete that older ``swamy/<ddmmm>-work`` branch. Only plain ``-d`` with one such name passes, as the whole command,
while the repository in ``cwd`` is on today's branch. ``-D`` stays blocked, so git itself refuses a delete that would
drop a commit's last reference (``-d`` checks the branch's upstream, or ``HEAD`` when there is none).
"""

from __future__ import annotations

import json
import re
import shlex
import sys
import tempfile
from datetime import date
from pathlib import Path

READ_ONLY_GIT = frozenset(
    {
        "status",
        "diff",
        "log",
        "show",
        "show-ref",
        "blame",
        "ls-files",
        "rev-parse",
        "rev-list",
        "shortlog",
        "check-ignore",
        "ls-tree",
        "describe",
        "grep",
    }
)
BRANCH_LIST_FLAGS = frozenset({"-a", "-r", "-v", "-vv", "--list", "--show-current", "--all", "--remotes"})
# Read-only forms allowed at Swamy's request on 11 October 2026. Their write forms, and options that start another
# program, stay blocked: `git grep -O`/`--open-files-in-pager` opens a pager program, `--textconv` runs filter programs.
GREP_PROGRAM_OPTION = re.compile(r"-(?!-)[A-Za-z0-9]*O.*|--op.*|--textconv.*")
# Closed 25 October 2026 (review G5): `--ext-diff` runs the configured external diff program and `--textconv` a filter
# program, on any read-only command that takes them. Git also accepts an unambiguous abbreviation of a long option, so the
# shortest forms that could still name them are blocked too (`--text` is left alone: it is the harmless `-a`).
PROGRAM_STARTING_FLAGS = (("--ext-diff", 5), ("--textconv", 7))
# A GIT_ variable set before git (`GIT_PAGER=x git log`, `$env:GIT_EXTERNAL_DIFF = ...; git diff`, `env GIT_PAGER=x git`)
# names a program or changes what git runs. Windows treats environment names as case-insensitive, so this does too.
GIT_ENV_ASSIGNMENT = re.compile(r"(?<![A-Za-z0-9_])GIT_[A-Z0-9_]+\s*=", re.IGNORECASE)
# A pipe into a file writer writes a named file just as `>` does (review 2026-12-05, M1).
FILE_WRITER_PIPE = re.compile(
    r"\|\s*(?:Out-File|Set-Content|Add-Content|Tee-Object|tee|ac|sc|Export-Csv|epcsv)\b", re.IGNORECASE
)
CAT_FILE_QUERY_FLAGS = frozenset({"-t", "-s", "-p", "-e"})
REMOTE_GET_URL_FLAGS = frozenset({"--push", "--all"})
CONFIG_READ_FLAGS = frozenset({"--get", "--get-all", "--get-regexp", "--list", "-l"})
CONFIG_WRITE_FLAGS = frozenset(
    {"--unset", "--unset-all", "--add", "--replace-all", "--edit", "-e", "--remove-section", "--rename-section"}
)
# "-c key=value" and "--config-env" are deliberately absent: they can make a "read-only" command run a program.
GIT_FLAGS_WITH_VALUE = frozenset({"-C", "--git-dir", "--work-tree", "--namespace", "--super-prefix"})
PRIVATE_FOLDER = ".ai-private"
# Real environment files (`.env`, `.env.local`, `.env*`) hold secrets; only the `.env.example` template may be named. A word
# character before the dot is skipped, so `process.env` passes (Swamy, 24 December 2026).
SECRET_FILE = re.compile(r"(?<!\w)\.env(?![\w-])(?!\.example(?![\w.-]))", re.IGNORECASE)
SECRET_REASON = (
    ".env files hold secrets and .ai-private/ is private; only .env.example may be read or changed (AGENTS.md section 3)"
)
GIT_STANDALONE_FLAGS = frozenset(
    {
        "--no-pager",
        "-p",
        "-P",
        "--paginate",
        "--no-optional-locks",
        "--no-replace-objects",
        "--bare",
        "--literal-pathspecs",
        "--glob-pathspecs",
        "--noglob-pathspecs",
        "--icase-pathspecs",
    }
)
GH_READ_ONLY = {
    "pr": {"view", "list", "status", "diff", "checks"},
    "issue": {"view", "list", "status"},
    "repo": {"view", "list"},
    # CI results: rerun, cancel, delete, download, watch and workflow run/enable/disable stay blocked.
    "run": {"view", "list"},
    "workflow": {"view", "list"},
}
GH_FLAGS_WITH_VALUE = frozenset({"-R", "--repo", "--hostname"})
# A block reason echoes only a short plain word (lower-case letters and hyphens). Anything else in a command may be
# pasted data, such as a token-shaped pattern with digits, brackets or underscores, so the reason shows a placeholder
# instead (hook output is stored in session logs).
PLAIN_WORD = re.compile(r"[a-z][a-z-]{0,23}")
OPTION_NAME = re.compile(r"--?[a-z][a-z-]{0,23}")
# The month is a fixed English abbreviation rather than strftime, so the branch name never depends on the locale.
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
WORK_BRANCH_PATTERN = re.compile(rf"swamy/\d{{2}}(?:{'|'.join(MONTHS)})-work")
SWITCH_CREATE_FLAGS = frozenset({"-c", "--create"})
# The exact argument lists allowed after each subcommand. `--ff-only` makes a pull fail instead of merging or rebasing;
# any other remote, refspec or option (`--upload-pack`, `--rebase`, `main:main`) can move a branch or start a program.
SYNC_BRANCH = "main"
SYNC_FORMS = {
    "fetch": ((), ("origin",)),
    "pull": (("--ff-only",), ("--ff-only", "origin", "main")),
}
# Text after `git` for a fetch or pull: letters, digits, spaces and hyphens only, so no quote, `$`, redirection or
# separator can hide a second command or a file write.
SYNC_TEXT_PATTERN = re.compile(r"[A-Za-z0-9 \t-]*")
# The same for `branch -d <name>`, which also needs `/` for the `swamy/<ddmmm>-work` name.
DELETE_TEXT_PATTERN = re.compile(r"[A-Za-z0-9 \t/-]*")
# Copilot's terminal tool puts `Set-Location <folder>;` in front of every command, while Claude keeps its folder between
# calls. That one prefix may come before a fetch, pull or branch delete, so the checks run against its folder. The folder
# must be quoted or bare with none of the characters that start a second command or expand a variable.
LOCATION_PREFIX = re.compile(
    r"(?:set-location|sl|cd|chdir)\s+(?:-(?:literal)?path\s+)?"
    r"""(?:"(?P<double>[^"$`;&|<>()]+)"|'(?P<single>[^'$`;&|<>()]+)'|(?P<bare>[^\s"'$`;&|<>()]+))\s*;""",
    re.IGNORECASE,
)
# Copilot also batches read-only checks in front of the sync (`git branch --show-current; git status --short; git
# fetch`). Only a plain git command from this list, with safe arguments, may come first: none of them changes the
# branch or the folder, so the branch checked for a pull or delete is still the branch it runs on. switch, checkout,
# fetch, pull and every writing command are absent, and each command is also checked on its own by `_check_git`.
READ_ONLY_CHECK = (
    r"git(?:\.exe)?[ \t]+(?:status|log|diff|show|rev-parse|ls-files|blame|show-ref|remote|branch)"
    r"(?:[ \t]+[A-Za-z0-9=./:_,~-]+)*[ \t]*;[ \t]*"
)
# Copilot prints a repo name before its checks when it loops over several repos (`Write-Output 'HUB'; ...`). That is
# output only and writes nothing. A single-quoted PowerShell string is never expanded, so only plain characters are
# allowed inside it: no quote, `$`, backtick, `;`, `&`, `|`, `<` or `>`, and no double quotes at all. A git word inside
# the label is still judged as a git command by `decide`, so a label cannot smuggle one in.
ECHO_LABEL = r"(?:write-output|write-host|echo)[ \t]+'[A-Za-z0-9 _.:/-]*'[ \t]*;[ \t]*"
LEADING_CHECKS = re.compile(rf"(?:{LOCATION_PREFIX.pattern}\s*)?(?:{READ_ONLY_CHECK}|{ECHO_LABEL})*", re.IGNORECASE)
# Names are compared as lower-case letters only. Claude calls them Write, Edit, MultiEdit and NotebookEdit; Copilot CLI
# calls them create, edit and apply_patch, and runs the Claude-format hook for them too (GitHub hooks reference).
EDIT_TOOL_NAMES = frozenset({"write", "edit", "multiedit", "notebookedit", "create", "applypatch"})
# VS Code Local's edit tools, for the --any-tool entry, under both the names in its tool schemas (createFile) and the
# names it can send (create_file). A leading "copilot" is dropped first. A tool not listed here is not checked.
ANY_TOOL_EDIT_NAMES = EDIT_TOOL_NAMES | frozenset(
    {
        "createfile",
        "editfiles",
        "editnotebook",
        "editnotebookfile",
        "insertedit",
        "inserteditintofile",
        "multireplacestring",
        "multireplacestringinfile",
        "replacestring",
        "replacestringinfile",
    }
)
EDIT_PATH_KEYS = ("file_path", "notebook_path", "filePath", "path")
# An apply-patch input is raw text, not JSON: the files it touches are named in its headers (seen 24 October 2026).
PATCH_HEADER = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)\s*$", re.MULTILINE)
# Payload capture for the Copilot hook (24 October 2026): off unless the marker file exists in the temp folder.
CAPTURE_MARKER = "governance-hook-capture.on"
CAPTURE_LOG = "governance-hook-capture.jsonl"
PATH_LIKE = re.compile(r"[A-Za-z]:[\\/]|[\\/]|\.{1,2}[\\/]|[A-Za-z][A-Za-z0-9+.-]*://|\*\*\* ")
HEAD_REF_PREFIX = "ref: refs/heads/"
# `gh auth status --show-token` (or -t, alone or in a cluster such as -at) prints the token into the transcript.
SHOW_TOKEN_PATTERN = re.compile(r"--show-token(?:=.*)?|-[A-Za-z]*t[A-Za-z]*")

# A git/gh/git-xxx executable token. The lookbehind rejects ".git" directories and words like "digit";
# a path separator before the name is allowed so "C:\\tools\\git.exe" and "/usr/bin/git" are caught.
# A git-xxx name followed by a file extension other than ".exe" is a file such as "hooks/git-guard.json", not a
# dashed git command (review 2026-10-06 third pass, I1).
TOOL_PATTERN = re.compile(r"(?<![\w.-])(git-[\w-]+(?!\.(?!exe\b)[a-z0-9])|git(?:\.exe)?|gh(?:\.exe)?)(?![\w-])", re.IGNORECASE)
SEPARATOR_PATTERN = re.compile(r"[;&|\n]")
# A PowerShell backtick or a bash backslash at the end of a line continues the command on the next line. Joining the
# lines first means the next line's words are checked as arguments, not skipped as a separate command. Joining can only
# add arguments to a command, so it never turns a blocked command into an allowed one.
CONTINUATION_PATTERN = re.compile(r"[`\\][ \t]*\r?\n")
# An output redirection (2>&1, >file, >>file, &>file, *>&1 in PowerShell) belongs to the shell, not to git. Quoted
# text matches the first group and is kept, so a ">" inside an argument is never removed. An unquoted target ends at
# a ")", which closes a $( ) substitution such as "$(git rev-parse HEAD 2>/dev/null)" (review 2026-10-06, I12).
REDIRECT_PATTERN = re.compile(
    r"""("[^"]*"|'[^']*')|(?:(?<![\w-])[0-9*]|&)?>>?(?:&(?:[0-9]+|-)|\s*(?:"[^"]*"|'[^']*'|[^\s;&|<>"')]+))"""
)

STOP_MESSAGE = (
    "BLOCKED: {reason}\n"
    "STOP. AI tools never run git write commands, never ask about committing, and never touch the private "
    "denylist folder or the originals in source-material/ (AGENTS.md sections 1 and 3).\n"
    'Do not retry in another form. Finish the task, then say "Ready for your review." and list the files '
    "you created, changed or deleted. Swamy reviews and commits.\n"
    "If git or gh was only text in your command (a pattern, label or path), stop and tell Swamy; the supported "
    "workflow is in docs/ai/governance.md, section 'Text that contains git or gh words'."
)
EDIT_STOP_MESSAGE = (
    "BLOCKED: {reason}\n"
    "STOP. Edit files only on today's work branch ({branch}), never on main (AGENTS.md section 1).\n"
    "Create it with `git switch -c {branch} <start>`, picking the start as skill session-handoff says (main, the "
    "older work branch that holds unmerged work, or `git switch --no-track -c {branch} origin/main` when main already "
    "holds everything). Then repeat the edit. "
    "If that command is blocked, stop and tell Swamy."
)


def _source_guard():
    """The shared `source-material/` guard beside this file. Imported on use, so a missing file blocks the call."""
    import source_material_guard

    return source_material_guard


def work_branch(today: date | None = None) -> str:
    """Today's work branch, for example swamy/24oct-work: the only branch an AI tool may create or edit on."""
    today = today or date.today()
    return f"swamy/{today.day:02d}{MONTHS[today.month - 1]}-work"


def _named(word: str, placeholder: str) -> str:
    """The word if it is a plain word a reason may echo, else a placeholder."""
    return word if PLAIN_WORD.fullmatch(word) else placeholder


def _option(token: str) -> str:
    """An option's name without any value, or a placeholder when it is not a plain option name."""
    name = token.split("=", 1)[0]
    return name if OPTION_NAME.fullmatch(name) else "<option>"


def _lex(segment: str) -> list[str]:
    lexer = shlex.shlex(segment.lstrip("\"'"), posix=False, punctuation_chars=",")
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def _first_unquoted_separator(text: str) -> int:
    """Index of the first command separator outside single or double quotes; the length of the text if none."""
    quote = ""
    for index, char in enumerate(text):
        if quote:
            quote = "" if char == quote else quote
        elif char in "\"'":
            quote = char
        elif SEPARATOR_PATTERN.match(char):
            return index
    return len(text)


def _tokens(rest: str) -> list[str]:
    """Read shell words or quoted argv elements without executing either representation."""
    unredirected = REDIRECT_PATTERN.sub(lambda match: match.group(1) or " ", CONTINUATION_PATTERN.sub(" ", rest))
    try:
        tokens = _lex(SEPARATOR_PATTERN.split(unredirected, maxsplit=1)[0])
    except ValueError:
        # A quoted argument can hold a separator, such as the pipe in a --jq filter (review 2026-10-06 third pass, I2).
        # Read on to the first separator outside quotes. This only lengthens the segment, every git and gh occurrence
        # is still checked on its own, and a quote that stays unbalanced still blocks.
        try:
            tokens = _lex(unredirected[: _first_unquoted_separator(unredirected)])
        except ValueError:
            return ["<malformed arguments>"]
    return [word for token in tokens if set(token) != {","} if (word := token.strip("\"'`()[]"))]


def _has_unquoted(characters: str, text: str) -> bool:
    """Return whether one of the characters appears outside single or double quotes."""
    quote = ""
    for char in text:
        if quote:
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char in characters:
            return True
    return False


def _has_named_file_redirection(text: str) -> bool:
    """Block shell output to a named file while preserving stderr merge and null-device forms."""
    for match in REDIRECT_PATTERN.finditer(text):
        if match.group(1):
            continue
        raw = match.group(0).strip().lower()
        if raw.endswith((">&1", ">&-", "/dev/null", "$null")):
            continue
        if "&>" in raw:
            return True
        if ">>" in raw:
            return True
        if ">" in raw:
            target = raw.split(">", 1)[1].strip()
            if target not in ("&1", "-", "/dev/null", "$null"):
                return True
    return False


def _check_switch(args: list[str], today: date) -> tuple[bool, str]:
    """Allow only `switch -c <today> [<start>]`, `switch --no-track -c <today> origin/main` and `switch <today>`.

    `<start>` is main or an older work branch.
    """
    branch = work_branch(today)
    if args == [branch]:
        return True, f"git switch {branch}"
    if len(args) == 4 and args[0] == "--no-track" and args[1] in SWITCH_CREATE_FLAGS and args[2:] == [branch, "origin/main"]:
        # Swamy, 9 November 2026: start from the fetched main without ever being on main. --no-track keeps the new
        # branch from taking origin/main as its upstream (branch.autoSetupMerge defaults to true; git-scm.com
        # git-switch and git-config, 2.55.0, read 9 November 2026), so a later push never aims at main. The option
        # comes before -c, as the git-switch synopsis shows.
        return True, f"git switch --no-track -c {branch} origin/main"
    if len(args) in (2, 3) and args[0] in SWITCH_CREATE_FLAGS and args[1] == branch:
        start = args[2] if len(args) == 3 else "main"
        if start == "main" or (start != branch and WORK_BRANCH_PATTERN.fullmatch(start)):
            return True, f"git switch -c {branch}"
        return False, f"'git switch -c {branch}' may start only from main or an older work branch"
    return False, f"'git switch' may only create or enter today's work branch {branch}"


def _chained_after(rest: str) -> bool:
    """True when anything follows the command whose arguments are `rest` (review 2026-12-08, L1).

    A switch holds only options and branch names, so any separator counts, quoted or not: a closing quote from a wrapper
    such as `bash -c "..."` must not hide what comes after it. Redirections go first, so `2>&1` is not a separator.
    """
    joined = CONTINUATION_PATTERN.sub(" ", rest)
    unredirected = REDIRECT_PATTERN.sub(lambda match: match.group(1) or " ", joined).strip()
    return SEPARATOR_PATTERN.search(unredirected) is not None


def _check_sync_form(sub: str, args: list[str], options_before: int) -> tuple[bool, str]:
    """Allow `fetch` and `pull` only in the exact forms of SYNC_FORMS, with no git option before the subcommand.

    An option before the subcommand (`-C`, `-c`, `--git-dir`) could point git at another repository or run a program.
    """
    forms = SYNC_FORMS[sub]
    if options_before or tuple(args) not in forms:
        wanted = " or ".join(f"'{' '.join(('git', sub, *form))}'" for form in forms)
        return False, f"'git {sub}' is allowed only as {wanted}, with no option before it"
    return True, f"git {sub}"


def _starts_program(arg: str) -> bool:
    """True for `--ext-diff` or `--textconv`, or a long-option abbreviation of either that git would still accept."""
    return any(
        arg.startswith("--") and len(arg) >= shortest and flag.startswith(arg) for flag, shortest in PROGRAM_STARTING_FLAGS
    )


def _check_branch_delete(args: list[str], options_before: int, today: date) -> tuple[bool, str]:
    """Allow only `branch -d <older work branch>`: plain -d, one `swamy/<ddmmm>-work` name that is not today's.

    `-D`, `--delete`, `-f`, a second name and any option before the subcommand all fall outside this form.
    """
    branch = work_branch(today)
    older = len(args) == 2 and WORK_BRANCH_PATTERN.fullmatch(args[1]) and args[1] != branch
    if options_before or not older:
        return False, f"'git branch -d' is allowed only for one older swamy/<ddmmm>-work branch, never {branch}"
    return True, "git branch -d (older work branch)"


def _check_git(tokens: list[str], today: date) -> tuple[bool, str]:
    index = 0
    while index < len(tokens):
        token = tokens[index]
        name = token.split("=", 1)[0]
        if token == "--version":
            return True, "git --version"
        if name in GIT_FLAGS_WITH_VALUE:
            index += 1 if "=" in token else 2
        elif token in GIT_STANDALONE_FLAGS:
            index += 1
        elif token.startswith("-"):
            return False, f"unknown git option '{_option(token)}'"
        else:
            break
    if index >= len(tokens):
        return True, "bare git"
    sub = tokens[index].lower()
    args = tokens[index + 1 :]
    if sub in READ_ONLY_GIT or sub == "reflog":
        if any(re.search(r"--output(?:\b|=)", arg) for arg in args):
            return False, f"'git {sub} --output' writes a file"
        flag = next((arg for arg in args if _starts_program(arg)), None)
        if flag is not None:
            return False, f"'git {sub} {_option(flag)}' can start another program"
    if sub in READ_ONLY_GIT:
        if sub == "grep" and any(GREP_PROGRAM_OPTION.fullmatch(arg) for arg in args):
            return False, "'git grep' with an option that starts another program"
        return True, f"git {sub}"
    if sub == "reflog" and (not args or args[0] == "show" or args[0].startswith("-")):
        return True, "git reflog (show)"
    if sub == "cat-file":
        flags = [arg for arg in args if arg.startswith("-")]
        if len(flags) == 1 and flags[0] in CAT_FILE_QUERY_FLAGS:
            return True, "git cat-file (query)"
    if sub == "branch" and all(arg in BRANCH_LIST_FLAGS or arg.startswith("--format=") for arg in args):
        return True, "git branch (list)"
    if sub == "branch" and "--list" in args:
        # Swamy, 9 November 2026: after --list every non-option argument is a pattern to match, never a branch to create
        # ("you must use --list; otherwise the command may be interpreted as branch creation", git-scm.com git-branch,
        # 2.56.0, read 9 November 2026). Every option must still be a listing flag, so -d, -m, -c, -f and -- block, and
        # -l stays blocked: only the long --list opens patterns.
        options = [arg for arg in args if arg.startswith("-")]
        if all(arg in BRANCH_LIST_FLAGS or arg.startswith("--format=") for arg in options):
            return True, "git branch --list <pattern>"
    if sub == "remote" and all(arg in {"-v", "--verbose"} for arg in args):
        return True, "git remote -v"
    if sub == "remote" and args[:1] == ["get-url"]:
        names = [arg for arg in args[1:] if not arg.startswith("-")]
        if len(names) <= 1 and all(arg in REMOTE_GET_URL_FLAGS for arg in args[1:] if arg.startswith("-")):
            return True, "git remote get-url"
    if sub == "config" and args and args[0] in CONFIG_READ_FLAGS and not CONFIG_WRITE_FLAGS.intersection(args):
        return True, "git config (read)"
    if sub == "branch" and args[:1] == ["-d"]:
        return _check_branch_delete(args, index, today)
    if sub == "switch":
        return _check_switch(args, today)
    if sub in SYNC_FORMS:
        return _check_sync_form(sub, args, index)
    return False, f"'git {_named(sub, '<command>')}' is not on the read-only allowlist"


def _check_gh(tokens: list[str]) -> tuple[bool, str]:
    index = 0
    while index < len(tokens) and tokens[index].startswith("-"):
        if tokens[index] == "--version":
            return True, "gh --version"
        index += 2 if tokens[index].split("=", 1)[0] in GH_FLAGS_WITH_VALUE and "=" not in tokens[index] else 1
    if index >= len(tokens):
        return True, "bare gh"
    group = tokens[index].lower()
    action = tokens[index + 1].lower() if index + 1 < len(tokens) else ""
    if group == "auth" and action == "status":
        if any(SHOW_TOKEN_PATTERN.fullmatch(arg) for arg in tokens[index + 2 :]):
            return False, "'gh auth status --show-token' prints the GitHub token"
        return True, "gh auth status"
    if action in GH_READ_ONLY.get(group, set()):
        return True, f"gh {group} {action}"
    named = f"gh {_named(group, '<command>')} {_named(action, '<action>') if action else ''}".strip()
    return False, f"'{named}' is not on the read-only allowlist"


def decide(command: str, today: date | None = None, cwd: str | None = None) -> tuple[bool, str]:
    """Return (allowed, reason). Any git/gh use outside the read-only allowlist is blocked.

    `cwd` is the working directory the harness reports. Only a fetch or pull needs it: it must be on main.
    """
    if PRIVATE_FOLDER in command.lower():
        return False, f"the private folder {PRIVATE_FOLDER}/ is off limits (AGENTS.md section 3)"
    if SECRET_FILE.search(command):
        return False, SECRET_REASON
    reason = _source_guard().check_command(command, cwd)
    if reason:
        return False, reason
    today = today or date.today()
    for match in TOOL_PATTERN.finditer(command):
        tool = match.group(1).lower()
        if tool in ("git", "git.exe") and command[match.end() : match.end() + 1] == "=":
            continue  # `git=value` names a variable in bash and PowerShell; it never runs git
        if tool in ("git", "git.exe") and _has_named_file_redirection(command[match.end() :]):
            return False, "git output redirection to a named file is blocked"
        if tool in ("git", "git.exe") and FILE_WRITER_PIPE.search(command[match.end() :]):
            return False, "git output piped to a file writer is blocked"
        if tool in ("git", "git.exe") and GIT_ENV_ASSIGNMENT.search(command[: match.start()]):
            return False, "a GIT_ environment variable set before git can start another program"
        # A comma is not exempt: in PowerShell, `git ,commit` can still pass `commit` to git as an argument.
        tokens = _tokens(command[match.end() :])
        if tool.startswith("git-"):
            return False, "a dashed git command (git-...) is not on the read-only allowlist"
        allowed, reason = _check_gh(tokens) if tool.startswith("gh") else _check_git(tokens, today)
        if not allowed:
            return False, reason
        # Matched on the verdict, not on the first token, because `git -C <repo> switch` is an accepted form.
        if reason.startswith("git switch") and _chained_after(command[match.end() :]):
            return False, "'git switch' must end the command, with nothing chained after it"
        if not tool.startswith("gh") and tokens and tokens[0].lower() in SYNC_FORMS:
            allowed, reason = _check_sync_context(command, match, tokens[0].lower(), cwd)
            if not allowed:
                return False, reason
        if not tool.startswith("gh") and tokens[:1] and tokens[0].lower() == "branch" and tokens[1:2] == ["-d"]:
            allowed, reason = _check_delete_context(command, match, cwd, today)
            if not allowed:
                return False, reason
    return True, "no git write found"


def _head_text(repo: Path) -> str:
    """HEAD of a repository folder, following the `.git` file of a worktree or submodule. Raises on any problem."""
    git_dir = repo / ".git"
    if git_dir.is_file():
        pointer = git_dir.read_text(encoding="utf-8").strip()
        if not pointer.startswith("gitdir:"):
            raise ValueError("unreadable .git file")
        git_dir = (repo / pointer.removeprefix("gitdir:").strip()).resolve()
    return (git_dir / "HEAD").read_text(encoding="utf-8").strip()


def _find_repo(path: Path) -> Path | None:
    """The nearest folder at or above `path` that holds a `.git` entry (a folder, or a file in a worktree)."""
    return next((folder for folder in (path, *path.parents) if (folder / ".git").exists()), None)


def check_sync_target(cwd: str | None, sub: str = "pull") -> tuple[bool, str]:
    """Allow a fetch in any repository, and a pull only when the repository around `cwd` is on main.

    A fetch only updates the remote-tracking branches, so a repository parked on an older work branch can still judge
    that branch against `origin/main`. A pull moves the checked-out branch, so it needs `main`.
    The nearest `.git` above the folder decides, as for an edit. Unlike an edit, a folder outside every repository
    blocks, and so does a missing `cwd`. For a pull, a detached HEAD and an unreadable branch block too: there is
    nothing to check against.
    """
    if not isinstance(cwd, str) or not cwd.strip():
        return False, "the hook was given no working directory to check, so fetch and pull stay blocked"
    repo = _find_repo(Path(cwd).resolve())
    if repo is None:
        return False, "the working directory is not inside a git repository, so fetch and pull stay blocked"
    if sub == "fetch":
        return True, f"{repo.name} is a repository"
    try:
        head = _head_text(repo)
    except (OSError, ValueError):
        return False, f"cannot read the branch of {repo.name}"
    if not head.startswith(HEAD_REF_PREFIX):
        return False, f"{repo.name} is on a detached HEAD, not {SYNC_BRANCH}"
    current = head.removeprefix(HEAD_REF_PREFIX)
    if current != SYNC_BRANCH:
        return False, f"{repo.name} is on '{current}'; a pull is allowed only on {SYNC_BRANCH}"
    return True, f"{repo.name} is on {SYNC_BRANCH}"


def _leading_folder(before: str) -> tuple[bool, str | None]:
    """(ok, folder) for the text before git: nothing (or `&`), or one `Set-Location <absolute folder>;` prefix.

    `&` alone is PowerShell's call operator (`& git fetch`). Anything else before git, such as `cd x &&` or a relative
    path, could move the command to another repository after the branch was checked. The folder must exist: if
    Set-Location failed, git would run in the old folder, not the one that was checked.
    """
    if before.endswith("&") and not before.endswith("&&"):
        before = before[:-1].rstrip()
    if not before:
        return True, None
    found = LEADING_CHECKS.fullmatch(before)
    if found is None:
        return False, None
    given = [part for part in found.group("double", "single", "bare") if part]
    if not given:
        return True, None  # only read-only checks came first: the harness cwd still decides
    folder = Path(given[0].strip())
    if not folder.is_absolute() or not folder.is_dir():
        return False, None
    return True, str(folder)


def _whole_command_folder(command: str, match: re.Match[str], text: re.Pattern[str]) -> tuple[bool, str | None]:
    """(True, folder) when git is the whole command: only `_leading_folder` text before it, `text` characters after."""
    ok, folder = _leading_folder(command[: match.start()].strip())
    return ok and text.fullmatch(command[match.end() :].strip()) is not None, folder


def _check_sync_context(command: str, match: re.Match[str], sub: str, cwd: str | None) -> tuple[bool, str]:
    """A fetch or pull must be the whole command; a pull must also run in a repository that is on main."""
    whole, folder = _whole_command_folder(command, match, SYNC_TEXT_PATTERN)
    if not whole:
        return False, f"'git {sub}' must be the only command, with nothing chained, quoted or redirected"
    return check_sync_target(folder or cwd, sub)


def check_delete_target(cwd: str | None, today: date | None = None) -> tuple[bool, str]:
    """Allow deleting an older work branch only while the repository around `cwd` is on today's work branch.

    That is the moment right after `git switch -c <today> <older>`. A missing `cwd`, a folder outside every repository,
    a detached HEAD and an unreadable branch all block: there is nothing to check against.
    """
    branch = work_branch(today)
    if not isinstance(cwd, str) or not cwd.strip():
        return False, "the hook was given no working directory to check, so the branch delete stays blocked"
    repo = _find_repo(Path(cwd).resolve())
    if repo is None:
        return False, "the working directory is not inside a git repository, so the branch delete stays blocked"
    try:
        head = _head_text(repo)
    except (OSError, ValueError):
        return False, f"cannot read the branch of {repo.name}"
    if not head.startswith(HEAD_REF_PREFIX):
        return False, f"{repo.name} is on a detached HEAD, not {branch}"
    current = head.removeprefix(HEAD_REF_PREFIX)
    if current != branch:
        return False, f"{repo.name} is on '{current}'; an older work branch may be deleted only while on {branch}"
    return True, f"{repo.name} is on {branch}"


def _check_delete_context(command: str, match: re.Match[str], cwd: str | None, today: date) -> tuple[bool, str]:
    """A branch delete must be the whole command, and must run in a repository that is on today's work branch."""
    whole, folder = _whole_command_folder(command, match, DELETE_TEXT_PATTERN)
    if not whole:
        return False, "'git branch -d' must be the only command, with nothing chained, quoted or redirected"
    return check_delete_target(folder or cwd, today)


def check_edit_target(file_path: str, today: date | None = None) -> tuple[bool, str]:
    """Allow an edit only in a repository that is on today's work branch.

    The nearest `.git` above the file decides, so one session can edit several repositories. A file outside every
    repository, such as a scratch folder, is not governed here. A detached HEAD or unreadable branch blocks.
    """
    branch = work_branch(today)
    target = Path(file_path).resolve()
    repo = _find_repo(target)
    if repo is None:
        return True, "not inside a git repository"
    try:
        head = _head_text(repo)
    except (OSError, ValueError):
        return False, f"cannot read the branch of {repo.name}"
    if not head.startswith(HEAD_REF_PREFIX):
        return False, f"{repo.name} is on a detached HEAD, not {branch}"
    current = head.removeprefix(HEAD_REF_PREFIX)
    if current != branch:
        return False, f"{repo.name} is on '{current}', not today's work branch {branch}"
    return True, f"{repo.name} is on {branch}"


def _payload_cwd(payload: dict) -> str | None:
    """The working directory the harness reports: Claude Code and Copilot both send `cwd`. Anything else is unknown."""
    cwd = payload.get("cwd")
    return cwd if isinstance(cwd, str) and cwd.strip() else None


def _tool_name(payload: dict) -> str:
    """The tool's name as lower-case letters only, so Copilot's apply_patch and a camel-case name compare equal."""
    return re.sub(r"[^a-z]", "", str(payload.get("tool_name") or payload.get("toolName") or "").lower())


def _edit_paths(args: object) -> list[str]:
    """File paths an edit call names: a path argument, or the headers of an apply-patch text (raw or inside JSON)."""
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return PATCH_HEADER.findall(args)
    if isinstance(args, str):
        return PATCH_HEADER.findall(args)
    if not isinstance(args, dict):
        raise ValueError("edit arguments must be an object or patch text")
    return _named_paths(args) or [path for text in _strings(args) for path in PATCH_HEADER.findall(text)]


def _named_paths(value: object) -> list[str]:
    """Every path argument at any depth: a multi-file edit names one file in each of its replacements."""
    if isinstance(value, list):
        return [path for item in value for path in _named_paths(item)]
    if not isinstance(value, dict):
        return []
    named = [value[key] for key in EDIT_PATH_KEYS if isinstance(value.get(key), str) and value[key].strip()]
    return named + [path for item in value.values() for path in _named_paths(item)]


def _names_secret_file(paths: list[str]) -> bool:
    """True when any path is a real environment file or in the private folder. Prints the block message."""
    if not any(PRIVATE_FOLDER in path.lower() or SECRET_FILE.match(re.split(r"[\\/]", path)[-1]) for path in paths):
        return False
    print(STOP_MESSAGE.format(reason=SECRET_REASON), file=sys.stderr)
    return True


def _touches_source(tool: str, paths: list[str], cwd: str | None) -> bool:
    """True when a file tool would change an original in `source-material/`. Prints the block message."""
    reason = _source_guard().check_tool(tool, paths, cwd)
    if reason:
        print(STOP_MESSAGE.format(reason=reason), file=sys.stderr)
    return bool(reason)


def _edit_verdict(args: object, cwd: str | None = None, tool: str = "edit") -> int:
    """Exit code for an edit tool call: 0 on today's work branch for every file it names, 2 otherwise or with no file."""
    paths = _edit_paths(args)
    if not paths:
        raise ValueError("an edit names no file path")
    if _names_secret_file(paths) or _touches_source(tool, paths, cwd):
        return 2
    for path in paths:
        allowed, reason = check_edit_target(str(Path(cwd, path)) if cwd else path)
        if not allowed:
            print(EDIT_STOP_MESSAGE.format(reason=reason, branch=work_branch()), file=sys.stderr)
            return 2
    return 0


def main(stdin_text: str) -> int:
    """Hook entry point: 0 allows, 2 blocks. Every error path blocks."""
    try:
        payload = json.loads(stdin_text)
        if not isinstance(payload, dict):
            raise ValueError("hook input must be an object")
        keys = [key for key in ("tool_input", "toolArgs") if key in payload]
        if len(keys) != 1:
            raise ValueError("missing or ambiguous tool arguments")
        args = payload[keys[0]]
        if _tool_name(payload) in EDIT_TOOL_NAMES:
            return _edit_verdict(args, _payload_cwd(payload), _tool_name(payload))
        if isinstance(args, str):
            args = json.loads(args)
        if not isinstance(args, dict):
            raise ValueError("tool arguments must be an object")
        command = args["command"]
        if not isinstance(command, str) or not command.strip():
            raise ValueError("missing or empty command")
        allowed, reason = decide(command, cwd=_payload_cwd(payload))
    except Exception as error:  # noqa: BLE001 - fail closed on anything unexpected
        print(STOP_MESSAGE.format(reason=f"hook could not read the command ({type(error).__name__})"), file=sys.stderr)
        return 2
    if allowed:
        return 0
    print(STOP_MESSAGE.format(reason=reason), file=sys.stderr)
    return 2


# Tools that run commands, recognised by name: a shell tool, or a "run" tool for a terminal, task, command or shell
# (runInTerminal, createAndRunTask). Read-only terminal tools (getTerminalOutput, terminalLastCommand) do not match.
SHELL_TOOL_NAMES = frozenset({"bash", "powershell", "shell"})
RUN_TARGETS = ("terminal", "task", "command", "shell")


def _runs_commands(tool: str) -> bool:
    name = re.sub(r"[^a-z]", "", tool.lower())
    return name in SHELL_TOOL_NAMES or ("run" in name and any(target in name for target in RUN_TARGETS))


def _strings(value: object) -> list[str]:
    """Every string inside a JSON value, in order; a command may sit under any key or be split into arguments."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _strings(item)]
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    return []


def main_any_tool(stdin_text: str) -> int:
    """Hook entry for harnesses that call one hook for every tool (VS Code Local ignores matchers).

    No tool may name a real `.env` file as its path, so Copilot's read tools are covered too.
    An edit tool must name only files in repositories on today's work branch. A `command` string argument is checked
    like a shell command. A tool that runs commands has all its string arguments checked together; every other tool
    passes. Unreadable payloads are blocked.
    """
    try:
        payload = json.loads(stdin_text)
        if not isinstance(payload, dict):
            raise ValueError("hook input must be an object")
        keys = [key for key in ("tool_input", "toolArgs") if key in payload]
        if len(keys) != 1:
            raise ValueError("missing or ambiguous tool arguments")
        args = payload[keys[0]]
        tool = str(payload.get("tool_name") or payload.get("toolName") or "")
        if _tool_name(payload).removeprefix("copilot") in ANY_TOOL_EDIT_NAMES:
            return _edit_verdict(args, _payload_cwd(payload), _tool_name(payload))
        if isinstance(args, str):
            # Copilot CLI sends JSON-encoded arguments; a freeform tool, such as an apply-patch tool, sends its raw input
            # text instead (review 2026-10-07). Raw text is checked as a command only when the tool runs commands.
            try:
                decoded = json.loads(args)
            except ValueError:
                decoded = None
            if not isinstance(decoded, dict):
                if not _runs_commands(tool):
                    return 0
                allowed, reason = decide(args, cwd=_payload_cwd(payload))
                if allowed:
                    return 0
                print(STOP_MESSAGE.format(reason=reason), file=sys.stderr)
                return 2
            args = decoded
        if not isinstance(args, dict):
            raise ValueError("tool arguments must be an object")
        if _names_secret_file(_named_paths(args)):
            return 2
        # A delete, rename or move tool may name its files under any key, so all its one-line strings are checked.
        if re.search(r"delete|remove|rename|move", _tool_name(payload)):
            named = [text for text in _strings(args) if "\n" not in text]
        else:
            named = _named_paths(args)
        if _touches_source(tool, named, _payload_cwd(payload)):
            return 2
        command = args.get("command")
        if isinstance(command, str) and command.strip():
            allowed, reason = decide(command, cwd=_payload_cwd(payload))
        elif _runs_commands(tool):
            allowed, reason = decide(" ".join(_strings(args)), cwd=_payload_cwd(payload))
        else:
            return 0
    except Exception as error:  # noqa: BLE001 - fail closed on anything unexpected
        print(STOP_MESSAGE.format(reason=f"hook could not read the command ({type(error).__name__})"), file=sys.stderr)
        return 2
    if allowed:
        return 0
    print(STOP_MESSAGE.format(reason=reason), file=sys.stderr)
    return 2


def _shape(value: object) -> object:
    """A JSON value with its content removed: keys, list heads and path-like text stay; other text is only counted."""
    if isinstance(value, dict):
        return {str(key): _shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [*(_shape(item) for item in value[:3]), *([f"<{len(value) - 3} more>"] if len(value) > 3 else [])]
    if isinstance(value, str):
        first_line = value.splitlines()[0] if value else ""
        return first_line[:160] if PATH_LIKE.match(first_line) else f"<text, {len(value)} chars>"
    return value


def _capture(stdin_text: str) -> None:
    """While the marker file exists in the temp folder, append the shape of a hook payload to a log there.

    The log holds structure only (see `_shape`). It is how a real edit payload is learned before a guard is written for
    it. Every failure is swallowed: capturing must never change a verdict.
    """
    try:
        folder = Path(tempfile.gettempdir())
        if not (folder / CAPTURE_MARKER).is_file():
            return
        payload = json.loads(stdin_text)
        entry = {
            "tool": str(payload.get("toolName") or payload.get("tool_name") or ""),
            "keys": sorted(payload),
            "shape": _shape(payload),
        }
        with (folder / CAPTURE_LOG).open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
    except Exception:  # noqa: BLE001 - logging must never change a verdict
        return


def _entry(any_tool: bool = False) -> int:
    """Read stdin as UTF-8 bytes (the console codec may differ) and fail closed on anything unexpected."""
    try:
        text = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        if any_tool:
            _capture(text)
        return main_any_tool(text) if any_tool else main(text)
    except BaseException as error:  # noqa: BLE001 - exit 1 would be non-blocking, so never let anything escape
        print(STOP_MESSAGE.format(reason=f"hook crashed ({type(error).__name__})"), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(_entry(any_tool="--any-tool" in sys.argv[1:]))
