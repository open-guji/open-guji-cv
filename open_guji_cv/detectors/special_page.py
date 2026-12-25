"""写本特殊版式页探测（表页／目录职名页），CV1 2026-12-04。

只读原图灰度＋第一步 `borders`，纯函数，**不进任何 Step、不进指纹**：给「建议册配置 page_kinds」和 bench 用。
研究计划 ai-team `domain/CV/CV1/写本特殊版式页自动页型-研究计划-2026-12-04.md`。

判据（汉书 694 页银标上定的，阈值不过拟合到单页，见 `eval/special_page_bench.py`）：
- 表页（table）：版框内长横线 ≥ ``TABLE_HL_MIN`` 条（行占比 ≥ ``HL_ROW_FRAC``，上下各让 6%，纵向 ±2px 膨胀合并斜线）。正文页横线恒 0。
- 目录／职名页（roster）：每个列带都有墨（不是空栏）、但墨伸到列高 90% 的列 ≤ ``ROSTER_FULL_MAX`` 条，
  且各列墨尾平均位置 < ``ROSTER_MEAN_END``。卷末少字页空栏多，不满足「每列都有墨」。
"""
from __future__ import annotations
import numpy as np

TABLE_HL_MIN = 3
HL_ROW_FRAC = 0.18   # 行内最长连续墨段占内宽比例（汉书 0.15–0.20 都满分，0.25 起漏表页）
ROSTER_FULL_MAX = 1
ROSTER_MEAN_END = 0.7
ZH_GAP_MIN = 0.3        # 职名页：列内大空隙（>2.5% 框高）占墨范围的页中位数 ≥ 此值（殿本 vol01 职名页中位 0.59，正文 ≤0.03）
ZH_FILLED_FRAC = 0.75   # 有墨列 ≥ 75% 列数
ZH_FULL_FRAC = 0.5      # 墨伸到列高 90% 的列 ≥ 50% 列数（区分目录页：列尾多半提前收）
_GAP_MIN_FRAC = 0.025
_COL_INSET = 30
_COL_DENS = 0.08


def _binarize(gray: np.ndarray) -> np.ndarray:
    lo = np.percentile(gray, 25)
    return gray < min(160.0, lo + (float(gray.max()) - lo) * 0.5)


def _longest_run(m: np.ndarray) -> np.ndarray:
    """每行最长连续 True 段长度（横线是连续长墨，正文行的墨被字缝断开）。"""
    pad = np.zeros((m.shape[0], 1), dtype=np.int8)
    d = np.diff(np.concatenate([pad, m.astype(np.int8), pad], axis=1), axis=1)
    out = np.zeros(m.shape[0])
    for i in range(m.shape[0]):
        st = np.where(d[i] == 1)[0]
        if len(st):
            en = np.where(d[i] == -1)[0]
            out[i] = (en - st).max()
    return out


def page_features(gray: np.ndarray, top_y: float, bottom_y: float, vline_x: list[float]) -> dict | None:
    """``vline_x``：各界行在原图的 x（左原点）。不足 3 条或框高 <500px 返回 None。"""
    H, W = gray.shape
    xs = sorted(int(x) for x in vline_x if 0 < x < W)
    t, bt = int(top_y), int(bottom_y)
    h = bt - t
    if len(xs) < 3 or h < 500:
        return None
    ink = _binarize(gray)
    reg = ink[t + int(.06 * h):bt - int(.06 * h), xs[0] + 8:xs[-1] - 8]
    rf = _longest_run(reg) / max(1, reg.shape[1])
    k = np.maximum.reduce([np.roll(rf, s) for s in range(-2, 3)])
    hl, run = 0, False
    for r in k >= HL_ROW_FRAC:
        if r and not run:
            hl += 1
        run = bool(r)
    ends = []
    gaps = []
    for i in range(len(xs) - 1):
        band = ink[t + int(.04 * h):bt - int(.04 * h), xs[i] + _COL_INSET:xs[i + 1] - _COL_INSET]
        if band.shape[1] < 20:
            continue
        on = band.mean(1) > _COL_DENS
        idx = np.where(on)[0]
        ends.append(idx.max() / band.shape[0] if len(idx) else 0.0)
        if len(idx) >= 0.1 * band.shape[0]:
            gaps.append(_gap_ratio(on[idx[0]:idx[-1] + 1], _GAP_MIN_FRAC * h))
    e = np.array(ends) if ends else np.zeros(1)
    return {"hl": hl, "n_cols": len(ends), "n_filled": int((e > 0).sum()), "n_full": int((e > 0.9).sum()),
            "mean_end": float(e.mean()), "ink": float(reg.mean()),
            "gap": float(np.median(gaps)) if gaps else 0.0}   # 12-08 新增键（职名页），旧键不变


