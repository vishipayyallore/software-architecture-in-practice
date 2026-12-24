"""A block reason never echoes arbitrary command text, and both hosts give the same verdict and the same hint.

Inputs are strings only; nothing here runs git. Credential-like text is split so this file never holds a real pattern.
"""

import json

import pytest
from block_git_writes import decide, main, main_any_tool

# A scan that holds a token-shaped regex: the "gh" inside it reads as a gh command, so the guard blocks it.
SECRET_SHAPE = "pous" + "r]_" + "ZZSECRETSHAPE"
DATA_COMMAND = "python -I -B -c \"import re; re.compile(r'gh[" + SECRET_SHAPE + "')\""
UNKNOWN_OPTION = "git --secret-shape-" + "ZZSECRETSHAPE9 status"
DASHED_TOOL = "git-" + "ZZSECRETSHAPE9 --help"
SUPPORTED = "& 'C:\\scratch\\.venv\\Scripts\\python.exe' -I -B 'C:\\scratch\\scan_report.py' 'report.docx'"


def _claude(command: str) -> str:
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "C:\\repo"})


def _copilot(command: str) -> str:
    return json.dumps({"toolName": "powershell", "toolArgs": json.dumps({"command": command}), "cwd": "C:\\hub"})


@pytest.mark.parametrize("command", [DATA_COMMAND, UNKNOWN_OPTION, DASHED_TOOL])
def test_reason_does_not_echo_command_text(command):
    allowed, reason = decide(command)
    assert allowed is False
    assert "zzsecretshape" not in reason.lower()
    assert "pousr" not in reason


@pytest.mark.parametrize("command", [DATA_COMMAND, UNKNOWN_OPTION, DASHED_TOOL])
@pytest.mark.parametrize(("host", "make", "entry"), [("claude", _claude, main), ("copilot", _copilot, main_any_tool)])
def test_both_hosts_block_with_the_same_redacted_pointer(command, host, make, entry, capsys):
    assert entry(make(command)) == 2
    message = capsys.readouterr().err
    assert "zzsecretshape" not in message.lower()
    assert "pousr" not in message
    assert "docs/ai/governance.md" in message, host


@pytest.mark.parametrize("command", ["git commit -m x", "git push", "gh pr merge 1", "git switch main"])
@pytest.mark.parametrize(("make", "entry"), [(_claude, main), (_copilot, main_any_tool)])
def test_prohibited_operations_still_blocked_on_both_hosts(command, make, entry):
    assert entry(make(command)) == 2


@pytest.mark.parametrize(("make", "entry"), [(_claude, main), (_copilot, main_any_tool)])
def test_script_file_workflow_is_allowed_on_both_hosts(make, entry):
    assert entry(make(SUPPORTED)) == 0
