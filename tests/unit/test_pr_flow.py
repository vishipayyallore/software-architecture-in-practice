"""pr_flow against real temporary Git repositories, with the GitHub CLI faked."""

import datetime as dt
import json
import subprocess

import pytest
from pr_flow import Flow, Stop, branch_name

TODAY = dt.date(2026, 12, 28)


def git(cwd, *args):
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def commit(repo, name):
    (repo / name).write_text("x\n", encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-m", f"Add {name}")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for key in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(key, "Test")
    for key in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(key, "test@example.invalid")
    git(tmp_path, "init", "--bare", "-b", "main", "origin.git")
    git(tmp_path, "clone", "origin.git", "work")
    work = tmp_path / "work"
    git(work, "switch", "-c", "main")
    commit(work, "first.txt")
    git(work, "push", "-u", "origin", "main")
    return work


class FakeGh:
    """Answers gh calls; everything else runs for real."""

    def __init__(self, open_pr=None, merged=(), checks=0):
        self.open_pr, self.merged, self.checks, self.calls = open_pr, list(merged), checks, []

    def __call__(self, args, cwd):
        if args[0] != "gh":
            done = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
            return done.returncode, (done.stdout + done.stderr).strip()
        self.calls.append(args[1:])
        if args[1:3] == ["pr", "list"]:
            if "merged" in args:
                return 0, json.dumps([{"headRefOid": sha} for sha in self.merged])
            return 0, json.dumps([self.open_pr] if self.open_pr else [])
        if args[1:3] == ["pr", "create"]:
            return 0, "https://example.invalid/pull/7"
        if args[1:3] == ["pr", "checks"]:
            return self.checks, "checks output"
        return 0, ""


def flow(repo, gh=None, **kwargs):
    return Flow(repo, run=gh or FakeGh(), today=TODAY, say=lambda text: None, sleep=lambda s: None, **kwargs)


def work_branch(repo, name="swamy/27dec-work", push=True):
    git(repo, "switch", "-c", name)
    commit(repo, "work.txt")
    if push:
        git(repo, "push", "-u", "origin", name)


def test_branch_name():
    assert branch_name(dt.date(2026, 1, 5)) == "swamy/05jan-work"


def test_start_creates_todays_branch_from_main(repo):
    flow(repo).start()
    assert git(repo, "branch", "--show-current") == "swamy/28dec-work"


def test_start_stops_on_uncommitted_changes(repo):
    (repo / "dirty.txt").write_text("x", encoding="utf-8")
    with pytest.raises(Stop, match="dirty.txt"):
        flow(repo).start()
    assert git(repo, "branch", "--show-current") == "main"


def test_start_stops_on_unmerged_older_branch(repo):
    work_branch(repo)
    with pytest.raises(Stop, match="swamy/27dec-work"):
        flow(repo).start()


def test_start_can_build_on_older_branch_when_told(repo):
    work_branch(repo)
    flow(repo).start(base="swamy/27dec-work")
    assert (repo / "work.txt").exists()
    assert git(repo, "branch", "--show-current") == "swamy/28dec-work"


def test_start_removes_merged_older_branch(repo):
    work_branch(repo)
    git(repo, "switch", "main")
    git(repo, "merge", "--no-ff", "-m", "merge", "swamy/27dec-work")
    git(repo, "push")
    flow(repo).start()
    assert "27dec" not in git(repo, "branch", "--list")


def test_start_accepts_squash_merged_branch(repo):
    work_branch(repo)
    flow(repo, FakeGh(merged=[git(repo, "rev-parse", "HEAD")])).start()
    assert git(repo, "branch", "--show-current") == "swamy/28dec-work"


def test_start_preview_changes_nothing(repo):
    flow(repo, dry_run=True).start()
    assert git(repo, "branch", "--show-current") == "main"


def test_raise_pushes_and_opens_pull_request(repo):
    work_branch(repo, push=False)
    gh = FakeGh()
    flow(repo, gh).raise_pr(run_checks=False)
    assert git(repo, "rev-parse", "origin/swamy/27dec-work") == git(repo, "rev-parse", "HEAD")
    assert any(call[:2] == ["pr", "create"] for call in gh.calls)
    assert not any(call[:2] == ["pr", "merge"] for call in gh.calls)


def test_raise_refuses_main(repo):
    with pytest.raises(Stop, match="work branch"):
        flow(repo).raise_pr(run_checks=False)


def test_merge_needs_the_matching_number(repo):
    work_branch(repo)
    gh = FakeGh(open_pr=pr(repo))
    with pytest.raises(Stop, match="7"):
        flow(repo, gh).merge(confirm=8)
    assert not any(call[:2] == ["pr", "merge"] for call in gh.calls)


@pytest.mark.parametrize("code", [1, 8])
def test_merge_refuses_failed_or_pending_checks(repo, code):
    work_branch(repo)
    gh = FakeGh(open_pr=pr(repo), checks=code)
    with pytest.raises(Stop, match="checks"):
        flow(repo, gh).merge(confirm=7)
    assert not any(call[:2] == ["pr", "merge"] for call in gh.calls)


def test_merge_merges_the_confirmed_pull_request(repo):
    work_branch(repo)
    gh = FakeGh(open_pr=pr(repo))
    flow(repo, gh).merge(confirm=7)
    merge = next(call for call in gh.calls if call[:2] == ["pr", "merge"])
    assert "--match-head-commit" in merge and "--admin" not in merge


def pr(repo):
    return {"number": 7, "url": "https://example.invalid/pull/7", "headRefOid": git(repo, "rev-parse", "HEAD")}
