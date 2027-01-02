# -*- coding: utf-8 -*-
"""`row_segment` 参数定义、校验与路径／签名小工具（自 `row_segment.py` 拆出，纯搬家，零行为变化）。"""

from __future__ import annotations

import numpy as np
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_serializer, model_validator

from ..core.book import _expand_pages
from ..seg import big_head as _big_head
from ..seg.arbiter import ARBITER_REV
from ..seg.cut_select import ckpt_fingerprint, scale_suffix


#: layout_prior 的缺省表（中心库 corpus/daizhige/，`scripts/dzg_layout.py` 产出）；工作区里没有就当关。
DEFAULT_LAYOUT = "corpus/daizhige/layout_slots.jsonl"


def _layout_path(rel: str):
    """同 `_colgold_path`：``corpus/…`` 走数据目录（#198 起整理本进中心库）。"""
    return _colgold_path(rel)


#: 逐列字数表（`col_slots`）表头必须有的来源字段（跨板块接口 2026-11-30：离线表要带版本号、记来源，换来源出新版本）
COL_SLOTS_SOURCE_KEYS = ("pack_label", "cv_version", "ref_sha256")


def col_slots_header(rel: str) -> dict:
    """逐列字数表的表头（首行 `{"_table": "col_slots", "version": …, "source": {…}}`）。没有表头、缺版本号或缺来源
    的表不收——表是离线从上一遍识字产物出的，不记来源就没法判它过没过期。"""
    import json
    p = _layout_path(rel)
    first = next((ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()), "")
    try:
        h = json.loads(first) if first else {}
    except ValueError:
        h = {}
    src = h.get("source") if isinstance(h, dict) else None
    if (not isinstance(h, dict) or h.get("_table") != "col_slots" or not str(h.get("version") or "").strip()
            or not isinstance(src, dict) or any(not str(src.get(k) or "").strip() for k in COL_SLOTS_SOURCE_KEYS)):
        raise ValueError(f"col_slots 表缺表头（首行要有 _table=col_slots、version、source.{'/'.join(COL_SLOTS_SOURCE_KEYS)}）："
                         f"{p}（用 scripts/ref_col_slots.py --table-version 重出）")
    return dict(h, version=str(h["version"]).strip())


_FP_CACHE: dict[tuple, str] = {}


def _sig(*paths) -> tuple:
    """文件签名（路径、mtime、大小）：进程内缓存按它失效——表或模型换了，长驻进程（控制台）也读新的。"""
    out = []
    for q in paths:
        st = q.stat()
        out.append((str(q), st.st_mtime_ns, st.st_size))
    return tuple(out)


def _colgold_path(rel: str):
    """相对路径按工作区解释；``corpus/…`` 走 ``corpus_path``（迁过中心库的工作区在数据目录）。"""
    from pathlib import Path
    from ..core.workspace import corpus_path, workspace_root
    p = Path(rel)
    if p.is_absolute():
        return p
    if len(p.parts) > 1 and p.parts[0] == "corpus":
        return corpus_path(str(Path(*p.parts[1:])))
    root = workspace_root()
    return (root / p) if root is not None else p


_JZ_STEP = "open_guji_cv.impl.keben.jiazhu_step"
_SEAL_INK = "open_guji_cv.impl.keben.seal_ink"
_RETIRED: dict[str, str] = {
    "jiazhu_free_split": _JZ_STEP,
    "jiazhu_step_split": _JZ_STEP,
    "seal_gap_slots_empty": _SEAL_INK,
    "seal_inkcut": _SEAL_INK,
}


ALT_CUT_REV = 2


#: `cut_repair: true` 展开的切点修整串（史記 k24–k26 书配置原值；脉经同值）：零墨缝护栏 → 零墨折线 → 换线不劈新字 →
#: 整行白 → 按连通块归属画线 → 折线贴块（`cut_blob_settle`，2026-12-01 并入，CV0 同意缺省开）。见各参数注。
CUT_REPAIR = {"cut_gap_guard": 0.08, "cut_free_seam": 0.35, "cut_gap_keep_glyph": True,
              "cut_white_row": 0.35, "cut_glyph_line": 0.35, "cut_blob_settle": 0.35}


class StraddleMergeParams(BaseModel):
    """`RowSegmentParams.straddle_merge` 的判据（朱楓林集 01 册实测，见 `straddle_pairs`）。"""
    band_w: float = 0.2
    """界行两侧各量多宽（×列宽 ref_w）。"""
    band_min: float = 0.28
    outer_max: float = 0.08
    """离界行 0.45–0.85 列宽那两条（两列各自的字身位置）的墨比都 ≤ 它。骑线字只占界行两侧，两列本来的字位是空的（朱楓林集 5 册
    卷端 38 格全是 0.00–0.01）；界行上一团墨污、两旁是正常字时（05 册 47 页「于」「剥」之间）这两条有字身（0.44／0.18）。"""
    min_col_w: float = 0.8
    """两列的文字带（`content_x`）都至少这么宽（×ref_w）才看。列窗认错、一列劈成两窄列时（朱楓林集 04 册 23 页 93、69px，ref_w 147），
    劈线穿过字中间，两条都满墨，整列误认骑线；正常列 ≥0.9。"""
    """界行左右两条的墨比都 ≥ 它才算骑线。朱楓林集 01 册：骑线字 8 格 0.33–0.50，其余有字格对最高 0.23（列首／列尾格框线行已剔）。"""


#: `RowSegmentParams` 序列化去键表（缺省关的开关不进 dump，没开的书 `params_hash` 与加这些字段之前（v0.4.5）逐位相同，
#: 冻结册升 cv 版本不会被判成「参数变了」报警（D 10-19）；开着时照常进指纹）。
#: 值为假就去键，值是连带一起去掉的键（指纹、版本号一类只在开关开着时才有的）。
_DROP_IF_OFF: dict[str, tuple[str, ...]] = {
    "roster_seal_despeckle": (), "roster_seal_despeckle_near": (), "roster_seal_trim_extra": (), "roster_top_dash": (), "roster_em": (),
    "roster_title_anchor": (), "cover_tpl_dp": (), "layout_prior": ("layout_fingerprint",), "layout_slots_grow": (), "layout_gap_cols_empty": (),
    "layout_title_fit": (), "jiazhu_dense_rows": (), "roster_cols": (), "roster_grid_slots": (), "jiazhu_single_head": (),
    "jiazhu_half_a": (), "nested_note_split": (), "layout_off_pages": (), "big_head": (), "alt_nojz": (), "alt_cuts": ("alt_cuts_fingerprint",),
    "col_slots": ("col_slots_fingerprint", "col_slots_version"), "head_frag_fold": (),
    "layout_off_tol": (), "layout_off_always": (),
    "boundary_net": ("boundary_net_p",), "boundary_net_swap": (), "snap_cut": (),
    "cut_gap_guard": (), "cut_free_seam": (), "cut_gap_keep_glyph": (), "cut_white_row": (),
    "cut_glyph_line": (), "adopt_rel": (), "cut_blob_settle": (), "jiazhu_edge_trim": (), "page_map_overrides": (),
    "use_dzg_runs_spec": (), "end_cell_fix": (), "col_varpitch": (),
    "jiazhu_seam_median": (),
}
#: 缺省开的开关：开着不进 dump。
_DROP_IF_ON = ("layout_tail_empty", "page_map_expect",
               # 2026-12-21 改缺省开：开着不进 dump／指纹（指纹随之变，不登 code_equiv）；写 false 才进 dump，重建参数不落回缺省开
               "no_table_raise_guard", "roster_title_dp",
               # 2026-12-26 改缺省开（CV0 定，配 seed_admit_altcut.model_ref_only_pass 沿用主切法 match_ref 放行）：开着不进 dump／指纹
               "alt_cells_first",
               # 2027-01-01 改缺省开：指纹靠下面无条件记的 arbiter_rev 变（各书从 row_segment 起过期）；写 false 才进 dump
               "arbiter")
#: 等于缺省值就去键。
_DROP_IF_DEFAULT: dict[str, object] = {
    "jiazhu_pair_wide_aspect": 0.0, "nested_pair_gate": 0.0, "jiazhu_cut_cost": 0.0, "row_pitch": "uniform",
    "frame_edge_near": 0.2, "cut_judge_scale": 1.0, "jiazhu_span_t": 0.75,
    "body_slots_tol": 0.55, "grid_end_regrow": 60, "manual_nogeom": "refuse", "manual_repage": "refuse",
}
#: 退役后的高格／矮格硬否决与页周期对账内部阈值常量（原 RowSegmentParams.*，开关清理 Stage 2-C）。
TALL_CELL_VETO = 1.55
SHORT_CELL_VETO = 0.55
PERIOD_FRAME_CHECK = 0.12
#: 退役后的夹注缝吸附容差常量（原 RowSegmentParams.jiazhu_seam_snap，开关清理批 4）。
JIAZHU_SEAM_SNAP = 0.10
#: 退役后的大字头并格内部阈值常量（原 RowSegmentParams.big_head_max_rows / big_head_min_w，开关清理批 6A）。
BIG_HEAD_MAX_ROWS = 2.2
BIG_HEAD_MIN_W = 0.55
#: 退役后的卷首页题列字形模板 DP 内部阈值常量（原 RowSegmentParams.cover_tpl_*，开关清理批 6A）。
_COVER_TPL_DEFAULTS: dict[str, object] = {
    "cols": 5,                  # 只做卷首叶前几列（大字题名／撰注者列）
    "head": "欽定四庫全書",     # 卷首叶页型：参校本该页某列整列以此开头（参校本半叶头）
    "clean_pitch": 1.45,        # 列内墨跨度/字数 > 此 × em ＝ 干净稀疏列，不用
    "max_cost": 0.85,           # 平均窗代价上限，超了退回原切法
    "max_cell_cost": 0.95,      # 单字窗代价上限
    "head_cap": 1.4,            # 首尾格高上限 / em
    "max_out": 0.25,            # 首窗之上／末窗之下「字的笔画块」墨量占比上限（只对 ≥8 字列用）
    "max_bar": 8.0,             # 细长竖条连通块高度上限 / em（版框／界行残条，0＝不查）
    "shift_margin": 0.03,       # 邻列参校字串平均代价比本列低这么多＝参校本错了一列，不用
    "gain": 0.05,               # DP 平均窗代价比格网切的低这么多才换
}


