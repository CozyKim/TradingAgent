.PHONY: setup fmt check

HARNESS := $(wildcard ../.claude/hooks ../.githooks)

setup:
	uv sync
	git config core.hooksPath .githooks

fmt:
	uv run ruff format . $(HARNESS)
	uv run ruff check --fix . $(HARNESS)

check:
	uv run ruff format --check . $(HARNESS)
	uv run ruff check . $(HARNESS)
	uv run pyright
	uv run lint-imports
	uv run pytest
