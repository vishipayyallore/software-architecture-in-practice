"""Tests for the hook's secret-file block: AI tools never read, print or write a real .env file (AGENTS.md section 3)."""

import json
from pathlib import Path

import pytest
from block_git_writes import decide, main, main_any_tool, work_branch

BLOCKED = [
    "cat .env",
    "Get-Content .env",
    "Get-Content .\\.env",
    "type C:\\repo\\.env",
    "cat ./projects/app/.env",
    'cat "notebooks/.env"',
    "cat .ENV",
    "cat .env.local",
    "cat .env.production",
    "cat .env*",
    "git show HEAD:.env",
    "cp .env.example .env",
    "cat .env.example .env",
    "cat .env.example.local",
    "echo OPENAI_API_KEY=x > .env",
]

ALLOWED = [
    "cat .env.example",
    "Get-Content .\\.env.example",
    "git diff .env.example",
    "echo $env:PATH",
    "cat src/environment.py",
    "node -e process.env",
    "cat .envrc.md",
]


@pytest.mark.parametrize("command", BLOCKED)
def test_secret_file_commands_are_blocked(command: str) -> None:
    allowed, reason = decide(command)
    assert not allowed
    assert ".env" in reason


@pytest.mark.parametrize("command", ALLOWED)
def test_template_and_lookalikes_are_allowed(command: str) -> None:
    assert decide(command)[0]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A folder on today's work branch, so only the file name decides."""
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git/HEAD").write_text(f"ref: refs/heads/{work_branch()}\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(("name", "code"), [(".env", 2), (".env.local", 2), (".env.example", 0), ("app.py", 0)])
def test_edit_tools(repo: Path, name: str, code: int) -> None:
    args = {"file_path": str(repo / name)}
    assert main(json.dumps({"tool_name": "Write", "tool_input": args})) == code
    assert main_any_tool(json.dumps({"toolName": "create_file", "toolArgs": json.dumps(args)})) == code


@pytest.mark.parametrize(("name", "code"), [(".env", 2), (".env.production", 2), (".env.example", 0), ("app.py", 0)])
def test_copilot_read_tool(repo: Path, name: str, code: int, capsys: pytest.CaptureFixture[str]) -> None:
    payload = {"tool_name": "read_file", "tool_input": {"filePath": str(repo / name)}}
    assert main_any_tool(json.dumps(payload)) == code
    assert ("secret" in capsys.readouterr().err) == (code == 2)


@pytest.mark.parametrize("name", [".ai-private/institution-terms.txt", ".AI-PRIVATE\\institution-terms.txt"])
@pytest.mark.parametrize("tool", ["read_file", "create_file"])
def test_the_private_denylist_is_off_limits(repo: Path, name: str, tool: str) -> None:
    assert main_any_tool(json.dumps({"tool_name": tool, "tool_input": {"filePath": f"{repo}/{name}"}})) == 2
    assert not decide(f"cat ~/{name}")[0]
