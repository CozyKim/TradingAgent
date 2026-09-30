import importlib
import pkgutil

import trading_agent


def test_every_module_imports() -> None:
    names = [m.name for m in pkgutil.walk_packages(trading_agent.__path__, prefix="trading_agent.")]
    assert "trading_agent.agent.node.discuss.bear_researcher" in names
    for name in names:
        importlib.import_module(name)