#: 退役后的二值门槛／判空／抬头／夹注／折线切分／底框线常量（开关清理批 7，原 RowSegmentParams 字段）。
INK_THRESHOLD = 128             # 二值门槛：灰度 < 此值算墨
MIN_INK_RATIO = 0.01            # 格内墨占比（裁紧前的格框上算）低于此判空白格
RAISE_TOL = 2.0                 # 格顶高出 border_top 超过这么多像素记 Cell.raised（抬头格）
DETECT_JIAZHU = True            # 认雙行小注段并拆 a/b（关了整列按正文切）
SEAM_BAND = 20                  # 折线切分走廊半宽；0 = 关（seg/seam.py）
DETECT_BOTTOM_BAR = True        # 列里还躺着下版框线时下界改用它（row_boundaries.find_bottom_frame_bar）
JIAZHU_SEAM_PRIOR = 0.0         # 夹注缝列先验容差（0＝关，原缺省）
JIAZHU_TAIL_WIDEN = 0.0         # 单字尾 a 格左缘放宽（0＝关，原缺省）


class RowSegmentParams(BaseModel):
    n_body_slots: int | None = None      # None = Book.chars_per_line
    n_raised: int = 0                    # 抬头多出的格数；版式先验，raised 不自动推
    cut_judge: str = "unet_f64"          # 候选池裁判：unet_f64（双精度、跨 CPU 逐位一致；2026-11-18 起缺省，A22 开关收敛 11-13 定）| unet（单精度，seg/cut_select.py，2026-09-14 起现役）| rule（只用旧规则）
    #                                      | unet_f64：同一判官双精度前向＋双精度缩放，跨 CPU 逐位一致（S9，慢约 4 倍，改产物）
    judge_fingerprint: str = ""          # 裁判权重指纹，自动填（进 Step 指纹：换权重 → Step3 产物自动 stale）
    #: **判官画布缩放上限**（2026-11-18，《脉经》MJ，`seg/cut_select.scale_suffix`）：判官窗口缩到不超过这么多倍才进 U-Net。
    #: 字比判官训练集（字高≈110px）大的书判官会失灵（脉经字高≈156px，escalate 76%），脉经取 0.7。只改判官看到的画布。
    #: 书级参数；1.0＝关（缺省，不进参数哈希；seg check 的 cut_through 同用）。白底靠册配置 ink（cv #1650）。
    cut_judge_scale: float = 1.0
    #: **职名页分支**（overview#450，S4，2026-10-06）：列在这里的页不走固定格数 DP，改走
    #: `impl/keben/roster_segment`（不定字数、二维递归切）。默认空 = 关，别的书别的页产物逐字节不变。
    #: 只在册配置里点名开（`params: {row_segment: {roster_pages: ["89-132"]}}`），不自动判页型——
    #: 闸1 判不出职名页（见 row_segment_gate 模块头 L0u 一节），点名是人定的。
    roster_pages: list[int | str] = []
    #: **按列的职名列**（2026-11-19，《脉经》）：`{页: [列号…]}`，点名的列走职名页分支（不定字数、不定字高），
    #: 本页其余列照正文切。正文页里夹一两列职名（《脉经》各卷卷端「朝散大夫……臣林億等類次」25 字挤在 20 格的列里）时用；
    #: 整页都是职名用 `roster_pages`。册配置里写 `page_kinds: {roster_cols: {11: [2]}}`（`core/page_kinds.py` 翻成本参数）。
    #: 只有一两列量不出全页「臣」行，字形库细切（`roster_glyph_refine`）改把整列当官衔区。缺省空，空时不进参数 dump。
    roster_cols: dict[int, list[int | str]] = {}
    #: **职名列按格网位置编号**（Sheldon 2026-11-19，ZM 转；殿本 vol01 职名页 87–130）：职名分支切出的字不再按字连续编号，
    #: 改按格网位置编——列首、字间空着的格都占号（`impl/keben/roster_segment.grid_slots`）：大字按版框内 `chars_per_line`
    #: 等分的格；雙行小字一格一字的按格网，比格密的（vol01 p88）按本段字距，左行比右行低一字就从下一号起。号严格递增、
    #: 尽量不超过格数；字比格多收不回的列打 `roster_slot_overflow`。只套书职名实现有 `grid_slots` 的书生效（史記写本没有）。
    #: False（缺省）＝照旧按字连续编号，产物逐字节不变、不进参数 dump。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只对套书职名实现有 `grid_slots` 的书生效（殿本 keben roster；史記写本 wenben 没有），按殿本职名页的格网号编；放殿本（keben 套书）书层，别的套书开了无效。**
    roster_grid_slots: bool = False
    #: **职名页密排段按本书字形库重切**（overview#450，2026-10-07，`impl/keben/roster_glyph`）：
    #: 压扁粘连字几何上数不准字数，拿库里刻例比相似度定切法。默认关；开了才读库、才填指纹。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：要读本书字形库（glyph.db），开了才读库、才填指纹；字形库因书而异，未建库的书开了无意义，按书层开（殿本职名页）。**
    roster_glyph_refine: bool = False
    roster_glyph_db: str = ""            # 空 = 工作区 output/glyph.db（core.workspace.glyph_db_path）
    roster_glyph_fingerprint: str = ""   # 库内容指纹，开关开着时自动填；soft：库变只记漂移不判过期（同 glyph_match）
    #: 本册格级钉子（manual-cells）的内容指纹，有钉子时 `book_params` 自动填；soft：钉子推了只报漂移（`guji status` 的 drift），
    #: 不判过期——钉子生效要交单从 row_segment 重跑涉及页（A22 F1 方案 A，2026-11-10）
    manual_cells_fingerprint: str = ""
    #: 并行时单 worker 的内存预算（GB，只管开几个进程；`core/parallel.effective_jobs`）。None＝按 parallel 登记值（缺省 1.5）／环境变量。
    #: 大页书（全唐文约 4 GB）在书层 `params.row_segment.mem_gb: 4` 保住；执行机多书混跑，所以不靠环境变量。path_params：不进指纹。
    #: 只调大不调小，除非实测单 worker 峰值（perf 的 peak_rss_mb）：填太小会并行过多 OOM（CV4 12-08）。
    mem_gb: float | None = None
    straddle_merge: StraddleMergeParams | None = None
    """骑线字合一格（CV2 2026-11-28，朱楓林集 MBJ 报）：卷端「新安」「裔孫」写在两列之间的界行上（界行在此断开），
    照界行切每字劈成左右两半。开了（写 `{}` 用缺省判据）就按 `straddle_pairs` 认出这种格对，合成一格放进右列（先读的那列）
    对应格位、左列那格记空（`_apply_straddle`，用户 11-27 定）；Step4 在原图上裁整字字块。人定的列不动。缺省 None＝关，不进 dump。"""
    #: 职名页按整理本字数重切（史記文淵閣本，`books/shiji_wyg/roster_segment.refit_column`）：殆知阁源记录目录
    #: （放 0243.jsonl 等，如 `daizhige`）与页钉位表（语料目录下的名字，同 align_ref.page_pins）。两个都给才开；只有实现了 `page_ref_lines` 的套书用得上，
    #: 殿本的职名页实现不认，关时产物逐字节不变。
    roster_ref_corpus: str = ""
    roster_ref_pins: str = ""            # 职名页按整理本重切的页钉位表（语料目录下的名字），与 roster_ref_corpus 都给才开
    roster_ref_fingerprint: str = ""     # 两个文件的内容指纹，开着时自动填
    #: **大印下的卷端标题列去印点后照样按整理本字数切**（史記文淵閣本 2026-11-02）：卷首页大印压着卷题、撰者行，
    #: 原先这些列整列不改（印泥斑点按字数重切会被切成字），格网乱切、机器给不出字，01–10 册约 220 格送审。
    #: 印泥在二值图上是细碎墨点，字是成片笔画：列图墨先做 k×k 开运算（k＝本值，像素），留下的墨就是字，
    #: 再走职名分支按整理本字数切，印里的块不再丢。0＝关（原样不改，产物逐字节不变）。只对 `header_cols` 认得的列生效。
    roster_seal_despeckle: int = 0
    #: 去印点时字的零碎笔画「离主干多近算字」的半径（占列宽比例），按页按列点名：`{页: {列: 比例}}`，没点名的列照旧 0.15。
    #: 字右半的细笔画离左边主干超过 0.15 列宽就被当印泥抹掉（史記 19／23／25／29 册 p2 第 3 列「撰」右半「巽」被削，
    #: 框只剩左半）；点名放到 0.3 能留住。**不做成整书统一值**：印泥重的列放大半径会把印泥点并进字框（02 册 p2 c4、19 册 p2 c2 实测框被噪点撑大）。
    #: 空（缺省）＝不改，不进参数 dump、产物逐字节不变。只在 `roster_seal_despeckle` 开着时有用。
    roster_seal_despeckle_near: dict[int, dict[int, float]] = {}
    #: **去印点列多切的残点格先去掉**（史記文淵閣本 2026-11-03）：格数比整理本字数多、多出不超过本值时，去掉墨最少的
    #: 那几格（须都不到全列格墨中位的一半，否则不动）再过闸；02/04/06 册 p2「漢太史令司馬遷撰」8 字切成 9–12 格。
    #: 0（缺省）＝不去，产物逐字节不变、不进参数 dump。只在 `roster_seal_despeckle` 开着时有用。
    roster_seal_trim_extra: int = 0
    #: **题列顶上的断续版框残渣抹掉**（史記文淵閣本 2026-11-02，目錄页题列）：目錄页的上版框是双线、内线断续，
    #: 列图顶端（y≈15–21）留一小截（实测 13×6），与首字隔 20 行空白，`header_cols` 走职名分支时被并进首字，
    #: 整列格位上移（p87 c2「史記卷十一」首格 y0 落在残渣上，5 格全偏，机器读成「中禽蜚全一」）。
    #: True＝职名分支准备墨时多抹列图上端 5% 内、高 ≤ 8 行、与下块墨隔 ≥ 12 行的第一块墨。只套书实现了 `top_dash` 的
    #: 书（史記 books/shiji_wyg）用得上；False（缺省）＝不抹，产物逐字节不变，也不进参数 dump。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只有 wenben 套书职名实现（史記文渊阁写本）有 `top_dash` 参数；keben 套书的 segment_roster_page 没有，开了直接 TypeError（殿本职名页实测）。放文渊阁组层（已开）。**
    roster_top_dash: bool = False
    #: **题名列按字形期望高 DP 重切**（后汉书文淵閣本册09 卷首「後漢書卷三十六」，CV2 2026-12-15，WYG 第2批点检：「書」被劈成「聿｜日」，
    #: 块数对字数但切线落在字内）：整理本这一列是单段普通字、块数＝字数（又不是 dense_guess）时，按整理本字数全列 DP 重切
    #: （切线处行墨低＋块高偏离字形期望的平方罚，「一二三十」期望矮），新切法代价比现切法低 15% 才采用。只对走职名分支且给了整理本的列生效。
    #: **题名列按列生效**（2026-12-15 起，同一开关）：开着时，卷端题名列的认法放宽（`header_cols(loose)`）——卷末「卷N考證」题、
    #: 「志第一律歴上」「列傳第六十六循吏」这类篇名后接题材的行、不跟在卷题后的单独篇名行也按列走职名分支（不用写 `page_kinds.roster`，
    #: 后者会整页只切题名、丢正文）；新认的列只在格网切的格数≠整理本字数时才换。题名列切出的格数≠整理本字数时，重切一次不丢
    #: 「落在印里的块」（印章定位框过大会把整列题名当印文丢光），恰好＝字数才采用。要整理本（`roster_ref_corpus`＋`roster_ref_pins`），
    #: 书层 `roster_title_anchor` 写书名正则（后汉书「後漢書」，汉书「前漢書」）。
    #: 缺省关，关时不进参数 dump、产物逐字节不变。
    roster_title_dp: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: 职名分支的字身 em 固定值（px，0＝按本页孤立大字量）。版首混合页（汉书每册 p2：右 5 列题名、左边正文）只点名几列走职名分支时，
    #: 全页量 em 会量错（列 1、2、5 切出 0 格），题名字号＝格高，写 period 近似值。只在 `roster_cols` 点名的列用。缺省 0 不进参数 dump。
    roster_em: float = 0.0
    #: **卷题锚点的书名一段**（写本组共用实现 `impl/wenben`，CV2 2026-11-29）：正则片段，卷端标题列按参校本整列为
    #: 「<书名>卷N」认（`roster_segment.header_cols`），`header_ref_flag` 的题列套语也按它认「<书名>卷N」。
    #: 如汉书写 `前漢書`。空（缺省）＝史記的写法（锚点 `史[記訖紀][卷巻]N`、套语 `史記卷N`），产物逐字节不变、不进参数 dump。
    #: 书独有的数据，组配置里不许写（`core/book_config.FORBIDDEN_GROUP_PARAMS`）。
    roster_title_anchor: str = ""
    #: **卷首页题列字形模板 DP**（WYG P0-D，2026-12，`impl/wenben/tpl_dp`、`_cover_tpl`）：卷首叶（参校本有「欽定四庫全書」题列）前若干列
    #: 若压着印泥（与印章产物的框相交）、参校本字串已知，格网切会把印泥当字、字切碎并格；开了就按参校字在字形库里的模板
    #: 在列 y 轴上做 DP（窗数＝字数）改切这些列。守卫阈值收成模块常量 `_COVER_TPL_DEFAULTS`。
    #: 要整理本（`roster_ref_corpus`／`roster_ref_pins`）与字形库（`roster_glyph_db`，空＝工作区库；指纹自动填）。缺省关、不进参数 dump。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：卷首题列 DP：要参校本（整理本）与字形库做模板，没有参校本的书开了无输入；放文渊阁组层（已开），别的书没有参校本。**
    cover_tpl_dp: bool = False
    @model_validator(mode="before")
    @classmethod
    def _retired_switches(cls, data):
        """搬进书级代码的旧开关（`_RETIRED`）：读进来就丢掉；写着 true 而本工作区书级代码没接手就报错。"""
        if not isinstance(data, dict) or not any(k in data for k in _RETIRED):
            return data
        on = [k for k in _RETIRED if data.get(k)]
        if on:
            from ..core.seg_set import _book_code
            bc = _book_code()
            have = bc.overrides if bc is not None else {}
            miss = [k for k in on if _RETIRED[k] not in have]
            if miss:
                mods = sorted({_RETIRED[k].rsplit(".", 1)[1] for k in miss})
                raise ValueError(f"row_segment 开关 {miss} 已搬进书级代码（cv 2026-11-10）：本工作区 code/ 要覆盖 "
                                 f"{['keben.' + m for m in mods]}（史記升到书仓 k2 起），或者从书配置删掉这几行")
        return {k: v for k, v in data.items() if k not in _RETIRED}

    #: **逐列格位先验**（2026-10-19，`doc/research/切分现状梳理与新方向-2026-10-19.md` §六）：逐列格位表的路径
    #: （`scripts/dzg_layout.py` 由 daizhige 逐列本生成；相对工作区根或绝对路径）。空 = 关，关时产物逐字节不变。
    #: 开了以后，表里有的列（带任何人裁的列不碰——人裁按格号记，抬头级数一改格号就错位）：①抬头级数按表定
    #: （覆盖闸的 hint）；②DP 逐格软罚分——表说有字的格切成空、表说空的格切出字都付代价（`row_boundaries.slot_mask`）；
    #: ③两半都有字的夹注格走 `forced_jiazhu`、正文格走 `forced_main`；只有一半有字的
    #: 夹注格（段尾奇数字、行内空格）不强制，交给现有判据与段端收编。殿本十册离线：普通正文页逐格全对 95.76% → 98.51%，劈字 19 → 0，
    #: 改坏 4 列。只对有逐列本的书有意义。2026-10-22 起缺省开（Sheldon：开关默认开、不再每册设）：缺省路径
    #: `DEFAULT_LAYOUT` 在本工作区不存在（没有逐列本的书）就当关；书 yaml 写了别的路径而表不存在照旧报错。
    #: 要关：书 yaml `params: {row_segment: {layout_prior: ""}}`。
    #: **按页关格位表**（2026-12-15 CV2，汉书 13/11/06：整册去表有的页变好、有的页变差〔06 整册去表 419→832〕）：列在这里的页码不套逐列格位表
    #: （该页纯几何切、不带 slot_mask／forced_jiazhu，与表里没有这一页同），别的页照旧。册层 yaml 写，页码是本册页号。空＝关（缺省，不进参数哈希，关时逐字节不变）。
    layout_off_pages: list[int] = []
    #: **无表列的抬头余量自检**（2026-12-16 CV2，三国志14 p72/136 等去表页，GUJI-792）：没有格位表的列，抬头级数取闸的 `n_raised_hint`（墨跨度装得下几个字），
    #: 版面字距比页周期略大的整页（21 字列量成 22）会多给一个抬头格，DP 把中间某个字劈成两格（首格编 -1、「作」被劈成 60px＋95px）。
    #: 开着：这种列再按 `n_raised`（页级参数）切一遍，抬头版切出的「矮碎格」（高 < 0.6 个周期）比不抬头版多、且不抬头版没有劈字／挤字更多时取不抬头版，打旗
    #: `no_table_raise_off`。只动无表列；真抬头列（抬头版没有矮碎格）不动。缺省关，不进参数哈希。
    no_table_raise_guard: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    layout_prior: str = DEFAULT_LAYOUT
    layout_fingerprint: str = ""         # 表内容 sha，开关开着时自动填（表一改 → Step3 判过期）
    #: **启用殆知阁无损格位细节（`half_a`/`half_b`/`runs_spec`）**（Stage 2，缺省关）：
    #: 保留小注半格左右侧别（`half_a_notes`/`half_b_notes`），密排小注按精确 `(n_a, n_b)` 切分（`note_run_counts`）。
    #: False（缺省）＝不进参数 dump、缓存与产物逐字节不变。
    use_dzg_runs_spec: bool = False
    #: **格位表的格数大于版式行数时按表放宽**（2026-11-02，史記文淵閣本）：`n_body_slots` 取自 `chars_per_line`（21），
    #: 但雙行小注的列常排 22–24 行（小字行距比大字小），逐列格位表（daizhige）按实际行数记 22–24 个格位；
    #: 切分被卡在 21 格，最末几格被并成一个超高格，字整列少读（史記 01–10 册正文待审里约 140 格因此没有整理本字）。
    #: 开着时命中表的列 `n_body_slots` 取 max(原值, 表里最大格位)。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：要逐列格位表（daizhige 整理本字数表）才起作用，表是文渊阁（史記、汉书）才有；放文渊阁组层（已开）。**
    layout_slots_grow: bool = False
    #: **表里本页两列之间缺的列当整列空**（2026-11-03，史記文淵閣本）：表只记有字的列；缺省只把本页最后一列表行
    #: 之后的列当整列空（卷末空列）。史記卷末叶的卷尾题另占末列、表里有，正文与卷尾题之间的空列就成了「夹在中间、
    #: 表里没有」，被当「无表」照墨切，压在上面的大印印泥切成一串字（vol05 p85、vol08 p119，整理本全无字，
    #: 第 3 轮待审 34 格）。开着时这种列给「整列空」表行，列端记空（`_blank_frame_junk`）按越界墨／印框记空。
    #: 只在表确是逐页按整理本全列生成（缺列＝整理本这列没字）的书开。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：同 layout_slots_grow：要逐列格位表；放文渊阁组层（已开）。**
    layout_gap_cols_empty: bool = False
    #: **表外的末几列不当整列空**（2026-11-03，全唐文）：缺省把本页最后一列表行之后的列当卷末整列空。全唐文的表
    #: （guji-manager make_qtw_layout.py）由现切分＋参照字数生成，空列已明写 `slots: []`；字数配不上的列只是不出行，
    #: 落在页末就被当整列空，满列 22 字全按「违表」打分、DP 被掩码推着走，格高忽高忽矮（15p123 c8 一格 314、
    #: 上下两格 143/139；r6 全书 143 列、2,283 字）。关掉时这种列照「无表」切。只在表明写空列的书关。
    #: 书级开关；True＝开（缺省，不进参数哈希）。
    layout_tail_empty: bool = True
    #: **书名列按本列字距排格网**（2026-11-08，殿本 A22，Sheldon 定书名列专修）：格位表说这一列是「书名＋双行小注」
    #: （表的格连成一段、小注／半格在段尾，`_title_run`），书名大字与小注行常不落整页格网——vol88 p129 c9 十二行只占
    #: 10.5 格（行距 ≈0.87 格），DP 与等距格网都劈字、小注首行没拆。开着时多出一张候选：按本列墨的起止把表的那一段
    #: 等分（本列字距），段前段后照页级格高排，格线就近落缝（`_title_fit_bounds`）；照常打分，只在坏格数严格更少时胜出。
    #: 书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：针对殿本小注书名大字（表的格连成一段），只在坏格数严格更少时胜出，别的书未量；放殿本（keben）书层，不缺省开。**
    layout_title_fit: bool = False
    #: **雙行小注密排分行**（2026-12-03 CV2，脉经；要 `jiazhu_rows`）：少数密排小注小字只有大字格距的 0.5–0.9，一段每行字数
    #: 多于段占的大字格数（脉经册 1 p13 c5／c8／c11、p15 c5）。开了就对每个雙行小注段两行一起判（`jiazhu_split.dense_rows`）：
    #: 按大字格数切得规整（切线不压墨、格高都在均高 ±12% 内）＝与大字同距，照旧；不同距才在密排字距对应的字数里挑代价
    #: 最小的，另一行跟着按密排切（字数 ±1）。切过的列照旧挂列旗 `jiazhu_row_split+N`、段后格号顺延。开着时不再调书级
    #: `jiazhu_step.row_split`（脉经书仓原钩子没有「照旧」这个候选，人核过的 8 列错 7 列）。书级开关；False＝关（缺省，不进参数哈希）。
    jiazhu_dense_rows: bool = False  # 缺省关（12-21 曾缺省开，12-22 退回：史記 42:93:4「神農」、朱楓林集 01:9:6 正常小注被多切一行）；密排小注的书在书层写 true
    #: 整列人钉没记列图几何底（`column_basis.geom`）时重切怎么办：refuse（缺省）＝拒切本页并列出（书／页／列）清单；allow＝照原坐标套（旧行为，列图变了钉框会在页面上漂）。
    #: 起因：史記 19／23／25／29 册 p2 的 7 条老钉重切后漂 6–35px（2026-12-06）。补 geom 用 `scripts/pins_geom_backfill.py`（不自动补）。
    manual_nogeom: str = "refuse"
    #: 整列人钉写入时的页图宽（`geom.page_w`）与现行页图宽不一样＝这页的页图重裁过（拆页中缝／外侧框扩边，2026-12-22 汉书 23、13 的 57 个半叶）：
    #: 钉子的页坐标和现行页图不在同一个坐标系，裁掉的那一侧差多少列宽从钉子里看不出来，换算会把钉子平移约一列宽、换算后常常还落在同号窗内
    #: （汉书 23 p6、13 p33 漏拦）。refuse（缺省）＝拒切本页并列出 书:页:列，须按新页图迁钉（geom 平移到新图、列号改过去）；
    #: allow＝照旧换算（只在确认钉子仍准、或临时重放对照时用）。缺省等于旧代码时不进参数哈希。
    manual_repage: str = "refuse"
    #: 原 `jiazhu_free_split`（雙行小注两行字数可不等）、`jiazhu_step_split`（雙行小注逐步切）两个书级开关 2026-11-10
    #: 搬进书级代码：缺省实现 `impl/keben/jiazhu_step`（什么都不做），史記书仓 `code/jiazhu_step.py` 覆盖。见 `_RETIRED`。
    #: **一行就完的雙行小注**（2026-11-04，全唐文）：「闕一字」这类小注头一行「字｜闕」并排、第二行只有右半「一」，
    #: 夹注判据要连着两行量得出缝，整段落空，两字挤进一个整宽正文格（r9b 字形线退回 8 格）。开了就补认这种段
    #: （`jiazhu_split.single_row_heads`）。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：要本书书仓 code/ 覆盖 keben.row_hooks 给出 jiazhu_heads，只全唐文（seg_set: quantangwen）有；放全唐文书层。**
    jiazhu_single_head: bool = False
    #: **只有右半的夹注格整字发右半**（2026-11-05，全唐文 S3）：格位表 `half`（只有右半有字）的格一律发 `jiazhu_a`，
    #: 左缘放宽到压着右半的连通块最左；段尾奇数字居中跨缝时不再被缝劈开、也不再按墨多发成左半（012:186:9:11「篇」、
    #: 013:147:8:21「二」）。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：要本书书仓 code/ 覆盖 keben.row_hooks 给出 half_a_left，只全唐文有；放全唐文书层。**
    jiazhu_half_a: bool = False
    #: **行距是否按等距格网强制**（2026-11-03，史記文淵閣本）：`uniform`（缺省，殿本：格高一致强制，等距格网坏格不多于
    #: 别的格网就取它，1.44 #852）／`free`（写本：字距随手写，等距格网只作候选之一、与表格网／闸格网／无先验格网按
    #: 坏格、劈字、格高不匀、穿字一起比，不优先）。史記开 uniform 时，高字（「者」「陽」）下半截被等距格线切给下一格，
    #: 下一格的字块带着上字的笔画碎片（用户 2026-11-03 人审表）。大印下的列仍取等距格网（`_under_stain`，与本开关无关）。
    #: 书级；`uniform`＝缺省，不进参数哈希。
    row_pitch: Literal["uniform", "free"] = "uniform"
    #: **无先验格网（`layout_off`）的违表容差**（2026-11-26，CV2；全唐文 060:3:3）：格位表与图对不上时（表 22 格、列里 14 字加空白），
    #: 无先验格网的违表格数天然多，原先要「违表＋劈字」严格不多于按表的格网才选得上——刀刃：版面换三段竖线后 period 206→205，
    #: 按表格网少违一格（7 对 8），无先验格网落选，下半格线错位多出空格。开着时：无先验格网违表＋劈字不多于中选格网 `layout_off_tol`
    #: 格以内、且劈字、格高不匀、穿字（逐项按序比）严格更好，就改取它。书级；0＝关（缺省，不进参数哈希）。
    layout_off_tol: int = 0
    #: **无先验格网总出场**（2026-11-27，CV2；全唐文开 `border_detect.vline_track` 后）：缺省只有现有候选格网个个都劈字
    #: （`_split_chars` ≥1）时才试无先验格网（`layout_off`）。劈字只数高 0.3–1.5 格的连通体，多块拼成的字（碑、百、於）被按表
    #: 多切一格数不出来，竖线跟踪让 period 动 1–3px 后按表格网劈字数掉到 0，无先验格网连出场都没有（039 31:9、055 49:1、
    #: 067 64:6）。开时总试，出场后仍按原条件（字数比表少、格高不更不匀）入候选，选不选照旧按打分（配 `layout_off_tol`）。
    #: 书级；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全唐文竖线跟踪后 period 动 1–3px 才需要，针对全唐文版式，别的书未量；放全唐文书层。**
    layout_off_always: bool = False
    #: **列端框线格的贴框距离**（2026-11-27，CV2；全唐文开 `border_detect.vline_track` 后）：列端格「只有版框线」
    #: （`seg/profile.frame_only_edge_cells`）要求格里的墨全落在离上／下版框线这么多格高以内。全唐文上框粗条下隔 25–40px
    #: 一道细线，列图上细线离 border_top 正在 0.2 格高（约 40px）的刀刃上：竖线跟踪让 period 动 1–3px，046 47:4、55:7、
    #: 57:2、80:1 等首格细线就从「记空」翻成「字」（frame_line 字进 char_index）。书级；0.2＝缺省（不进参数哈希）。
    frame_edge_near: float = 0.2
    #: **字间界线判官**（2026-11-26，CV2；`impl/keben/boundary_net`）：`models/<名>/model.pt` 的小 CNN 看切线上下各一格，判是不是两字之间；
    #: 挑定格网后、终切前，只重排「上下都是正文字」的内部线（格数不变，现线判官分 < `boundary_net_p` 才许挪到隔着墨的另一条缝）。
    #: 治写本高字字内白缝当字缝（史記 42:66:4「而｜佗」等）。书级（模型按书训，名字带版本号）；空＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-22）：只给文渊阁写本（史記等，模型按它们训）用，缺省关。** 6d788f3 曾把它改成全局缺省开：朱楓林集（刻本）
    #: cut-2d 不开 0.9664、缺省开 0.9597（变坏 1、好转 0），脉经册 1（原本没开）变坏 3 格；写本组层写 `boundary_net: boundary_net_shiji_v1` 开。
    boundary_net: str = ""
    boundary_net_p: float = 0.05         # boundary_net：现线判官分低于此才许挪到另一条缝
    #: **判官换格**（2026-11-30，CV2；写本「一段多切一格、旁边少切一格」，史記 cut-2d 43:4 等）：开了 `boundary_net` 时，
    #: 挪线之后至多做这么多次换格——去掉一条判官分 < `boundary_net_p` 的线（并起来的格不高于 1.45 格距）、在一个高格（≥1.2 格距）里
    #: 判官分 ≥`boundary_net_swap_padd` 的行墨谷补一条，格数不变，两线之间的格号整体挪一位（`boundary_net._swap`）。0＝关（缺省）。
    boundary_net_swap: int = 0
    #: **按墨块切割量补挪格线**（2026-11-13，史記 r54 少见字页劈字，`row_boundaries.snap_by_cut`）：等距格网的格线只在 ±0.2 格内
    #: 按行墨落缝（`snap_to_gaps`），写本字距不匀、真字缝离名义格线 0.2–0.45 格又常没有干净白行，格线停在字中间（DP 格网同样）。
    #: 给个格高倍数（史記 0.4）就在格线定下后把仍劈着字（切割量 ≥0.025 格高²）的格线在 ±这么多格内挪到切割量最小处（≤原位 1/4 才挪），
    #: 格数、格号不变，首末线不动。只在挑定格网后的最终那遍切用（不影响挑格网）。书级参数；0＝关（缺省，不进参数哈希）。
    snap_cut: float = 0.0
    #: **切点白缝护栏**（2026-11-17，史記 r76 扁字收边坏，`row_boundaries._gap_guard`）：切点选定后（规则、U-Net 改选、扩池自动改选），
    #: 选中的那条不在白缝里（逐列白段 10 百分位 < 这么多格高）、候选池里另有一条在白缝里的，改用白走廊最宽的那条。
    #: 写本 U-Net 把上字底横、下字头当邻字的（「畫/一」改选到畫底横上面的 1px 缝、「靈/七」放着 20px 字缝不用走直线劈底横），
    #: Step4 跟着折线分墨，扁字一→二。只在最终那遍切用。书级参数；0＝关（缺省，不进参数哈希）。
    cut_gap_guard: float = 0.0
    #: **零墨折线候选**（2026-11-17，史記 r77 切分清零，`row_boundaries._free_seam`）：切点选定后选中那条仍劈开单字大小的连通块，
    #: 在 ±这么多格内找最省墨折线（不穿墨，或穿墨 ≤ 原线一半且不再劈那块），加进候选池并改选；只修墨大半在上格的块（上字笔画伸进下格），换线后整块归上格、别的块不换边才换。
    #: 管上字戈钩／长捺伸进下格、两字不相碰（伐/曰、城/范）。只在最终那遍切用。书级参数；0＝关（缺省，不进参数哈希）。
    cut_free_seam: float = 0.0
    #: **史記 r78 三个切点开关**（2026-11-17，`row_boundaries` 文档）：`cut_gap_keep_glyph` cut_gap_guard 换过去的线不许劈开原线没劈的字
    #: （戈钩内侧白走廊，代/或/實）；`cut_white_row`（格高倍数，史記 0.35）仍劈字时挪到 ± 这么多格内最近的整行白，护字内白缝；
    #: `straight_seam_ink`（已收成固定开）直线候选的 seam_ink 记真墨。都只在最终那遍切用。书级参数；关（缺省）不进参数哈希。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：已随 `cut_repair`（缺省开）展开为 True，实际等效缺省开，本字段不再单独改。**
    cut_gap_keep_glyph: bool = False
    cut_white_row: float = 0.0           # 仍劈字时挪到 ± 这么多格高内最近的整行白（史記 0.35）；0＝关
    #: **按连通块归属画线**（2026-11-17，史記 r79 ①类，`row_boundaries._glyph_line`）：`cut_white_row` 之后选中那条仍劈开单字大小的连通块，
    #: 被劈的块按离哪边别的墨近整块归那边，逐列取上格墨之下、下格墨之上离原线最近的 y（± 这么多格高内，不限坡度）。
    #: 上下字交错（上字捺尾伸进下格、下字点画顶进上格）。拿不准归哪边、某列上下墨重叠就不动。书级参数；0＝关（缺省，不进参数哈希）。
    cut_glyph_line: float = 0.0
    #: **切线贴块**（2026-11-30 CV2，`row_boundaries._blob_settle`）：字框微小带入上下邻字。切点修整串最后一道：直线格线定归属，
    #: 被直线劈开的小截（面积 ≤35%、上下跨 ≤0.3 格高）整块归多的那边，整块在直线一侧的墨留在那侧；现选切线不符的列逐列挪到
    #: 上格墨之下、下格墨之上（± 这么多格高内）。治折线钻进上字字内空隙（廣｜大）、切线穿过戈钩捺尾一小截。0＝关（不进参数哈希）。
    cut_blob_settle: float = 0.0
    #: **大分歧扩池候选相对门槛改选**（2026-11-18，脉经，`row_boundaries._adopt_expanded`）：现选与 U-Net 分歧 ≥ `ADOPT_REL_MIN`（1500px）、
    #: 绝对门槛（`ADOPT_DIS`/`ADOPT_INK`）没有可选的扩池候选时，取分歧 ≤ min(`ADOPT_REL_CAP`, 这么多倍×现选分歧) 的那条（不限穿墨；干净格线仍只换不穿墨的）。
    #: 字大（脉经 ≈156px）、笔画粗时，正确的 U-Net 引导缝常穿墨 20–55px、分歧几十到两百，绝对门槛全挡在外，格线切进下字头（善、黄、痛）。
    #: 只在最终那遍切用。书级参数；0＝关（缺省，不进参数哈希）。
    adopt_rel: float = 0.0
    #: **雙行小注单格判据的跨度下限**（2026-11-19 MJ，`jiazhu_split.gap_center` 的 `span_t`）：墨跨度/列距不到这么多的格不当双行小注。
    #: 缺省 0.75 是殿本标定（正文字跨度中位 0.59）；脉经字宽，正文字跨度中位 0.79、73% 过 0.75，左右结构的字（肺、脉、謂、師）
    #: 中缝一宽就被劈成 a/b，取 0.82。只影响切分（`segment_column`），交接闸的 `column_frac` 不变。书级参数；0.75＝缺省（不进参数哈希）。
    jiazhu_span_t: float = 0.75
    #: **雙行小注单格判据去边重量**（2026-11-28，CV2；全唐文开 `border_detect.vline_track` 后）：单格判据落空时上下各去掉这么多
    #: ×格高再量一次。格线相位偏几像素、上一字的字脚伸进本格顶上，整宽的字脚把中缝填死，这一格量不出缝（053 75:3「學」脚压住
    #: 「字闕」，整段小注少一格）。书级；0＝关（缺省，不进参数哈希）。
    jiazhu_edge_trim: float = 0.0
    #: **雙行小注段摘左右结构大字**（2026-11-30 CV2，脉经第 2 册，`jiazhu_split.whole_char_cells`）：段里两半各自从格顶通到格底、
    #: 中段没有横向白带的格是左右结构的正文大字（鹹、指、刺、脉），不是并排两小字，从段里摘掉按整格切。2026-11-30 起缺省开（CV2 切字开关盘点）；
    #: 书层写 false 关（关时不进参数哈希）；套书 `segment_column` 没这个参数时缺省开当关，书层显式写 true 才报错。
    jiazhu_pair_check: bool = True
    #: **「摘左右结构大字」不摘扁格**（2026-12-10 CV2，全唐文 069:20:1:6「字｜闕」等并排两小字被当整字摘出段、挤成一格）：
    #: 格内墨框宽高比不小于它的，`jiazhu_pair_check` 不当左右结构整字（整字近方，宽高比 ≤1.33；并排两小字 ≥1.5）。
    #: 书级；0＝关（缺省，不进参数哈希），建议 1.5。
    jiazhu_pair_wide_aspect: float = 0.0
    #: **格类型分类器当雙行小注段判据的第二意见**（2026-11-30 CV2，Q3；`impl/keben/jiazhu_net`）：`models/<名>/model.pt` 的小 CNN 看一格
    #: （上下各带半格），判「大字／並排两小字／只有右半有字」。判据没认出、分类器认定並排两小字的格并进段（孤格小注、缝被字脚填死的行）；
    #: 判据认下、分类器认定大字的格从段里摘掉（左右结构大字肺、脉、神），段端收编也不收；段尾下一格认定只有右半的收成段尾单字。
    #: 书级；空＝关（缺省，不进参数哈希、不调模型）。
    jiazhu_net: str = "jiazhu_net_v3"
    #: **整宽并格的规则门**（2026-12-04 CV2，脉经第 2 册 72:7:9「寄｜一」；`jiazhu_net.nested_pair_gate`）：分类器判「並排两小字」到了这个把握
    #: （缺省 0＝关；建议 0.5，低于放行线 0.9）、且整宽格里墨的竖向投影中段有 ≥3% 格宽的整列空缝、缝两侧各有 ≥8% 的墨时，也把它并进
    #: 雙行小注段（单格判据量不出缝：一侧只有一横之类的稀疏小字）。要同时开着 `jiazhu_net`。书级；0＝关（缺省，不进参数哈希，关时逐字节不变）。
    nested_pair_gate: float = 0.0
    #: **夹注连通块切割代价权重**（2026-12-21 随 6d788f3 带进、无开关；2026-12-22 CV2 补键并缺省关）：>0（建议 0.25）时，雙行夹注沿 2D 竖缝分左右后，
    #: 每侧选横切线再叠「切线劈开的连通墨块量」代价，防切线落进字身内白缝。**缺省 0＝关**：后汉书09:50:2:20b「滅」（切线 2178→2251 落进字中白缝、框顶被削）、
    #: 康熙03 59:3:17a「韻」（1464→1482）两处真退步；后汉书09（1488 列）、三国志03（1734 列）只此一处边内收≥6px、无可见好处。竖缝本身（find_vertical_seam）保留。0＝关、不进参数 dump。
    jiazhu_cut_cost: float = 0.0
    #: **嵌套小注并格**（2026-12-04 CV2，脉经第 2 册 69:5、74:10、75:3；`impl/keben/jiazhu_split.nested_find`）：整宽 char 格里装了 ≥3 个半尺寸小字
    #: （2×2，或一侧一个、另一侧上下叠两个，常见「一作某」「一本某」段尾），基线当一个整字没拆。开了就拆成 jiazhu_a（右）／jiazhu_b（左）半格、
    #: 两侧各自分行（复用 row_split 的发格，格数 +1，后面格号顺延）。几何判据（竖缝＋每侧横缝＋每块都小）再要分类器判「大字」≤0.95 才收，
    #: 所以要 `jiazhu_net` 开着（空则报错）。书级开关；False＝关（缺省，不进参数哈希，关时产物逐字节不变）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只脉经第 2 册这类「一作某」「一本某」段尾嵌套小注的书开（书层）。
    #: 全唐文 cut-2d 页级复测有反例：053:104:7 本来 13 格全对，开后被拆成 14 格（真大字被当嵌套小注），col_exact 0.9787→0.9681；
    #: 别的书（汉书、史記）未量。要 jiazhu_net 开着。**
    nested_note_split: bool = False
    #: **字头大字并格**（2026-12-07 CV/GM1，康熙字典殿本；`seg/big_head`）：字典类刻本字头大字（及圈注的「增」、笔画数圈字）占 2 个小字行×整列宽，
    #: 不落在小字格网上，按小字格网切被劈成上下两半。开了就先在整列找大字（笔画连通块横跨中缝、去书名括线、去居中小字，原型 KX `head_detect_cc`），
    #: 再把它压住的 2–3 个整宽 char 格并成一格：kind=char、格号取最上一格、读序顺延、格旗 `big_head`，列旗 `big_head+N`（N＝并出的大字数）；
    #: 新格上下沿按墨定（不锁小字格网），被压到的邻格让位；`n_body_slots` 不变。
    #: 书级开关；False＝关（缺省，不进参数哈希，关时产物逐字节不变）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只康熙字典（大字头并格）用；别的书没有大字头，开了会把正常大字并格；放康熙字典书层。**
    big_head: bool = False
    #: **统一裁判**（2026-12-31 CV2，`seg/arbiter`；2027-01-01 起**缺省开**，各书不用写）：有整理本格位的列，所有候选格网用一个代价挑，
    #: 盖过现行那串改判；题署列隔着空位的分段重排字间线。没有整理本格位的正文列照旧。写本、刻本都量过，见 `doc/design/切分结构评估-2026-12-31.md` 第八节。
    arbiter: bool = True
    #: **列端吸收／补格 Rule A**（2026-12-28，WYG 晋书钉归因 `sim.py`；`seg/end_absorb.plan_end_cell_fix`）：
    #: 对无抬头、非空全为整宽 `char` 的纯正文列，首末格框外连续墨 e ∈ [0.25h, 1.3h] 时，
    #: 若 h+e+3 ≤ 1.45×字距则吸收延框；否则若 e ≥ 0.5×字距则在首格前／末格后补一格（高约 1 字距）。
    #: 晋书 177 钉撤钉实测修 13/125、弄坏 0；三国志／汉书列尾缺格 9 列同类。
    #: **缺省关（False）**：不进参数哈希，关时产物逐字节不变；
    #: 实测洁净页（全唐文／四库总目／史记／ZM 1,071 纯正文列）命中 24 列中 20 列为假阳性（19 列为 p1/p2 大印散点，1 列版框线残边；18/20 紧邻 `layout_frame_junk` 已标空之格），
    #: 仅 4 列为真修（史记 25:143:1、41:59:2/4、01:63:8）。故禁止缺省开，勿对未去印噪的 p1/p2 页开启。
    end_cell_fix: bool = False
    #: **空栏列出空格网**（2026-11-30 CV2，CV0 定做通用修法；脉经第 1 册 p8 空栏页）：弹性 DP 无解、而列图内容窗里没有字墨
    #: （最大连通墨 < `BLANK_COL_MAX_CC`×ref_w²、墨总量 < `BLANK_COL_MAX_INK`×ref_w²）的列，不报「弹性 DP 无解」，按版框上下
    #: 等分 n 格、全记空，列旗 `blank_column`。空栏页（只有界行、无字）页级字距是瞎估的（p8 估 70，真值≈158），DP 必然无解。
    #: 只改原本报错的列，其余列逐字节不变。2026-11-30 起缺省开（CV0 定；四书 cut-2d A/B 指标全同）。没写的书与写 false 的书
    #: 不进参数哈希（不过期）；书层显式写 true 才进哈希——有空栏列要重切的册写 true 让它过期。
    blank_column_grid: bool = True
    #: **末格框线列重排**（2026-12-29，SCADA 三史字块格高离群／对位串错，`seg/tail_frame.py`）：末格只框住下版框线、其余格全满、
    #: 格位表（整理本）却说末格有字的列，一定少分了一格——要么整列下滑丢了列首字，要么两字并一格（三史 66 列逐列看图全错）。
    #: 格数不变，按首末墨重排，劈字＋格高不匀不许变多；排不出更好的只打旗 `tail_frame_left`。
    #: 缺省开；没写键的书、写 false 的书不进参数哈希（不过期），书层显式写 true 才进哈希并带 `tail_frame_rev`。
    tail_frame_regrid: bool = True
    #: 空表格页（2026-12-31，SCADA 汉书对位串错，`seg/ruled_blank.py`）：整页只有画好的横格、没有字，横格线被切成一串「一」
    #: （汉书 11:175 全页 53 个假字）。横格线穿过界行连到邻列、字的横画出不了本列，据此把这种列整列记空。同页 ≥3 列才查。
    #: 缺省开；没写键的书不进指纹、不判过期。
    ruled_blank: bool = True
    #: 图和整理本错开一列（2027-01-01，SCADA 三史「夹注并成正文格」，`seg/col_shift.py`）：切字前看整页，格位表挪一列明显更对得上图
    #: 就挪过来用（列旗 `layout_col_shift`）；人钉的 `row_offset` 换图后过了期的也一样核。看不出来（整页满行正文）不动。
    #: 缺省开；没写键的书不进指纹、不判过期。
    layout_col_check: bool = True
    #: 量不出净缝的夹注格，中缝再核一遍（2027-01-01，SCADA 三史「夹注半格宽」，`impl/keben/jiazhu_split.settle_forced_center`）：
    #: 去掉版框横线、离正中越远代价越大，免得缝落进左右结构字的部首缝（「師」「故」劈成两半）。明显更好才挪。
    #: 缺省开；没写键的书不进指纹、不判过期。
    jiazhu_forced_settle: bool = True
    #: **切点修整串一键开**（2026-11-18 A22 统一优化 U2）：史記 r76–r80 定下、脉经照抄的五个切点开关一组开，
    #: 没单写的项取 `CUT_REPAIR` 里的值（单写了的照单写的）。2026-11-30 起缺省开（CV2 切字开关盘点）；书层写 false 关，开关本身不进参数哈希（展开的各项进）。
    cut_repair: bool = True
    #: 原 `seal_gap_slots_empty`、`seal_inkcut`（大印下表中间空格位记空、剔印泥再切）两个书级开关 2026-11-10 搬进书级代码：
    #: 缺省实现 `impl/keben/seal_ink`（不做），史記书仓 `code/seal_ink.py` 覆盖。见 `_RETIRED`。
    #: **备选切法**（2026-11-03，史記文淵閣本第 7 轮，设计稿 https://claude.ai/artifact/NVqgK8BS2GietVShFnoqUU）：
    #: 按格位表切的列，另切一份不带先验的格网，和主切法不同时放进产物 `alt_columns`；Step4/5 照样裁、认，
    #: align_ref 坐标对位挑和整理本吻合多的那份（写本有些列字不在格网上：题署、篇题大字、夹注行数与表不合）。
    #: 书级开关；False＝关（缺省，不进参数哈希，产物逐字节不变）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：新通道（备选切法列，经 align_ref alt_select: admit 才进下游）；放行类，门槛不放宽；文渊阁组层已开，别的书未量。**
    alt_cut: bool = False
    #: **列内变距格线候选**（`seg/varpitch.py`，缺省关）：在 `row_segment` 候选池多加一个「变距格网」候选
    #: （格数沿用现选、首末由墨行定、格高软约束 `[0.8, 1.25]×hm`、相邻格高比 `≤1.25`、线代价＝行墨＋连通笔画切割量）；
    #: 只在现选有坏格或穿字、且新候选四项打分 `(坏格, 劈字, 格高不匀, 穿字)` 都不比现选差（至少一项严格更好）时才替换。
    #: 缺省 `False`＝不进参数 dump、零指纹影响；开着时 dump 带 `varpitch_rev`（`VARPITCH_REV`）。
    col_varpitch: bool = False
    #: **夹注缝按列中位缝校正**（×列距，缺省 0＝关，建议 0.1；`impl/keben/jiazhu_split.seam_prior_snap`）：某格的缝离本列中位缝超过它、
    #: 原缝压墨、中位缝旁有更干净的缝时挪过去。治「缝落进左右结构字的部首缝」（於｜竹 切成 於左｜於右竹）。
    #: 前身 `jiazhu_seam_prior` 12-26 因零册覆写退役（当时没有哪册开过，不是量过无效）；12-29 三史 SCADA 夹注未决里约半数是这类真错，换名接回。
    #: 开着才进参数 dump。
    jiazhu_seam_median: float = 0.0
    #: **不认小注的备选**（2026-11-19 脉经，GUJI-774）：主切法认出雙行小注（有 jiazhu_a/b 格）的列，另按同样格网、
    #: 不认雙行小注再切一份放进 `alt_columns`，下游照 `alt_cut` 的路按列挑。起因：脉经左右结构的大字（則何肺脉眩瞤）
    #: 中间有白缝，被认成雙行小注劈成 a/b（第 1 册 4 段、2–6 册数十段）；几何量（墨高、缝宽、连通体）和真小注重叠分不开，
    #: 要靠库匹配与参照文字按列挑（align_ref `alt_select: admit`）。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：同 alt_cut：备选切法列的夹注处理，随 alt_cut 在同层开。**
    alt_nojz: bool = False
    #: **备选格线表**（2026-11-20 脉经，GUJI-774）：逐列格线表（jsonl，行 `{vol, page, col, cuts, col_h}`，格式同格位表的人定格线
    #: `cuts`，见 `_layout_cuts`）的路径（相对工作区，或 `corpus/…`）。表里有的列另按表的格线切一份放进 `alt_columns`，下游照
    #: `alt_cut` 的路按列挑（align_ref `alt_select: admit`）。起因：脉经序页、正文字有高有低，等距 20 格累积错位、把 4 个字切成 5 格
    #: （01 7:7「景之書并」）；`scripts/yolo_alt_cuts.py` 用 yolo_tool 单字模型在列图上框字、格线放在相邻字框之间。直接替换主切法时
    #: 上下结构高字常被劈成两框（聾→龍耳），所以只作备选。空＝关（缺省，不进参数 dump）；表内容 sha 自动填进 `alt_cuts_fingerprint`。
    #: 行里带 `cells`（整列写定，`scripts/yolo_alt_cells.py`：YOLO 框字＋小注分类器，夹注分 a/b）时按格出备选（旗 `alt_cells`，
    #: 裁图走职名列逐格裁法，配 `cell_shrink.manual_ink_fit`），列图高与表的 `col_h` 差过 `LAYOUT_CUTS_H_TOL` 不套。
    alt_cuts: str = ""
    #: **笔画归属**（2026-12-26）：隔白的一横、一点一横归上字还是归下字。管线跑完第四步自动出表（`core/stroke_moves.py`，
    #: `corpus/stroke_moves/<册>.jsonl`），只把有改动的页从本步重跑：表里的列照抄主切法、换几条格界另出一份备选，第四步按整理本挑。
    #: **缺省开**（四部文淵閣正史、脉经、殿本等看图验过）；不进参数 dump，有行的页另有按页指纹键。没有整理本的册不出表，等于没开。
    stroke_moves: bool = True
    alt_cuts_fingerprint: str = ""       # alt_cuts 表内容 sha，开着时自动填
    #: **逐列字数表**（2026-11-30 脉经 Q2，CV2）：逐列格数表（jsonl，行 `{vol, page, col, n}`，可带 `uniform: false`）的路径
    #: （相对工作区，或 `corpus/…`）。表里有的列，主切法的正文格数取表的 `n`，不取册的 `chars_per_line`（同人裁逐列字数
    #: `n_body_slots` 一条路；本列有任何人裁的不套）。起因：脉经每列实际 19–22 字，按 20 格硬切，21 字列后半列每格错半字、
    #: 末格并两字，19 字列劈字，第 2 册 39 列要人钉。表由 `scripts/ref_col_slots.py` 出：拿上一遍产物的识字候选与参校本
    #: 逐页对位，数每列落了几个参校字；只收「格数与字数不等、列里有读不上的格、两头列首都对上」的纯正文列。
    #: 套表前过图像复核：表说比册多一格、行里带 `at`（并了两字的是第几格）时，按册的格数切出来那格或上下邻格的墨高要
    #: 明显高过本列一般的字（`COL_SLOTS_STACK_INK`），否则不套（列末并排两个小字的小注，参校本数成两个字），
    #: 打旗 `col_slots_rejected`。`uniform: false` 的行 DP 等距先验放宽（同人裁 `uniform`）。
    #: 套了的列打旗 `col_slots`。
    #: 空＝关（缺省，不进参数 dump）；表内容 sha 自动填进 `col_slots_fingerprint`，表头版本号填进 `col_slots_version`。
    #: 表是离线出的书级输入（同 `layout_prior`、`alt_cuts`）：本步运行时只读这张表，不读第三、四步产物；表头必须记
    #: 版本号与来源（产物包 label、cv 版本、参校本 sha），缺了拒跑。
    col_slots: str = ""
    col_slots_fingerprint: str = ""      # col_slots 表内容 sha，开着时自动填
    col_slots_version: str = ""          # col_slots 表头的版本号，开着时自动从表头读（手写的值会被表头盖掉）
    #: 表里带 `cells`（整列写定，格式同 manual-cells 的 `expected.cells`）的行出的备选，**顶掉** `alt_nojz` 那份（一列只有一份备选）。
    #: True（**2026-12-26 起缺省**，开着不进参数 dump）＝表行出的备选顶掉本列已有的 alt_nojz 备选；False＝本列已有 alt_nojz 备选就不出。
    #: 只在 `alt_cuts` 表行带 `cells` 的列才读到这个开关，没有这种表的册逐字节不变。改缺省的依据与配套（框没变且主切法 match_ref 放行同字的沿用放行）
    #: 见 `seed_admit_altcut.model_ref_only_pass`、doc/开关登记表.md。
    alt_cells_first: bool = True
    #: **自动配页**（2026-10-25，`steps/row_segment_pagemap.py`）：不读离线表，Step3 开跑前按全册列窗口与原图
    #: 和 daizhige 逐列本对齐、边跑边生成本册格位表（存 Step3 产物目录复用）。书级设置，三档：
    #: `off`（缺省，用上面 `layout_prior` 的离线表）／`loose`（配不准的页不带先验照切）／
    #: `strict`（整册配不上就报错拦下；有一份准确率很高的逐列本的书用，殿本 vol51 起）。开着时 `layout_prior` 不用。
    #: 第四档 `pins`（2026-10-31）：书有逐页钉位表（`page_map_pins`，corpus 下相对路径），按钉位直接出本册
    #: 格位表、不做墨量配页（史記文淵閣本；见 row_segment_pagemap 模块头）。
    page_map: Literal["off", "loose", "strict", "pins"] = "off"
    #: 版框装不下册格数时少切一格的门槛（`effective_body_slots` 的 `tol`，2026-12-01 CV2 Q9）：版框高折合的格数落在
    #: [n−1−tol, n−tol) 就按 n−1 格切。缺省 0.55（殿本个别页版框只有 20.0–20.4 格高）。页格距估大的页（全唐文
    #: 「闕N字」小注密集页格距估到 207–212、实际约 202）版框高只合 21.1–21.45 格，被当成装不下、整列少切一格；
    #: 每页格数固定的书写 1.0（版框高不到 n−1 格才减）。书级参数，缺省值不进参数 dump。
    body_slots_tol: float = 0.55
    #: **首格只有一小截字头时把首条内线抬到字头之上**（2026-12-14，CV2，全上古文 005:86:7「首部错相」）：列首空首格（首字低一格）、
    #: 首字头里有白缝（亠｜罒）时，DP 首条内线落进白缝，把首字顶上约 0.15 个 period 切进上面的空格，首格有墨被当成字
    #: （24 字列出 25 个字格）。开着时：首格的墨全在它下沿 `head_frag_fold`×period 之内、下沿以下紧接着有墨，就把这条线抬到
    #: 那截墨顶之上，首格变空。取值是比例（建议 0.3）；0＝关（缺省，不进参数 dump）。书级。
    head_frag_fold: float = 0.0
    page_map_pins: str = ""              # 自动配页的逐页钉位表（corpus 下相对路径），pins 档必填
    #: 自动配页的**参照类型**（2026-11-06，Sheldon 定按文本类型、不按书）：`column_slots`（缺省，逐列带格位：
    #: daizhige 逐列本，表全由参照定）／`column_text`（逐列无格位：`#@ 半叶头`＋一行一列的逐列文本，corpus 下
    #: `page_map_ref_file`；配页比各列字数、格位用本页图像量，见 `row_segment_coltext.py`）。column_text 的钉位表
    #: （`page_map_pins`，一行 `{"book","page","head"}`）在 strict/loose 档当硬约束、`pins` 档只按它出表；
    #: 人核改格写 `page_map_overrides`（corpus 下 jsonl，`{"vol","page","col",字段…}`，`"drop": true` 删列）。
    page_map_ref: Literal["column_slots", "column_text"] = "column_slots"
    page_map_ref_file: str = ""          # column_text 参照的逐列文本文件（corpus 下）
    page_map_overrides: str = ""         # 自动配页人核改格表（corpus 下 jsonl，`drop: true` 删列）
    #: `column_text` 定格位时用参照各字位的墨量预期（2026-12-01，CV2 Q9）：①印框盖住一半以上的格不算有墨
    #: （卷末藏书印压着的空格不去配参照的字）；②几段连续格有墨格数打平时，先比「墨该少的字位（只有右半的小注、
    #: 一二三）落在墨少的格、其余字位落在有墨格」的个数，再比墨量和。作者名下的小字卷次（参照写「崔融<一>」）、
    #: 列首低一格的短列不再被挑到偏上一格或印章上。缺省关（不进参数 dump，指纹不变）。
    page_map_expect: bool = True
    #: 等距格网列端漏字补一格（2026-12-01，CV2 Q9；缺省 0＝关，不进参数 dump，指纹不变）：版框高 21.0~21.45 个格距的列被
    #: `effective_body_slots` 判成少一格，真刻 22 字时等距格网只给 21 格，末（首）字落在格网外、整字没切、不报待审
    #: （全唐文 031–060 共 29 列，037 p166 c4）。选中的是等距格网、且最末格下沿以下（或最首格上沿以上，去掉离框线 25 行以内）
    #: 有墨行 ≥ 此值时，试按「同一格距多一格」重切；坏格／劈字不比原来多才换。取值 60（好列最多 30，漏字列 ≥ 120）。
    grid_end_regrow: int = 60
    page_map_fingerprint: str = ""       # daizhige＋本册钉页、改格＋算法版本，`RowSegmentStep.book_params` 填

    @model_validator(mode="after")
    def _fill_layout_fingerprint(self):
        if self.page_map == "pins" and not self.page_map_pins:
            raise ValueError("page_map: pins 要配 page_map_pins（corpus 下的逐页钉位表）")
        if self.page_map_ref == "column_text" and not self.page_map_ref_file:
            raise ValueError("page_map_ref: column_text 要配 page_map_ref_file（corpus 下的逐列文本）")
        if self.page_map != "off":
            object.__setattr__(self, "layout_prior", "")
            return self
        if self.layout_prior and not self.layout_fingerprint:
            p = _layout_path(self.layout_prior)
            if not p.exists() and self.layout_prior == DEFAULT_LAYOUT:
                object.__setattr__(self, "layout_prior", "")
                return self
            if not p.exists():
                raise ValueError(f"layout_prior 开着但表不存在：{p}（先跑 scripts/dzg_layout.py）")
            key = ("layout",) + _sig(p)
            if key not in _FP_CACHE:
                import hashlib
                _FP_CACHE[key] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            object.__setattr__(self, "layout_fingerprint", _FP_CACHE[key])
        return self

    @model_validator(mode="after")
    def _fill_col_slots_fingerprint(self):
        if self.col_slots and not self.col_slots_fingerprint:
            p = _layout_path(self.col_slots)
            if not p.exists():
                raise ValueError(f"col_slots 开着但表不存在：{p}（先跑 scripts/ref_col_slots.py）")
            key = ("col_slots",) + _sig(p)
            if key not in _FP_CACHE:
                import hashlib
                _FP_CACHE[key] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            object.__setattr__(self, "col_slots_fingerprint", _FP_CACHE[key])
        if self.col_slots:
            object.__setattr__(self, "col_slots_version", col_slots_header(self.col_slots)["version"])
        return self

    @model_validator(mode="after")
    def _fill_alt_cuts_fingerprint(self):
        if self.alt_cuts and not self.alt_cuts_fingerprint:
            p = _layout_path(self.alt_cuts)
            if not p.exists():
                raise ValueError(f"alt_cuts 开着但表不存在：{p}（先跑 scripts/yolo_alt_cuts.py）")
            key = ("alt_cuts",) + _sig(p)
            if key not in _FP_CACHE:
                import hashlib
                _FP_CACHE[key] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            object.__setattr__(self, "alt_cuts_fingerprint", _FP_CACHE[key])
        return self

    @model_validator(mode="after")
    def _apply_cut_repair(self):
        if self.cut_repair:
            for k_, v_ in CUT_REPAIR.items():
                if not getattr(self, k_):
                    object.__setattr__(self, k_, v_)
        return self

    @model_validator(mode="after")
    def _fill_roster_ref_fingerprint(self):
        if self.roster_ref_corpus and self.roster_ref_pins and not self.roster_ref_fingerprint:
            from ..core.workspace import corpus_path
            from .context_decide import corpus_fingerprint
            dz = corpus_path(self.roster_ref_corpus)
            files = sorted(dz.glob("[0-9][0-9][0-9][0-9].jsonl")) if dz.is_dir() else [dz]
            object.__setattr__(self, "roster_ref_fingerprint", corpus_fingerprint(
                [*map(str, files), str(corpus_path(self.roster_ref_pins))]))
        return self

    @model_serializer(mode="wrap")
    def _drop_off_switches(self, handler, info):
        """缺省关的开关不进 dump（同 `border_detect`）：没开的书 `params_hash` 与加这些字段之前（v0.4.5）逐位相同，
        冻结册升 cv 版本不会被判成「参数变了」报警（D 10-19）。开着时照常进指纹。"""
        d = handler(self)
        hashing = bool((info.context or {}).get("hash"))
        if not isinstance(d, dict):
            return d
        if self.straddle_merge is None:
            d.pop("straddle_merge", None)
        if not (self.roster_ref_corpus and self.roster_ref_pins):
            for k in ("roster_ref_corpus", "roster_ref_pins", "roster_ref_fingerprint"):
                d.pop(k, None)
        for k, extra in _DROP_IF_OFF.items():
            if not getattr(self, k):
                d.pop(k, None)
                for k_ in extra:
                    d.pop(k_, None)
        for k in _DROP_IF_ON:
            if getattr(self, k):
                d.pop(k, None)
        for k, v in _DROP_IF_DEFAULT.items():
            if getattr(self, k) == v:
                d.pop(k, None)
        from ..impl.keben.thin_strip import THIN_STRIP_REV   # 不进 code_deps：修订号记进 dump（thin_strip_fix 已收成固定开）
        d["thin_strip_rev"] = THIN_STRIP_REV
        from ..seg.end_absorb import END_ABSORB_REV   # 不进 code_deps：修订号记进 dump（end_ink_absorb 已收成固定开）
        d["end_ink_absorb_rev"] = END_ABSORB_REV
        if self.end_cell_fix:
            from ..seg.end_absorb import END_CELL_FIX_REV
            d["end_cell_fix_rev"] = END_CELL_FIX_REV
        if self.cover_tpl_dp:
            # 不进 code_deps（keben 步的 code_deps 不许含 impl.wenben，test_wenben_impl）：开着时才把修订号记进 dump，DP 出法一改只让开了的书判过期
            import importlib
            d["cover_tpl_rev"] = importlib.import_module("open_guji_cv.impl.wenben.tpl_dp").REV
        if self.arbiter:
            d["arbiter_rev"] = ARBITER_REV              # 判据或权重一改，只让开了的书判过期
        if self.big_head:
            d["big_head_rev"] = _big_head.BIG_HEAD_REV   # 并格判据一改，只让开了的书判过期
        if self.col_varpitch:
            from ..seg.varpitch import VARPITCH_REV
            d["varpitch_rev"] = VARPITCH_REV
        if not self.alt_cut:
            d.pop("alt_cut", None)
        else:
            # 开了的书改备选出法要重切：修订号进 dump，只让开了的书判过期（关着的书 dump 不变，代码改动登 code_equiv）。
            # 2：有字格全同（只差空格框、格号）不出备选（`_alt_same_ink_cells`，史記 r43 09:194:5）
            d["alt_cut_rev"] = ALT_CUT_REV
        if not self.jiazhu_pair_check and hashing:
            d.pop("jiazhu_pair_check", None)
        if "blank_column_grid" not in self.model_fields_set or not self.blank_column_grid:
            # 缺省开（11-30 CV0）只在弹性 DP 无解的空栏列起作用：没写这个键的书、书层写 false 的书，指纹都与缺省关时相同，
            # 不判过期；书层显式写 true 的书（真有空栏列要重切的，如朱楓林集 1 册 p113）进指纹、照常过期。
            # 写 false 的只在算指纹时去键：普通 dump 留着，重建参数时才不会落回缺省开。
            if self.blank_column_grid or hashing:
                d.pop("blank_column_grid", None)
        if "tail_frame_regrid" in self.model_fields_set and self.tail_frame_regrid:
            from ..seg.tail_frame import TAIL_FRAME_REV
            d["tail_frame_rev"] = TAIL_FRAME_REV
        elif self.tail_frame_regrid or hashing:      # 同 blank_column_grid：缺省开、没写键不过期；写 false 的普通 dump 留着
            d.pop("tail_frame_regrid", None)
        if "ruled_blank" in self.model_fields_set and self.ruled_blank:
            from ..seg.ruled_blank import RULED_BLANK_REV
            d["ruled_blank_rev"] = RULED_BLANK_REV
        elif self.ruled_blank or hashing:            # 同 tail_frame_regrid
            d.pop("ruled_blank", None)
        if "layout_col_check" in self.model_fields_set and self.layout_col_check:
            from ..seg.col_shift import COL_SHIFT_REV
            d["layout_col_check_rev"] = COL_SHIFT_REV
        elif self.layout_col_check or hashing:       # 同 tail_frame_regrid
            d.pop("layout_col_check", None)
        if "jiazhu_forced_settle" in self.model_fields_set and self.jiazhu_forced_settle:
            from ..impl.keben.jiazhu_split import FORCED_SETTLE_REV
            d["jiazhu_forced_settle_rev"] = FORCED_SETTLE_REV
        elif self.jiazhu_forced_settle or hashing:   # 同 tail_frame_regrid
            d.pop("jiazhu_forced_settle", None)
        if self.stroke_moves or hashing:
            d.pop("stroke_moves", None)       # 指纹走按页键（core/stroke_moves.token）；写 false 的普通 dump 留着，重建时不落回缺省开
        if self.jiazhu_net == "jiazhu_net_v3" or hashing:
            # 缺省开（12-02 CV2，CV0 定）：没写键／写缺省值的书指纹与缺省关时相同、不判过期（出过 v0.1 的册只标过期不重跑）；
            # 写空串关掉的书普通 dump 留着 ""，重建参数时才不会落回缺省开，算指纹时去键
            d.pop("jiazhu_net", None)
        if self.cut_repair or hashing:
            d.pop("cut_repair", None)      # 展开后的各项照常进 dump，开关本身不进（同值的老写法指纹一致）；写 false 的普通 dump 留着，重建时不落回缺省开
        if self.page_map == "off":
            d.pop("page_map", None)
            d.pop("page_map_fingerprint", None)
        if self.page_map != "pins" and self.page_map_ref != "column_text":
            d.pop("page_map_pins", None)
        if self.page_map_ref == "column_slots":
            d.pop("page_map_ref", None)
            d.pop("page_map_ref_file", None)
        return d

    @field_validator("cut_judge_scale")
    @classmethod
    def _check_judge_scale(cls, v: float) -> float:
        # 0.4 判官已崩（字太小），再小没有意义；大于 1 等于放大，画布装不下
        if not (0.3 < v <= 1.0):
            raise ValueError(f"row_segment.cut_judge_scale 要在 (0.3, 1.0] 内，给了 {v}")
        return v

    @model_validator(mode="after")
    def _fill_judge_fingerprint(self):
        # 与 glyph_match.GlyphMatchParams.db_fingerprint 同一套路：模型是外部可变状态，
        # 不进指纹的话换了权重产物还显示 fresh。权重缺失时为空串 → 与裁判可用时指纹不同。
        if self.cut_judge in ("unet", "unet_f64") and not self.judge_fingerprint:
            fp = ckpt_fingerprint()
            object.__setattr__(self, "judge_fingerprint", fp + (":f64" if fp and self.cut_judge == "unet_f64" else "")
                               + (scale_suffix(self.cut_judge_scale) if fp else ""))
        # 字形库精修：只在开关开着时解析库路径、填指纹——关着时参数逐字段不变（同 seed_admit.human_fingerprint）
        if self.roster_glyph_refine or self.cover_tpl_dp:
            if not self.roster_glyph_db:
                from ..core.workspace import glyph_db_path
                object.__setattr__(self, "roster_glyph_db", str(glyph_db_path()))
            if not self.roster_glyph_fingerprint:
                from .glyph_match import db_fingerprint
                object.__setattr__(self, "roster_glyph_fingerprint", db_fingerprint(self.roster_glyph_db))
        return self

