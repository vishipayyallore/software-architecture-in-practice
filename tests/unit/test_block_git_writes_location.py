"""A leading `Set-Location <absolute path>;` before fetch, pull or the older-branch delete.

Copilot's terminal tool puts it in front of every command, so the whole-command rule would block each fetch. The path
becomes the folder the branch checks run against; a Claude `cd` in a separate call never reaches the command text.
Inputs are strings and temporary folders with a hand-made HEAD; nothing here runs git.
"""

import pytest
from block_git_writes import decide, work_branch

ON_MAIN = "ref: refs/heads/main\n"
OLDER = "swamy/01jan-work" if work_branch() != "swamy/01jan-work" else "swamy/02jan-work"


def make_repo(root, head):
    (root / ".git").mkdir(parents=True)
    (root / ".git" / "HEAD").write_text(head, encoding="utf-8")
    return root


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path / "repo", ON_MAIN)


PREFIXES = [
    "Set-Location {p}; ",
    "set-location {p}; ",
    "sl {p}; ",
    "cd {p}; ",
    "chdir {p}; ",
    "Set-Location -Path {p}; ",
    "Set-Location -LiteralPath {p}; ",
    'Set-Location "{p}"; ',
    "Set-Location '{p}'; ",
    "Set-Location {p};",
    "  Set-Location {p} ;  ",
    "Set-Location {p}; & ",
]


@pytest.mark.parametrize("prefix", PREFIXES)
@pytest.mark.parametrize("command", ["git fetch", "git fetch origin", "git pull --ff-only"])
def test_a_location_prefix_is_judged_by_its_own_folder(repo, prefix, command):
    allowed, reason = decide(prefix.format(p=repo) + command, cwd=None)
    assert allowed is True, reason


def test_the_prefix_wins_over_the_reported_cwd(tmp_path, repo):
    elsewhere = make_repo(tmp_path / "elsewhere", "ref: refs/heads/feature/x\n")
    assert decide(f"Set-Location {repo}; git pull --ff-only", cwd=str(elsewhere))[0] is True
    assert decide(f"Set-Location {elsewhere}; git pull --ff-only", cwd=str(repo))[0] is False


@pytest.mark.parametrize("head", ["ref: refs/heads/feature/x\n", "0123456789abcdef0123456789abcdef01234567\n", ""])
def test_a_pull_after_a_prefix_still_needs_main(tmp_path, head):
    repo = make_repo(tmp_path / "repo", head)
    assert decide(f"Set-Location {repo}; git pull --ff-only", cwd=str(repo))[0] is False
    assert decide(f"Set-Location {repo}; git fetch", cwd=str(repo))[0] is True


def test_a_delete_after_a_prefix_needs_todays_branch(tmp_path):
    today = make_repo(tmp_path / "today", f"ref: refs/heads/{work_branch()}\n")
    older = make_repo(tmp_path / "older", f"ref: refs/heads/{OLDER}\n")
    command = f"git branch -d {OLDER}"
    assert decide(f"Set-Location {today}; {command}", cwd=None)[0] is True
    assert decide(f"Set-Location {older}; {command}", cwd=None)[0] is False
    assert decide(f"Set-Location {today}; git branch -D {OLDER}", cwd=None)[0] is False


def test_a_prefix_to_a_folder_that_is_not_a_repository_blocks(tmp_path):
    (tmp_path / "scratch").mkdir()
    assert decide(f"Set-Location {tmp_path / 'scratch'}; git fetch", cwd=None)[0] is False


def test_a_prefix_to_a_missing_folder_blocks(tmp_path, repo):
    # If Set-Location failed, git would run in the old folder, not the one that was checked.
    assert decide(f"Set-Location {repo / 'nope'}; git fetch", cwd=str(repo))[0] is False


def test_a_prefix_to_a_file_blocks(tmp_path, repo):
    (repo / "a.txt").write_text("x", encoding="utf-8")
    assert decide(f"Set-Location {repo / 'a.txt'}; git fetch", cwd=str(repo))[0] is False


def test_a_relative_path_is_not_accepted(repo):
    assert decide("Set-Location ../repo; git fetch", cwd=str(repo))[0] is False
    assert decide("cd .; git fetch", cwd=str(repo))[0] is False


