"""「跟随」标的读法（clustering 与 eval 共用）。"""
from __future__ import annotations

import json
from typing import Any


def _truthy(v: Any) -> bool:
    return v is True or (isinstance(v, str) and v.strip().lower() == "true")


def evidence_follow(evidence: Any) -> bool:
    """准入证据带「跟随」标（`follow=true`，2026-12-25 CV0 定：跟随格的裁定不降级，但不当新刻例、不当考题）。"""
    if isinstance(evidence, (str, bytes)):
        try:
            evidence = json.loads(evidence)
        except ValueError:
            return False
    if not isinstance(evidence, dict):
        return False
    return _truthy(evidence.get("follow")) or _truthy((evidence.get("extra") or {}).get("follow") if isinstance(evidence.get("extra"), dict) else None)
