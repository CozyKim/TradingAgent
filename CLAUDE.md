# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

## Claude Code 하네스

`.claude/settings.json` 의 hook 이 아래를 강제한다. hook 이 막으면 메시지가 가리키는 원인을 고친다.

- PostToolUse: `backend/`·`.claude/hooks/`·`.githooks/` 의 Python 파일을 고치면 ruff 가 바로 정리하고, 남은 위반을 돌려준다. 편집 도중의 미사용 import 는 건드리지 않고 Stop 의 `make check` 가 잡는다.
- Stop: `backend/`·`.claude/hooks/`·`.githooks/` 에 커밋되지 않은 변경이 있으면 `make check` 가 통과해야 턴이 끝난다. 두 번 막힌 뒤 세 번째 실패에서는 사용자에게 경고만 보내고 종료되므로, 두 번째로 막히면 종료 전에 `make -C backend check` 를 직접 돌리고 여전히 실패하면 그 상태를 응답에 적는다.
- PreToolUse(Bash): live 모드 실행과 `.env`·`.env.*`(`.env.example` 제외) 접근을 막는다. `git worktree remove` 는 대상 경로를 명령에 그대로 적고 그 경로가 존재하는 디렉터리일 때만 허용하며, 실행 전에 산출물을 main 으로 구출한다. 가드는 명령 텍스트를 보므로, 커밋 메시지나 검색어에 이런 경로·문구가 들어가면 `git commit -F <파일>` 이나 Grep 도구를 쓴다.
- hook 은 설정 파일을 고치는 즉시 이 세션에도 적용된다.
