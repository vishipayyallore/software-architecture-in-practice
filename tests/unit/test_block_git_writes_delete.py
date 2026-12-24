"""Safe delete of the older work branch (Swamy, 25 October 2026) in the PreToolUse hook.

Right after `git switch -c <today> <older>`, AI may run `git branch -d <older>`. Git itself refuses `-d` when a commit
would lose its last reference (it checks the branch's upstream, or HEAD when there is none), so `-D` stays blocked.
Inputs are strings and temporary folders with a hand-made HEAD; nothing here runs git.
"""

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from block_git_writes import decide, main, main_any_tool

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "py" / "block_git_writes.py"
TODAY = date(2026, 10, 25)
BRANCH = "swamy/25oct-work"
OLDER = "swamy/24oct-work"
ON_TODAY = f"ref: refs/heads/{BRANCH}\n"

ALLOWED_FORMS = [
    f"git branch -d {OLDER}",
    "git branch -d swamy/03oct-work",
    "git branch -d swamy/31dec-work",
    f"git.exe branch -d {OLDER}",
    f"& git branch -d {OLDER}",
    f"  git branch -d {OLDER}  ",
    f"git BRANCH -d {OLDER}",
]

# Blocked even on today's branch: one older work branch, plain -d, nothing else.
BLOCKED_FORMS = [
    f"git branch -D {OLDER}",
    f"git branch -d -f {OLDER}",
    f"git branch -df {OLDER}",
    f"git branch -fd {OLDER}",
    f"git branch --delete {OLDER}",
    f"git branch --delete --force {OLDER}",
    f"git branch -d --force {OLDER}",
    f"git branch -d -r origin/{OLDER}",
    f"git branch -d -a {OLDER}",
    f"git branch -m {OLDER} x",
    "git branch -d",
    f"git branch -d {BRANCH}",
    "git branch -d main",
    "git branch -d feature/x",
    "git branch -d origin/main",
    f"git branch -d {OLDER}-2",
    "git branch -d Swamy/24Oct-work",
    "git branch -d swamy/24oct-work/extra",
    "git branch -d swamy/24-oct-work",
    f"git branch -d {OLDER} swamy/23oct-work",
    f"git branch -d {OLDER} main",
    # Only the plain subcommand directly after git: no option before it, so no other repository or config
    f"git -C ../other branch -d {OLDER}",
    f"git -c core.fsmonitor=calc branch -d {OLDER}",
    f"git --no-pager branch -d {OLDER}",
    # It must be the whole command: nothing before it, nothing chained after it, no redirection
    f"git branch -d {OLDER}; git push",
    f"git branch -d {OLDER} && git switch main",
    f"git branch -d {OLDER} | git add .",
    f"echo x; git branch -d {OLDER}",
    f"cd ../other && git branch -d {OLDER}",
    f"git branch -d {OLDER} 2>&1",
    f"git branch -d {OLDER} > out.txt",
    f"git branch -d {OLDER} $(whoami)",
    f'powershell -Command "git branch -d {OLDER}"',
]


def make_repo(root: Path, head: str) -> Path:
    (root / ".git").mkdir(parents=True)
    (root / ".git" / "HEAD").write_text(head, encoding="utf-8")
    return root


@pytest.fixture
def today_repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path / "today-repo", ON_TODAY)


@pytest.mark.parametrize("command", ALLOWED_FORMS)
def test_exact_forms_are_allowed_on_todays_branch(today_repo, command):
    allowed, reason = decide(command, TODAY, str(today_repo))
    assert allowed is True, reason


@pytest.mark.parametrize("command", BLOCKED_FORMS)
def test_every_other_form_stays_blocked_even_on_todays_branch(today_repo, command):
    allowed, reason = decide(command, TODAY, str(today_repo))
    assert allowed is False, command
    assert reason


@pytest.mark.parametrize(
    "head",
    [
        "ref: refs/heads/main\n",
        f"ref: refs/heads/{OLDER}\n",
        "ref: refs/heads/swamy/26oct-work\n",
        "ref: refs/heads/feature/x\n",
        f"ref: refs/heads/{BRANCH}-copy\n",
        "0123456789abcdef0123456789abcdef01234567\n",
        "",
        "garbage",
    ],
)
def test_the_delete_is_blocked_unless_the_repo_is_on_todays_branch(tmp_path, head):
    repo = make_repo(tmp_path / "repo", head)
    allowed, reason = decide(f"git branch -d {OLDER}", TODAY, str(repo))
    assert allowed is False
    assert BRANCH in reason


@pytest.mark.parametrize("cwd", [None, "", "   "])
def test_without_a_working_directory_it_fails_closed(cwd):
    allowed, reason = decide(f"git branch -d {OLDER}", TODAY, cwd)
    assert allowed is False
    assert "working directory" in reason


def test_a_folder_outside_every_repository_blocks(tmp_path):
    (tmp_path / "scratch").mkdir()
    assert decide(f"git branch -d {OLDER}", TODAY, str(tmp_path / "scratch"))[0] is False
    assert decide(f"git branch -d {OLDER}", TODAY, str(tmp_path / "missing"))[0] is False


