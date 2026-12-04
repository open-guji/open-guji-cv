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


# ---- bench 副本两段走（CV0／CV4 2026-12-03，GM2 实现）----
# 冻结快照的切分多半早于身份账；现行代码跑出的切分（含备选列 @alt）又和快照不同。bench 一次性副本里：先用现行代码跑 exp，
# 再把这份产物 `guji uid advance` 进**副本**账（登现行状态，u 按框重叠沿用），然后只重放 char_decide 再打分。
# advance 时旧 u 接不上的（lineage 里 gone）分两类：挂了人裁／AI 裁定／钉子的＝真缺口（uid_gone_ruled，可信门判 failed、
# promote 拒升）；没挂的只给人看（uid_gone_cells）；新发的号（uid_new_cells）无裁定，不算缺口。

def ledger_rows(path) -> list[dict]:
    """账文件全部行（不存在＝空）。"""
    import json
    from pathlib import Path
    p = Path(path)
    if not p.is_file():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def advance_delta(before: list[dict], after: list[dict]) -> dict:
    """advance 前后两份账 → {"gone": {u: 页}, "new": {u: 页}}，只看这次新入的 advance 行的 lineage（别名行不发号、不算）。"""
    seen = {r.get("id") for r in before}
    gone: dict[int, int] = {}
    new: dict[int, int] = {}
    for r in after:
        if r.get("id") in seen or r.get("src") not in (None, "advance"):
            continue
        for e in r.get("lineage") or []:
            if not isinstance(e, dict) or not isinstance(e.get("u"), int):
                continue
            if e.get("gone"):
                gone[e["u"]] = int(r.get("page") or 0)
            elif e.get("new"):
                new[e["u"]] = int(r.get("page") or 0)
    # 同一次里先 gone 后在别页 revived 的不算 gone
    for r in after:
        if r.get("id") in seen:
            continue
        for e in r.get("lineage") or []:
            if isinstance(e, dict) and e.get("revived") and e.get("u") in gone:
                gone.pop(e["u"], None)
    return {"gone": gone, "new": new}


def _norm_book(b) -> str | None:
    """册号归一："01"／"1"／1 → "1"；非数字（如 "A"）原样；空＝None。"""
    if b is None or b == "":
        return None
    t = str(b).strip()
    return str(int(t)) if t.isdigit() else t


def _line_book(d) -> str | None:
    """一行裁定／note 自带的册号：顶层 book，或 target.book、payload.book、target.anchor.book。取不到＝None。"""
    if not isinstance(d, dict):
        return None
    for path in (("book",), ("target", "book"), ("payload", "book"), ("target", "anchor", "book")):
        x = d
        for k in path:
            x = x.get(k) if isinstance(x, dict) else None
        b = _norm_book(x) if isinstance(x, (str, int)) else None
        if b:
            return b
    return None


def ruled_refs(fb_root, us, limit: int = 5, book=None) -> dict[int, list[str]]:
    """反馈目录（身份账 `uid/` 除外）里引用了这些 u 的裁定：人裁、AI 裁定、钉子、锚点、待审单都按 `"u": N` 认。
    → {u: [相对路径…]}。只读，按行扫。

    u 是**按册**独立计数的（脉经 1 册与 2 册都从 1 起，u11884 在两册是两个格，CV4 12-04）。给了 `book` 就按册过滤：
    一行自带册号（book／target.book／payload.book）且与 book 不同＝别册的同号，不算；行里没册号（或整行不是 JSON）
    则取不到册，按旧口径照算（宁可多报不漏报）。`book` 兼容 "01"／"1" 写法。"""
    import json
    import re
    from pathlib import Path
    want = set(int(u) for u in us)
    out: dict[int, list[str]] = {}
    root = Path(fb_root) if fb_root else None
    if not want or root is None or not root.is_dir():
        return out
    bk = _norm_book(book)
    pat = re.compile(r'"u"\s*:\s*(\d+)')
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix not in (".jsonl", ".json"):
            continue
        rel = p.relative_to(root).as_posix()
        if rel.startswith("uid/"):
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for ln in txt.splitlines():
            ms = [int(m.group(1)) for m in pat.finditer(ln)]
            hit = [u for u in ms if u in want]
            if not hit:
                continue
            if bk is not None:
                try:
                    lb = _line_book(json.loads(ln))
                except ValueError:
                    lb = None
                if lb is not None and lb != bk:
                    continue
            for u in hit:
                lst = out.setdefault(u, [])
                if rel not in lst and len(lst) < limit:
                    lst.append(rel)
    return out
