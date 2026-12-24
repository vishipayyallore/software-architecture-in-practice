"""`source-material/` is read-only for AI tools; only a new Markdown conversion may be added there."""

import hashlib
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "tools/py"
GUARD = FOLDER / "block_git_writes.py"
sys.path.insert(0, str(FOLDER))

from source_material_guard import check_command, check_tool  # noqa: E402

# The same value in all four practice repositories. Update it only when the shared file changes in all of them.
SHARED_SHA256 = "48d35e2763f92feb914cb4040fb6ab3731c0568e5e4049a8a3d5b900d9a2dd96"
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()

BLOCKED = [
    "rm source-material/book.pdf",
    "rm -rf ./source-material",
    "sudo rm source-material/book.pdf",
    "/bin/rm source-material/book.pdf",
    "del source-material\\book.pdf",
    "Remove-Item -Recurse -Force .\\source-material\\book.pdf",
    'Remove-Item "C:\\repo\\source-material\\book.pdf"',
    "mv source-material/book.pdf elsewhere/",
    "mv other.pdf source-material/",
    "Rename-Item source-material\\book.pdf renamed.pdf",
    "sed -i s/a/b/ source-material/book.md",
    "echo x > source-material/book.pdf",
    "echo x > source-material/book.md",
    "echo x >> source-material/book.md",
    "echo x >source-material/book.md 2>&1",
    "Set-Content source-material\\book.md 'x'",
    "Set-Content -Path source-material/book.md -Value x",
    "'x' | Out-File -FilePath source-material/book.md",
    "echo x | tee source-material/book.md",
    "cp new.pdf source-material/new.pdf",
    "cp new.md source-material/book.md",
    "Copy-Item new.md -Destination source-material/book.md",
    "cd source-material && rm book.pdf",
    "Set-Location source-material; Remove-Item book.pdf",
    "cd source-material; echo x > book.md",
    "Get-ChildItem source-material | Remove-Item",
    "Get-ChildItem source-material | ForEach-Object { Remove-Item $_ }",
    "find source-material -name '*.pdf' -delete",
    "find source-material -type f | xargs rm -f",
    'for f in source-material/*; do rm "$f"; done',
    "$p = 'source-material/book.pdf'; Remove-Item $p",
    'bash -c "rm source-material/book.pdf"',
    'powershell -NoProfile -Command "Remove-Item source-material\\book.pdf"',
    "cmd /c del source-material\\book.pdf",
    "echo $(rm source-material/book.pdf)",
    "rm -rf source-mat*",
    "rm SOURCE-MATERIAL/book.pdf",
    "python -c \"open('source-material/book.md', 'w').write('x')\"",
    "python -c \"import os; os.remove('source-material/book.pdf')\"",
    "[IO.File]::Delete('source-material/book.pdf')",
    "markitdown source-material/book.pdf -o source-material/book.md",
    "git rm source-material/book.pdf",
]
ALLOWED = [
    "ls source-material",
    "Get-ChildItem source-material -Recurse",
    "cat source-material/book.md",
    "grep -n attention source-material/book.md 2>/dev/null",
    "cat source-material/book.md | head -20",
    "cd source-material && ls",
    "python -c \"print(open('source-material/book.md').read())\"",
    "markitdown source-material/book.pdf > source-material/new.md",
    "markitdown source-material/book.pdf -o source-material/new.md",
    "cd source-material && markitdown book.pdf > new.md",
    "Set-Content source-material/new.md '# converted'",
    "cat source-material/book.md > notes.txt",
    "rm tmp/other.txt",
    'echo "never rename or move files in source-material/"',
    "rm docs/source-materials.md",
    "sed -i s/a/b/ .claude/skills/source-material/SKILL.md",
    "Set-Content .claude\\skills\\source-material\\SKILL.md x",
    "uv run python -m pytest -q",
]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    folder = tmp_path / "source-material"
    folder.mkdir()
    (folder / "book.pdf").write_bytes(b"%PDF-1.4")
    (folder / "book.md").write_text("original", encoding="utf-8")
    today = date.today()
    (tmp_path / ".git").mkdir()
    head = f"ref: refs/heads/swamy/{today.day:02d}{MONTHS[today.month - 1]}-work\n"
    (tmp_path / ".git" / "HEAD").write_text(head, encoding="utf-8")
    return tmp_path


