# -*- coding: utf-8 -*-
"""建朱楓林集（98y6h42f41）生僻字金标 open-guji-dataset/rare-char/mbj-98y6h42f41（CV3，2026-11-30，CV0 转 Sheldon 定）。

来源：中心库（只读）里朱楓林集第 1 册的人裁事件（用户在待审页／网站精校页上直接填的字）。
只收 actor=user 且 reviewer／批次／来源／level 都不带 AI 的 confirm 事件；同一格（以 u 为身份）多次裁决取最后一次。
不写库。输出：items.jsonl（char-candidates 同款行格式，layer=C）＋ patches/（按原图 bbox 裁的字块图）＋ README.md 数字。

生僻分档（按 Big5 码表判，Python 内置 `big5` 编码；2026-11-30 定的口径，只用于分层，不是字的价值判断）：
- tier=nonbig5：Big5 里没有（扩展区字，及宐、勲、衞、畱、囘这类基本区非常用码）——**这才是「生僻字」主体**；
- tier=big5_2：Big5 次常用字表（0xC9–0xF9）；
- tier=big5_1：Big5 常用字表（0xA4–0xC6）。
另记 block：basic／extA／extB+／compat／other，供分层看。

用法（先 `guji db pull -w <朱楓林集仓> --no-rebuild`，再 `guji source pull 1 -w <仓> --to <页图目录>` 取原图）：

    GUJI_DATA_HOME=/tmp/gdh python scripts/build_rare_char_mbj.py \\
        --events /tmp/gdh/main/98y6h42f41/feedback/events --uid /tmp/gdh/main/98y6h42f41/feedback/uid/1.jsonl \\
        --pages /tmp/mbj_pages/1 --out ../open-guji-dataset/rare-char/mbj-98y6h42f41
"""
from __future__ import annotations

import argparse
import collections
import glob
import hashlib
import json
import re
from pathlib import Path

import cv2

BOOK_ID = "98y6h42f41"
BOOK_TITLE = "朱楓林集"
SPACE = "raw_page_px@top-right"


def block_of(ch: str) -> str:
    o = ord(ch[0])
    if 0x4E00 <= o <= 0x9FFF:
        return "basic"
    if 0x3400 <= o <= 0x4DBF:
        return "extA"
    if 0x20000 <= o <= 0x323AF:
        return "extB+"
    if 0xF900 <= o <= 0xFAFF or 0x2F800 <= o <= 0x2FA1F:
        return "compat"
    return "other"


def tier_of(ch: str) -> str:
    try:
        b = ch.encode("big5")
    except UnicodeEncodeError:
        return "nonbig5"
    if len(b) != 2:
        return "nonbig5"
    if 0xA4 <= b[0] <= 0xC6:
        return "big5_1"
    if 0xC9 <= b[0] <= 0xF9:
        return "big5_2"
    return "nonbig5"


def is_ai(e: dict) -> bool:
    p = e.get("payload") or {}
    blob = " ".join(str(x) for x in (e.get("reviewer"), e.get("batch"), p.get("source"), p.get("by"), p.get("level"), p.get("channel")))
    return bool(re.search(r"AI|ai-|claude|vision|model", blob)) or e.get("actor") != "user"


