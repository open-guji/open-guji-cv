"""Step1 → Step2 交接闸：把「页型是正文类、且探对了列数」的页推给 Step2；
界行弯度/版框墨/抬头框只标记不拦（现在都还没有已验证的"超了就该整页
作废"的判准）。

判据来自 overview `项目进展/图片初步数字化/进度/交接闸/README.md` 那张
八道闸判据表（"闸1 边框 | 页/列 | 列数、界行 w80、版框墨、抬头框距离"），
但表上说的"判据已存在"没有逐条验证过——核实后结论分两半：

- **列数比对是文档失实**：现行 P0 流水线（`steps/border_detect.py` →
  `core/engine.py`）里根本没有拿探出的 `verticals` 数量跟 `expected_cols`
  比较的代码；唯一有这段逻辑的是一套已经跟当前流水线脱钩的旧模块
  （`open_guji_cv/detectors/borders.py`，走独立的旧 `pipeline.py`，
  4 月后再没改过），不能当"已有判据"复用，这里是从零写的。
- **界行 w80 / 版框墨 / 抬头框距离，计算逻辑确实都在**，只是嵌在探测
  算法内部当筛选/分支用，不是独立的质检判据：
  - `bend_w80_med/max` 是直线拟合下的 w80，`BEND_W80_MED/MAX`
    （`utils/border_geometry.py`）本来是"要不要转三段折线"的决策阈值，
    但单条线的 w80 本身就是"这条线拟合得好不好"的信号——按模块注释里
    vol01/11 那个案例（页级中位 9.5、单条线跑到 64，只看中位会漏），
    复用同一个 `BEND_W80_MAX` 判"单条线是否跑飞"是同一个量、不是另造。
  - 版框墨：`detect_outer_borders()` 探不到就返回 `None`（docstring
    明确写"没印上的页标 None 不报数"），这里直接读现成的
    `top_outer_offset`/`bottom_outer_offset` 是否为 None，不重新算墨占比。
  - 抬头框距离 `HR_DIST_MIN/MAX=90/210`：探测阶段（`detect_head_raise`）
    已经用它筛过候选，`head_raise` 里留下来的天然都在区间内——闸1不需要
    重复判这条，只报"这一页有几个抬头"供人复核数量是否合理（比如
    忽然从 0 跳到很多，可能是别的页面特征误判成台阶）。
"""

from __future__ import annotations

from pydantic import BaseModel, model_serializer, model_validator

from ..clustering.page_type import classify_page_type
from ..core.book import _expand_pages
from ..core.spec import GateLevel, GateSpec, StepSpec
from ..core.step import RunContext, Step, attach_gate, register_step
from ..products.kinds.border_detect_gate import BorderDetectGateManifest
from ..products.kinds.borders import Borders
from ..seg.columns import COL_WIDTH_FLAG
from ..seg.polyline import BEND_W80_MAX
from ..impl.keben.column_pair_merge import (PAIR_MERGED_FLAG, PAIR_MERGED_INCONSISTENT_FLAG,
                                       has_pair_merged)


#: 12-23 开关清理：原 `grid_line_cover`（完整栏格判据里每条界行从上版框到下版框的墨覆盖比下限）收成常量；
#: 原 `grid_overrides_skip`（页型判 skip 但探出完整栏格就按正文走）、`no_frame_skip`（无字无栏格页按封面跳过）、
#: `bend_w80_max_gate`（＝`BEND_W80_MAX`）固定为开／该值。全库无人改过，退役键见 `core/retired_params.py`。
GRID_LINE_COVER = 0.5
PAGE_TALL_RATIO = 1.06   # 页图高 ≥ 册中位的 1.06 倍（且未到 page_survey 的 odd 1.3×）只标 page_size_tall
LONG_RULE_FRAC_STRICT, LONG_RULE_MIN_STRICT = 0.2, 6     # 短页判 label 的救回（CV1 12-23）：原图上长竖线（竖向连续墨 ≥ 版框高×0.2）≥6 条，
LONG_RULE_FRAC_LOOSE, LONG_RULE_MIN_LOOSE = 0.1, 10      # 或 ≥0.1 倍的 ≥10 条（界行淡而断的书）。书签／书衣／职名页是一条竖长带，数不到这么多条


