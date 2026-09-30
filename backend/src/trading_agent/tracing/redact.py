"""trace 에 쓰기 직전 비밀 환경변수 값을 가린다."""

import json
import os
import re
from collections.abc import Mapping

SECRET_NAME = re.compile(r"(_KEY|_SECRET|_TOKEN|_PASSWORD)$")
MIN_SECRET_LENGTH = 4
MASK = "***"


class Redactor:
    """이름이 *_KEY·*_SECRET·*_TOKEN·*_PASSWORD 인 환경변수의 값을 MASK 로 바꾼다.

    문자열 하나에 쓴다. 그 문자열이 JSON 이나 repr 을 품고 있을 수 있어 이스케이프된 형태도 함께 가린다.
    """

    def __init__(self, env: Mapping[str, str] | None = None) -> None:
        source = os.environ if env is None else env
        variants: set[str] = set()
        for name, value in source.items():
            if SECRET_NAME.search(name.upper()) and len(value) >= MIN_SECRET_LENGTH:
                variants.add(value)
                variants.add(json.dumps(value)[1:-1])
                variants.add(json.dumps(value, ensure_ascii=False)[1:-1])
                variants.add(repr(value)[1:-1])
        self._variants = sorted(variants, key=len, reverse=True)

    def __call__(self, text: str) -> str:
        for variant in self._variants:
            text = text.replace(variant, MASK)
        return text
