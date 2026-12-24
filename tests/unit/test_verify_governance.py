import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from verify_governance import check_settings, copilot_hook_entry, hook_entry, main, run_checks, scan_secrets

ROOT = Path(__file__).resolve().parents[2]
SKIP = shutil.ignore_patterns(
    ".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", ".superpowers", ".env", ".ai-private"
)


@pytest.fixture
def repo(tmp_path):
    target = tmp_path / "repo"
    shutil.copytree(ROOT, target, ignore=SKIP)
    subprocess.run(["git", "init", "-q"], cwd=target, check=True)
    return target


def edit_settings(repo, change):
    path = repo / ".claude/settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def only_error(repo, *fragments):
    errors = run_checks(repo)
    assert len(errors) == 1, errors
    for fragment in fragments:
        assert fragment in errors[0]


def test_clean_copy_passes(repo, capsys):
    assert run_checks(repo) == []
    assert main(["--root", str(repo)]) == 0
    assert "OK" in capsys.readouterr().out


def test_missing_deny_rule(repo):
    edit_settings(repo, lambda data: data["permissions"]["deny"].remove("Edit(uv.lock)"))
    only_error(repo, "Edit(uv.lock)")


@pytest.mark.parametrize("rule", ["Read(.env)", "Read(.env.*)", "Read(.ai-private/**)"])
def test_missing_secret_read_rule(repo: Path, rule: str) -> None:
    edit_settings(repo, lambda data: data["permissions"]["deny"].remove(rule))
    only_error(repo, rule)


@pytest.mark.parametrize(
    ("name", "ignored"),
    [
        (".env", True),
        (".env.local", True),
        (".env.production", True),
        ("projects/app/.env.local", True),
        (".env.example", False),
    ],
)
def test_env_files_are_ignored_except_the_template(repo: Path, name: str, ignored: bool) -> None:
    result = subprocess.run(["git", "check-ignore", "-q", name], cwd=repo, check=False)
    assert (result.returncode == 0) is ignored


def test_missing_hook(repo):
    edit_settings(repo, lambda data: data.pop("hooks"))
    only_error(repo, "PreToolUse")


@pytest.mark.parametrize("name", [".github/hooks/git-guard.json", ".vscode/settings.json", ".claude/settings.json"])
def test_invalid_configuration_shape(repo: Path, name: str) -> None:
    (repo / name).write_text("[]", encoding="utf-8")
    only_error(repo, name)


def test_copilot_missing_edit_guard(repo: Path) -> None:
    path = repo / ".github/hooks/git-guard.json"
    path.write_text(path.read_text(encoding="utf-8").replace(" --any-tool", ""), encoding="utf-8")
    only_error(repo, "git-guard.json", "PreToolUse")


def test_terminal_approval_changed(repo: Path) -> None:
    path = repo / ".vscode/settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rules = data["chat.tools.terminal.autoApprove"]
    rules[next(iter(rules))] = True
    path.write_text(json.dumps(data), encoding="utf-8")
    only_error(repo, "settings.json", "autoApprove")


@pytest.mark.parametrize("client", ["claude", "copilot"])
def test_hook_launcher(client: str, tmp_path: Path) -> None:
    """Pass requests on stdin to the verified launcher; never execute a payload."""
    assert check_settings(ROOT) == []
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git/HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    entry = hook_entry()["hooks"][0] if client == "claude" else copilot_hook_entry()
    if os.name == "nt":
        launcher = ["pwsh", "-NoProfile", "-NonInteractive", "-Command", entry["powershell"]]
    else:
        launcher = ["sh", "-c", entry["command"]]
    for tool, args, expected in (
        ("Bash", {"command": "git status"}, 0),
        ("Bash", {"command": "git commit -m synthetic"}, 2),
        ("Edit", {"file_path": str(tmp_path / "protected.txt")}, 2),
    ):
        payload = (
            {"tool_name": tool, "tool_input": args}
            if client == "claude"
            else {"toolName": tool.lower(), "toolArgs": json.dumps(args)}
        )
        result = subprocess.run(
            launcher,
            cwd=ROOT,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(ROOT)},
            input=json.dumps({**payload, "cwd": str(ROOT)}),
            text=True,
            capture_output=True,
            timeout=30,
        )
        assert result.returncode == expected, (client, tool, result.stderr)
    assert not (tmp_path / "protected.txt").exists()


def test_stale_generated_file(repo):
    with (repo / ".github/copilot-instructions.md").open("a", encoding="utf-8") as handle:
        handle.write("drift\n")
    only_error(repo, "copilot-instructions.md")


def test_agents_over_budget(repo):
    agents = repo / "AGENTS.md"
    text = agents.read_text(encoding="utf-8")
    agents.write_text(text + "x\n" * (131 - len(text.splitlines())), encoding="utf-8")
    only_error(repo, "AGENTS.md has 131 lines")


def test_broken_link(repo):
    with (repo / "AGENTS.md").open("a", encoding="utf-8") as handle:
        handle.write("[gone](docs/nope.md)\n")
    only_error(repo, "broken link to docs/nope.md")


def test_non_utf8_markdown(repo):
    (repo / "bad.md").write_bytes(b"# caf\xe9\n")
    only_error(repo, "bad.md")


def test_secret_reported_by_position_only(repo):
    key = "sk-" + "proj-" + "A" * 40
    (repo / "notes.txt").write_text(f"token = {key}\n", encoding="utf-8")
    assert scan_secrets(repo) == ["notes.txt:1: possible API key"]
    assert key not in "".join(run_checks(repo))


def test_ignored_env_file_is_not_read(repo):
    (repo / ".env").write_text("OPENAI_API_KEY=" + "sk-" + "A" * 40 + "\n", encoding="utf-8")
    assert scan_secrets(repo) == []


def test_hyphenated_words_are_not_keys(repo):
    (repo / "notes.txt").write_text("see the task-management-and-orchestration-guide\n", encoding="utf-8")
    assert scan_secrets(repo) == []


def test_frontmatter_must_be_valid_yaml(repo):
    agent = repo / ".claude/agents/ci-verify.md"
    text = agent.read_text(encoding="utf-8")
    agent.write_text(text.replace("description: ", "description: Note: ", 1), encoding="utf-8")
    only_error(repo, "ci-verify.md", "quote")


def test_duplicate_agent_registration(repo: Path) -> None:
    duplicate = repo / ".github/agents/other.agent.md"
    duplicate.parent.mkdir(exist_ok=True)
    shutil.copyfile(repo / ".claude/agents/technical-review.md", duplicate)
    only_error(repo, "duplicate", "technical-review")
