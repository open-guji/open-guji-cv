"""卷首页题列的「字形模板 DP 对位」（WYG P0-D，2026-12，三国志线）。

为什么要它
----------
卷首叶（欽定四庫全書／魏志卷N／撰者／注者）的前几列是大字，又常被朱红印泥压着：印泥斑点和印文笔画
在几何切里成块成串，格网切把印泥当字、把字切碎或并格（三国志 24 页、汉书各册 p2、后汉书同类页）。
这些列的字串参校本（殆知阁，`page_ref_lines`）是已知的，字数＝格数——所以不必再「找」格线，
只要在列的 y 轴上给每个参校字找一个最像它的墨窗：

1. 每个参校字从字形库（`GlyphDB` 刻例原图 `patch_png`）取最多 `K` 个样本做模板
   （墨紧外框 → 32×32 → 糊 → 去均值单位化，同时记宽高比）；
2. 本列取去斑后的墨（`roster_segment.prepare` ＋ `drop_stain_specks`），在 y 轴上做 DP：
   边界 y0<y1<…<yn（步长 `STEP` px），窗长限 0.55–1.5em，段代价 ＝ 1 − max(模板 NCC) ＋ 宽高比差
   ＋ 窗长偏离 1em 的小罚；窗间空隙里的墨按量罚（防印泥斑被吞进字里）、窗重叠罚；列首列尾外的残墨加罚；
3. 窗 → 格线（相邻窗中点；首尾外延 `END_PAD` px；首尾格高封顶 `HEAD_CAP` em）。

本模块只放纯函数（不碰 Step、不读产物），Step 里的路由见 `steps/row_segment._cover_tpl`。

守卫（都写在代码里，缺省值见各常量；Step 参数 `cover_tpl_*` 可调）
----------------------------------------------------------------
* **干净页不用**：DP 窗内墨的跨度 / 字数 > `CLEAN_PITCH` em（字距疏，名单页、稀疏页，DP 窗长上限 1.5em 装不下；不用整列墨跨度，印泥斑点会把它拉满）→ 这一列不动；
* **只用于印泥压字的列**（路由里查印章产物，列与印框相交才用）；
* **首尾格夹到 `HEAD_CAP` em**（斑点把首尾格撑高会出 TALL，三国志 13:99:2）；
* **对位不错移**：DP 平均代价 > `MAX_COST`、或有任一字窗代价 > `MAX_CELL_COST`（该字没找到像样的墨）→ 退回原切法；
  窗不能落到列图之外；DP 总格数恒＝参校本字数，所以不会出现补格后整列错一位而格数不变的情形以外的错移——
  这一情形由上面的代价闸挡。
"""
from __future__ import annotations

import io
import sqlite3
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

REV = 4               # 出法修订号：改 DP／守卫的行为就加一（开着 cover_tpl_dp 的书据此判过期，tpl_dp 不在 row_segment 的 code_deps 里）
S = 32                 # 模板/窗向量边长
K = 6                  # 每字模板数
STEP = 4               # DP 位置步长 px
LO, HI = 0.55, 1.5     # 窗长 / em
END_PAD = 6            # 首尾格线外延 px
HEAD_CAP = 1.4         # 首尾格高上限 / em
CLEAN_PITCH = 1.45     # DP 窗内墨跨度/字数 > 此 × em ＝ 干净稀疏列，不用
MAX_COST = 0.85        # 平均窗代价上限（大字题名列与字形库正文刻例风格不同，真对位的列也有 0.6–0.75）
MAX_CELL_COST = 0.95   # 单字窗代价上限（0.8 ＝ 字形库没有该字的缺省代价，允许；> 0.95 ＝ 没找到墨）
MIN_N = 3              # 字数少于此不做
MAX_OUT = 0.10         # 窗外笔画块墨量占比上限（窗没盖住真字）


def norm_crop(m: np.ndarray) -> tuple[np.ndarray, float] | None:
    """二值墨块 → 紧外框 → S×S → 糊 → 去均值单位化。返回 (向量, 宽高比) 或 None。"""
    ys, xs = np.nonzero(m)
    if len(ys) < 20:
        return None
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    c = m[y0:y1, x0:x1].astype(np.float32)
    h, w = c.shape
    im = Image.fromarray((c * 255).astype(np.uint8)).resize((S, S), Image.BILINEAR)
    a = ndi.gaussian_filter(np.asarray(im, np.float32) / 255, 1.2)
    a = a - a.mean()
    n = float(np.linalg.norm(a))
    if n < 1e-6:
        return None
    return (a / n).ravel(), h / max(w, 1)


