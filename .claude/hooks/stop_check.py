"""Stop 게이트 — make check 가 검사하는 경로(backend, hook 스크립트)에 변경이 있으면 통과해야 턴을 끝낸다.

같은 세션에서 make check 가 MAX_BLOCKS 번 연속 실패하면, 그 전까지는 막고 MAX_BLOCKS 번째에는
무한 루프 대신 경고와 함께 종료를 허용한다.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAX_BLOCKS = 3
TAIL_LINES = 60
GATED_PATHS = ("backend", ".claude/hooks", ".githooks")


@dataclass(frozen=True)
class Decision:
    exit_code: int
    blocks: int
    message: str


def decide(*, changed: bool, check_passed: bool, previous_blocks: int, output: str) -> Decision:
    if not changed or check_passed:
        return Decision(0, 0, "")
    blocks = previous_blocks + 1
    if blocks >= MAX_BLOCKS:
        return Decision(
            0, 0, f"make check 가 {MAX_BLOCKS}회 연속 실패한 상태로 종료한다 — backend 검사 결과를 직접 확인하라."
        )
    tail = "\n".join(output.splitlines()[-TAIL_LINES:])
    return Decision(2, blocks, f"make -C backend check 실패 ({blocks}/{MAX_BLOCKS}). 고친 뒤 종료하라:\n{tail}")


def counter_path(session_id: str) -> Path:
    safe = "".join(c for c in session_id if c.isalnum() or c in "-_") or "unknown"
    return Path(tempfile.gettempdir()) / "trading-agent-stop-hook" / f"{safe}.count"


def read_blocks(counter: Path) -> int:
    """카운터가 없거나 깨져 있으면 0 으로 본다 — 게이트가 예외로 꺼지지 않게."""
    try:
        return int(counter.read_text())
    except (OSError, ValueError):
        return 0


def gated_changes(root: Path) -> bool:
    """make check 가 검사하는 경로에 커밋되지 않은 변경이 있는가."""
    status = subprocess.run(
        ["git", "status", "--porcelain", "--", *GATED_PATHS], cwd=root, capture_output=True, text=True, check=False
    )
    return bool(status.stdout.strip())


def main() -> int:
    data = json.load(sys.stdin)
    counter = counter_path(str(data.get("session_id", "")))
    changed = gated_changes(ROOT)
    check_passed, output = True, ""
    if changed:
        check = subprocess.run(
            ["make", "-C", "backend", "check"], cwd=ROOT, capture_output=True, text=True, check=False
        )
        check_passed, output = check.returncode == 0, check.stdout + check.stderr
    previous = read_blocks(counter)
    decision = decide(changed=changed, check_passed=check_passed, previous_blocks=previous, output=output)
    if decision.blocks:
        counter.parent.mkdir(parents=True, exist_ok=True)
        counter.write_text(str(decision.blocks))
    else:
        counter.unlink(missing_ok=True)
    if decision.exit_code == 2:
        sys.stderr.write(decision.message + "\n")
    elif decision.message:
        sys.stdout.write(json.dumps({"systemMessage": decision.message}, ensure_ascii=False))
    return decision.exit_code


if __name__ == "__main__":
    sys.exit(main())