def _gap_ratio(on: np.ndarray, min_gap: float) -> float:
    """列内（首墨到末墨之间）长度 ≥ min_gap 的空白段，占该范围的比例。字距细密的正文 ≈0，职名页（字大疏）高。"""
    tot = run = 0
    for v in on:
        if v:
            if run >= min_gap:
                tot += run
            run = 0
        else:
            run += 1
    return tot / max(1, len(on))


def classify_special(f: dict | None) -> str:
    """'table' | 'roster' | 'body'（body＝没认出特殊，不是确认正文）。"""
    if not f:
        return "body"
    if f["hl"] >= TABLE_HL_MIN:
        return "table"
    if f["n_cols"] and f["n_filled"] >= f["n_cols"] and f["n_full"] <= ROSTER_FULL_MAX and f["mean_end"] < ROSTER_MEAN_END:
        return "roster"
    return "body"


def classify_zhiming(f: dict | None) -> bool:
    """职名页（列内疏字、各列多半写到框底，如殿本卷首职名＋臣＋姓名页、SGW 提调收掌校各衔名页）。

    不含表页；目录页（列尾多半提前收）不算。与 ``classify_special`` 并行、不改其返回：调用方自定先后
    （建议先判 table，再判 zhiming，再判 roster，因目录页在 SGW 也有较大空隙，靠 n_full 比例区分）。
    殿本 vol01 87–130 召回 41/44，SGW 001 p10–12 召回 3/3；殿本 body／目录 148 页零误报，SGW 另有封面页 p2 一例误报。"""
    if not f or "gap" not in f or f["hl"] >= TABLE_HL_MIN or not f["n_cols"]:
        return False
    return (f["gap"] >= ZH_GAP_MIN and f["n_filled"] >= ZH_FILLED_FRAC * f["n_cols"]
            and f["n_full"] >= ZH_FULL_FRAC * f["n_cols"])


# ───────────────────────── 卷题页／官衔页（GM2，2026-12-24，GUJI-872） ─────────────────────────
#
# 两类「有字但不是正文版式」的页，原先被判 cover／blank 整页跳过，一个字也不出：
#
# - 卷题页（juanti）：版框、界行齐全（≥5 列），但**只有 1–2 列有字**——卷题（「魏志卷三」「後漢書卷六十七考證」）
#   或考證题，其余列是空栏。文渊阁三史＋三国志约 62 页。切法同正文（版框在，按正文列窗切），只是不能判 cover／blank 跳过。
# - 官衔页（guanxian）：「欽定四庫全書」书名框＋校官衔名短列，**无版框**，多为书名叶与衔名叶拼成一张的双叶拼页
#   （宽高比 ≈0.97，册中位 0.67）。三史约 120 页，每页约 40–60 字。右侧是书名框（两条长竖线夹着大字），左边是若干条
#   不到半高的衔名短列。切法不能套版框列窗：用 ``guanxian_columns`` 按墨带出列窗。
#
# 判据都是结构量（不看字义），阈值在汉书 05、史記 05、三国志 01／02、后汉书 06／17 的真图上定，
# 全唐文 001（34 页被误标封面的正文）是反例，见 ai-team domain/GM/GM2/卷题官衔页型-1224/。

JT_MIN_COLS = 5          # 卷题页：版框至少这么多列（与书衣的 1–2 列外框区分）
JT_TEXT_FILL = 0.06      # 一列里有墨的行占比 ≥ 此值算「有字列」（8 字卷题约 0.3；污渍、透墨 <0.03）
JT_BLANK_FILL = 0.015    # 占比 < 此值算空栏
JT_MAX_TEXT_COLS = 2
JT_MIN_FILL_SUM = 0.12   # 全页有字列占比之和至少这么多（排除只有污渍的空栏框页——那是 blank，不是卷题）

