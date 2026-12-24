"""Tests for the PreToolUse hook that blocks AI git writes (spec 4.1)."""

import json

import pytest
from block_git_writes import decide, main

ALLOWED = [
    "git status",
    "git diff --stat",
    "git log --oneline -5",
    "git show HEAD",
    "git blame README.md",
    "git ls-files",
    "git rev-parse HEAD",
    "git branch",
    "git branch -a",
    "git remote -v",
    "git config --get user.name",
    "git --version",
    "gh pr view 3",
    "gh pr list",
    # AGENTS.md section 1 allows gh view/list commands: CI results must be readable (review 2026-10-05, F11)
    "gh run list",
    "gh run list --limit 5",
    "gh run view 123 --log",
    "gh -R owner/repo run view 123",
    "gh workflow list",
    "gh workflow view ci-governance.yml",
    "uv run pytest -q",
    "echo hello",
    "ls -la",
]

BLOCKED = [
    "git commit -m x",
    "git add .",
    "git push",
    "git stash",
    "git reset --hard",
    "git rebase main",
    "git merge x",
    "git cherry-pick a",
    "git revert a",
    "git tag v1",
    "git clean -fd",
    "git restore f",
    "git checkout -b x",
    "git switch x",
    "git branch -d x",
    "git remote add o u",
    "git config user.name x",
    "git pull",
    # Review Focus 1: wrapped or disguised forms
    "cd x && git commit -m y",
    "git -C . commit -m x",
    "git -c a=b push",
    "GIT_DIR=. git add .",
    "git.exe commit -m x",
    "& git commit -m x",
    "git --no-pager commit -m x",
    "git config alias.x commit",
    "git x",
    "echo a; git push",
    "ls | git add -",
    "GIT COMMIT -m x",
    "gh pr create",
    "gh pr merge 1",
    "gh release create v1",
    "gh api -X POST /x",
    # The gh run and gh workflow write and side-effect subcommands stay blocked
    "gh run rerun 123",
    "gh run cancel 123",
    "gh run delete 123",
    "gh run download 123",
    "gh run watch 123",
    "gh workflow run ci.yml",
    "gh workflow enable ci.yml",
    "gh workflow disable ci.yml",
    # Final review #7: "read-only" subcommands that still run programs or write config/files
    "git -c core.fsmonitor=x status",
    "git -c core.pager=./x log",
    "git diff --output=f",
    "git log --output=f",
    "git show --output=f HEAD",
    "git config --get x --unset y",
    "git config --list --unset x",
    "git config --get x --add y z",
    # Final review #6: the private denylist folder must never be read through the shell
    "cat .ai-private/institution-terms.txt",
    "type .ai-private\\institution-terms.txt",
    "Get-Content .ai-private/institution-terms.txt",
    "ls .AI-PRIVATE",
]


@pytest.mark.parametrize("command", ALLOWED)
def test_read_only_commands_are_allowed(command):
    allowed, _ = decide(command)
    assert allowed, command


@pytest.mark.parametrize("command", BLOCKED)
def test_write_commands_are_blocked(command):
    allowed, reason = decide(command)
    assert not allowed, command
    assert reason


def _payload(command):
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})


def test_main_blocks_with_exit_2_and_stop_message(capsys):
    assert main(_payload("git commit -m x")) == 2
    err = capsys.readouterr().err.lower()
    assert "stop" in err
    assert "ready for your review" in err


def test_main_allows_with_exit_0():
    assert main(_payload("git status")) == 0


def test_main_fails_closed_on_invalid_json():
    assert main("not json") == 2


def test_main_fails_closed_on_missing_command():
    assert main(json.dumps({"tool_name": "Bash", "tool_input": {}})) == 2
    assert main(json.dumps({"tool_name": "Bash"})) == 2


def test_main_fails_closed_on_non_string_command():
    assert main(json.dumps({"tool_input": {"command": 5}})) == 2


# Review 2026-10-06, G5: an output redirection is the shell's, not an argument of the git command.
REDIRECT_ALLOWED = [
    "git branch -a 2>&1",
    "git branch -a 2>/dev/null",
    "git branch --show-current 2>$null",
    "git branch -a *>&1",
    "git remote -v 2>&1 | head",
    # Quoted text is never treated as a redirection
    "git log --format='%h > %s' -3",
    'git log --format="%h -> %s" -3',
]