class BorderDetectGateParams(BaseModel):
    page_survey_block: bool = False
    """任务卡 #54 第22条：`page_survey`（Step0）判定尺寸异常且不在白名单的页要不要拦。
    缺省 False——先观察、只记 flag，不拦；书级 `params: {border_detect_gate:
    {page_survey_block: true}}` 才打开真拦截。开关放这道闸，不放 `page_survey`
    自己的 params：产不产异常数据是 Step0 的事，拦不拦是 Step1 出口闸的事，
    两件事分开才能做到"缺省只记待办不拦"。"""
    expected_cols_pages: dict[int, int] = {}
    """按页列数（2026-11-12，殿本 vol01 p100：图上 10 列、版框只探出 9 列，参校本质检）：`{页: 本页列数}`，覆盖册级 `expected_cols`。
    职名页、个别页列数与册级不同时用；一般同 `vline_overrides` 配用（给出本页全部竖线）。border_detect、border_detect_gate、
    column_gate 三处都要写同一张表。缺省空，空时不进参数 dump，产物与加字段前逐字节相同。"""
    body_pages: list[int | str] = []
    """册配置点名的正文页：不论 `classify_page_type` 判成什么，一律按正文（body／standard）走，
    manifest 记 flag `page_type_forced`。用在页型规则误判的页，例如殿本 vol06 p88：卷末叶只有
    一列小注、其余空栏，被判成 cover 整页跳过，丢了 7 字（2026-10-19）。写法同
    `column_gate.period_prior_pages`：`params: {border_detect_gate: {body_pages: [88]}}`。
    缺省空，空时不进参数 dump，产物与加字段前逐字节相同。"""

    table_pages: list[int | str] = []
    """册配置点名的表格页（史記年表等，2026-11-02 Sheldon 定暂搁置）：不论页型规则判成什么，一律记页型 `table`、
    整页跳过（reject `page_type_skip`），于是不切分、不出待审、不进统计。点名优先于 `body_pages` 与
    `grid_overrides_skip`（年表网格常被当成完整栏格）。写法同 `body_pages`：
    `params: {border_detect_gate: {table_pages: ["8-163"]}}`。缺省空，空时不进参数 dump，产物与加字段前逐字节相同。
    年表以后怎么切、怎么对位见 ai-team `domain/CV/新书登记/史记文渊阁/年表方案.md`。"""

    table_grid: bool = False
    """表格页出格窗口（CV1 2026-12-22；doc/formats/table_grid.md，CV0 12-22 定稿）：开着时，`table_pages`（册配置 `page_kinds.table`）
    点名的页除照旧记页型 `table`、整页跳过外，另在 manifest 里带 `table_grid`（线检出的竖线、带、横线、格四边形，右上原点），
    供第二期的格内切字用。线检失败（无版框、异常）时这页照旧整页跳过，并记页旗 `table_grid_failed` 进待审。
    缺省关，关时不进参数 dump、manifest 不出 `table_grid` 键，产物与加字段前逐字节相同。只认 `page_kinds`，不自动认表页。
    半文半表页（`page_kinds.table_cols`）也出：只在点名的那几列范围里找表，页型仍是 body、正文列照旧切，见 `table_cols`。"""

    table_cols: dict[int, list[int | str]] = {}
    """半文半表页里哪几列是表（右起第几列，从 1）。不在这里写：册配置写 `page_kinds: {table_cols: …}`，由 `core.pipeline.FIELD_COPIES`
    从 `column_gate.table_cols` 带过来。只有 `table_grid` 开着才用得上，关着时清空、不进参数 dump、不进按页指纹。"""

    table_grid_cross_band_pages: list[int | str] = []
    """列式表页（新唐书历志等：竖线列＋稀疏分段线、密排字列里穿字假线多）点名开线检的「跨带对齐降级」（CV1 12-22，CV0 定：页型仍是 `table`，
    不新增页型；`impl/table/grid.export(cross_band=True)`，判据见 doc/formats/table_grid.md）。只在 `table_grid` 开着、且该页被 `table_pages` 点名时有效。
    由书线看图点名页，不做自动识别（B1 上史記年表／汉书侯表 16/120 页会被成片误降）。写法同 `table_pages`。缺省空，空时不进参数 dump。"""

    cover_pages: list[int | str] = []
    """册配置点名的书衣／封面页（SJ 建议，2026-11-04）：不论页型规则判成什么，一律记页型 `cover`、整页跳过
    （reject `page_type_skip`），manifest 记 flag `page_type_cover`；网站按页型 `cover` 出占位（同自动判出的封面）。
    点名优先于 `body_pages` 与 `grid_overrides_skip`；与 `table_pages` 同页时表格优先（册配置层 `page_kinds` 不许同页写两类）。
    写法同 `body_pages`：`params: {border_detect_gate: {cover_pages: [1]}}`，册配置里用 `page_kinds: {cover: [1]}`。
    缺省空，空时不进参数 dump，产物与加字段前逐字节相同。"""

    juanti_pages: list[int | str] = []
    """册配置点名的卷题页（GM2 2026-12-24，GUJI-872，用户 12-24 定「出字、标页面类型」）：版框、界行齐全但只有 1–2 列有字
    （卷题「魏志卷三」、考證题、考證尾行），其余是空栏。原先判 cover／blank 整页跳过、一字不出。点名后一律按正文（body／standard）走，
    manifest 记 flag `page_kind_juanti`；列窗同正文。自动识别见 `detectors/special_page.classify_juanti`、
    manager `guji start pagekinds-detect`。册配置写 `page_kinds: {juanti: [62, 166]}`。缺省空，空时不进参数 dump。"""

    guanxian_pages: list[int | str] = []
    """册配置点名的官衔页（GM2 2026-12-24，GUJI-872）：「欽定四庫全書」书名框＋校官衔名短列，无版框，多为书名叶与衔名叶拼成的
    双叶拼页（三史每册约 1–3 页、每页约 40–60 字）。原先判 cover 整页跳过。点名后一律按正文走、manifest 记 flag `page_kind_guanxian`；
    **列窗不能靠版框**：用 `detectors/special_page.guanxian_columns` 按墨带给的列窗（写进 `border_detect.vline_overrides`／
    `expected_cols_pages`）。册配置写 `page_kinds: {guanxian: [1]}`。缺省空，空时不进参数 dump。"""

    grid_width_tol: float = 0.15

    @model_validator(mode="after")
    def _table_cols_only_with_grid(self):
        if self.table_cols and not self.table_grid:
            self.table_cols = {}
        return self

    @model_serializer(mode="wrap")
    def _drop_off_pagetype(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not self.expected_cols_pages:
            d.pop("expected_cols_pages", None)
        if isinstance(d, dict) and not self.body_pages:
            d.pop("body_pages", None)
        if isinstance(d, dict) and not self.table_pages:
            d.pop("table_pages", None)
        if isinstance(d, dict) and not self.cover_pages:
            d.pop("cover_pages", None)
        if isinstance(d, dict) and not self.juanti_pages:
            d.pop("juanti_pages", None)
        if isinstance(d, dict) and not self.guanxian_pages:
            d.pop("guanxian_pages", None)
        if isinstance(d, dict) and not self.table_grid_cross_band_pages:
            d.pop("table_grid_cross_band_pages", None)
        if isinstance(d, dict) and not self.table_grid:
            d.pop("table_grid", None)
        if isinstance(d, dict) and not self.table_cols:
            d.pop("table_cols", None)
        return d



def _special_kind(p, page: int) -> str | None:
    """本页被点名的特殊页型（卷题页 juanti／官衔页 guanxian），没点名返回 None。"""
    for kind in ("juanti", "guanxian"):
        pages = getattr(p, f"{kind}_pages")
        if pages and page in set(_expand_pages(pages)):
            return kind
    return None


def _table_x_ranges(b: Borders, cols: list[int], width: int) -> list[tuple[float, float]]:
    """半文半表页点名的列 → 表格所在的几段 x 范围（左上原点，左→右）；相连的列并成一段。没有一列落在探出的列里返回空。"""
    xs = [width - 1 - v.x_at_top for v in b.verticals]          # 右→左，第 k 列夹在第 k-1、k 条竖线之间
    out: list[tuple[float, float]] = []
    prev = None
    for c in sorted(set(cols)):
        if not 1 <= c < len(xs):
            continue
        out = [*out[:-1], (xs[c], out[-1][1])] if prev == c - 1 else [*out, (xs[c], xs[c - 1])]
        prev = c
    return out[::-1]


def _table_grid_of(raw, flags: list[str], cross_band: bool = False, x_ranges=None) -> dict | None:
    """表格页线检（`impl/table/grid`）。失败（无版框、异常）返回 None 并往 flags 记 `table_grid_failed`——
    这页照旧整页跳过（半文半表页是表格那几列照旧拒收），但不许静默：旗进待审清单（CV0 合审 A3）。`declared=True`：表册页上没有 table 带时整条带出 band。"""
    import numpy as np
    from ..impl.table.grid import export
    g = np.asarray(raw)
    g = g if g.ndim == 2 else g.mean(axis=2)
    try:
        tg = export(g.astype(np.uint8), declared=True, cross_band=cross_band, **({"x_ranges": x_ranges} if x_ranges else {}))
    except Exception as ex:  # noqa: BLE001 —— 线检异常不能拖垮整页，记旗即可
        flags.append(f"table_grid_failed：线检异常 {type(ex).__name__}，这页照旧整页跳过")
        return None
    if tg.get("error"):
        flags.append(f"table_grid_failed：{tg['error']}，这页照旧整页跳过")
        return None
    return tg


def _full_grid(b: Borders, raw, width_tol: float, line_cover: float) -> bool:
    """完整等宽的栏格：每列宽（相邻竖线顶端 x 之差）都在中位 ±width_tol 内；没有插值补的竖线；
    每条界行（两边外框除外）在原图上、上下版框之间至少 line_cover 的行有墨（线宽按 ±3px 找；x 从右边量）。
    刻本界行常有断续、磨淡处，实测正文页界行覆盖 0.6–1.0，所以门槛放在一半。"""
    import numpy as np
    xs = sorted(v.x_at_top for v in b.verticals)
    w = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    if not w or any(b.vline_filled):
        return False
    m = sorted(w)[len(w) // 2]
    if m <= 0 or any(abs(x / m - 1) > width_tol for x in w):
        return False
    g = np.asarray(raw)
    g = g if g.ndim == 2 else g.mean(axis=2)
    h, wd = g.shape[:2]
    for v in b.verticals[1:-1]:                 # 两边的外框已由版框检测认过，只查界行
        line = v.to_vline()
        x_mid = line.x_at(h / 2)
        y0 = int(b.top.to_hline().y_at(x_mid)) + 5
        y1 = int(b.bottom.to_hline().y_at(x_mid)) - 5
        ys = range(max(0, y0), min(h, y1), 2)
        if not ys:
            return False
        hit = 0
        for y in ys:
            x = int(round(wd - 1 - line.x_at(y)))       # 新坐标系 x 从右边量
            seg = g[y, max(0, x - 3):min(wd, x + 4)]
            hit += bool(seg.size) and seg.min() < 128
        if hit < line_cover * len(ys):
            return False
    return True


def _rule_luma(ctx, page: int, raw):
    """长竖线判据读的图：册配了墨层 `ink` 的书，`raw_page` 给的是二值墨层（朱格、淡界行被抬成纸色或劈成虚线，数不到界行），
    另读原图亮度，与未配墨层的书同一口径（`_no_frame` 同理）；读不到就退回 raw。"""
    if getattr(ctx.book, "ink", None) is None:
        return raw
    from ..utils.image_io import imread
    luma = imread(str(ctx._page_path(page)), 0)
    return raw if luma is None else luma


def _long_rule_grid(b: Borders, raw) -> bool:
    """探出的竖线里，原图上真有长竖墨段的够多：不看「每条界行从头到尾都有墨」（`_full_grid` 的覆盖门槛对断续的淡界行太严，
    只有 2–3 列字的短页——卷末题署、人名页——被判 label 跳过，丢字；全上古文 001–024 约 32 页、全唐文 3 页）。
    数法：版框内逐像素列取最长连续墨段（横向 ±1 像素容差）；每条探出的竖线（版框中高处 x，±0.1 倍列宽内）
    只要附近有 ≥ 版框高×0.2 的墨段就算一条真界行，≥6 条；或 ≥0.1 倍的 ≥10 条（界行淡而断的书）。
    书签、书衣、职名页的竖线下没有这么多条竖长墨段；插值补的线、杂线在原图上没有墨段，不算数。"""
    import numpy as np
    g = np.asarray(raw)
    g = g if g.ndim == 2 else g.mean(axis=2)
    h, wd = g.shape[:2]
    if len(getattr(b, "verticals", None) or []) < 2 or getattr(b, "top", None) is None or getattr(b, "bottom", None) is None:
        return False
    x_mid = wd / 2
    y0 = int(b.top.to_hline().y_at(x_mid)) + 5
    y1 = int(b.bottom.to_hline().y_at(x_mid)) - 5
    if y1 - y0 < 200 or y0 < 0 or y1 > h:
        return False
    a = g[y0:y1] < 128
    band = a.copy()
    band[:, 1:] |= a[:, :-1]
    band[:, :-1] |= a[:, 1:]
    run = np.zeros(band.shape[1], dtype=int)
    best = np.zeros(band.shape[1], dtype=int)
    for r in band:
        run = np.where(r, run + 1, 0)
        best = np.maximum(best, run)
    hh = y1 - y0
    xs = sorted(v.x_at_top for v in b.verticals)
    w = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    tol = max(8, int(0.1 * sorted(w)[len(w) // 2]))
    centers = []
    for v in b.verticals:
        x = int(round(wd - 1 - v.to_vline().x_at(h / 2)))      # 新坐标系 x 从右边量
        centers.append((max(0, x - tol), min(wd, x + tol + 1)))
    for frac, need in ((LONG_RULE_FRAC_STRICT, LONG_RULE_MIN_STRICT), (LONG_RULE_FRAC_LOOSE, LONG_RULE_MIN_LOOSE)):
        if sum(1 for lo, hi in centers if hi > lo and best[lo:hi].max() >= frac * hh) >= need:
            return True
    return False


NO_FRAME_FLAT_STD = 25.0   # 原图亮度标准差低于它＝页上没有字也没有框：全唐文 060 p93 纯暗页 0.3、脈經空白封里 9–22；
                           # 79 页金标里最低的正文页是 33（脈經 06 p50），差一档


def _no_frame(luma) -> bool:
    """空白封里／纯色页的判据，见 `BorderDetectGateParams.no_frame_skip`。吃**原图亮度**：册配了墨层 `ink` 的书，
    `raw_page` 给的是 Otsu 二值图，空白纸的纹理会被劈成 30% 黑点，量不出「没有字」。"""
    import numpy as np
    g = np.asarray(luma)
    g = g if g.ndim == 2 else g.mean(axis=2)
    return float(g[::8, ::8].std()) < NO_FRAME_FLAT_STD


@register_step
class BorderDetectGateStep(Step):
    spec = StepSpec(
        id="border_detect_gate", title="1 版面出口闸", version="1.4", unit="page",   # 1.4：no_frame_skip 缺省开（空白封里、纯色底板页按封面跳过，2026-11-25 用户定）；1.3：Step1 列宽出带的页标 col_width_out_of_band（只标不拦）
        consumes=("borders",), optional_consumes=("page_survey", "line_index"),
        produces=("border_detect_gate_manifest",),
        params=BorderDetectGateParams,
        code_deps=("open_guji_cv.impl.keben.border", "open_guji_cv.seg.polyline", "open_guji_cv.seg.frame_types", "open_guji_cv.clustering.page_type",
                   "open_guji_cv.impl.keben.column_pair_merge", "open_guji_cv.seg.columns"),
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: BorderDetectGateParams = ctx.params_for(self)  # type: ignore[assignment]
        expected = p.expected_cols_pages.get(page) or ctx.book.expected_cols
        if not ctx.has_product("borders", page):
            # borders 缺失时不读原图判页型——上游缺产物往往就是因为原图本身
            # 缺失（`raw_page` 会抛 FileNotFoundError），这条分支要的是宽容
            # 报错，不该在这里引入新的失败点。
            return {"border_detect_gate_manifest": BorderDetectGateManifest(
                page=page, admitted=False, reject=["missing_input：上游 borders 产物缺失"],
                n_cols=0, expected_cols=expected)}
        raw = ctx.raw_page(page)
        page_type, policy = classify_page_type(raw)
        forced_from = None
        table_from = None
        cover_from = None
        special_kind = special_from = None
        if p.table_pages and page in set(_expand_pages(p.table_pages)):
            table_from = f"{page_type}/{policy}"
            page_type, policy = "table", "skip"
        elif p.cover_pages and page in set(_expand_pages(p.cover_pages)):
            cover_from = f"{page_type}/{policy}"
            page_type, policy = "cover", "skip"
        elif p.body_pages and page in set(_expand_pages(p.body_pages)) and \
                (page_type, policy) != ("body", "standard"):
            forced_from = f"{page_type}/{policy}"
            page_type, policy = "body", "standard"
        elif _special_kind(p, page) is not None:
            special_kind = _special_kind(p, page)
            special_from = f"{page_type}/{policy}"
            page_type, policy = "body", "standard"
        b: Borders = ctx.product("borders", page)
        n_cols = max(0, len(b.verticals) - 1)   # verticals 是 N+1 条外边框线
        grid_from = None
        grid_long_only = False
        if policy == "skip" and table_from is None and cover_from is None and n_cols == expected:
            full_grid = _full_grid(b, raw, p.grid_width_tol, GRID_LINE_COVER)
            if full_grid or _long_rule_grid(b, _rule_luma(ctx, page, raw)):
                grid_from = f"{page_type}/{policy}"
                grid_long_only = not full_grid
                page_type, policy = "body", "standard"
        no_frame_from = None
        if policy != "skip" and table_from is None and cover_from is None and \
                not (p.body_pages and page in set(_expand_pages(p.body_pages))) and special_kind is None:
            luma = raw
            if getattr(ctx.book, "ink", None) is not None:      # 墨层书：raw 是二值图，另读原图亮度
                from ..utils.image_io import imread
                luma = imread(str(ctx._page_path(page)), 0)
            if luma is not None and _no_frame(luma):
                no_frame_from = f"{page_type}/{policy}"
                page_type, policy = "cover", "skip"
        # 窄对合并（`impl/keben/column_pair_merge`）：Step1 用 expected−1 重探，在 `line_index` 的合并列上打
        # `pair_merged` 旗、并把页上列数记在 `Borders.expected_cols`。**显式认旗，不靠两个数相等去猜**。
        # 期望列数对着**本闸自己的**期望（页表或书级 `expected_cols`）减一：旗＋探出列数＝Step1 记的列数＝
        # 闸期望−1 三者都对得上才放宽；只要有一个对不上（产物不自洽：旗是别的版本留的、闸参数与 Step1 不同…），
        # **不放宽**，仍按本闸期望判（多半落成 `column_count` 拒收），并留一条 `pair_merged_inconsistent` 旗说明。
        # `line_index` 是可选上游：老产物／造数据的用例没有它（`FileNotFoundError`）就当没合并过；别的异常不吞。
        try:
            li = ctx.product("line_index", page)
        except FileNotFoundError:
            li = None
        pair_flag = li is not None and any(has_pair_merged(ln.flags) for ln in li.lines)
        pair_merged = pair_inconsistent = False
        if pair_flag:
            if n_cols == b.expected_cols == expected - 1:
                expected, pair_merged = expected - 1, True
            else:
                pair_inconsistent = True

        reject: list[str] = []
        if forced_from:
            flags_forced = [f"page_type_forced：页型规则判「{forced_from}」，册配置 body_pages 点名按正文走"]
        else:
            flags_forced = []
        if special_kind:
            flags_forced.append(f"page_kind_{special_kind}：页型规则判「{special_from}」，册配置 {special_kind}_pages 点名为"
                                f"{'卷题页（只有 1–2 列有字）' if special_kind == 'juanti' else '官衔页（欽定四庫全書书名框＋校官衔名，无版框）'}，按正文走、出字")
        if table_from:
            flags_forced.append(f"page_type_table：页型规则判「{table_from}」，册配置 table_pages 点名为表格页，整页暂不整理")
        if cover_from:
            flags_forced.append(f"page_type_cover：页型规则判「{cover_from}」，册配置 cover_pages 点名为书衣／封面页，整页跳过")
        if no_frame_from:
            flags_forced.append(f"page_type_no_frame：页型规则判「{no_frame_from}」，页上没有字也没有栏格（原图近乎纯色），按封面跳过")
        if grid_from:
            flags_forced.append(f"page_type_grid：页型规则判「{grid_from}」，但探出完整等宽的 {n_cols} 列栏格，按正文走"
                                if not grid_long_only else
                                f"page_type_grid：页型规则判「{grid_from}」，但探出 {n_cols} 列、原图上有足够多界行长竖线（短页、淡界行），按正文走")
        if policy == "skip":
            reject.append(f"page_type_skip：页型判定为「{page_type}」，无正文栏格，不套列窗口")
        if n_cols != expected:
            reject.append(f"column_count：探出 {n_cols} 列（版式应为 {expected}）")

        flags: list[str] = list(flags_forced)
        if pair_merged:
            flags.append(f"{PAIR_MERGED_FLAG}：Step1 判本页是 {expected} 列（多余竖线已去），不是书级列数")
        if pair_inconsistent:
            flags.append(f"{PAIR_MERGED_INCONSISTENT_FLAG}：line_index 有合并旗，但探出 {n_cols} 列、Step1 记 "
                         f"{b.expected_cols} 列、本闸期望 {expected} 列（−1 后对不上），不放宽，按期望列数判")
        # 任务卡 #54 第22条：Step0 页面预检判定尺寸异常——白名单页/关着开关时
        # 只 flag；开了 `page_survey_block` 且不在白名单才真拦（待拆/待核）。
        survey = ctx.product("page_survey", page) if ctx.has_product("page_survey", page) else None
        if survey is not None and (survey.odd or survey.p1_suspect):
            why = (f"page_size_odd：{survey.kind}，本页 {survey.width}×{survey.height}，"
                  f"册中位 {survey.median_width:.0f}×{survey.median_height:.0f}"
                  f"（宽{survey.ratio_w:.2f}×/高{survey.ratio_h:.2f}×）"
                  if survey.odd else
                  "page1_suspect：页1 常是书脊/封面，异常与否未判，供人核对")
            if survey.whitelisted:
                flags.append(f"{why}；已列入白名单：{survey.whitelist_reason}")
            elif survey.odd and p.page_survey_block:
                reject.append(f"{why}；待拆/待核——书 yaml 白名单或先拆页再重跑")
            else:
                flags.append(why)
        elif survey is not None and PAGE_TALL_RATIO <= survey.ratio_h and not survey.whitelisted:
            # 页图偏高（比册中位高 6% 以上、未到 odd 的 1.3×）：裁图偏高时上下框会认到页顶空白、页脚线或下一叶，字高估大、
            # 整页少 1–2 格（后汉书 18:145/18:146、20:63/20:64，三国志 03:166、10:167）。只标不拦；后汉书、三国志、汉书、史記
            # 21532 页里只有 24 页（0.11%）命中，汉书、史記 0 页。版框高度比册中位高的判据误报太多（表格页、卷首页框本来就高），不用
            flags.append(f"page_size_tall：本页高 {survey.height}，册中位 {survey.median_height:.0f}（{survey.ratio_h:.2f}×），"
                         "页图偏高时上下版框可能认到页顶空白／页脚线／下一叶，供人核对（只标不拦）")
        if policy == "custom":
            flags.append(f"page_type_custom：页型判定为「{page_type}」，列数预期与正文不同，未核验")
        if policy is None:
            flags.append("page_type_custom：页型判不准（uncertain），按 body/standard 兜底处理")
        # 列宽均匀（doc/design/列宽均匀约束.md）：Step1 拟合后仍出带的列，整页标出来（只标不拦——拦了整页不切、字会丢），
        # 待审分类直接据此归「切分 Step1 列宽出带」，不必等认字出错再回推
        if li is not None and policy != "skip":
            bad = [ln for ln in li.lines if any(f.startswith(COL_WIDTH_FLAG) for f in ln.flags)]
            if bad:
                flags.append(f"{COL_WIDTH_FLAG}：Step1 列宽出带 " + "、".join(
                    f"c{ln.col}" for ln in bad) + "（列宽均匀约束拟合不出，供人核）")
        if b.bend_w80_max is not None and b.bend_w80_max >= BEND_W80_MAX:
            flags.append(f"vline_wander：单条界行 w80 达 {b.bend_w80_max:.1f}px "
                        f"（>= {BEND_W80_MAX}），这条线可能跑飞了")
        # 單邊框（`*_frame_kind == "single"`）不算「没探到」：版框就是那一条粗条，本来
        # 就没有第二条。只有 "none"（既不是粗条、也没找到外框）才 flag——这一档仍分不清
        # 「磨没/裁掉」和「漏探」，但 2026-09-20 修了三处漏探根因之后 vol02 只剩
        # 每边几页，可以逐页看了。
        if getattr(b, "bottom_pushed", 0.0):
            flags.append(f"bottom_pushed：下版框原落在最后一行字底边，已推到框条上 {b.bottom_pushed:.0f}px")
        if getattr(b, "vlines_snapped", 0):
            flags.append(f"vline_snapped：{b.vlines_snapped} 条界行在无界行横带按文字缝重定位")
        # `estimated`（按书级 `outer_gap` 兜底估的）**不算探到**：它只是位置提示，
        # 真残框与凭空落点分不开（见 border_geometry.OUTER_INK_FALLBACK 的注释）。
        for side, off, fk, est in (
                ("上", b.top_outer_offset, getattr(b, "top_frame_kind", None),
                 getattr(b, "top_outer_estimated", False)),
                ("下", b.bottom_outer_offset, getattr(b, "bottom_frame_kind", None),
                 getattr(b, "bottom_outer_estimated", False))):
            if fk == "single":
                continue
            if off is None:
                flags.append(f"outer_frame_missing：{side}外框没探到（不是單邊框；磨没、裁掉或漏探）")
            elif est:
                flags.append(f"outer_frame_missing：{side}外框没探到，已按书级 outer_gap "
                             f"估到 {abs(off):.0f}px（只作位置提示，不算探到）")

        table_grid = None
        if p.table_grid and table_from:
            table_grid = _table_grid_of(raw, flags, page in set(_expand_pages(p.table_grid_cross_band_pages)))
            n_body = ((table_grid or {}).get("coverage") or {}).get("blobs", {}).get("body", 0)
            if n_body:      # 整页点名为表的页不走正文流程，没认成表的竖栏里的字哪边都不出，不许静默
                flags.append(f"table_strip_missed：整页点名为表，有竖栏没认成表（约 {n_body} 个字块），这几栏不出字；"
                             "漏认的看图补，本来是正文的改用 page_kinds.table_cols")
        elif p.table_grid and p.table_cols.get(page):      # 半文半表页：页型、正文列都不动，只多出表格那几列的线
            rng = _table_x_ranges(b, _expand_pages(list(p.table_cols[page])), b.width)
            if rng:
                table_grid = _table_grid_of(raw, flags, x_ranges=rng)
            else:
                flags.append("table_grid_failed：table_cols 点名的列都不在探出的列里，这几列照旧不切")
        return {"border_detect_gate_manifest": BorderDetectGateManifest(
            page=page, admitted=not reject, reject=reject, flags=flags,
            table_grid=table_grid,
            n_cols=n_cols, expected_cols=expected,
            bend_w80_max=b.bend_w80_max,
            top_outer_offset=b.top_outer_offset, bottom_outer_offset=b.bottom_outer_offset,
            top_frame_kind=getattr(b, "top_frame_kind", None),
            bottom_frame_kind=getattr(b, "bottom_frame_kind", None),
            n_head_raise=len(b.head_raise),
            page_type=page_type, page_type_policy=policy or "standard")}


# 挂到 Step1（border_detect）出口——levels 的 desc 只描述层次，不重复具体阈值数字
# （阈值在 BorderDetectGateParams / border_geometry 常量里，写两处会漂）。
attach_gate("border_detect", GateSpec(
    id="border_detect_gate", unit="page", on_fail="block",
    levels=(
        GateLevel(id="L0", unit="page",
                  desc="页型是否判定为 skip 类（封面/书签/牌记）——block 级，"
                       "这些页没有正文栏格，套列窗口是无中生有", name="page_type_skip"),
        GateLevel(id="L0c", unit="page",
                  desc="页型是否为 custom（如上諭，列数与正文不同）或判不准——"
                       "flag，不拦（custom 还没有专门的窄列处理逻辑，"
                       "uncertain 按 body/standard 兜底）", name="page_type_custom"),
        GateLevel(id="L1", unit="page",
                  desc="探出的列数是否等于版式列数——block 级判据，"
                       "列窗口错了 Step2 整页都没法射影", name="column_count"),
        GateLevel(id="L2", unit="page",
                  desc="是否有单条界行 w80 跑飞——flag，不拦（未验证阈值超了必错）", name="vline_wander"),
        GateLevel(id="L2b", unit="page",
                  desc="下版框有没有被推到框条上 / 界行有没有按文字缝重定位——flag，"
                       "只是记录 Step1 自我修正了什么，给人核对", name="line_adjusted"),
        GateLevel(id="L3", unit="page",
                  desc="上/下外框有没有探到——flag，不拦。單邊框（frame_kind=single）"
                       "不算没探到；剩下的 none 仍分不清「磨没/裁掉」与「漏探」", name="outer_frame_missing"),
        GateLevel(id="L4", unit="page",
                  desc="Step0 页面预检（page_survey）判尺寸异常——缺省 flag 不拦，"
                       "书级 params.border_detect_gate.page_survey_block=true 才升 block；"
                       "命中白名单永远只 flag。页1 另标，不管尺寸判据", name="page_size_odd"),
        GateLevel(id="L4b", unit="page",
                  desc="页图高比册中位高 6% 以上、未到 odd——flag「page_size_tall」，不拦；页图裁偏高时上下框可能认错", name="page_size_tall"),
    ),
))
