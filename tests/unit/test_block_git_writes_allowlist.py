"""Allowlist tests for block_git_writes.decide. Inputs are strings only; nothing here runs git."""

import pytest
from block_git_writes import decide


@pytest.mark.parametrize(
    "command",
    [
        "git shortlog -sn",
        "git check-ignore x",
        "git check-ignore -v --stdin",
        "git ls-tree HEAD",
        "git ls-tree -r --name-only HEAD",
        "git describe",
        "git describe --tags",
        "git.exe shortlog -sn",
        "git log --oneline",
        "git show-ref",
        "git --no-pager show-ref --tags",
        "git show-ref --verify refs/heads/main",
        "git show-ref --head --dereference",
        "git.exe show-ref --tags",
    ],
)
def test_read_only_commands_allowed(command):
    assert decide(command)[0] is True


@pytest.mark.parametrize(
    "command",
    [
        "git tag v1",
        "git -C . commit -m x",
        "git check-ignore x; git push",
        "git describe --tags | git push",
        "git describe --tags && git commit -m x",
        "git log --output=foo",
        "git log --output foo",
        "git shortlog --output=foo",
        "git describe --output=foo",
        "git -c core.pager=evil describe",
        "git show-ref --tags; git push",
        "git show-ref --tags && git tag v1",
        "git show-ref --tags | git update-ref refs/heads/main HEAD",
        "git show-ref --output=refs.txt",
        "git show-ref --output refs.txt",
        "git -c core.pager=evil show-ref --tags",
        "git --config-env=core.pager=PAGER show-ref --tags",
    ],
)
def test_writes_and_unsafe_flags_blocked(command):
    assert decide(command)[0] is False


# Read-only forms that used to fail closed, allowed at Swamy's request on 11 October 2026. The write forms of the same
# commands, and options that can start another program, stay blocked (next test).
@pytest.mark.parametrize(
    "command",
    [
        "git grep -n TODO",
        "git grep -c pattern -- src",
        "git cat-file -t HEAD",
        "git cat-file -s HEAD:README.md",
        "git cat-file -p HEAD:README.md",
        "git cat-file -e HEAD",
        "git reflog",
        "git reflog -5",
        "git reflog show --date=iso",
        "git remote get-url origin",
        "git remote get-url --push origin",
        "git branch --format=%(refname:short)",
        "git branch -a --format=%(refname)",
        'echo "repo: git=$(test -d .git && echo yes)"',
    ],
)
def test_approved_read_only_forms_allowed(command):
    assert decide(command)[0] is True


@pytest.mark.parametrize(
    "command",
    [
        "git grep -O pattern",
        "git grep -Ovim pattern",
        "git grep -nO pattern",
        "git grep --open-files-in-pager=vim pattern",
        "git grep --open pattern",
        "git grep --textconv pattern",
        "git cat-file --textconv HEAD:a",
        "git cat-file --filters HEAD:a",
        "git cat-file --batch",
        "git cat-file blob HEAD:a",
        "git reflog expire --all",
        "git reflog delete HEAD@{1}",
        "git remote set-url origin x",
        "git remote add x y",
        "git remote get-url origin; git push",
        "git branch --format=x newbranch",
        "git branch --format x",
        "git=1; git commit -m x",
        "git ,commit",
        "git log --output=x",
    ],
)
def test_write_and_program_forms_of_approved_commands_still_blocked(command):
    assert decide(command)[0] is False


# `git rev-list` only walks and prints commit ids and counts (ahead/behind checks). Allowed at Swamy's request on
# 1 November 2026 after the Copilot repository inventory was denied for using it. Chained writes, the generic output
# and program-starting options, and the global options that run programs stay blocked.
@pytest.mark.parametrize(
    "command",
    [
        "git rev-list --count HEAD",
        "git rev-list --left-right --count origin/main...HEAD",
        "git rev-list --count origin/main..HEAD",
        "git rev-list HEAD..origin/main --count",
        "git rev-list --max-count=5 --oneline HEAD",
        "git rev-list --parents -n 1 HEAD",
        "git --no-pager rev-list --count HEAD",
        "git.exe rev-list --count HEAD",
        "git rev-list --count HEAD; git status --short",
        "git branch --show-current; git rev-list --left-right --count origin/main...HEAD; git status -sb",
    ],
)
def test_rev_list_read_only_forms_allowed(command):
    assert decide(command)[0] is True


@pytest.mark.parametrize(
    "command",
    [
        "git rev-list --count HEAD; git push",
        "git rev-list --count HEAD && git commit -m x",
        "git rev-list --count HEAD | git update-ref refs/heads/main HEAD",
        "git rev-list --output=foo HEAD",
        "git rev-list --output foo HEAD",
        "git rev-list --textconv HEAD",
        "git rev-list --ext-diff HEAD",
        "git -c core.pager=evil rev-list --count HEAD",
        "git --config-env=core.pager=PAGER rev-list --count HEAD",
        "git -C . rev-list --count HEAD; git tag v1",
        "GIT_PAGER=evil git rev-list --count HEAD",
    ],
)
def test_rev_list_writes_and_unsafe_forms_blocked(command):
    assert decide(command)[0] is False


# Branch patterns, allowed at Swamy's request on 9 November 2026 so one read-only command can check every repo. With a
# pattern "you must use --list; otherwise the command may be interpreted as branch creation" (git-scm.com git-branch,
# 2.56.0, read 9 November 2026), so a pattern passes only after the long --list. `git -C <repo>` before a read-only
# command already passed; these cases pin it down.
@pytest.mark.parametrize(
    "command",
    [
        "git branch --list swamy/*",
        "git branch --list 'swamy/*'",
        'git branch --list "swamy/*"',
        "git -C C:/work/repo branch --list 'swamy/*'",
        "git branch -a --list 'swamy/*'",
        "git branch --list -v 'swamy/*' main",
        "git branch --list --format=%(refname:short) 'swamy/*'",
        "git -C C:/work/repo status --short",
        "git -C C:/work/repo branch --show-current",
        "git -C C:/work/repo log --oneline -3",
    ],
)
def test_branch_patterns_after_list_and_read_only_dash_c_allowed(command):
    assert decide(command)[0] is True


@pytest.mark.parametrize(
    "command",
    [
        "git branch swamy/x",
        "git branch -a swamy/x",
        "git branch -r origin/x",
        "git branch -l 'swamy/*'",
        "git branch --list -d swamy/x",
        "git branch --list -D swamy/x",
        "git branch --list -m swamy/x swamy/y",
        "git branch --list -c swamy/x swamy/y",
        "git branch --list -f swamy/x",
        "git branch --list --set-upstream-to=origin/main swamy/x",
        "git branch --list --edit-description swamy/x",
        "git branch --list -- swamy/x",
        "git branch --list 'swamy/*'; git push",
        "git branch --list $(git commit -m x)",
        "git -C C:/work/repo branch swamy/x",
        "git -C C:/work/repo fetch",
    ],
)
def test_branch_patterns_without_list_or_with_write_options_blocked(command):
    assert decide(command)[0] is False
