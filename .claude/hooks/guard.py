"""PreToolUse(Bash) 가드 — live 주문 모드와 .env 접근을 막고, 워크트리 삭제 전에 산출물을 main 으로 구출한다."""

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

LIVE_MODE = re.compile(r"TRADING_AGENT_MODE\s*=\s*[\"']?live\b")
ENV_FILE = re.compile(r"(?:^|[\s/=<>|;&\"'(])\.env(?=$|[\s\"';|&<>)])")
OPERATORS = frozenset({"&&", "||", ";", "|", "&", "(", ")"})
WORKTREE_SHARE = Path(__file__).resolve().parents[2] / ".githooks" / "worktree_share.py"
LIVE_REASON = "live 주문 모드(TRADING_AGENT_MODE=live)는 에이전트가 실행하지 않는다. 사람이 직접 실행한다."
ENV_REASON = ".env 는 에이전트가 읽거나 쓰지 않는다. 필요한 키 이름은 .env.example 을 본다."


def blocked_reason(command: str) -> str | None:
    if LIVE_MODE.search(command):
        return LIVE_REASON
    if ENV_FILE.search(command):
        return ENV_REASON
    return None


def _segments(command: str) -> list[list[str]]:
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    segments: list[list[str]] = [[]]
    try:
        for token in lexer:
            if token in OPERATORS:
                segments.append([])
            else:
                segments[-1].append(token)
    except ValueError:
        return []
    return [segment for segment in segments if segment]


def worktree_remove_targets(command: str, cwd: Path) -> list[Path]:
    """`git [-C dir] worktree remove [옵션] <path>` 의 대상 경로를 앞선 cd 를 따라가며 찾는다."""
    targets: list[Path] = []
    here = cwd
    for tokens in _segments(command):
        if tokens[0] == "cd" and len(tokens) > 1:
            here = (here / os.path.expanduser(tokens[1])).resolve()
            continue
        if tokens[0] != "git":
            continue
        base, rest = here, tokens[1:]
        while len(rest) >= 2 and rest[0] in ("-C", "-c"):
            if rest[0] == "-C":
                base = (base / os.path.expanduser(rest[1])).resolve()
            rest = rest[2:]
        if rest[:2] != ["worktree", "remove"]:
            continue
        paths = [token for token in rest[2:] if not token.startswith("-")]
        if paths:
            targets.append((base / os.path.expanduser(paths[0])).resolve())
    return targets


def main() -> int:
    data = json.load(sys.stdin)
    command = str(data.get("tool_input", {}).get("command", ""))
    reason = blocked_reason(command)
    if reason is not None:
        sys.stderr.write(reason + "\n")
        return 2
    cwd = Path(str(data.get("cwd") or Path.cwd()))
    for target in worktree_remove_targets(command, cwd):
        rescue = subprocess.run(
            [sys.executable, str(WORKTREE_SHARE), "rescue", str(target)],
            capture_output=True,
            text=True,
            check=False,
        )
        if rescue.returncode != 0:
            sys.stderr.write(f"워크트리 산출물 구출에 실패해 삭제를 막았다: {target}\n{rescue.stderr}")
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
