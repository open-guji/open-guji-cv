"""2b 定字带左右边：竖直墨量投影找文字带两端，带外界行抹白。

五小步拆分（2026-11-25，`doc/2-切字/五小步.md`）从 `column_warp` 里分出来的一步。左右切点缺省用 `seg.side_cut`
（`side_cut`，2026-11-25 起：切点以外再抹白，文字带数值仍用旧算法）；关掉＝旧算法（`impl.keben.column.band_strip` = `column_text_band` + `strip_column_rules`）。输入 2a 的去噪列图 `column_raw`，
输出每列文字带 `column_bands` 与界行抹白后的缓存列图 `column_banded`（尺寸不变，抹白而不是裁，列图坐标系不动）。
"""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel, model_serializer

from ..core.spec import StepSpec, column_key, parse_key
from ..core.step import RunContext, Step, register_step
from ..impl.keben.column import band_strip
from ..seg.profile import INNER_BAR_NARROW
from ..seg.side_cut import floating_rule_sides, restore_cut_blobs, side_cut_points
from ..products.kinds.columns import ColumnBandRec, PageBands, PageWindows

#: `tight_rule_band`：内侧孤立窄条峰到这么高才当第二道线（写本「以」的左竖一条 240 行里峰 0.16~0.33）
TIGHT_INNER_BAR_PEAK = 0.5


#: 开关清理 12-23（CV2）：下面这些原是 `ColumnBandParams` 字段，全库没有一册改过，收成代码常量；退役键登记在 `core/retired_params.py`（写了同值的配置照读不报错、指纹逐位不变）。
INK_THRESHOLD = 128   # 二值门槛：灰度 < 此值算墨（竖直墨量投影用）


