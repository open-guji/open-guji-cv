"""逐线切分候选（lattice，CV2 2026-12-01）：一列里每条现役切线附近的候选切线，带第二步自己的分。只出候选、不挑。

schema 见 `doc/2-切字/切分多备选.md`「候选切线 lattice」；下游（挑路归第四步，段分归第三步）怎么读见 `doc/参考/跨板块接口.md` 第二节。
本模块只依赖 numpy／cv2，输入是列图与本列已切好的格，不读任何下游产物（G1）。

轨（`track`）：`main`＝整列一轨（本列没有雙行小注）；有雙行小注的列出 `jiazhu_a`、`jiazhu_b` 两轨，各＝正文格＋本半行的小注格，
小注格所在的行只看本半行的 x 范围。正文格之间的线两轨各出一条（y 相同、lid 不同）。

候选来源（`origin`，同一条线多个来源用 `+` 连）：
- `cur`     现役切线（首格上沿、相邻两格中线、末格下沿）；
- `gap`     墨谷里的白缝（平滑行墨 < `GAP_INK`）：窄缝取缝中，宽缝（≥ `GAP_WIDE`×格距）取上下两端各退 `GAP_INSET` 行；
- `valley`  墨谷里不白的谷（粘连处）：行墨局部极小，且不高于两侧峰的 `VALLEY_REL`；
- `prior`   上一条现役线往下、下一条现役线往上各推一个格距（粘连处没有谷时的线位）；
- `fill`    补洞：窗口范围内相邻候选隔得超过 `FILL` 格距处补的线（粘连成片、既无谷也不在格距推线上的线位）；
- `slot-1`／`slot+1`  连着的正文字段按「少一格／多一格」均分的格位（`n_alt` 给了才出）。
分（`feat`）：`ink` 平滑行墨占比、`cross` 直线穿过的墨像素数、`judge` 字间界线判官分（给了模型名才有）。
直线穿墨而折线能绕开（穿墨 ≤ 直线的 `SEAM_GAIN`）的候选另带 `feat.seam_ink`（折线穿墨像素）。折线本身不落盘（占候选体积的三成），
要用时拿列图现算：`seam_of(列图墨, y, 轨在该行的 x 范围)`，与出分时是同一条。

落盘（`pack`／`unpack`）：一轨一条 `{track, y: […], origin: […], ink: […], cross: […], near_k: […], judge?: […], seam_ink?: {下标: 值},
removable?: [下标…]}`，按 y 排的平行数组；`origin` 用单字母串（`ORIGIN_CODE`：c 现役、g 白缝、v 谷、p 格距推线、f 补洞、-／+ 少一格／多一格）。
`unpack` 还原成逐条 dict 并补上 `lid`。逐条 dict 的写法比它大六倍（史記一页 cells 产物 +90%）。
"""
from __future__ import annotations

import statistics

import numpy as np

#: 修订号：候选出法一改就加一，开了 `row_segment.lattice` 的书据此判过期（关着的书参数里不出现）。
LATTICE_REV = 1

GAP_INK = 0.02        # 平滑行墨低于它算白缝
GAP_WIDE = 0.25       # 白缝高 ≥ 这么多格距：取两端而不是缝中
GAP_INSET = 2         # 宽缝两端各退几行
VALLEY_REL = 0.6      # 不白的谷：谷底行墨 ≤ 两侧峰（±0.35 格距内）较低者的这个比例
MIN_SEP = 0.12        # 两条候选至少隔这么多格距（否则并成一条，来源合并；覆盖容差是 0.15 字高）
MERGE_MAX = 1.4       # 现役线可删（removable）：删掉后上下两格合起来 ≤ 这么多格距
SEAM_GAIN = 0.5       # 折线穿墨 ≤ 直线穿墨的这个比例才带 seam
DIVERSE = 0.25         # 窗内取候选：先取彼此隔开这么多格距的
FILL = 0.3            # 补洞：相邻候选隔得超过这么多格距就补（`fill`）
FILL_SNAP = 0.05      # 补的线在等分点 ± 这么多格距内挑行墨最少的一行
RANK_SUSP = 1.0       # 总数超上限时：现役线可疑度的权重（先留可疑线附近的候选）
SUSP_H_FREE = 0.08    # 可疑度：格高偏离格距在这个比例以内不算
RANK_PRIOR = 0.03     # 筛选排序：格距推线／均分格位的加分（按「穿墨占轨宽比例」算）
RANK_JUDGE = 0.1      # 筛选排序：判官分的权重