GX_SPREAD_WH = 0.85      # 官衔页：页图宽高比 ≥ 此值（双叶拼页；册中位 ≈0.67）
GX_FRAME_H = 0.45        # 书名框竖线长度占页高
GX_FRAME_MAX_W = 0.30    # 书名框两竖线之间的宽 ≤ 页宽的这个比例
GX_SHORT_COL_H = 0.70    # 衔名列的墨高 ≤ 页高的这个比例
GX_MIN_SHORT_COLS = 3


def sparse_col_features(gray: np.ndarray, top_y: float, bottom_y: float, vline_x: list[float]) -> dict | None:
    """各列「有墨行占比」（与 ``page_features`` 同一套框、同一套二值化，列内让 4% 上下、``_COL_INSET`` 左右）。
    不足 3 条竖线或框高 <500px 返回 None。``fills`` 按图上从左到右排。"""
    H, W = gray.shape
    xs = sorted(int(x) for x in vline_x if 0 < x < W)
    t, bt = int(top_y), int(bottom_y)
    h = bt - t
    if len(xs) < 3 or h < 500:
        return None
    ink = _binarize(gray)
    fills = []
    for i in range(len(xs) - 1):
        band = ink[t + int(.04 * h):bt - int(.04 * h), xs[i] + _COL_INSET:xs[i + 1] - _COL_INSET]
        if band.shape[1] < 20:
            continue
        fills.append(float((band.mean(1) > _COL_DENS).mean()))
    return {"n_cols": len(fills), "fills": fills,
            "n_text": sum(f >= JT_TEXT_FILL for f in fills),
            "n_blank": sum(f < JT_BLANK_FILL for f in fills),
            "fill_sum": float(sum(f for f in fills if f >= JT_TEXT_FILL))}


def classify_juanti(f: dict | None) -> bool:
    """卷题页：版框列数够、只有 1–2 列有字、其余是空栏。不含表页。
    反例都要过：正文页（有字列多）、空栏框页（fill_sum 低＝blank，该走 blank 不是 juanti）、书衣（列数少）。"""
    if not f or f["n_cols"] < JT_MIN_COLS:
        return False
    if not (1 <= f["n_text"] <= JT_MAX_TEXT_COLS):
        return False
    if f["fill_sum"] < JT_MIN_FILL_SUM:
        return False
    return f["n_blank"] >= f["n_cols"] - f["n_text"] - 2     # 其余列基本是空栏（容忍两列透墨／污渍）


def _long_vlines(ink: np.ndarray, min_frac: float) -> list[float]:
    """近竖直（±3°）长线（长 ≥ min_frac×页高）的 x（页中高处），同簇（≤1% 页宽）合并。HoughLinesP 在缩小图上做，
    扫描略斜的页（史記 05 p1）开运算的 1px 竖核认不出，Hough 认得出。"""
    import cv2
    H, W = ink.shape
    s = 800.0 / max(H, W)
    small = cv2.resize(ink.astype(np.uint8) * 255, (max(1, int(W * s)), max(1, int(H * s))), interpolation=cv2.INTER_AREA)
    small = (small > 96).astype(np.uint8) * 255
    hh = small.shape[0]
    segs = cv2.HoughLinesP(small, 1, np.pi / 360, threshold=int(.3 * hh), minLineLength=int(min_frac * hh), maxLineGap=int(.02 * hh))
    xs: list[float] = []
    for l in ([] if segs is None else np.asarray(segs).reshape(-1, 4)):
        x1, y1, x2, y2 = (float(v) for v in l)
        if abs(y2 - y1) < 0.9 * abs(x2 - x1) or abs(x2 - x1) > abs(y2 - y1) * 0.052:
            continue
        xs.append((x1 + x2) / 2 / s)
    xs.sort()
    out: list[list[float]] = []
    for x in xs:
        if out and x - out[-1][-1] <= .01 * W:
            out[-1].append(x)
        else:
            out.append([x])
    return [float(np.mean(c)) for c in out]


def _double_frame(lines: list[float], W: int) -> bool:
    """书名叶的框是「双线框」：4 条长竖线两两相贴（每对相距 ≤3.5% 页宽，扫描糊在一起时只数到 3 条）。
    版框正文页的长竖线均匀分布、不成对，稀疏正文页（只有一列有字）靠这条与书名叶分开。"""
    t = 0.035 * W
    if len(lines) == 4:
        return lines[1] - lines[0] <= t and lines[3] - lines[2] <= t
    if len(lines) == 3:
        return lines[1] - lines[0] <= t or lines[2] - lines[1] <= t
    return False


