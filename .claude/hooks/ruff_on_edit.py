"""PostToolUse(Edit|Write) — 수정된 Python 파일을 ruff 로 정리하고, 남은 위반을 Claude 에게 되돌린다."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
LINTED_DIRS = (Path("backend"), Path(".claude/hooks"), Path(".githooks"))


def should_lint(path: Path, root: Path = ROOT) -> bool:
    if path.suffix != ".py":
        return False
    try:
        relative = path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return any(relative.parts[: len(d.parts)] == d.parts for d in LINTED_DIRS)


def main() -> int:
    data = json.load(sys.stdin)
    raw = data.get("tool_input", {}).get("file_path")
    if not isinstance(raw, str):
        return 0
    path = Path(raw)
    if not path.exists() or not should_lint(path):
        return 0
    ruff = ["uv", "run", "--directory", str(BACKEND), "ruff"]
    config = ["--config", str(BACKEND / "pyproject.toml")]
    subprocess.run([*ruff, "format", *config, str(path)], capture_output=True, check=False)
    # 편집 도중에는 미사용 import(F401)를 보지 않는다. 다음 편집에서 쓸 import 를 지우지 않도록.
    # 남은 미사용 import 는 Stop 의 make check 가 잡는다.
    check = subprocess.run(
        [*ruff, "check", "--fix", "--ignore", "F401", *config, str(path)], capture_output=True, text=True, check=False
    )
    if check.returncode != 0:
        sys.stderr.write(f"ruff 위반이 남아 있다 — 고친 뒤 계속하라:\n{check.stdout}{check.stderr}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
