"""Fetch and pull on main: the sync exception (Swamy, 25 October 2026) in the PreToolUse hook.

Inputs are strings and temporary folders with a hand-made HEAD; nothing here runs git.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from block_git_writes import decide, main, main_any_tool, work_branch

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "py" / "block_git_writes.py"
ON_MAIN = "ref: refs/heads/main\n"

ALLOWED_FORMS = [
    "git fetch",
    "git fetch origin",
    "git pull --ff-only",
    "git pull --ff-only origin main",
    "git.exe fetch",
    "& git pull --ff-only",
    "  git fetch  ",
    "git FETCH origin",
]

# Blocked even on main: only the exact forms above are allowed.
BLOCKED_FORMS = [
    "git pull",
    "git pull origin main",
    "git pull --rebase",
    "git pull --ff-only --rebase",
    "git pull --ff",
    "git pull --no-ff",
    "git pull --autostash",
    "git pull -X theirs",
    "git pull --ff-only origin",
    "git pull --ff-only origin feature",
    "git pull --ff-only upstream main",
    "git pull --ff-only origin main extra",
    "git pull origin main --ff-only",
    "git fetch --all",
    "git fetch --prune",
    "git fetch upstream",
    "git fetch origin main",
    "git fetch origin main:main",
    "git fetch origin refs/heads/*:refs/heads/*",
    "git fetch --update-head-ok origin",
    "git fetch --upload-pack=calc origin",
    "git fetch --upload-pack calc origin",
    "git fetch https://example.org/x.git",
    "git fetch $(whoami)",
    "git fetch origin # note",
    # Only the plain subcommand directly after git: no option before it, so no other repository or config
    "git -C ../other fetch",
    "git -C ../other pull --ff-only",
    "git -c core.sshCommand=calc fetch",
    "git --no-pager pull --ff-only",
    # It must be the whole command: nothing before it, nothing chained after it, no redirection
    "git fetch; git commit -m x",
    "git fetch && git push",
    "git pull --ff-only | git add .",
    "echo x; git fetch",
    "cd ../other && git pull --ff-only",
    "git pull --ff-only && git switch -c swamy/25oct-work",
    "git fetch 2>&1",
    "git fetch > out.txt",
    "git pull --ff-only origin main > .claude/settings.json",
    'powershell -Command "git fetch"',
]


def make_repo(root: Path, head: str) -> Path:
    (root / ".git").mkdir(parents=True)
    (root / ".git" / "HEAD").write_text(head, encoding="utf-8")
    return root


@pytest.fixture
def main_repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path / "main-repo", ON_MAIN)


@pytest.mark.parametrize("command", ALLOWED_FORMS)
def test_exact_forms_are_allowed_on_main(main_repo, command):
    allowed, reason = decide(command, cwd=str(main_repo))
    assert allowed is True, reason


@pytest.mark.parametrize("command", BLOCKED_FORMS)
def test_every_other_form_stays_blocked_even_on_main(main_repo, command):
    allowed, reason = decide(command, cwd=str(main_repo))
    assert allowed is False, command
    assert reason


OFF_MAIN_HEADS = [
    f"ref: refs/heads/{work_branch()}\n",
    "ref: refs/heads/swamy/20oct-work\n",
    "ref: refs/heads/feature/x\n",
    "ref: refs/heads/feature/main\n",
    "ref: refs/heads/main-old\n",
    "ref: refs/heads/Main\n",
    "0123456789abcdef0123456789abcdef01234567\n",
    "",
    "garbage",
]


@pytest.mark.parametrize("command", ["git pull --ff-only", "git pull --ff-only origin main"])
@pytest.mark.parametrize("head", OFF_MAIN_HEADS)
def test_pull_is_blocked_off_main(tmp_path, command, head):
    repo = make_repo(tmp_path / "repo", head)
    allowed, reason = decide(command, cwd=str(repo))
    assert allowed is False
    assert "main" in reason


@pytest.mark.parametrize("command", ["git fetch", "git fetch origin"])
@pytest.mark.parametrize("head", OFF_MAIN_HEADS)
def test_fetch_is_allowed_on_any_branch(tmp_path, command, head):
    """A fetch only updates origin/main, so a repo parked on an older work branch can still judge it by content."""
    repo = make_repo(tmp_path / "repo", head)
    allowed, reason = decide(command, cwd=str(repo))
    assert allowed is True, reason


def test_the_block_reason_names_the_branch_it_found(tmp_path):
    repo = make_repo(tmp_path / "repo", "ref: refs/heads/swamy/20oct-work\n")
    assert "swamy/20oct-work" in decide("git pull --ff-only", cwd=str(repo))[1]


@pytest.mark.parametrize("command", ["git fetch", "git pull --ff-only"])
@pytest.mark.parametrize("cwd", [None, "", "   "])
def test_without_a_working_directory_it_fails_closed(command, cwd):
    allowed, reason = decide(command, cwd=cwd)
    assert allowed is False
    assert "working directory" in reason


@pytest.mark.parametrize("command", ["git fetch", "git pull --ff-only"])
def test_a_folder_outside_every_repository_blocks(tmp_path, command):
    (tmp_path / "scratch").mkdir()
    assert decide(command, cwd=str(tmp_path / "scratch"))[0] is False
    assert decide(command, cwd=str(tmp_path / "missing"))[0] is False


def test_a_subfolder_of_a_repository_on_main_counts(main_repo):
    sub = main_repo / "docs" / "ai"
    sub.mkdir(parents=True)
    assert decide("git pull --ff-only", cwd=str(sub))[0] is True


def test_the_nearest_repository_decides(tmp_path):
    outer = make_repo(tmp_path / "outer", ON_MAIN)
    inner = make_repo(outer / "inner", f"ref: refs/heads/{work_branch()}\n")
    assert decide("git pull --ff-only", cwd=str(inner))[0] is False
    assert decide("git pull --ff-only", cwd=str(outer))[0] is True
    assert decide("git fetch", cwd=str(inner))[0] is True


def test_a_worktree_git_file_is_followed(tmp_path):
    git_dir = tmp_path / "gitdirs" / "wt"
    git_dir.mkdir(parents=True)
    (git_dir / "HEAD").write_text(ON_MAIN, encoding="utf-8")
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: ../gitdirs/wt\n", encoding="utf-8")
    assert decide("git pull --ff-only", cwd=str(worktree))[0] is True
    (git_dir / "HEAD").write_text(f"ref: refs/heads/{work_branch()}\n", encoding="utf-8")
    assert decide("git pull --ff-only", cwd=str(worktree))[0] is False
    assert decide("git fetch", cwd=str(worktree))[0] is True


def test_an_unreadable_git_pointer_or_head_blocks_a_pull(tmp_path):
    broken = tmp_path / "a"
    broken.mkdir()
    (broken / ".git").write_text("not a pointer\n", encoding="utf-8")
    assert decide("git pull --ff-only", cwd=str(broken))[0] is False
    head_is_a_folder = tmp_path / "b"
    (head_is_a_folder / ".git" / "HEAD").mkdir(parents=True)
    assert decide("git pull --ff-only", cwd=str(head_is_a_folder))[0] is False
    no_head = tmp_path / "c"
    (no_head / ".git").mkdir(parents=True)
    assert decide("git pull --ff-only", cwd=str(no_head))[0] is False


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m x",
        "git add .",
        "git push",
        "git merge origin/main",
        "git rebase origin/main",
        "git reset --hard origin/main",
        "git checkout main",
        "git switch main",
        "git stash",
        "git clone https://example.org/x.git",
        "git remote add o u",
        "git branch -d old",
    ],
)
def test_nothing_else_is_unlocked_on_main(main_repo, command):
    assert decide(command, cwd=str(main_repo))[0] is False


def test_the_branch_exception_still_works_on_main(main_repo):
    assert decide(f"git switch -c {work_branch()} main", cwd=str(main_repo))[0] is True


def test_read_only_commands_do_not_need_a_working_directory():
    assert decide("git status")[0] is True
    assert decide("git log --oneline -5")[0] is True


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


@pytest.mark.parametrize("entry", [main, main_any_tool])
@pytest.mark.parametrize("build", [claude_payload, copilot_payload])
def test_hook_entries_read_the_payload_working_directory(tmp_path, capsys, entry, build):
    on_main = make_repo(tmp_path / "main-repo", ON_MAIN)
    on_today = make_repo(tmp_path / "today-repo", f"ref: refs/heads/{work_branch()}\n")
    assert entry(build("git pull --ff-only", on_main)) == 0
    assert entry(build("git pull --ff-only", on_today)) == 2
    assert entry(build("git pull --ff-only", None)) == 2
    assert entry(build("git pull --rebase", on_main)) == 2
    assert "main" in capsys.readouterr().err


def test_a_non_string_working_directory_blocks(tmp_path):
    payload = json.loads(claude_payload("git fetch", tmp_path))
    for bad in (None, 5, ["x"], {"a": 1}):
        payload["cwd"] = bad
        assert main(json.dumps(payload)) == 2


def test_real_script_allows_a_pull_on_main_and_blocks_it_elsewhere(tmp_path):
    on_main = make_repo(tmp_path / "main-repo", ON_MAIN)
    on_today = make_repo(tmp_path / "today-repo", f"ref: refs/heads/{work_branch()}\n")

    def run(cwd: Path | None, command: str = "git pull --ff-only") -> int:
        return subprocess.run(
            [sys.executable, str(SCRIPT)], input=claude_payload(command, cwd), text=True, capture_output=True, check=False
        ).returncode

    assert run(on_main) == 0
    assert run(on_today) == 2
    assert run(None) == 2
    assert run(on_main, "git pull") == 2
