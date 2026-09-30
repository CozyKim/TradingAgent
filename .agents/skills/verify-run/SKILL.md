---
name: verify-run
description: 트레이딩 그래프를 dry-run 으로 실행해 증거(run 디렉터리)를 모으고 읽는다. 그래프·노드·주문 경로를 바꾼 뒤, 버그 리포트를 재현할 때, 과거 run 의 판단 근거("어제 왜 005930 매수를 제안했나")를 물을 때 쓴다.
---

# verify-run

증거는 `trading-agent` CLI 가 남기는 run 디렉터리다. 실행은 늘 이 CLI 로 한다 — 세션마다 같은 방식으로 실행해야 증거를 서로 비교할 수 있다.

## 새로 실행해서 확인할 때 (`backend/` 에서)

1. `uv run trading-agent graph` — 노드 구성과 노드별 docstring 을 보고 확인할 노드를 고른다.
2. `uv run trading-agent run --ticker <코드> --as-of <YYYY-MM-DD>` — 첫 줄에 run 디렉터리 경로가 나온다. exit 0 은 완료 또는 승인 대기, 1 은 노드 오류, 2 는 거부(live 모드, 그래프 미구현, 잘못된 입력)다.
3. 읽는 순서: `summary.json`(노드별 소요·LLM 호출·토큰·오류, interrupt 도달 여부) → `trace.jsonl` 에서 해당 노드의 이벤트 → 필요한 `payloads/NNNN.json` 원문 → `proposal.json`, `final_state.json`.

## 과거 run 의 판단 근거를 물을 때

기존 run 디렉터리를 읽어 답한다. `backend/runs/` 의 디렉터리 이름은 `<실행 시각 UTC %Y%m%dT%H%M%SZ>-<ticker>` 다 — 한국 시각 오전 9시 전에 한 실행은 UTC 로 전날이다. ticker 와 실행 시각으로 후보를 고르고 `final_state.json` 의 `as_of` 로 확인한 뒤, `proposal.json` 의 rationale → decision 노드의 `llm_call` payload → 그 입력이 된 토론·분석 노드의 payload 순서로 거슬러 올라간다.

## 완료 기준

보고에 run 디렉터리 경로와, 확인한 노드별 핵심 값(소요 ms, 토큰, 오류, 제안 내용)을 인용한다. 증거 경로가 없는 "동작합니다" 는 완료가 아니다.
