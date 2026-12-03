"""decide 类 bench／A/B 重放 char_decide 前后核「字格身份账有没有覆盖当前切分」（CV4 2026-12-03，CV0 要求）。

试跑产物不进身份账：账里没有这页现行 `cells_sha`（含 `@alt` 状态）时，带 u 的无框人裁按 u 绑落空、悄悄丢掉，
看着像「少放行」其实是假的（CV2 踩到）。这里只读：逐页用 `bindings.page_state` 算 sha，问 `UidLedger.miss_reason`；
对不上的页列出来（含「只差 @alt」的提示 `alt_sibling`），由调用方报错退出或记 missing 交可信门，不静默算分。
书没有身份账文件＝这册不用 u，不算缺口。
"""
from __future__ import annotations


def uid_gaps(book: str, pages, store, ledger=None, cells_from: str | None = None) -> list[dict]:
    """[{page, cells_sha, reason, alt_sibling}]；空表＝都对得上（或册没有身份账）。"""
    from ...core.workspace import feedback_root
    from ...feedback.bindings import page_state
    from ...feedback.rulings import UidLedger
    ledger = ledger or UidLedger(feedback_root())
    p = ledger.path(book)
    if p is None or not p.exists():
        return []
    out: list[dict] = []
    for pg in pages:
        sha = "+".join(x or "" for x in page_state(book, int(pg), store, cells_from))
        why = ledger.miss_reason(book, int(pg), sha or None)
        if why:
            out.append({"page": int(pg), "cells_sha": sha, "reason": why, "alt_sibling": ledger.alt_sibling(book, int(pg), sha)})
    return out


def format_gaps(book: str, gaps: list[dict], limit: int = 8) -> str:
    head = f"{book}：{len(gaps)} 页身份账没覆盖现行切分（带 u 的无框人裁会悄悄丢，分数不可信；先 `guji uid advance` 再重放）"
    rows = [f"  p{g['page']}：{g['reason']}" + (f"（账里有只差 @alt 的 {g['alt_sibling']}）" if g.get("alt_sibling") else "")
            for g in gaps[:limit]]
    return "\n".join([head, *rows] + ([f"  …共 {len(gaps)} 页"] if len(gaps) > limit else []))
