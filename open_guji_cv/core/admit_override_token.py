# -*- coding: utf-8 -*-
"""书仓放行钩子 `<工作区>/admit_override.py` 的指纹键（引擎用；钩子本身见 `steps/book_override.py`）。

只给 char_decide、且书仓里有这个文件的册加键 `admit_override`＝`<脚本 sha256 前 12 位>.r<HOOK_REV>`；没有文件的册不写键，
指纹逐位不变。改了脚本、或 cv 喂给脚本的输入变了（`HOOK_REV` +1），只让有脚本的册从 char_decide 起过期。

过渡：2027-01-01 之前的产物没有这个键。`LEGACY_SHAS` 里的脚本从写进书仓起没改过、结果又不受 r2 影响（见各行依据），
没有键的旧条目按旧口径相符就算新鲜（跑批时就地改写）；脚本一改 sha 就不在表里，旧条目照常过期。不在表里的一律过期重算。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

OVERRIDE_FILENAME = "admit_override.py"
STEP_ID = "char_decide"
PAYLOAD_KEY = "admit_override"
#: cv 喂给脚本的输入的修订号。r1：ref／ref_hint／lib／ocr／box 实际全是空的；r2（2027-01-01）：真的读到了。
HOOK_REV = 2
#: 旧产物（没有键）可认等价的脚本 sha。
LEGACY_SHAS = frozenset({
    "b82fdd29ef63",     # 汉书 988g89tszv，12-30 起只有这一版；脚本自己读 align_ref，不靠 cv 喂的输入
})


def override_fingerprint(ws_root: str | Path | None) -> str:
    """`<ws_root>/admit_override.py` 的 sha256 前 12 位；没有文件给空串。"""
    if not ws_root:
        return ""
    p = Path(ws_root) / OVERRIDE_FILENAME
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()[:12] if p.is_file() else ""
    except OSError:
        return ""


def _sha() -> str:
    from .workspace import workspace_root
    return override_fingerprint(workspace_root())


def step_token(step_id: str) -> str | None:
    if step_id != STEP_ID:
        return None
    sha = _sha()
    return f"{sha}.r{HOOK_REV}" if sha else None


def legacy_ok(step_id: str) -> bool:
    """没有键的旧条目能不能按旧口径认。"""
    return step_id == STEP_ID and _sha() in LEGACY_SHAS
