"""页表闸（`event_files.RevGate`）丢掉、且没有别的行顶着的**人裁**（CV0 2026-12-23）。

闸按事件锚里的 `source_rev` 丢旧坐标的票。多数丢掉的行另有换算过的衍生行（`<id>~q~r…`、`~u`）在用，那不算丢；
一条行都没过闸的，才是「点了没生效」。收尾报告列出来，出口质检看得见。只读、只报，不改过闸结果，不进指纹。"""
from __future__ import annotations

from pathlib import Path

from .event_files import RevGate, _book_page, iter_event_dicts, sibling_books_dir


def _base(eid: str) -> str:
    return eid.split("~", 1)[0]


def _u(e: dict):
    u = (e.get("payload") or {}).get("u")
    if u is None:
        u = ((e.get("target") or {}).get("anchor") or {}).get("u")
    return u if isinstance(u, int) and not isinstance(u, bool) else None


def dropped_rulings(book: str, feedback_dir: Path) -> tuple[list[dict], int]:
    """本册被闸丢掉的人裁分两类 → `(悬空清单, 有顶替的条数)`。

    有顶替：同一事件（去 `~` 后缀）或同一 u 另有过闸人裁，只记数。悬空：一条都没有，逐条列 `{id, key, kind, shape, u}`
    （按格号排；`kind` 取 `payload.v`，切坏、非字标记没有字）。册 yaml 没写 `source_rev`（不设闸）→ `([], 0)`。"""
    events = Path(feedback_dir) / "events"
    gate = RevGate(sibling_books_dir(events))
    if gate.rev(book) is None:
        return [], 0
    live_ids: set[str] = set()
    live_u: set[int] = set()
    dropped: dict[str, dict] = {}
    for e in iter_event_dicts(events, gate=False):
        if (e.get("payload") or {}).get("level") != "human":
            continue
        t = e.get("target") or {}
        key = str(t.get("key") or "")
        if (_book_page(t)[0] or "") != book and key.split(":", 1)[0] != book:
            continue
        base, u = _base(str(e.get("id") or "")), _u(e)
        if gate.admits_dict(e):
            live_ids.add(base)
            if u is not None:
                live_u.add(u)
        else:
            dropped[base] = {"id": base, "key": key, "kind": (e.get("payload") or {}).get("v"),
                             "shape": (e.get("payload") or {}).get("shape"), "u": u}
    dangling = sorted((d for b, d in dropped.items() if b not in live_ids and d["u"] not in live_u),
                      key=lambda d: d["key"])
    return dangling, len(dropped) - len(dangling)
