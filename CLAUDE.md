# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

## Claude Code 하네스

`.claude/settings.json` 의 hook 이 아래를 강제한다. hook 이 막으면 메시지가 가리키는 원인을 고친다.

- PostToolUse: `backend/`·`.claude/hooks/`·`.githooks/` 의 Python 파일을 고치면 ruff 가 바로 정리하고, 남은 위반을 돌려준다. 편집 도중의 미사용 import 는 건드리지 않고 Stop 의 `make check` 가 잡는다.
- Stop: `backend/` 에 변경이 있으면 `make check` 가 통과해야 턴이 끝난다. 3회 연속 실패하면 경고와 함께 종료가 허용된다 — 그때는 실패 상태를 사용자에게 그대로 보고한다.
- PreToolUse(Bash): live 모드 실행과 `.env`·`.env.*` 접근을 막는다. `git worktree remove` 는 대상이 실제 워크트리 디렉터리로 확인될 때만 허용하고, 실행 전에 산출물을 main 으로 구출한다. 가드는 명령 텍스트를 보므로, 커밋 메시지나 검색어에 이런 경로·문구가 들어가면 `git commit -F <파일>` 이나 Grep 도구를 쓴다.
- hook 은 설정 파일을 고치는 즉시 이 세션에도 적용된다.
