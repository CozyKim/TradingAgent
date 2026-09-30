# AGENTS.md

토스증권 API 로 주문을 내는 LangGraph 멀티에이전트 트레이딩 시스템이다. 백엔드는 `backend/` 의 uv 프로젝트이고, 패키지는 `backend/src/trading_agent/` 다. 지금은 `get_broker()` 가 dry-run broker 만 돌려주고, live(토스) broker 는 아직 구현되지 않았다.

## 파이프라인

analysis(market·social·news·fundamental) → discuss(bull·bear researcher, head researcher, trader, aggressive·conservative·neutral analyst) → decision(research manager, portfolio manager) → approval(사람 승인 interrupt) → execution(Broker)

- 노드는 그래프 state 로만 데이터를 주고받는다.
- 그래프 계약: `trading_agent.agent.graph.build_graph()` 는 컴파일하지 않은 `StateGraph` 를 돌려준다 — 아직 구현 전이라 CLI 는 "그래프 미구현" 으로 exit 2 한다. 컴파일과 checkpointer 선택은 실행하는 쪽(CLI, cron)이 한다. 그래프 입력은 `{"ticker": ..., "as_of": "YYYY-MM-DD"}` 다.

## 주문은 한 길로만 나간다

`OrderProposal` → approval 노드의 `grant()` → `ApprovedOrder` → execution 노드 → `get_broker().place()`

- `ApprovedOrder` 는 `grant()` 로만 만들어진다. 승인 내용에 묶인 HMAC 서명을 pyright strict 의 `reportPrivateUsage`(비공개 `_sign`)와 런타임 검사가 함께 지키므로, `dataclasses.replace` 로 승인된 제안·승인자·시각을 바꾸면 거부된다.
- 주문 수치는 `Decimal` 이다. LLM 출력 JSON 은 `json.loads(..., parse_float=Decimal, parse_int=Decimal)` 로 float·int 를 거치지 않고 파싱하고, `side` 는 `Side(값)` 으로 바꾼다 — `"hold"` 같은 값은 거기서 거부된다.
- live·dry-run 은 `current_mode()` 한 곳이 `TRADING_AGENT_MODE` 를 읽어 정하고, 기본값은 dry-run 이다.
- 모듈 경계의 기준은 `backend/pyproject.toml` 의 import-linter 계약이다. 경계를 바꿀 때는 계약부터 고친다.
- `backend/.env` 에는 dev·모의투자 설정만 둔다. live 자격 증명은 저장소 밖의 보관처에 둔다.

## 명령 — `backend/` 에서

- `make setup`: clone 마다 한 번. 의존성 설치와 git hook 등록(pre-commit 검사, 워크트리 공유).
- `make check`: ruff format·ruff·pyright strict·import-linter·pytest. Claude hook, pre-commit, CI 가 모두 이 명령을 부른다.
- `make fmt`: 포맷과 자동 수정.
- 단일 테스트: `uv run pytest tests/test_cli.py::test_run_writes_evidence_and_stops_at_interrupt`
- 검증 실행: `uv run trading-agent graph`, `uv run trading-agent run --ticker 005930 --as-of 2026-09-30`. 증거를 읽는 절차는 `.agents/skills/verify-run/SKILL.md`.

## 교정을 받으면

실수를 막을 계층을 강한 것부터 고른다: 구조·타입(틀린 코드가 써지지 않게) → lint 규칙·import 계약 → 이 문서·스킬. 교정에 대한 응답에는 막은 계층과 반영한 파일을 적는다. 이 문서나 스킬만 고쳤다면 더 강한 계층을 쓸 수 없었던 이유를 한 줄 남긴다.

나쁜 패턴이나 workaround 를 발견하면 lint 규칙이나 계약으로 확산부터 멈추고, 정리는 그다음에 한다. 에이전트는 코드베이스의 패턴을 복제하므로 코드베이스를 늘 복사해도 좋은 상태로 유지한다.

## 주석

설명 주석과 docstring 은 쓴다. 우회가 필요하면 원인을 고치고, 고칠 수 없는 외부 제약이면 그 이유를 설명 주석으로 남긴다. TODO·주석 처리된 코드·규칙 코드 없는 `noqa`·`type: ignore` 는 ruff 가 막는다 — 에이전트가 그런 표식을 우회의 선례로 복제하기 때문이다.

## 작업 산출물과 워크트리

- `docs/superpowers`, `.superpowers` 는 커밋하지 않는 작업 산출물이다. 워크트리에서는 main 을 가리키는 symlink 다.
- 워크트리를 만들면 main 의 `backend/.env` 가 복사된다. 둘 다 `.githooks/worktree_share.py` 가 처리한다.
- 이 프로젝트 고유의 작업 플레이북은 `.agents/skills/` 에 쌓는다.

## 프론트엔드

프론트엔드 동작은 Playwright end-to-end 테스트로 검증한다. `frontend/` 를 만드는 변경이 Playwright 설정, `make e2e`, CI job 을 함께 추가하고, e2e 테스트는 기능 단위 파일에 사용자 여정을 제목으로 쓴다.
