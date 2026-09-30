from pathlib import Path
from types import ModuleType


def test_unchanged_backend_passes(stop_check: ModuleType) -> None:
    decision = stop_check.decide(changed=False, check_passed=False, previous_blocks=2, output="")
    assert (decision.exit_code, decision.blocks) == (0, 0)


def test_passing_check_resets_counter(stop_check: ModuleType) -> None:
    decision = stop_check.decide(changed=True, check_passed=True, previous_blocks=2, output="")
    assert (decision.exit_code, decision.blocks) == (0, 0)


def test_failing_check_blocks_with_output_tail(stop_check: ModuleType) -> None:
    output = "\n".join(f"line {i}" for i in range(200))
    decision = stop_check.decide(changed=True, check_passed=False, previous_blocks=0, output=output)
    assert (decision.exit_code, decision.blocks) == (2, 1)
    assert "line 199" in decision.message
    assert "line 100" not in decision.message


def test_circuit_breaker_allows_stop_with_warning(stop_check: ModuleType) -> None:
    decision = stop_check.decide(
        changed=True, check_passed=False, previous_blocks=stop_check.MAX_BLOCKS - 1, output="boom"
    )
    assert (decision.exit_code, decision.blocks) == (0, 0)
    assert "연속 실패" in decision.message


def test_counter_path_is_sanitized(stop_check: ModuleType) -> None:
    assert stop_check.counter_path("../../etc/passwd").name == "etcpasswd.count"


def test_gated_changes_cover_backend_and_hook_scripts(stop_check: ModuleType, repo: Path) -> None:
    assert stop_check.gated_changes(repo) is False
    (repo / "README.md").write_text("docs only\n")
    assert stop_check.gated_changes(repo) is False
    for relative in ("backend/x.py", ".claude/hooks/x.py", ".githooks/x.py"):
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x = 1\n")
        assert stop_check.gated_changes(repo) is True, relative
        path.unlink()
