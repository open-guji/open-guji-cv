"""本页格→u、事件→u 的只读取法（2026-12-23，CV3）：摘自证／判「首位刻例是本格自己」用（`clustering.match.same_physical_cell`）。

只读身份账与事件日志，读不到一律返回空（调用方退回只按格号坐标认，与加这一层之前逐位相同）。
"""
from __future__ import annotations


def page_cell_uids(book: str, page: int, store) -> dict:
    """本页现行切分的 {格号: u}；没账、这页这次切分不在账里 → {}。"""
    try:
        from ..core.workspace import feedback_root
        from .rulings import UidLedger, page_cells_sha
        return dict(UidLedger(feedback_root()).lookup(book, page, page_cells_sha(book, page, store)))
    except Exception:       # noqa: BLE001 —— 读不到＝不认 u，不拦页
        return {}


_EVENT_U_MEMO: dict = {}


def event_uids() -> dict:
    """{事件号: u}：全部事件里带 `target.anchor.u`（整数）的。刻例证据里没写 u 时取来源事件的 u。"""
    try:
        from ..core.workspace import feedback_root
        from .events import EventLog, iter_events_readonly
        root = feedback_root()
        key = str(root)
        if key in _EVENT_U_MEMO:
            return _EVENT_U_MEMO[key]
        out = {}
        for e in iter_events_readonly(EventLog(root)):
            u = (getattr(e.target, "anchor", None) or {}).get("u")
            if isinstance(u, int) and not isinstance(u, bool) and u > 0:
                out[e.id] = u
        _EVENT_U_MEMO.clear()
        _EVENT_U_MEMO[key] = out
        return out
    except Exception:       # noqa: BLE001
        return {}


def own_ws_id():
    """本书工作区 id（中心库工作区名，读 `.central.json` 的 ws）；没有标记／取不到 → None（借库刻例一律按别书处理）。"""
    try:
        from ..core.workspace import central_marker, workspace_root
        m = central_marker(workspace_root())
        return str(m["ws"]) if m and m.get("ws") else None
    except Exception:       # noqa: BLE001
        return None
