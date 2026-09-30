import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from .conftest import git

WORKTREE = ".worktrees/feat"


def add_worktree(repo: Path, *config: str) -> Path:
    git(repo, *config, "worktree", "add", "-q", WORKTREE, "-b", "feat")
    return repo / WORKTREE


def share(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    script = cwd / ".githooks/worktree_share.py"
    return subprocess.run([sys.executable, str(script), *args], cwd=cwd, capture_output=True, text=True, check=False)


def test_worktree_add_links_artifacts_and_copies_env(repo: Path) -> None:
    wt = add_worktree(repo)
    assert (wt / "docs/superpowers").is_symlink()
    assert (wt / "docs/superpowers").resolve() == (repo / "docs/superpowers").resolve()
    assert (wt / ".superpowers").is_symlink()
    assert (repo / ".superpowers").is_dir()
    assert (wt / "backend/.env").read_text() == "DEV_API_KEY=dev-1234\n"
    assert stat.S_IMODE((wt / "backend/.env").stat().st_mode) == 0o600
    assert git(wt, "status", "--porcelain", "--untracked-files=all") == ""


def test_link_is_idempotent_and_keeps_worktree_env(repo: Path) -> None:
    wt = add_worktree(repo)
    (wt / "backend/.env").write_text("DEV_API_KEY=changed-in-worktree\n")
    assert share(wt, "link").returncode == 0
    assert (wt / "backend/.env").read_text() == "DEV_API_KEY=changed-in-worktree\n"
    assert (wt / "docs/superpowers").is_symlink()


def test_real_directory_is_merged_then_linked(repo: Path) -> None:
    wt = add_worktree(repo, "-c", "core.hooksPath=/dev/null")
    specs = wt / "docs/superpowers/specs"
    specs.mkdir(parents=True)
    (specs / "spec.md").write_text("worktree edit\n")
    (specs / "new.md").write_text("new in worktree\n")
    assert share(wt, "link").returncode == 0
    assert (wt / "docs/superpowers").is_symlink()
    assert (repo / "docs/superpowers/specs/spec.md").read_text() == "main spec\n"
    assert (repo / "docs/superpowers/specs/spec.md.from-feat").read_text() == "worktree edit\n"
    assert (repo / "docs/superpowers/specs/new.md").read_text() == "new in worktree\n"


def test_rescue_copies_real_directories_and_leaves_env_alone(repo: Path) -> None:
    wt = add_worktree(repo, "-c", "core.hooksPath=/dev/null")
    (wt / ".superpowers/sdd").mkdir(parents=True)
    (wt / ".superpowers/sdd/progress.md").write_text("ledger\n")
    (wt / "backend").mkdir(exist_ok=True)
    (wt / "backend/.env").write_text("DEV_API_KEY=worktree-only\n")
    assert share(repo, "rescue", str(wt)).returncode == 0
    assert (repo / ".superpowers/sdd/progress.md").read_text() == "ledger\n"
    assert (repo / "backend/.env").read_text() == "DEV_API_KEY=dev-1234\n"


def test_rescue_ignores_main_worktree_and_missing_paths(repo: Path) -> None:
    assert share(repo, "rescue", str(repo)).returncode == 0
    assert share(repo, "rescue", str(repo / "nope")).returncode == 0


def test_superpowers_style_removal_keeps_the_plan(repo: Path) -> None:
    wt = add_worktree(repo)
    (wt / "docs/superpowers/plans").mkdir(parents=True)
    (wt / "docs/superpowers/plans/plan.md").write_text("plan written in worktree\n")
    git(repo, "worktree", "remove", WORKTREE)
    assert not wt.exists()
    assert (repo / "docs/superpowers/plans/plan.md").read_text() == "plan written in worktree\n"


def test_main_checkout_is_untouched(repo: Path) -> None:
    git(repo, "checkout", "-q", "-b", "other")
    assert not (repo / "docs/superpowers").is_symlink()
    assert os.listdir(repo / "docs/superpowers") == ["specs"]


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def test_ancestor_symlink_into_main_is_left_alone(repo: Path) -> None:
    wt = add_worktree(repo, "-c", "core.hooksPath=/dev/null")
    (wt / "docs").symlink_to(repo / "docs", target_is_directory=True)
    assert share(wt, "link").returncode == 0
    assert not (repo / "docs/superpowers").is_symlink()
    assert (repo / "docs/superpowers/specs/spec.md").read_text() == "main spec\n"


def test_case_variant_ancestor_symlink_into_main_is_left_alone(repo: Path) -> None:
    if not (repo / "DOCS").exists():
        pytest.skip("대소문자를 구분하는 파일시스템")
    wt = add_worktree(repo, "-c", "core.hooksPath=/dev/null")
    (wt / "docs").symlink_to(Path("../../DOCS"), target_is_directory=True)
    assert share(wt, "link").returncode == 0
    assert not (repo / "docs/superpowers").is_symlink()
    assert (repo / "docs/superpowers/specs/spec.md").read_text() == "main spec\n"


def test_directory_outside_the_worktree_is_never_deleted(repo: Path) -> None:
    wt = add_worktree(repo, "-c", "core.hooksPath=/dev/null")
    (repo / "elsewhere/superpowers").mkdir(parents=True)
    (repo / "elsewhere/superpowers/keep.md").write_text("keep\n")
    (wt / "docs").symlink_to(repo / "elsewhere", target_is_directory=True)
    result = share(wt, "link")
    assert result.returncode == 0
    assert "워크트리 밖" in result.stderr
    assert (repo / "elsewhere/superpowers/keep.md").read_text() == "keep\n"


def test_one_failing_entry_does_not_stop_the_others(repo: Path) -> None:
    wt = add_worktree(repo, "-c", "core.hooksPath=/dev/null")
    (wt / "docs").write_text("a file where a directory should be\n")
    result = share(wt, "link")
    assert result.returncode == 0
    assert "docs/superpowers 링크 실패" in result.stderr
    assert (wt / ".superpowers").is_symlink()
    assert (wt / "backend/.env").read_text() == "DEV_API_KEY=dev-1234\n"


def test_worktree_add_succeeds_even_when_link_fails(repo: Path) -> None:
    (repo / ".superpowers").write_text("a file where a directory should be\n")
    wt = add_worktree(repo)
    assert (wt / "docs/superpowers").is_symlink()


def test_worktree_of_a_commit_without_githooks_still_gets_links(repo: Path) -> None:
    old = git(repo, "commit-tree", EMPTY_TREE, "-m", "pre-harness").strip()
    git(repo, "worktree", "add", "-q", "--detach", ".worktrees/old", old)
    assert (repo / ".worktrees/old/docs/superpowers").is_symlink()


def test_rescue_failure_exits_1(repo: Path) -> None:
    wt = add_worktree(repo, "-c", "core.hooksPath=/dev/null")
    (wt / ".superpowers/sdd").mkdir(parents=True)
    (wt / ".superpowers/sdd/progress.md").write_text("ledger\n")
    (repo / ".superpowers").write_text("a file where a directory should be\n")
    result = share(repo, "rescue", str(wt))
    assert result.returncode == 1
    assert "rescue 실패" in result.stderr


def test_rescue_ignores_an_inherited_git_dir(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wt = add_worktree(repo, "-c", "core.hooksPath=/dev/null")
    (wt / ".superpowers/sdd").mkdir(parents=True)
    (wt / ".superpowers/sdd/progress.md").write_text("ledger\n")
    monkeypatch.setenv("GIT_DIR", str(repo / ".git"))
    assert share(repo, "rescue", str(wt)).returncode == 0
    assert (repo / ".superpowers/sdd/progress.md").read_text() == "ledger\n"
