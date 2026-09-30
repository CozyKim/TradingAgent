import ast
import subprocess
from pathlib import Path

import pytest

from .conftest import REPO_ROOT

HOOK_SCRIPTS = sorted(
    path.relative_to(REPO_ROOT).as_posix()
    for directory in (".claude/hooks", ".githooks")
    for path in (REPO_ROOT / directory).glob("*.py")
)
SYSTEM_PYTHON = Path("/usr/bin/python3")


def test_every_hook_script_is_covered() -> None:
    assert {".claude/hooks/guard.py", ".githooks/worktree_share.py"} <= set(HOOK_SCRIPTS)


@pytest.mark.parametrize("relative", HOOK_SCRIPTS)
def test_hook_scripts_parse_as_python39(relative: str) -> None:
    """hook 은 PATH 의 python3 로 돈다. 3.9 에서 import 가 깨지면 가드가 exit 1 로 조용히 꺼진다."""
    source = (REPO_ROOT / relative).read_text()
    ast.parse(source, feature_version=(3, 9))
    assert "from __future__ import annotations" in source


@pytest.mark.skipif(not SYSTEM_PYTHON.exists(), reason="시스템 python3 가 없다")
@pytest.mark.parametrize("relative", HOOK_SCRIPTS)
def test_hook_scripts_load_under_system_python(relative: str) -> None:
    script = str(REPO_ROOT / relative)
    result = subprocess.run(
        [str(SYSTEM_PYTHON), "-c", f"import runpy; runpy.run_path({script!r}, run_name='probe')"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
