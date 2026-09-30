from pathlib import Path
from types import ModuleType

import pytest

from .conftest import REPO_ROOT


@pytest.mark.parametrize(
    ("relative", "expected"),
    [
        ("backend/src/trading_agent/cli.py", True),
        (".claude/hooks/guard.py", True),
        (".githooks/worktree_share.py", True),
        ("docs/superpowers/example.py", False),
        ("backend/README.md", False),
    ],
)
def test_should_lint(ruff_on_edit: ModuleType, relative: str, expected: bool) -> None:
    assert ruff_on_edit.should_lint(REPO_ROOT / relative) is expected


def test_files_outside_the_repo_are_ignored(ruff_on_edit: ModuleType, tmp_path: Path) -> None:
    assert ruff_on_edit.should_lint(tmp_path / "x.py") is False
