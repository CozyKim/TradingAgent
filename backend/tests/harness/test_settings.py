import json
import re

from .conftest import REPO_ROOT


def test_every_hook_command_points_to_an_existing_script() -> None:
    settings = json.loads((REPO_ROOT / ".claude/settings.json").read_text())
    commands = [
        hook["command"] for matchers in settings["hooks"].values() for matcher in matchers for hook in matcher["hooks"]
    ]
    assert len(commands) == 3
    for command in commands:
        match = re.search(r'"\$CLAUDE_PROJECT_DIR"(/\S+\.py)', command)
        assert match, command
        assert (REPO_ROOT / match.group(1).lstrip("/")).is_file(), command


def test_env_file_is_denied() -> None:
    deny = json.loads((REPO_ROOT / ".claude/settings.json").read_text())["permissions"]["deny"]
    assert {"Read(**/.env)", "Edit(**/.env)"} <= set(deny)
