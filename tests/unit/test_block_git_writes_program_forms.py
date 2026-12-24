"""G5 (15 October 2026 review, closed 25 October 2026): read-only git forms that can start another program.

`--ext-diff` runs the configured external diff program, `--textconv` runs a filter program, and `GIT_EXTERNAL_DIFF`,
`GIT_PAGER` and the other GIT_ variables name a program or change what git runs. Each needs deliberate setup, but the
guard already blocks `-c` and `git grep --textconv` for the same reason, so these close the other routes.
"""

import pytest
from block_git_writes import decide

BLOCKED = [
    "git diff --ext-diff",
    "git diff --ext-diff HEAD~1",
    "git diff HEAD --ext-diff -- file.py",
    "git log -p --ext-diff",
    "git show --ext-diff HEAD",
    "git show --textconv HEAD:f",
    "git log --textconv -p",
    "git diff --textconv",
    "git blame --textconv README.md",
    "GIT_EXTERNAL_DIFF=./x.sh git diff",
    "GIT_PAGER='sh x' git -p log",
    "GIT_PAGER=cat git log",
    "GIT_SSH_COMMAND=calc git status",
    "GIT_CONFIG_PARAMETERS='core.pager=x' git log",
    '$env:GIT_PAGER="x"; git -p log',
    "$env:GIT_EXTERNAL_DIFF = './x.ps1'; git diff",
    "env GIT_PAGER=x git log",
    "git.exe diff --ext-diff",
    "& git show --textconv HEAD:f",
    # git accepts an unambiguous abbreviation of a long option, so the short forms are blocked too
    "git diff --ext",
    "git diff --ext-di",
    "git show --textc HEAD:f",
    "git log -p --textconv",
]

ALLOWED = [
    "git diff",
    "git diff --stat",
    "git diff --no-ext-diff",
    "git diff --no-textconv HEAD~1",
    "git diff --text",
    "git log --exit-code",
    "git log --oneline -5",
    "git log -p -3",
    "git show HEAD",
    "git show --stat HEAD",
    "git blame README.md",
    "git status",
    "git ls-files",
    "echo hello",
    "uv run pytest -q",
]


@pytest.mark.parametrize("command", BLOCKED)
def test_program_starting_forms_are_blocked(command):
    allowed, reason = decide(command)
    assert allowed is False, command
    assert reason


@pytest.mark.parametrize("command", ALLOWED)
def test_ordinary_read_only_forms_still_pass(command):
    assert decide(command)[0] is True, command


def test_a_git_word_in_a_variable_name_is_not_a_command():
    # `git=value` already names a variable in bash and PowerShell; a GIT_ name only matters before a git command.
    assert decide("echo GIT_PAGER is a name")[0] is True
    assert decide("ls ./GIT_notes")[0] is True


def test_the_reason_names_the_cause():
    assert "ext-diff" in decide("git diff --ext-diff")[1]
    assert "textconv" in decide("git show --textconv HEAD:f")[1]
    assert "GIT_" in decide("GIT_PAGER=cat git log")[1]
