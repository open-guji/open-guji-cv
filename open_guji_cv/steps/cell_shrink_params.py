# -*- coding: utf-8 -*-
"""`cell_shrink` 参数定义、校验与序列化去键常量（自 `cell_shrink.py` 拆出，纯搬家，零行为变化）。"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_serializer

from ..seg.end_rule import EndRuleTrimParams
from ..seg.frame_detect import FrameDetectParams
from ..seg.frame_strip import FrameStripParams
from ..seg.patch_line import PatchLineEraseParams


MANUAL_INK_FIT_REV = 3
"""`manual_ink_fit` 裁法修订号（进开了的书的参数 dump）。改 `_manual_fit_crop` 的产物就加 1。"""


class InkMarkParams(BaseModel):
    """`CellShrinkParams.ink_marks` 的判据（朱楓林集 01 册 13,668 字框实测，中位字宽 103px：印 6 格、墨点 16 格，见 `ink_mark_flags`）。"""
    char_w: float | None = None
    """参考字宽（px）；None＝本页正文字框宽中位数（本页正文字框不足 5 个时不判印的宽度一支）。大字序页中位数偏大，按书写定值更稳。"""
    seal_w: float = 1.6
    seal_ink: float = 0.45
    frag_px: int = 60
    frag_n: int = 15
    speck_ink: float = 0.085
    speck_aspect: float = 3.0


class InkTrimParams(BaseModel):
    """`CellShrinkParams.ink_trim` 的判据（CV2 2026-11-30，shrink-ink 人看金标上量的，见 `ink_trim_box`）。"""
    max_px: int = 2
    """每边最多收这么多像素（＝extractor TIGHT_MARGIN：紧框本来四周各留 2px）。"""
    keep_px: int = 0
    """收到离本边最外的墨还留这么多像素。缺省 0＝框贴着墨（Sheldon 11-29 定字框不留 2px 边；字块不受影响，仍留 TIGHT_MARGIN）。"""
    speck_px: int = 30
    """面积小于此的连通块，若整块落在字身（其余连通块）外接框之外，当框边墨点不算字（同 shrink-ink 金标 MIN_AREA）；0＝不去墨点。
    去掉墨点后露出的空白整段收掉，不受 `max_px` 限。按书的分辨率定：史記格高约 90px。"""
    stroke_len: int = 8
    stroke_aspect: float = 2.0
    """长轴（像素二阶矩 4σ）≥ `stroke_len` 像素、长短轴比 ≥ `stroke_aspect` 的小块是断开的笔画尖（汉书细笔二值化后断成段：「人」撇尾、「音」长横头、「與」左短横），
    不当墨点。墨点是圆的、短的。字身之上、横向居中（中间 60%）的点也不当墨点（白、主、言的頭點）。"""
    flat_ratio: float = 0.25
    """扁条字不收短边：墨的高宽比 < 此值（「一」）上下不收、宽高比 < 此值（「丨」）左右不收，照旧留 TIGHT_MARGIN。
    贴墨后「一」高只剩 12px 左右，低于 4c 字框几何闸 `seg_box_check` frame_line 的 0.12 格高，被当成框线残段退回待审
    （朱楓林集 1 册 5 格，MBJ 11-30 报）。0＝不护。"""


class SpeckCleanParams(BaseModel):
    """`CellShrinkParams.speck_clean` 的判据（CV2 2026-11-30，字格背景污点去噪；识别给分归 CV3 3d `stain`）。

    尺寸都按字块短边 `s`（高宽取小）或面积 `h×w` 的比例给，各书分辨率不同不用另调。"""
    ink: int = 128
    """灰度低于此算墨（同 extractor 二值口径）。"""
    area: float = 0.004
    """连通块面积 ≤ 此比例×字块面积才可能是污点（史記 90×90 字块约 32px）。"""
    gap: float = 0.06
    """离字身（最近的字身像素）≥ 此比例×s 才擦：灬、氵、心的点贴着字身，留着。"""
    body: float = 0.12
    """面积 ≥ 此比例×最大连通块的算字身。"""
    stroke_len: float = 0.12
    stroke_aspect: float = 2.5
    """长轴（4σ）≥ stroke_len×s 且长短轴比 ≥ stroke_aspect 的细长块是断开的笔画尖，不擦（同 `InkTrimParams.stroke_*` 的道理）。"""
    top_dot: bool = True
    """字身之上、横向落在字身中间 60% 的块（白、主、言、文的頭點）不擦。"""
    thin: float = 0.8
    """块的最大内切半径 ≥ 此比例×字身笔画半径（字身墨像素到白底距离的 75 分位）就不擦：灬、氵、丶这类点和笔画一样粗，
    纸面污点、印泥碎点多比笔画细。汉书小字（雙行小注、两字并在一格）的点离字身远、面积又小，只靠距离和面积会擦掉（人审 v1 前 CV2 看图筛出，汉书 19 格）。0＝不看粗细。"""


class SideRuleTrimParams(BaseModel):
    """`CellShrinkParams.side_rule_trim` 的判据（CV2 2026-12-02，cut-lr-frame 人判金标上定的，见 `side_rule_trim_box`）。"""
    zone: float = 0.3
    """只认落在字框左／右外缘这么宽（占框宽）以内的竖线。"""
    ext_min: float = 0.25
    """竖线是页上一整块墨（8 连通），要伸出字框上或下至少这么多倍框高——界行、版框竖线是长的，字的竖画不出框。"""
    col_min: float = 0.4
    """该墨块在某像素列上占框高这么多才算线列（量线的内沿）。"""
    # 下面像素量一律按页图宽（＝半页宽，各书页图都是半页）的比例记，换分辨率不用改（Sheldon 12-02 定）。
    # 括号里是 1900px 宽（朱楓林集、汉书、殿本、史記约 1750–1950）时的像素值。
    max_w: float = 0.0074
    """线列最宽占页宽这么多（≈14px）；更宽的不是线（粗笔、污块），不动。"""
    mean_w: float = 0.0063
    """长墨块的平均线宽（面积／高）上限，占页宽（≈12px）：界行、版框 4–7px；字的长竖钩连到邻字（史記 42:59:6 尾「刺」的立刀）、
    网点底子连成的大块都更粗。"""
    inset: float = 0.0005
    """收到线内沿再往里这么多（占页宽，≈1px，至少 1px），再贴墨。"""
    keep_lost: float = 1.1e-5
    """保护：收框后框外多出来的「非长线」墨（字的笔画）面积超过页宽²×此值（≈40px²）就不收（史記 42:2:7:6 会丢 493 像素）。"""
    speck: float = 8.3e-6
    """贴墨时面积小于页宽²×此值（≈30px²）的连通块不撑框。"""
    lost_bar: float = 2.0
    """保护里数「框外多出的非长线墨」时，忽略宽度 ≥ 此值×框宽的墨块（缺省 2.0＝开，12-21 用户令修复开关不许缺省关；写 0 关，逐位同旧行为）。起因：脉经 1:47:4:head:1（MJ 12-21），
    列窗外扩（`column_warp.edge_expand`）后字框上沿咬进版框上横条的几行，横条（远宽于字框）被算成「框外丢墨」把保护触发，右边的界行就没收。
    2.0＝横条宽 ≥ 2 倍框宽（字的笔画不会这么宽）。缺省值不进 dump／参数哈希。MJ 12-21 验证：脉经 cut-2e-frame 0.9167→0.9444，cut-lr-frame 六书变坏 0。"""
    max_comp_w: float = 0.0
    """长墨块的外接框宽超过页宽×此值就不算界行（缺省 0＝关，逐位同旧行为）。界行／版框竖线连着邻字笔画时墨块会变宽，但字的偏旁
    （亻、彳）连着邻字时更宽：脉经 2:54:11:7「何」的亻与右邻字相连成 74×208 的一块（页宽 2584 时 0.029 页宽），平均线宽 16.1 贴着
    `mean_w` 上限 16.3，被当左界行，框被收到 378 丢了整个亻（MJ 12-21）。建议 0.02。关时不进参数哈希。"""


#: `CellShrinkParams` 序列化去键表（缺省关的开关不进 dump，没开的书 `params_hash` 与加字段之前逐位相同）。
#: 值是 None 才去键（对象开关：开了是个参数对象，`{}` 也算开）。
_DROP_IF_NONE = ("ink_marks", "speck_clean", "frame_strip", "frame_detect")
#: 值为假就去键。
_DROP_IF_OFF = ("frame_line_max_off", "bracket_vline_cut", "inner_frame_only", "inner_frame_local", "inner_frame_keep_cross", "inner_frame_cut", "inner_frame_cross_stop", "inner_frame_clip_pad", "inner_frame_profile")
#: 2026-12-21 改缺省开的几项：**开着**不进 dump／指纹（指纹随之变，不登 code_equiv）；写 false 才进 dump，重建参数时不会落回缺省开。
_DROP_IF_ON = ("frame_line_grow", "jiazhu_end_halves", "jiazhu_strip_rules",
               "inner_frame_fit2", "inner_frame_snap", "jiazhu_keep_residue", "jiazhu_tail_whole",
               "jiazhu_empty_half", "scratch_empty", "partition_head_keep")
#: 11-30 改缺省开的几项：关着只在算指纹时去键（书层写关＝与改缺省前逐位相同）；普通 dump 留着关的值，重建参数时才不会落回缺省开。
_DROP_IF_OFF_HASHING = ("ink_blob_empty", "end_dash_row", "manual_ink_fit")


#: 开关清理 12-23（CV2）：下面这些原是 `CellShrinkParams` 字段，全库没有一册改过，收成代码常量；退役键登记在 `core/retired_params.py`（写了同值的配置照读不报错、指纹逐位不变）。
MIN_INK_RATIO = 0.01   # 格内墨占比低于此当空格，不出紧框
TAIL_ONE_ABS = True
JIAZHU_FROM_STEP3 = True
LONG_RULE_OUTER_ONLY = True
OWN_INK_TRIM = True

#: 开关清理 12-26（CV2 批 6B）：以下原 `CellShrinkParams` 字段全库 1365 册零覆写、零页开关表、零交单覆写、无外部调用，收成代码常量；退役键登记在 `core/retired_params.py`。
STRATEGY = "component_owner"
PADDING_RATIO = 0.08


class CellShrinkParams(BaseModel):
    """（2026-12-03，缺省开）框只留本格自己的墨：紧框里的连通墨按**整块**判归属——高≥0.12 格高、质心落在本格行区间之外、整块大半（>70%）在框外的，
    算邻字拖进来的，抹白；框只收被抹的墨探出的那几边、
    各边收缩都不到 0.03 格高的不动；抹后剩余墨不到原来 0.8 的不动。只收不放。
    A/B（cut-2e-frame，本版）：史記 42、汉书 02/26、朱楓林集 1、全唐文 053、脉经 1 变坏 0。"""
    seal_flag: bool = True
    """印章／大片污损遮挡格打 `seal_region` 旗（2026-09-30 L2，overview#318）：判据就是
    `steps/occlusion.page_occluded`（与 seed_admit 入库闸同一入口、同一组默认阈值），**只打标不改几何**——
    框、char/blank、字块一概不动，非遮挡格产物逐字节不变。此前切分完全不知道印章：字块裁得过宽、
    吞进半幅印泥，下游（定字裁决、人审卡）拿不到任何标记。"""
    frame_guard: bool = True
    """首/末格端区抹「版框横条行」（extractor.mask_frame_bars_outside）。刻本开；现代排印本
    （modern_body.yaml）关——没有版框，列末字的底横会被当框线抹掉（2026-09-15 北行日錄）。"""
    """雙行小注拆哪几格、每格发哪几半，**一律照 Step3**（2026-10-06，overview#436）。此前 extractor 在
    清理后的图块上把 v1 判据（段端收编、桥接）再跑一遍，两步各留一套格位：Step3 记整格、这里拆 a/b
    （#434 vol04 p218c2:13/21），下游用的是这里那套，Step3 的产物就成了错的。关掉 = 旧行为（两套判据
    取并集）。缝位不受影响：两边都认的格仍用这里自己量的缝。"""
    frame_line_max_off: float = 0.0
    """全页框线线位（`extractor.page_frame_line_offsets`）只认离版框这么多格高以内的；0＝不限（缺省，刻本）。
    写本（史記文淵閣本）列尾几列的字脚、列首几列的字头常落在差不多同一高度，线位统计把它们当成第二、三道框线
    （02 册 67 页：离下框 66、88 行各认出一道），列尾「為」的四点、「集」的木字底被当框线抹掉。
    这本书真框线都贴着版框（离框 2 行），设 0.3 就只留真线。列端格剥框线（`strip_frame_line`）也只认这么近的线。"""
    jiazhu_end_halves: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。列首／列尾的雙行小注格剥框渣、曲线切边时左右两半各算（extractor 同名开关）。缺省关＝整格算（刻本旧行为）。
    写本列尾小注两个小字各有字身，整格只认最大连通体，另一半字与之分离的下半截被当框渣抹掉。"""
    jiazhu_strip_rules: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。12-23：按半格线位认出的横条先问共用判据 `bar_rules`，是字自己的横画就不剥（全上古文 020 剥 51 处、47 处是「三」「不」「百」的横）。以下是旧说明，「缺省关」指 12-21 之前。列首／列尾的雙行小注格也剥版框横线（extractor `jiazhu_rules`）。缺省关＝旧行为（刻本）：量得出两行之间缝的
    夹注格不剥横框线（两行小字横画并排连成满宽，会被当线）。开（写本）：照剥，但只认离版框 0.12 格高以内的线
    （`FRAME_LINE_JZ_REACH`；并排的横画离框总有一段）；侧边竖条挪到剥完横框之后剥，列首拐角的竖框才剥得掉
    （史記列首半格顶上框线、外侧竖框留着，SJ r5）。"""

    jiazhu_keep_residue: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。列中（非首尾）的雙行小注格不跑「界行残条」剥离（extractor `strip_rule_residue`；缺省关＝旧行为）。列首尾小注格仍剥
    （汉书 02:159:7、26:57:5 列首 a 半格，不剥会带框渣）。起因：史記 28:38:8:15a「則」，
    右偏旁「刂」是离「貝」8px 的一道短竖（高 0.23 格高、墨 139px），在半格里是最外侧窄跨段，被当磨损界行残条整段抹白，
    字框只剩左半「貝」。夹注格的字本来就小，偏旁常与字身分离；界行残条另有 `strip_side_rule` 等管。"""
    jiazhu_tail_whole: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。段尾单字的雙行小注格（左行是空的）拆 a/b 时，跨中缝的连通体整块归右行，不论少的一侧占多少、伸多深（extractor `jiazhu_tail_whole`）。
    缺省关＝旧行为：少的一侧伸过缝深时照缝切。起因：史記 15:105:4:14a「色」是写在右行的段尾单字、字身宽出右行半格，
    左边 20% 伸过缝被切在框外；左行本来就空，没有「另一行的字被吞进来」的风险。"""
    jiazhu_empty_half: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。Step3 认下的雙行夹注格（`jiazhu_subs`），所发的半边墨都不够（<30 像素）时，照 Step3 的半边号发空格（cell_type=empty），
    不再留整格实例。缺省关＝旧行为：两半都没墨→整格实例原样留着，号是不带 a/b 的「13」，而 Step3 的格叫「13a」，
    字格身份账按 Step3 入账，land 按「13」查就报 UidMissing（后汉书册31 p9 c4 slot13，12-13）。"""
    frame_line_grow: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。列端格剥版框横线时，线行段往上下连着长：覆盖够、跨度不够满宽的毛边行也算线（extractor.strip_frame_line
    `grow`）。缺省关＝旧行为。开（全唐文嘉慶本）：版框粗到 20 行，只有中间几行跨度满宽，毛边当「线外有墨」，
    第 1 列、列首、列尾格的字块整条带着框线，库首选认歪（功→可、明→所；Sheldon 11-03 标 9 格）。"""

    """剥界行／版框竖线（extractor.strip_long_rule）只认贴着图块外沿 LONG_RULE_OUTER 宽以内的一段。缺省关＝旧行为。
    开（全唐文）：单字成列（「制」「敕」）时字缘就是这个字自己，刂 落在字缘外、列首又是列尾，长竖钩连到格底，
    被当拐角框线整条抹掉（009:33:7:5、009:40:4:5，台账 R038）。"""

    inner_frame_cut: bool = True
    """整页拟合双边版框的内框细线，线上和线外的像素在列图上统一抹白，再切字块（seg.frame_line；Sheldon 11-04 定）。
    **2026-11-06 起缺省开**（三套书盘点，Sheldon 定：殿本新图源 vol20–99、史記、全唐文全都开着）；没有双边版框的书写 false
    （北行现代本已在套书缺省里关）。关＝旧行为。开（殿本新图源）：内框细线磨成虚线、紧贴列首列尾的字脚，逐格判「像不像线」认不出碰着字的那一截，
    字块挂着一小截框线（所、祖、八、父的撇脚）。整页外粗框拟得稳，内线与它平行，几十段虚线一起投票定线位和线厚。
    抬头列不抹上框（字本来就写在框外）。本页拟不出可信的线就不动。"""

    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全唐文 053 单开该项：首格 146:7 框下沿多伸 19px 把一粒墨点带进字框（逐格 1 倍原图核过，真变坏，见 ai-team CV2.tsv 备注）；殿本（刻本）、写本文渊阁组层已开且有益，别的书按书层。**
    inner_frame_only: bool = False
    """（跟 inner_frame_cut 一起开）整页拟出内框细线的那一边，列端格不再逐格找框线行剥（extractor strip_frame_line），
    框渣剥离（strip_frame_debris）只剥贴着线（字侧边沿 DEBRIS_LINE_REACH 格高以内）的碎块：线已经抹掉了，
    再按「与字身分离」猜框渣，猜中的多是字的部件。殿本列端评测集 frame-end-crop 切笔 41 格里一半是这类
    （列尾「無」的灬、「李」「本」「講」的脚，列首「三」的上横；开 inner_frame_cut 前后都有）。
    缺省关＝旧行为。A22，2026-11-05。"""

    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全唐文 cut-2e-frame（053）单开该项对同代码全关基线变坏 2 格（053:28:1、053:94:1 列尾，原因未细查）；写本（史記、汉书）有益，文渊阁组层已开，刻本全唐文不适用。**
    inner_frame_keep_cross: bool = False
    """（跟 inner_frame_cut 一起开）抹内框细线时，从字那边连下来、穿过线的笔画留着：线带里某一列上方
    INNER_CROSS_RUN 行起就是成段的墨（笔画压线而来），这一列的墨一直留到这段墨断开为止，不抹。写本字脚常压在内框细线上，
    整条抹掉会切掉字脚一两像素（史記 05:23:7:21「義」、05:35:2:21「軍」、05:83:6:21「何」、05:83:8:21「將」，SJ 11-05）。
    缺省关＝旧行为。"""
    inner_frame_cross_max_w: float = 0.12
    """（inner_frame_keep_cross 开时才用、才进 dump）连成一段的压线列最宽占列宽这么多才留。竖画、点、钩压线是窄的；
    字底一横（「曰」「門」）平躺在线上，整段都连着墨，留下来就是字宽一截线，字块往下伸到线底、读错
    （史記 03:215:8:21「曰」→「里」，SJ 第 13 轮）。0 或负＝不限宽（#1139 的旧行为）。"""
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：与 `inner_frame_clip_pad` 同类的裁外扩：会把压线笔画连墨一起裁掉（史記 42 iou90 0.9706→0.9412）；两个都有反例，不通用。**
    inner_frame_cross_stop: bool = False
    """（跟 inner_frame_keep_cross 一起开）压线笔画只留到**本处线的字侧上沿**，线带里那一截不留（`_local_line_edge`：
    取压线段两侧不压线的像素列上量出的线沿）。旧行为是笔画连同它压着的那一截线一起留到墨断开，紧框就往下伸到线底、框里带进内细框线
    （汉书 02:121:4:21「罰」、02:146:7:21「軍」、02:82:7:21b「師」，Sheldon 11-28 第四版 2e 审页判错；CV2）。
    缺省关＝旧行为，不进 dump。"""
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：A/B 殿本 cut-2e-frame 变坏（iou90 0.8→0.72，01:32:2:tail:21 变成碎块）；对写本（史記、汉书）有益——所以放在文渊阁组层（已开），刻本（殿本）不适用：刻本内框线细而紧贴字脚，裁 padding 会裁到字。**
    inner_frame_clip_pad: bool = False
    """（跟 inner_frame_cut 一起开）紧框外扩（padding）不越过内框线，但**只裁 padding、不裁墨**：下框线抹白起点以下、上框线抹白终点以上的
    部分裁掉，裁到字块自己最外一行墨为止（压线笔画留着的墨不裁）。inner_frame_cross_stop 的「裁外扩」一半会把压线笔画脚连墨一起裁掉
    （史記 42 11 格列首尾笔画脚被裁 6–14px，iou90 0.9706→0.9412），汉书那 2 格好转（02:118:4、02:157:8 列尾）本来只是 padding 伸进线带。
    缺省关＝旧行为，不进 dump。"""
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全唐文 cut-2e-frame（053）单开该项变坏 2 格（053:75:2 列首、053:99:4 列尾）；它本为全唐文 006:121:1 内线波浪起伏而设（S4），该 bench 只覆盖 053；原因未细查，文渊阁组层已开，别的书按书层开。**
    inner_frame_local: bool = False
    """（跟 inner_frame_cut 一起开）整页拟出的内线再逐小段贴到本段的真线上（seg.frame_line.localize_inner_line）：
    外框在页边拐弯、内线波浪起伏时二次曲线跟不上，线心落到外框上沿、内线整段漏抹（全唐文 006:121:1:22「上」挂线，S4）。
    同时内线厚上限随格高放大（seg.frame_line.inner_thick_limit）：高分辨率图源（全唐文格高约 205）内线厚 5–12 行，
    按殿本定的 7 行一半认不出，整页拟不出内线（012:58:1:1「固」、010:166:9:22「歲」）。"""
    inner_frame_profile: bool = True
    """（跟 inner_frame_cut 一起开才有用）小段投票拟不出内线的页，按外框拉直的整宽行墨再找一次
    （seg.frame_line._profile_inner；A22-2，2026-11-05）。殿本新图 10 册下框约两成页（1710 页里 362 页）内线
    磨成点线拟不出，列尾字块整页挂着框线（列端评测集 frame-end-crop 剩下 16 格列尾带框里 10 格是这类）。
    2026-11-06 起与 inner_frame_cut 一起缺省开；关＝旧行为；小段法拟得出的页不变。"""
    inner_frame_fit2: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。（跟 inner_frame_profile 一起开才有用；只下框）整宽法也拟不出内线的页再试一次：线厚上限放到 0.11 格高、
    线位以上几乎整段是墨的像素列（界行、竖画）先剔掉再量（seg.frame_line `profile_fit2`）。殿本新图有的页内线
    印得粗（8–12 行，超过细线上限 7 行），有的磨成点线（峰只有 0.1–0.2，界行和字脚垫的底子就有 0.1），整页拟不出、
    列尾字块挂框线（vol95 下框 220 页里 38 页，补回 16 页；A22，Sheldon 11-08 定修）。缺省关＝旧行为。"""
    inner_frame_snap: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。（跟 inner_frame_cut 一起开）抹内线时沿线的形状往字那边再找线的残边行（在线有墨的像素列上 ≥0.6 也有墨，
    最多 SNAP_REACH 格高；虚线按线自己的虚段比），连着的一起抹（`_snap_rows`）。整页拟的线到单列差几行、线又比中位数厚时，抹白起点
    落在线中间，上半截贴着字脚留下（vol95 p108「前」、p202「著」，vol88 p171、p118）。字脚只占线的一小段；字底一横压线时连着的墨超过补抹上限，一行不补。
    缺省关＝旧行为。"""

    """列端渣格闸的孤「一」逃生口加一道不看格高的绝对量判据（extractor `is_end_cell_junk(one_abs=True)`，
    见 `TAIL_ONE_ABS_*`）。缺省关＝旧行为。开（全唐文嘉慶本）：列端格高 205–240px，列尾、列首的「一」只高
    25–32px，过不了按格高算的两道逃生口，被当框渣记空，整列少一字（切分线，2026-11-05）。"""

    ink_blob_empty: bool = True
    """一整团实心墨（墨点、污渍）的格记空，旗 `ink_blob`（extractor `is_ink_blob`，见 `INK_BLOB_*`）。缺省关＝旧行为。
    开（全唐文 S6）：011:68:1:14 是夹在空格里的一团墨，列端渣格闸够不着，被当字（2026-11-05）。"""

    partition_head_keep: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。单字高的连通体只有头上一小截（≤0.25 格高）被格线切进上格、八成以上在下格时，整块归下格（extractor `HEAD_KEEP_*`）。
    缺省关（关着不进 dump）；康熙字典殿本书层写 `partition_head_keep: true` 开（2026-12-09 第3册 37:2「唐」头被切进书名框上沿格）。"""

    scratch_empty: bool = True
    """**2026-12-24 起 scratch／title_bar 都不再记空**（CV0 定）：整格／夹注半格里只剩细长竖条的、或單行小注整格只剩书名框上沿（title_bar）的，一律留框（char）、打旗 `scratch_suspect` 进待审（title_bar 路径 12-24 也改了，真字「三」末笔 024:108:6:2 曾因此丢字）；旗 `scratch_only` 不再产出（旧产物里仍可能有）。开关只管打旗，写 `false` 则两路都按普通字格走、不打旗。
    **2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。夹注半格里只剩一道细长竖条（划痕、书名框竖线：墨最粗处<0.055 格高且高宽比≥3），或單行小注整格里只有书名框上沿（细、扁、
    撑满整格）的，记空、旗 `scratch_only`（extractor `SCRATCH_*`／`BAR_*`；「一」「二」「○」不算，第3册 KX A/B 校准）。
    缺省关（关着不进 dump，各书产物不过期）；康熙字典殿本书层写 `scratch_empty: true` 开（2026-12-09 第3册 74:2 格4a：
    纸面刮痕斜穿半格，被当字进待审、认成「卜」）。"""

    end_dash_row: bool = True
    """列首／列尾格端区里成排的虚线短划（写本内框细线印成一串短划、整页拟不出内线的页）整排抹白
    （extractor `strip_dash_row`）。缺省关＝旧行为。开（史記）：短划两三段连成一截过不了框渣剥离的面积闸、或字的勾
    越过虚线往下伸，短划整排留下，紧框横着拉宽去圈它（cut-frame 42:43:5「宗」、42:27:5「事」；CV2 11-27）。"""

    manual_ink_fit: bool = True
    """人工定框列（Step3 `manual_cells`，格级钉子）每格先在框内收到墨迹、再外扩 padding，框外的像素抹白
    （`_manual_fit_crop`）。缺省关＝旧行为（按框外扩 padding 直接裁）。开（史記）：正文定框多是满宽、上下相接的
    网格框，外扩的 padding 带进上下邻字，图块认错（08:124:5 连续 7 字、04:122:1、10:2:6；SJ 11-10 报）。
    2026-12-03 起缺省开（只作用于人钉定框列，其它列不动；史記、全唐文、脉经、朱楓林集、汉书 A/B 变坏 0）；书层写 `manual_ink_fit: false` 关，关时不进参数哈希。"""
    ink_trim: InkTrimParams | None = Field(default_factory=InkTrimParams)
    """按字形条件浅修字框（CV2 2026-11-30，shrink-ink 新金标）：框边孤立小墨点（`speck_px`，不细长、不是字头居中的點）不算字，
    墨点那一截空白收掉；原图上最外一条没墨的边才往里收（收到离墨 `keep_px`、最多 `max_px`），笔画贴边的边不动。
    缺省框贴着墨（keep_px 0，Sheldon 11-29 定不留 2px 边）。只改 `bbox_page`／宽高，字块不动（仍留 TIGHT_MARGIN）。
    2026-11-30 起缺省开（CV2 切字开关盘点，六书按版式 A/B）；书层写 `ink_trim: false` 关（全唐文；**不能写 null**：册配置 params 里的 null 是「删键、回落缺省」，会落回缺省开），关时不进参数哈希。判据见 `InkTrimParams`、`ink_trim_box`。"""
    side_rule_trim: SideRuleTrimParams | None = Field(default_factory=SideRuleTrimParams)
    """字框左右边带进的界行／版框竖线：收到线内沿再贴墨（CV2 2026-12-02，Sheldon 定「2b 之后的字框不应带左右边框，1px 也算」；
    金标 dataset `char-segmentation/cut-lr-frame`，bench `cut-lr-frame`）。只改 `bbox_page`／宽，字块不动，改了的格打旗 `side_rule_trim`。
    缺省开；书层写 `side_rule_trim: false` 关（不能写 null，同 `ink_trim`），关时不进参数哈希。判据见 `SideRuleTrimParams`、`side_rule_trim_box`。"""
    end_rule_trim: EndRuleTrimParams | None = Field(default_factory=EndRuleTrimParams)
    """列首／列尾字框剥上下版框线（CV2 2026-12-02，Sheldon 定「带框」1px 也算）：在列端那条边附近认出版框横线所在的行
    （整列宽开窗、去竖笔、连虚线断口、只认长横段且伸出本列两侧），框里从列端那条边连进来的线行收掉、再贴墨；
    穿线的笔画（越过内框的勾）连着字的就不收。只改列端那一边的 `bbox_page`／宽高，字块不动；印章压着的格、骑线字不收。
    在 `ink_trim` 之前跑。缺省开；书层写 `end_rule_trim: false` 关（**不能写 null**，同 `ink_trim`），关时不进参数哈希。
    判据见 `seg.end_rule`。"""
    speck_clean: SpeckCleanParams | None = None
    """字格背景污点去噪（CV2 2026-11-30）：出字块前把与字身不连通、离字身够远的小墨点（纸面污点、大印印泥碎点）抹白，
    只改 `char_patch`（3a 读的图），格框、`bbox_page`、`ink_ratio` 都不动。判据见 `SpeckCleanParams`、`speck_clean_mask`。
    走 `_extract_column`（逐列抽字与 `render` 再生两条路一致）；骑线字、列端重收、职名列、试切候选字块不擦。
    缺省 None＝关，不进 dump；按书开。"""
    patch_line_erase: PatchLineEraseParams | None = Field(default_factory=PatchLineEraseParams)
    """字块里版框线残渣擦除（CV2 2026-12-17，T3 带框线，用户 12-16 定「在 char_patch 层切掉框线」；2026-12-21 起缺省开）：与字身不连通、贴在字块上／下边的扁平细条
    抹白，只改 `char_patch`，格框、`bbox_page` 不动；连着字笔画的、整块只有一条横的（「一」）一概不动。走 `_extract_column`（逐列抽字与 `render` 再生两条路一致），
    在 `speck_clean` 之后、`frame_detect`／`frame_strip` 之前。量法与数字见 `seg.patch_line`。书层写 `patch_line_erase: false` 关。"""
    frame_strip: FrameStripParams | None = None
    """字块里圈框／方框剥除（CV2 2026-12-08，KX 康熙字典殿本）：圆圈包大字、八角／圆角方框包小字，把框的像素抹白，只改 `char_patch`，
    格框、`bbox_page` 不动；与字连成一块的框不动。走 `_extract_column`（逐列抽字与 `render` 再生两条路一致）。判据见 `seg.frame_strip`。
    缺省 None＝关，不进 dump；按书开（版式差异大，康熙字典殿本书层写 `frame_strip: {}` 开）。"""
    frame_detect: FrameDetectParams | None = None
    """整列图上先找整个框再按轮廓抹线（CV2 2026-12-10，接 KX 康熙字典殿本带框字研究）：八角书名框（跨 2–5 小行格）、字头圈；
    抹框线自己的像素，只改 `char_patch`，格框、`bbox_page` 不动；框内格写 `CharRec.in_frame`（kind／group／pos／n）并**跳过逐格 `frame_strip`**
    （避免重复剥伤字），框外格仍走 `frame_strip` 兜底。框内须全是夹注格（字头大字、版框边空框不收）。判据见 `seg.frame_detect`。
    走 `_extract_column`（逐列抽字与 `render` 再生两条路一致）。缺省 None＝关，不进 dump、产物无 `in_frame` 键，逐字节不变；按书开（殿本书层写 `frame_detect: {}`）。"""
    ink_marks: InkMarkParams | None = None
    """格级墨迹记号（CV2 2026-11-28，朱楓林集 MBJ 报）：按原图上字框里的墨给字格打旗，下游 seed_admit `ink_marks` 据旗判非字。
    `ink_seal`（藏书印：宽 ≥ seal_w×参考字宽且墨比 ≥ seal_ink，或面积 ≤ frag_px 的碎块 ≥ frag_n 个——框线印的印文碎）、
    `ink_speck`（墨点：墨量 < speck_ink×参考字宽²且宽高比 < speck_aspect，扁的「一」不中）。参考字宽 `char_w`（px）不写就取本页正文字框宽中位数。
    只打旗、不改框与字块。缺省 None＝关，不进 dump。判据与阈值见 `InkMarkParams`、`ink_mark_flags`。"""

    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只康熙字典（殿本）有〔〕书名框；别的书没有这种长竖边，开了也无用，反而让每页 `_extract_column` 多读一次 column_windows（free／现代套书没有这个产物）。放康熙字典书层（已开）。**
    bracket_vline_cut: bool = False
    """书名框长竖边切格前抹白（extractor `bracket_vline_mask`，KX 12-08）。缺省关＝旧行为。开（殿本康熙字典）：
    引书名〔廣韻〕〔宋史高宗紀〕套细线框，竖边跨 2–4 字、夹在两行小注之间，切完落在 a 格左缘／b 格右缘
    （第 3 册字块外缘带竖线 4318／23051 格）。只认 ≥1.3 格高、线宽 ≤ 半页宽 0.26%（≈5px）的细竖线；单格框、拐角钩子、圆圈不管。"""

    @field_validator("ink_trim", "end_rule_trim", "side_rule_trim", "patch_line_erase", mode="before")
    @classmethod
    def _ink_trim_false_is_off(cls, v):
        """书层写 `ink_trim: false`／`end_rule_trim: false`／`patch_line_erase: false` 关（缺省开）。"""
        return None if v is False else v

    @model_serializer(mode="wrap")
    def _drop_off_switches(self, handler, info):
        """缺省关的开关不进 dump：没开的书 `params_hash` 与加字段之前逐位相同。
        `DEFAULT_ON` 里 2026-11-30 改缺省开的几项：关着时只在算指纹时去键（书层写关＝与改缺省前逐位相同）；
        普通 dump 留着关的值，重建参数时才不会落回缺省开。"""
        d = handler(self)
        hashing = bool((info.context or {}).get("hash"))
        if not isinstance(d, dict):
            return d
        for k in _DROP_IF_NONE:
            if getattr(self, k) is None:
                d.pop(k, None)
        for k in ("ink_trim", "end_rule_trim", "side_rule_trim", "patch_line_erase"):
            if getattr(self, k) is None:
                if hashing:
                    d.pop(k, None)
                else:
                    d[k] = False               # 普通 dump 写 false 不写 null：null 叠配置时是删键、会落回缺省开
        for k in _DROP_IF_OFF:
            if not getattr(self, k):
                d.pop(k, None)
        for k in _DROP_IF_ON:
            if getattr(self, k):
                d.pop(k, None)
        if hashing:
            for k in _DROP_IF_OFF_HASHING:
                if not getattr(self, k):
                    d.pop(k, None)
        sr_ = d.get("side_rule_trim")
        if isinstance(sr_, dict) and sr_.get("lost_bar") == 2.0:
            sr_.pop("lost_bar", None)       # 缺省（开）不进 dump／哈希；写 0 关时进
        if isinstance(sr_, dict) and not sr_.get("max_comp_w"):
            sr_.pop("max_comp_w", None)
        er_ = d.get("end_rule_trim")
        if isinstance(er_, dict) and not er_.get("ext_top"):
            er_.pop("ext_top", None)       # 缺省关，关时不进 dump／哈希（逐位同加字段之前）
            er_.pop("ext_gap", None)
        if not self.inner_frame_keep_cross:
            d.pop("inner_frame_cross_max_w", None)
        if self.manual_ink_fit:
            # 开了的书改裁法要重切：算法修订号进 dump，只让开了的书判过期（关着的书 dump 不变，代码改动登 code_equiv）。
            # 2：跨框笔画大半在框内的整块留下（_manual_fit_crop，SJ cv #1410）
            # 3：产物 bbox_page 贴墨（不含 padding 外扩；12-07 脉经 6:31:2:20 外扩框压版框黑带），字块仍带 padding
            d["manual_ink_fit_rev"] = MANUAL_INK_FIT_REV
        return d