def test_the_documented_form_works_from_a_session_rooted_in_another_repo(tmp_path, repo):
    # Copilot started in the hub edits a sibling repo: one absolute prefix ended by `;`, then a bare fetch.
    hub = make_repo(tmp_path / "hub", f"ref: refs/heads/{work_branch()}\n")
    assert decide(f"Set-Location '{repo}'; git fetch", cwd=str(hub))[0] is True


@pytest.mark.parametrize("separator", ["\n", "\r\n", " \n", "\n\n"])
def test_a_line_break_does_not_stand_in_for_the_semicolon(tmp_path, repo, separator):
    # Reported denied in a Copilot session on 19 November 2026: `Set-Location '<repo>'`, a line break, then `git fetch`
    # in one call (my own run did not see that live denial; this test pins the guard's behaviour). PowerShell
    # reads both as two statements, but the guard accepts only the prefix ended by `;`, so the fetch is not the whole
    # command. The instructions, not the guard, say to use `;` (docs/ai/governance.md, "One location prefix").
    hub = make_repo(tmp_path / "hub", f"ref: refs/heads/{work_branch()}\n")
    allowed, reason = decide(f"Set-Location '{repo}'{separator}git fetch", cwd=str(hub))
    assert allowed is False
    assert "only command" in reason


@pytest.mark.parametrize(
    "template",
    [
        "Set-Location {p} && git fetch",
        "Set-Location {p}; git fetch; git commit -m x",
        "Set-Location {p}; git fetch && git push",
        "Set-Location {p}; git fetch 2>&1",
        "Set-Location {p}; git fetch > out.txt",
        "Set-Location {p}; git fetch --all",
        "Set-Location {p}; git pull --rebase",
        "Set-Location {p}; Set-Location {p}; git fetch",
        "Set-Location {p}; echo x; git fetch",
        "echo x; Set-Location {p}; git fetch",
        "Set-Location {p} | git fetch",
        "Set-Location {p}; git -C ../other fetch",
        "Set-Location $env:HOME; git fetch",
        "Set-Location ({p}); git fetch",
        "Set-Location $(whoami); git fetch",
        "Set-Location {p}`; git fetch",
        "Set-Location -Path {p} -PassThru; git fetch",
        "Push-Location {p}; git fetch",
        "Set-Location {p}; powershell -Command git fetch",
        'Set-Location "{p}; git fetch',
    ],
)
def test_anything_beyond_one_plain_prefix_stays_blocked(repo, template):
    allowed, reason = decide(template.format(p=repo), cwd=str(repo))
    assert allowed is False, template
    assert reason


READ_ONLY_CHECKS = [
    "git branch --show-current; ",
    "git status --short; ",
    "git status; git branch --show-current; ",
    "git log --oneline -5; ",
    "git diff --stat; ",
    "git rev-parse --abbrev-ref HEAD; ",
    "git branch --show-current; git status --short; ",
]


@pytest.mark.parametrize("checks", READ_ONLY_CHECKS)
@pytest.mark.parametrize("command", ["git fetch", "git fetch origin", "git pull --ff-only"])
def test_read_only_checks_may_come_before_a_fetch_or_pull(repo, checks, command):
    """Copilot batches its pre-checks with the fetch; each check is read-only and moves nothing."""
    allowed, reason = decide(f"Set-Location {repo}; {checks}{command}", cwd=None)
    assert allowed is True, reason
    assert decide(f"{checks}{command}", cwd=str(repo))[0] is True


def test_a_pull_after_read_only_checks_still_needs_main(tmp_path):
    repo = make_repo(tmp_path / "repo", "ref: refs/heads/feature/x\n")
    command = f"Set-Location {repo}; git branch --show-current; git status --short; "
    assert decide(command + "git pull --ff-only", cwd=None)[0] is False
    assert decide(command + "git fetch", cwd=None)[0] is True


def test_a_delete_after_read_only_checks_needs_todays_branch(tmp_path):
    today = make_repo(tmp_path / "today", f"ref: refs/heads/{work_branch()}\n")
    older = make_repo(tmp_path / "older", f"ref: refs/heads/{OLDER}\n")
    command = f"git branch --show-current; git branch -d {OLDER}"
    assert decide(f"Set-Location {today}; {command}", cwd=None)[0] is True
    assert decide(f"Set-Location {older}; {command}", cwd=None)[0] is False


