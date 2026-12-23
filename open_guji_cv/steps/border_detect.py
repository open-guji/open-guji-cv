"""Step1 边框探测：原图 → 版框（上下内外）+ 界行（含三段折线）+ 抬头框 + 列类型。

包的是 `utils/border_geometry.detect_borders`，输入直接是**原始扫描**（不经 s1..s6），
输出坐标天然是右上原点规范空间。

另产 `line_index`（与现代链 `line_detect` **同一种产物**）：逐列位记类型
`body | margin | edge`，下游据此把非正文列排除在外。筒子页（`leaf_layout: folio`）
的版心就是靠它标成 `margin` 的——判据与两条负结果见 `impl/keben/column_types.py`。
一页一个半叶的书（`leaf_layout: single`，即默认）只会标出 `edge`，其余全是 `body`，
与加这套东西之前的行为等价。

`BookSpec.column_grid` 开了走网格模式（界行没印全的书，见
`peak_line_search.find_vertical_lines_grid`）：`borders.vline_filled` 标出插值的线，
`line_index` 里两侧至少一条界行是插值的列位加 `rule_interpolated` 旗标。
"""

from __future__ import annotations

from dataclasses import replace

from pydantic import BaseModel, Field, model_serializer

from ..core.book import _expand_pages


def _cover_pages(ctx) -> set[int]:
    """册配置 `page_kinds.cover` 点名的书衣／封面／封底／全空叶页号（没写＝空集）。`bottom_bar_reslope` 不动这些页的下框：
    它们没有正文，下框无处可对，粗条也未必是版框（全上古文 002 p1、p168 书衣被挪 164px，CV0 12-22）。"""
    v = (getattr(ctx.book, "page_kinds", None) or {}).get("cover")
    if not isinstance(v, (list, tuple)):
        return set()
    try:
        return set(_expand_pages(list(v)))
    except Exception:
        return set()
from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..products.kinds.borders import Borders
from ..products.kinds.line_index import LineIndex, LineRec
from ..impl.keben.border import detect_borders, refit_bends
from ..impl.keben.column_types import classify_columns
from ..impl.keben.pitch_rescue import rescue as pitch_rescue
from ..seg.columns import COL_WIDTH_FLAG, ColumnSpec, check_columns

#: `grid_free_fallback`：贴线字缝带，离线 [GUTTER_IN, GUTTER_OUT] 倍列距。
GUTTER_IN, GUTTER_OUT = 0.036, 0.075
#: 自由模式的穿字分要低于网格模式的这个比例才换。
GRID_FREE_RATIO = 0.5


def gutter_ink_score(res, gray, ink_threshold: int = 128) -> float:
    """内竖线「穿字」分：内线两侧贴线字缝带的墨比例 ÷ 版心（首末线之间）的平均墨比例。

    线落在字缝（或界行两侧的白缝）里≈0；线整片错位、斜穿字身时≈1 或更高。只量版框中段（页高 25%–85%），
    版心几乎没墨（空页）记 0。坐标与 `trim_outer_columns` 同：`res.verticals` 右上原点，图上 x = W-1-x。"""
    import numpy as np
    v = res.verticals
    if len(v) < 3:
        return 0.0
    H, W = gray.shape[:2]
    y0, y1 = int(H * 0.25), int(H * 0.85)
    ys = np.arange(y0, y1, 4)
    ink = gray[ys] < ink_threshold                                       # 行抽样
    xm = [float(line.x_at(res.height / 2.0)) for line in v]
    pitch = float(np.median(np.diff(sorted(xm))))
    lo, hi = int((W - 1) - max(xm)), int((W - 1) - min(xm))
    if pitch <= 0 or hi - lo < 2:
        return 0.0
    page = float(ink[:, max(lo, 0):min(hi, W)].mean())
    if page < 0.02:
        return 0.0
    ds = list(range(int(GUTTER_IN * pitch), int(GUTTER_OUT * pitch) + 1))
    ds = [-d for d in ds] + ds
    rows = np.arange(len(ys))[:, None]
    near = []
    for line in v[1:-1]:
        xs = np.round((W - 1) - line.x_at(ys)).astype(int)
        cols = np.clip(xs[:, None] + np.array(ds)[None, :], 0, W - 1)
        near.append(float(ink[rows, cols].mean()))
    return float(np.mean(near)) / page


#: `edge_strip`：书口条判据。天头（页高前 `EDGE_TOP` 比例）里逐列墨比例 > `EDGE_INK` 算书口条墨；从页边往里走，
#: 先放过页边留白 `EDGE_SKIP` px（墨层 `edge_margin` 清过的那一圈），连续 `EDGE_GAP` px 不是书口条墨就停；最多走页宽的 `EDGE_SIDE`。
EDGE_TOP, EDGE_INK, EDGE_SKIP, EDGE_GAP, EDGE_SIDE = 0.06, 0.5, 40, 12, 0.07


def strip_page_edge(gray, ink_threshold: int = 128):
    """把页边的书口条（叠着的书页边缘，二值后成一束贯穿天头到地脚的竖黑条）抹白，返回 (新图, 左抹宽, 右抹宽)。

    真版框线只在上下版框之间，天头没有；书口条从天头一直通到页底，二值化以后比细内框线更像「框」，网格模式会把外框
    定在书口边上、内插线整片偏（脉经 03 p42：真内框 x≈2366，网格框到 2428；03 p46 右边 5 条线跟着偏）。只抹页边
    连着的那一束，天头有零星墨、脏页不会一路抹进版心（脉经各册末页书衣实测）。"""
    H, W = gray.shape[:2]
    f = (gray[: max(1, int(H * EDGE_TOP))] < ink_threshold).mean(0)
    lim = int(W * EDGE_SIDE)
    out, cut = gray, [0, 0]
    for side in (0, 1):
        xs = range(0, lim) if side == 0 else range(W - 1, W - 1 - lim, -1)
        last, miss = None, -EDGE_SKIP
        for x in xs:
            if f[x] > EDGE_INK:
                last, miss = x, 0
            else:
                miss += 1
                if miss > EDGE_GAP:
                    break
        if last is not None:
            if out is gray:
                out = gray.copy()
            if side == 0:
                out[:, : last + 1] = 255; cut[0] = last + 1
            else:
                out[:, last:] = 255; cut[1] = W - last
    return out, cut[0], cut[1]


#: 页级网格页上，最外一列比内列中位窄到这个比例以下，就把外框线按中位列距往外推。
OUTER_NARROW_FRAC = 0.8


