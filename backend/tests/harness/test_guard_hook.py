import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from .conftest import REPO_ROOT, git

GUARD = REPO_ROOT / ".claude/hooks/guard.py"


def run_guard(command: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    payload = json.dumps({"tool_input": {"command": command}, "cwd": str(cwd)})
    return subprocess.run([sys.executable, str(GUARD)], input=payload, capture_output=True, text=True, check=False)


@pytest.mark.parametrize(
    "command",
    [
        "TRADING_AGENT_MODE=live uv run trading-agent run --ticker 005930 --as-of 2026-09-30",
        "export TRADING_AGENT_MODE='live'",
        'env TRADING_AGENT_MODE="live" make check',
    ],
)
def test_live_mode_is_blocked(guard: ModuleType, command: str) -> None:
    assert guard.blocked_reason(command) == guard.LIVE_REASON


@pytest.mark.parametrize(
    "command",
    [
        "cat backend/.env",
        "source .env",
        "cp .env.example .env",
        "echo X=1 >> backend/.env",
        "grep KEY '.env'",
        "cat .env*",
        "cat backend/.env.local",
        "cat .env.production",
        "cat backend/{.env,x}",
    ],
)
def test_env_file_is_blocked(guard: ModuleType, command: str) -> None:
    assert guard.blocked_reason(command) == guard.ENV_REASON


@pytest.mark.parametrize(
    "command",
    [
        "cat backend/.env.example",
        "ls -la",
        "direnv allow .envrc",
        "backend/.venv/bin/python -V",
        "echo $ENV",
        "TRADING_AGENT_MODE=dry-run uv run trading-agent run --ticker 005930 --as-of 2026-09-30",
        "grep -rn TRADING_AGENT_MODE src",
    ],
)
def test_ordinary_commands_pass(guard: ModuleType, command: str) -> None:
    assert guard.blocked_reason(command) is None


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git worktree remove .worktrees/a", ["/repo/.worktrees/a"]),
        ("cd /other && git worktree remove --force wt", ["/other/wt"]),
        ("git -C /repo2 worktree remove x; git worktree prune", ["/repo2/x"]),
        ("cd /other\ngit worktree remove wt", ["/other/wt"]),
        ("git worktree prune\ngit worktree remove x", ["/repo/x"]),
        ("git status # check\ngit worktree remove x", ["/repo/x"]),
        ("git --no-pager worktree remove x", ["/repo/x"]),
        ("GIT_TRACE=1 git worktree remove x", ["/repo/x"]),
        ("git worktree list", []),
        ('echo "git worktree remove x"', []),
    ],
)
def test_worktree_remove_targets(guard: ModuleType, command: str, expected: list[str]) -> None:
    assert guard.worktree_remove_targets(command, Path("/repo")) == [Path(p).resolve() for p in expected]


@pytest.mark.parametrize(
    "command",
    [
        'git worktree remove "$WT"',
        "cd - && git worktree remove wt",
        "git worktree remove gone",
        "git worktree 'remove' \"$WT\"",
    ],
)
def test_unresolved_worktree_removal_is_blocked(guard: ModuleType, tmp_path: Path, command: str) -> None:
    _, reason = guard.removal_plan(command, tmp_path)
    assert reason == guard.REMOVE_REASON


@pytest.mark.parametrize(
    "command",
    [
        'git commit -m "docs: git worktree remove 전 구출 안내"',
        'git grep "worktree remove"',
        "cat >> notes.md <<'EOF'\n작업 기록: git worktree remove 전에 구출한다\nEOF",
    ],
)
def test_mention_only_gets_its_own_reason(guard: ModuleType, tmp_path: Path, command: str) -> None:
    targets, reason = guard.removal_plan(command, tmp_path)
    assert (targets, reason) == ([], guard.MENTION_REASON)


def test_resolved_worktree_removal_is_allowed(guard: ModuleType, tmp_path: Path) -> None:
    (tmp_path / "wt").mkdir()
    assert guard.removal_plan("git worktree remove wt", tmp_path) == ([(tmp_path / "wt").resolve()], None)


def test_hook_exits_2_with_reason_on_stderr(tmp_path: Path) -> None:
    result = run_guard("TRADING_AGENT_MODE=live make check", tmp_path)
    assert result.returncode == 2
    assert "TRADING_AGENT_MODE=live" in result.stderr


def test_hook_rescues_before_worktree_removal(repo: Path) -> None:
    git(repo, "-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", ".worktrees/feat", "-b", "feat")
    plan = repo / ".worktrees/feat/docs/superpowers/plans/plan.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("worktree plan\n")
    assert run_guard("git worktree remove .worktrees/feat", repo).returncode == 0
    assert (repo / "docs/superpowers/plans/plan.md").read_text() == "worktree plan\n"


def test_hook_rescues_before_multi_line_worktree_removal(repo: Path) -> None:
    git(repo, "-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", ".worktrees/feat", "-b", "feat")
    plan = repo / ".worktrees/feat/docs/superpowers/plans/plan.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("worktree plan\n")
    assert run_guard("git status\ngit worktree remove .worktrees/feat", repo).returncode == 0
    assert (repo / "docs/superpowers/plans/plan.md").read_text() == "worktree plan\n"


def test_hook_blocks_removal_when_rescue_fails(repo: Path) -> None:
    git(repo, "-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", ".worktrees/feat", "-b", "feat")
    (repo / ".worktrees/feat/.superpowers/sdd").mkdir(parents=True)
    (repo / ".worktrees/feat/.superpowers/sdd/progress.md").write_text("ledger\n")
    (repo / ".superpowers").write_text("a file where a directory should be\n")
    result = run_guard(f"git worktree remove {repo / '.worktrees/feat'}", repo)
    assert result.returncode == 2
    assert "구출에 실패" in result.stderr
