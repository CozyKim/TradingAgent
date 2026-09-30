import subprocess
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


def test_blanket_noqa_is_reported_but_specific_noqa_is_kept(ruff_on_edit: ModuleType, tmp_path: Path) -> None:
    blanket = tmp_path / "blanket.py"
    blanket.write_text("x = 1  # noqa\n")
    specific = tmp_path / "specific.py"
    specific.write_text("from os import path  # noqa: F401\n")
    blanket_check = subprocess.run(ruff_on_edit.ruff_commands(blanket)[1], capture_output=True, text=True, check=False)
    assert blanket_check.returncode != 0
    assert "PGH004" in blanket_check.stdout
    subprocess.run(ruff_on_edit.ruff_commands(specific)[1], capture_output=True, check=False)
    assert specific.read_text() == "from os import path  # noqa: F401\n"


def test_unused_import_is_left_for_the_stop_gate(ruff_on_edit: ModuleType, tmp_path: Path) -> None:
    fresh = tmp_path / "fresh.py"
    fresh.write_text("import json\n")
    result = subprocess.run(ruff_on_edit.ruff_commands(fresh)[1], capture_output=True, check=False)
    assert result.returncode == 0
    assert fresh.read_text() == "import json\n"
