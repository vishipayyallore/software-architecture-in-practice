import subprocess
import sys

import pytest
from governance_lib import hook_command, hook_powershell_command, hook_shell_command


def test_hook_command_rejects_other_script():
    with pytest.raises(ValueError):
        hook_command("name_scan.py")


def test_launcher_points_at_tools_py_and_keeps_the_exit_code():
    assert "'tools', 'py', 'block_git_writes.py'" in hook_shell_command("block_git_writes.py")
    assert hook_shell_command("block_git_writes.py").endswith("; exit $LASTEXITCODE")
    assert "$null -eq $LASTEXITCODE" in hook_powershell_command("block_git_writes.py")


def test_launcher_blocks_when_script_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    command = hook_command("block_git_writes.py")
    code = command[command.index('"') + 1 : command.rindex('"')]
    result = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, input="{}", text=True, capture_output=True)
    assert result.returncode == 2