#: 落盘时 origin 的单字母码（`pack`／`unpack`）
ORIGIN_CODE = {"cur": "c", "gap": "g", "valley": "v", "prior": "p", "fill": "f", "slot-1": "-", "slot+1": "+"}
_CODE_ORIGIN = {v: k for k, v in ORIGIN_CODE.items()}


def pack(rows: list[dict]) -> list[dict]:
    """`column_lattice` 的逐条 dict → 落盘的按轨平行数组（见模块头）。"""
    out: list[dict] = []
    for t in dict.fromkeys(r["track"] for r in rows):
        rs = [r for r in rows if r["track"] == t]
        d: dict = {"track": t, "y": [r["y"] for r in rs],
                   "origin": ["".join(ORIGIN_CODE[o] for o in r["origin"].split("+")) for r in rs],
                   "ink": [r["feat"]["ink"] for r in rs], "cross": [r["feat"]["cross"] for r in rs],
                   "near_k": [r["near_k"] for r in rs]}
        if any("judge" in r["feat"] for r in rs):
            d["judge"] = [r["feat"].get("judge") for r in rs]
        si = {str(i): r["feat"]["seam_ink"] for i, r in enumerate(rs) if "seam_ink" in r["feat"]}
        if si:
            d["seam_ink"] = si
        rm = [i for i, r in enumerate(rs) if r.get("removable")]
        if rm:
            d["removable"] = rm
        out.append(d)
    return out


def unpack(packed: list[dict] | None) -> list[dict]:
    """落盘的按轨平行数组 → 逐条 dict（`lid`、`track`、`y`、`origin`、`feat`、`near_k`、可选 `removable`）。"""
    rows: list[dict] = []
    for d in packed or []:
        t = d["track"]
        si = d.get("seam_ink") or {}
        rm = set(d.get("removable") or ())
        for i, y in enumerate(d["y"]):
            feat = {"ink": d["ink"][i], "cross": d["cross"][i]}
            if "judge" in d and d["judge"][i] is not None:
                feat["judge"] = d["judge"][i]
            if str(i) in si:
                feat["seam_ink"] = si[str(i)]
            r = {"lid": _lid(t, y), "track": t, "y": y, "origin": "+".join(_CODE_ORIGIN[c] for c in d["origin"][i]),
                 "feat": feat, "near_k": d["near_k"][i]}
            if i in rm:
                r["removable"] = True
            rows.append(r)
    return rows


def seam_of(ink: np.ndarray, y: float, xr: tuple[int, int]):
    """候选线 y 处的折线（列图坐标拐点 [[x, y]…]）与穿墨像素；`ink`＝列图二值墨（True＝墨），`xr`＝轨在该行的 x 范围。"""
    return _seam(ink, y, xr, 0.0)


def _is_jz(c) -> bool:
    return str(c.kind).startswith("jiazhu") and c.sub in ("a", "b")


def tracks_of(cells) -> dict[str, list]:
    """本列的轨：{轨名: 按 y 排的格}。blank 不进轨。"""
    body = [c for c in cells if c.kind not in ("blank", None)]
    subs = sorted({c.sub for c in body if _is_jz(c)})
    if not subs:
        return {"main": sorted(body, key=lambda c: c.y0)} if body else {}
    return {f"jiazhu_{s}": sorted((c for c in body if not _is_jz(c) or c.sub == s), key=lambda c: c.y0) for s in subs}


def track_lines(seq) -> list[float]:
    """一轨的现役切线：首格上沿、相邻两格（上格下沿＋下格上沿）中点、末格下沿。"""
    if not seq:
        return []
    return [seq[0].y0] + [(seq[i - 1].y1 + seq[i].y0) / 2 for i in range(1, len(seq))] + [seq[-1].y1]


def _row_ink(ink: np.ndarray, seq, content_x) -> np.ndarray:
    """一轨的行墨占比：正文格所在行看整条文字带，小注格所在行只看本半行。"""
    h, w = ink.shape
    x_lo, x_hi = (int(round(content_x[0])), int(round(content_x[1]))) if content_x else (0, w)
    x_lo, x_hi = max(0, x_lo), max(x_lo + 1, min(w, x_hi))
    curve = ink[:, x_lo:x_hi].mean(axis=1)
    for c in seq:
        if _is_jz(c):
            a, b = max(0, int(round(c.x0))), min(w, int(round(c.x1)))
            y0, y1 = max(0, int(round(c.y0))), min(h, int(round(c.y1)))
            if b > a and y1 > y0:
                curve[y0:y1] = ink[y0:y1, a:b].mean(axis=1)
    return curve