@pytest.mark.parametrize(
    "before",
    [
        # anything that could change the branch or the folder before the checked command
        f"git switch {work_branch()}; ",
        f"git switch -c {work_branch()} main; ",
        "git checkout main; ",
        "git add .; ",
        "git commit -m x; ",
        "git push; ",
        "git stash; ",
        "git reset --hard; ",
        "git branch -D x; ",
        "git branch newname; ",
        f"git branch -d {OLDER}; ",
        "git fetch; ",
        "git pull --ff-only; ",
        # not a plain read-only git check
        "echo x; ",
        "cd ..; ",
        "Set-Location ..; ",
        "git status && ",
        "git status | ",
        "git status > out.txt; ",
        "git status $(whoami); ",
        "git status `whoami`; ",
        'git log --format="%h"; ',
        "git -C ../other status; ",
        "git config user.name x; ",
        "git remote add x y; ",
        "git status; echo x; ",
        "git status; git switch main; ",
    ],
)
def test_nothing_that_can_move_the_branch_or_folder_may_come_first(repo, before):
    for command in ("git fetch", "git pull --ff-only"):
        allowed, _ = decide(f"Set-Location {repo}; {before}{command}", cwd=str(repo))
        assert allowed is False, before + command


LABELS = [
    "Write-Output 'HUB'; ",
    "Write-Output 'BIG DATA'; ",
    "Write-Output 'ML ENGINEERING'; ",
    "Write-Host 'credit-risk.1: start'; ",
    "echo 'x'; ",
    "write-output 'lower case'; ",
    "Write-Output 'one'; Write-Output 'two'; ",
]


@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("command", ["git fetch", "git pull --ff-only"])
def test_a_plain_single_quoted_label_may_come_before_the_checks(repo, label, command):
    """Copilot prints a repo name before its checks when it loops over several repos."""
    checks = "git branch --show-current; git status --short; "
    allowed, reason = decide(f"Set-Location {repo}; {label}{checks}{command}", cwd=None)
    assert allowed is True, reason
    assert decide(f"{label}{command}", cwd=str(repo))[0] is True


def test_the_exact_strings_copilot_sent_for_the_six_repos_are_accepted(repo):
    command = f"Set-Location {repo}; Write-Output 'HUB'; git branch --show-current; git status --short; git fetch"
    assert decide(command, cwd=None)[0] is True


@pytest.mark.parametrize(
    "label",
    [
        'Write-Output "HUB"; ',  # double quotes expand variables and sub-expressions
        "Write-Output $env:HOME; ",
        "Write-Output $(whoami); ",
        "Write-Output 'a' > out.txt; ",
        "Write-Output 'a' | Out-File out.txt; ",
        "Write-Output 'a' >> out.txt; ",
        "Write-Output 'it''s'; ",  # an embedded quote
        "Write-Output 'a`nb'; ",
        "Write-Output 'a;b'; ",
        "Write-Output 'a&b'; ",
        "Write-Output; ",
        "Write-Output 'git commit -m x'; ",  # a git word inside the label is still judged as a command
        "Write-Output 'git push'; ",
        "Out-File out.txt; ",
        "Set-Content out.txt 'a'; ",
        "Remove-Item y; ",
        "Invoke-Expression 'a'; ",
        "iex 'a'; ",
        "Write-Output 'a' && ",
        "Write-Error 'a'; ",
    ],
)
def test_anything_but_a_plain_single_quoted_echo_is_still_blocked(repo, label):
    for command in ("git fetch", "git pull --ff-only"):
        allowed, _ = decide(f"Set-Location {repo}; {label}git branch --show-current; {command}", cwd=str(repo))
        assert allowed is False, label + command


def test_a_pull_after_a_label_still_needs_main(tmp_path):
    repo = make_repo(tmp_path / "repo", "ref: refs/heads/feature/x\n")
    command = f"Set-Location {repo}; Write-Output 'HUB'; git branch --show-current; "
    assert decide(command + "git pull --ff-only", cwd=None)[0] is False
    assert decide(command + "git fetch", cwd=None)[0] is True


def test_checks_after_the_fetch_are_still_blocked(repo):
    for after in ("; git status", " && git status", "; git branch --show-current", "; echo x"):
        assert decide(f"Set-Location {repo}; git fetch{after}", cwd=str(repo))[0] is False, after


def test_the_prefix_does_not_unlock_other_git_writes(repo):
    for command in ("git commit -m x", "git push", "git switch main", "git checkout main", "git add ."):
        assert decide(f"Set-Location {repo}; {command}", cwd=str(repo))[0] is False, command
