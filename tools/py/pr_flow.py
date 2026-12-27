"""Start the day and handle the pull request. Never stages, commits or force-pushes.

Usage (from the repository root):
    uv run python tools/py/pr_flow.py start [--preview] [--from BRANCH]
    uv run python tools/py/pr_flow.py raise [--preview]
    uv run python tools/py/pr_flow.py merge --confirm NUMBER [--branch BRANCH]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WORK_BRANCH = re.compile(r"swamy/\d{2}[a-z]{3}-work")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
TIMEOUT_SECONDS = 900
CHECKS_PENDING = 8


class Stop(Exception):
    """A state that needs Swamy. The message says what to do."""


def branch_name(day: dt.date) -> str:
    return f"swamy/{day.day:02d}{MONTHS[day.month - 1]}-work"


def run_command(args: list[str], cwd: Path) -> tuple[int, str]:
    program = shutil.which(args[0])
    if program is None:
        raise Stop(f"'{args[0]}' is not installed or not on PATH.")
    try:
        done = subprocess.run(
            [program, *args[1:]],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        raise Stop(f"'{' '.join(args[:3])}' took more than {TIMEOUT_SECONDS} seconds.") from None
    return done.returncode, (done.stdout + done.stderr).strip()


class Flow:
    def __init__(self, root, run=run_command, today=None, say=print, sleep=time.sleep, dry_run=False):
        self.root, self.run, self.say, self.sleep, self.dry_run = Path(root), run, say, sleep, dry_run
        self.today = today or dt.date.today()

    # helpers

    def ok(self, *args: str) -> str:
        code, out = self.run(list(args), self.root)
        if code != 0:
            raise Stop(f"'{' '.join(args)}' failed:\n{out}")
        return out

    def change(self, *args: str) -> None:
        self.say(("Would run: " if self.dry_run else "Running: ") + " ".join(args))
        if not self.dry_run:
            self.ok(*args)

    def require_clean(self) -> None:
        dirty = self.ok("git", "status", "--porcelain")
        if dirty:
            raise Stop(f"There are uncommitted changes. Commit them yourself, then run this again:\n{dirty}")

    def current_branch(self) -> str:
        return self.ok("git", "branch", "--show-current")

    def exists(self, ref: str) -> bool:
        return self.run(["git", "rev-parse", "--verify", "--quiet", ref], self.root)[0] == 0

    def commits(self, span: str) -> int:
        return int(self.ok("git", "rev-list", "--count", span))

    def pull_requests(self, branch: str, state: str, fields: str) -> list[dict]:
        out = self.ok("gh", "pr", "list", "--head", branch, "--base", "main", "--state", state, "--json", fields)
        return json.loads(out or "[]")

    def work_branches(self) -> dict[str, list[str]]:
        """Work branch name to the refs (local and remote) that carry it."""
        out = self.ok("git", "for-each-ref", "--format=%(refname)", "refs/heads/swamy", "refs/remotes/origin/swamy")
        found: dict[str, list[str]] = {}
        for ref in out.splitlines():
            name = ref.removeprefix("refs/heads/").removeprefix("refs/remotes/origin/")
            if WORK_BRANCH.fullmatch(name):
                found.setdefault(name, []).append(ref)
        return found

    def is_merged(self, name: str, ref: str) -> bool:
        if self.commits(f"origin/main..{ref}") == 0:
            return True
        # A squash or rebase merge leaves the commits outside main, so ask GitHub.
        tip = self.ok("git", "rev-parse", ref)
        return any(pr["headRefOid"] == tip for pr in self.pull_requests(name, "merged", "headRefOid"))

    # commands

    def start(self, base: str | None = None) -> None:
        self.require_clean()
        self.ok("git", "fetch", "--prune", "origin")
        today = branch_name(self.today)
        if self.exists(f"refs/heads/{today}"):
            self.change("git", "switch", today)
            self.say(f"Today's branch {today} already exists.")
            return
        if self.exists(f"refs/remotes/origin/{today}"):
            self.change("git", "switch", "--track", f"origin/{today}")
            return

        branches = self.work_branches()
        merged, waiting = [], []
        for name, refs in sorted(branches.items()):
            done = all(self.is_merged(name, ref) for ref in refs)
            (merged if done else waiting).append(name)

        if waiting and base is None:
            raise Stop(
                "These work branches are not merged into main: "
                + ", ".join(waiting)
                + ". Raise and merge their pull requests first, or say which one to build on (--from BRANCH)."
            )
        if base is not None:
            if base not in branches or not self.exists(f"refs/heads/{base}"):
                raise Stop(f"--from needs a local work branch; '{base}' is not one.")
            self.change("git", "switch", "--no-track", "-c", today, base)
            return

        if self.commits("origin/main..main"):
            raise Stop("Local main has commits that are not on GitHub. Look at them before starting.")
        self.change("git", "switch", "main")
        self.change("git", "pull", "--ff-only")
        self.change("git", "switch", "--no-track", "-c", today, "main")
        for name in merged:
            if self.exists(f"refs/heads/{name}"):
                # -d refuses anything Git cannot see as merged; a squash-merged branch is left for Swamy.
                args = ["git", "branch", "-d", name]
                if self.dry_run:
                    self.say("Would run: " + " ".join(args))
                elif self.run(args, self.root)[0] != 0:
                    self.say(f"Kept {name}: Git does not see it as merged.")
                else:
                    self.say(f"Deleted merged branch {name}.")

    def local_checks(self) -> list[str]:
        python = sys.executable
        checks = {
            "pytest": [python, "-m", "pytest", "-q"],
            "ruff": [python, "-m", "ruff", "check", "."],
            "governance": [python, "tools/py/verify_governance.py"],
        }
        if shutil.which("npx"):
            checks["markdownlint"] = ["npx", "--yes", "markdownlint-cli2@0.24.2"]
        results = []
        for label, args in checks.items():
            self.say(f"Check: {label}")
            code, out = self.run(args, self.root)
            if code != 0:
                raise Stop(f"Local check '{label}' failed:\n{out[-3000:]}")
            results.append(f"- {label}: passed")
        if "markdownlint" not in checks:
            results.append("- markdownlint: not run (npx not found)")
        return results

    def raise_pr(self, run_checks: bool = True) -> None:
        self.require_clean()
        branch = self.current_branch()
        if not WORK_BRANCH.fullmatch(branch):
            raise Stop(f"Switch to a work branch first; you are on '{branch}'.")
        self.ok("git", "fetch", "--prune", "origin")
        if self.commits("origin/main..HEAD") == 0:
            raise Stop(f"{branch} has no commits that main lacks, so there is nothing to raise.")
        if self.dry_run:
            self.say(f"Would run the local checks, push {branch} and open a pull request to main.")
            return
        results = self.local_checks() if run_checks else ["- local checks: not run"]
        self.require_clean()
        self.change("git", "push", "-u", "origin", branch)

        found = self.pull_requests(branch, "open", "number,url")
        if found:
            self.say(f"Pull request already open: {found[0]['url']}")
        else:
            self.say("Opened: " + self.create_pr(branch, results))

        for _ in range(6):
            code, out = self.run(["gh", "pr", "checks", branch, "--watch"], self.root)
            if "no checks reported" not in out:
                break
            self.sleep(10)  # GitHub takes a few seconds to register checks on a new pull request.
        state = "passed" if code == 0 else "are still pending" if code == CHECKS_PENDING else "did not pass"
        self.say(f"{out}\nGitHub checks {state}. Nothing has been merged.")

    def create_pr(self, branch: str, results: list[str]) -> str:
        subjects = self.ok("git", "log", "--format=- %s", "origin/main..HEAD")
        template = self.root / ".github" / "pull_request_template.md"
        body = template.read_text(encoding="utf-8") if template.is_file() else "## Summary\n\n## Verification\n"
        body = re.sub(r"<!--.*?-->\n?", "", body, flags=re.DOTALL)
        body = body.replace("## Summary\n", f"## Summary\n\n{subjects}\n", 1)
        body = body.replace("## Verification\n", "## Verification\n\n" + "\n".join(results) + "\n", 1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "body.md"
            path.write_text(body, encoding="utf-8")
            title = f"Work from {branch.removeprefix('swamy/').removesuffix('-work')}"
            out = self.ok("gh", "pr", "create", "--base", "main", "--head", branch, "--title", title, "--body-file", str(path))
        return out.splitlines()[-1]

    def merge(self, confirm: int, branch: str | None = None) -> None:
        branch = branch or self.current_branch()
        if not WORK_BRANCH.fullmatch(branch):
            raise Stop(f"'{branch}' is not a work branch.")
        found = self.pull_requests(branch, "open", "number,url,headRefOid")
        if not found:
            raise Stop(f"No open pull request for {branch}.")
        pr = found[0]
        if pr["number"] != confirm:
            raise Stop(f"The open pull request is number {pr['number']}, not {confirm}. Confirm again.")
        code, out = self.run(["gh", "pr", "checks", str(confirm)], self.root)
        if code != 0:
            raise Stop(f"Not merging: the GitHub checks have not all passed.\n{out}")
        self.change("gh", "pr", "merge", str(confirm), "--merge", "--match-head-commit", pr["headRefOid"])
        self.say(f"Merged {pr['url']}. Run 'start' to begin the next day's branch.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start")
    start.add_argument("--from", dest="base")
    raise_ = commands.add_parser("raise")
    merge = commands.add_parser("merge")
    merge.add_argument("--confirm", type=int, required=True, help="pull request number Swamy said yes to")
    merge.add_argument("--branch")
    for command in (start, raise_):
        command.add_argument("--preview", action="store_true", help="say what would happen (still fetches)")
    args = parser.parse_args(argv)

    flow = Flow(Path(__file__).resolve().parents[2], dry_run=getattr(args, "preview", False))
    try:
        if args.command == "start":
            flow.start(args.base)
        elif args.command == "raise":
            flow.raise_pr()
        else:
            flow.merge(args.confirm, args.branch)
    except Stop as stop:
        print(f"STOPPED: {stop}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
