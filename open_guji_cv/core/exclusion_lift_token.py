# -*- coding: utf-8 -*-
"""排除失效名单的页指纹键（引擎用；名单格式与停规矩见 `clustering/exclusion_lift.py`）。只含失效格的页写键，其余 None，指纹逐位不变。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


def _page_of_id(iid: str) -> int | None:
    parts = str(iid).removeprefix("v2:").split(":")
    try:
        return int(parts[1]) if len(parts) >= 3 else None
    except ValueError:
        return None


def page_token(step_id: str, book_id: str, page: int, excl_path: str | Path | None, lift_rel: str = "exclusion_lift.json") -> str | None:
    """只 char_decide、只含失效格的页；文件缺／坏／过旧时不在这里报错（`status` 要能看），读不了的写 "unreadable" 让产物过期。"""
    if step_id != "char_decide" or not excl_path:
        return None
    p = Path(excl_path).with_name(lift_rel)
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        ids = sorted(f"{c.get('id')}|{c.get('u')}" for c in d.get("cells") or []
                     if isinstance(c, dict) and str(c.get("id", "")).startswith(f"{book_id}:") and _page_of_id(c["id"]) == page)
    except Exception:  # noqa: BLE001
        return "unreadable"
    if not ids:
        return None
    return hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()[:16]