REDIRECT_BLOCKED = [
    "git branch --list > branches.txt",
    "git branch -vv>>branches.txt",
    "git branch -a &> out.txt",
    "git branch new-name 2>&1",
    "git branch 2>&1 -D old",
    "git branch > -D old",
    "git >log.txt commit -m x",
    "git commit -m x 2>&1",
    "git branch -a 2>&1; git push",
    "git branch -a 2>&1 && git push",
    'git commit -m "a > b"',
]


@pytest.mark.parametrize("command", REDIRECT_ALLOWED)
def test_redirections_do_not_count_as_git_arguments(command):
    allowed, reason = decide(command)
    assert allowed, f"{command}: {reason}"


@pytest.mark.parametrize("command", REDIRECT_BLOCKED)
def test_redirections_never_hide_a_git_write(command):
    allowed, _ = decide(command)
    assert not allowed, command


# Review 2026-12-05, M1: a pipe into a file writer writes a named file just as `>` does.
@pytest.mark.parametrize(
    "writer",
    [
        "Out-File x.txt",
        "out-file -FilePath x.txt",
        "Set-Content x.txt",
        "Add-Content x.txt",
        "Tee-Object x.txt",
        "tee x.txt",
        # Review 2026-12-08, L1: the Add-Content alias, and the CSV writer with its alias.
        "ac x.txt",
        "Export-Csv x.csv",
        "epcsv x.csv",
        # The Windows PowerShell 5.1 alias of Set-Content, left open by that review's first fix.
        "sc x.txt",
    ],
)
def test_git_output_piped_to_a_file_writer_is_blocked(writer):
    allowed, _ = decide(f"git status | {writer}")
    assert not allowed, writer


@pytest.mark.parametrize("command", ["git status | Out-String", "git log --oneline | Select-Object -First 3"])
def test_git_output_piped_to_a_reader_stays_allowed(command):
    allowed, reason = decide(command)
    assert allowed, f"{command}: {reason}"


# Review 2026-10-06, H5: a PowerShell backtick or a bash backslash at the end of a line continues the command on the
# next line. The next line's words are arguments of the same git command, so they must be checked.
CONTINUATION_BLOCKED = [
    "git `\ncommit -m x",
    "git `\r\ncommit -m x",
    "git `\n  commit -m x",
    "git \\\ncommit -m x",
    "git -C . `\ncommit -m x",
    "git branch -a `\n-D old",
    "git diff `\n--output=f",
    "git config --get core.hooksPath `\n--unset core.hooksPath",
    "git status `\n--short `\n&& git push",
    "git`\ncommit -m x",
]

CONTINUATION_ALLOWED = [
    "git log `\n--oneline -5",
    "git log `\r\n--oneline -5",
    "git status `\n--short",
    "git log \\\n--oneline -5",
    "git -C C:\\work\\x `\nstatus --short",
    "git status\ngit diff",
    "git status `\n--short\ngit diff --stat",
]


@pytest.mark.parametrize("command", CONTINUATION_BLOCKED)
def test_line_continuation_never_hides_a_git_write(command):
    allowed, _ = decide(command)
    assert not allowed, repr(command)


@pytest.mark.parametrize("command", CONTINUATION_ALLOWED)
def test_line_continuation_keeps_read_only_commands_allowed(command):
    allowed, reason = decide(command)
    assert allowed, f"{command!r}: {reason}"


# Review 2026-10-06 third pass, I1: a file named git-<word> with an extension, such as the hook file
# .github/hooks/git-guard.json, is a path, not a dashed git command. The dashed commands themselves stay blocked.
DASHED_FILENAME_ALLOWED = [
    "cat .github/hooks/git-guard.json",
    "diff common/.github/hooks/git-guard.json .github/hooks/git-guard.json",
    "Get-Content .github\\hooks\\git-guard.json",
    "python -m json.tool common/.github/hooks/git-guard.json",
]

DASHED_COMMAND_BLOCKED = [
    "git-commit -m x",
    "git-commit.exe -m x",
    "GIT-COMMIT.EXE -m x",
    "C:\\Program Files\\Git\\mingw64\\libexec\\git-core\\git-commit.exe -m x",
    "/usr/lib/git-core/git-push origin main",
    "cat .github/hooks/git-guard.json; git push",
    "cat .github/hooks/git-guard.json && git-commit -m x",
]


