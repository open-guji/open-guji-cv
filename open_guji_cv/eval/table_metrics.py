"""表格页的评测指标：横竖线、单元格、格内短行与空行、字框、正文与注、认字（2026-12-27）。

只做纯函数（numpy，不碰产物和工作区）。金标是 open-guji-dataset `table/<书id>/items.jsonl` 的 `expected`；
预测先由 `pred_grid`／`pred_cells` 从现有产物换成同一种写法再比。算法换了，只改这两个适配函数。

坐标一律**原图像素、左上原点 `[x, y, w, h]`**（同 guji-cord）；cv 产物是右上原点，适配时换。
表格行＝竖栏（右→左数，从 1），表格列＝横栏（上→下数，从 1），同 guji-format char v0.9。

预测的写法
---------
- 线：`{"v": [x…], "strips": [{"x": [x0, x1], "h": [y…], "cells": [[x, y, w, h]…]}…]}`，
  `v` 取表格半高处的 x，`h` 取该竖栏中线处的 y；竖栏从右到左，只含落在金标表框里的。
- 格：`[{"box": [x,y,w,h], "lines": [{"chars": [[x,y,w,h]…], "kind": "main|note|mixed|blank|None"}…]}…]`。

口径
----
- 线：一条预测对一条金标，偏差 ≤ `LINE_TOL` px 算对上。竖线含表格两侧边线；横线不含上下边线。
  一页「线全对」＝不漏、不多。被线检自己降成弱线的不算预测（它不分格）。
- 短行：一格里每条短行（含空行）的字数从右到左逐条相同，这格才算对；横写一行 n 个字当作 n 条各一个字的短行。`cell_lines_ok` 只数有字的格，
  金标里 `skip` 的格（书文还没核上）整格不计。空格里切出字另报 `empty_dirty`。`cell_lines_ok_noblank` 把空行去掉再比，看丢的是空行还是字。
- `cell_read_ok`：不看短行怎么分，一格的字框按读序和金标逐个对得上（IoU≥0.5，不多不少），这格才算对；
  预测标成另一段的居中大字（`seg`）和小字不连读，两段谁先谁后不算错，各段里头的次序要对；
  `cell_boxes_ok` 连次序也不看。前者对而短行不对的，多半是横写、竖写认反了，字和次序没错。
- 字框：整页一对一、按 IoU 从大到小配；不看它被归到哪一格，归错格由短行指标管。
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable, Sequence

LINE_TOL = 12.0                 # px，按金标画布（史記半叶宽 1766 上下）
CELL_IOU = 0.9
CHAR_IOU = (0.5, 0.75)
CELL_MATCH_IOU = 0.3            # 预测格与金标格配对的下限

Box = Sequence[float]


# ───────────────────────── 小工具 ─────────────────────────

def iou(a: Box, b: Box) -> float:
    iw = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    ih = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    return iw * ih / (a[2] * a[3] + b[2] * b[3] - iw * ih)


def _center_in(b: Box, areas: Sequence[Box]) -> bool:
    x, y = b[0] + b[2] / 2, b[1] + b[3] / 2
    return any(a[0] <= x <= a[0] + a[2] and a[1] <= y <= a[1] + a[3] for a in areas)


def match_boxes(gold: Sequence[Box], pred: Sequence[Box], thr: float) -> list[tuple[int, int, float]]:
    """一对一配对，IoU 大的先配。返回 [(金标下标, 预测下标, IoU)]。"""
    cand = sorted(((iou(g, p), i, j) for i, g in enumerate(gold) for j, p in enumerate(pred)),
                  key=lambda t: (-t[0], t[1], t[2]))
    gi, pj, out = set(), set(), []
    for v, i, j in cand:
        if v < thr or v <= 0:
            break
        if i not in gi and j not in pj:
            gi.add(i)
            pj.add(j)
            out.append((i, j, v))
    return out


def match_lines(gold: Sequence[float], pred: Sequence[float], tol: float = LINE_TOL) -> dict:
    """一维一对一配对，近的先配。返回 {"hit", "miss": [金标值…], "extra": [预测值…], "err": [|偏差|…]}。"""
    cand = sorted((abs(g - p), i, j) for i, g in enumerate(gold) for j, p in enumerate(pred))
    gi, pj, err = set(), set(), []
    for d, i, j in cand:
        if d > tol:
            break
        if i not in gi and j not in pj:
            gi.add(i)
            pj.add(j)
            err.append(float(d))
    return {"hit": len(gi), "err": err,
            "miss": [round(float(g), 1) for i, g in enumerate(gold) if i not in gi],
            "extra": [round(float(p), 1) for j, p in enumerate(pred) if j not in pj]}


def _median(v: Sequence[float]) -> float | None:
    v = sorted(v)
    n = len(v)
    return None if not n else round((v[(n - 1) // 2] + v[n // 2]) / 2, 2)


def ratio(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def tr_box(box: Sequence[float], W: float, k: float = 1.0) -> list[float]:
    """右上原点 `(x0, y0, x1, y1)`（`W` 减，同 `TableChar.box`）→ 左上原点 `[x, y, w, h]`，再乘 `k` 换到金标画布。"""
    x0, y0, x1, y1 = box
    return [round((W - x1) * k, 1), round(y0 * k, 1), round((x1 - x0) * k, 1), round((y1 - y0) * k, 1)]


# ───────────────────────── 金标 ─────────────────────────

def gold_lines(expected: dict, tab: int = 1) -> dict:
    """由单元格框推出线：竖线（右→左，含两侧）、各竖栏的内部横线。相邻两格的边不重合时取平均。"""
    t = next(x for x in expected["tables"] if x["tab"] == tab)
    ns, nt = t["size"]
    cb = {tuple(c["at"]): c["box"] for c in expected["cells"] if c["tab"] == tab}
    at = {s: [k for k in range(1, nt + 1) if (s, k) in cb] for s in range(1, ns + 1)}      # 合并格只在头一栏有框，它里头没有线
    v = []
    for s in range(ns + 1):                                # 第 s 条＝第 s 栏左边（第 0 条是最右）
        xs = [cb[s, k][0] for k in at.get(s, ())]
        xs += [cb[s + 1, k][0] + cb[s + 1, k][2] for k in at.get(s + 1, ())]
        v.append(sum(xs) / len(xs))
    strips = []
    for s in range(1, ns + 1):
        bs = [cb[s, k] for k in at[s]]
        h = [(a[1] + a[3] + b[1]) / 2 for a, b in zip(bs, bs[1:])]
        x0 = sum(b[0] for b in bs) / len(bs)
        x1 = sum(b[0] + b[2] for b in bs) / len(bs)
        strips.append({"x": [x0, x1], "h": h, "cells": bs, "at": at[s]})
    return {"box": t["box"], "v": v, "strips": strips}


def is_head(expected: dict, cell: dict) -> bool:
    """这一格是不是在表头横栏里。"""
    t = next(x for x in expected["tables"] if x["tab"] == cell["tab"])
    return cell["at"][1] <= (t.get("head") or {}).get("tiers", 0)


def gold_chars(expected: dict) -> list[dict]:
    """表格里的字：`[{"at", "tab", "line", "c", "box", "kind"}…]`，按格、短行、行内次序。"""
    return [{"tab": c["tab"], "at": tuple(c["at"]), "line": i, "c": x[0], "box": x[1],
             "kind": "note" if len(x) > 2 else "main"}
            for c in expected["cells"] for i, l in enumerate(c["lines"], 1) for x in l["chars"]]


def gold_grid(expected: dict, W: float, k: float = 1.0) -> dict:
    """金标单元格写成 `table_grid` 的样子（右上原点四角），喂给切字，好把切字和线检分开量。
    `k`＝切字用的图宽 ÷ 金标画布宽。"""
    by: dict[tuple, list] = {}
    for c in expected["cells"]:
        by.setdefault((c["tab"], c["at"][0]), []).append(c)
    strips = []
    for i, key in enumerate(sorted(by)):
        cells = []
        for r, c in enumerate(sorted(by[key], key=lambda c: c["at"][1])):
            x, y, w, h = (v * k for v in c["box"])
            R, L = W - 1 - (x + w), W - 1 - x
            cells.append({"kind": "cell", "r": r, "weak": False, "quad": [[R, y], [L, y], [L, y + h], [R, y + h]]})
        strips.append({"i": i, "tab": key[0], "row": key[1], "kind": "table", "hl": [], "cells": cells})
    return {"v": 1, "strips": strips, "vlines": []}


# ───────────────────────── 预测适配（现有产物）─────────────────────────

def _quad_box(q, W: float, k: float) -> list[float]:
    xs, ys = [W - 1 - p[0] for p in q], [p[1] for p in q]
    return [min(xs) * k, min(ys) * k, (max(xs) - min(xs)) * k, (max(ys) - min(ys)) * k]


def pred_grid(tg: dict | None, box: Box, W: float, k: float = 1.0, tol: float = LINE_TOL) -> dict:
    """`impl/table/grid.export` 的结果 → 上面说的「线」写法。只取落在金标表框 `box` 里的竖栏和竖线：
    半文半表页的正文界行不归这里管。`k`＝金标画布宽 ÷ 图宽。"""
    if not tg or not tg.get("strips"):
        return {"v": [], "strips": []}
    ym = (box[1] + box[3] / 2) / k

    def vx(v):
        return (W - 1 - (v["a"] + v["b"] * (ym - v["yc"]))) * k
    xs = [vx(v) for v in tg["vlines"]]
    lo, hi = box[0] - tol, box[0] + box[2] + tol
    strips = []
    for s in tg["strips"]:
        x0, x1 = sorted((xs[s["ia"]], xs[s["ib"]]))
        if s["kind"] == "body" or not lo <= (x0 + x1) / 2 <= hi:
            continue
        xc = W - 1 - (x0 + x1) / 2 / k
        strips.append({"x": [x0, x1], "h": [(h["a"] + h["b"] * (xc - h["xc"])) * k for h in s["hl"] if not h.get("weak")],
                       "cells": [_quad_box(c["quad"], W, k) for c in s["cells"]]})
    strips.sort(key=lambda s: -s["x"][0])
    return {"v": sorted((x for x in xs if lo <= x <= hi), reverse=True), "strips": strips}


def pred_cells(cells: Iterable, W: float, k: float = 1.0, box: Box | None = None) -> list[dict]:
    """`impl/table/table_cut.cut_table_page` 的格 → 上面说的「格」写法：短行照产物的行号排，空行是没有字的一行。
    `kind` 按字给（一行里正文转注的，前后不同），行的 `kind` 照产物。`box`：金标表框，中心落在外面的格不要。"""
    out = []
    for c in cells:
        b = _quad_box(c.quad, W, k)
        if box is not None and not box[0] <= b[0] + b[2] / 2 <= box[0] + box[2]:
            continue
        lines = [{"kind": ln["kind"], "chars": [], "char_kinds": [], **{k: ln[k] for k in ("dir", "seg") if k in ln}} for ln in c.lines]
        for ch in sorted(c.chars, key=lambda ch: (ch.col, ch.seq)):
            lines[ch.col - 1]["chars"].append(tr_box(ch.box, W, k))
            lines[ch.col - 1]["char_kinds"].append("note" if ch.note else "main")
        out.append({"box": b, "lines": lines})
    return out


# ───────────────────────── 指标 ─────────────────────────

def grid_page(expected: dict, pred: dict, tab: int = 1, tol: float = LINE_TOL) -> dict:
    """一页一张表的线和单元格。"""
    g = gold_lines(expected, tab)
    v = match_lines(g["v"], pred["v"], tol)
    hs = []
    for s in g["strips"]:
        xm = sum(s["x"]) / 2
        p = next((q for q in pred["strips"] if q["x"][0] <= xm <= q["x"][1]), None)
        hs.append(match_lines(s["h"], p["h"] if p else [], tol))
    gc = [((i + 1, j), b) for i, s in enumerate(g["strips"]) for j, b in zip(s["at"], s["cells"], strict=True)]
    pc = [((i + 1, j + 1), b) for i, s in enumerate(pred["strips"]) for j, b in enumerate(s["cells"])]
    m = match_boxes([b for _, b in gc], [b for _, b in pc], 0.5)
    r = {"v_gold": len(g["v"]), "v_hit": v["hit"], "v_miss": v["miss"], "v_extra": v["extra"],
         "h_gold": sum(len(s["h"]) for s in g["strips"]), "h_hit": sum(h["hit"] for h in hs),
         "h_miss": [h["miss"] for h in hs], "h_extra": [h["extra"] for h in hs],
         "h_err": [e for h in hs for e in h["err"]], "v_err": v["err"],
         "cells_gold": len(gc), "cells_pred": len(pc), "cells_iou90": sum(x[2] >= CELL_IOU for x in m),
         "cells_at": sum(gc[i][0] == pc[j][0] for i, j, _ in m)}
    r["ok"] = not (v["miss"] or v["extra"] or any(r["h_miss"]) or any(r["h_extra"]))
    return r


def grid_total(pages: Sequence[dict]) -> dict:
    s = Counter()
    for p in pages:
        for k in ("v_gold", "v_hit", "h_gold", "h_hit", "cells_gold", "cells_pred", "cells_iou90", "cells_at"):
            s[k] += p[k]
        s["v_extra"] += len(p["v_extra"])
        s["h_extra"] += sum(map(len, p["h_extra"]))
        s["ok"] += p["ok"]
    return {"lines_ok_rate": ratio(s["ok"], len(pages)),
            "v_recall": ratio(s["v_hit"], s["v_gold"]), "v_gold": s["v_gold"], "v_extra": s["v_extra"],
            "h_recall": ratio(s["h_hit"], s["h_gold"]), "h_gold": s["h_gold"], "h_extra": s["h_extra"],
            "h_err_median": _median([e for p in pages for e in p["h_err"]]),
            "cell_iou90": ratio(s["cells_iou90"], s["cells_gold"]), "cell_at_ok": ratio(s["cells_at"], s["cells_gold"]),
            "cells_gold": s["cells_gold"], "cells_pred": s["cells_pred"]}


def _read_ok(gold: Sequence[Box], lines: Sequence[dict]) -> bool:
    segs: dict[int, list[Box]] = {}
    for l in lines:
        segs.setdefault(l.get("seg", 1), []).extend(l["chars"])
    found = [b for s in segs.values() for b in s]
    at = {j: i for i, j, _ in match_boxes(gold, found, CHAR_IOU[0])}
    if not len(at) == len(gold) == len(found):
        return False
    k = 0
    for s in segs.values():
        order = [at[j] for j in range(k, k + len(s))]
        k += len(s)
        if order != sorted(order):
            return False
    return True


def _shape(lines: Sequence[dict]) -> list[int]:
    """各短行的字数。横写一行 n 个字，和 n 条各一个字的短行，切出来是一回事，都写成 n 个 1。"""
    return [n for l in lines for n in ([1] * len(l["chars"]) if l.get("dir") == "h" else [len(l["chars"])])]


def cut_page(expected: dict, pred: Sequence[dict]) -> dict:
    """一页的格内切字。`cells` 每格一条，其余是可以跨页相加的数。"""
    # 金标没核上的格（`skip`）不计分：格不数，落在里面的预测框也不算多框
    out = [c["box"] for c in expected["cells"] if c.get("skip")]
    gc = [c for c in expected["cells"] if not c.get("skip")]
    pair = {i: pred[j] for i, j, _ in match_boxes([c["box"] for c in gc], [c["box"] for c in pred], CELL_MATCH_IOU)}
    recs, n = [], Counter()
    for i, c in enumerate(gc):
        want = _shape(c["lines"])
        got = _shape(pair[i]["lines"]) if i in pair else []
        gb, pb = ({j for j, x in enumerate(v) if x == 0} for v in (want, got))
        order = [x[1] for l in c["lines"] for x in l["chars"]]
        found = [b for l in pair[i]["lines"] for b in l["chars"]] if i in pair else []
        rec = {"tab": c["tab"], "at": list(c["at"]), "head": is_head(expected, c), "want": want, "got": got,
               "ok": want == got, "ok_noblank": [x for x in want if x] == [x for x in got if x],
               "ok_read": _read_ok(order, pair[i]["lines"] if i in pair else []),
               "ok_boxes": len(order) == len(found) == len(match_boxes(order, found, CHAR_IOU[0]))}
        recs.append(rec)
        n["blank_gold"] += len(gb)
        n["blank_hit"] += len(gb & pb)
        n["blank_extra"] += len(pb - gb)
        if not want:
            n["empty"] += 1
            n["empty_dirty"] += bool(got)
    gold = gold_chars({"cells": gc})
    boxes = [(b, kd) for c in pred for l in c["lines"]
             for b, kd in zip(l["chars"], l.get("char_kinds") or [l.get("kind")] * len(l["chars"]), strict=True) if not _center_in(b, out)]
    n["chars_gold"], n["chars_pred"] = len(gold), len(boxes)
    m = match_boxes([g["box"] for g in gold], [b for b, _ in boxes], CHAR_IOU[0])
    n["hit50"], n["hit75"] = len(m), sum(x[2] >= CHAR_IOU[1] for x in m)
    for i, j, _ in m:
        k = boxes[j][1]
        if k in ("main", "note"):
            n["kind_n"] += 1
            n["kind_ok"] += k == gold[i]["kind"]
    return {"cells": recs, "n": dict(n)}


def cut_total(pages: Sequence[dict]) -> dict:
    s: Counter = Counter()
    for p in pages:
        s.update(p["n"])
    text = [c for p in pages for c in p["cells"] if c["want"]]
    body = [c for c in text if not c["head"]]
    return {"cell_lines_ok": ratio(sum(c["ok"] for c in text), len(text)), "text_cells": len(text),
            "cell_lines_ok_n": sum(c["ok"] for c in text),
            "cell_lines_ok_body": ratio(sum(c["ok"] for c in body), len(body)), "text_cells_body": len(body),
            "cell_lines_ok_noblank": ratio(sum(c["ok_noblank"] for c in text), len(text)),
            "cell_read_ok": ratio(sum(c["ok_read"] for c in text), len(text)),
            "cell_boxes_ok": ratio(sum(c["ok_boxes"] for c in text), len(text)),
            "blank_recall": ratio(s["blank_hit"], s["blank_gold"]), "blank_gold": s["blank_gold"], "blank_extra": s["blank_extra"],
            "empty_cells": s["empty"], "empty_dirty": s["empty_dirty"],
            "char_recall50": ratio(s["hit50"], s["chars_gold"]), "char_recall75": ratio(s["hit75"], s["chars_gold"]),
            "chars_gold": s["chars_gold"], "chars_pred": s["chars_pred"], "chars_hit50": s["hit50"], "chars_hit75": s["hit75"],
            "extra_rate": ratio(s["chars_pred"] - s["hit50"], s["chars_pred"]),
            "kind_ok": ratio(s["kind_ok"], s["kind_n"])}


def read_page(expected: dict, pred: Sequence[tuple[Box, str]], same=None) -> dict:
    """认字：预测 `[(框, 字)…]`，先按框配（IoU≥0.5），再比字；没配上的金标字算错。正文、注分开数。
    `same(金标字, 预测字)`：异体算不算同一个，缺省要求完全相同。"""
    same = same or (lambda a, b: a == b)
    gold = gold_chars(expected)
    hit = {i: j for i, j, _ in match_boxes([g["box"] for g in gold], [b for b, _ in pred], CHAR_IOU[0])}
    n: Counter = Counter()
    for i, g in enumerate(gold):
        n[f"{g['kind']}_n"] += 1
        n[f"{g['kind']}_boxed"] += i in hit
        n[f"{g['kind']}_ok"] += i in hit and bool(same(g["c"], pred[hit[i]][1]))
    return dict(n)


def read_total(pages: Sequence[dict]) -> dict:
    s: Counter = Counter()
    for p in pages:
        s.update(p)
    N, ok, bx = (s[f"main_{k}"] + s[f"note_{k}"] for k in ("n", "ok", "boxed"))
    return {"char_ok": ratio(ok, N), "char_ok_boxed": ratio(ok, bx), "chars": N,
            "main_ok": ratio(s["main_ok"], s["main_n"]), "note_ok": ratio(s["note_ok"], s["note_n"])}
