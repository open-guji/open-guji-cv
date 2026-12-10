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


def _norm_vol(x) -> str | None:
    if x is None or isinstance(x, bool):
        return None
    t = str(x).strip()
    if not t:
        return None
    return str(int(t)) if t.isdigit() else t


def _row_vols(obj) -> set[str]:
    """一行记录自己说的册：`book`／`vol` 字段、`key`（`册:页:列:格`）的第一段，都没有时再看 `cell`（四段）；顶层和 `payload`、`anchor`、`evidence`、`target`（事件的 target.book／key）一层里找。"""
    out: set[str] = set()
    if not isinstance(obj, dict):
        return out
    for d in (obj, *(obj.get(k) for k in ("payload", "anchor", "evidence", "target"))):
        if not isinstance(d, dict):
            continue
        for k in ("book", "vol"):
            v = _norm_vol(d.get(k))
            if v:
                out.add(v)
        key = d.get("key")
        if isinstance(key, str) and ":" in key:
            v = _norm_vol(key.split(":", 1)[0])
            if v:
                out.add(v)
    if not out:        # 册字段都没有时才看 `cell`＝`册:页:列:格`（ctx_ruling 的 payload.cell；殿本 12-10：44 册 AI 裁定被当 01 册悬空裁定拦）
        for d in (obj, *(obj.get(k) for k in ("payload", "anchor", "evidence", "target"))):
            c = d.get("cell") if isinstance(d, dict) else None
            if isinstance(c, str) and c.count(":") >= 3:
                v = _norm_vol(c.split(":", 1)[0])
                if v:
                    out.add(v)
    return out


def ruled_refs(fb_root, us, limit: int = 5, vol: str | None = None) -> dict[int, list[str]]:
    """反馈目录（身份账 `uid/` 除外）里引用了这些 u 的裁定：人裁、AI 裁定、钉子、锚点、待审单都按 `"u": N` 认。
    → {u: [相对路径…]}。只读，按行扫。

    u 按册独立计数（脉经 1、2 册的号大面积重叠），传 `vol` 时只认这一册的：记录自己带 `book`／`vol`／`key` 且不是这册的丢掉，
    文件名是册号（`notes/2.jsonl`）且不是这册的整个文件丢掉；记录里看不出册的保守留着（宁可多报缺口，不悄悄放过）。"""
    import json
    import re
    from pathlib import Path
    want = set(int(u) for u in us)
    out: dict[int, list[str]] = {}
    root = Path(fb_root) if fb_root else None
    if not want or root is None or not root.is_dir():
        return out
    me = _norm_vol(vol)
    pat = re.compile(r'"u"\s*:\s*(\d+)')
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix not in (".jsonl", ".json"):
            continue
        rel = p.relative_to(root).as_posix()
        if rel.startswith("uid/"):
            continue
        _m = re.match(r"(\d+)(?:\.|$)", p.name)       # `notes/2.jsonl`、`pending/<书>/44.items.jsonl`：文件名以册号起头
        if me is not None and _m and _norm_vol(_m.group(1)) != me:
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line in (txt.splitlines() if p.suffix == ".jsonl" else [txt]):
            hits = [int(m.group(1)) for m in pat.finditer(line)]
            hits = [u for u in hits if u in want]
            if not hits:
                continue
            if me is not None and p.suffix == ".jsonl":
                try:
                    vs = _row_vols(json.loads(line))
                except ValueError:
                    vs = set()
                if vs and me not in vs:
                    continue
            for u in hits:
                lst = out.setdefault(u, [])
                if rel not in lst and len(lst) < limit:
                    lst.append(rel)
    return out
