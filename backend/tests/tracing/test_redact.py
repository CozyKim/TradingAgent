import json

from trading_agent.tracing.redact import MASK, Redactor


def test_masks_values_of_secret_named_variables() -> None:
    redact = Redactor({"TOSS_APP_KEY": "key-1234", "OPENAI_API_TOKEN": "tok-5678", "HOME": "/Users/kjh"})
    assert redact("a key-1234 b tok-5678 c /Users/kjh") == f"a {MASK} b {MASK} c /Users/kjh"


def test_ignores_short_values() -> None:
    assert Redactor({"X_KEY": "abc"})("abc") == "abc"


def test_masks_json_escaped_form() -> None:
    secret = 'pa"ss\\word-9'
    text = json.dumps({"prompt": f"use {secret}"})
    assert secret not in json.loads(Redactor({"DB_PASSWORD": secret})(text))["prompt"]


def test_masks_non_ascii_secret_in_json() -> None:
    secret = "비밀값-1234"
    redacted = Redactor({"APP_SECRET": secret})(json.dumps({"v": secret}, ensure_ascii=False))
    assert secret not in redacted
    assert MASK in redacted