def run_guard(payload: dict, *options: str) -> int:
    result = subprocess.run(
        [sys.executable, str(GUARD), *options], input=json.dumps(payload), text=True, capture_output=True, check=False
    )
    return result.returncode


@pytest.mark.parametrize("command", BLOCKED)
def test_writes_to_originals_are_blocked(repo: Path, command: str) -> None:
    assert check_command(command, str(repo))


@pytest.mark.parametrize("command", ALLOWED)
def test_reading_and_new_conversions_are_allowed(repo: Path, command: str) -> None:
    assert check_command(command, str(repo)) is None


def test_a_session_started_inside_the_folder_is_covered(repo: Path) -> None:
    inside = str(repo / "source-material")
    assert check_command("rm book.pdf", inside)
    assert check_command("ls", inside) is None
    assert check_command("rm ../other.txt", inside)  # ambiguous, so it blocks


@pytest.mark.parametrize(
    ("tool", "name", "blocked"),
    [
        ("Edit", "source-material/book.md", True),
        ("Write", "source-material/book.md", True),
        ("Write", "source-material/new.pdf", True),
        ("Write", "docs/../source-material/book.md", True),
        ("delete_file", "source-material/new.md", True),
        ("Write", "source-material/new.md", False),
        ("Read", "source-material/book.pdf", False),
        ("Write", "docs/note.md", False),
        ("Edit", ".claude/skills/source-material/SKILL.md", False),
        ("Edit", ".claude/skills/../../source-material/book.md", True),
    ],
)
def test_file_tools(repo: Path, tool: str, name: str, blocked: bool) -> None:
    assert bool(check_tool(tool, [name], str(repo))) is blocked
    assert bool(check_tool(tool, [str(repo / name)], str(repo))) is blocked


@pytest.mark.parametrize("options", [(), ("--any-tool",)])
@pytest.mark.parametrize(
    ("tool", "args", "code"),
    [
        ("Bash", {"command": "rm source-material/book.pdf"}, 2),
        ("Bash", {"command": "cat source-material/book.md"}, 0),
        ("Edit", {"file_path": "source-material/book.md"}, 2),
        ("Write", {"file_path": "source-material/new.md"}, 0),
    ],
)
def test_the_hook_enforces_it(repo: Path, options: tuple, tool: str, args: dict, code: int) -> None:
    claude = {"tool_name": tool, "tool_input": args, "cwd": str(repo)}
    copilot = {"toolName": tool.lower(), "toolArgs": json.dumps(args), "cwd": str(repo)}
    assert run_guard(copilot if options else claude, *options) == code


def test_copilot_patch_to_an_original_is_blocked(repo: Path) -> None:
    patch = "*** Begin Patch\n*** Update File: source-material/book.md\n@@\n-a\n+b\n*** End Patch"
    payload = {"toolName": "apply_patch", "toolArgs": json.dumps({"input": patch}), "cwd": str(repo)}
    assert run_guard(payload, *[(), ("--any-tool",)][-1]) == 2


def test_the_private_folder_is_ignored_and_the_skill_is_not() -> None:
    def ignored(path: str) -> bool:
        command = ["git", "check-ignore", "--quiet", "--no-index", path]
        return subprocess.run(command, cwd=ROOT, check=False).returncode == 0

    assert ignored("source-material/book.pdf")
    assert not ignored(".claude/skills/source-material/SKILL.md")


def test_shared_guard_is_unchanged() -> None:
    text = (FOLDER / "source_material_guard.py").read_text(encoding="utf-8")
    assert hashlib.sha256(text.encode()).hexdigest() == SHARED_SHA256, "change the shared guard in all four repositories"