Bank = dict[str, list[tuple[np.ndarray, float]]]
_BANKS: dict[tuple, Bank] = {}


def load_bank(db_path: str | Path, fingerprint: str, chars: set[str], k: int = K) -> Bank:
    """字形库里 `chars` 每个字取 ≤k 个刻例做模板（按实例号排序后均匀抽，确定性）。库不在 → 空表（全按缺省代价，再被代价闸挡掉）。

    按 (库路径, 库指纹) 缓存已取过的字，同一进程多页只查一次库。"""
    key = (str(db_path), fingerprint)
    bank = _BANKS.setdefault(key, {})
    if len(_BANKS) > 1:                      # 只留一份：换库就丢旧的
        for kk in [kk for kk in _BANKS if kk != key]:
            del _BANKS[kk]
    need = sorted(c for c in chars if c not in bank)
    p = Path(db_path)
    if need and p.exists():
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            for ch in need:
                rows = c.execute(
                    "SELECT i.instance_id, i.patch_png FROM exemplars e "
                    "JOIN glyphs g ON g.glyph_id = e.glyph_id "
                    "JOIN instances i ON i.instance_id = e.instance_id "
                    "WHERE g.char = ? ORDER BY i.instance_id", (ch,)).fetchall()
                if len(rows) > k:
                    idx = np.linspace(0, len(rows) - 1, k).round().astype(int)
                    rows = [rows[j] for j in sorted(set(idx.tolist()))]
                out = []
                for _iid, png in rows:
                    g = np.asarray(Image.open(io.BytesIO(png)).convert("L"))
                    r = norm_crop(g < 128)
                    if r:
                        out.append(r)
                bank[ch] = out
    for ch in need:
        bank.setdefault(ch, [])
    return bank


def windows_cost(ink: np.ndarray, chars: str, wins: list[tuple[float, float]], em: float, bank: Bank,
                 lam_len: float = 0.10, lam_asp: float = 0.08) -> float | None:
    """给定窗（如格网切出的格）在同一把尺子上的平均代价（与 `dp_column` 的窗代价同式：1−NCC＋宽高比差＋窗长偏离罚；
    字形库没有该字 0.8，窗里没墨 5.0）。窗数≠字数返回 None（格网切错数，视为比 DP 差）。拿来比「格网切」与「DP」谁更解释本列的墨。"""
    if len(wins) != len(chars):
        return None
    H = ink.shape[0]
    tot = 0.0
    for ch, (a, b) in zip(chars, wins):
        a, b = max(0, int(round(a))), min(H, int(round(b)))
        r = norm_crop(ink[a:b]) if b > a else None
        T = bank.get(ch)
        if r is None:
            c = 5.0
        elif not T:
            c = 0.8
        else:
            c = min(1 - float(r[0] @ t[0]) + abs(float(np.log(max(r[1], 1e-3) / t[1]))) * lam_asp for t in T)
        tot += c + lam_len * abs((b - a) / em - 1.0)
    return tot / len(chars)


def strong_ink(ink: np.ndarray, em: float, min_area: float = 0.01) -> np.ndarray:
    """只留面积 ≥ min_area×em² 的连通块（字的笔画块），去掉印泥斑点／污点碎墨。"""
    lab, n = ndi.label(ink, structure=np.ones((3, 3)))
    if n == 0:
        return ink
    area = ndi.sum(ink, lab, range(1, n + 1))
    keep = np.zeros(n + 1, bool)
    keep[1:] = area >= min_area * em * em
    return keep[lab]


def max_cc(ink: np.ndarray) -> float:
    """窗内最大连通块的面积（px²）：字有成片笔画（大连通块），印泥斑／污点簇只有零碎小块。"""
    lab, n = ndi.label(ink, structure=np.ones((3, 3)))
    return float(ndi.sum(ink, lab, range(1, n + 1)).max()) if n else 0.0


def empty_windows(ink: np.ndarray, cuts: list[tuple[int, int]], em: float, min_frac: float = 0.02) -> list[int]:
    """窗里「字的笔画块」墨量 < min_frac×em² 的窗序号（空窗）。参校字串比真字多（后汉书 20:63:3 参校 8 字、真字 3 字），
    DP 会把多出的字摆进无墨区（只有碎点）——任一窗空就整列不用。"""
    s = strong_ink(ink, em)
    return [i for i, (a, b) in enumerate(cuts) if float(s[a:b].sum()) < min_frac * em * em]


