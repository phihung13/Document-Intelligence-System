from __future__ import annotations

import json
from json import JSONDecodeError


def extract_json_object(content: str) -> dict:
    try:
        return json.loads(content)
    except JSONDecodeError:
        start = content.find("{")
        end = content.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        candidate = content[start : end + 1]
        return json.loads(candidate)
