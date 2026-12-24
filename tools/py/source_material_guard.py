"""Keep `source-material/` read-only for AI tools. Standard library only.

This file is identical in Swamy's four practice repositories. Change it in all four together: the test
`test_shared_guard_is_unchanged` pins its hash, so a one-sided edit fails CI.

Policy: originals are never edited, overwritten, moved, renamed or deleted. The one write allowed inside the folder is a
NEW Markdown (.md) conversion. Reading is always allowed.

Limits: this reads the text of a command, it does not run it. It catches the usual shell verbs, redirections, wrappers,
pipes and loops, plus common inline-script writes. It cannot see what a script file does, so the written rule still
applies there. When a command is ambiguous it blocks.
"""

from __future__ import annotations

import re
from pathlib import Path

FOLDER = "source-material"
REASON = (
    f"{FOLDER}/ is read-only: originals are never edited, overwritten, moved, renamed or deleted. "
    "Only a NEW .md conversion may be added there. Stop and ask Swamy."
)
# The folder as a path part, but not the skill of the same name (`.claude/skills/source-material/`).
# A wildcard spelling such as `source-mat*` can expand to it, so it counts too.
MENTION = re.compile(r"(?<![\w.-])(?<!skills/)(?<!skills\\)source-(?:material(?![\w-])|[a-z]*[*?\[])", re.IGNORECASE)
DESTRUCTIVE = frozenset(
    "rm rmdir rd del erase ri unlink shred mv move mi ren rename rni truncate remove-item move-item rename-item "
    "clear-content clc rsync robocopy".split()
)
COPIERS = frozenset("cp copy copy-item cpi install ln".split())
WRITERS = frozenset("set-content sc add-content ac out-file tee tee-object touch new-item ni export-csv dd".split())
ENTER = frozenset("cd chdir sl pushd set-location push-location".split())
WRAPPERS = frozenset("sudo call command env nohup time exec xargs do then else builtin start-process".split())
SHELLS = frozenset("bash sh zsh pwsh powershell cmd".split())
INTERPRETERS = re.compile(r"^(?:python[\d.]*|py|node|ruby|perl|uv|uvx|npx|deno)$")
DESTINATION_FLAGS = frozenset({"-destination", "-dest", "-t", "--target-directory"})
OUTPUT_FLAGS = frozenset({"-o", "--output", "-outfile", "--out"})
PATH_FLAGS = frozenset({"-path", "-filepath", "-literalpath"})
IN_PLACE = re.compile(r"\s(?:-[a-zA-Z]*i\b|-i\S*|--in-place)")
FIND_WRITES = re.compile(r"\s-(?:delete|exec(?:dir)?|ok(?:dir)?|fprint\w*|fls)\b")
SCRIPT_WRITES = re.compile(
    r"write|unlink|remove|rename|replace\(|rmtree|\bmove|copy|truncate|delete|create|\.touch|open\([^)]*,\s*(?:mode=)?.[wax]",
    re.IGNORECASE,
)
DOTNET_WRITES = re.compile(r"\]::(?:delete|move|write|append|copy|replace|create|open)", re.IGNORECASE)
GIT_WRITES = frozenset("rm mv clean checkout restore".split())
READ_ONLY_TOOL = re.compile(r"read|view|get|list|search|grep|glob|find|fetch")
MUTATING_TOOL = re.compile(r"edit|write|create|replace|insert|patch|delete|remove|rename|move|copy")
FD_COPY = re.compile(r"\d?>&(?:\d|-)")
REDIRECT = re.compile(r"""(?:\d|\*|&)?>>?\|?\s*("[^"]*"|'[^']*'|[^\s;&|<>()]+)""")
TOKEN = re.compile(r""""[^"]*"|'[^']*'|[^\s"']+""")


def _clean(token: str) -> str:
    return token.strip("\"'`,()[]{}")


def names_source(text: str) -> bool:
    return MENTION.search(re.sub(r"[\"'`^]", "", text)) is not None


def _inside(path: str | Path) -> bool:
    parts = [part.lower() for part in Path(str(path).replace("\\", "/")).parts]
    return any(part == FOLDER and parts[max(index - 1, 0)] != "skills" for index, part in enumerate(parts))


def _new_markdown(target: str, cwd: str | None, entered: bool) -> bool:
    """True only for a plain .md path that does not exist yet."""
    if not target.lower().endswith(".md") or re.search(r"[*?$\[]", target):
        return False
    path = Path(target.replace("\\", "/"))
    if not path.is_absolute():
        base = Path(cwd) if cwd else Path.cwd()
        if entered and not _inside(base):
            base = base / FOLDER
        path = base / path
    try:
        return not path.exists()
    except OSError:
        return False


def check_path(path: str, cwd: str | None = None) -> str | None:
    """The reason to block an edit tool writing `path`, or None."""
    raw = _clean(path.strip()).removeprefix("file://")
    target = Path(raw.replace("\\", "/"))
    full = target if target.is_absolute() else Path(cwd or Path.cwd()) / target
    try:
        resolved = full.resolve()
    except (OSError, RuntimeError):
        return REASON
    if not (_inside(raw) or _inside(full) or _inside(resolved)):
        return None
    return None if raw.lower().endswith(".md") and not resolved.exists() else REASON