class ColumnBandParams(BaseModel):
    tight_rule_band: bool = False
    """两侧界行判带收紧（写本开，史記）：贴边界行取衰减后的第一个谷（`column_text_band` first_valley），
    内侧孤立窄条峰到 TIGHT_INNER_BAR_PEAK 才当第二道线抹（缺省 0.10，殿本页边列内框淡到 0.12）。缺省关＝殿本旧行为。
    起因：写本字贴着界行写，「以」的左竖细高、跟右半「人」之间的缝比界行与字之间的缝还白，
    判带取窗口最低点、或把它当内框，都连界行一起抹白，Step4 拿到的字就缺一笔（SJ r5，02:27:1:4b、02:112:2:2b）。
    （2026-11-25 前叫 `column_warp.tight_rule_band`，册配置里旧名仍有效，见 `core/pipeline.LEGACY_PARAM_HOMES`。）"""
    inner_bar_span: bool = True
    """贴边界行内侧的「孤立窄条」要像线才抹（全唐文开）：离边超过 0.13 列宽、本横条里有墨的行不到一半的，
    是字贴着界行的竖笔，不当第二道线（`column_text_band` inner_bar_span）。缺省关＝旧行为。
    起因：全唐文「十」的竖、「恪」的忄贴着界行，`strip_column_rules` 按 240 行横条判带，把它们当内框连界行一起抹白，
    Step4 拿到「亠」（001:121:1:6a、001:106:9:6a、014:108:3，台账 R033／R038）。"""
    stroke_guard: float = 0.35
    """抹界行护字笔（脉经开 0.35；0＝关＝旧行为）：横条里的「孤立窄条」要像界行才抹——本横条连同上下各一条的竖直投影里
    峰 ≥ 此值，或窄到 ≤11px（点线界行；离边近的 ≤12px）；贴边那段只是笔尖碰边（边上墨 ≤0.05、往里高一倍）又不像界行，就不走贴边档
    （`column_text_band` stroke_guard）。起因：脉经无界行／点线界行页，「何」的亻、「間」「胃」「脉」「腸」「呼」的左竖
    被当内框抹了（第 2 册 cv0.10.2 seg check 清界行抹笔 8 列真丢笔；整册 864 列开后变 26 列，救回同类丢笔 20 余处）。"""

    stroke_guard_rows: float = 0.0
    """`stroke_guard` 开着时再加一条「像界行」判据：窄条在本横条里有墨的行占比 ≥ 它（0＝不用）。贯通整条横条的是线——
    斜细界行在横条里糊成十几 px 宽、峰只有 0.3，只靠峰与宽会被当字笔留下（殿本 01:117:2）；字笔只占一个字高（扌的竖干占 0.18）。"""
    stroke_guard_narrow_reach: float = 0.0
    stroke_guard_inner_ink: float = 0.0
    """`stroke_guard` 开着时：窄条内侧 25% 列宽里的墨密度 ≥ 它、且本条上下文投影峰 < 0.65（不是贯通的线）就当字的竖笔不抹（0＝不用＝旧行为）。
    起因：全上古文（SGW）清界行抹笔 95 列看图 19 列真丢整条竖笔（引的丨、阝、四/和/國的边竖），它们与字身隔白缝、孤立窄、离边 5~10%，
    `stroke_guard_narrow_reach` 等按位置/宽度的判据分不开（试了 reach 0.15–0.3、rows、narrow 全无翻转）。"""
    """`stroke_guard` 开着时，「窄条＝界行」只在条的内侧端离边 ≤ 此值（列宽比例）时凭窄成立（0＝不限＝旧行为）。
    实线界行的书（殿本）：界行贴边，离边远的窄条是字的竖笔（殿本 18:107:4:11b「本」的竖尾：条离边约 0.22 列宽、
    本横条里只占 25 行、峰 0.10，宽 9px 过了窄条判据，从该横条起整段抹白，竖笔尾被收掉；CV2 2026-12-04）。
    比 `stroke_guard_narrow: 0` 保守：近边的点线界行照旧凭窄抹，不多留界行渣。"""
    first_valley: bool = False
    """贴边档取界行衰减后的第一个谷、不取窗口最低点（`tight_rule_band` 里同名那条单拿出来）：界行与字之间没有零墨缝、
    右边字的竖笔比缝还宽时，窗口最低点落在字笔内侧，连笔一起抹（殿本 91:69:8、99:49:4）。缺省关＝旧行为。"""
    stroke_guard_narrow: int = INNER_BAR_NARROW
    """`stroke_guard` 开着时「窄条＝界行」的宽度上限 px（缺省 11，点线界行的脉经）。实线界行的书（殿本）写 0：
    只凭上下文峰判，不再因为窄就当界行——扌的竖干 9px 宽、也过窄条判据，被连界行一起抹白（殿本 85:108:9）。"""

    rule_keep_blobs: bool = True
    """抹界行别抹掉字笔（CV2 2026-12-22，同日验后缺省开）：`strip_column_rules` 按 240 行横条各判一次带，贴边档遇到字笔一路伸到列图边
    （没有界行、字压着窗口缘）时，把边上那截连字笔一起抹白（全上古文 001:65:6:1a「大」的右捺、96:5:19a「隋」），后面 `cell_shrink`
    就把框收在被抹处，a 半右缘／b 半左缘少一截。开了：抹完在整列图上找连通墨块，**跨着抹白边界**、高度 ≤ 列高 12%、宽 ≤ 60% 列宽、
    留下的部分 ≥ 一半、被抹面积够大的，把被抹的那一角还回去；整块都在被抹区、离留下的墨约 2% 列宽内、宽 ≥ 5% 列宽的（字笔中间断开的一截）也还。
    界行连着字成一整条高墨块（>12% 列高）、横贯的版框带、邻列伸来的半个字（大半在被抹区）都不还。
    001 抽 34 页 37577 格变 42 格（右缘外扩 17、左缘外扩 20，其余 ±6px 内）；后汉书 06／08 变 1／2 格；脉经4 变 5／15788、全唐文054 变 1／29749、汉书20 变 2／31262、
    康熙殿本04 变 40／43157（大字「節」被劈两格合回一格）、三国志10 变 4／35694、史記02 变 28／50714（含一枚 5px 高的碎条格消失）；用 cut-lr-frame 的像素量法逐格查变化格，界行带入 0。
    没写键的书缺省开且不进指纹（同 `inner_bar_span`）；写 false 退回旧行为。"""

    side_cut_keep_blobs: bool = False
    """切点别切进字里（CV2 2026-12-03，CV0 派；`seg.side_cut.keep_blob_cut`；2026-12-21 随 6d788f3 缺省开，12-22 CV2 改回缺省关：康熙03 23:8「古文圭」头两格线错位、59:3「韻」顶被切，关掉复原）。雙行小注右行的字贴着界行、字笔一路连到界行时，
    「框线内侧第一个够低处」会落在字笔之间的缝里，把贴界行的那几笔整块抹白（殿本 43:86:5:7a–10a）。开了：先把框线那几列抹掉，
    再看有没有跨着切点的连通墨块（切点外一半、保留区内一半，保留区内面积够大、高度不超过列高 12%），有就把切点外移到这块墨的最外缘，
    不越过框线。阈值按列图面积的比例记。"""

    side_cut: bool = True
    """左右切掉位置用新算法（`seg.side_cut`，2026-11-25 用户定、缺省开）：只取上下边框之间（各让 60 行）的行做竖直墨量
    投影，认出框线后在框线内侧 15% 列宽内取第一个够低处、往里缩 2px，切点以外整列抹白（在旧算法抹界行的基础上再抹），
    切点只用来抹列图，**不写进 `column_bands`**（只影响缓存图 `column_banded`；下游靠图摘要判过期，`core/image_sha.py`）。**文字带 `band` 仍是旧算法的值**：2d 切字对字带宽度很敏感——史記 42 册测试集
    带每边窄 3px 列全对 287→264、窄 1px 也 →274，把带的数值换回旧值、列图照用新抹的，切线就和原来一样（CV2 11-25）。
    关＝完全旧行为。以旧算法当金标比 4 套书 1460 列，开 CV1 的 `vline_track`+`outer_bar` 后不一致 60 列，新算法多丢墨 6 列
    （史記卷首页噪点 4、脉经 1 列笔尖）；已知短处：点线／双线里的细内线（墨占比 < 0.3）认不出（全唐文 053:87:6、
    053:148:9），这种列靠旧算法那一遍抹。上下边框之间不足 200 行时只用旧算法。"""

    @model_serializer(mode="wrap")
    def _drop_off_switches(self, handler, info):
        """缺省关的开关不进 dump：没开的书 `params_hash` 不变。
        `inner_bar_span`／`stroke_guard`（0.35）2026-12-06 起缺省开（CV0 开关审计，CV2 A/B：殿本 01、史記 42、脉经 1 cut-2d 变坏 0；
        两项成对，量过的组合）：没写键的书指纹同改前缺省关（不进 hash）；书层显式写开（含 0.35）的书仍带键、指纹不变；
        写关的只在算指纹时去键，普通 dump 留关值（重建参数才不落回缺省开）。"""
        d = handler(self)
        hashing = bool((info.context or {}).get("hash"))
        if isinstance(d, dict):
            for k in ("inner_bar_span", "stroke_guard", "rule_keep_blobs"):
                v = getattr(self, k)
                if v and k not in self.model_fields_set:
                    d.pop(k, None)
                elif not v and hashing:
                    d.pop(k, None)
            for k in ("tight_rule_band", "first_valley", "side_cut_keep_blobs"):
                if not getattr(self, k):
                    d.pop(k, None)
            if not self.stroke_guard or self.stroke_guard_narrow == INNER_BAR_NARROW:
                d.pop("stroke_guard_narrow", None)
            if not self.stroke_guard or not self.stroke_guard_rows:
                d.pop("stroke_guard_rows", None)
            if not self.stroke_guard or not self.stroke_guard_narrow_reach:
                d.pop("stroke_guard_narrow_reach", None)
            if not self.stroke_guard or not self.stroke_guard_inner_ink:
                d.pop("stroke_guard_inner_ink", None)
        return d