def guanxian_features(gray: np.ndarray) -> dict:
    """官衔页特征，只读原图灰度，不需要第一步产物（官衔页无版框，第一步探不出线）。
    ``frame_x``：书名框（两条长竖线）的左右 x（左原点）；``cols``：书名框外的墨带；``short_cols``：其中短于 ``GX_SHORT_COL_H`` 页高的条数。
    ``long_lines``：长竖线总数（版框正文页有 ≥5 条，官衔页只有书名框那两条或没有）。"""
    H, W = gray.shape
    ink = _binarize(gray)
    lines = _long_vlines(ink, GX_FRAME_H)
    frame = None
    for i in range(len(lines) - 1):
        if lines[i] > 0.3 * W and 0.03 * W <= lines[i + 1] - lines[i] <= GX_FRAME_MAX_W * W:
            frame = (lines[i], lines[i + 1])
            break
    out = {"wh": W / H, "n_lines": len(lines), "frame_x": frame, "double_frame": _double_frame(lines, W), "short_cols": 0, "cols": [],
           "ink": float(ink[int(.05 * H):int(.95 * H), int(.03 * W):int(.97 * W)].mean())}
    out["cols"] = guanxian_columns(gray, ink, frame)
    out["short_cols"] = sum(1 for c in out["cols"] if (c[3] - c[2]) <= GX_SHORT_COL_H * H)
    return out


GX_WIDE_BAND = 2.2        # 带宽超过本页各带宽中位数这个倍数，才试着在带内按墨的谷底再分列
GX_SPLIT_VALLEY = 0.05    # 带内竖向墨量低于峰值这个比例的连续区算谷
GX_SPLIT_MIN_W = 8        # 谷至少这么宽（px）才当列间空隙（比 min_gap 小：汉书 32 p120 卷末校官页三列贴得近，列间空 ≈20px）