def vol_of(key: str) -> int | None:
    m = re.match(r"^(\d+):", key or "")
    return int(m.group(1)) if m else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", required=True)
    ap.add_argument("--uid", required=True)
    ap.add_argument("--pages", required=True, help="第 1 册原图目录（<页>.png）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--vol", type=int, default=1)
    ap.add_argument("--pack", help="产物包目录（guji products pack fetch 的 <to>/<册>）：冻结 3a／3b／4b 的候选池；要用发卡前的出单版，别用现行主版")
    ap.add_argument("--pack-label", default="")
    ap.add_argument("--pack-at", default="", help="包的时间（ISO）。人裁事件晚于它的格，3a 前 5 才算没泄漏（金标不在当时的库里）")
    a = ap.parse_args()
    out = Path(a.out)
    (out / "patches").mkdir(parents=True, exist_ok=True)
    pages = Path(a.pages)

    # key → u（uid 账本：册 1，各页 map）
    k2u: dict[str, int] = {}
    for l in open(a.uid, encoding="utf-8"):
        r = json.loads(l)
        for k, u in (r.get("map") or {}).items():
            k2u.setdefault(f"{int(k.split(':')[0])}:" + ":".join(k.split(":")[1:]), u)

    ev: list[dict] = []
    skipped = collections.Counter()
    from open_guji_cv.core.event_files import iter_event_records   # 连 decisions/ 里的单字决定（12-12 起）
    for _f, e in iter_event_records(Path(a.events), gate=False):
            if e.get("kind") != "confirm":
                continue
            t, p = e["target"], e["payload"]
            key = t.get("key") or ""
            if vol_of(key) != a.vol:
                skipped["非本册"] += 1
                continue
            if is_ai(e):
                skipped["AI/模型"] += 1
                continue
            if not p.get("shape"):
                skipped["无字（非 char）"] += 1
                continue
            ev.append(e)
    print("读入人裁事件", len(ev), dict(skipped))

    # 同一格（u）取最后一次；无 u 的退回册:页:列:格
    cell: dict = {}
    for e in sorted(ev, key=lambda e: (e["ts"], e["target"].get("key", ""), e["seq"])):
        t = e["target"]
        key = t["key"]
        nk = f"{vol_of(key)}:" + ":".join(key.split(":")[1:])
        u = (t.get("anchor") or {}).get("u") or k2u.get(nk)
        ident = ("u", u) if u else ("k", nk)
        prev = cell.get(ident)
        # 带 bbox 的比没有的好用（~u 副本与原事件同 ts，信息互补）
        if prev and not (t.get("anchor") or {}).get("bbox") and (prev["target"].get("anchor") or {}).get("bbox") and prev["payload"]["shape"] == e["payload"]["shape"]:
            e = {**e, "target": {**t, "anchor": prev["target"]["anchor"]}}
        cell[ident] = e
    print("去重后格数", len(cell))

    def pool_of(page: int, col: int, slot: str, bbox, ts: str):
        """冻结的产线候选：3a glyph_match 前 5、3b rare_candidates、4b context_decide ranked；顺带核切分没变（bbox 与包里 quad_page 的 IoU）。"""
        if not a.pack:
            return None
        pk = Path(a.pack)
        cid = f"{a.vol}:{page}:{col}:{slot}"
        def load(st, k):
            fp = pk / st / f"p{page:04d}.json"
            return json.load(open(fp, encoding="utf-8"))[k] if fp.exists() else None
        gm, rc, cd, rs = load("glyph_match", "glyph_match"), load("rare_candidates", "rare_candidates"), load("context_decide", "context_decision"), load("row_segment", "cells")
        def find(d):
            for c in (d or {}).get("columns", []):
                for x in c.get("chars", []):
                    if x.get("id") == cid:
                        return x
        iou = None
        if rs and bbox:
            for c in rs["columns"]:
                for x in c.get("cells", []):
                    if c["col"] == col and str(x.get("slot")) + (x.get("sub") or "") == slot:
                        q = x["quad_page"]
                        qx0, qx1 = min(p[0] for p in q), max(p[0] for p in q)
                        qy0, qy1 = min(p[1] for p in q), max(p[1] for p in q)
                        ix = max(0, min(qx1, bbox[2]) - max(qx0, bbox[0]))
                        iy = max(0, min(qy1, bbox[3]) - max(qy0, bbox[1]))
                        u_ = (qx1 - qx0) * (qy1 - qy0) + (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) - ix * iy
                        iou = round(ix * iy / u_, 3) if u_ else None
        g, r_, c_ = find(gm), find(rc), find(cd)
        if not (g or r_ or c_) or iou is None or iou < 0.8:
            return {"pack": a.pack_label, "iou": iou, "cut_changed": True}      # 出单版的切分和人裁时对不上：不用这包的候选
        return {"pack": a.pack_label, "iou": iou, "pool_clean": bool(a.pack_at and ts > a.pack_at),
                "lib": [[c, s] for c, s in (g or {}).get("candidates", [])][:5],
                "rare": [[x["char"], x["score"], x["font"]] for x in (r_ or {}).get("candidates", [])],
                "ctx_ranked": (c_ or {}).get("ranked", [])[:20], "ctx_char": (c_ or {}).get("char")}

    rows, stat = [], collections.Counter()
    sha_cache: dict[int, tuple[str, object]] = {}
    for ident, e in sorted(cell.items(), key=lambda kv: (vol_of(kv[1]["target"]["key"]), int(kv[1]["target"]["key"].split(":")[1]), kv[1]["target"]["key"])):
        t, p = e["target"], e["payload"]
        anc = t.get("anchor") or {}
        key = t["key"]
        _, page, col, slot = key.split(":")[:4]
        page = int(page)
        ch = p["shape"]
        u = anc.get("u") or k2u.get(f"{vol_of(key)}:" + ":".join(key.split(":")[1:]))
        bbox = anc.get("bbox")
        crop = None
        page_sha = None
        if page not in sha_cache:
            fp = pages / f"{page}.png"
            if fp.exists():
                sha_cache[page] = (hashlib.sha256(fp.read_bytes()).hexdigest(), cv2.imread(str(fp), cv2.IMREAD_GRAYSCALE))
            else:
                sha_cache[page] = (None, None)
        page_sha, img = sha_cache[page]
        rid = f"mbj:{a.vol}:u{u}" if u else f"mbj:{a.vol}:{page}:{col}:{slot}"
        if bbox and img is not None:
            H, W = img.shape
            x0, y0, x1, y1 = bbox
            xa, xb = int(round(W - x1)), int(round(W - x0))          # 右上原点：x_img = W - x
            ya, yb = max(0, int(round(y0))), min(H, int(round(y1)))
            xa, xb = max(0, xa), min(W, xb)
            if xb > xa and yb > ya:
                dest = out / "patches" / (rid.replace(":", "_") + ".png")
                cv2.imwrite(str(dest), img[ya:yb, xa:xb])
                crop = {"path": f"{out.name}/patches/{dest.name}", "kind": "page_crop", "page_sha256": page_sha, "box_img": [xa, ya, xb, yb]}
        stratum = {"set": "rare-mbj", "tier": tier_of(ch), "block": block_of(ch), "batch": e["batch"]}
        stratum["rare"] = stratum["tier"] == "nonbig5"
        rows.append({
            "id": rid, "layer": "C", "book": BOOK_ID, "book_title": BOOK_TITLE, "vol": a.vol, "cell": f"{page}:{col}:{slot}", "u": u,
            "anchor": {"book": BOOK_ID, "vol": a.vol, "page": page, "col": int(col), "slot": slot, "u": u, "space": SPACE,
                       "bbox": bbox, "page_sha256": page_sha},
            "crop": crop,
            "input": {"ctx_near": anc.get("ctx"), "pending_reason": p.get("pending_reason"),
                      "pool": pool_of(page, int(col), slot, bbox, e["ts"]) if bbox else None},
            "expected": {"status": "char", "char": ch},
            "label_origin": "human",
            "source_events": [{"id": e["id"], "batch": e["batch"], "reviewer": e.get("reviewer"), "ts": e["ts"],
                               "by": p.get("by"), "source": p.get("source")}],
            "stratum": stratum,
        })
        stat[(stratum["tier"], stratum["block"], crop is not None)] += 1
    with open(out / "items.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("写出", len(rows), "行")
    for k, v in sorted(stat.items()):
        print(v, k)
    tiers = collections.Counter(r["stratum"]["tier"] for r in rows)
    withcrop = sum(1 for r in rows if r["crop"])
    print("tier", dict(tiers), "有图", withcrop)


if __name__ == "__main__":
    main()