def outside_frac(ink: np.ndarray, cuts: list[tuple[int, int]], em: float, margin: float = 0.3) -> float:
    """首窗之上、末窗之下（各留 margin×em 余量）的字的笔画块（`strong_ink`）墨量占比。窗整体推错、漏掉列首／列尾真字
    （后汉书 21:159:4 漏了列首「章帝八王」）时偏大；窗间空隙里的印泥大斑块不算（压印泥的好列整列窗外墨可达 0.2–0.6，
    只数两端才不误伤）。无笔画块返回 1.0。"""
    s = strong_ink(ink, em)
    tot = float(s.sum())
    if tot <= 0:
        return 1.0
    m = int(margin * em)
    head = float(s[:max(0, cuts[0][0] - m)].sum())
    tail = float(s[min(s.shape[0], cuts[-1][1] + m):].sum())
    return (head + tail) / tot


def thin_bar(ink: np.ndarray, em: float, max_w: float = 0.5) -> float:
    """列里最高的「细长竖条」连通块的高 / em：块宽 < max_w×em 才算（版框、界行残条；字再大笔画相连也不会又细又高）。
    没有返回 0。字形模板 DP 的窗落在整根竖条上时，窗里的墨全是同一根条（三国志 08:9:1，6 个窗压在版框黑条上），
    模板对位再像也不是字——只看本列自己的墨，不依赖邻列、不依赖旧切法。印泥斑块连成片时宽，不算。"""
    lab, n = ndi.label(ink, structure=np.ones((3, 3)))
    if n == 0:
        return 0.0
    best = 0.0
    for o in ndi.find_objects(lab):
        h, w = o[0].stop - o[0].start, o[1].stop - o[1].start
        if w < max_w * em:
            best = max(best, h / em)
    return best


def windows_pitch(ink: np.ndarray, cuts: list[tuple[int, int]]) -> float:
    """DP 窗里墨的纵向跨度（首窗首墨行到末窗末墨行）/ 字数（px）：字距疏的干净列，DP 窗要撑满上限、间隙大，这个数偏大。
    不在 DP 之前用整列墨跨度量——印泥斑点会把跨度拉到整列高，把压着印泥的正常列误判成稀疏。"""
    if not cuts:
        return 0.0
    rows = np.flatnonzero(ink[cuts[0][0]:cuts[-1][1]].sum(1) > 0)
    if len(rows) == 0:
        return 0.0
    return float(rows[-1] - rows[0] + 1) / len(cuts)


