import dataclasses
import importlib
import inspect
import pkgutil
import typing

import trading_agent.agent.order as order_package


def _mentions_float(hint: object) -> bool:
    return hint is float or any(_mentions_float(arg) for arg in typing.get_args(hint))


def test_order_domain_dataclasses_have_no_float_fields() -> None:
    checked: list[str] = []
    for info in pkgutil.iter_modules(order_package.__path__, prefix=f"{order_package.__name__}."):
        module = importlib.import_module(info.name)
        for name, cls in inspect.getmembers(module, dataclasses.is_dataclass):
            if cls.__module__ != module.__name__:
                continue
            for field_name, hint in typing.get_type_hints(cls).items():
                assert not _mentions_float(hint), f"{name}.{field_name} 에 float 가 있다"
            checked.append(name)
    assert {"OrderProposal", "ApprovedOrder", "OrderReceipt"} <= set(checked)
