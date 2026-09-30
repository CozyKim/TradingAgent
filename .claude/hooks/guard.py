"""PreToolUse(Bash) 가드 — live 주문 모드와 .env 접근을 막고, 워크트리 삭제 전에 산출물을 main 으로 구출한다."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

LIVE_MODE = re.compile(r"TRADING_AGENT_MODE\s*=\s*[\"']?live\b")
ENV_FILE = re.compile(r"(?:^|[\s/=<>|;&\"'(,{])\.env(?:\.(?!example(?:$|[^\w.-]))[\w.-]+)?(?=$|[\s\"';|&<>)*?,{}\[\]])")
REMOVE_MENTION = re.compile(r"\bgit\b[\s\S]*?\bworktree\s+remove\b")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
PUNCTUATION = "();<>|&\n"
SEPARATOR_CHARS = frozenset("();|&\n")
WORKTREE_SHARE = Path(__file__).resolve().parents[2] / ".githooks" / "worktree_share.py"
LIVE_REASON = "live 주문 모드(TRADING_AGENT_MODE=live)는 에이전트가 실행하지 않는다. 사람이 직접 실행한다."
ENV_REASON = ".env 파일은 에이전트가 읽거나 쓰지 않는다. 필요한 키 이름은 .env.example 을 본다."
REMOVE_REASON = (
    "git worktree remove 는 산출물 구출을 거쳐야 한다. 실제 워크트리 디렉터리 경로를 "
    "한 줄짜리 git worktree remove 명령에 직접 적어 다시 실행한다 (셸 변수와 'cd -' 는 가드가 따라가지 못한다)."
)
MENTION_REASON = (
    "명령 텍스트에 git … worktree remove 문구가 있어 가드가 삭제 명령으로 볼 수 있다. 삭제가 아니라 그 문구를 "
    "쓰는 중이면 커밋 메시지는 Write 도구로 파일에 써서 git commit -F <파일> 로, 검색은 Grep 도구로, "
    "파일 내용은 Write·Edit 도구로 다룬다."
)


def blocked_reason(command: str) -> str | None:
    if LIVE_MODE.search(command):
        return LIVE_REASON
    if ENV_FILE.search(command):
        return ENV_REASON
    return None


def _segments(command: str) -> list[list[str]]:
    """명령을 &&·||·;·|·&·괄호·줄바꿈 기준으로 나눈다. 따옴표 안의 줄바꿈은 토큰에 남는다."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=PUNCTUATION)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    segments: list[list[str]] = [[]]
    try:
        for token in lexer:
            if token and set(token) <= SEPARATOR_CHARS:
                segments.append([])
            else:
                segments[-1].append(token)
    except ValueError:
        return []
    return [segment for segment in segments if segment]


def worktree_remove_targets(command: str, cwd: Path) -> list[Path]:
    """`git [전역 옵션] worktree remove [옵션] <path>` 의 대상 경로를 앞선 cd 를 따라가며 찾는다."""
    targets: list[Path] = []
    here = cwd
    for tokens in _segments(command):
        while tokens and ASSIGNMENT.match(tokens[0]):
            tokens = tokens[1:]
        if not tokens:
            continue
        if tokens[0] == "cd" and len(tokens) > 1:
            here = (here / os.path.expanduser(tokens[1])).resolve()
            continue
        if tokens[0] != "git":
            continue
        base, rest = here, tokens[1:]
        while rest and rest[0].startswith("-"):
            if rest[0] in ("-C", "-c") and len(rest) >= 2:
                if rest[0] == "-C":
                    base = (base / os.path.expanduser(rest[1])).resolve()
                rest = rest[2:]
            else:
                rest = rest[1:]
        if rest[:2] != ["worktree", "remove"]:
            continue
        paths = [token for token in rest[2:] if not token.startswith("-")]
        if paths:
            targets.append((base / os.path.expanduser(paths[0])).resolve())
    return targets


def removal_plan(command: str, cwd: Path) -> tuple[list[Path], str | None]:
    """구출할 워크트리 목록과 차단 사유.

    삭제 명령의 대상이 실제 디렉터리가 아니면 막는다. 삭제 명령은 없는데 문구만 보이면 다른 안내로 막는다.
    """
    targets = worktree_remove_targets(command, cwd)
    if targets and not all(target.is_dir() for target in targets):
        return targets, REMOVE_REASON
    if not targets and REMOVE_MENTION.search(command):
        return targets, MENTION_REASON
    return targets, None


def main() -> int:
    data = json.load(sys.stdin)
    command = str(data.get("tool_input", {}).get("command", ""))
    reason = blocked_reason(command)
    if reason is not None:
        sys.stderr.write(reason + "\n")
        return 2
    cwd = Path(str(data.get("cwd") or Path.cwd()))
    targets, reason = removal_plan(command, cwd)
    if reason is not None:
        sys.stderr.write(reason + "\n")
        return 2
    for target in targets:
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