def dp_column(ink: np.ndarray, chars: str, em: float, bank: Bank,
              lo: float = LO, hi: float = HI, gmax: float = 0.9, ovl: float = 0.15,
              lam_len: float = 0.10, lam_asp: float = 0.08, lam_gap: float = 0.35,
              lam_end: float = 0.04, lam_ov: float = 1.5):
    """每字取一个墨窗 [a,b)，窗长 lo–hi em，相邻窗间隙 ≤ gmax em、重叠 ≤ ovl em
    （间隙里的墨按量罚，防把印泥斑吞进字里）。返回 (窗 [(y0,y1)…], 平均代价, 每字代价 [..])。"""
    H, _W = ink.shape
    n = len(chars)
    cum = np.concatenate([[0], np.cumsum(ink.sum(1).astype(np.float64))])
    unit = 0.25 * em * em
    P = np.arange(0, max(1, H - 8), STEP)
    lens = np.arange(max(1, int(lo * em / STEP)), int(hi * em / STEP) + 1) * STEP
    npos, nl = len(P), len(lens)
    vec = np.zeros((npos, nl, S * S), np.float32)
    asp = np.zeros((npos, nl), np.float32)
    ok = np.zeros((npos, nl), bool)
    for a, y0 in enumerate(P):
        for b, L in enumerate(lens):
            r = norm_crop(ink[y0:min(H, y0 + L)])
            if r:
                vec[a, b], asp[a, b] = r[0], r[1]
                ok[a, b] = True
    cost: dict[str, np.ndarray] = {}
    for ch in set(chars):
        T = bank.get(ch)
        if not T:
            cost[ch] = np.full((npos, nl), 0.8, np.float32)
            continue
        tv = np.stack([t[0] for t in T])
        ta = np.array([t[1] for t in T])
        sim = vec.reshape(-1, S * S) @ tv.T
        ap = np.abs(np.log(np.maximum(asp.reshape(-1, 1), 1e-3) / ta[None, :])) * lam_asp
        c = (1 - sim + ap).min(1).reshape(npos, nl)
        c[~ok] = 5.0
        cost[ch] = c.astype(np.float32)
    lp = lam_len * np.abs(lens / em - 1.0)[None, :]
    NE = npos + int(lens.max() // STEP) + 3
    INF = 1e9

    def cy(k: int) -> float:
        return cum[min(H, max(0, k * STEP))]

    prev = np.full(NE, INF)
    bk_e: list[np.ndarray] = []
    bk_a: list[np.ndarray] = []
    gw = int(gmax * em / STEP)
    ow = int(ovl * em / STEP)
    for i in range(1, n + 1):
        m = np.full(npos, INF)
        me = np.zeros(npos, np.int32)
        for a in range(npos):
            if i == 1:
                m[a] = lam_end * cy(a) / unit
                continue
            lo_e, hi_e = max(0, a - gw), a + ow
            es = np.arange(lo_e, hi_e + 1)
            pv = prev[es]
            gapink = np.where(es <= a, np.array([cy(a) - cy(e) for e in es]) / unit * lam_gap,
                              (es - a) * STEP / em * lam_ov)
            tot = pv + gapink
            j = int(np.argmin(tot))
            m[a] = tot[j]
            me[a] = es[j]
        cur = np.full(NE, INF)
        ca = np.zeros(NE, np.int32)
        c = cost[chars[i - 1]] + lp
        for b in range(nl):
            e = np.arange(npos) + lens[b] // STEP
            v = m + c[:, b]
            for a in range(npos):
                if v[a] < cur[e[a]]:
                    cur[e[a]] = v[a]
                    ca[e[a]] = a
        bk_e.append(me)
        bk_a.append(ca)
        prev = cur
    tail = np.array([lam_end * (cum[H] - cy(e)) / unit for e in range(NE)])
    e = int(np.argmin(prev + tail))
    if not np.isfinite(prev[e] + tail[e]) or prev[e] >= INF / 2:
        return None
    best = float(prev[e] + tail[e])
    cuts: list[tuple[int, int]] = []
    for i in range(n, 0, -1):
        a = int(bk_a[i - 1][e])
        cuts.append((a * STEP, min(H, e * STEP)))
        e = int(bk_e[i - 1][a]) if i > 1 else 0
    cuts.reverse()
    cell_cost = [float(cost[chars[i]][cuts[i][0] // STEP, int(np.argmin(np.abs(lens - (cuts[i][1] - cuts[i][0]))))]) for i in range(n)]
    return cuts, best / n, cell_cost


def windows_to_cells(ink: np.ndarray, cuts: list[tuple[int, int]], em: float, h_img: int,
                     head_cap: float = HEAD_CAP, pad: int = END_PAD) -> list[tuple[float, float]]:
    """DP 窗 → 逐格 (y0, y1)：窗内墨的紧框，相邻格线取两窗墨框之间的中点；首尾外延 pad px 并封顶 head_cap em；
    格线夹在 [0, h_img]。格数 ＝ 窗数。"""
    boxes = []
    for ya, yb in cuts:
        ys = np.flatnonzero(ink[ya:yb].sum(1) > 0)
        boxes.append((ya + int(ys[0]), ya + int(ys[-1]) + 1) if len(ys) else (ya, yb))
    ys_ = [boxes[0][0] - pad]
    for i in range(len(boxes) - 1):
        ys_.append((boxes[i][1] + boxes[i + 1][0]) / 2.0)
    ys_.append(boxes[-1][1] + pad)
    if len(ys_) > 2:
        ys_[0] = max(ys_[0], ys_[1] - head_cap * em)
        ys_[-1] = min(ys_[-1], ys_[-2] + head_cap * em)
    ys_ = [min(float(h_img), max(0.0, round(y))) for y in ys_]
    return [(ys_[i], ys_[i + 1]) for i in range(len(ys_) - 1)]


def accept(avg_cost: float, cell_cost: list[float], max_cost: float = MAX_COST,
           max_cell_cost: float = MAX_CELL_COST) -> bool:
    """对位代价闸：平均代价不高、没有哪个字完全没找到像样的墨。"""
    return avg_cost <= max_cost and max(cell_cost) <= max_cell_cost