def pad_outer_columns(res) -> int:
    """`column_grid_pages` 点名页专用：最外一列明显窄于内列（< `OUTER_NARROW_FRAC` × 内列
    中位），说明那侧版框没印全、外框线落到了字上（殿本 vol04 p63：右框只下三分之一有墨，
    探到的「框」是第一列字的笔画，首列只剩 117px，半列字丢了）。把那条外框线按内列中位
    列距往外推、记成插值线。只动外框两条，内部界行不动；推出图外就不推。返回推了几条。"""
    v = res.verticals
    if len(v) < 5:
        return 0
    y = res.height / 2.0
    xs = [float(line.x_at(y)) for line in v]
    gaps = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    inner = sorted(gaps[1:-1])
    med = inner[len(inner) // 2]
    filled = list(res.vline_filled) or [False] * len(v)
    n = 0
    for idx, gap, sign in ((0, gaps[0], -1.0), (len(v) - 1, gaps[-1], 1.0)):
        if gap >= OUTER_NARROW_FRAC * med:
            continue
        shift = sign * (med - gap)
        if not 0 <= xs[idx] + shift <= res.width - 1:
            continue
        v[idx] = replace(v[idx], x_at_top=v[idx].x_at_top + shift)
        filled[idx] = True
        n += 1
    if n:
        res.vline_filled = filled
    return n


#: `grid_outer_trim` 找内侧细线时，搜索窗是「内邻线 + 中位列距」两侧各这么多倍 `grid_thresholds` 的 slot_tol；
#: 找到的线离原外框线不到这么多倍 slot_tol 就不认（窗口够得着原外框线时，联合搜索会挑回它：脉经 02:50 首列
#: 外线 119、目标 147，slot_tol 29 的窗里最强的就是原线）。
OUTER_TRIM_TOL = 0.5
OUTER_TRIM_AWAY = 0.5


#: 外列宽过内列中位这么多倍就不是「多圈进一条书口」了（列网整体不对、非正文页），不动。
OUTER_TRIM_MAX = 1.6


def trim_outer_columns(res, gray, ratio: float, *, n_cols: int | None = None, ink_threshold: int = 128,
                       col_pitch: float | None = None, frame_height: float | None = None,
                       gap_only: bool = False) -> int:
    """网格模式书级开关 `grid_outer_trim`：`pad_outer_columns` 的镜像——最外一列明显**宽于**内列
    （> `ratio` × 内列中位），说明外框线落到了版心条（书口鱼尾、书名卷次小字）外沿上，书口整条圈进了
    首／末列（脉经 02:50 c1 列宽 238，正文 0–180、内界线≈190、书口 195–255；网格模式选版框对时无界行的
    页各对支持数打平，按投影和挑中墨更重的鱼尾那条）。

    外框线改到「内邻线往外一个中位列距」：先在那附近（± 半个 slot_tol）用联合搜索找细线（`is_thin_rule`，
    同网格模式验线那把尺子），找到就按它定位；找不到就按中位列距平移、记插值（`vline_filled`）。
    线形一律取内邻线平移（折线页也一样，整页同为直线或三段），只改位置。只动外框两条，内部线不动。
    列数不等于 `n_cols`（本页版式列数）的页、外列宽过 `OUTER_TRIM_MAX` 倍的不动（序页、书衣等列网本来不对的页，
    脉经 02 p4／p77 外推 350–415px）。返回改了几条。"""
    import numpy as np
    from ..impl.keben.border import _vline_to_new
    from ..seg.grid import grid_thresholds, is_thin_rule
    from ..seg.lines import joint_search_coarse_to_fine
    v = res.verticals
    if ratio <= 0 or len(v) < 5 or (n_cols is not None and len(v) != n_cols + 1):
        return 0
    H, W = gray.shape[:2]
    y = res.height / 2.0
    xs = [float(line.x_at(y)) for line in v]
    gaps = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    inner = sorted(gaps[1:-1])
    med = inner[len(inner) // 2]
    thr = grid_thresholds(col_pitch or med, frame_height)
    tol = OUTER_TRIM_TOL * thr["slot_tol"]
    mask = None
    filled = list(res.vline_filled) or [False] * len(v)
    n = 0
    for idx, nb, gap, sign in ((0, 1, gaps[0], -1.0), (len(v) - 1, len(v) - 2, gaps[-1], 1.0)):
        if not ratio * med < gap <= OUTER_TRIM_MAX * med:
            continue
        target = xs[nb] + sign * med                     # 新坐标（右上原点）里，外框线该在的 x
        if mask is None:
            mask = (gray < ink_threshold).astype(np.float64)
        c_old = (W - 1) - target                         # 换回左上原点找线
        lo, hi = int(round(c_old - tol)), int(round(c_old + tol))
        hit = False
        if 0 <= lo and hi <= W - 1:
            m = joint_search_coarse_to_fine(mask, "v", lo, hi)
            if is_thin_rule(m, thr["min_score"], thr["max_width"]):
                # 找到的线只取位置（框中高处），线形跟内邻线
                found = float(_vline_to_new(m, W, H).x_at(y))
                if abs(found - xs[idx]) >= OUTER_TRIM_AWAY * thr["slot_tol"]:
                    target, hit = found, True
        if not (xs[nb] < target < xs[idx] if sign > 0 else xs[idx] < target < xs[nb]):
            continue
        if gap_only and not hit:
            # `grid_outer_fix`：没找到细线、按列距平移的落点得在字缝里，不然是外列本来就宽（版框留白），不收
            between = _band_ink(gray, ink_threshold)
            # 参照：本页满列字身的墨（各内列中段墨的 3/4 分位；短列、空列不拉低）。落点靠版心那半边（外半边可能
            # 就是书口条的墨）逐列墨中位到了它的 `OUTER_TRIM_GAP_INK` 倍，就是压着字（细界行、纸面杂点只占几列，不抬中位）
            col_ink = sorted(between(xs[i] + 0.2 * gaps[i], xs[i + 1] - 0.2 * gaps[i]) for i in range(1, len(xs) - 2))
            ref = col_ink[(3 * len(col_ink)) // 4]
            w = GUTTER_OUT * med
            if between(target, target - sign * w, stat="median") >= OUTER_TRIM_GAP_INK * ref:
                continue
        v[idx] = replace(v[nb], x_at_top=v[nb].x_at_top + (target - xs[nb]))
        filled[idx] = not hit
        n += 1
    if n:
        res.vline_filled = filled
    return n


#: `grid_outer_fix`：外列宽不到内列中位这么多倍、里面的墨又不到版心平均的 `OUTER_SLIVER_INK`，就是版框内侧白边
#: 上多出的一条线（脉经 02 p15：粗版框与首列字之间 70px 空白被当成一列，另一侧版框没认、整列字落在网外）。
OUTER_SLIVER_FRAC = 0.5
OUTER_SLIVER_INK = 0.5
#: 另一侧补外框线：在「外框线往外 [lo, hi] 倍列距」里找最实的竖线（版框）；外框线往外 `OUTER_ADD_TEXT` 倍列距里
#: 的墨得有版心平均的 `OUTER_ADD_INK` 倍以上（那边确有一列字落在网外）才补。
OUTER_ADD_RANGE = (0.6, 1.45)
OUTER_ADD_TEXT = 0.6
OUTER_ADD_INK = 0.3
#: `grid_outer_fix` 下收外框线找不到细线、按列距平移时，落点靠版心一侧贴线带的墨（逐列中位）得不到内邻列字身墨的这个比例（在字缝里）
OUTER_TRIM_GAP_INK = 0.5


def _band_ink(gray, ink_threshold: int):
    """页高 25%–85% 的行抽样墨图，和一个「新坐标 [a, b] 之间的墨比例」量具（新坐标右上原点，图上 x = W-1-x）。"""
    import numpy as np
    H, W = gray.shape[:2]
    ink = gray[np.arange(int(H * 0.25), int(H * 0.85), 4)] < ink_threshold

    def between(a: float, b: float, stat: str = "mean") -> float:
        lo, hi = sorted((int(round((W - 1) - a)), int(round((W - 1) - b))))
        lo, hi = max(lo, 0), min(hi, W - 1)
        if hi <= lo:
            return 0.0
        blk = ink[:, lo:hi + 1]
        return float(np.median(blk.mean(axis=0))) if stat == "median" else float(blk.mean())
    return between


def fix_outer_sliver(res, gray, *, n_cols: int | None = None, ink_threshold: int = 128) -> int:
    """`grid_outer_fix`：一侧外列是空白窄条（< `OUTER_SLIVER_FRAC` × 内列中位、墨 < `OUTER_SLIVER_INK` × 版心平均）
    时，去掉窄条外侧那条线（粗框条／双边框外线；里侧那条是双边框内线或字区起点，留着当外框线），在另一侧外框线往外 `OUTER_ADD_RANGE` 倍列距里找最实的竖线当版框补上。
    另一侧外框线外面得确有字（墨 ≥ `OUTER_ADD_INK` × 版心平均），否则不动。线形取那一侧外框线平移。
    列数不等于 `n_cols` 的页不动。返回改了几处（0／1）。"""
    from ..impl.keben.border import _vline_to_new
    from ..seg.lines import joint_search_coarse_to_fine
    import numpy as np
    v = res.verticals
    if len(v) < 5 or (n_cols is not None and len(v) != n_cols + 1):
        return 0
    H, W = gray.shape[:2]
    y = res.height / 2.0
    xs = [float(line.x_at(y)) for line in v]
    gaps = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    med = sorted(gaps[1:-1])[len(gaps[1:-1]) // 2]
    between = _band_ink(gray, ink_threshold)
    page = between(xs[0], xs[-1])
    if med <= 0 or page <= 0.02:
        return 0
    n = len(v)
    for out, inn, gap in ((0, 1, gaps[0]), (n - 1, n - 2, gaps[-1])):
        # 窄条里量逐列墨的中位（双边框的内细线、粗框条的毛边都只占几列，不抬中位）；外半边常压着粗框条，只量靠里的
        if gap >= OUTER_SLIVER_FRAC * med or between(xs[inn] + 0.15 * gap * (1 if out else -1),
                                                      xs[inn] + 0.6 * gap * (1 if out else -1),
                                                      stat="median") >= OUTER_SLIVER_INK * page:
            continue
        opp = n - 1 if out == 0 else 0
        sign = 1.0 if opp == n - 1 else -1.0                    # 另一侧往外的方向（新坐标）
        if between(xs[opp], xs[opp] + sign * OUTER_ADD_TEXT * med) < OUTER_ADD_INK * page:
            continue
        a, b = (xs[opp] + sign * OUTER_ADD_RANGE[0] * med, xs[opp] + sign * OUTER_ADD_RANGE[1] * med)
        lo, hi = sorted((int(round((W - 1) - a)), int(round((W - 1) - b))))
        lo, hi = max(lo, 0), min(hi, W - 1)
        if hi - lo < 0.3 * med:
            continue
        m = joint_search_coarse_to_fine((gray < ink_threshold).astype(np.float64), "v", lo, hi)
        if m.score <= 0:
            continue
        found = float(_vline_to_new(m, W, H).x_at(y))
        filled = list(res.vline_filled) or [False] * n
        straight = list(res.verticals_straight)
        new_v = replace(v[opp], x_at_top=v[opp].x_at_top + (found - xs[opp]))
        keep = [i for i in range(n) if i != out]
        lines, fl = [v[i] for i in keep], [filled[i] for i in keep]
        st = [straight[i] for i in keep] if len(straight) == n else straight
        if opp == n - 1:
            lines.append(new_v); fl.append(False)
            if len(straight) == n:
                st.append(replace(straight[opp], x_at_top=straight[opp].x_at_top + (found - xs[opp])))
        else:
            lines.insert(0, new_v); fl.insert(0, False)
            if len(straight) == n:
                st.insert(0, replace(straight[opp], x_at_top=straight[opp].x_at_top + (found - xs[opp])))
        res.verticals = lines
        res.vline_filled = fl
        if len(straight) == n:
            res.verticals_straight = st
        return 1
    return 0


def apply_head_raise_verdicts(res, verdicts: dict[int, int], n_rows: int, scale: float = 1.0) -> dict[int, int]:
    """人裁逐列抬头（`lookup.resolved_head_raise`，本页 `col → n_raised`）改写 `res.head_raise`，返回改了的列。

    判 0 的列去掉 Step1 认的抬头框；判 n ≥ 1 而 Step1 没认的列补一个 `estimated` 抬头框。补的框高：本页有
    Step1 认下的抬头列就取它们离主上版框的中位距离（同页抬头框一样高），没有就取一格高（版框高 / `n_rows`）；
    多抬一级多加一格。内外框间距同理取本页中位，没有就按内框往上 `HR_DEFAULT_PAIR_GAP`（乘本册 `head_raise_scale`）。
    Step1 已认的抬头列不动（框是量出来的，比估的准）。"""
    from statistics import median

    from ..impl.keben.border import HR_DEFAULT_PAIR_GAP
    from ..seg.frame_types import HeadRaiseBorder
    if not verdicts or len(res.verticals) < 2:
        return {}

    def btop(col: int) -> float:      # 同 detect_head_raise：主上版框在该列两条界行处的平均高度
        return sum(res.top.y_at(v.x_at(0.0)) for v in res.verticals[col - 1:col + 1]) / 2.0

    n_cols = len(res.verticals) - 1
    have = {h.col for h in res.head_raise}
    measured = [h for h in res.head_raise if h.col <= n_cols]
    cell = (res.bottom.y_at(0.0) - res.top.y_at(0.0)) / n_rows
    dist = median(btop(h.col) - h.inner_y for h in measured) if measured else cell
    gap = median(h.inner_y - h.outer_y for h in measured) if measured else HR_DEFAULT_PAIR_GAP * scale
    done: dict[int, int] = {}
    for col, n in sorted(verdicts.items()):
        if not 1 <= col <= n_cols:
            continue
        if n == 0 and col in have:
            res.head_raise = [h for h in res.head_raise if h.col != col]
            done[col] = 0
        elif n >= 1 and col not in have:
            inner = btop(col) - dist - (n - 1) * cell
            res.head_raise.append(HeadRaiseBorder(col=col, inner_y=float(inner), outer_y=float(inner - gap),
                                                  estimated=True))
            done[col] = n
    res.head_raise.sort(key=lambda h: h.col)
    return done


def _apply_vline_override(res, xs: list[float], chord_slope: bool = False, robust_slope: bool = False) -> None:
    """`vline_overrides`：用人核界行替换探到的竖线（按直线），`vline_filled` 全记人核（False）。
    斜率借最近的探测线。`chord_slope`（`vline_track` 开时传）：借弦斜率（版框上下两端连线），不借第一段斜率——
    折线的第一段斜率套成整条直线会斜出去十几 px（殿本 vol01 p100）。"""
    from ..seg.frame_types import VLine
    top_y = float(res.top.y_at(0.0)) if res.top is not None else 0.0
    bot_y = float(res.bottom.y_at(0.0)) if res.bottom is not None else float(res.height - 1)
    y_mid = (top_y + bot_y) / 2.0
    if chord_slope and bot_y > top_y:
        old = [(float(v.x_at(y_mid)), float((v.x_at(bot_y) - v.x_at(top_y)) / (bot_y - top_y))) for v in res.verticals]
    else:
        old = [(float(v.x_at(y_mid)), float(v.slope)) for v in res.verticals]
    if robust_slope and len(old) >= 3:   # 借斜率只在斜率不离群的探测线里挑：版心侧误探线斜率可达 0.0157（邻线 0.0014），整条人核线会被带歪几十 px
        _sl = sorted(t[1] for t in old)
        _med = _sl[len(_sl) // 2]
        _ok = [t for t in old if abs(t[1] - _med) <= 0.005] or old
    else:
        _ok = old
    new = []
    for x in sorted(float(x) for x in xs):
        sl = min(_ok, key=lambda t: abs(t[0] - x))[1] if _ok else 0.0
        new.append(VLine(x_at_top=x - sl * y_mid, slope=sl))
    res.verticals = new
    res.verticals_straight = list(new)
    res.vline_segments = 1
    res.vline_filled = [False] * len(new)


class BorderDetectParams(BaseModel):
    expected_cols: int | None = Field(default=None, description="列数先验；None = 用 Book 的 expected_cols")
    ink_threshold: int = 128   # 二值化墨阈值（灰度低于它算墨）

    column_grid_pages: list[int | str] = []
    """页级网格模式：点名的页竖线走 `column_grid`（版框定死、列距均匀），其余页照书级配置。
    用在界行断续、自由模式挑了假竖线或漏了一条界行、整列没切出来的页，例如殿本 vol05 p55／
    p123、vol04 p80（2026-10-19）。写法同 `column_gate.period_prior_pages`：
    `params: {border_detect: {column_grid_pages: [55, 123], grid_col_pitch: 185}}`。
    缺省空，空时本字段与 `grid_col_pitch` 都不进参数 dump，产物与加字段前逐字节相同。"""
    grid_col_pitch: float | None = None
    """`column_grid_pages` 那些页用的列距先验（px）；None = 用书级 `col_pitch`。"""
    grid_lattice_fallback: bool = True
    """**适用范围（CV1 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：殿本换源后 column_grid_pages 点名页网格选不出版框对时的兜底；只对点名页生效。**
    `column_grid_pages` 那些页上，网格模式选不出版框对（版框那条线不在候选池里）时，按已探到的
    细界行拟等距网格、在图内框出 `expected_cols` 列再逐槽验线（`peak_line_search.lattice_frame_pair`），
    不再退回截断。殿本换源 vol12 p139（GUJI-748）：右版框贴图边、左边带进邻叶版心，上下外框都没探到，
    网格模式与自由模式结果相同、只出 8 列。写法
    `params: {border_detect: {column_grid_pages: [139], grid_col_pitch: 133, grid_lattice_fallback: true}}`。
    只管点名页（兜底：原先选不出版框对时退回截断，开了只在那种页上有变）。**2026-12-21 起缺省开**（用户令；关写 `grid_lattice_fallback: false`；缺省开不进参数 dump）。四本书（010/新唐书12/三国志03/汉书12）无点名页、0 页变；殿本 vol12 p139 是动因。"""
    grid_half_rules: bool = False
    """**适用范围（CV1 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：康熙字典武英殿本（988mhdsvsz，KX）一类「每列正中还印一条细界行」的网格模式书，只放它的书层。无半线的书开了会变坏：全上古文010 39/180 页变（蓝线切进字）、四库总目殿本 vol37:74（最右列线被拉斜 x_at_top 1787→1665、slope 0.09，斜切「原作淵」字列；ZM 12-21 点名页 18 页只此 1 页变）；注意四库总目殿本≠康熙字典殿本。适用版式：每列正中有细界行。KX 12-21 在康熙字典 cv0.11.30 上量：v03 88 页里 13 页正文变、看图全变好；v20 128 页里 31 页正文变、看了 15 页都变好；变坏只有 v20 p71（一条线斜 −0.037）、p107（0.029）两条线，无整页变坏；988mhdsvsz 基础配置已开。结案：缺省关、不删、归康熙字典书层。**
    网格模式（书级 `column_grid` 或点名页）下，每列正中还印一条细界行的书（康熙字典殿本：注文双行之间
    有线、字头大字处断开，2026-12-07）：选版框对时按半列距数支持，版框两端只取细线（粗条是版心外缘）。
    不开时 v03 约 1/10 页、v20 约 1/4 页选到错位的一对——把版心字条当成一列、真末列丢掉，字头被劈成两行夹注。
    写法 `params: {border_detect: {grid_half_rules: true}}`。缺省关不进参数 dump，产物与加字段前逐字节相同。"""
    grid_text_fit: bool = True
    """**适用范围（CV1 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：网格模式（书级 column_grid）的书、插值线较多的页；非网格书不生效，全上古文书层已开。**
    网格模式下，没界行可验的开口段（整页只有版框、或某侧没有细线）的插值线按文字投影谷重拟，
    不再是版框两端按列距硬等分（全上古文 001：约 33 页 89 列整体偏 0.1–0.25 列，列图字贴一侧、夹注误判）。
    **2026-12-21 起缺省开**（用户令；关写 `grid_text_fit: false`；缺省开不进参数 dump）。只在网格模式下「没界行可验」的开口段生效（兜底性质），全上古文 001 书层早已开、约 33 页受益；非网格书与有界行可验的页不动。"""
    fat_edge: bool = False
    """**适用范围（CV1 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全上古文（页边有粗黑边带、半高宽 70+px）；001 全册 74/176 页线变、未审；别的书页边没有这么粗的黑边带，所以只放全上古文套书层。**
    页边那条线落在粗外条（黑边带，半高宽 70+px）上时，条的倾角由噪声定、常比同页细界行大一个量级
    （全上古文 001 p161 col13：版框 0.0172，细界行 ~0.004），列窗在列底偏出 70px、削掉小注右半字。
    开了就把那条线的倾角改成同页细界行的中位数重找位置（`seg/lines.refit_fat_edge`，倾角差 > 0.006 才动，
    网格与自由两种模式都管）；网格模式另把仍落在粗条上的版框位置从条中心挪到内缘再排槽（`to_inner_edge`），
    否则页边列比列距宽出的半个条宽会让靠边几槽的真界行验不上、被插值线顶替。
    `params: {border_detect: {fat_edge: true}}`。缺省关不进参数 dump，产物与加字段前逐字节相同。"""
    col_ink_recenter: float = 0.07
    """**网格模式（column_grid）的修复，2026-12-22 起缺省开 0.07（用户 12-21 令；关写 0）。适用：界行淡成发丝、验线抓到字笔画的网格书（目前只有全上古文触发）；别的书不触发＝不变（脉經、殿本、康熙字典、朱楓林集实测 0 页触发，非网格书钩子不执行）。**
    界行淡成发丝、验线抓到字笔画的页（全上古文 CADAL 刻本 023 的 21 页）：页分（正文列窗内墨质心相对窗心偏移/窗宽，CV2 口径）> 本值且界行斜率抖动 > 0.03，
    或列宽出带/交叉 ≥ 3 列，才按字墨把正文列之间的界行重定到列心中线；界行穿字密度低（真发丝线）、重定后穿字密度没降、非正文页（页型表里非 body 的页）、
    旧线斜率大体一致只有个别离群的页（003 p25，rev 6）都不动。
    不满足触发条件的页逐位不变，非网格书该开关不生效。缺省值不进参数 dump，开着时 dump 带 `col_ink_recenter_rev`。写法 `params: {border_detect: {col_ink_recenter: 0}}` 关。见 `seg/ink_center.py`（改判据升 INK_CENTER_REV）。"""
    grid_pitch_auto: bool = False
    """**适用范围（CV1 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：网格模式、各册页宽不一致的书（全上古文 100 册页宽 3900–4770）；非网格书不生效。**
    网格模式下，每页按竖向投影的自相关实测列距（先验 `col_pitch` ±25% 内取峰；峰不明显就用先验），
    再拿这个页级列距去选版框对、算阈值。同一书各册页宽／留白不同、`col_pitch` 不必逐册手量（全上古文 100 册页宽 3900–4770px）。
    `params: {border_detect: {grid_pitch_auto: true}}`，要求书／册已写 `col_pitch`（当先验）。缺省关不进参数 dump。"""
    grid_outer_trim: float = 0.0
    """网格模式（书级 `column_grid` 或点名页）下，首／末列宽于内列中位这么多倍就把外框线收到「内邻线往外一个
    中位列距」，先就近找细线、找不到按列距平移（`trim_outer_columns`）。给半叶图书口紧贴版框、网格模式把书口
    外沿当版框的书用（脉经，2026-11-18，GUJI-774）：`params: {border_detect: {grid_outer_trim: 1.12}}`。
    0＝关（缺省），不进参数 dump，产物与加字段前逐字节相同。"""
    grid_free_fallback: float = 0.0
    """书级网格模式下，内竖线穿字分（`gutter_ink_score`）高过这个值，就再用自由模式（＋列距救援）探一遍，
    线数相同且穿字分不到网格模式的 `GRID_FREE_RATIO` 就改用自由模式的线。给界行大多没印出来、网格靠插值补线，
    但个别页列距不匀、补出的线整片错位斜穿字的书用（脉经 02 p15、03 p40，2026-11-18，GUJI-774）：
    `params: {border_detect: {grid_free_fallback: 0.15}}`。0＝关（缺省），不进参数 dump，产物与加字段前逐字节相同。"""
    grid_outer_fix: bool = False
    """**适用范围（CV1 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：网格模式书外框线后处理；非网格书不生效。**
    书级网格模式下外框线的后处理（在 `grid_free_fallback` 换线之后做，换没换线都做）：①外列是空白窄条就去掉窄条
    外侧那条线、在另一侧找版框补一列（`fix_outer_sliver`）；②开了 `grid_outer_trim` 的，收外框线挪到这一步做，
    而且找不到细线时只在落点是字缝的情况下按列距平移（外列本来就宽、是版框留白的不收）。脉经 02 p15（左边版框内白边
    多一条线、右边整列落在网外）、02 p24（换线后右线落在书口上），2026-11-18 用户指出。缺省关，不进参数 dump。"""
    edge_strip: bool = False
    """**适用范围（CV1 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：脉经一类「书口条从天头通到页底、二值化后成一束竖黑条」的页边；汉书12 实测 12/81 页变（未看图），别的书没有这种条，开了反而可能抹掉真外框，所以只放脉经书层。**
    探竖线之前先把页边书口条抹白（`strip_page_edge`）：书口条从天头通到页底，二值化（册 `ink`）后成一束竖黑条，
    比细内框线更像框，把外框吸到书口边（脉经 03 p42、03 p46，2026-11-19 用户指出、A22 定位）。只给 `detect_borders`
    用，穿字分、外框修整等仍看原图。缺省关，不进参数 dump。"""
    pitch_rescue_drop: int = 0
    """列距救援按原线数拟不出时，再少 N 条线（1..N）重拟（`pitch_rescue.rescue(drop_max)`）：夹注页两行小字中缝被当界行、一列劈成两个半列，线数虚多，
    按原线数怎么拟都进不了列宽带（汉书 12 册 6/12/14/30/38/44/46、13 册 24/26/32 页，整列 0 格）。缺省 0＝关，不进参数 dump。"""
    edge_text_wide: bool = True
    """宽 edge 窗里有正文就不当页缘空边（2026-12-22，CV0 转 CV2 整列漏切自检 CUT.UNCOVERED_EDGE_COLS；三国志 10:165:1、13:82:1、14:27:7、汉书 23:6:1）：
    最外一个列位宽 >1.8 倍中位（`classify_columns` 判 edge）而里头其实是漏了一条界行、并成一窗的两列正文（窗宽≈2 倍列距，字墨不比正文列少）时，
    原来 edge 豁免列宽检查、列距救援不动、下游 non_body_column 整列 0 格。开了以后：列距救援旧判据救不了的页，再试一遍「窗内字墨（扣粗黑竖条）≥ 其余列中位 0.7 倍就不当 edge 豁免」的判据去补线；旧判据已救好的页不动（只让页变好）。真页缘空边（无字）仍判 edge。**缺省关（12-22 退回）**：缺省开曾让汉书 23:4（原本探对、8 列）变成 col1 并窗 406 加多出边列 138，CV2 逐版二分到 29534a1c3；判据修到「只让页变好」并扩大对照（汉书／三国志／后汉书各册逐页）前不开。
    """
    pitch_rescue: bool = True
    """列距救援（`impl/keben/pitch_rescue`，2026-10-23 sheldon 定缺省开）：自由模式探出的页上有一条列
    < 0.7 × 中位列宽（多挑了假竖线、外侧一整列落到网外）时，先用网格模式重探，选不出版框对再
    「去掉劈开窄对的线、在有字的一侧补外框线」，再不成就从自由线、网格线、外推外框线里拼一串等宽列（fuse）；
    新列网干净才接受。没触发的页逐字节不变。"""

    head_raise_scale: float = 1.0
    """抬头框探测的像素尺度（`border_geometry.HR_SCALE_LENGTHS`，2026-10-26，GUJI-748）：本册图相对殿本旧图
    的缩放比。那组长度常数是在旧图上量的绝对像素，换图源 siku-qiefen-v2（约 0.70 倍）后抬头框整片认不出
    （vol07 新 p43 五列抬头全丢）。换源的册与 `bottom_gap`、`period_prior` 乘同一个缩放比，如
    `params: {border_detect: {head_raise_scale: 0.7021}}`。缺省 1.0 不进参数 dump，产物与加字段前逐字节相同。"""

    head_raise_notch: bool = True
    """主上框认在抬头框上的页改认缺口（`impl/keben/border.notch_top`，2026-11-20，A22）：一页上抬头列占多数时，主上版框被认在
    抬头框的内框线上，没抬头的列反成版框上的「缺口」，整页抬头认不出（殿本 vol24 p27、vol28 p4–24 卷首段 15 页：抬头格只有 20 多 px
    高、缺口里切出假字格、抬头列末字没格；原先只能逐页写 `hline_hints`）。开了：本页一个抬头框都没认出、又没写 `hline_hints.top`
    时，找「主上框不横穿、下面先白后有框条」的缺口列，主上框挪到缺口列的框条内沿重探抬头，缺口以外的列全认成抬头才接受。
    殿本 vol05/24/28/60/95 共 796 页只动这 16 页、看图全对。缺省关，不进参数 dump，产物与加字段前逐字节相同。"""

    head_raise_fit: bool = True
    """抬头列认下以后校内框高度（`impl/keben/border._fit_head_raise`，2026-11-25，A21 版面基准）：①相邻两列都抬头、本列内框
    低出一截而邻列高度上有细线，改到那条线（原来认在抬头字顶笔上，殿本 vol01 p30、vol04 p6）；②只有粗外框的列内框按粗框外延
    ＋本页内外间距推（原来落在粗外框上）；③量上外框时跳过抬头列（抬头列那一段主上框上方没有外框条，抬头列占多数的页原来量不出
    外框）。2026-11-25 起缺省开（用户定），进参数 dump；不要就在册配置写 false。"""

    top_weak_ratio: float = 0.3
    """上版框弱线护栏的门槛（1.20，`seg/lines._weak_top_guard`）：选中的上框线横向墨量不到带里最强横线的这个比例才动。
    缺省 0.3 是殿本定的（16516 页只动 15 页；再高会把抬头页主框换成抬头框顶线）。写本（史記文淵閣本）框条下有一道细虚线、
    首行字顶齐平，线落在字顶时墨量是最强线的 0.30–0.42，册配置写 `params: {border_detect: {top_weak_ratio: 0.45,
    top_weak_floor: 0.25}}`。缺省值不进参数 dump。"""

    top_weak_floor: float | None = None
    """弱线护栏改取哪条线（1.20）：None＝取投影 ≥ `top_weak_ratio`、在选中线之上最靠页心的一条，挪不够 0.021 页高就不动（殿本）；
    给了值＝先只留离选中线 ≥0.021 页高、投影 ≥ 这个比例的线，再取最靠页心的一条（写本：要越过字顶附近的碎横、落到框条下那道细虚线）。"""

    bottom_weak_ratio: float = 0.0
    """下版框弱线护栏（`seg/lines._weak_bottom_guard`，2026-11-08）：选中的下框线横向墨量不到带里最强横线的这个比例、
    它下方 ≥0.021 页高处另有够强的横线，改取最靠页心的那条（只往下挪）。殿本 vol20–99 新图源写 0.3（13,320 页只动 17 页、
    看图全对：末行字底／淡横被当下框，整页少切一格或切掉字脚）。缺省 0＝关，不进参数 dump，产物与加字段前逐字节相同。
    配了 `bottom_gap` 的册（vol01–19）有跨页先验救援，不用开。"""

    bottom_lock_reslope: bool = True
    """下框贴搜索带边界时连倾角一起重找（`seg/lines.find_horizontal_border` 的 `lock_reslope`，2026-11-08）：
    贴边的 primary 是截断伪影，倾角也是假的（vol12 p27 新图挑了 0.047 的斜角），沿它找非边界峰找不回倾角≈0 的真框，
    下框停在末三四个字中间、各列末 2–4 字没格。开了在粗扫各档倾角里找非边界峰，分数超过原倾角最好峰 2 倍才换。
    殿本 99 册新图只有贴边页受影响（普查见 PR）。缺省关，不进参数 dump，产物与加字段前逐字节相同。"""

    top_edge_reslope: bool = True
    """上框贴图顶时连倾角一起重找（`seg/lines.find_horizontal_border` 的 `top_edge_reslope`，2026-11-08）：殿本 Commons 新图
    按版框裁、上方只留 pad，抬头框顶／纸边暗条贴着图顶，联合搜索在图顶截断处拿到窄峰高分、倾角也是假的（vol14 p45 y=0、
    倾角 0.035，真框在 128–146 行），整页上框、抬头全错。开了贴图顶时在 ±0.05 各档倾角里找离开图顶的最好峰。
    缺省关，不进参数 dump，产物与加字段前逐字节相同。"""

    inner_pull: bool = True
    """内框线落在外板框粗条上时拉回内板框（`impl/keben/border.pull_inner_line`，2026-11-23）：双线版框的书内板框线磨淡时，
    探出的上／下框会落在外框粗条上（殿本下框偏 8–33px，全唐文下框 31px，layout-gold 已知问题 1／4）。只对册配置声明了
    `frame_layers: 2` 的边起作用，估位用册 `outer_gap`。layout-gold 79 页：偏差 >8px 的边 43→38，改善 19 处、回退 2 处（金标本身有歧义的页）。
    2026-11-25 起缺省开（用户定：没问题的开关尽量缺省开），开关都进参数 dump；不要就在册配置写 false。"""

    outer_scale: bool = True
    """外框探测按列距缩放（`impl/keben/border.detect_outer_borders` 的 `outer_scale`，2026-11-26 CV1）：外框探测的像素量
    （搜索窗上限 78、墨条厚度上限 40、外延刹车、先验窗）是按殿本（列距约 185px）标的；全唐文大图（列距约 350px）外框粗条厚约
    56px、离界行外延约 80~95px，压在窗边或被厚度上限挡掉，上下框判 none 或外延截在 78（046 p93、qtw005:48、qtw120:118）。
    开了列距 >220px 的页按 列距/220 放大这些量，列距 ≤220 的页（殿本、脈經、史記正文）逐字节不变。
    layout-gold 79 页：框型判对 287→289，殿本、史記 0 页变。
    2026-11-30 起缺省开（用户定新缺省标准；脈經书层关：列距 >220px 才起作用，脈經两张非正文空白页会多判右侧双框）：
    缺省开且进参数 dump（12-01 CV0 改口径）：没写键的书从 border_detect 起判过期；升钉写旧值 false 的书（脈經）指纹与没写键的不同。"""

    split_offset_flag: bool = False
    """疑似拆页中缝切偏页旗（CV0 split_signals，12-22；12-23 CV0 定：显式配置、缺省关）：只给页挂旗 `split_offset_suspect`（挂在第 1 列），不停页、不改线、不改切分结果。
    只适用文渊阁整开原图拆半叶的书（汉书、后汉书、三国志、史記、新唐书）：半叶贴着版框裁，网格外多出一列宽才是切偏；全唐文等单叶带宽边距的书网格外本来就有 ≥1.4 列宽，开了会满屏误报（全唐文 061/031/100 册抽 100 页全报）。
    表格页与册配置 `page_kinds` 点名的非正文页不出。缺省关不进参数 dump；放在文渊阁组层（wenyuange）打开，别的书不开。"""

    crop_fix: bool = False
    """**适用范围（CV1 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：写本类（文渊阁套书：汉书、史記、三国志、新唐书）页图把外列裁偏、版心并进外列的页；开了会改这些页的列号、已有按列号的人钉要迁，汉书12 实测 17/81 页变，所以只放文渊阁套书层、不进全局缺省；刻本（殿本等）版框完整，用不上。**
    页图裁偏的列线修正（Q12，2026-12-01；`impl/keben/crop_fix.py`）：①假竖线劈列（外列被裁在页图外、凑数的线落在字身上）→
    并回一列、用页图边补外线；②版心（书口条）并进外列（版心一侧版框线定在页图边）→ 劈出版心段、`line_index.kind=banxin`。
    只在列数恰为 `expected_cols` 且形态吻合时动，其余页逐位不变。**缺省关是有意保留的特殊情况（2026-12-21 CV0／CV1）：不是修得不对（新唐书12 前40页 23/185 页变，叠图逐页看旧线穿字身、新线落列间，全改对；全上古文010、三国志03 0 页变；汉书12 17/81 页变），而是它会移动列号。切字的第 7–13 种列级人定切分（head-raise-columns、column-slots、layout_slots、manual-cells、touching-cuts、solo-notes，见 `doc/2-切字/切分覆盖.md`）按「书:页:列（:格）」认列号，列号一移就悄悄挂到邻列上、不报错，按 u 绑只管单字人裁、管不到这些，seg_screen 筛查也不自动迁。现阶段由书线按书、按页开（文渊阁套书：汉书书层已开）。重新提缺省开的条件：①有「列号变了就迁钉或拦下」的保护；②有第二种版式变化页的叠图。**缺省关，不进参数 dump。"""
    edge_half_col: bool = True
    """页缘半列（v0.12 ⑥，CV1 12-15；`impl/keben/crop_fix.fix_edge_half`，汉书 12:20/22/28/36）：最左列被页图裁成半列时，列距救援凑出的末线落在字身中间、
    真边线是页图边——末线沿线墨不连续、末列＋到页图边的余白 ≥0.7 倍列距（非版心窄边）才把末线挪到页图边，其余线不动。形态不符逐位不变。缺省关，不进参数 dump。"""
    edge_half_first: bool = False
    """**适用范围（CV1 2026-12-21）：文渊阁写本类、页图右缘把首列裁成半列的书（三国志线 T5：12:47、13:179 等「整页错一列」页），放三国志套书层写 `border_detect.edge_half_first: true`；缺省关。**
    **为什么不缺省开**：12-21 曾改缺省开，layout 金标上脈經 3:16、6:50、4:30 三页被多补一条页图右缘外的线（x≈2524–2574，y 665–3900）、正文列数 12→13，n_cols_acc 0.857→0.429（MJ 本机 layout_bench 单关 edge_half_first 复原 extra 0 与 n_cols 0.857）。脈經半叶 12 列、外框粗、版心侧有半列，形态也能满足本判据（余白条有粗外框毛边的墨）。重提缺省开的条件：判据能把框外多出的窄条／粗外框毛边排除，且脈經金标 11 页不变。
    右缘半列（12-19，三国志线 T5；`impl/keben/crop_fix.fix_edge_half_first`，三国志 12:47、13:179 等）：页图右缘把首列裁成半列、探出的线是「7 整列＋版心侧一条」时，
    在页图右边补一条线、把版心侧那条末列标 `kind=banxin`，首列得到格网，整页的列与整理本行对齐。余白条没墨（真页边距）、末列宽不在 0.7–1.35 倍列距、其余列宽不匀的页逐位不变。
    缺省关，不进参数 dump；按页开用 `page_switches`（step=border_detect，set={"edge_half_first": true}）。"""
    col_kind_pages: dict[int, dict[int, str]] = {}
    """人核列类型钉（v0.12，CV1 12-15，页缘半版心／卷尾题列等第一步认不出的非正文列）：`{页: {列号: "banxin"}}`，列号＝`line_index` 的列位（1 起、右→左，含 split 的两半各占一号）。
    钉到的列 `line_index.kind=banxin`，下游同版心一路不切；也认 `body`（12-22，CV2 汉书 05–11 改 table_cols 时表旁正文列第一步判不出类型、下游 `non_body_column` 不放行：按页强指为正文列，`line_index.kind=body`；
    只对点名页的点名列生效，不改自动判列型的规则）；别的值报错。缺省空、空时不进参数 dump，产物逐字节不变。"""
    expected_cols_pages: dict[int, int] = {}
    """按页列数（2026-11-12，殿本 vol01 p100：图上 10 列、版框只探出 9 列，参校本质检）：`{页: 本页列数}`，覆盖册级 `expected_cols`。
    职名页、个别页列数与册级不同时用；一般同 `vline_overrides` 配用（给出本页全部竖线）。border_detect、border_detect_gate、
    column_gate 三处都要写同一张表。缺省空，空时不进参数 dump，产物与加字段前逐字节相同。"""
    top_snap_bar: bool = True
    """单线版式（册 `frame_layers.top: 1`）的上框线若落在字顶、真框条在上方 50–80px，贴到条的内沿（CV1 12-01，脈經册 2 的 16 页被判 double、列顶被截；`snap_top_to_bar`）。缺省关、关时不进参数 dump。"""
    head_raise_clip: bool = True
    """丢掉内框落在页图顶之外（`inner_y<0`）的抬头框（CV1 12-04，殿本 vol38 p66：`hline_hints.top=75` 把上框挪对后，按旧上框裁的人裁抬头 6–8 列推出 inner_y≈-43 的页外框；在人裁改写之后丢，人裁数据本身不动）。缺省关、关时不进参数 dump，产物逐字节不变。"""
    vline_override_robust_slope: bool = True
    """`vline_overrides` 借斜率时只在斜率不离群（离中位 ≤0.005）的探测线里挑最近的（CV1 12-01，全唐文 043:47：版心侧误探线斜率 0.0157，人核线借它整条歪 35px）。缺省关、关时不进参数 dump，产物逐字节不变。"""
    vline_overrides: dict[int, list[float]] = {}
    """页级人核竖线（2026-11-02，史記文淵閣本 06 p63、04 p122 类）：自由／网格模式在右（左）外框被扫描裁掉、
    小注双行带内多出一条假界行的页上都挑不对界行（整列漏掉、小注缝被当成列界）。点名的页用人核给的界行
    **右上原点 x（与 `borders.verticals` 同一空间：离页右缘的距离，版框中高处，升序＝右→左）**整串替换探到的竖线；每条线的斜率取探到的最近一条（没有就 0），一律按直线。
    写法 `params: {border_detect: {vline_overrides: {63: [0, 167, 363, 562, 775, 1055, 1274, 1484, 1735]}}}`。
    缺省空，空时本字段不进参数 dump，产物与加字段前逐字节相同。"""

    hline_hints: dict[int, dict[str, float]] = {}
    """页级人给上／下版框位置（2026-11-09，GUJI-758，殿本第 9 轮上版框认错 10 页）：抬头框顶贴图顶的页，自动探测把抬头框顶
    当成上版框，整页抬头认不出、列窗整体上移。点名的页给那条框线在**页面横向中点处的 y**（左上原点行号）：线就放在这个 y，
    倾角取附近 ±`seg/lines.HINT_RADIUS_FRAC`×页高（殿本 ±53px）里最强横线（粗框条）的；折线、抬头框、外框都在这条线上算。
    殿本按「框条内沿约定」给粗框条下面那道细线的 y（自动探到的页也取它）。给了 `bottom` 时不再「推到下框条」。写法
    `params: {border_detect: {hline_hints: {156: {top: 187}, 27: {top: 210, bottom: 2580}}}}`。
    缺省空，空时不进参数 dump，产物与加字段前逐字节相同；只有写了的页结果变。"""

    bend_w80_med: float | None = None
    """弯页门槛（页级界行 w80 中位，px；`seg/polyline.fit_vlines_polyline` 的 `w80_med_min`）：中位不到它、任一条也不到
    `BEND_W80_MAX` 的页按直线页走，否则整页三段折线。None＝代码常数 `BEND_W80_MED`（7）。写 0＝量得出 w80 的页一律三段折线
    （书级 `vline_polyline: false` 仍优先）。殿本第7轮换 Commons 图源后界行清楚、w80 中位约 6，约一半的页判成直线页；
    Step2 直线列整列一个单应，把列宽上下 5–10% 的差变成字距上疏下密，row_segment 等距格网优先就把列首列尾的字切半
    （R02 碰裁边 17%→30%，ai-team domain/CV/质检/待审原因深挖/R02-第7轮列端切半-A20）。殿本在 book_defaults 写
    `params: {border_detect: {bend_w80_med: 0}}`。缺省 None 不进参数 dump，产物与加字段前逐字节相同。"""

    outer_bar: bool = True
    """左右外框线「先找粗外框条、再找内框细线」（`impl/keben/border.refit_outer_by_bar`，2026-11-24 用户定）：细线磨没的
    地方按「粗条内沿 − 本页间距」补，收成三段折线；现线压在细线上的横带不动，没有粗条的一侧不动。殿本 vol02 p150、
    vol01 p9 这类细线磨没、算法贴到粗条内沿或白纸上的页偏 25–33px → 2–4px。换了线的直线页整页转三段格式。
    2026-11-25 起缺省开（用户定），进参数 dump；不要就在册配置写 false。"""

    vline_track: bool = True
    """竖线逐条「先直线、贴不住再折线」（`impl/keben/border.refit_vlines_by_track`，2026-11-23 用户定 B）：每条线沿现线
    追细墨（线旁鱼尾、粗框条边上的碎墨不算），直线残差够小就用直线，否则试折点位置自由的三段折线，折角小、每段有细墨
    支撑才收；磨没的线不动。不看页级 w80 门槛、也不看书级 `vline_polyline`。79 页版面金标上偏 >5px 的线 88→19。
    换了线的直线页整页转三段格式。逐行追不到细墨的淡线再看灰度暗度分段找（淡线兜底，11-25）。
    2026-11-25 起缺省开（用户定），进参数 dump；不要就在册配置写 false。"""
    snap_revert_straight: bool = False
    bend_outlier_px: float = 36.0
    """折线拟合的同页离群护栏（`seg/polyline.fix_bend_outliers`，在 `col_ink_recenter` 之后、重定过的页不走，2026-12-22 缺省开 30，CV1）：内线的折点位移跟同页其余线中位位移差 > 此值（px）、且偏出去的那段沿线墨覆盖 < 0.6（不是连续印线）时，这条线改借同页中位位移（≈不弯）。
    治「淡界行页顶区域没有印线、直线位本是字缝空白，折线反被字笔画勾走」：脈經 5:46 右三列页顶推偏 44–51px（列首大字被切成夹注）；全上古文 001 p74/p118 等页最左几条插值线。外框线不适用；有真印线的弯（覆盖 ≥0.6）不动；写 0 关。缺省开不进参数 dump。"""
    """**适用范围（CV1 2026-12-22）：康熙字典武英殿本（KX，v03 p66 一类相邻几条线上段一起折进字里）；放康熙字典书层写 true，缺省关。**
    **为什么不缺省开**：12-21 曾改缺省开，脈經 layout 金标 4:30 左数第 6 条竖线（真折线）被整条退回直线，偏差 6.76→10.30px，line_ok 0.7821→0.7692，>5/10px 页 17/6→18/7（MJ 本机单关它即复原）。「退回直线」对真折线的书是退步。重提缺省开的条件：退回直线后贴墨更差就不退，且脈經金标 11 页不变。
    界行重定位被「压界行不许比直线少」护栏拒掉、而现役折线压界行比例比直线还低时，整条退回直线（`impl/keben/border.snap_verticals_to_evidence(revert_straight=True)`，
    KX 12-09，殿本 v03 p66 相邻三条线上段一起折进字里、c5／c7 右行被裁）。缺省关、关时不进参数 dump，产物逐字节不变。"""
    bottom_bar_reslope: bool = False
    """下框落在粗黑条（几十 px 厚）上时，线贴条上沿、倾角按条重拟（`impl/keben/border.reslope_bottom_to_bar`，2026-12-20，CV1）：
    粗条上联合搜索倾角几乎不定，半高宽评分偏爱极端倾角（全上古文 005:30 slope 0.031，真条约 0.015），线一头切进条里、一头离条很远，
    条落进列内成末格。人给了下框不走；册配置 `page_kinds.cover` 点名的书衣／封面／空叶页也不动（12-22）。2026-12-21 曾缺省开，**12-23 起改回缺省关**（A21：全上古文 001 p23/29/32/36/38 共 5 页 12 列下框上提压进末字、末字被切；总管定丢正文不留在缺省里）；确有好处的书在书层或按页写 true；缺省关、关时不进参数 dump。
    验证：全上古文 005 前 60 页 46 页下框变（线从粗条中间／下沿到条上沿＝朝字内边，符合粗框标内边口径），row_segment 比对 10 列全是改善或中性；002、023 各 83 页变，抽 9 页叠图同向；全唐文 10 页金标下框 p95 +1.9px。"""
    bottom_open_edge: bool = True
    """界行竖线越过下框线一直通到图底（图在这页下边截断，真下框不在图里）就把下框挪到图底（`impl/keben/border.open_bottom_edge`，2026-12-16，CV2）：
    没有下框条时下框只能取带里最强的峰（字密度峰、字间隙），认在字当中，每列丢末 2–3 字、格位表整体错位（新唐书 12 p30 等 19 页）。
    人给了下框（`hline_hints.bottom`）不走。缺省关、关时不进参数 dump，产物逐字节不变；书层按需写 true。"""
    head_raise_pretrack: bool = True
    """抬头框探测用逐线追墨（`vline_track`）**之前**的竖线（`impl/keben/border.detect_borders(head_raise_pretrack=True)`，2026-12-01，CV1）：
    追墨后的竖线外推到上版框上方会偏几 px，抬头列的墙线判据对窗口位置很敏感，殿本 03:98 第 7 列（「世祖章皇…」）因此丢抬头、
    首格「世」落在列图外。只在 `vline_track` 开时有意义；其余（外框、下游竖线）仍用追墨后的线。缺省开且进参数 dump（12-01 CV0 口径）：没写键的书从 border_detect 起判过期；书层写 false 关＝旧行为，写 false 的指纹与没写键的不同。"""


    @model_serializer(mode="wrap")
    def _drop_off_merge(self, handler, info):
        """缺省关的开关关着时不进 dump：没开的书 `params_hash` 与加这个字段之前逐位相同。"""
        d = handler(self)
        if isinstance(d, dict) and self.top_snap_bar:
            d.pop("top_snap_bar", None)
        if isinstance(d, dict) and not self.snap_revert_straight:
            d.pop("snap_revert_straight", None)
        if isinstance(d, dict) and self.bend_outlier_px == 36.0:
            d.pop("bend_outlier_px", None)
        if isinstance(d, dict) and not self.bottom_bar_reslope:  # 12-23 起改回缺省关：关时不进 dump（与 v0.12.16 同口径），只有显式开才写出
            d.pop("bottom_bar_reslope", None)
        if isinstance(d, dict) and self.bottom_open_edge:
            d.pop("bottom_open_edge", None)
        if isinstance(d, dict) and self.vline_override_robust_slope:
            d.pop("vline_override_robust_slope", None)
        if isinstance(d, dict) and not self.column_grid_pages:
            d.pop("column_grid_pages", None)
            d.pop("grid_col_pitch", None)
        if isinstance(d, dict) and not self.grid_outer_trim:
            d.pop("grid_outer_trim", None)
        if isinstance(d, dict) and not self.grid_free_fallback:
            d.pop("grid_free_fallback", None)
        if isinstance(d, dict) and not self.grid_outer_fix:
            d.pop("grid_outer_fix", None)
        if isinstance(d, dict) and not self.edge_strip:
            d.pop("edge_strip", None)
        if isinstance(d, dict) and self.grid_lattice_fallback:
            d.pop("grid_lattice_fallback", None)
        if isinstance(d, dict) and not self.grid_half_rules:
            d.pop("grid_half_rules", None)
        if isinstance(d, dict) and self.grid_text_fit:
            d.pop("grid_text_fit", None)
        if isinstance(d, dict) and not self.grid_pitch_auto:
            d.pop("grid_pitch_auto", None)
        if isinstance(d, dict) and not self.col_ink_recenter:
            d.pop("col_ink_recenter", None)      # 显式关（0）不进 dump
        elif isinstance(d, dict):    # 开着才写修订号：改 seg/ink_center 判据就升 INK_CENTER_REV，产物判过期
            from ..seg.ink_center import INK_CENTER_REV
            if self.col_ink_recenter == 0.07:
                d.pop("col_ink_recenter", None)  # 缺省值不进 dump（显式写 0.07 与缺省同产物）
            d["col_ink_recenter_rev"] = INK_CENTER_REV
        if isinstance(d, dict) and not self.fat_edge:
            d.pop("fat_edge", None)
        if isinstance(d, dict) and not self.pitch_rescue_drop:
            d.pop("pitch_rescue_drop", None)
        if isinstance(d, dict) and self.edge_text_wide:
            d.pop("edge_text_wide", None)       # 缺省开不进 dump（显式写 true 与缺省同产物）
        if isinstance(d, dict) and self.head_raise_scale == 1.0:
            d.pop("head_raise_scale", None)
        if isinstance(d, dict) and self.head_raise_notch:
            d.pop("head_raise_notch", None)
        if isinstance(d, dict) and self.top_weak_ratio == 0.3:
            d.pop("top_weak_ratio", None)
        if isinstance(d, dict) and self.top_weak_floor is None:
            d.pop("top_weak_floor", None)
        if isinstance(d, dict) and not self.bottom_weak_ratio:
            d.pop("bottom_weak_ratio", None)
        if isinstance(d, dict) and self.bottom_lock_reslope:
            d.pop("bottom_lock_reslope", None)
        if isinstance(d, dict) and self.top_edge_reslope:
            d.pop("top_edge_reslope", None)
        if isinstance(d, dict) and self.head_raise_clip:
            d.pop("head_raise_clip", None)
        if isinstance(d, dict) and not self.expected_cols_pages:
            d.pop("expected_cols_pages", None)
        if isinstance(d, dict) and not self.col_kind_pages:
            d.pop("col_kind_pages", None)
        if isinstance(d, dict) and not self.crop_fix:
            d.pop("crop_fix", None)
        if isinstance(d, dict) and not self.split_offset_flag:
            d.pop("split_offset_flag", None)
        if isinstance(d, dict) and self.edge_half_col:      # 2026-12-21 起缺省开：缺省不进 dump，只有显式关（false）才写出
            d.pop("edge_half_col", None)
        if isinstance(d, dict) and not self.edge_half_first:
            d.pop("edge_half_first", None)
        if isinstance(d, dict) and not self.vline_overrides:
            d.pop("vline_overrides", None)
        if isinstance(d, dict) and not self.hline_hints:
            d.pop("hline_hints", None)
        if isinstance(d, dict) and self.bend_w80_med is None:
            d.pop("bend_w80_med", None)
        return d


@register_step
class BorderDetectStep(Step):
    spec = StepSpec(
        id="border_detect", title="1b 版框界行", version="1.22", unit="page",   # 1.22：下边被图截断的页（界行竖线越过下框线通到图底）下框挪到图底 bottom_open_edge（缺省关，书层按需开；新唐书 12 p30 等 20 页下框认在字当中、每列丢末 2–3 字，CV2 2026-12-16）；1.21：版面开关缺省开（outer_bar、vline_track 含淡线兜底、inner_pull、head_raise_fit，2026-11-25 用户定）；1.20：上版框弱线护栏（seg/lines._weak_top_guard）：选中的线横向墨量不到带里最强横线的 0.3、上方 ≥0.021 页高处另有够强的横线，改取那条；横墨在带里峰最高的那档倾角上量（选中线倾角搜飞时不被它带偏，vol93 p18）（粗框条／双边框页上版框落到首行字顶，殿本全 99 册 16516 页只动 15 页：vol56 p43、vol63 p8、vol82 p217、vol93 p18、vol15 p151、vol38 p161 等，下游整页假抬头框、真抬头列判不出，或整列少切一格）；1.19：列宽重拟合第一遍拟不出时，墨投影减本页底色（20 分位）再扣墨、找空白，重拟一次（第一遍拟得出的页不变）：满页霉点／污渍的页字缝里也有墨，真线全被扣成负分、DP 无解（第 3 轮 vol43 p1 卷首页漏两条界行、只剩 8 列；pitch_rescue 2.1）；1.18：列宽重拟合换了线后，在新的一串直线上重拟合三段折线（`border.refit_bends`）；旧折线形状是在自由模式错的线网上拟的、护栏借形状把真线拗弯，殿本 r3 vol46 p78 左三条线下半段斜进字里；1.17：「横带按文字缝重定位」后的线，沿线压着细墨（界行）的行不许比直线少，少了不重定位（A20 11-03 报 vol84 p101/112、vol21 p68、vol40 p173：真界行直、单条线弯 20–30px 斜穿字；seg/polyline._hit_frac）；1.16：列宽均匀约束（doc/design/列宽均匀约束.md，Sheldon 11-03 定为强约束）：列距救援 7 路并成一路 `seg/columns.fit_columns`（候选：自由线、网格线、界行残段、淡界行细峰、字间空白中点、外推／补宽外框线，扣两侧墨后 DP 挑一串列宽全在带里的线）；带与 strict/loose/off 由册配置 `columns:` 定；出带的列打 flag `col_width_out_of_band`；1.15：列距救援三处放宽（殿本 r2 待审 S 类 4 页、90 格）：frame 路残段搜到外列宽进带为止（vol73 p110、vol94 p123 外框线挑在外列字心）；extend 路外推出图边截到图边（vol86 p151 折痕劈列、末列贴图边）；snap 路吸不动时按合格邻列列距推线再吸（vol44 p108 假线在字心、真界行断续）；1.14：列距救援加最后一路 pad：外列偏窄、外侧既没版框残段也没字（版框没印出来），外框线按中位列距外推（全唐文 07 p47、13 p141、11 p74、05 p160 首／末列被劈半）；前几路救得了的页结果不变；1.13：下版框次选峰在加宽的曲线上量（seg/lines.find_horizontal_border），不再取窗边截断峰；末行字身被当下框、整页丢末行的页（vol84 p89、vol85 p94 等 vol20–99 共 54 页）改对；1.12：三段折线加验收「折线沿线墨不许比直线多 0.08」，否则这条线退回直线（新图源界行淡，折点被字竖笔勾走、整页线中段平移进字里：vol70 p77、vol59 p58、vol24 p67、vol40 p34）；1.11：列距救援的网格路只护附近有界行残段的旧线（换图源 vol40 新 p1 卷首大印页，印泥里自由模式连挑三条字心线）；1.10：列距救援加第 4 路 snap：出带列两边的线吸到淡界行细峰／字间空白中点（vol24 p69、vol29 p28、vol37 p76、vol48 p121），网格线数比自由模式多也照收（vol45 p54）；1.9：列距救援加第 0 路「窄外列吸到外侧版框」，并不许任何一路把贴版框的旧外列甩出网（v0.5.17 首跑 vol40 p14、vol46 p118/p148：fuse 外推进版心条、整网平移一列丢真列）；1.8：fuse 的候选池加界行残段（竖墨线连续 ≥ 0.8 列宽，vol16 p8 全页小字雙行、界行只在天头那一截），外推外框线就近吸到残段上；1.7：列距救援第三条路 fuse（自由线＋网格线＋外推外框线拼一串等宽列，vol20 p113）；1.6：列距救援 pitch_rescue（缺省开，impl/keben/pitch_rescue）； 1.5：外框线也按横带证据回直线（border_geometry.snap_verticals_to_evidence）；1.4：抬头框字凸出判据（border_geometry._raised_text_top）；1.3：抬头块向邻列延伸（border_geometry._extend_head_raise）
        consumes=("raw_page",), produces=("borders", "line_index"), params=BorderDetectParams,
        code_deps=("open_guji_cv.impl.keben.border", "open_guji_cv.seg.polyline", "open_guji_cv.seg.frame_types", "open_guji_cv.seg.grid", "open_guji_cv.seg.lines",
                   "open_guji_cv.impl.keben.column_types", "open_guji_cv.impl.keben.split_signals", "open_guji_cv.detectors.special_page", "open_guji_cv.impl.keben.column_pair_merge",
                   "open_guji_cv.impl.keben.pitch_rescue", "open_guji_cv.seg.columns", "open_guji_cv.impl.keben.crop_fix"),
        # `leaf_layout` 决定要不要标版心（`margin`），改册配置必须让产物过期；
        # `column_grid` / `col_pitch` / `frame_height` / `vline_polyline` 决定竖线
        # 走哪条路、用哪组阈值，同理。
        # ⚠️ 2026-09-16 加 `frame_height` 时，**没有任何一本书写这个字段**（全 None），
        # 输出逐位不变，但指纹变了 → siku 504 页 + bxgb 55 页 Step1 连同下游一次性
        # 过期重跑。这是有意付的代价：漏声明的后果是「改了 yaml 产物还报新鲜」，
        # 那种静默错误比一次重跑贵得多（见「指纹不认册配置」那条教训）。
        book_deps=("leaf_layout", "expected_cols", "bottom_gap",
                   "top_band_frac", "bottom_band_frac", "column_grid", "col_pitch",
                   "frame_height", "vline_polyline", "outer_shift", "outer_gap",
                   "frame_layers", "columns"),
        # 纯函数：读原图算完直接返回，无实例级缓存、无数据库/模型一次性初始化，
        # `scripts/parallel_border_detect.py` 已验证页级并行与串行 sha256 逐位一致
        # （2026-09-17，见 doc/segmentation_v2_pipeline.md「Step 1 性能」）。
        parallel_safe=True,
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: BorderDetectParams = ctx.params_for(self)  # type: ignore[assignment]
        if not p.edge_strip:
            return self._run_page(ctx, page, None)
        gray = ctx.raw_page(page)
        stripped, cut_l, cut_r = strip_page_edge(gray, p.ink_threshold)
        if not (cut_l or cut_r):
            return self._run_page(ctx, page, None)
        # 抹了书口条的一版与原样一版都跑，挑出带列少的；一样多时挑穿字分低的（都在原图上量）。书口紧贴版框的页
        # 抹的时候会连版框线一起抹掉（脉经 02 p24），所以不能抹了就用。
        a = self._run_page(ctx, page, None)
        b = self._run_page(ctx, page, stripped)

        def _key(out):
            n_bad = sum(1 for ln in out["line_index"].lines if any(f.startswith(COL_WIDTH_FLAG) for f in ln.flags))
            return n_bad, round(gutter_ink_score(out["borders"].to_result(), gray, p.ink_threshold), 2)
        if _key(b) < _key(a):
            for ln in b["line_index"].lines:
                ln.flags.append(f"edge_strip：探竖线前抹掉页边书口条（左 {cut_l}px、右 {cut_r}px）")
            return b
        return a

    def _run_page(self, ctx: RunContext, page: int, gray_det) -> dict[str, BaseModel]:
        """`gray_det`：给 `detect_borders` 用的图（`edge_strip` 抹过书口条的那张）；None＝原图。"""
        p: BorderDetectParams = ctx.params_for(self)  # type: ignore[assignment]
        cols = p.expected_cols_pages.get(page) or p.expected_cols or ctx.book.expected_cols
        gray = ctx.raw_page(page)
        if gray_det is None:
            gray_det = gray
        H, W = gray.shape[:2]
        grid = ctx.book.column_grid
        col_pitch = ctx.book.col_pitch
        grid_page = bool(p.column_grid_pages) and page in set(_expand_pages(p.column_grid_pages))
        if grid_page:
            grid = True
            col_pitch = p.grid_col_pitch if p.grid_col_pitch is not None else col_pitch
        # 缺省关时不传这个参数（border_geometry 的缺省就是关），与加字段前的调用一模一样
        lattice_kw = {"grid_lattice_fallback": True} if (grid_page and p.grid_lattice_fallback) else {}
        if grid and p.grid_half_rules:     # 缺省关不传
            lattice_kw["grid_half_rules"] = True
        if grid and p.grid_text_fit:       # 缺省关不传
            lattice_kw["grid_text_fit"] = True
        if grid and p.grid_pitch_auto:     # 缺省关不传
            lattice_kw["grid_pitch_auto"] = True
        if p.fat_edge:               # 缺省关不传
            lattice_kw["fat_edge"] = True
        # 弯页门槛：给了才传（缺省＝代码常数，与加字段前的调用一模一样）
        bend_kw = {"bend_w80_med": p.bend_w80_med} if p.bend_w80_med is not None else {}
        if p.outer_bar:            # 缺省关不传
            bend_kw["outer_bar"] = True
        if p.vline_track:          # 缺省关不传
            bend_kw["vline_track"] = True
        if p.snap_revert_straight:  # 缺省关不传
            bend_kw["snap_revert_straight"] = True
        # 页级人给版框位置：本页写了才传
        hint = p.hline_hints.get(page) or {}
        bad = set(hint) - {"top", "bottom"}
        if bad:
            raise ValueError(f"border_detect.hline_hints.{page} 只认 top／bottom，多了 {sorted(bad)}")
        # 套书规则：左右外框在纸边侧，按页码奇偶定（册配置 side_frame）；没声明不传，与加字段前一模一样
        _side = (ctx.book.side_frame or {}).get("even" if page % 2 == 0 else "odd")
        side_kw = {"outer_side": _side} if _side in ("left", "right") else {}
        hint_kw = {f"{k}_hint": float(v) for k, v in hint.items() if v is not None}
        # `bottom_gap` 给了才启用下版框跨页先验救援；没给就是加这套机制之前的
        # 行为（缺省参数逐位不变）。标定方法见 BookSpec.bottom_gap 的注释。
        def _detect(n_cols: int, grid: bool = grid, col_pitch=col_pitch):
            return detect_borders(gray_det, expected_cols=n_cols, ink_threshold=p.ink_threshold,
                                  book_bottom_gap=ctx.book.bottom_gap,
                                  top_band_frac=ctx.book.top_band_frac,
                                  bottom_band_frac=ctx.book.bottom_band_frac,
                                  column_grid=grid,
                                  col_pitch=col_pitch,
                                  frame_height=ctx.book.frame_height,
                                  outer_shift=ctx.book.outer_shift,
                                  book_outer_gap=ctx.book.outer_gap,
                                  frame_layers=(ctx.book.frame_declared or ctx.book.frame_layers),
                                  **side_kw,
                                  vline_polyline=ctx.book.vline_polyline,
                                  head_raise_scale=p.head_raise_scale,
                                  top_weak_ratio=p.top_weak_ratio, top_weak_floor=p.top_weak_floor,
                                  **({"bottom_weak_ratio": p.bottom_weak_ratio} if p.bottom_weak_ratio else {}),
                                  **({"bottom_lock_reslope": True} if p.bottom_lock_reslope else {}),
                                  **({"top_edge_reslope": True} if p.top_edge_reslope else {}),
                                  **({"inner_pull": True} if p.inner_pull else {}),
                                  **({"head_raise_notch": True} if p.head_raise_notch else {}),
                                  **({"head_raise_fit": True} if p.head_raise_fit else {}),
                                  **({"bottom_open_edge": True} if p.bottom_open_edge else {}),
                                  **({"bottom_bar_reslope": True} if p.bottom_bar_reslope and page not in _cover_pages(ctx) else {}),
                                  **({"outer_scale": True} if p.outer_scale else {}),
                                  **({"top_snap_bar": True} if p.top_snap_bar else {}),
                                  **({"head_raise_pretrack": True} if p.head_raise_pretrack and p.vline_track else {}),
                                  **hint_kw, **lattice_kw, **bend_kw)

        res = _detect(cols)
        if grid_page:
            pad_outer_columns(res)
        if grid and p.grid_outer_trim and not p.grid_outer_fix:
            trim_outer_columns(res, gray, p.grid_outer_trim, n_cols=cols, ink_threshold=p.ink_threshold,
                               col_pitch=col_pitch, frame_height=ctx.book.frame_height)
        rescued = None
        col_spec = ColumnSpec.from_dict(ctx.book.columns)

        def _rescue(r, force: bool = False):
            # 网格模式必须带列距先验（见 border_geometry.detect_borders）；书上没写就取本页自由模式的中位列距
            # force（grid_outer_fix）：按版式列数拟、不查旧线护栏（见 pitch_rescue.rescue）
            kw = {"n_lines": cols + 1, "keep_guard": False} if force and cols else {}
            if p.pitch_rescue_drop:
                kw["drop_max"] = p.pitch_rescue_drop
            r0 = r
            r, how = pitch_rescue(r0, gray, lambda pitch: _detect(cols, True, col_pitch or pitch),
                                  leaf_layout=ctx.book.leaf_layout, ink_threshold=p.ink_threshold,
                                  spec=col_spec, **kw)
            if how is None and p.edge_text_wide:
                # edge_text_wide 只在旧判据救不了的页上再试一遍（宽 edge 窗并两列正文）；旧判据已救好的页不动，开关只能让页变好
                # （汉书 23:4 缺省开时被它换成更差的解，2026-12-22）
                r, how = pitch_rescue(r0, gray, lambda pitch: _detect(cols, True, col_pitch or pitch),
                                      leaf_layout=ctx.book.leaf_layout, ink_threshold=p.ink_threshold,
                                      spec=col_spec, edge_text_wide=True, **kw)
            if how:
                # 换了线就在新的一串直线上重拟合折线（旧形状是在错的线网上拟的，vol46 p78）
                r = refit_bends(r, gray, ink_threshold=p.ink_threshold,
                                vline_polyline=ctx.book.vline_polyline, **bend_kw,
                                **(side_kw if p.outer_bar else {}))
            return r, how

        if p.pitch_rescue and not grid:
            res, rescued = _rescue(res)
        free_switched = None
        if grid and not grid_page and p.grid_free_fallback:
            s_grid = gutter_ink_score(res, gray, p.ink_threshold)
            if s_grid > p.grid_free_fallback:
                alt = _detect(cols, False)
                how = None
                if p.pitch_rescue:
                    alt, how = _rescue(alt)
                s_free = gutter_ink_score(alt, gray, p.ink_threshold)
                if len(alt.verticals) == len(res.verticals) and s_free < GRID_FREE_RATIO * s_grid:
                    res, rescued = alt, how
                    free_switched = f"穿字分 {s_grid:.2f}→{s_free:.2f}"
        outer_fixed = None
        if grid and not grid_page and p.grid_outer_fix:
            import copy

            def _outer(r):
                ns = fix_outer_sliver(r, gray, n_cols=cols, ink_threshold=p.ink_threshold)
                nt = (trim_outer_columns(r, gray, p.grid_outer_trim, n_cols=cols, ink_threshold=p.ink_threshold,
                                         col_pitch=col_pitch, frame_height=ctx.book.frame_height, gap_only=True)
                      if p.grid_outer_trim else 0)
                return ns, nt

            def _n_bad(r):
                # 与下面列宽检查同一口径：x 取版框中高处
                ty = float(r.top.y_at(0.0)) if r.top is not None else 0.0
                by = float(r.bottom.y_at(0.0)) if r.bottom is not None else float(H - 1)
                xs_ = [float(v.x_at((ty + by) / 2.0)) for v in r.verticals]
                skip = {c.col for c in classify_columns(xs_, leaf_layout=ctx.book.leaf_layout) if c.kind != "body"}
                chk_ = check_columns(xs_, col_spec, skip=skip)
                return len(chk_.bad) if chk_.judged else 0

            # A：只重定外框线。B：先按版式列数强拟列宽均匀（列宽均匀是强约束；网格模式原先不跑），再重定外框线。
            # 拟合的外列带宽到 1.3 倍，书口条会被圈回来、内线跟着挪（02 p24），所以 A 已经全在带里就用 A；
            # 否则 B 出带的列更少才用 B。
            a = copy.deepcopy(res)
            n_sliver, n_trim = _outer(a)
            pick, how_b = a, None
            if p.pitch_rescue and _n_bad(a):
                b, how_b = _rescue(copy.deepcopy(res), force=True)
                if how_b:
                    ns_b, nt_b = _outer(b)
                    if _n_bad(b) < _n_bad(a):
                        pick, n_sliver, n_trim, rescued = b, ns_b, nt_b, how_b
            res = pick
            if n_sliver or n_trim:
                outer_fixed = f"去窄条补对侧版框 {n_sliver} 处、收外框线 {n_trim} 条"
        crop_fixed: dict = {}
        if p.crop_fix and page not in p.vline_overrides:
            from ..impl.keben.crop_fix import fix_cropped
            crop_fixed = fix_cropped(res, gray, n_cols=cols, ink_threshold=p.ink_threshold,
                                     outer_side=_side if _side in ("left", "right") else None)
        edge_half: dict = {}
        if p.edge_half_col and not crop_fixed and page not in p.vline_overrides:
            from ..impl.keben.crop_fix import fix_edge_half
            edge_half = fix_edge_half(res, gray, n_cols=cols, ink_threshold=p.ink_threshold)
        edge_first: dict = {}
        if p.edge_half_first and not crop_fixed and not edge_half and page not in p.vline_overrides:
            from ..impl.keben.crop_fix import fix_edge_half_first
            edge_first = fix_edge_half_first(res, gray, n_cols=cols, ink_threshold=p.ink_threshold)
        recentered: dict = {}
        _nonbody = set()
        for _k, _v in (ctx.book.page_kinds or {}).items():
            if _k != "body" and isinstance(_v, (list, tuple)):
                try:
                    _nonbody |= set(_expand_pages(list(_v)))
                except Exception:
                    pass
        if p.col_ink_recenter and grid and page not in p.vline_overrides and page not in _nonbody:
            from ..seg.ink_center import recenter_lines
            _xs0 = [float(v.x_at((float(res.top.y_at(0.0)) + float(res.bottom.y_at(0.0))) / 2.0)) for v in res.verticals]
            _body = [c.col for c in classify_columns(_xs0, leaf_layout=ctx.book.leaf_layout) if c.kind == "body"]
            recentered = recenter_lines(res, gray, p.ink_threshold, _body, p.col_ink_recenter)
        if (p.bend_outlier_px and not recentered and res.vline_segments == 3 and page not in p.vline_overrides
                and page not in _nonbody
                and res.top is not None and res.bottom is not None and res.verticals_straight):
            import numpy as np
            from ..seg.polyline import fix_bend_outliers      # 同页离群折线退回同页中位位移（见 bend_outlier_px）
            res.verticals, _n_out = fix_bend_outliers(res.verticals, list(res.verticals_straight), res.top,
                                                      res.bottom, (gray < max(p.ink_threshold, 140)).astype(np.uint8),
                                                      float(p.bend_outlier_px), list(res.vline_filled) if res.vline_filled else None)
        if page in p.vline_overrides:
            _apply_vline_override(res, p.vline_overrides[page], **({"chord_slope": True} if p.vline_track else {}),
                                  **({"robust_slope": True} if p.vline_override_robust_slope else {}))
        # 人裁逐列抬头（`lookup.resolved_head_raise`）：补 Step1 漏认的抬头框／去掉认错的。本页没有裁决时不动
        from ..feedback.lookup import resolved_head_raise
        hr_verdicts = {c: n for (pg, c), n in resolved_head_raise(ctx.book.id).items() if pg == page}
        hr_done = apply_head_raise_verdicts(res, hr_verdicts, ctx.book.chars_per_line or 21,
                                            p.head_raise_scale) if hr_verdicts else {}
        clipped_hr = []
        if p.head_raise_clip and res.head_raise:
            # 抬头框内框落在页图顶之外（inner_y<0）不可能：多半是人裁抬头（按旧上框裁的）在 hline_hints.top 挪对上框后推出页外
            clipped_hr = [h.col for h in res.head_raise if h.inner_y < 0]
            res.head_raise = [h for h in res.head_raise if h.inner_y >= 0]
        borders = Borders.from_result(res, cols)

        # 列类型：`borders.verticals` 已是右上原点空间、x 升序（右→左），与
        # `line_index` 同一坐标空间，不需要翻转。y 取版框上下沿（列位是整列的，
        # 不逐列量墨——那是 Step2/3 的事）。
        top_y = float(res.top.y_at(0.0)) if res.top is not None else 0.0
        bot_y = float(res.bottom.y_at(0.0)) if res.bottom is not None else float(H - 1)
        # x 在版框**中高**处取，不取 `x_at_top`（y=0 处）：界行有斜率时 y=0 离版框
        # 顶还有三百多行，整排列框会偏几十 px（vol02 p149 偏 40px，叠图上绿框离开
        # 界行、像是界行错了）。列宽/列类型也该按版框里的 x 算。
        y_mid = (top_y + bot_y) / 2.0
        xs = [float(v.x_at(y_mid)) for v in res.verticals]      # VLine（记录 VLineRec 没有 x_at）
        filled = list(res.vline_filled) or [False] * len(xs)
        # 列宽检查（strict／loose 都做，同交接闸口径）：出带的列打 flag，交接闸据此标页
        col_chk = (check_columns(xs, col_spec, skip={c.col for c in classify_columns(xs, leaf_layout=ctx.book.leaf_layout)
                                                     if c.kind != "body"} | ({crop_fixed["banxin"]} if crop_fixed.get("banxin") else set())
                                                     | ({edge_first["banxin"]} if edge_first.get("banxin") else set()))
                   if col_spec.uniform != "off" else None)
        page_flags = []
        try:
            from ..impl.keben.column_types import strip_beside_banxin
            _sb = strip_beside_banxin(gray, xs, top_y, bot_y, p.ink_threshold)
            if _sb:
                page_flags.append(_sb)
        except Exception:      # 旗是附加信息，算不出不影响版面
            pass
        try:       # 疑似拆页中缝切偏（CV0 split_signals，12-22）：只出旗、不停页、不改线；真切偏由拆页后 check_splits 挡
            from ..impl.keben.split_signals import split_offset_flag
            _so = split_offset_flag(xs, float(gray.shape[1])) if p.split_offset_flag else None
            _so_skip = set()          # 册配置点名的非正文页（表／职名／封面…）不出；`layout_off` 是版面失灵页（多半正是切偏的页），照出（三国志 13 册 7 页，12-23）
            for _k, _v in (ctx.book.page_kinds or {}).items():
                if _k not in ("body", "layout_off") and isinstance(_v, (list, tuple)):
                    try:
                        _so_skip |= set(_expand_pages(list(_v)))
                    except Exception:
                        pass
            if _so and page not in _so_skip:
                from ..detectors.special_page import page_features, classify_special
                # 表格页（版框内长横线≥3）不出：它的列网本就不规则；xs 与 gray 同为左原点
                if classify_special(page_features(gray, top_y, bot_y, list(xs))) != "table":
                    page_flags.append(_so)
        except Exception:
            pass
        lines = []
        _ws = sorted(xs[i + 1] - xs[i] for i in range(len(xs) - 1))
        _w_med = _ws[len(_ws) // 2] if _ws else 0.0
        for c in classify_columns(xs, leaf_layout=ctx.book.leaf_layout):
            flags = [c.reason] if c.reason else []
            if c.kind in ("body", "edge") and _w_med > 0 and c.width > 1.8 * _w_med and len(xs) > 3:
                # 只加旗不改列型（2026-12-22 CV2 监控）：body 列窗宽 >1.8 倍中位＝多半漏界行并窗（补线没成功时不再被 edge 旗标出）
                flags.append(f"col_wide_unsplit：列窗宽 {c.width:.0f}px 是本页中位 {_w_med:.0f}px 的 {c.width / _w_med:.1f} 倍，疑漏界行并窗")
            if c.col == 1:
                flags.extend(page_flags)     # 页级旗挂在第 1 列位上（不改线、不改列型）
            # 列位 col（1 起）夹在 xs[col-1] 与 xs[col] 之间；任一侧是插值线就标出来
            if filled[c.col - 1] or filled[c.col]:
                flags.append("rule_interpolated")
            if c.col in hr_done:
                flags.append(f"head_raise_verdict：人裁抬头 {hr_done[c.col]} 格，Step1 的抬头框已按裁决"
                             + ("补上" if hr_done[c.col] else "去掉"))
            if c.col in clipped_hr:
                flags.append("head_raise_clipped：抬头框内框落在页图顶之外，已丢弃（head_raise_clip；多半是旧上框下的人裁抬头与 hline_hints.top 对不上）")
            if outer_fixed:
                flags.append(f"grid_outer_fix：外框线已重定（{outer_fixed}）")
            if recentered:
                flags.append(f"col_ink_recenter：界行抓到字笔画、列窗偏离字列（页分 {recentered['offset_before']}），已按字墨重定 {recentered['n_moved']} 条界行")
            if free_switched:
                flags.append(f"grid_free_fallback：网格模式补出的竖线穿字，改用自由模式的线（{free_switched}）")
            if rescued:
                flags.append(f"pitch_rescued：页上有列宽出带（假竖线、外列落在网外或被劈半），已按列宽均匀重拟合（{rescued}）")
            if col_chk is not None and col_chk.judged and c.col in col_chk.bad:
                flags.append(f"{COL_WIDTH_FLAG}：列宽 {col_chk.ratios[c.col - 1]:.2f} 倍列距，出了带")
            lines.append(LineRec(col=c.col, kind=c.kind, x0=c.x0, x1=c.x1, y0=top_y, y1=bot_y,
                                 width=c.width, flags=flags))
        if crop_fixed:
            bx = crop_fixed.get("banxin")
            for ln in lines:
                if ln.col == bx:
                    ln.kind = "banxin"
                    ln.flags.append("crop_fix：版心并进外列，已在版框线处劈出（kind=banxin）")
                elif "edge" in crop_fixed and ln.col == (len(lines) if crop_fixed["edge"] == "left" else 1):
                    ln.flags.append("crop_edge：这一列被页图裁掉大半，外线用页图边补（宽不满一列）")
                elif "merged" in crop_fixed and ln.col == crop_fixed["merged"]:
                    ln.flags.append("crop_fix：假竖线劈列，已并回一列")
        pinned_kind = p.col_kind_pages.get(page) or {}
        if pinned_kind:
            bad = {k: v for k, v in pinned_kind.items() if v not in ("banxin", "body")}
            if bad:
                raise ValueError(f"col_kind_pages[{page}] 只认 banxin／body：{bad}")
            for ln in lines:
                if ln.col in pinned_kind:
                    ln.kind = pinned_kind[ln.col]
                    ln.flags.append("col_kind_pinned：人核列类型钉（col_kind_pages），本列按版心不切" if ln.kind == "banxin"
                                    else "col_kind_pinned：人核列类型钉（col_kind_pages），本列强指为正文列")
        if edge_first and lines:
            for ln in lines:
                if ln.col == edge_first["banxin"]:
                    ln.kind = "banxin"
                    ln.flags.append("edge_half_first：版心侧末列，按版心不切")
            lines[0].flags.append(f"edge_half_first：首列被页图右缘裁成半列（原首线离页图边 {edge_first['edge_half_first']}px），已在页图边补线")
        if edge_half and lines:
            lines[-1].flags.append(f"edge_half_col：末列被页图裁成半列，末线（原离页图边 {edge_half['edge_half']}px）已挪到页图边")
        n_body = sum(1 for ln in lines if ln.kind == "body")
        return {
            "borders": borders,
            "line_index": LineIndex(page=page, width=W, height=H, em=None,
                                    pitch=None, n_body=n_body, lines=lines),
        }