def test_a_subfolder_and_the_nearest_repository_decide(tmp_path):
    outer = make_repo(tmp_path / "outer", ON_TODAY)
    inner = make_repo(outer / "inner", "ref: refs/heads/main\n")
    (outer / "docs").mkdir()
    assert decide(f"git branch -d {OLDER}", TODAY, str(outer / "docs"))[0] is True
    assert decide(f"git branch -d {OLDER}", TODAY, str(inner))[0] is False


def test_a_worktree_git_file_is_followed(tmp_path):
    git_dir = tmp_path / "gitdirs" / "wt"
    git_dir.mkdir(parents=True)
    (git_dir / "HEAD").write_text(ON_TODAY, encoding="utf-8")
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: ../gitdirs/wt\n", encoding="utf-8")
    assert decide(f"git branch -d {OLDER}", TODAY, str(worktree))[0] is True
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    assert decide(f"git branch -d {OLDER}", TODAY, str(worktree))[0] is False


def test_an_unreadable_git_pointer_or_head_blocks(tmp_path):
    broken = tmp_path / "a"
    broken.mkdir()
    (broken / ".git").write_text("not a pointer\n", encoding="utf-8")
    assert decide(f"git branch -d {OLDER}", TODAY, str(broken))[0] is False
    head_is_a_folder = tmp_path / "b"
    (head_is_a_folder / ".git" / "HEAD").mkdir(parents=True)
    assert decide(f"git branch -d {OLDER}", TODAY, str(head_is_a_folder))[0] is False


@pytest.mark.parametrize(
    "command",
    [
        "git branch",
        "git branch -a",
        "git branch -vv",
        "git branch --show-current",
        "git status",
        "git log --oneline -5",
    ],
)
def test_read_only_commands_still_work_without_a_working_directory(command):
    assert decide(command, TODAY)[0] is True


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m x",
        "git push",
        "git push origin --delete swamy/24oct-work",
        "git tag -d v1",
        "git remote remove origin",
        "git stash drop",
        "git reset --hard",
        "git worktree remove ../x",
        "git branch -c swamy/24oct-work swamy/26oct-work",
        "git update-ref -d refs/heads/swamy/24oct-work",
    ],
)
def test_no_other_delete_is_unlocked(today_repo, command):
    assert decide(command, TODAY, str(today_repo))[0] is False


def test_fetch_and_the_branch_switch_still_work(today_repo):
    assert decide("git fetch", TODAY, str(today_repo))[0] is True
    assert decide(f"git switch -c {BRANCH} {OLDER}", TODAY, str(today_repo))[0] is True


def claude_payload(command: str, cwd: Path | None) -> str:
    payload: dict = {"tool_name": "Bash", "tool_input": {"command": command}}
    if cwd is not None:
        payload["cwd"] = str(cwd)
    return json.dumps(payload)


def copilot_payload(command: str, cwd: Path | None) -> str:
    payload: dict = {"toolName": "bash", "toolArgs": json.dumps({"command": command})}
    if cwd is not None:
        payload["cwd"] = str(cwd)
    return json.dumps(payload)


def _delete_command() -> str:
    # The hook uses the machine's local date, so the test names the older branch from a day that is never today's.
    from block_git_writes import work_branch

    today = work_branch()
    return "git branch -d swamy/24oct-work" if today != "swamy/24oct-work" else "git branch -d swamy/23oct-work"


@pytest.mark.parametrize("entry", [main, main_any_tool])
@pytest.mark.parametrize("build", [claude_payload, copilot_payload])
def test_hook_entries_read_the_payload_working_directory(tmp_path, capsys, entry, build):
    from block_git_writes import work_branch

    on_today = make_repo(tmp_path / "today-repo", f"ref: refs/heads/{work_branch()}\n")
    on_main = make_repo(tmp_path / "main-repo", "ref: refs/heads/main\n")
    command = _delete_command()
    assert entry(build(command, on_today)) == 0
    assert entry(build(command, on_main)) == 2
    assert entry(build(command, None)) == 2
    assert entry(build(command.replace("-d", "-D"), on_today)) == 2
    assert work_branch() in capsys.readouterr().err


def test_real_script_allows_the_delete_on_todays_branch_and_blocks_it_elsewhere(tmp_path):
    from block_git_writes import work_branch

    on_today = make_repo(tmp_path / "today-repo", f"ref: refs/heads/{work_branch()}\n")
    on_main = make_repo(tmp_path / "main-repo", "ref: refs/heads/main\n")
    command = _delete_command()

    def run(cwd: Path | None, text: str = command) -> int:
        return subprocess.run(
            [sys.executable, str(SCRIPT)], input=claude_payload(text, cwd), text=True, capture_output=True, check=False
        ).returncode

    assert run(on_today) == 0
    assert run(on_main) == 2
    assert run(None) == 2
    assert run(on_today, command.replace("-d", "-D")) == 2
