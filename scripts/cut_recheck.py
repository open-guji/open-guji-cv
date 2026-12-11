"""出标注页／试读页之前的切分复核清单与 1 倍格图（离线：不跑 Step、不写产物、不动指纹；CV2 2026-12-03）。

规矩（总协调 2026-12-03，各书通用）：出任何标注页前，页上每一格、以及 `char_decide` 没放行的格，都先在原图 1 倍、
带上下邻格逐格看一遍切分（含手钉列），切分错的先钉再出页。本脚本给出页方出这份清单和图。

进清单的格（`reasons` 一栏，可多项）：

- `listed`：`--ids` 文件里点名的格（要上标注页的格；每行一个格号 `册:页:列:格[a|b]`）。
- `unadmit`：读字没放行的格（`char_decide` 的 `admit` 为假；旧管线的包没有 `char_decide` 目录就读 `seed_admit`；都没有就没有这一项）。
  人审收过口的包里没放行的格所剩无几（全唐文 030 b10 包 14 格），这一项要在人审之前的包上跑才有用。界线落在字内空档
  （「營」劈在两个口之间、「氣」字头划给上一格）这类，线上没有墨，规则和模型都可能不报，但字会读错。
- `cellq`：自动切的格，字框质量模型四个分里最大的 ≥ `--auto-min`（按最终字框 `bbox_page` 打分，同 `cut_gate.cell_quality`）。
- `pin`：人钉的格（整列人定框或单格带 `manual` 旗），**按钉的框（收到框内墨迹）** 过同一个模型，最大分 ≥ `--pin-min`。
  出口闸对人钉格不打分（人定框的 `bbox_page` 是外扩 padding 的裁图框，相邻框相叠，模型普遍给高分）；这里换成钉框本身。
  脉经第 2 册 pins5 包：≥0.95 报 60 格 34 列，人看真错 15 格 10 列，另 15 格是列首尾钉框带进版框线——要人看，不能当结论。

`q_nb`＝本格与同列上下相邻槽位里最高的模型分（邻格被劈、并字时本格往往也错）。
`prio`：A＝模型报了（`cellq`／`pin`）并且读字没放行或点名要出页，或者没放行／点名的格自己或上下邻格模型分过门槛；
B＝只有模型报；C＝只是点名或没放行、模型分都低。先看 A，但 C 也要看完（「營」那类只有读字能报）。

用法::

    python scripts/cut_recheck.py -w <工作区> --book <册> [--products <产物根>] [--pages 1-50] [--ids 要出页的格.txt] \\
        --out <册>.recheck.tsv [--tiles <图目录>] [--raw-dir <原图目录>]

没有模型时的排序（`h`、`h_why` 两栏，有没有模型都算，numpy 就够）：`h`＝下面三项各自归一到 0–1 后取最大——
`gate` 出口闸产物里本格或上下邻格带 `cell_foreign_ink` 旗（带进邻字的墨占比 ÷0.2）；`cross` 本格上下界线上有墨穿过
（线上墨宽占格宽 ÷0.10）；`size` 格内墨迹高度偏离格距（高于 1.12 或矮于 0.62 倍，偏出量 ÷0.25）。**本页没有模型分时**
（`--net ""` 或缺原图／产物），没放行／点名的格 `h` ≥ `--h-min`（0.7）排 A。脉经第 2 册没放行的 337 格：`h` ≥0.7 的 67 格
里有 Sheldon 点的 5 格中的 4 格（模型的 A 档 63 格也是 4 格）；「營」那格两边都排不上来，所以 C 仍要看完。
**人钉格的筛查只有模型能做**（`pin`）：没装 torch 的机器筛不了人钉列，请到装了 torch 的机器跑，或把包标签发 CV2 代跑。

依赖：`numpy`、`opencv`（读图、出图）必需；`torch` 与权重 `models/cellq_v2/model.pt`（`guji model fetch`）只有 `cellq`／`pin`
两项要，缺了缺省报错退出（退出码 2），加 `--net ""` 走无模型排序。清单缺省按 `prio`、再按分数从高到低排（`--sort page` 按页序）。

`--tiles` 给了就每格出一张 1 倍图（左：原图；右：本格字块红框、同列上下各一格字块蓝框，取 `cell_shrink` 的 `bbox_page`；
本格切行的格绿细线），文件名 `p<页>_c<列>_<格>.png`，
清单里 `tile` 一栏是文件名。原图缺省按 `RunContext.raw_page`（与 cut_gate 同口径）；`--raw-dir` 改从目录读 `<页>.png`
（只有产物包、没拉原图时用）。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cellq_scan as _scan  # noqa: E402

FIELDS = ("book", "page", "col", "slot", "sub", "id", "manual", "reasons", "prio", "char", "doubts",
          "q_own", "q_head", "q_nb", "basis", "h", "h_why", "tile")
HEADS = ("foreign", "trunc", "merge", "split")
_ID = re.compile(r"^(?P<book>[^:]+):(?P<page>\d+):(?P<col>\d+):(?P<slot>\d+)(?P<sub>[ab]{0,2})$")


def parse_id(s: str) -> tuple[str, int, int, int, str] | None:
    """格号 `册:页:列:格[a|b]` → (册, 页, 列, 格, sub)；不是格号 → None。"""
    m = _ID.match(s.strip())
    return (m["book"], int(m["page"]), int(m["col"]), int(m["slot"]), m["sub"]) if m else None


def quad_tl(quad, width: int) -> tuple[int, int, int, int]:
    """`quad_page`（右上原点四角）→ 左上原点整数外接框。"""
    from open_guji_cv.feedback.cell_image import to_tl_box
    xs = [float(p[0]) for p in quad]
    ys = [float(p[1]) for p in quad]
    return to_tl_box([min(xs), min(ys), max(xs), max(ys)], width)


def ink_fit(binimg, box: tuple[int, int, int, int], min_ink: int = 20) -> tuple[int, int, int, int] | None:
    """框内收到墨迹的外接框；框内墨不到 `min_ink` 个像素 → None（空格不打分）。"""
    import numpy as np
    H, W = binimg.shape
    x0, y0, x1, y1 = max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3])
    sub = binimg[y0:y1, x0:x1]
    if x1 <= x0 or y1 <= y0 or int(sub.sum()) < min_ink:
        return None
    ys = np.where(sub.any(1))[0]
    xs = np.where(sub.any(0))[0]
    return int(x0 + xs[0]), int(y0 + ys[0]), int(x0 + xs[-1] + 1), int(y0 + ys[-1] + 1)


def pinned_cols(gray, row_segment: dict) -> tuple[list[dict], list[tuple[int, list[dict]]]]:
    """人钉的格 → `cell_quality.score_page` 的列输入（框＝钉框收到框内墨迹）与对应的 (列号, 格…)。"""
    from open_guji_cv.gates.cell_foreign import page_threshold
    binimg = gray < page_threshold(gray)
    W = gray.shape[1]
    cols, metas = [], []
    for cc in row_segment.get("columns") or []:
        whole = "manual_cells" in (cc.get("flags") or [])
        boxes, keep = [], []
        for c in cc.get("cells") or []:
            if c.get("kind") in ("blank", None) or not c.get("quad_page"):
                continue
            if not (whole or "manual" in (c.get("flags") or [])):
                continue
            b = ink_fit(binimg, quad_tl(c["quad_page"], W))
            if b is not None:
                boxes.append(b)
                keep.append(c)
        if boxes:
            cols.append({"boxes": boxes, "subs": [bool(c.get("sub")) for c in keep], "period": cc.get("period"),
                         "skip": [False] * len(keep)})
            metas.append((cc["col"], keep))
    return cols, metas


def page_scores(net: str, gray, char_index: dict, row_segment: dict, score_page=None) -> dict[tuple, dict]:
    """一页每格的模型分：自动格按最终字框（`basis`＝bbox），人钉格按钉框（`basis`＝pin）。键 (列, 格, sub)。"""
    out: dict[tuple, dict] = {}
    periods = {c["col"]: c.get("period") for c in row_segment.get("columns") or []}
    man = _scan.manual_keys(row_segment)
    for r in _scan.scan_page(net, gray, char_index, periods, None, man):
        if not r["manual"]:
            out[(r["col"], r["slot"], r["sub"] or "")] = {"q": r["max"], "head": max(HEADS, key=lambda h: r[h]), "basis": "bbox"}
    cols, metas = pinned_cols(gray, row_segment)
    if cols:
        if score_page is None:
            from open_guji_cv.gates import cell_quality as cq
            score_page = cq.score_page
        for (cno, keep), sc in zip(metas, score_page(net, gray, cols)):
            for c, s in zip(keep, sc):
                s = [float(v) for v in s]
                out[(cno, c.get("slot"), c.get("sub") or "")] = {"q": round(max(s), 3), "head": HEADS[s.index(max(s))], "basis": "pin"}
    return out


def gate_hits(manifest: dict | None) -> dict[tuple, float]:
    """出口闸产物（`row_segment_gate_manifest`）里带 `cell_foreign_ink` 旗的格 → 带进邻字的墨占比 `nb`。键 (列, 格, sub)。"""
    out: dict[tuple, float] = {}
    for col in (manifest or {}).get("columns") or []:
        for x in col.get("cells_foreign") or []:
            if "cell_foreign_ink" in (x.get("hits") or []):
                out[(col.get("col"), x.get("slot"), x.get("sub") or "")] = float(x.get("nb") or 0.0)
    return out


#: 无模型排序三项的归一尺度（都是比例，不是像素）：邻字墨占比、线上墨宽占格宽、墨高偏出格距的量；墨高的正常范围
H_GATE, H_CROSS, H_SIZE, H_TALL, H_SHORT = 0.2, 0.10, 0.25, 1.12, 0.62


def heur_page(binimg, row_segment: dict, gate: dict[tuple, float] | None = None) -> dict[tuple, dict]:
    """一页每格的无模型怀疑分 `h`（0–1）与来由 `why`（见模块头）。`binimg`：墨为真的页图；键 (列, 格, sub)。"""
    gate = gate or {}
    H, W = binimg.shape
    out: dict[tuple, dict] = {}
    for cc in row_segment.get("columns") or []:
        cno, per0 = cc["col"], float(cc.get("period") or 0.0)
        for c in cc.get("cells") or []:
            if c.get("kind") in ("blank", None) or not c.get("quad_page"):
                continue
            x0, y0, x1, y1 = quad_tl(c["quad_page"], W)
            x0, x1, y0, y1 = max(0, x0), min(W, x1), max(0, y0), min(H, y1 - 1)     # y1：下界线所在行（quad 右闭端）
            inset = int(0.1 * (x1 - x0))                                           # 两侧各让一成，避开界行与版框竖线
            xa, xb = x0 + inset, x1 - inset
            if xb - xa < 8 or y1 - y0 < 8:
                continue
            prof = binimg[:, xa:xb].sum(1)
            cross = max((float(prof[max(0, y - 1):y + 2].min()) for y in (y0, y1) if 0 < y < H - 1), default=0.0) / (xb - xa)
            ys = prof[y0:y1].nonzero()[0]
            ink_h = (ys[-1] - ys[0] + 1) / (per0 or (y1 - y0)) if len(ys) else 0.0
            size = max(ink_h - H_TALL, H_SHORT - ink_h, 0.0) if len(ys) else 0.0
            slot = c.get("slot")
            g = max((v for (gc, gs, _), v in gate.items() if gc == cno and gs is not None and slot is not None
                     and abs(gs - slot) <= 1), default=0.0)
            parts = [("gate", g, H_GATE), ("cross", cross, H_CROSS), ("size", size, H_SIZE)]
            h = float(max(min(v / k, 1.0) for _, v, k in parts))
            why = ",".join(f"{n}:{v:.2f}" for n, v, k in parts if v / k >= 0.3)
            out[(cno, slot, c.get("sub") or "")] = {"h": round(h, 3), "why": why}
    return out


def decide_rows(char_decide: dict | None) -> dict[tuple, dict]:
    """`char_decide` 一页 → 每格 {admit, char, doubts}。键 (列, 格, sub)。"""
    out: dict[tuple, dict] = {}
    for col in (char_decide or {}).get("columns") or []:
        for c in col.get("chars") or []:
            k = parse_id(str(c.get("id") or ""))
            if k:
                out[(k[2], k[3], k[4])] = {"admit": c.get("admit"), "char": c.get("char") or "", "doubts": c.get("doubts") or []}
    return out


def page_rows(page: int, row_segment: dict, scores: dict[tuple, dict], decide: dict[tuple, dict], listed: set[tuple],
              auto_min: float, pin_min: float, heur: dict[tuple, dict] | None = None, h_min: float = 0.7) -> list[dict]:
    """一页进清单的格（见模块头）。`listed`：本页点名的 (列, 格, sub)。`heur`：`heur_page` 的结果；本页没有模型分
    （`scores` 空）时，没放行／点名的格 `h` ≥ `h_min` 排 A。"""
    heur = heur or {}
    man = _scan.manual_keys(row_segment)
    rows = []
    for cc in row_segment.get("columns") or []:
        cno = cc["col"]
        cells = [c for c in cc.get("cells") or [] if c.get("kind") not in ("blank", None)]
        for c in cells:
            k = (cno, c.get("slot"), c.get("sub") or "")
            is_man = (cno, None, None) in man or (cno, c.get("slot"), c.get("sub") or None) in man
            s = scores.get(k) or {}
            d = decide.get(k) or {}
            why = []
            if k in listed:
                why.append("listed")
            if d.get("admit") is False:
                why.append("unadmit")
            if s and s["basis"] == "bbox" and s["q"] >= auto_min:
                why.append("cellq")
            if s and s["basis"] == "pin" and s["q"] >= pin_min:
                why.append("pin")
            if not why:
                continue
            nb = max((v["q"] for kk, v in scores.items() if kk[0] == cno and kk[1] is not None and c.get("slot") is not None
                      and abs(kk[1] - c["slot"]) <= 1), default=0.0)
            model = "cellq" in why or "pin" in why
            hh = heur.get(k) or {}
            near = max(float(s.get("q") or 0.0), nb) >= min(auto_min, pin_min) or (not scores and hh.get("h", 0.0) >= h_min)
            prio = "A" if (model and len(why) > 1) or (not model and near) else "B" if model else "C"
            rows.append({"page": page, "col": cno, "slot": c.get("slot"), "sub": c.get("sub") or "", "manual": int(is_man),
                         "reasons": ",".join(why), "prio": prio,
                         "char": d.get("char", ""), "doubts": "；".join(d.get("doubts") or []),
                         "q_own": s.get("q", ""), "q_head": s.get("head", ""), "q_nb": round(nb, 3), "basis": s.get("basis", ""),
                         "h": hh.get("h", ""), "h_why": hh.get("why", "")})
    return rows


def tile(page_img, row_segment: dict, char_index: dict | None, col: int, slot, sub: str, pad: int = 14):
    """一格的 1 倍图：左原图、右叠框。格不在 → None。

    红＝本格字块、蓝＝同列上下各一槽位的字块，都取 `cell_shrink` 的 `bbox_page`（下游读字裁的就是它；画框规矩见
    guji-agent「审阅页」：不拿 `bbox_col` 当页坐标，不拿切行的格 `quad_page` 当字框）。绿细线＝本格在 `row_segment` 里切行的格
    （`quad_page`，看界线落在哪；人钉格即钉的框）。字块被 `cell_shrink` 清空、`char_index` 里没有的格，只有绿框。"""
    import cv2
    import numpy as np
    from open_guji_cv.feedback.cell_image import to_tl_box
    img = page_img if page_img.ndim == 3 else cv2.cvtColor(page_img, cv2.COLOR_GRAY2BGR)
    H, W = img.shape[:2]
    cc = next((c for c in row_segment.get("columns") or [] if c["col"] == col), None)
    if cc is None or slot is None:
        return None
    cut = next((quad_tl(c["quad_page"], W) for c in cc.get("cells") or []
                if c.get("quad_page") and c.get("slot") == slot and (c.get("sub") or "") == sub), None)
    if cut is None:
        return None
    own, near = None, []
    for c in next((x.get("chars") or [] for x in (char_index or {}).get("columns") or [] if x["col"] == col), []):
        if not c.get("bbox_page") or c.get("slot") is None or abs(c["slot"] - slot) > 1:
            continue
        b = to_tl_box(c["bbox_page"], W)
        if c["slot"] == slot and (c.get("sub") or "") == sub:
            own = b
        else:
            near.append(b)
    bs = near + [cut] + ([own] if own else [])
    x0, y0 = max(0, min(b[0] for b in bs) - pad), max(0, min(b[1] for b in bs) - pad)
    x1, y1 = min(W, max(b[2] for b in bs) + pad), min(H, max(b[3] for b in bs) + pad)
    raw = img[y0:y1, x0:x1].copy()
    ov = raw.copy()
    for b, bgr in [(cut, (0, 160, 0))] + [(b, (255, 0, 0)) for b in near] + ([(own, (0, 0, 255))] if own else []):
        cv2.rectangle(ov, (b[0] - x0, b[1] - y0), (b[2] - 1 - x0, b[3] - 1 - y0), bgr, 1)
    gap = np.full((raw.shape[0], 6, 3), 255, raw.dtype)
    return np.hstack([raw, gap, ov])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-w", "--workspace", required=True)
    ap.add_argument("--book", required=True)
    ap.add_argument("--products", default=None)
    ap.add_argument("--pages", default="")
    ap.add_argument("--ids", default="", help="要上标注页的格号，每行一个（册:页:列:格[a|b]）")
    ap.add_argument("--net", default="cellq_v2", help="字框质量模型；给空串就不调模型")
    ap.add_argument("--auto-min", type=float, default=0.9, help="自动格模型分 ≥ 它进清单")
    ap.add_argument("--pin-min", type=float, default=0.95, help="人钉格（按钉框打分）模型分 ≥ 它进清单")
    ap.add_argument("--h-min", type=float, default=0.7, help="本页没有模型分时，没放行／点名的格无模型怀疑分 h ≥ 它排 A")
    ap.add_argument("--sort", choices=("prio", "page"), default="prio", help="清单排序：prio＝先档位再分数从高到低；page＝页序")
    ap.add_argument("--raw-dir", default="", help="原图目录（<页>.png）；缺省按 RunContext.raw_page")
    ap.add_argument("--tiles", default="", help="出 1 倍格图的目录")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    ws = str(Path(a.workspace).resolve())
    os.environ.setdefault("GUJI_WORKSPACE", ws)
    prod = Path(a.products).resolve() if a.products else Path(ws) / "products"
    out_path, tiles_dir = Path(a.out).resolve(), (Path(a.tiles).resolve() if a.tiles else None)
    raw_dir = Path(a.raw_dir).resolve() if a.raw_dir else None
    listed: dict[int, set[tuple]] = {}
    if a.ids:
        for line in Path(a.ids).read_text(encoding="utf-8").splitlines():
            k = parse_id(line)
            if k and k[0] == a.book:
                listed.setdefault(k[1], set()).add((k[2], k[3], k[4]))
    os.chdir(ws)
    import cv2
    from open_guji_cv.core.book import _expand_pages
    if a.net:
        from open_guji_cv.gates import cell_quality as cq
        why = cq.unusable(a.net)
        if why:
            print(f"✗ {why}，模型分算不了。加 --net \"\" 走无模型排序（h 栏；人钉格筛不了，见脚本头）", file=sys.stderr)
            return 2
    ctx = None
    if raw_dir is None:
        from open_guji_cv.core.book import load_book
        from open_guji_cv.core.step import RunContext
        from open_guji_cv.products import kinds as _k  # noqa: F401
        from open_guji_cv.products.cache import ImageCache
        from open_guji_cv.products.store import ProductStore
        ctx = RunContext(load_book(a.book), ProductStore(), ImageCache(), log=lambda s: None)
        ctx.step_id = "cut_gate"
    root = prod / a.book
    pages = set(_expand_pages([a.pages])) if a.pages else None
    if tiles_dir:
        tiles_dir.mkdir(parents=True, exist_ok=True)
    has_cd = (root / "char_decide").is_dir()      # 旧管线的包（cv 0.7）没有 char_decide，定字结果在 seed_admit，同形状
    n = {"A": 0, "B": 0, "C": 0}
    out_rows: list[dict] = []
    for f in sorted((root / "row_segment").glob("p*.json")):
        page = int(f.stem[1:])
        if pages is not None and page not in pages:
            continue
        rs = _scan._layer(f, "cells") or {}
        ci = _scan._layer(root / "cell_shrink" / f.name, "char_index")
        cd = (_scan._layer(root / "char_decide" / f.name, "char_decide") if has_cd
              else _scan._layer(root / "seed_admit" / f.name, "seed_admit"))
        gray = bgr = None
        try:
            if raw_dir is not None:
                bgr = cv2.imread(str(raw_dir / f"{page}.png"))
                gray = None if bgr is None else cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            else:
                gray = ctx.raw_page(page)
        except Exception as e:  # noqa: BLE001
            print(f"p{page}: 原图取不到（{e}）", file=sys.stderr)
        scores = {}
        if a.net and ci and gray is not None and getattr(gray, "ndim", 0) == 2:
            scores = page_scores(a.net, gray, ci, rs)
        elif a.net:
            print(f"p{page}: 缺原图或 cell_shrink 产物，本页不出模型分", file=sys.stderr)
        heur = {}
        if gray is not None and getattr(gray, "ndim", 0) == 2:
            from open_guji_cv.gates.cell_foreign import page_threshold
            gm = (_scan._layer(root / "cut_gate" / f.name, "row_segment_gate_manifest")
                  or _scan._layer(root / "row_segment_gate" / f.name, "row_segment_gate_manifest"))
            heur = heur_page(gray < page_threshold(gray), rs, gate_hits(gm))
        for r in page_rows(page, rs, scores, decide_rows(cd), listed.get(page, set()), a.auto_min, a.pin_min, heur, a.h_min):
            r["book"] = a.book
            r["id"] = f"{a.book}:{page}:{r['col']}:{r['slot']}{r['sub']}"
            if tiles_dir is not None and gray is not None:
                t = tile(bgr if bgr is not None else gray, rs, ci, r["col"], r["slot"], r["sub"])
                if t is not None:
                    r["tile"] = f"p{page:04d}_c{r['col']:02d}_{r['slot']}{r['sub']}.png"
                    cv2.imwrite(str(tiles_dir / r["tile"]), t)
            n[r["prio"]] += 1
            out_rows.append(r)
    if a.sort == "prio":
        out_rows.sort(key=lambda r: (r["prio"], -max(float(r["q_own"] or 0.0), float(r["q_nb"] or 0.0), float(r["h"] or 0.0))))
    with open(out_path, "w", encoding="utf-8", newline="") as fo:
        w = csv.DictWriter(fo, FIELDS, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(out_rows)
    print(f"{a.book}：进清单 {sum(n.values())} 格（A {n['A']}、B {n['B']}、C {n['C']}）"
          + ("" if a.net else "【无模型：人钉格没筛，A 档按 h 排】") + f" → {out_path}"
          + (f"；图 {tiles_dir}" if tiles_dir else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