def _x_at(seq, y: float, content_x, w: int) -> tuple[int, int]:
    for c in seq:
        if _is_jz(c) and c.y0 <= y < c.y1:
            return max(0, int(round(c.x0))), min(w, int(round(c.x1)))
    if content_x:
        return max(0, int(round(content_x[0]))), min(w, int(round(content_x[1])))
    return 0, w


def _gaps(cs: np.ndarray, lo: int, hi: int) -> list[tuple[int, int]]:
    """[lo, hi) 里平滑行墨 < GAP_INK 的连续段 [(y0, y1)…]（闭区间）。"""
    out, y = [], lo
    while y < hi:
        if cs[y] < GAP_INK:
            y0 = y
            while y + 1 < hi and cs[y + 1] < GAP_INK:
                y += 1
            out.append((y0, y))
        y += 1
    return out


def _valleys(cs: np.ndarray, lo: int, hi: int, reach: int) -> list[int]:
    """[lo, hi) 里不白的谷：局部极小，且谷底 ≤ 两侧 `reach` 行内峰值较低者 × VALLEY_REL。"""
    out = []
    for y in range(max(lo, 2), min(hi, len(cs) - 2)):
        v = cs[y]
        if v < GAP_INK or not (v <= cs[y - 1] and v <= cs[y + 1] and (v < cs[y - 2] or v < cs[y + 2])):
            continue
        up = cs[max(0, y - reach):y].max(initial=0.0)
        dn = cs[y + 1:y + 1 + reach].max(initial=0.0)
        if v <= VALLEY_REL * min(up, dn):
            if out and y - out[-1] < 4:
                if v < cs[out[-1]]:
                    out[-1] = y
                continue
            out.append(y)
    return out


def _lid(track: str, y: float) -> str:
    """候选线的号：轨名首字母（m／a／b）＋ y 的十分之一像素整数。同列内唯一（两条候选至少隔 MIN_SEP 格距），随 y 稳定。"""
    return f"{'m' if track == 'main' else track[-1]}{int(round(y * 10))}"


