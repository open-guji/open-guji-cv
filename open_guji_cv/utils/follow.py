"""「跟随」标的读法（clustering 与 eval 共用）。"""
from __future__ import annotations

import json
from typing import Any


#: 整簇批事件自带的展示标记 `payload.via`（CV4 12-25，guji-agent shape-family/family_flow.py）：cluster_shown、gold 算逐格人裁；
#: cluster_follow、cluster_unknown 不算（跟随格），不当新刻例、考题、金标。旧事件没有 via，照名单认，**没有 via 不等于跟随格**。
FOLLOW_VIA = ("cluster_follow", "cluster_unknown")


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
    if str(evidence.get("via") or "").strip() in FOLLOW_VIA:
        return True
    return _truthy(evidence.get("follow")) or _truthy((evidence.get("extra") or {}).get("follow") if isinstance(evidence.get("extra"), dict) else None)