def band_and_strip(p: ColumnBandParams, w, raw: np.ndarray
                   ) -> tuple[tuple[int, int], tuple[int, int] | None, np.ndarray]:
    """一列的文字带 `band`（半开，旧算法）、左右切点 `cut`（半开，`side_cut` 关或算不出为 None）与抹白后的列图。"""
    den, band, no_rules = band_strip(raw, INK_THRESHOLD, **bar_kwargs(p))
    if p.rule_keep_blobs:
        no_rules = restore_cut_blobs(den, no_rules, INK_THRESHOLD)
    cut = None
    if p.side_cut:
        cut = side_cut_points(den, w.border_top_in_column, w.border_bottom_in_column, INK_THRESHOLD,
                              keep_blobs=p.side_cut_keep_blobs)
        if cut is not None:
            no_rules = no_rules.copy()
            no_rules[:, :cut[0]] = 255
            no_rules[:, cut[1]:] = 255
            cut = (int(cut[0]), int(cut[1]))
            # 浮线（线外隔着白边）旧算法认不出，文字带把白边算进去；带收到线内侧的切点，下游按窗口量字才不偏
            fl, fr = floating_rule_sides(den, w.border_top_in_column, w.border_bottom_in_column, INK_THRESHOLD)
            if fl or fr:
                b0 = max(int(band[0]), cut[0]) if fl else int(band[0])
                b1 = min(int(band[1]), cut[1]) if fr else int(band[1])
                if b1 > b0:
                    band = (b0, b1)
    return (int(band[0]), int(band[1])), cut, no_rules