@pytest.mark.parametrize("command", DASHED_FILENAME_ALLOWED)
def test_a_git_dash_file_name_is_not_a_command(command):
    allowed, reason = decide(command)
    assert allowed, f"{command}: {reason}"


@pytest.mark.parametrize("command", DASHED_COMMAND_BLOCKED)
def test_dashed_git_commands_stay_blocked(command):
    allowed, _ = decide(command)
    assert not allowed, command


# Review 2026-10-06 third pass, I2: a separator inside a quoted argument (a pipe in a --jq filter) belongs to that
# argument. Every git and gh occurrence is still checked on its own, and an unbalanced quote still blocks.
QUOTED_SEPARATOR_ALLOWED = [
    "gh run list --limit 4 --jq '.[] | .name'",
    'gh run view 123 --jq ".jobs[] | .name"',
    "gh pr list --json number,title --jq '.[] | \"\\(.number) \\(.title)\"'",
    "gh run list --json name --jq '.[] | .name' 2>&1 | head -5",
    "gh run list --jq '.[] | select(.conclusion == \"failure\"); .name'",
]

QUOTED_SEPARATOR_BLOCKED = [
    "gh run list --jq '.[] | .name' && git push",
    "gh run list --jq '.[] | .name'; gh pr merge 1",
    "gh pr create --body 'tidy | fix'",
    "git commit -m 'tidy | fix'",
    "git log '--output=x | y'",
    "gh run list --jq '.[] | .name",
]


@pytest.mark.parametrize("command", QUOTED_SEPARATOR_ALLOWED)
def test_a_separator_inside_quotes_is_part_of_the_argument(command):
    allowed, reason = decide(command)
    assert allowed, f"{command}: {reason}"


@pytest.mark.parametrize("command", QUOTED_SEPARATOR_BLOCKED)
def test_a_quoted_separator_never_hides_a_write(command):
    allowed, _ = decide(command)
    assert not allowed, command


# Review 2026-10-06 third pass, I3: `gh auth status --show-token` prints the token into the transcript.
@pytest.mark.parametrize(
    "command",
    [
        "gh auth status --show-token",
        "gh auth status --show-token=true",
        "gh auth status -t",
        "gh auth status -h github.com -t",
        "gh auth status -at",
    ],
)
def test_gh_auth_status_never_shows_the_token(command):
    allowed, _ = decide(command)
    assert not allowed, command


# Review 2026-10-06 third pass, I12: a redirect at the end of a $( ) substitution inside double quotes ends at the `)`.
# The redirect target used to swallow it, which left a lone `"` and made a read-only command look malformed.
SUBSTITUTION_REDIRECT_ALLOWED = [
    'echo "upstream $(git rev-parse --short @{u} 2>/dev/null)"',
    'echo "local HEAD $(git rev-parse --short HEAD); upstream $(git rev-parse --short @{u} 2>/dev/null)"',
    'Write-Output "$(git rev-parse HEAD 2>$null)"',
    'echo "branch: $(git branch --show-current 2>&1)"',
]

SUBSTITUTION_REDIRECT_BLOCKED = [
    'echo "$(git commit -m x 2>/dev/null)"',
    'echo "$(git push 2>$null)"',
    'echo "$(git branch -a 2>/dev/null)" && git push',
    "git branch 2>x) -D old",
]


@pytest.mark.parametrize("command", SUBSTITUTION_REDIRECT_ALLOWED)
def test_a_redirect_inside_a_quoted_substitution_ends_at_the_parenthesis(command):
    allowed, reason = decide(command)
    assert allowed, f"{command}: {reason}"


@pytest.mark.parametrize("command", SUBSTITUTION_REDIRECT_BLOCKED)
def test_a_redirect_inside_a_substitution_never_hides_a_write(command):
    allowed, _ = decide(command)
    assert not allowed, command


@pytest.mark.parametrize("command", ["gh auth status", "gh auth status -h github.com", "gh auth status --active"])
def test_gh_auth_status_without_the_token_is_allowed(command):
    allowed, reason = decide(command)
    assert allowed, f"{command}: {reason}"