def column_lattice(col_gray: np.ndarray, content_x, cells, period: float | None, *, ink_threshold: int = 128,
                   win: float = 0.6, per_win: int = 4, max_mult: float = 4.0, judge=None,
                   n_alt: bool = False, seam: bool = True, select: bool = True,
                   fill: bool = True, keep: float = 0.0, seam_points: bool = False,
                   debug: bool = False) -> list[dict]:
    """一列的候选切线。`cells`＝本列的格（CellRec 或同形对象）；返回按 (轨, y) 排的 dict 表（见模块头）。
    `judge`＝字间界线判官：`(文字带灰度图, [y…], 格距) -> 每个 y 的分`（row_segment 传 `boundary_net.score` 的包装；本模块在原语层，不 import 它）。

    成本上限：每条现役线 ±`win` 格距窗内至多留 `per_win` 条非现役候选（离上下现役线都超过窗口的——只出在高格里——按格另算，同样至多 `per_win` 条），
    一轨总数 ≤ `max_mult`×现役线数。非现役候选还要过留舍分：自身穿墨占轨宽的比例（有折线按折线算；白缝记 −1；格距推线减
    `RANK_PRIOR`、有判官分再减 `RANK_JUDGE`×分）减去所归现役线的可疑度（现役线穿墨比例＋上下格高偏离格距）≤ `keep` 才留——
    现役线干净、格高匀的地方只留白缝，可疑的地方才多给。`select=False` 不做筛选（量覆盖上限用）。"""
    ink = (col_gray < ink_threshold)
    h, w = ink.shape
    inkf = ink.astype(np.float32)
    out: list[dict] = []
    for track, seq in tracks_of(cells).items():
        lines = track_lines(seq)
        if len(lines) < 2:
            continue
        hs = [b - a for a, b in zip(lines, lines[1:]) if b - a > 1]
        pitch = float(statistics.median(hs)) if hs else float(period or 0)
        if period and (pitch < 0.5 * period or pitch > 1.6 * period) and not any(_is_jz(c) for c in seq):
            pitch = float(period)
        if pitch <= 4:
            continue
        curve = _row_ink(inkf, seq, content_x)
        cs = np.convolve(curve, np.ones(5) / 5, mode="same")
        sep = max(3.0, MIN_SEP * pitch)
        pool: dict[int, dict] = {}       # 整数 y → 候选

        def add(y: float, origin: str, **kw) -> None:
            yi = int(round(min(max(y, 0), h - 1)))
            near = min(pool, key=lambda q: abs(q - yi), default=None)
            if near is not None and abs(near - yi) < sep:
                d = pool[near]
                if origin == "cur" and "cur" not in d["origin"]:      # 现役线的位置优先
                    d = pool.pop(near)
                    d["y"] = float(y)
                    pool[yi] = d
                if origin not in d["origin"]:
                    d["origin"].append(origin)
                d.update(kw)
                return
            pool[yi] = {"y": float(y), "origin": [origin], **kw}

        for k, y in enumerate(lines):
            add(y, "cur", cur_k=k)
        lo_all = int(max(0, lines[0] - win * pitch))
        hi_all = int(min(h, lines[-1] + win * pitch))
        for y0, y1 in _gaps(cs, lo_all, hi_all):
            if y1 - y0 + 1 >= GAP_WIDE * pitch:
                add(y0 + GAP_INSET, "gap", gap=(y0, y1))
                add(y1 - GAP_INSET, "gap", gap=(y0, y1))
            else:
                add((y0 + y1) / 2, "gap", gap=(y0, y1))
        for y in _valleys(cs, lo_all, hi_all, int(0.35 * pitch)):
            add(y, "valley")
        for k in range(1, len(lines) - 1):
            for y in (lines[k - 1] + pitch, lines[k + 1] - pitch):
                if lines[k - 1] + 0.4 * pitch < y < lines[k + 1] - 0.4 * pitch:
                    add(y, "prior")
        if n_alt:
            i = 0
            while i < len(seq):
                j = i
                while j < len(seq) and seq[j].kind == "char":
                    j += 1
                n = j - i
                if n >= 3:
                    top, bot = lines[i], lines[j]
                    for m, name in ((n - 1, "slot-1"), (n + 1, "slot+1")):
                        for q in range(1, m):
                            add(top + (bot - top) * q / m, name)
                i = max(j, i + 1)

        if fill:
            # 补洞：窗口范围内（首线上、末线下各 win 格距），相邻两条候选隔得超过 FILL 格距（覆盖容差的两倍）就在中间补，落在附近行墨最少的一行
            ys_ = sorted({float(lo_all), float(hi_all - 1)} | {d["y"] for d in pool.values() if lo_all <= d["y"] < hi_all})
            snap = max(1, int(FILL_SNAP * pitch))
            for a_, b_ in zip(ys_, ys_[1:]):
                m = int(np.ceil((b_ - a_) / (FILL * pitch))) - 1
                for q in range(1, m + 1):
                    y = a_ + (b_ - a_) * q / (m + 1)
                    lo, hi = max(0, int(y) - snap), min(h, int(y) + snap + 1)
                    add(lo + int(np.argmin(cs[lo:hi])), "fill")

        # 归到最近的现役线，算分
        cur = np.array(lines)
        cands = []
        for yi, d in pool.items():
            y = d["y"]
            k = int(np.argmin(np.abs(cur - y)))
            x0, x1 = _x_at(seq, y, content_x, w)
            row = int(round(min(max(y, 0), h - 1)))
            d.update(track=track, near_k=k, dist=abs(float(cur[k]) - y) / pitch,
                     feat={"ink": round(float(cs[row]), 3), "cross": int(ink[row, x0:x1].sum())}, _x=(x0, x1))
            cands.append(d)
        if judge is not None:
            x_lo, x_hi = (int(round(content_x[0])), int(round(content_x[1]))) if content_x else (0, w)
            gcol = col_gray[:, max(0, x_lo):max(x_lo + 1, x_hi)]
            ps = judge(gcol, [int(round(d["y"])) for d in cands], pitch)
            for d, p_ in zip(cands, ps):
                d["feat"]["judge"] = round(float(p_), 3)

        if seam:
            for d in cands:
                if d["feat"]["cross"] > 0:
                    sm = _seam(ink, d["y"], d["_x"], pitch)
                    if sm is not None and sm[1] <= SEAM_GAIN * d["feat"]["cross"]:
                        d["_seam"] = sm

        # 现役线的可疑度：直线穿墨占轨宽的比例 ＋ 上下两格高度偏离格距的程度（封顶 1）。总数超上限时先留可疑线附近的候选。
        cur_d = {d["cur_k"]: d for d in cands if "cur" in d["origin"]}
        susp = np.zeros(len(lines))
        for k in range(len(lines)):
            d = cur_d.get(k)
            v = 0.0
            if d is not None:
                eff = d["_seam"][1] if "_seam" in d else d["feat"]["cross"]
                v += eff / max(d["_x"][1] - d["_x"][0], 1)
            for a_, b_ in ((k - 1, k), (k, k + 1)):
                if 0 <= a_ and b_ < len(lines):
                    v += max(0.0, abs((lines[b_] - lines[a_]) - pitch) / pitch - SUSP_H_FREE)
            susp[k] = min(1.0, v)

        def rank(d) -> float:
            """越小越先留：直线（或折线）穿墨占轨宽的比例，减去判官分、格距推线的加分。"""
            if "gap" in d["origin"]:
                return -1.0 + d["dist"] * 1e-3
            x0, x1 = d["_x"]
            eff = d["_seam"][1] if "_seam" in d else d["feat"]["cross"]
            v = eff / max(x1 - x0, 1)
            if "prior" in d["origin"] or "slot-1" in d["origin"] or "slot+1" in d["origin"]:
                v -= RANK_PRIOR
            j = d["feat"].get("judge")
            if j is not None:
                v -= RANK_JUDGE * j
            return v

        def score_of(d) -> float:
            """候选的留舍分（越小越该留）：自身的穿墨比例（白缝 −1）减去它所归现役线的可疑度。"""
            return rank(d) - RANK_SUSP * float(susp[d["near_k"]])

        kept: list[dict] = [d for d in cands if "cur" in d["origin"]]
        rest = [d for d in cands if "cur" not in d["origin"]]
        if select:
            by_k: dict = {}
            for d in rest:
                if score_of(d) > keep:
                    continue
                if d["dist"] <= win:
                    by_k.setdefault(("k", d["near_k"]), []).append(d)
                elif cur[0] < d["y"] < cur[-1]:      # 离上下现役线都超过窗口：只会出在高于 2×win 格距的格里，按格另算
                    by_k.setdefault(("t", int(np.searchsorted(cur, d["y"]))), []).append(d)
            extra: list[dict] = []
            for lst in by_k.values():
                extra += _pick_spread(sorted(lst, key=rank), per_win, DIVERSE * pitch)
            cap = int(max_mult * len(lines)) - len(kept)
            if len(extra) > cap:
                extra = sorted(extra, key=score_of)[:max(0, cap)]
            kept += extra
        else:
            kept += rest
        kept.sort(key=lambda d: d["y"])
        for d in kept:
            is_cur = "cur" in d["origin"]
            rec = {"lid": _lid(track, d["y"]), "track": track, "y": round(d["y"], 1), "origin": "+".join(d["origin"]),
                   "feat": d["feat"], "near_k": d["near_k"]}
            if is_cur:
                k = d["cur_k"]
                if 0 < k < len(lines) - 1 and lines[k + 1] - lines[k - 1] <= MERGE_MAX * pitch:
                    rec["removable"] = True
            if debug and not is_cur:
                rec["_rk"] = round(score_of(d), 4)
                rec["_susp"] = round(float(susp[d["near_k"]]), 3)
            if "_seam" in d:
                rec["feat"]["seam_ink"] = d["_seam"][1]
                if seam_points:
                    rec["seam"] = d["_seam"][0]
            out.append(rec)
    return out