def bar_kwargs(p: ColumnBandParams) -> dict:
    return {**({"bar_after_min_peak": TIGHT_INNER_BAR_PEAK, "first_valley": True} if p.tight_rule_band else {}),
            **({"first_valley": True} if p.first_valley else {}),
            **({"inner_bar_span": True} if p.inner_bar_span else {}),
            **({"stroke_guard": p.stroke_guard, "guard_narrow": p.stroke_guard_narrow,
                                                  **({"guard_rows": p.stroke_guard_rows} if p.stroke_guard_rows else {}),
                                                  **({"guard_narrow_reach": p.stroke_guard_narrow_reach} if p.stroke_guard_narrow_reach else {}),
                                                  **({"guard_inner_ink": p.stroke_guard_inner_ink} if p.stroke_guard_inner_ink else {})} if p.stroke_guard else {})}


@register_step
class ColumnBandStep(Step):
    spec = StepSpec(
        id="column_band", title="2b 定字带左右边（竖直墨量投影、抹界行）", version="1.1", unit="column",
        consumes=("column_windows", "column_raw"),
        produces=("column_bands", "column_banded"),
        params=ColumnBandParams,
        code_deps=("open_guji_cv.seg.warp", "open_guji_cv.seg.profile", "open_guji_cv.impl.keben.column",
                   "open_guji_cv.seg.side_cut"),
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: ColumnBandParams = ctx.params_for(self)  # type: ignore[assignment]
        wins: PageWindows = ctx.product("column_windows", page)
        recs: list[ColumnBandRec] = []
        for w in wins.columns:
            key = column_key(page, w.col)
            raw = ctx.image("column_raw", key)
            band, _cut, no_rules = band_and_strip(p, w, raw)
            ctx.cache.put(ctx.book.id, "column_banded", key, no_rules)
            recs.append(ColumnBandRec(col=w.col, band=band))
        return {"column_bands": PageBands(page=page, columns=recs)}

    def legacy_strip(self, ctx: RunContext, raw: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """旧包重放（CV4 算法待办 #13，2026-11-27）：拆步前旧产物包（各书钉 0.7.x 线的 main 包）没有 `column_bands`，
        2c `column_end` 现算列图时经这里按拆步前 `column_warp` 的 `clean_column` 前半算 `(去噪图, 界行抹白后的图)`，
        只在内存里，不写包、不进 `column_banded` 缓存。本步现行参数（写本 `tight_rule_band`、全唐文 `inner_bar_span`）照用，
        `side_cut`（拆分后 #1900 才加、缺省开）不用——旧包的列图与格坐标都是没有它时出的。"""
        p: ColumnBandParams = ctx.params_for(self)  # type: ignore[assignment]
        denoised, _band, no_rules = band_strip(raw, INK_THRESHOLD, **bar_kwargs(p))
        return denoised, no_rules

    def render(self, ctx: RunContext, kind_id: str, key: str) -> np.ndarray:
        page, col, _ = parse_key(key)
        if col is None:
            raise ValueError(f"{kind_id} 的键必须带列号: {key}")
        p: ColumnBandParams = ctx.params_for(self)  # type: ignore[assignment]
        w = next(c for c in ctx.product("column_windows", page).columns if c.col == col)
        return band_and_strip(p, w, ctx.image("column_raw", key))[2]
