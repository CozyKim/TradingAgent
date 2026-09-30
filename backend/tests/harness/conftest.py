import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


def load_script(relative: str) -> ModuleType:
    path = REPO_ROOT / relative
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def guard() -> ModuleType:
    return load_script(".claude/hooks/guard.py")


@pytest.fixture
def stop_check() -> ModuleType:
    return load_script(".claude/hooks/stop_check.py")


@pytest.fixture
def ruff_on_edit() -> ModuleType:
    return load_script(".claude/hooks/ruff_on_edit.py")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """이 저장소의 git hook 과 worktree_share.py 를 담은 임시 main 저장소."""
    for key in [key for key in os.environ if key.startswith("GIT_")]:
        monkeypatch.delenv(key)  # git commit 이 pre-commit 에 넘기는 GIT_DIR·GIT_INDEX_FILE 등을 물려받지 않는다
    for key, value in {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }.items():
        monkeypatch.setenv(key, value)
    main = tmp_path / "main"
    (main / ".githooks").mkdir(parents=True)
    for name in ("post-checkout", "worktree_share.py"):
        target = main / ".githooks" / name
        target.write_bytes((REPO_ROOT / ".githooks" / name).read_bytes())
        target.chmod(0o755)
    (main / ".gitignore").write_text("docs/superpowers\n.superpowers\n.worktrees\n.env\n")
    git(main.parent, "-c", "init.defaultBranch=master", "init", "-q", str(main))
    git(main, "add", ".")
    git(main, "commit", "-q", "-m", "init")
    git(main, "config", "core.hooksPath", ".githooks")
    (main / "docs/superpowers/specs").mkdir(parents=True)
    (main / "docs/superpowers/specs/spec.md").write_text("main spec\n")
    (main / "backend").mkdir()
    (main / "backend/.env").write_text("DEV_API_KEY=dev-1234\n")
    (main / "backend/.env").chmod(0o600)
    return main