def _pick_spread(ranked: list[dict], n: int, min_gap: float) -> list[dict]:
    """按次序取 n 条，先跳过离已取的不到 `min_gap` 的（窗里的名额别都给挤在一处的几条）；不够再按次序补。"""
    got: list[dict] = []
    for d in ranked:
        if len(got) >= n:
            break
        if all(abs(d["y"] - g["y"]) >= min_gap for g in got):
            got.append(d)
    for d in ranked:
        if len(got) >= n:
            break
        if not any(d is g for g in got):
            got.append(d)
    return got


def _seam(ink: np.ndarray, y: float, xr: tuple[int, int], pitch: float):
    """直线 y 附近最少穿墨的折线（`seg.seam.find_seam`）→ (拐点 [[x, y]…], 穿墨像素) 或 None。"""
    from .seam import find_seam, seam_ink
    x0, x1 = xr
    if x1 - x0 < 8:
        return None
    sub = ink[:, x0:x1]
    try:
        s = find_seam(sub, int(round(y)))
    except Exception:  # noqa: BLE001
        return None
    if s is None:
        return None
    s = np.asarray(s).astype(int)
    pts = [[x0, int(s[0])]] + [[x0 + i, int(s[i])] for i in range(1, len(s)) if s[i] != s[i - 1]]
    return pts, int(seam_ink(sub, s))