def _split_wide_bands(cnt: np.ndarray, bands: list[list[int]]) -> list[list[int]]:
    """同一页里有一条带宽得多（≥ 中位数的 `GX_WIDE_BAND` 倍）＝几条紧挨的衔名列被连成一带（汉书 32 p120：总校官／校對官／謄錄三列
    列间空只有 ≈20px，不够 `min_gap_frac`）：在带内墨量的谷底（`GX_SPLIT_VALLEY`、宽 ≥ `GX_SPLIT_MIN_W`）再分开，每段不窄于中位宽的一半才分。
    本页没有这种宽带（所有史記／汉书／后汉书页正常列宽都在中位数 1.3 倍以内）时原样返回，不改任何已有页的列窗。"""
    if len(bands) < 3:
        return bands
    ws = sorted(b - a for a, b in bands)
    med = ws[len(ws) // 2]
    out: list[list[int]] = []
    for a, b in bands:
        if b - a <= GX_WIDE_BAND * med:
            out.append([a, b])
            continue
        seg = np.convolve(cnt[a:b + 1].astype(float), np.ones(9) / 9, "same")
        out.extend(_valley_split(seg, a, GX_SPLIT_VALLEY * float(seg.max()), GX_SPLIT_MIN_W, max(6, med // 2)) or [[a, b]])
    return out


def _valley_split(seg: np.ndarray, a: int, thr: float, min_valley: int, min_part: int) -> list[list[int]]:
    low = seg < thr
    parts: list[list[int]] = []
    start = None
    i = 0
    n = len(seg)
    while i < n:
        if low[i]:
            j = i
            while j < n and low[j]:
                j += 1
            if j - i >= min_valley and start is not None and (i - 1) - start >= min_part:
                parts.append([a + start, a + i - 1])
                start = None
            i = j
        else:
            if start is None:
                start = i
            i += 1
    if start is not None and (n - 1) - start >= min_part:
        parts.append([a + start, a + n - 1])
    return parts if len(parts) >= 2 else []


def guanxian_columns(gray: np.ndarray, ink: np.ndarray | None, frame: tuple[float, float] | None = None,
                     min_gap_frac: float = 0.012) -> list[tuple[int, int, int, int]]:
    """框外（书名框左边）的墨带 → 列窗 ``(x0, x1, y0, y1)``（图上左原点，y 是该带墨的首末行）。
    无版框页的列窗：官衔页按它切字（不套版框列窗）。带间空 ≥ ``min_gap_frac``×页宽才分列，所以「臣」＋姓名这种
    半格小字贴着大字的不会被切开。"""
    H, W = gray.shape
    if ink is None:
        ink = _binarize(gray)
    x_hi = int((frame[0] if frame else W) - 0.01 * W)
    m = int(.02 * W)
    cnt = ink[int(.04 * H):int(.96 * H), m:max(m, x_hi)].sum(0)
    prof = cnt > 0
    gap = max(3, int(min_gap_frac * W))
    bands: list[list[int]] = []
    for i, v in enumerate(prof):
        if not v:
            continue
        if bands and i - bands[-1][1] <= gap:
            bands[-1][1] = i
        else:
            bands.append([i, i])
    bands = _split_wide_bands(cnt, bands)
    out = []
    for a, b in bands:
        if b - a < 6:
            continue
        rows = np.where(ink[int(.04 * H):int(.96 * H), m + a:m + b + 1].sum(1) > 0)[0]
        if len(rows) < 8:
            continue
        y0, y1 = int(.04 * H) + int(rows.min()), int(.04 * H) + int(rows.max())
        if y1 - y0 >= 0.85 * H or y1 - y0 < 0.02 * H:        # 书名框的外粗边线（整页高）与墨点不是衔名列
            continue
        out.append((m + a, m + b, y0, y1))
    return out


def guanxian_kind(f: dict | None) -> str | None:
    """官衔页的三种形态（文渊阁三史三国志都有，各书拆页方式不同）：
    - ``spread``：书名叶＋衔名叶拼成一张的双叶拼页（汉书、史記）：宽高比大、书名框＋框外 ≥3 条短列；
    - ``names``：只有衔名叶（三国志 01 p2）：无书名框、无长竖线、≥3 条短列且各列不过 ``GX_SHORT_COL_H`` 页高；
    - ``title``：只有书名叶（三国志 01 p177）：单叶、有书名框、框外无字。
    都不是返回 None。"""
    if not f:
        return None
    if f["frame_x"] is not None and f["wh"] >= GX_SPREAD_WH and f["short_cols"] >= GX_MIN_SHORT_COLS:
        return "spread"
    if f["frame_x"] is not None and f["wh"] < GX_SPREAD_WH and f.get("double_frame") and f["short_cols"] >= 2:
        return "spread"        # 窄幅双叶页（后汉书 20 p61：书名叶＋两条衔名短列，宽高比 0.64）
    if f["frame_x"] is None and f["n_lines"] == 0 and f["wh"] < GX_SPREAD_WH and f["ink"] < 0.05 \
            and f["short_cols"] >= GX_MIN_SHORT_COLS and f["short_cols"] == len(f["cols"]):
        return "names"
    if f["frame_x"] is not None and f["wh"] < GX_SPREAD_WH and f.get("double_frame") and not f["cols"] and f["ink"] < 0.06:
        return "title"
    return None


def classify_guanxian(f: dict | None) -> bool:
    """官衔页（三种形态任一）。"""
    return guanxian_kind(f) is not None


def guanxian_layout(gray: np.ndarray) -> dict | None:
    """官衔页的列窗：写进册配置的 ``vline_overrides``（右上原点 x，升序＝右→左）和各步 ``expected_cols_pages``。

    窗口＝（有书名框时）框内部一窗（两竖线各内让 24px；欽定四庫全書、史部、书名卷次大小字同窗，交给职名页分支按墨切）
    ＋框外每条衔名墨带各一窗（带间中点分界、两头外让 30px，书名框与最右衔名带之间的空白也占一窗，切出来是空列）。
    认不出返回 None。汉书 05 p1 53 格、史記 05 p1 54 格叠图逐格看过全对。"""
    H, W = gray.shape
    f = guanxian_features(gray)
    kind = guanxian_kind(f)
    if kind is None:
        return None
    cuts: list[float] = []
    cols = sorted(f["cols"], key=lambda c: c[0])             # 左→右
    if cols:
        cuts = [max(0.0, cols[0][0] - 30.0)]
        cuts += [(a[1] + b[0]) / 2.0 for a, b in zip(cols, cols[1:])]
        cuts.append(min(float(W), cols[-1][1] + 30.0))
    if f["frame_x"] is not None:
        fx0, fx1 = f["frame_x"]
        cuts += [fx0 + 24.0, fx1 - 24.0]
    if len(cuts) < 2 or any(b <= a for a, b in zip(cuts, cuts[1:])):
        return None
    vl = sorted(round(W - x) for x in cuts)                  # 右上原点
    return {"vlines": vl, "n_cols": len(vl) - 1, "kind": kind, "frame_x": f["frame_x"], "bands": cols}


# ── 书名叶（官衔页 title 形态）逐字框：大字一栏＋小字（史部、书名卷次）在旁 ──────────
TL_DILATE = 15          # 笔画合成字块的膨胀核（像素）：欽、庫这类左右分离的字合成一块，字间空隙（≥30px）不合并
TL_MIN_SIDE = 50        # 字块最长边小于它当污点
TL_BIG_W = 0.40         # 宽度 ≥ 框内宽的这个比例算大字


def title_leaf_boxes(gray: np.ndarray) -> list[dict] | None:
    """书名叶逐字框（页面坐标，左上原点）。返回按读序排好的 ``[{"kind": "big"|"small", "x0","y0","x1","y1"}]``；
    不是书名叶（``guanxian_layout`` 的 kind 不是 title）返回 None。

    大字（欽定四庫全書）自上而下；小字按竖行分组，右行先、左行后，行内自上而下。相连的几个小字（高远大于宽）
    按字宽等分。叠图人眼核过：三国志 01 p1／p177、后汉书 06 p83。"""
    import cv2
    lay = guanxian_layout(gray)
    if not lay or lay.get("kind") != "title" or not lay.get("frame_x"):
        return None
    H, W = gray.shape
    fx0, fx1 = int(lay["frame_x"][0]) + 30, int(lay["frame_x"][1]) - 30
    if fx1 - fx0 < 100:
        return None
    ink = (gray[:, fx0:fx1] < 128).astype(np.uint8)
    ink[:int(0.04 * H)] = 0
    ink[int(0.96 * H):] = 0
    ink[:, ink.mean(0) > 0.5] = 0                       # 框的竖线
    d = cv2.dilate(ink, np.ones((TL_DILATE, TL_DILATE), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(d)
    boxes = []
    inner_w0 = fx1 - fx0
    for x, y, w, h, a in st[1:]:
        if max(w, h) < TL_MIN_SIDE or (h < 40 and w > 0.6 * inner_w0):     # 污点；整宽的扁条是框边（单横「一」不过滤）
            continue
        boxes.append([int(x) + fx0, int(y), int(x) + fx0 + int(w), int(y) + int(h)])
    if not boxes:
        return None
    inner_w = fx1 - fx0
    big = [b for b in boxes if b[2] - b[0] >= TL_BIG_W * inner_w]
    small = [b for b in boxes if b not in big]
    big.sort(key=lambda b: b[1])
    out = [{"kind": "big", "x0": b[0], "y0": b[1], "x1": b[2], "y1": b[3]} for b in big]
    # 相连小字按字宽等分
    parts = []
    for b in small:
        w, h = b[2] - b[0], b[3] - b[1]
        k = max(1, int(round(h / max(w, 1)))) if h > 1.6 * w else 1
        for i in range(k):
            parts.append([b[0], b[1] + h * i // k, b[2], b[1] + h * (i + 1) // k])
    if parts:
        mw = float(np.median([p[2] - p[0] for p in parts]))
        parts = [p for p in parts if (p[2] - p[0]) >= 0.5 * mw]            # 比常见字窄一半以下的多半是污点／纸边
        lines: list[list[list[int]]] = []
        for p in sorted(parts, key=lambda p: -(p[0] + p[2])):       # 右→左
            cx = (p[0] + p[2]) / 2
            for ln in lines:
                if abs(cx - float(np.mean([(q[0] + q[2]) / 2 for q in ln]))) <= 0.6 * mw:
                    ln.append(p)
                    break
            else:
                lines.append([p])
        lines.sort(key=lambda ln: -float(np.mean([(q[0] + q[2]) / 2 for q in ln])))
        for ln in lines:
            for p in sorted(ln, key=lambda q: q[1]):
                out.append({"kind": "small", "x0": p[0], "y0": p[1], "x1": p[2], "y1": p[3]})
    return out