def check_tool(tool: str, paths: list[str], cwd: str | None = None) -> str | None:
    """The reason to block a file tool, or None. Deleting, renaming and moving never qualify as a new conversion."""
    name = re.sub(r"[^a-z]", "", tool.lower())
    if not MUTATING_TOOL.search(name) or (READ_ONLY_TOOL.match(name) and not re.search(r"edit|write|replace", name)):
        return None
    for path in paths:
        if re.search(r"delete|remove|rename|move", name) and (_inside(path) or names_source(path) or _inside(cwd or "")):
            return REASON
        reason = check_path(path, cwd)
        if reason:
            return reason
    return None


def _segments(command: str) -> list[tuple[str, str]]:
    """(separator before, text) for each simple command. Quotes are ignored, so a quoted separator only adds segments."""
    text = re.sub(r"[`\\][ \t]*\r?\n", " ", FD_COPY.sub(" ", command)).replace("&>", ">").replace(">|", ">")
    parts = re.split(r"(&&|\|\||[;|\n(){}&]|`)", text)
    pairs = [("", parts[0]), *zip(parts[1::2], parts[2::2], strict=True)]
    return [(separator, part.strip()) for separator, part in pairs if part.strip()]


def _head(segment: str) -> tuple[str, list[str]]:
    """The command name without its folder or .exe, and its arguments, with wrappers and VAR=value prefixes dropped."""
    tokens = [word for token in TOKEN.findall(segment) if (word := _clean(token))]
    wrapped = False
    while tokens:
        name = re.split(r"[\\/]", tokens[0])[-1].lower().removesuffix(".exe")
        if name in WRAPPERS or re.fullmatch(r"\w+=.*", tokens[0]):
            wrapped, tokens = True, tokens[1:]
        elif wrapped and tokens[0].startswith("-"):
            tokens = tokens[1:]
        elif name in SHELLS and len(tokens) > 1:
            rest = next((i for i, t in enumerate(tokens) if t.lower() in ("-c", "-lc", "-command", "/c", "/k")), None)
            if rest is None:
                return name, tokens[1:]
            tokens = " ".join(tokens[rest + 1 :]).split()
        else:
            return name, tokens[1:]
    return "", []


def simple_commands(command: str) -> list[tuple[str, list[str]]]:
    """(name, arguments) of every simple command in the text, for guards with their own command rules."""
    return [_head(segment) for _, segment in _segments(command)]


def _flag_value(args: list[str], flags: frozenset[str]) -> str | None:
    for index, arg in enumerate(args):
        name, _, value = arg.partition("=")
        if name.lower() in flags:
            return value or (args[index + 1] if index + 1 < len(args) else "")
    return None


def _write_targets(name: str, args: list[str]) -> list[str]:
    plain = [arg for arg in args if not arg.startswith("-")]
    if name in COPIERS:
        chosen = _flag_value(args, DESTINATION_FLAGS)
        return [chosen] if chosen is not None else plain[-1:]
    if name in WRITERS:
        if name == "dd":
            return [arg[3:] for arg in args if arg.startswith("of=")]
        chosen = _flag_value(args, PATH_FLAGS)
        if chosen is not None:
            return [chosen]
        return plain if name in ("tee", "touch") else plain[:1]
    chosen = _flag_value(args, OUTPUT_FLAGS)
    return [chosen] if chosen else []


def check_command(command: str, cwd: str | None = None) -> str | None:
    """The reason to block a shell command, or None."""
    entered = _inside(cwd or "")
    if not entered and not names_source(command):
        return None
    if DOTNET_WRITES.search(command):
        return REASON
    piped = tainted = False
    # An inline script is judged whole: its brackets and semicolons are not shell separators.
    first = _head(command)[0]
    if INTERPRETERS.match(first) and re.search(r"\s(?:-c|-e|--eval)\s", command) and SCRIPT_WRITES.search(command):
        return REASON
    for separator, segment in _segments(command):
        mentions = names_source(segment)
        name, args = _head(segment)
        if separator not in ("|", "(", "{"):
            piped = False
        touches = mentions or entered or piped or (tainted and "$" in segment)
        if touches:
            if name in DESTRUCTIVE:
                return REASON
            if name in ("sed", "perl", "ruby") and IN_PLACE.search(segment):
                return REASON
            if name == "find" and FIND_WRITES.search(segment):
                return REASON
            if name == "git" and any(arg.lower() in GIT_WRITES for arg in args[:4]):
                return REASON
            if INTERPRETERS.match(name) and re.search(r"\s(?:-c|-e|--eval)\s", segment) and SCRIPT_WRITES.search(command):
                return REASON
        targets = [_clean(target) for target in REDIRECT.findall(segment)]
        targets += _write_targets(name, [arg for arg in args if ">" not in arg])
        for target in targets:
            if target.lower() in ("/dev/null", "$null", "nul"):
                continue
            absolute = re.match(r"[\\/~]|[A-Za-z]:", target) is not None
            escapes = target.replace("\\", "/").startswith("../")
            into = names_source(target) or (entered and not absolute and not escapes) or (tainted and "$" in target)
            if into and not _new_markdown(target, cwd, entered):
                return REASON
        if name in ENTER:
            entered = mentions or (entered and bool(args) and not re.match(r"\.\.|[\\/~]|[A-Za-z]:", args[0]))
        if mentions and (name in ("for", "foreach") or re.match(r"\$?\w+\s*=", segment)):
            tainted = True
        piped = piped or mentions or entered
    return None
