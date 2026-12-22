"""2 切字·出口闸：只在最后调用一次，读 2a–2e 全部产物，只出裁决，不挡任何中间步。

2026-11-25 用户定：出口闸有自己的接口，永远在最后才调用。以前的 `column_gate`（挂在 2a 后、挡列）与
`row_segment_gate`（挂在字间切分后）并到这里，挂在 `cell_shrink`（切字大步的最后一步）出口：
- 列级质量判据（L1 列数、L1c 列宽、L1n 列窄、L2 界行残墨、L2b 印章噪点、L4e 框线残留、double_width、夹注豁免）
  判据一字未改，输入用 `column_geometry`（计算量）＋ 2a–2c 产物；产物仍叫 `gate_manifest`（形状不变，下游读者不用改）。
  **结构性不切**（页型 skip、非正文列位、表格列、页级周期估不出）在 `column_geometry` 里已定，这里照抄进拒因。
- 格级判据（DP 有解、格数、碎格、R2/R2s 等）仍由 `row_segment_gate` 的实现算，产物 `row_segment_gate_manifest`
  ——它那个 Step 注册着、但不再挂在 `row_segment` 上，由本闸在最后调用。
"""

from __future__ import annotations

import logging

import numpy as np
from pydantic import BaseModel, model_serializer, model_validator

from ..core.book import _expand_pages
from ..core.spec import GateLevel, GateSpec, StepSpec, column_key
from ..core.step import STEPS, RunContext, Step, attach_gate, register_step
from ..impl.keben import jiazhu_split
from ..seg.end_ink import END_FRAME_MARGIN, end_ink_rows
from ..seg.end_rule import INK as END_RULE_INK, end_frame_rows
from ..seg.side_cut import side_cut_points
from ..impl.keben.column_pair_merge import has_pair_merged
from ..products.kinds.columns import PageWindows
from ..products.kinds.gate import GateColumn, GateManifest
from ..products.kinds.row_segment_gate import CellForeign, CellQuality, CellRef
from ..steps._colview import merged_windows
from ..steps.column_geometry import TABLE_COLUMN_REJECT
from . import cell_quality as cellq
from .cell_foreign import blob_foreign, foreign_ink, page_threshold, edge_ink, ring_connected_ink, ring_ink, seam_erase, side_clip, stroke_kernel, thick_ratio, to_tl
from .column_gate import COLUMN_GATE_SPEC
from .row_segment_gate import ROW_SEGMENT_GATE_SPEC

_log = logging.getLogger(__name__)



def jiazhu_column_frac(cleaned: np.ndarray, band: tuple[float, float],
                        border_top: float, border_bottom: float,
                        period: float | None, ref_w: float | None,
                        ink_threshold: int = 128) -> float:
    """这一列有多大比例的非空白格像双列小字（`jiazhu_split.column_frac` 的列图版）。

    闸跑在 Step3 之前，拿不到 Step3 的格边界，所以这里按 `period` 均匀分格来
    量——**判据只需要"整列比例"这个粗量，不需要精确的格边界**（实测按均匀
    格分与按 Step3 真边界分，三条夹注列的比例分别是 0.44/0.76/1.00 与
    0.44/0.76/1.00，逐列相同）。`period` 缺失时返回 0（不豁免）。
    """
    if not period or period <= 0:
        return 0.0
    x_lo, x_hi = int(band[0]), int(band[1])
    y0, y1 = max(0.0, border_top), min(float(cleaned.shape[0]), border_bottom)
    if x_hi - x_lo < 8 or y1 - y0 < period:
        return 0.0
    n = max(1, int(round((y1 - y0) / period)))
    patches = {}
    for k in range(n):
        a = int(round(y0 + k * (y1 - y0) / n))
        b = int(round(y0 + (k + 1) * (y1 - y0) / n))
        if b - a >= 8:
            patches[k] = cleaned[a:b, x_lo:x_hi]
    return jiazhu_split.column_frac(patches, ref_w, ink_threshold)




class CutGateParams(BaseModel):
    expected_cols: int | None = None    # None = Book.expected_cols
    expected_cols_pages: dict[int, int] = {}
    """按页列数（2026-11-12，殿本 vol01 p100：图上 10 列、版框只探出 9 列，参校本质检）：`{页: 本页列数}`，覆盖册级 `expected_cols`。
    职名页、个别页列数与册级不同时用；一般同 `vline_overrides` 配用（给出本页全部竖线）。border_detect、border_detect_gate、
    column_gate 三处都要写同一张表。缺省空，空时不进参数 dump，产物与加字段前逐字节相同。"""
    count_mode: str = "exact"           # exact：列数必须等于版式列数 | detected：列数由 Step1 探出，只要求 ≥1（现代链）
    width_tol: float = 0.15
    side_floor_max: float = 0.045
    stamp_noise_max: float = 0.007      # L2b：见 column_projection.STAMP_NOISE_MAX 的标定记录
    jiazhu_frac_min: float = jiazhu_split.COLUMN_FRAC_T  # 夹注列豁免门槛，见 L1c/L2 的豁免说明
    #: 两倍宽的列不享夹注豁免（overview#447）。0 = 关（缺省，产物逐字节不变）；
    #: >0 = 本列文字带宽 ≥ 此比例×本页中位宽时，**撤销夹注列豁免并拒收待审**。
    #: 夹注列是「一列里并排两行小字」，宽度仍是一列；宽到两倍的只可能是两列正文被并成一列
    #: （vol04 p216c6、p218c2，中间那条界行被当夹注缝）。建议 1.8。
    double_width_ratio: float = 0.0
    tier: str = "gate"                  # gate | gold（gold 需接数据集，P2）
    # 名字像 guardrail 配置，实际不是：这只是一个尚未生效的枚举参数，不落
    # 文件、不是名单，按 doc/data-taxonomy.md 的判断标准仍是普通算法参数
    # （2026-09-11 Step2 数据盘点核实时发现容易误读，记一笔避免下次又查一遍）。
    ink_threshold: int = 128
    frame_residue_min_run: int = 3
    #: L1n 列宽下限（overview#427）：文字带宽 < 本页中位数 × 此比例 → flag `column_narrow`。
    #: 四庫 vol04 p63c1/p80c5/p80c6/p217c2/p217c3 这 5 列切进了字里，列图只剩笔画边缘，
    #: 下游认出一串乱码（context 放行 93 格）；vol04 全书 1962 列里 <0.75 的正好这 5 列。
    #: vol05–10 再命中 18 列，多数同样是乱码，但「X卷採進本」这类本来就窄的小字行、vol03 p49c7/c8
    #: 窄列也读得对——所以缺省只标记；书里确认窄列都是切坏时，`narrow_reject` 打开整列拒。
    narrow_ratio: float = 0.75
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：整列拒入类（窄列整列拒）。殿本／脉经里「X卷採進本」这类本来就窄的小字行、vol03 p49c7/c8 窄列读得对，有反例，不能对所有书缺省开；只放在已确认窄列全是切坏的书层。**
    narrow_reject: bool = False
    #: **点名页直接用书级 period 先验**（GUJI-364／GUJI-622，vol01 p196）。缺省空 = 关，
    #: 关时不进参数指纹、产物逐字节不变。列在这里的页不估页级周期，直接用 `period_prior`，
    #: 记 flag `period_fallback`。用在目录页这类字稀的页：自相关最大值卡在窗口下界
    #: （vol01 p196 估出 80px＝115×0.7，真值≈115），Step3 拿它当格距「弹性 DP 无解」，整列 0 格。
    #: 写法同 `row_segment.roster_pages`：`params: {column_gate: {period_prior_pages: [196]}}`。
    table_cols: dict[int, list[int | str]] = {}
    #: L2c 自检（2026-11-25，用户定）：当前左/右切点比「框内缘之后最少墨处」（`side_cut_points`，算时忽略上下
    #: 边框前后各 `cut_probe_margin` 行）更靠里超过此像素数 → 拒收 `cut_too_inward`。0 = 关。
    #: 标定：全唐文 053 360 列、脉经 420 列、殿本 vol01 360 列，切点与最少墨处的偏差分位 99% 均 ≤0，
    #: 超 6px 只有全唐文 053 p148c9 左侧一列（30px）；10 留足余量。**更正（11-25 看大图）**：p148c9 是误报——
    #: 那是双线里的细内线（墨 0.24），探针认不出，旧切点切在细线里侧反而对。`band` 仍是旧算法的值（`column_band.side_cut`
    #: 只多抹切点以外），本项照旧比 `band` 与探针。
    cut_inward_max_px: float = 10.0
    #: `cut_too_inward` 的探针认双线版框（文武边）的细内线（2026-11-30，CV2；QTW 报全唐文 031–060 现包 154 列被拒、抽 20 列真错 0，
    #: 几乎全是贴版框的第 1 列右侧、第 9 列左侧）：探针切点落在粗外框与细内线之间，实际切点在细内线里侧，被算成「靠里 30–40px」。
    #: 开着时探针切点之后若紧跟一条窄墨脊（宽 ≤ 6% 列宽、整列高度上其后有全空的谷）就把探针挪到脊后再比。false＝旧行为。
    cut_inward_inner_rule: bool = True
    #: `cut_too_inward` 的空谷豁免（2026-11-30，CV2；QTW 复核 #2295 时全唐文 039 还剩 7:4、165:6 两列假拒，看图都没切到字）：
    #: 切点里侧紧挨着整列高度上全空的谷（≥4px，切线没有压着墨），且切点与探针之间那一条要么没有墨、要么只有细长的竖线
    #: （界行残段：逐行墨宽都细、上下延伸超过列高两成）→ 这一侧不算靠里。字被切进去时切线必压着墨，过不了第一条；
    #: 整块切掉的偏旁不细也不长，过不了第二条。false＝旧行为。
    cut_inward_gap_exempt: bool = True
    #: 空谷豁免按连通块判（2026-12-01，CV2；ZM 殿本 03／04／05／16／17 五册试跑，`cut_too_inward` 拒 18 列、看图 17 列没切到字，
    #: CV0 复核：切点与探针之间都是白纸，旧判据被缝里的小墨点、短的界行残段、版框上的鼓包挡住）：切点与探针之间那一条、连同切点
    #: 里侧 4px，里面每个连通块都得是「不是字」的三种之一才豁免——细竖线（任意长度的界行残段、裂纹）、小墨点、连着版框只鼓进来
    #: 一点的包（见 `inward_gap_exempt`）。有一块伸进里侧去的字身、或者不细不小的独立块（可能是切掉的偏旁）就不豁免。
    #: 不再要求切点里侧整列全空（污点页上零星噪点就过不了那条）。false＝#2328 的旧判据（整列空谷＋细长竖线）。
    #: 标定：那 18 列放过 13 列，仍拒的 5 列全在卷首污点页（其中 17:1:6 是真切到「無」的横画）；同批页好列把切点人为往里挪
    #: 12–45px 的 1152 次里，豁免而实际切到字身的 0 次。
    cut_inward_gap_blob: bool = True
    cut_probe_margin: int = 60
    #: **写本书级旗档阈值**（2026-11-29，CV2，四期 P4；缺省全关，关时不进参数 dump、产物逐字节不变）。
    #: 写本笔画粘连多，`cut_touching`（R2s）／`cut_improvable`（R2）几乎每列都有：史記 cut-gate 310 列旗档误报 84.7%，
    #: 精确率 0.20（基率 0.18），旗等于没旗。三个书级开关：
    #: - `touching_min`／`improvable_min`：本列 R2s／R2 条数 ≥ 此数才记旗（缺省 1＝照旧）；
    #: - `short_cell_ratio`：本列最矮的正文字格高 < 此比例×格距 → 旗 `cell_short`（0＝关）。
    #:   史記 2d 错列多是 DP 凑格造出的矮格（整列相位挤歪），这个量比粘连条数准；碎格 `sliver_cell`（0.35）是同一机制的极端。
    #: 标定与 ab 见 ai-team `domain/CV/A22/写本切字适配-2026-11-29/`。
    touching_min: int = 1
    improvable_min: int = 1
    short_cell_ratio: float = 0.0
    #: **判官分旗**（写本书级，2026-11-29 CV2；缺省关）：用字间界线判官（`impl/keben/boundary_net`，同 row_segment
    #: `boundary_net`）给本列每条「正文字｜正文字」切线打分（是不是两字之间），最低分 < `judge_min` → 旗 `cut_judge_low`。
    #: `judge_net`＝models 目录名（如 `boundary_net_shiji_v1`），空＝关；关时两键都不进参数 dump、不调模型。
    #: 史記 42 cut-gate 304 列（有 torch）：判官最低分 AUC 0.78，粘连条数 0.50；与 `short_cell_ratio` 合用的标定见
    #: ai-team `domain/CV/A22/写本切字适配-2026-11-29/`。
    judge_net: str = ""
    judge_min: float = 0.02
    #: **漏检补两条便宜判据**（2026-11-29，CV2，四期 P4；缺省关，关时不进参数 dump、产物逐字节不变）。
    #: 全唐文 053 cut-gate 35 个坏列里 19 个闸上无旗，看图两类占大头：
    #: - `tall_cell_ratio`：本列最高的正文字格高 > 此比例×格距 → 旗 `cell_tall`（0＝关）。DP 少切一刀、两字并进一格
    #:   （053 p129、p76 一页整排少一字），格就高出格距三四成；好列最高 1.2 以内。`short_cell_ratio` 的对面。
    #: - `jiazhu_lone`：正文字格（不是夹注 a/b 半格）里墨呈「双列小字」（`jiazhu_split.gap_center`，同夹注切分的单格判据）
    #:   → 旗 `jiazhu_lone`。row_segment 认夹注要连 `MIN_RUN` 格，**孤零零一格的双行小注**（段尾、列尾两三个小字）
    #:   认不出，整格当一个正文字；单格判据会被左右结构字骗到，所以只当旗、不改切分。
#:   **2026-12-21 起缺省开**（CV2，用户令「没有特殊情况的开关都缺省开」）：只加旗、不拦不改切分；关写 `jiazhu_lone: false`，缺省不进参数 dump。
    #: 标定与 ab 见 ai-team `domain/CV/A22/出口闸漏检-2026-11-29/`。
    #: - `split_pair_ratio`：相邻两个正文字格都 < 此比例×格距、两格合起来（上格顶到下格底）又不到 1.1×格距 → 旗
    #:   `cell_split_pair`（0＝关）：一个字被横劈成两格（殿本职名列「吉」劈成士／口、「品」劈成口／吅）。
    #:   单看最矮格分不开（真「一」、密排职名小字也矮），要两格相邻都矮、合起来正好一个字高。
    tall_cell_ratio: float = 0.0
    jiazhu_lone: bool = True
    #: `jiazhu_lone_roster`（2026-12-09 CV2，汉书 01 p67:4 职名名单「路｜李」「博｜沮」整行两名连成一格；**2026-12-21 起缺省开**，写 false 关，缺省不进参数 dump）：
    #: `jiazhu_lone` 缺省不看职名列（`roster` 旗，职名列的格号由整理本定、不是格网切的）；开了也看职名列里的正文字格。要 `jiazhu_lone`。
    jiazhu_lone_roster: bool = True
    split_pair_ratio: float = 0.0
    #: **夹注中缝居中约束**（2026-12-15，CV2；Sheldon 经 WYG 后汉书标注页第1批提出；缺省 0＝关，关时不进参数 dump、产物逐字节不变）：
    #: 雙行小注 a／b 分界线（`gap_center`）应靠近列中间。>0（占列字带宽 `content_x` 的比例，如 0.08）：本列夹注格里分界线偏离字带中线
    #: 的中位数 > 此比例 → 旗 `jiazhu_seam_off`（只加旗不拦；中缝可能需折线的页也会报，待人核）。汉书五册量过：违反列占含夹注列 0–0.9%，居中不能当判据。
    jiazhu_seam_off: float = 0.0
    #: **格高均匀约束**（2026-12-15，CV2；同上来源；缺省 0＝关，关时不进参数 dump）：文渊阁不是严格网格但同列字格高差不大。
    #: `height_dev_lo`／`height_dev_hi`（如 0.75／1.33）：本列正文字格（不含夹注半格、roster 列、不足 `height_dev_min_n` 格的列）里高 / 列内中位
    #: 超出 [lo, hi] 的格 → 旗 `cell_height_dev`（两个数任一 >0 即开，0 的一侧不判；只加旗不拦）。与 `cell_tall`／`cell_short` 不同：那两条对全局格距、这条对列内中位。
    height_dev_lo: float = 0.0
    height_dev_hi: float = 0.0
    height_dev_min_n: int = 5
    #: `end_ink_rows`（2026-12-01，CV2 Q9；0＝关，缺省关，关时不进参数 dump、产物逐字节不变）：最末格下沿以下（或最首格上沿以上、
    #: 未抬头的列）、离框线 25 行以外，列宽中间 70% 里有墨的行数 ≥ 此值 → 旗 `cell_end_missing`：列端有整个字没切进任何格
    #: （等距格网少给一格，全唐文 031–060 共 29 列）。好列这一段最多约 30 行，漏字列 ≥ 120 行，取 60。
    end_ink_rows: int = 60
    #: **字框外来墨自检**（2026-11-30，CV2；Sheldon 定缺省开，只记旗不拦）：读 `char_index` 紧框与原图，逐格量框里
    #: 带进的外来墨（`gates/cell_foreign.py`）。格级旗记在本列：`cell_foreign_ink`（邻字墨占框内墨 ≥ `foreign_nb_min`）、
    #: `cell_frame_ink`（不在任何字框的墨——版框、界行、污渍——≥ `foreign_out_min`）、`cell_frame_line`（框上下沿有横线
    #: 穿出框两边、框里连着 ≥ `frame_line_rows` 行）。阈值标定见 `cell_foreign` 模块头。`foreign_ink: false` 关（关时不进参数 dump）。
    foreign_ink: bool = True
    #: **按折线抹墨再量**（2026-12-01，CV2；缺省关，关时不进参数 dump、产物逐字节不变）：带折线的格，`cell_shrink` 交给识字的
    #: 字块已按缝把另一侧的墨抹白，`bbox_page` 只是抹完后的外接矩形，照矩形在原图上量会把已经抠掉的邻字再算成带入。开了以后外来墨
    #: 自检（`foreign_ink`）与字框质量模型（`cell_quality`）都按同一条缝把框里另一侧的像素划出去（`cell_foreign.seam_erase`），
    #: 量的是实际字块；折线没抠干净留在字块里的残笔仍算邻字墨。没折线的格不受影响。`cells_foreign` 里 `nb` 记抹墨后的值，
    #: 另记 `nb_rect`（照矩形量的旧值）。拦截档（`foreign_hold_nb`）两条都要：照矩形量 ≥ `foreign_hold_nb`（阈值是按它标定的）
    #: 且抹墨后仍 ≥ `foreign_nb_min`（字块里确实还留着邻字墨）。
    seam_mask: bool = True
    #: **拼接缝黑带当遮挡**（2026-12-17，CV2；**2026-12-21 起缺省开**，写 `seam_band_erase: false` 关，缺省不进参数 dump；没有通栏黑缝的页产物不变）：整页横向通栏的黑缝（扫描拼接缝，
    #: 一行里墨占页宽 ≥ `seam_band_frac`、跨页心之外的版面，粗 10–20px）横穿整页各列，字框质量模型把它当「外来墨」给高分、
    #: 外来墨自检也按缝报，整页缝处的格被拦成 `seg_defect`（后汉书 18/22/23/24/30/31，GUJI-792）。开了以后量字框前先把这类
    #: 通栏行（只看所有字框上下范围之内的行，版框上下横线不动）从灰度图里抹白（前后各多抹 `seam_band_pad` 行去毛边）。
    seam_band_erase: bool = True
    seam_band_frac: float = 0.7
    seam_band_pad: int = 1
    foreign_nb_min: float = 0.1
    foreign_out_min: float = 0.03
    frame_line_rows: int = 3
    #: **格里的墨不成笔画**（2026-12-02，CV2；QTW 报的「空白格记成字」，随 `foreign_ink` 缺省开，只记旗不拦）：框里的墨用边长＝
    #: 页宽 `nonchar_stroke_pct`% 的方核腐蚀后剩下的比例（`cell_foreign.thick_ratio`）≤ `nonchar_thick_max` → 格级旗
    #: `cell_nonchar_ink`：藏书印残墨、纸折痕、细污点被当成字切进了格，或格里根本没墨。标定见 `cell_foreign` 模块头
    #: （全唐文钉子证实的 27 格报 25、好格 0/1223；脉经、汉书、史記 3 万格只报 3 格折痕）。`nonchar_thick_max: 0` 关；
    #: 两键是缺省值时不进参数 dump。
    nonchar_thick_max: float = 0.005
    nonchar_stroke_pct: float = 0.12
    #: **框沿贴着字墨**（2026-12-12，CV2；QTW 12-11 随机抽样 295 格里框偏／大字只框一部分 21 格）：框上沿外、下沿外各 `edge_ink_pct`% 页宽
    #: 的条带里墨占比（`cell_foreign.edge_ink`）较大者 > `edge_ink_min` → 格级旗 `cell_edge_ink`，只打旗不拦。
    #: 被切掉的那截字墨落在相邻格的框里，框外没有孤墨，`cell_frame_ink`／环墨看不见，条带墨能抓。0.12 时 21 格抓 16、
    #: 274 个框正常的待审格误报 18（查准约 0.47，负例偏难）；0.10 抓 17 误报 23。列首尾格带版框线也会中（条带落在线上）。缺省 0＝关，关时不进参数 dump。
    edge_ink_min: float = 0.0
    edge_ink_pct: float = 0.07
    #: **上下格重叠**（2026-12-02，CV2；QTW 报的「格界重叠」，缺省开，只记旗不拦）：同一道里相邻两格，上格下沿压过下格上沿
    #: 超过 `overlap_ratio`×格距 → 列旗 `cell_overlap`。自动切法相邻格共用一条切线，不会重叠；人定切分逐格给框时才会出
    #: （全唐文 058:181 第 9 列第 16 格压下格 0.23 格距，其余人钉格 ≤0.04；自动切 14825 格 0 例）。0 关；缺省值时不进参数 dump。
    overlap_ratio: float = 0.1
    #: **字框左右沿切在字里**（2026-12-03，CV2；ZM 报殿本 43 册 p1 第 9 列，CV0 批：缺省关、只记旗不拦，各版式量过查准再谈拦；
    #: 关时不进参数 dump、产物逐字节不变；随 `foreign_ink` 一起算）：列窗斜了或切点太靠里，字框只框住半个字，框外还留着另一半。
    #: 逐格量框左／右沿外侧与压沿笔画连着的墨÷框内墨（`cell_foreign.side_clip`，模块头有量法），较大的一侧 ≥ `side_clip_min`
    #: 的格在 `cells_foreign` 里记 `side` 与 hits `cell_side_clip`；本列这样的格 ≥ `side_clip_cells` 个 → 列旗 `cell_side_clip`。
    #: 人钉的格、大印下的格（`char_index` 旗 `seal_region`：印文碎墨到处压沿）不量。0＝关，建议 0.3。
    #: 标定（殿本 16 册 11-28 旧包，去人钉与大印下的格后 24020 列 41.7 万格）：≥0.3 的 35 格，1 倍逐格看图 34 格真截半（多是
    #: 雙行小注右行被列窗右沿切掉半个字），1 格是印外碎墨；同列 ≥3 格的只有 43:1:9（ZM 报的那列）与 35:165:8（小注右行 5 字全截半），
    #: 43 册 p1 人核竖线重切后 0 列。脉经第 2 册（灰度扫描、界行贴字）16 格多是笔锋出框或邻列粘连，列旗 0 列——格级查准不够，
    #: 开之前先量。看图记录 ai-team `domain/CV/A22/出口闸反馈与格级bench-2026-12-02/殿本43-1-9-归因-1203.md`。
    #: 12-04 改量法压误报（上面是第一版的数）：Book 用第一版扫 v0.1 册现行主包（史記 42 册、全唐文 60 册、脉经册 1）命中 81 格，
    #: 1 倍逐格看图真截半只有 30 格（全唐文 11、史記 19），其余是上下版框横线被吃进框 15、界行或版框擦边 15、邻列笔画相接 9、
    #: 鱼尾黑块 7、带进下格字顶 2、别的 3。量法里把横线行、斜／断续的细线、别的字框里的墨、网点黑块先扣掉（`side_clip` 另收
    #: 本页别列的框）后：81 格里真截半 30 格全留、误报剩 1 格（史記 42:75:2:9a 带进下格字顶，也是真错）；这 59 页 12404 格没有
    #: 新冒出来的。殿本 16 册 35 → 33 格（丢 43:1:9 第 20 格、碎墨那 1 格；两条列旗都还在），脉经第 2 册 16 → 7 格，44.6 万格
    #: 0 新增。看图表与试过的阈值 ai-team 同目录 `核对/side-scan-1203/`；标签在 dataset `cut-gate-cells` 0.6.0。
    side_clip_min: float = 0.0
    side_clip_cells: int = 3
    #: **列首尾字框带上下版框线**（2026-12-10，CV2；全唐文 054 册 p171／p178 夹注列尾「一」下框带着版框线却没人拦：规则旗 `cell_frame_*`
    #: 看的是框外的墨、框边横线穿出框两边，对列端格只抓到 39%）：每列首格（最小格号，夹注 a/b 都算）上沿、尾格（最大格号）下沿，
    #: 框里从列端那条边连进来的版框线行数 ≥ 此值 → 格旗 `cell_end_frame`（`seg.end_rule.end_frame_rows`，与 `cut-tb-frame` 尺子、
    #: `cell_shrink.end_rule_trim` 同一个量法，参数同值；1px 也算带，Sheldon 12-02 定）。只记旗不拦；`end_rule_trim` 开着时这里报的是
    #: 剥不掉的残留（穿线笔画护栏拦下、线认不出的弱线）。印章压着的格、骑线格不量。0＝关。缺省值时不进参数 dump。
    end_frame_rows: int = 1
    #: **列端带框拦截档**（2026-12-10，CV0 批「全唐文书层试」；缺省 0＝关，关时不进参数 dump、产物逐字节不变）：列首／尾字框带版框线行数
    #: ≥ 此值（取与 `end_frame_rows` 的较大者）的格在 `cells_foreign` 里记 `hold: true`＋`end_hold: true`，走与 `foreign_hold_nb` 同一条 hold 路：
    #: 定字收尾把这格（含已机器放行的）降回待审，doubt seg_defect、细分 `frame_residue`（manager 早已认，「框线残笔当成笔画」）；人裁格不动。
    #: 邻字墨档已拦的格不重复记 end_hold（细分仍写 bleed）。要先跑 `end_rule_trim` 剥过再量，所以拦下的是剥不掉的残留。
    end_frame_hold_rows: int = 0
    #: **字框宽高比异常且框外还连着墨**（2026-12-10，CV2；Book T26/T33、QTW 并格清单：「字闕」「四其」两个小字并成一格是扁框，
    #: 「并序」上下叠在窄条里是高框，框外还留着字的笔画；缺省开，只记旗不拦）：字框宽÷高 > `aspect_hi` 或 < `aspect_lo`，且框外一圈
    #: （环宽＝页宽的 `aspect_ring_pct`%，约 3px/3456）里墨点占环的比例 > `aspect_ring_min` → 格 hits `cell_aspect_ring`，列旗同名。
    #: 随 `foreign_ink` 一起算；人钉的格、大印下的格不量。`aspect_hi: 0` 关。缺省值时不进参数 dump。
    aspect_hi: float = 1.6
    aspect_lo: float = 0.42
    aspect_ring_min: float = 0.15
    aspect_ring_pct: float = 0.09
    #: **框外一圈墨多**（2026-12-17，CV2；GUJI-787）：不看宽高比，页图上逐格量框外一圈（宽 `aspect_ring_pct`% 页宽，同 `cell_aspect_ring`
    #: 的 `ring_ink`）墨点占环的比例 ≥ 此值 → 格 hits `cell_ring_high`、`cells_foreign` 记 `ring`，列旗同名（flag，不拦）；开着时每列另记 `cells_ring`（[[格号, 子列, 环墨], …]，每个量过的格一条）。
    #: 0（缺省）＝关、不进参数 dump、产物逐字节不变；建议 0.3（Agent 在 GUJI-787 量：列图上环墨只有 0.01–0.13，页图上 0.3–0.4，
    #: 环墨 ≥0.3 的列 4/12 有切错，其余档近 0）。人钉格、大印下的格（`seal_region`）不量。
    ring_flag_min: float = 0.0
    #: **扁字框：两个小字并成一格**（2026-12-10，CV2；上一条的补充——并成一格的字框占满列宽，框外一圈没墨，环墨判据对 QTW 钉子证实的
    #: 38 个旧包列命中 0）：字框宽÷高 > `wide_pair_aspect` 且框高 ≥ `wide_pair_h`×列格距（滤掉「一」「二」「三」这类本来就扁的字）→ 格 hits
    #: `cell_wide_pair`、列旗同名。只记旗不拦；人钉格、大印下的格不量。0＝关。标定：QTW 83 个钉子列里已核对的 40 列（旧包，去钉重切），
    #: 1.5／0.6 命中 38 列、同页别的列报 95 列（1.6／0.6：29 列、41 列；1.4：40 列、177 列）。缺省值时不进参数 dump。
    wide_pair_aspect: float = 1.5
    wide_pair_h: float = 0.6
    #: **并格拦截档**（2026-12-11，CV2，Sheldon 令不等 manager）：缺省关，关时不进参数 dump、产物逐字节不变。开了，报 `cell_wide_pair` 的格在
    #: `cells_foreign` 里记 `hold: true`＋`wide_hold: true`（邻字墨档、列端带框档已拦的不重复记），走与 `foreign_hold_nb` 同一条 hold 路：定字收尾降回待审、
    #: doubt seg_defect、细分 `merged`。要过与 row_segment 同一个形状判据（`jiazhu_split.wide_pair_like`）才拦。QTW 书层 A/B（k13 无 k14，26 册 83 钉列所在页）：拦 102 格，72 格落在真并格 slot，其余 30 格看图约 8 成是并格；非钉 42 页（069/090/105）拦 6 格全是「八」「心」「下」「川」等宽单字——误拦。故只给没有 k14 的书、且接受误拦时用；有 k14（jiazhu_pair_wide_aspect）的书并格已在 row_segment 拆开，不需要它。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：拦截档，QTW 书层 A/B 拦 102 格里有假拦；与 `jiazhu_pair_wide_aspect`（并格判据，书层）成套用，判据只在夹注并格易发的书（全唐文、汉书）上量过，别的书未量，留书层。**
    wide_pair_hold: bool = False
    #: **高置信拦截档**（2026-11-30，CV0；Sheldon 定「高置信时拦下」）：邻字墨 nb ≥ `foreign_hold_nb` 的格在
    #: `cells_foreign` 里记 `hold: true`，定字收尾（`char_decide`，`seed_admit_cell_state._foreign_hold_pass`）把这格（含已机器放行的）降回待审，doubt seg_defect（`pending_reason`＝seg_defect）、
    #: 细分 bleed。0＝关（只记旗）。标定：人审 186 张里 nb≥0.3 史記 6/6、全唐文 4/4、脉经 2/5、朱楓林集 0/1，
    #: 全册约 0.1% 格（ai-team domain/CV/A22/字框怀疑分-2026-11-30/）；脉经书层关。框线墨 out、横线 hl_rows 各书查准都
    #: 不到 0.8，暂不拦。缺省值时不进参数 dump。
    #: **12-01 改缺省关**（CV0）：按「只算大错」口径重算（cut-foreign 0.3.0 人标 467 格，去人钉格与框变了的格）这一档的查准：
    #: 史記 6/7、全唐文 3/3 过 0.5；脉经 2/7、朱楓林集 0/4、殿本 1/36（ZM 五册看图）不过，汉书 1/2 样本太少。版式差别大，
    #: 缺省改 0（只记旗），史記、全唐文书层写 `foreign_hold_nb: 0.3` 开。
    foreign_hold_nb: float = 0.0
    #: 高置信档另要本字墨高（扣掉外来墨后的行跨度÷框高，`cell_foreign` 的 own_h）≥ 它：「一二三六」这类扁字被 cell_shrink
    #: 撑成近方框、罩进上一字末笔，或本字顶笔与上一字末笔粘连被算成外来墨，nb 高却不是切分问题（殿本全量 hold 833 格里扁字约 25%）。
    #: 殿本 84/87/93 册 hold 75 格：扁字 own_h 0.17–0.44（一、二全在 0.31 以下），其余字最低 0.50（CV0 11-30）。0＝不看。缺省值不进参数 dump。
    foreign_hold_min_own_h: float = 0.45
    #: 按字块归属量的邻字墨 `nb_blob`（`cell_foreign.blob_foreign`，CV2 2026-12-01）并排记进 `cells_foreign`：**影子量，不进拦截、
    #: 不加列旗**。已进 `cells_foreign` 的格补记 nb_blob；矩形量没过、nb_blob ≥ `foreign_nb_min` 的格另记一条 hits＝
    #: `cell_foreign_blob`。缺省关（关时不进参数 dump、产物逐字节不变）；CV0 量拦截档查准后再定换不换判据。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：影子量（只记 nb_blob、不拦不加旗），CV0 还在量拦截档查准、再定换不换判据；开着只多记数据，所以不是开关通用性问题而是等 CV0 定口径，先不开。**
    foreign_blob: bool = False
    #: **字框质量模型**（2026-11-30，CV2；**2026-12-09 起缺省开 `cellq_v2`、`seam_mask`、`quality_keep` 0.05，缺省不写 `cell_quality` 的书拦截档为 0＝只打分不拦**；写 `cell_quality: ""` 关，关时相关键都不进参数 dump、不调模型）：
    #: `cell_quality`＝models 目录名（如 `cellq_v1`），空＝关。开了就读 `char_index` 紧框与原图，一页一批过小 CNN
    #: （`gates/cell_quality.py`），每格四个分 foreign／trunc／merge／split。四个分里最大的 ≥ 0.3 的格记进本列
    #: `cells_quality`，列级 `quality_sum`＝这些格最大分之和。旗（不算错）：格级 `cell_quality_low`（最大分 ≥ `quality_flag_min`）、
    #: 列级 `col_quality_low`（有列级判官时＝切错概率 ≥ `quality_col_flag`；没有时＝本列 ≥ `quality_flag_min` 的格有两个以上，或有一格 ≥ 0.9）。
    #: **列级判官**：`quality_calib`＝系数表名（`models/<cell_quality>/col_<名>.json`；缺省空＝不出，没有这份表也不出），
    #: 把本列各格的分聚成特征过逻辑回归，落 `col_score`＝「本列切对」的概率（0–1，只用第二步内的特征；影子键，下游先只读不用，
    #: 与识字、对位的融合归第四步——跨板块接口对齐 2026-11-30 第二节）。
    #: **2026-12-01 更正**：随 #2307 带的 `keben` 系数表标定有泄漏，不要用——正例取的是人钉列，而评测包里这些列已按钉子切好，
    #: 人钉框不收缩、模型普遍给高分，回归学到的是「认人钉列」（六册 175 个人钉列报 174；没钉的列上已知错 27、报 43、对 7）。
    #: 所以缺省改空、人钉格不再打分（`manual_cell_keys`）。按不带钉子的 cut-bench 产物对金标重量（真值＝列全对为假；页多数被格模型
    #: 训练取过干净格，偏乐观）：「一格最大分 ≥0.5」史記 42 报 56 列对 22（召回 22/39）、全唐文 053 报 14 对 13（13/26）、
    #: 脉经 1 报 50 对 22（22/31）；现闸规则旗召回 1.00／0.50／0.87、查准 0.18／0.15／0.11。留一书重拟的列级回归不比
    #: 「一格最大分」好，新系数表等非测试册重训后再出（ai-team domain/CV/A22/字框怀疑分-2026-11-30/字框质量模型.md 12-01 节）。
    #: 拦截（CV0 定口径，只拦格本身）：最大分 ≥ `quality_hold_cell` 的格；另本列 ≥ `quality_hold_col_min` 的格有
    #: `quality_hold_col_n` 个以上时拦这些格（0＝不用这条）。拦的格并进 `cells_foreign` 的 `hold`（`char_decide` 只读它）。
    #: 人钉的格（整列人定框或单格带 `manual` 旗）不打分、不旗、不拦。
    #: 权重 sha（模型表）进参数 dump：权重一换产物就判过期。开着而缺 torch 或权重时报错，不悄悄不算。
    #: 拦截只看这几个头（逗号分隔，取它们的最大分比 hold 门槛）。缺省不含 split：殿本 05 册单格 ≥0.9 的 19 格里 split 头 10 格，
    #: 多是「五下上工井卜」这类笔画简单的字被判成半个字、框其实对；全唐文「二」「八」同样（CV0 2026-12-01，ai-team
    #: domain/CV/CV0/字框质量模型-按版式AB-2026-12-01/）。split 头仍记分、记旗，只是不拦。缺省值不进参数 dump。
    cell_quality: str = "cellq_v2"
    quality_hold_heads: str = "foreign,merge,trunc"
    quality_calib: str = ""
    quality_col_flag: float = 0.15
    quality_flag_min: float = 0.5
    quality_hold_cell: float = 0.9
    quality_hold_col_n: int = 0
    quality_hold_col_min: float = 0.5
    #: 进 `cells_quality` 的最低分（缺省 0.3＝历来口径，不写进参数 dump、产物逐字节不变）。调低（如 0.05）多记低分格（调高则少记；拦截的格总是记），
    #: 不影响旗、拦截档与 `quality_sum`（`quality_sum` 仍只加 ≥0.3 的格）。CV3 3d 的 cell_traits 取头分做校准时用（CV2 12-07）。
    quality_keep: float = 0.05
    #: **列旗拦截**（CV0 2026-12-03）：逗号分隔的列旗前缀（如 `jiazhu_row_split`）。本列切分产物（row_segment）或格级闸
    #: 带以它开头的旗时，本列正文字格全记 `hold`（并进 `cells_foreign`，`hits` 记 `col_flag_hold`），定字收尾降回待审
    #: seg_defect。人钉的格不拦（`manual_cell_keys`）。脉经去钉重切金标页：带 `jiazhu_row_split+N` 的人核列 8 列错 7 列
    #: （书级钩子 row_split 多切、劈字、并格；ai-team domain/CV/A22/出口闸反馈与格级bench-2026-12-02/ 第七节），
    #: 全书只十来列，拦下代价小。缺省空＝关，关时不进参数 dump。
    hold_col_flags: str = ""
    #: **备选切法列也量质量分、也拦**（CV2 2026-12-09）。**2026-12-21 起缺省开**（写 false 关，缺省不进参数 dump；没有备选列〔row_segment `alt_cut` 关〕、或拦截档 `quality_hold_cell`／`quality_hold_col_n` 都是 0 时一点不起作用）。`cell_quality` 开着才有意义。
    #: 列改用备选切法（row_segment `alt_cut`）后，定字收尾读的是备选那份框；而上面的 `cells_quality`／`cells_foreign` 是在主切法的框上量的，
    #: 框不同，所以收尾对备选列一律不压主切法的 hold（`seed_admit_cell_state.foreign_holds`），备选列上分再高的格也放行（后汉书 10:214:5、
    #: 10:37:1、25:62:7 共 8 格质量分 ≥0.8 仍放行，`quality_hold_cell` 0.8 拦不住）。开了以后备选列按备选框另量一遍，过拦截档的格记进
    #: 产物 `alt_quality`，收尾在备选那一遍按 (列, alt_id) 读它拦下。
    quality_hold_alt: bool = True
    #: **质量分拦截要「环墨连通」才算**（CV2 2026-12-11，WYG 汉书／后汉书 bleed 抽验：约 65% 是邻字或栏线笔画挨着框、字完整在框内的误挂）。缺省 0＝关（关时不进
    #: 参数 dump、产物逐字节不变）。>0（页宽的百分比）：`cell_quality` 过拦截档（`quality_hold_cell`／`quality_hold_col_*`）的格，再量框外一圈（宽 `aspect_ring_pct`% 页宽、
    #: 至少 2px）里**与框内笔画连通**的墨（`cell_foreign.ring_connected_ink`：按原图 8 连通，折线抹掉的框内像素不算）；连通墨点数÷环宽÷页宽×100 < 它的格不拦
    #: （框完整套住了自己的连通块：字没被框边切断、也没和邻字／栏线粘住；cells_quality 里 hold 记 false，其余分照记）。靠框内不连通的邻字／栏线墨拦下的
    #: 格因此放行。仍拦：笔画穿出框边（截字、粘邻字、带框线）。盲区：字的几块笔画互不连通（「高」上头一点一横、「書」下半）被截时圈里碰不到连通墨，也会放行；
    #: 夹注 a/b 上下两个小字并进一格也放行（走夹注半格算法）。建议书／组层写 1.0。汉书 28／29／31／33 册 cv0.10.50 包 126 个质量拦截格：≥1.0 仍拦 45、放行 81（≥0.5 拦 55）；看图抽看放行的格，真错约 13（多是夹注上下并格、笔画互不连通的截字），其余字完整在框内；后汉书 05／09 册 273 格：≥1.0 仍拦 139（正文 88/160、夹注 51/113）。
    quality_hold_ring_min: float = 0.0
    #: **印区格不拦 bleed**（CV2 2026-12-16，WYG 后汉书题名页：03:7/127、05:161、09:9、13:173、16:59 带大方印，印泥碎墨让字框质量分／邻字墨 nb 虚高，
    #: 整页 23–31 格被拦成待审 seg_defect/bleed，看图框都对）。缺省关（关时不进参数 dump、产物逐字节不变）。开着：带 `seal_region` 旗的格（大印、小印压着的格，
    #: 与 `occluded` 同口径）不记质量拦截（`cells_quality.hold`、`cells_foreign.hold` 都不置；分与旗照记）、也不记邻字墨拦截（`foreign_hold_nb`）；
    #: 这些格仍走遮挡档——没整理本字的留待审（occluded_no_ref），有整理本字的按 `occluded_with_ref` 放行。列端框线拦截、并格拦截不受影响。
    #: 代价：大印下真切坏的格不再被本闸拦（印下字块本来不进字形库）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：放行放宽类（带印格不记质量／邻字墨拦截），按降人审口径门槛不放宽，本项只在写本（印多压字）书层开：文渊阁组层 wenyuange 已开；别的书（刻本、印少）开了会把真切坏的格放过，故不通用。**
    seal_no_hold: bool = False


    @model_validator(mode="before")
    @classmethod
    def _score_only_when_cellq_default(cls, data):
        """**缺省开 cellq_v2 只打分不拦**（CV2 2026-12-09，Sheldon 令「格子尽量多带 cell-trait」）：配置没写 `cell_quality`（用缺省）
        又没写 `quality_hold_cell` 时，拦截档缺省 0＝只记分、不拦格，所以缺省开不会让任何书多拦格。
        配置显式写了 `cell_quality`（文渊阁组、史記、脉经 2 等）的，`quality_hold_cell` 仍缺省 0.9，行为同前。"""
        if isinstance(data, dict) and "cell_quality" not in data and "quality_hold_cell" not in data:
            data = {**data, "quality_hold_cell": 0.0}
        return data

    @model_serializer(mode="wrap")
    def _drop_off_overrides(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            if not self.expected_cols_pages:
                d.pop("expected_cols_pages", None)
            if not self.table_cols:
                d.pop("table_cols", None)
            for k, off in (("touching_min", 1), ("improvable_min", 1), ("short_cell_ratio", 0.0),
                           ("tall_cell_ratio", 0.0), ("split_pair_ratio", 0.0),
                           ("jiazhu_seam_off", 0.0), ("height_dev_lo", 0.0), ("height_dev_hi", 0.0), ("height_dev_min_n", 5),
                           ("end_ink_rows", 60)):
                if getattr(self, k) == off:
                    d.pop(k, None)
            if not self.judge_net:
                d.pop("judge_net", None)
                d.pop("judge_min", None)
            if self.cut_inward_inner_rule:
                d.pop("cut_inward_inner_rule", None)     # 缺省开：开着不进 dump（参数指纹同加参数前），写 false 才进
            if self.cut_inward_gap_exempt:
                d.pop("cut_inward_gap_exempt", None)     # 同上
            if self.cut_inward_gap_blob:
                d.pop("cut_inward_gap_blob", None)       # 同上
            for k_ in ("jiazhu_lone", "jiazhu_lone_roster", "seam_band_erase"):
                if getattr(self, k_):
                    d.pop(k_, None)                      # 缺省开（2026-12-21）：开着不进 dump，写 false 才进
            if not self.seam_band_erase or (self.seam_band_frac == 0.7 and self.seam_band_pad == 1):
                d.pop("seam_band_frac", None)
                d.pop("seam_band_pad", None)
            if self.seam_mask or not (self.foreign_ink or self.cell_quality):
                d.pop("seam_mask", None)                 # 缺省开（2026-12-09 起）不进 dump，写 false 才进；两项自检都关着时这个键没有意义
            if self.foreign_hold_nb == 0.0:
                d.pop("foreign_hold_nb", None)
            if not self.seal_no_hold:
                d.pop("seal_no_hold", None)              # 缺省关不进 dump
            if self.foreign_hold_min_own_h == 0.45:
                d.pop("foreign_hold_min_own_h", None)
            if self.nonchar_thick_max == 0.005 or not self.foreign_ink:
                d.pop("nonchar_thick_max", None)
            if self.nonchar_stroke_pct == 0.12 or not self.foreign_ink or self.nonchar_thick_max <= 0:
                d.pop("nonchar_stroke_pct", None)
            if self.overlap_ratio == 0.1:
                d.pop("overlap_ratio", None)
            if self.edge_ink_min == 0.0 or not self.foreign_ink:
                d.pop("edge_ink_min", None)
            if self.edge_ink_pct == 0.07 or not self.foreign_ink or self.edge_ink_min <= 0:
                d.pop("edge_ink_pct", None)
            if not self.wide_pair_hold:
                d.pop("wide_pair_hold", None)
            if self.wide_pair_aspect == 1.5 and self.wide_pair_h == 0.6:
                d.pop("wide_pair_aspect", None)
                d.pop("wide_pair_h", None)
            elif self.wide_pair_aspect <= 0:
                d.pop("wide_pair_h", None)
            if self.aspect_hi == 1.6 and self.aspect_lo == 0.42 and self.aspect_ring_min == 0.15 and self.aspect_ring_pct == 0.09:
                for k_ in ("aspect_hi", "aspect_lo", "aspect_ring_min", "aspect_ring_pct"):
                    d.pop(k_, None)
            elif self.aspect_hi <= 0:
                for k_ in ("aspect_lo", "aspect_ring_min", "aspect_ring_pct"):
                    d.pop(k_, None)
            if self.ring_flag_min <= 0 or not self.foreign_ink:
                d.pop("ring_flag_min", None)
            if self.side_clip_min <= 0 or not self.foreign_ink:
                d.pop("side_clip_min", None)
                d.pop("side_clip_cells", None)
            if self.end_frame_rows == 1 or not self.foreign_ink:
                d.pop("end_frame_rows", None)
            if self.end_frame_hold_rows <= 0 or not self.foreign_ink:
                d.pop("end_frame_hold_rows", None)
            if not self.cell_quality:
                for k in ("cell_quality", "quality_hold_heads", "quality_calib", "quality_col_flag", "quality_flag_min", "quality_hold_cell",
                          "quality_hold_col_n", "quality_hold_col_min", "quality_keep"):
                    d.pop(k, None)
            else:
                if self.quality_keep == QUALITY_KEEP_DEFAULT:
                    d.pop("quality_keep", None)
                if self.quality_hold_heads == "foreign,merge,trunc":
                    d.pop("quality_hold_heads", None)
                d["cell_quality_sha"] = cellq.weight_sha(self.cell_quality)
                if self.quality_calib:
                    d["quality_calib_sha"] = cellq.calib_sha(self.cell_quality, self.quality_calib)
                    _wc = cellq.load_calib(self.cell_quality, self.quality_calib)
                    if cellq.is_w_calib(_wc):          # 文渊阁列级判官还依赖字间线判官权重：权重一换产物就判过期
                        d["quality_bnet_sha"] = cellq._registry_sha(f"models/{_wc.get('bnet') or cellq.BNET_DEFAULT}/model.pt")
            if not self.hold_col_flags:
                d.pop("hold_col_flags", None)
            if self.quality_hold_alt or not self.cell_quality:
                d.pop("quality_hold_alt", None)          # 缺省开（2026-12-21）：开着不进 dump，写 false 才进
            if self.quality_hold_ring_min <= 0 or not self.cell_quality:
                d.pop("quality_hold_ring_min", None)
            if not (self.foreign_blob and self.foreign_ink):
                d.pop("foreign_blob", None)
            if not self.foreign_ink:
                for k in ("foreign_ink", "foreign_nb_min", "foreign_out_min", "frame_line_rows", "foreign_hold_nb",
                          "foreign_hold_min_own_h"):
                    d.pop(k, None)
        return d


@register_step
class CutGateStep(Step):
    spec = StepSpec(
        id="cut_gate", title="2 切字出口闸（列级质量＋格级判据）", version="1.0", unit="column",
        consumes=("column_geometry", "column_windows", "column_bands", "column_ends", "column_image", "column_raw", "cells",
                  "border_detect_gate_manifest"),
        optional_consumes=("line_index", "char_index", "raw_page"),
        produces=("gate_manifest", "row_segment_gate_manifest"),
        params=CutGateParams,
        code_deps=("open_guji_cv.impl.keben.column_pair_merge", "open_guji_cv.gates.row_segment_gate", "open_guji_cv.seg.side_cut",
                   "open_guji_cv.impl.keben.jiazhu_split", "open_guji_cv.steps._colview", "open_guji_cv.impl.keben.boundary_net",
                   "open_guji_cv.gates.cell_foreign", "open_guji_cv.gates.cell_quality", "open_guji_cv.seg.end_ink",
                   "open_guji_cv.seg.end_rule"),
        book_deps=("period_prior", "expected_cols", "chars_per_line"),
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: CutGateParams = ctx.params_for(self)  # type: ignore[assignment]
        geom: GateManifest = ctx.product("column_geometry", page)
        cells = ctx.product("cells", page) if ctx.has_product("cells", page) else None
        remapped = {cc.col for cc in (cells.columns if cells is not None else [])
                    if "manual_cells_remapped" in (cc.flags or [])}
        wins: PageWindows = merged_windows(ctx, page)
        cols = wins.columns
        gcols = {g.col: g for g in geom.columns}
        # 人钉的列不算（整列人定框的列带 `manual_cells` 旗；听人的，不当切错）
        n_cut = {cc.col: sum(1 for x in cc.cells if x.kind != "blank")
                 for cc in (cells.columns if cells is not None else []) if "manual_cells" not in (cc.flags or [])}
        expected = p.expected_cols_pages.get(page) or p.expected_cols or ctx.book.expected_cols
        page_gate1 = ctx.product("border_detect_gate_manifest", page)
        if has_pair_merged(page_gate1.flags) and page_gate1.expected_cols == expected - 1:
            expected = page_gate1.expected_cols
        widths, med_w = list(geom.column_widths), geom.median_width
        period, ref_w = geom.period, geom.ref_w
        tc_spec = p.table_cols.get(page) if p.table_cols else None
        table_cols = set(_expand_pages(list(tc_spec))) if tc_spec else set()
        page_reject = list(geom.reject)
        if page_gate1.page_type_policy != "skip" and cols and p.count_mode != "detected" and len(cols) != expected:
            page_reject.append(f"column_count：只探出 {len(cols)} 列（版式应为 {expected}）")
        page_ok = not page_reject
        page_flags = list(geom.flags)
        wide_cols = {c.col: (w - med_w) / med_w
                     for c, w in zip(cols, widths)
                     if med_w and abs(w - med_w) > p.width_tol * med_w}
        non_body: dict[int, tuple[str, str]] = {}
        for g in geom.columns:
            if any(r.startswith(TABLE_COLUMN_REJECT) for r in g.reject):
                non_body[g.col] = ("table", "")
            elif any(r.startswith("non_body_column") for r in g.reject):
                non_body[g.col] = ("margin", "")

        jz_fracs: dict[int, float] = {}
        for c in cols:
            if c.col in non_body:
                continue
            if c.col not in wide_cols and c.side_floor <= p.side_floor_max:
                continue
            try:
                cleaned = ctx.image("column_image", column_key(page, c.col))
            except Exception:
                continue
            jz_fracs[c.col] = round(jiazhu_column_frac(
                cleaned, c.band, c.border_top_in_column, c.border_bottom_in_column,
                period, ref_w, p.ink_threshold), 3)

        recs: list[GateColumn] = []
        for c in cols:
            reasons: list[str] = []
            flags: list[str] = []
            reasons.extend(r for r in gcols[c.col].reject if not r.startswith("页级未过"))
            if not page_ok:
                reasons.append("页级未过 L1")
            # **夹注列豁免**（2026-09-17）：L1c 与 L2 都建立在「正文列 = 一列
            # 居中的大字」这个前提上——L1c 认为超宽是圈进了界行，L2 认为两侧
            # 外沿有墨是列窗没对齐。**大段双行小注把这两个前提同时打破**：
            # 两个小字并排合起来本来就顶满列宽（两侧外沿当然有墨），排得密的
            # 列文字带也确实比正文列宽。
            # 实锤：bxgb p56c1/c2、p8c13 三列被这两条拒掉，Step3 根本没跑；
            # 绕过闸直接切，夹注 a/b 全部切对（p56c2 读序出来正是
            # 「二里此云過永康數里飯至李」），是闸在丢好数据，不是切分不行。
            # 判据用 `jiazhu_column_frac`——全书 931 列实测普通列 p99 0.048、
            # 这三列 0.44/0.76/1.00，两个分布中间空一大档（标定见
            # `jiazhu_split.COLUMN_FRAC_T`）。
            # ⚠️ 只豁免这两条**几何前提被版式打破**的闸；L0c（版心/页边，版式
            # 事实）与 L2b（噪点 flag）不在豁免范围内——版心就算印得像夹注也
            # 不是正文。
            jz_frac = jz_fracs.get(c.col, 0.0)
            is_jiazhu_col = jz_frac >= p.jiazhu_frac_min
            double_wide = (p.double_width_ratio > 0 and med_w and c.col not in non_body
                           and (c.band[1] - c.band[0]) >= p.double_width_ratio * med_w)
            if double_wide:
                # 先于豁免：两倍宽不是夹注列，豁免撤销；拒收让人看，Step3 不对它硬切。
                is_jiazhu_col = False
                reasons.append(
                    f"double_width：本列文字带宽 {c.band[1] - c.band[0]:.0f}px 是本页中位数 "
                    f"{med_w:.0f}px 的 {(c.band[1] - c.band[0]) / med_w:.1f} 倍，疑为两列正文并成一列"
                    "（夹注列宽仍是一列，不享豁免）")
            if is_jiazhu_col:
                flags.append(f"column_width/side_ink 豁免：本列 {jz_frac:.0%} 的非空白格呈双列小字，"
                             "判为夹注列（两侧顶满列宽是版式如此，不是列窗没对）")
            if c.col in wide_cols and not is_jiazhu_col:
                band_w = c.band[1] - c.band[0]
                # flag 级，不进 reject（2026-09-19 从 block 降下来，与 side_ink 同一轮）。
                # 判词是「多半圈进了界行/夹注双栏」——**「多半」不足以 block**。
                # vol02 实测被它拦下的 4 列（p3c1 +31%、p160c4 +16%、p177c2 +39%、
                # p178c4 +25%）逐列看图：全是干净的单列正文，宽只是因为它们是
                # 边列、窗口带进了版框内侧的余白。强行送进 Step3 四列全部有解、
                # 切出满格 21 slot。
                flags.append(f"column_width：本列文字带宽 {band_w}px 偏离本页中位数 "
                             f"{med_w:.0f}px {wide_cols[c.col]:+.0%}"
                             "（可能圈进了界行/夹注双栏，flag 不算错）")
            band_w = c.band[1] - c.band[0]
            if med_w and band_w < p.narrow_ratio * med_w and not is_jiazhu_col \
                    and c.col not in non_body:
                msg = (f"column_narrow：本列文字带宽 {band_w:.0f}px 不到本页中位数 {med_w:.0f}px 的 "
                       f"{p.narrow_ratio:.0%}（{band_w / med_w:.0%}），列界多半切进了字里")
                (reasons if p.narrow_reject else flags).append(msg)
            if c.side_floor > p.side_floor_max and not is_jiazhu_col:
                # flag 级，不进 reject（2026-09-19 从 block 降下来）。判据本身没错——
                # vol02 58 条 column-warp 金标上 >0.045 命中 1/3 mixed、0/55 clean 误伤——
                # 错的是**后果**：block 把整列丢掉，而这一层量的「两侧还有墨」多半是
                # 界行没剥干净或纸面污渍，**不影响 Step3 切字缝**。vol02 实测被它拦下的
                # 21 列（p3/160/177/178/188）**强行送进 Step3 全部 21/21 有解**，每列
                # 切出满格 21 slot、12~21 个字格——等于白丢了约 400 个字。
                # 与 `stamp_noise` / `frame_residue` 同一纪律：没验证过「超标必错」的
                # 判据只标记、不硬拦（那两条的注释里写着同样的理由）。
                flags.append(f"side_ink：两侧最低墨占比 {c.side_floor:.4f} > {p.side_floor_max}"
                             "（界行没剥干净或纸面污渍，flag 不算错）")
            if p.cut_inward_max_px > 0 and c.col not in non_body and not is_jiazhu_col:
                try:
                    raw = ctx.image("column_raw", column_key(page, c.col))
                except Exception:
                    raw = None
                pts = (side_cut_points(raw, c.border_top_in_column, c.border_bottom_in_column, p.ink_threshold,
                                       p.cut_probe_margin) if raw is not None else None)
                if pts is not None:
                    if p.cut_inward_inner_rule:
                        pts = inner_rule_points(raw, pts, c.border_top_in_column, c.border_bottom_in_column,
                                                p.ink_threshold, p.cut_probe_margin)
                    d_l, d_r = c.band[0] - pts[0], pts[1] - c.band[1]
                    if p.cut_inward_gap_exempt and max(d_l, d_r) > p.cut_inward_max_px:
                        ex_l, ex_r = inward_gap_exempt(raw, c.band, pts, c.border_top_in_column,
                                                       c.border_bottom_in_column, p.ink_threshold, p.cut_probe_margin,
                                                       blob=p.cut_inward_gap_blob)
                        d_l, d_r = (0 if ex_l else d_l), (0 if ex_r else d_r)
                    if max(d_l, d_r) > p.cut_inward_max_px:
                        side = "左" if d_l >= d_r else "右"
                        reasons.append(
                            f"cut_too_inward：{side}切点比框内缘之后最少墨处靠里 {max(d_l, d_r):.0f}px"
                            f"（> {p.cut_inward_max_px:g}px），疑似切进字里")
            if c.stamp_noise > p.stamp_noise_max:
                # flag 级，不进 reject：只在 115 列金标上验证过背景印章这一种机制，
                # 未见过的书页上有没有误伤先例不确定，先标记攒人审证据，不硬拦。
                flags.append(f"stamp_noise：整列噪点密度 {c.stamp_noise:.4f} > {p.stamp_noise_max}"
                             "（疑似背景印章污染，flag 不算错）")
            # 端部残留版框墨：`column_border_trim` 判「怎么削」，这一条验「削干净没有」。
            # flag 不 block，三条理由：(1) b 档那 9 个端口是**已知的图像极限**
            # （框与字粘连成一个连通体，按红线不能剥，见 frame-strip README），
            # 拦下来等于永久卡死；(2) 框墨留在列图里不影响切分本身——Step3 切的是
            # 字缝，框墨在格子边缘，真正受影响的是 Step4 字块质量，那步有
            # `strip_frame_debris`；(3) 闸的既有纪律就是「图像极限只标记不拦」。
            #
            # **非正文列不标**（2026-09-19，实跑定的）：版心（书口）那一列本来
            # 就横贯着版框线，判据当然命中，可「版心里有框墨」不是缺陷、也没人
            # 要去修它。bxgb 全书 53 个命中里 43 个是 c10 版心，占 81%——照单
            # 全收等于让裁决台 5 条里有 4 条是废话，真正要看的 10 条正文列反而
            # 被淹掉。这一列已经由 `non_body_column` 拒收，不必再叠一个 flag。
            residue = [] if c.col in non_body else [
                (end, run) for end, run in
                (("上", c.frame_residue_top), ("下", c.frame_residue_bottom))
                if run >= p.frame_residue_min_run]
            if residue:
                flags.append("frame_residue：" + "、".join(
                    f"{end}端残留满宽段 {run} 行" for end, run in residue)
                    + f"（≥{p.frame_residue_min_run} 行判为版框没削干净，flag 不算错）")
            gk = gcols[c.col].col_kind
            if gk not in (None, "body", "table") and n_cut.get(c.col, 0):
                # 非正文列被切出字框（2026-12-01，CV2 Q12）：`column_geometry.col_kind_guess` 认出本列位不是正文（版心、假竖线
                # 劈开的半列；第一步判的也算），而 row_segment 仍给它切出了字框（没开 `col_kind_route`）。整列人钉的不记。flag 不拦。
                label = {"banxin": "版心", "split": "假竖线劈开的半列", "edge": "版框外页边"}.get(gk, gk)
                flags.append(f"nonbody_cut：本列位判为{label}（{gcols[c.col].col_kind_src}），不是正文，却切出了 "
                             f"{n_cut[c.col]} 个字框")
            if c.col in remapped:
                # 人钉的格按列图几何变化换算过（row_segment 1.54 起，v0.9.6 钉子护栏），只记不拦，口径同 row_segment_gate
                flags.append("manual_cells_remapped：人钉的格按列图几何变化换算到新列图，位移超过 3px，待人核")
            if p.tier == "gold":
                reasons.append("human_verdict：金标准入尚未接入（P2）")
            if c.col in table_cols and c.col in non_body and non_body[c.col][0] == "table":
                # 半文半表页的表格列只留拒因（L0t），不叠列宽、侧墨、噪点这类 flag
                flags = []
            recs.append(gcols[c.col].model_copy(update={
                "admitted": not reasons, "reject": reasons, "flags": flags, "tier": p.tier}))
        manifest = GateManifest(
            page=page, admitted=page_ok, reject=page_reject, flags=page_flags,
            period=period, ref_w=ref_w, period_from_prior=geom.period_from_prior,
            column_widths=widths, median_width=med_w, columns=recs, contract=geom.contract)
        out: dict[str, BaseModel] = {"gate_manifest": manifest}
        out.update(STEPS["row_segment_gate"].run_page(ctx, page))     # 格级判据，实现沿用
        if (p.touching_min != 1 or p.improvable_min != 1 or p.short_cell_ratio > 0 or p.judge_net
                or p.tall_cell_ratio > 0 or p.jiazhu_lone or p.split_pair_ratio > 0 or p.end_ink_rows
                or p.overlap_ratio > 0 or p.ring_flag_min > 0 or p.jiazhu_seam_off > 0 or p.height_dev_lo > 0 or p.height_dev_hi > 0):
            def col_img(col):
                try:
                    return ctx.image("column_image", column_key(page, col))
                except Exception:
                    return None
            book_flag_thresholds(out["row_segment_gate_manifest"], cells, p, col_img)
        if p.foreign_ink:
            if ctx.has_product("char_index", page):
                foreign_flags(ctx, page, out["row_segment_gate_manifest"], cells, p)
            else:
                _log.info("cut_gate p%04d：没有 char_index（cell_shrink 没跑），字框外来墨旗不加", page)
        if p.cell_quality:
            if ctx.has_product("char_index", page):
                quality_flags(ctx, page, out["row_segment_gate_manifest"], cells, p)
            else:
                _log.info("cut_gate p%04d：没有 char_index（cell_shrink 没跑），字框质量分不算", page)
        if p.hold_col_flags:
            if ctx.has_product("char_index", page):
                col_flag_holds(ctx, page, out["row_segment_gate_manifest"], cells, p)
            else:
                _log.info("cut_gate p%04d：没有 char_index（cell_shrink 没跑），列旗拦截不做", page)
        return out


#: 细内线判据：脊的墨占比至少这么多才算线（网点图里细线是点状的，全唐文 053 p148c9 峰值 0.26）
INNER_RULE_PEAK = 0.05
#: 脊最宽占列宽这么多（再宽就是字了）；脊后要有这么多像素的全空谷（整列高度上所有字在同一 x 都留空，只有线后才会）
INNER_RULE_W = 0.06
INNER_RULE_GAP = 4
#: 探针切点之后这么宽（列宽比例）以内找脊
INNER_RULE_REACH = 0.2
INNER_RULE_LOW = 0.01


def inner_rule_points(raw, pts, top: float, bottom: float, ink_threshold: int = 128, row_margin: int = 60,
                      inset: int = 2) -> tuple[int, int]:
    """`side_cut_points` 的探针切点 → 认了细内线之后的探针切点（没有细内线的一侧原样返回）。

    投影口径同探针（上下边框之间、各留 `row_margin` 行）。从探针切点往里：先是空的，然后一条窄脊（峰 ≥ `INNER_RULE_PEAK`、
    宽 ≤ `INNER_RULE_W`×列宽），脊后连着 ≥ `INNER_RULE_GAP` 像素墨占比 ≤ `INNER_RULE_LOW` → 这是版框的细内线，切点挪到脊后。
    """
    h, w = raw.shape[:2]
    y0, y1 = int(max(0, top)) + row_margin, int(min(h, bottom)) - row_margin
    if y1 - y0 < 200:
        return pts
    prof = (raw[y0:y1] < ink_threshold).mean(axis=0)
    out = []
    for side, x in (("L", pts[0]), ("R", w - pts[1])):       # x：从该侧边缘数起的探针切点
        q = prof if side == "L" else prof[::-1]
        lim = min(len(q), x + int(INNER_RULE_REACH * w))
        i = x
        while i < lim and q[i] <= INNER_RULE_LOW:
            i += 1
        j = i
        while j < lim and q[j] > INNER_RULE_LOW:
            j += 1
        ok = (i < lim and j < lim and j - i <= max(8, int(INNER_RULE_W * w)) and float(q[i:j].max()) >= INNER_RULE_PEAK
              and j + INNER_RULE_GAP <= len(q) and float(q[j:j + INNER_RULE_GAP].max()) <= INNER_RULE_LOW)
        out.append(j + inset if ok else x)
    return out[0], w - out[1]


#: 空谷豁免：切点与探针之间那一条里有墨的行不到这么多 → 算没有墨
INWARD_EMPTY_ROWS = 0.002
#: 细长竖线：有墨的行里 95% 分位的逐行墨宽 ≤ max(6px, 这么多×列宽)（全唐文 039 p165c6 界行残段最宽 5px，同宽一条字身 90% 分位 11px）
INWARD_LINE_W = 0.02
#: 细长竖线：有墨的行（去掉两头各 5%）上下跨度 ≥ 这么多×参与投影的行数（一个字约占 1/20）
INWARD_LINE_SPAN = 0.2


#: 按连通块判的空谷豁免（`cut_inward_gap_blob`）。量都按列宽 w 折算（殿本列宽约 186px）。
#: 细竖线：块的逐行墨宽 95 分位 ≤ max(6px, 这么多×w)，且高 ≥ 3 倍宽——界行残段、裂纹，长短不论（殿本竖画宽约 13px，过不了）
BLOB_LINE_THIN = 0.045
#: 粗一点的线（界行残墨连成 9–11px 宽）：逐行墨宽 ≤ 这么多×w，但要比一个列宽还高（比任何一笔都长）
BLOB_LINE_WIDE = 0.065
#: 小墨点：面积 ≤ 这么多×w²（约 200px²）且长边 ≤ `BLOB_SPECK_SIDE`×w（约 22px）
BLOB_SPECK_AREA = 0.006
BLOB_SPECK_SIDE = 0.12
#: 版框上的鼓包：块连到探针外侧（版框那边），伸进切点里侧不超过 这么多×w（约 9px；殿本 04:31:7 版框上一个 17×21 的墨点伸进 6px）。粘在版框上的字会伸进去几十像素，不算
BLOB_BUMP_DEPTH = 0.05


def _gap_blob_exempt(ink: np.ndarray, band, pts, w: int) -> tuple[bool, bool]:
    """`inward_gap_exempt` 的连通块判据：`ink`＝参与投影的那些行的墨（bool），返回左、右能不能豁免。"""
    import cv2

    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    out = []
    for side, a, b in (("L", int(pts[0]), int(band[0])), ("R", int(band[1]), int(pts[1]))):
        if b <= a:
            out.append(False)
            continue
        z0, z1 = (a, min(w, b + INNER_RULE_GAP)) if side == "L" else (max(0, a - INNER_RULE_GAP), b)
        ok = True
        for i in np.unique(lab[:, z0:z1]):
            if i == 0:
                continue
            x, y, wd, hh, area = (int(v) for v in st[i])
            rows = (lab[y:y + hh, x:x + wd] == i).sum(axis=1)
            rw = float(np.percentile(rows[rows > 0], 95))
            depth = (x + wd - b) if side == "L" else (a - x)          # 伸进切点里侧多少
            outer = (x < a) if side == "L" else (x + wd > b)          # 连到探针外侧
            line = ((rw <= max(6.0, BLOB_LINE_THIN * w) and hh >= 3 * max(rw, 4.0))
                    or (rw <= BLOB_LINE_WIDE * w and hh >= w))
            speck = area <= BLOB_SPECK_AREA * w * w and max(hh, wd) <= BLOB_SPECK_SIDE * w
            bump = outer and depth <= BLOB_BUMP_DEPTH * w
            if not (line or speck or bump):
                ok = False
                break
        out.append(ok)
    return out[0], out[1]


def inward_gap_exempt(raw, band, pts, top: float, bottom: float, ink_threshold: int = 128,
                      row_margin: int = 60, blob: bool = True) -> tuple[bool, bool]:
    """`cut_too_inward` 各侧（左、右）能不能豁免：切点以外到探针之间没有字的墨，切线也没压着字。

    投影口径同探针。`blob`（缺省，`cut_inward_gap_blob`）：切点与探针之间那一条连同切点里侧 `INNER_RULE_GAP` 像素里，
    每个连通块都是细竖线、小墨点或版框上的鼓包（`BLOB_*`）才豁免；块按整列的墨连通，伸进里侧的字身一看就不是这三种。
    `blob=False`＝旧判据，一侧豁免要两条都满足：切点里侧 `INNER_RULE_GAP` 像素墨占比都 ≤ `INNER_RULE_LOW`（切线没压着墨）；
    切点与探针之间那一条没有墨（有墨行 ≤ `INWARD_EMPTY_ROWS`），或者只有细长竖线（见 `INWARD_LINE_W`、`INWARD_LINE_SPAN`）。
    """
    h, w = raw.shape[:2]
    y0, y1 = int(max(0, top)) + row_margin, int(min(h, bottom)) - row_margin
    if y1 - y0 < 200:
        return False, False
    ink = raw[y0:y1] < ink_threshold
    if blob:
        return _gap_blob_exempt(ink, band, pts, w)
    prof = ink.mean(axis=0)
    out = []
    for a, b, inside in ((int(pts[0]), int(band[0]), prof[int(band[0]):int(band[0]) + INNER_RULE_GAP]),
                         (int(band[1]), int(pts[1]), prof[max(0, int(band[1]) - INNER_RULE_GAP):int(band[1])])):
        if b <= a or len(inside) < INNER_RULE_GAP or float(inside.max()) > INNER_RULE_LOW:
            out.append(False)
            continue
        cnt = ink[:, a:b].sum(axis=1)
        ys = np.flatnonzero(cnt)
        if len(ys) <= INWARD_EMPTY_ROWS * len(cnt):
            out.append(True)
            continue
        thin = float(np.percentile(cnt[ys], 95)) <= max(6.0, INWARD_LINE_W * w)
        span = float(np.percentile(ys, 95) - np.percentile(ys, 5))
        out.append(bool(thin and span >= INWARD_LINE_SPAN * len(cnt)))
    return out[0], out[1]


def _wide_pair_shape(gray, box, thr: int, aspect: float) -> bool:
    """并格拦截档的第二道门：与 row_segment `jiazhu_pair_wide_aspect` 同一个形状判据（`jiazhu_split.wide_pair_like`：去薄框线后宽高比、
    墨高 ≥0.6 格高、格高中段墨宽 ≥0.8 格宽、中缝几乎全白）。「人」「八」「正」「上」这类宽扁单字过不了，不拦。"""
    from ..impl.keben import jiazhu_split as js
    x0, y0, x1, y1 = box
    patch = gray[max(0, y0):y1, max(0, x0):x1]
    return patch.size > 0 and js.wide_pair_like(patch, thr, aspect)


def _seam_band_clean(gray: np.ndarray, chars, p: CutGateParams) -> np.ndarray:
    """`seam_band_erase`：把整页横向通栏黑缝的行抹白（只动所有字框上下范围之内的行），返回新图；没有就原样返回。"""
    if not p.seam_band_erase:
        return gray
    from .cell_foreign import seam_band_rows
    W = gray.shape[1]
    ys = [(to_tl(c.bbox_page, W)[1], to_tl(c.bbox_page, W)[3]) for col in chars.columns for c in col.chars
          if c.cell_type == "char" and c.bbox_page]
    if not ys:
        return gray
    y_lo, y_hi = min(a for a, _ in ys), max(b for _, b in ys)
    margin = max(12, int(0.03 * (y_hi - y_lo)))
    if y_hi - y_lo <= 2 * margin:
        return gray
    rows = seam_band_rows(gray, page_threshold(gray), y_lo + margin, y_hi - margin, p.seam_band_frac, p.seam_band_pad)
    if rows is None or not rows.any():
        return gray
    out = gray.copy()
    out[rows] = 255
    return out


def foreign_flags(ctx: RunContext, page: int, man, cells, p: CutGateParams) -> None:
    """字框外来墨自检（见 `CutGateParams.foreign_ink`）：就地给格级闸各列加旗，只加旗、不动拦。"""
    try:
        chars = ctx.product("char_index", page)
        gray = ctx.raw_page(page)
    except Exception:
        return
    if gray is None or getattr(gray, "ndim", 0) != 2:
        return
    gray = _seam_band_clean(gray, chars, p)
    W = gray.shape[1]
    thr = page_threshold(gray)
    periods = {cc.col: cc.period for cc in (cells.columns if cells is not None else [])}
    kern = stroke_kernel(W, p.nonchar_stroke_pct) if p.nonchar_thick_max > 0 else 0
    pinned_all = manual_cell_keys(cells) if p.wide_pair_aspect > 0 else set()
    pinned = manual_cell_keys(cells) if p.side_clip_min > 0 else set()
    # 左右沿量法要扣掉落在别的列字框里的墨（邻列的字笔画伸过来接上，不是本格留在外面的半个字）
    page_boxes = ({col.col: [to_tl(c.bbox_page, W) for c in col.chars if c.cell_type == "char" and c.bbox_page] for col in chars.columns}
                  if p.side_clip_min > 0 else {})
    end_ink = end_ref_w = None
    if p.end_frame_rows > 0:
        end_ink = (gray < END_RULE_INK).astype(np.uint8)
        ws_ = sorted(c.bbox_page[2] - c.bbox_page[0] for col in chars.columns for c in col.chars
                     if c.cell_type == "char" and c.bbox_page and not c.sub)
        end_ref_w = ws_[len(ws_) // 2] if ws_ else None
    clipped: dict[int, list[str]] = {}
    found: dict[int, dict[str, list[str]]] = {}
    per_cell: dict[int, list[CellForeign]] = {}
    ring_all: dict[int, list[list]] = {}
    for col in chars.columns:
        chs = [c for c in col.chars if c.cell_type == "char" and c.bbox_page]
        boxes = [to_tl(c.bbox_page, W) for c in chs]
        others = [bb for k, v in page_boxes.items() if k != col.col for bb in v]
        blob = _blob_scores(ctx, page, col.col, chs) if p.foreign_blob else {}
        erase = _seam_masks(cells, col.col, chs, boxes) if p.seam_mask else [None] * len(chs)
        ends: dict[int, list[str]] = {}
        if end_ink is not None and chs:
            col_x = (min(b[0] for b in boxes), max(b[2] for b in boxes))
            smin, smax = min(c.slot for c in chs), max(c.slot for c in chs)
            for i, c in enumerate(chs):
                if any(f == "seal_region" or f.startswith(("straddle:", "straddle_into:")) for f in (getattr(c, "flags", None) or [])):
                    continue
                ends[i] = (["head"] if c.slot == smin else []) + (["tail"] if c.slot == smax else [])
        for i, c in enumerate(chs):
            f = foreign_ink(gray, boxes[i], boxes, i, periods.get(col.col), thr, erase=erase[i])
            tag = f"{c.slot}{c.sub or ''}"
            hit = found.setdefault(col.col, {})
            names = []
            nbb = blob.get(i)
            if f["nb"] >= p.foreign_nb_min:
                hit.setdefault("cell_foreign_ink", []).append(f"{tag}（{f['nb']:.2f}）")
                names.append("cell_foreign_ink")
            if f["out"] >= p.foreign_out_min:
                hit.setdefault("cell_frame_ink", []).append(f"{tag}（{f['out']:.2f}）")
                names.append("cell_frame_ink")
            if f["hl_rows"] >= p.frame_line_rows:
                hit.setdefault("cell_frame_line", []).append(f"{tag}（{f['hl_rows']} 行）")
                names.append("cell_frame_line")
            end_rows = 0
            for e in ends.get(i, ()):
                end_rows = max(end_rows, end_frame_rows(end_ink, c.bbox_page, e, col_x, end_ref_w))
            if end_rows >= p.end_frame_rows > 0:
                hit.setdefault("cell_end_frame", []).append(f"{tag}（{end_rows} 行）")
                names.append("cell_end_frame")
            thick = thick_ratio(gray, boxes[i], kern, thr, erase[i]) if kern else None
            if thick is not None and thick <= p.nonchar_thick_max:
                hit.setdefault("cell_nonchar_ink", []).append(f"{tag}（{thick:.3f}）")
                names.append("cell_nonchar_ink")
            else:
                thick = None
            if p.edge_ink_min > 0:
                eu, ed = edge_ink(gray, boxes[i], max(2, int(round(p.edge_ink_pct / 100.0 * W))), thr)
                if max(eu, ed) > p.edge_ink_min:
                    hit.setdefault("cell_edge_ink", []).append(f"{tag}（上{eu:.2f}／下{ed:.2f}）")
                    names.append("cell_edge_ink")
            ring = None
            if p.aspect_hi > 0 and "seal_region" not in (getattr(c, "flags", None) or []):
                bw, bh = boxes[i][2] - boxes[i][0], boxes[i][3] - boxes[i][1]
                if bw > 0 and bh > 0 and (bw / bh > p.aspect_hi or bw / bh < p.aspect_lo):
                    ring = ring_ink(gray, boxes[i], max(2, int(round(p.aspect_ring_pct / 100.0 * W))), thr)
                    if ring > p.aspect_ring_min:
                        hit.setdefault("cell_aspect_ring", []).append(f"{tag}（{bw / bh:.2f}／{ring:.2f}）")
                        names.append("cell_aspect_ring")
                    else:
                        ring = None
            ring_v = None
            if p.ring_flag_min > 0 and "seal_region" not in (getattr(c, "flags", None) or []):
                rv = ring_ink(gray, boxes[i], max(2, int(round(p.aspect_ring_pct / 100.0 * W))), thr)
                ring_all.setdefault(col.col, []).append([c.slot, c.sub or None, round(rv, 4)])
                if rv >= p.ring_flag_min:
                    ring_v = rv
                    hit.setdefault("cell_ring_high", []).append(f"{tag}（{rv:.2f}）")
                    names.append("cell_ring_high")
            if (p.wide_pair_aspect > 0 and "seal_region" not in (getattr(c, "flags", None) or []) and periods.get(col.col)
                    and not ({(col.col, None, None), (col.col, c.slot, c.sub or None)} & pinned_all)):
                bw, bh = boxes[i][2] - boxes[i][0], boxes[i][3] - boxes[i][1]
                if bh > 0 and bw / bh > p.wide_pair_aspect and bh >= p.wide_pair_h * periods[col.col]:
                    hit.setdefault("cell_wide_pair", []).append(f"{tag}（{bw / bh:.2f}）")
                    names.append("cell_wide_pair")
            if nbb is not None and nbb >= p.foreign_nb_min and "cell_foreign_ink" not in names:
                names.append("cell_foreign_blob")          # 影子：只进 cells_foreign，不进列旗
            side = None
            if (p.side_clip_min > 0 and "seal_region" not in (getattr(c, "flags", None) or [])
                    and not ({(col.col, None, None), (col.col, c.slot, c.sub or None)} & pinned)):
                side = max(side_clip(gray, boxes[i], boxes, i, thr, others))
                if side >= p.side_clip_min:
                    clipped.setdefault(col.col, []).append(f"{tag}（{side:.2f}）")
                    names.append("cell_side_clip")
                else:
                    side = None
            if names:
                # 带折线的格：拦截档的阈值是照矩形量标定的，仍按矩形量判，另要抹墨后字块里确实还留着邻字墨
                fr = f if erase[i] is None else foreign_ink(gray, boxes[i], boxes, i, periods.get(col.col), thr)
                nb_hold = bool(p.foreign_hold_nb and fr["nb"] >= p.foreign_hold_nb and fr["own_h"] >= p.foreign_hold_min_own_h
                               and (erase[i] is None or f["nb"] >= p.foreign_nb_min)
                               and not (p.seal_no_hold and "seal_region" in (getattr(c, "flags", None) or [])))
                end_hold = bool(p.end_frame_hold_rows > 0 and "cell_end_frame" in names and not nb_hold
                                and end_rows >= max(p.end_frame_hold_rows, p.end_frame_rows))
                wide_hold = bool(p.wide_pair_hold and "cell_wide_pair" in names and not nb_hold and not end_hold
                                 and _wide_pair_shape(gray, boxes[i], thr, p.wide_pair_aspect))
                per_cell.setdefault(col.col, []).append(CellForeign(
                    nb_blob=None if nbb is None else round(nbb, 4),
                    slot=c.slot, sub=c.sub, char_id=getattr(c, "id", None),
                    bbox_page=[round(float(v), 1) for v in c.bbox_page],
                    nb=round(f["nb"], 4), out=round(f["out"], 4), hl_rows=int(f["hl_rows"]), hits=names,
                    own_h=round(f["own_h"], 3), nb_rect=None if erase[i] is None else round(fr["nb"], 4),
                    thick=None if thick is None else round(thick, 4),
                    side=None if side is None else round(side, 4),
                    ring=None if ring_v is None else round(ring_v, 4),
                    end_rows=end_rows if "cell_end_frame" in names else None,
                    hold=nb_hold or end_hold or wide_hold, end_hold=end_hold, wide_hold=wide_hold))
    desc = {"cell_foreign_ink": "字框里带进上下邻字的墨", "cell_frame_ink": "字框里带进版框／界行／污渍的墨",
            "cell_frame_line": "字框上下沿压进横框线", "cell_end_frame": "列首／尾字框带着上下版框线（1px 也算）", "cell_nonchar_ink": "字框里的墨不成笔画（印章残墨、折痕、污点，或没墨）", "cell_edge_ink": "字框上／下沿外紧贴着字墨（框偏、大字只框一部分）",
            "cell_aspect_ring": "字框宽高比异常且框外一圈还连着墨（两个小字并成一格、窄条里叠字、框偏）",
            "cell_ring_high": "字框外一圈墨多（页图环墨 ≥ ring_flag_min：框偏、劈字、并格、粘邻笔）",
            "cell_wide_pair": "字框又扁又高（宽高比超限、框高近一格）：多半两个小字并排并成了一格"}
    for rc in man.columns:
        rc.cells_foreign = per_cell.get(rc.col, [])
        rc.cells_ring = ring_all.get(rc.col, [])
        for name, slots in (found.get(rc.col) or {}).items():
            rc.flags.append(f"{name}：slot {'、'.join(slots[:8])}{' 等' if len(slots) > 8 else ''} {desc[name]}（flag 不算错）")
        slots = clipped.get(rc.col) or []
        if len(slots) >= max(1, p.side_clip_cells):
            rc.flags.append(f"cell_side_clip：slot {'、'.join(slots[:8])}{' 等' if len(slots) > 8 else ''} "
                            f"字框左右沿切在字里、框外还留着半个字（列窗斜了或切点太靠里；flag 不算错）")


def overlap_slots(cells, period: float, ratio: float) -> list[tuple[str, float]]:
    """一列里压过同道下一格上沿超过 `ratio`×格距的格 → [(格号, 重叠÷格距)]。道＝整格／a／b；整格同时是 a、b 两道的上下邻。"""
    out: list[tuple[str, float]] = []
    body = sorted((c for c in cells if c.kind != "blank"), key=lambda c: (c.y0, c.y1))
    for i, u in enumerate(body):
        v = next((w for w in body[i + 1:] if w.slot != u.slot and (not u.sub or not w.sub or u.sub == w.sub)), None)
        if v is not None and (u.y1 - v.y0) > ratio * period:
            out.append((f"{u.slot}{u.sub or ''}", (u.y1 - v.y0) / period))
    return out


def _seam_masks(cells, col: int, chs, boxes, cc=None) -> list:
    """一列各字的折线抹墨掩码（下标同 `chs`；没缝的格 None）。缝取自 `cells` 产物同列同格（slot、sub）；备选列传它的 `cc`（`ColumnCells`）。"""
    if cc is None:
        cc = next((c for c in (cells.columns if cells is not None else []) if c.col == col), None)
    rc = {(c.slot, c.sub or None): c for c in (getattr(cc, "cells", None) or [])}
    out = []
    for c, box in zip(chs, boxes):
        r = rc.get((c.slot, c.sub or None))
        st, sb = getattr(r, "seam_top", None), getattr(r, "seam_bottom", None)
        out.append(None if st is None and sb is None else seam_erase(getattr(c, "bbox_col", None), r.x0, st, sb, box))
    return out


def _blob_scores(ctx: RunContext, page: int, col: int, chs) -> dict[int, float]:
    """一列各字的 nb_blob（下标同 `chs`）；列图或字块图读不出的格不给分。"""
    try:
        img = ctx.image("column_image", column_key(page, col))
    except Exception:  # noqa: BLE001
        return {}
    idx, cells = [], []
    for i, c in enumerate(chs):
        if not (c.patch_key and c.bbox_col):
            continue
        try:
            patch = ctx.image("char_patch", c.patch_key)
        except Exception:  # noqa: BLE001
            continue
        idx.append(i)
        cells.append(((int(c.bbox_col[0]), int(c.bbox_col[1])), patch))
    return dict(zip(idx, blob_foreign(img, cells))) if cells else {}


#: 进 `cells_quality` 的最低分；列级旗「一格就算」的门槛
QUALITY_KEEP = 0.3                  # `quality_sum` 只加最大分 ≥ 它的格（与 `quality_keep` 无关）
QUALITY_KEEP_DEFAULT = 0.05         # `CutGateParams.quality_keep` 缺省（2026-12-09 由 0.3 改，CV3 3d 要整册口径）
QUALITY_COL_ONE = 0.9
#: 模型四个头的次序（`cell_quality.score_page` 每格四个分）
QUALITY_HEADS = ("foreign", "trunc", "merge", "split")


def col_flag_holds(ctx: RunContext, page: int, man, cells, p: CutGateParams) -> None:
    """列旗拦截（见 `CutGateParams.hold_col_flags`）：列旗命中的列，正文字格全记 `hold`。人钉的格不拦。"""
    pre = tuple(s.strip() for s in p.hold_col_flags.split(",") if s.strip())
    if not pre:
        return
    by_col = {rc.col: rc for rc in man.columns}
    hit: set[int] = set()
    for cc in (cells.columns if cells is not None else []):
        if any(str(f).startswith(pre) for f in (getattr(cc, "flags", None) or [])):
            hit.add(cc.col)
    for rc in man.columns:
        if any(str(f).startswith(pre) for f in (rc.flags or [])):
            hit.add(rc.col)
    if not hit:
        return
    try:
        chars = ctx.product("char_index", page)
    except Exception:
        return
    pinned = manual_cell_keys(cells)
    for col in chars.columns:
        rc = by_col.get(col.col)
        if col.col not in hit or rc is None or (col.col, None, None) in pinned:
            continue
        for c in col.chars:
            if c.cell_type != "char" or not c.bbox_page or (col.col, c.slot, c.sub or None) in pinned:
                continue
            cf = next((f for f in rc.cells_foreign if f.slot == c.slot and f.sub == c.sub), None)
            if cf is None:
                cf = CellForeign(slot=c.slot, sub=c.sub, char_id=getattr(c, "id", None),
                                 bbox_page=[round(float(v), 1) for v in c.bbox_page], nb=0.0, out=0.0, hl_rows=0)
                rc.cells_foreign.append(cf)
            cf.hold = True
            if "col_flag_hold" not in cf.hits:
                cf.hits.append("col_flag_hold")


def manual_cell_keys(cells) -> set[tuple]:
    """人钉的格：整列人定框（列旗 `manual_cells`）记 `(col, None, None)`，单格带 `manual` 旗的记 `(col, slot, sub)`。

    人钉的框是人定的、不收缩（雙行小注左右两框还会重叠），字框质量模型对这种框普遍给高分——那不是切错。
    2026-12-01 实测：全唐文 046／050／053／054 现行包里三头 ≥0.9 的 608 格有 586 格是人钉格。所以人钉格不打分、不旗、不拦。"""
    out: set[tuple] = set()
    for cc in (cells.columns if cells is not None else []):
        if "manual_cells" in (getattr(cc, "flags", None) or []):
            out.add((cc.col, None, None))
        for c in getattr(cc, "cells", None) or []:
            if "manual" in (getattr(c, "flags", None) or []):
                out.add((cc.col, c.slot, c.sub or None))
    return out


def quality_flags(ctx: RunContext, page: int, man, cells, p: CutGateParams) -> None:
    """字框质量模型（见 `CutGateParams.cell_quality`）：就地给格级闸各列记 `cells_quality`／`quality_sum`、加旗、并拦截档。"""
    # quality_hold_alt 缺省开（2026-12-21）：没显式写时不算「会拦」，没 torch／权重照旧降级为未评；显式写 true 才照旧抛错
    if p.quality_hold_cell <= 0 and p.quality_hold_col_n <= 0 and not (p.quality_hold_alt and "quality_hold_alt" in p.model_fields_set):
        why = cellq.unusable(p.cell_quality)
        if why:      # 只打分不拦的配置（含缺省开）：这台机器算不了就降级为未评（列不落 quality_model），不整页失败、不拦格
            _log.warning("cut_gate p%04d：%s，字框质量分记为未评（只打分不拦的配置，降级）", page, why)
            return
    chars = ctx.product("char_index", page)
    gray = ctx.raw_page(page)
    if gray is None or getattr(gray, "ndim", 0) != 2:
        raise RuntimeError(f"cut_gate p{page:04d}：cell_quality 开着但取不到灰度原图")
    gray = _seam_band_clean(gray, chars, p)
    W = gray.shape[1]
    periods = {cc.col: cc.period for cc in (cells.columns if cells is not None else [])}
    pinned = manual_cell_keys(cells)
    cols, metas = [], []
    for col in chars.columns:
        chs = [c for c in col.chars if c.cell_type == "char" and c.bbox_page]
        boxes = [to_tl(c.bbox_page, W) for c in chs]
        cols.append({"boxes": boxes, "subs": [bool(c.sub) for c in chs], "period": periods.get(col.col),
                     "skip": [(col.col, None, None) in pinned or (col.col, c.slot, c.sub or None) in pinned for c in chs]})
        if p.seam_mask:
            cols[-1]["masks"] = _seam_masks(cells, col.col, chs, boxes)
        metas.append((col.col, chs))
    calib = cellq.load_calib(p.cell_quality, p.quality_calib)
    if cellq.is_w_calib(calib):
        # 文渊阁列级判官（`COL_FEATS_W`）：格分按整格四边形（含邻字墨）另量一遍，再加字间线判官分与线墨（见 `cell_quality.COL_FEATS_W`）
        why = cellq.w_unusable(calib)
        if why:
            raise RuntimeError(f"cut_gate p{page:04d}：quality_calib={p.quality_calib} 开着，但{why}")
        scores = cellq.score_page(p.cell_quality, gray, cols)
        wrong = _w_wrong(cells, metas, gray, W, pinned, calib, p)
    elif calib is not None:
        scores, wrong = cellq.score_page(p.cell_quality, gray, cols, calib=calib)
    else:
        scores, wrong = cellq.score_page(p.cell_quality, gray, cols), None
    thr = None
    qsha = cellq.weight_sha(p.cell_quality)
    hold_idx = [QUALITY_HEADS.index(h.strip()) for h in p.quality_hold_heads.split(",") if h.strip()]
    by_col = {rc.col: rc for rc in man.columns}
    for k, ((cno, chs), cc, sc) in enumerate(zip(metas, cols, scores)):
        rc = by_col.get(cno)
        if rc is None:
            continue
        pw = None if wrong is None or not chs or wrong[k] is None else float(wrong[k])
        if pw is not None:
            rc.col_score = round(1.0 - pw, 3)
        mx = sc.max(axis=1) if len(sc) else np.zeros(0)
        mh = sc[:, hold_idx].max(axis=1) if len(sc) and hold_idx else np.zeros(len(mx))
        hold = (mh >= p.quality_hold_cell) if p.quality_hold_cell > 0 else np.zeros(len(mx), bool)
        if p.quality_hold_col_n > 0 and int((mh >= p.quality_hold_col_min).sum()) >= p.quality_hold_col_n:
            hold = hold | (mh >= p.quality_hold_col_min)
        if p.quality_hold_ring_min > 0 and hold.any():
            if thr is None:
                thr = page_threshold(gray)
            ring = max(2, int(round(p.aspect_ring_pct / 100.0 * W)))
            for i in np.nonzero(hold)[0]:
                rcn = ring_connected_ink(gray, cc["boxes"][i], ring, thr, (cc.get("masks") or [None] * len(chs))[i])
                if rcn / ring / W * 100.0 < p.quality_hold_ring_min:
                    hold[i] = False
        if p.seal_no_hold and hold.any():     # 印区格：印泥碎墨让分虚高，不拦（分与旗照记）；仍走遮挡档
            for i, c in enumerate(chs):
                if hold[i] and "seal_region" in (getattr(c, "flags", None) or []):
                    hold[i] = False
        recs = []
        rc.quality_model = f"{p.cell_quality}:{qsha[:8]}" if qsha else p.cell_quality
        rc.quality_keep = float(p.quality_keep)
        rc.quality_skipped = [CellRef(slot=c.slot, sub=c.sub) for i, c in enumerate(chs) if cc["skip"][i]]
        for i, c in enumerate(chs):
            if mx[i] < p.quality_keep and not hold[i]:
                continue
            recs.append(CellQuality(slot=c.slot, sub=c.sub, char_id=getattr(c, "id", None),
                                    bbox_page=[round(float(v), 1) for v in c.bbox_page],
                                    foreign=round(float(sc[i, 0]), 3), trunc=round(float(sc[i, 1]), 3),
                                    merge=round(float(sc[i, 2]), 3), split=round(float(sc[i, 3]), 3), hold=bool(hold[i])))
            if hold[i]:              # 并进 cells_foreign 的 hold（定字收尾只读它）
                cf = next((f for f in rc.cells_foreign if f.slot == c.slot and f.sub == c.sub), None)
                if cf is None:
                    if thr is None:
                        thr = page_threshold(gray)
                    f = foreign_ink(gray, cc["boxes"][i], cc["boxes"], i, cc["period"], thr,
                                    erase=(cc.get("masks") or [None] * len(chs))[i])
                    cf = CellForeign(slot=c.slot, sub=c.sub, char_id=getattr(c, "id", None),
                                     bbox_page=[round(float(v), 1) for v in c.bbox_page], nb=round(f["nb"], 4),
                                     out=round(f["out"], 4), hl_rows=int(f["hl_rows"]), own_h=round(f["own_h"], 3))
                    rc.cells_foreign.append(cf)
                cf.hold = True
                if "cell_quality_low" not in cf.hits:
                    cf.hits.append("cell_quality_low")
        rc.cells_quality = recs
        rc.quality_sum = round(float(sum(m for r in recs if (m := max(r.foreign, r.trunc, r.merge, r.split)) >= QUALITY_KEEP)), 3)
        low = [(f"{c.slot}{c.sub or ''}", float(mx[i])) for i, c in enumerate(chs) if mx[i] >= p.quality_flag_min]
        if low:
            rc.flags.append("cell_quality_low：slot " + "、".join(f"{t}（{v:.2f}）" for t, v in low[:8])
                            + (" 等" if len(low) > 8 else "") + " 字框质量分低（带进别的墨、被切、并字或半个字；flag 不算错）")
        if pw is not None:
            if pw >= p.quality_col_flag:
                rc.flags.append(f"col_quality_low：列级判官估本列切对的概率 {1.0 - pw:.2f}（col_score），"
                                f"{len(low)} 格字框质量分 ≥ {p.quality_flag_min:g}（flag 不算错）")
        elif len(low) >= 2 or any(v >= QUALITY_COL_ONE for _, v in low):
            rc.flags.append(f"col_quality_low：本列 {len(low)} 格字框质量分 ≥ {p.quality_flag_min:g}，列判官分 {rc.quality_sum:.2f}（flag 不算错）")
    if p.quality_hold_alt and getattr(chars, "alt_columns", None):
        man.alt_quality = _alt_quality_holds(chars, cells, gray, p, hold_idx, pinned, to_tl, W)


def _w_wrong(cells, metas, gray, W: int, pinned, calib: dict, p: CutGateParams) -> list[float | None]:
    """文渊阁列级判官（`cell_quality.COL_FEATS_W`）：按 `metas` 的列序给每列「切错」概率。框＝row_segment 的整格四边形外接矩形
    （夹注半格 `jiazhu_*` 记 sub；`blank` 不进）；`period` 用页级格高。整列人钉的列、没有四边形的列记 None（不出 col_score）。"""
    by_col = {cc.col: cc for cc in (cells.columns if cells is not None else [])}
    page_period = getattr(cells, "period", None) if cells is not None else None
    qcols = []
    for cno, _chs in metas:
        cc = by_col.get(cno)
        if cc is None or (cno, None, None) in pinned:
            qcols.append({"boxes": [], "subs": [], "period": None})
            continue
        cs = [c for c in cc.cells if c.kind != "blank" and c.quad_page]
        boxes = [to_tl([min(q[0] for q in c.quad_page), min(q[1] for q in c.quad_page),
                        max(q[0] for q in c.quad_page), max(q[1] for q in c.quad_page)], W) for c in cs]
        qcols.append({"boxes": boxes, "subs": [c.kind.startswith("jiazhu") for c in cs],
                      "period": page_period or cc.period,
                      "skip": [(cno, c.slot, c.sub or None) in pinned for c in cs]})
    return cellq.score_cols_w(p.cell_quality, gray, qcols, calib)


def _alt_quality_holds(chars, cells, gray, p: CutGateParams, hold_idx, pinned, to_tl_fn, W) -> list:
    """备选切法列（`chars.alt_columns`，一列可有多份 alt_id）按备选框量字框质量分，记过了拦截档的格（`AltQualityCol`）。
    打分、拦截规则同主切法（`quality_hold_heads`／`quality_hold_cell`／`quality_hold_col_*`）；人钉的格不打分。"""
    from ..products.kinds.row_segment_gate import AltQualityCol
    out = []
    thr = None
    for acol in chars.alt_columns:
        chs = [c for c in acol.chars if c.cell_type == "char" and c.bbox_page]
        if not chs:
            continue
        acc = cells.alt_of(acol.col, acol.alt_id) if cells is not None else None
        boxes = [to_tl_fn(c.bbox_page, W) for c in chs]
        cc = {"boxes": boxes, "subs": [bool(c.sub) for c in chs], "period": getattr(acc, "period", None),
              "skip": [(acol.col, None, None) in pinned or (acol.col, c.slot, c.sub or None) in pinned for c in chs]}
        if p.seam_mask:
            cc["masks"] = _seam_masks(cells, acol.col, chs, boxes, cc=acc)
        sc = cellq.score_page(p.cell_quality, gray, [cc])[0]
        if not len(sc):
            continue
        mh = sc[:, hold_idx].max(axis=1) if hold_idx else np.zeros(len(sc))
        hold = (mh >= p.quality_hold_cell) if p.quality_hold_cell > 0 else np.zeros(len(sc), bool)
        if p.quality_hold_col_n > 0 and int((mh >= p.quality_hold_col_min).sum()) >= p.quality_hold_col_n:
            hold = hold | (mh >= p.quality_hold_col_min)
        rec = AltQualityCol(col=acol.col, alt_id=acol.alt_id)
        for i, c in enumerate(chs):
            if not hold[i] or (p.seal_no_hold and "seal_region" in (getattr(c, "flags", None) or [])):
                continue
            bp = [round(float(v), 1) for v in c.bbox_page]
            rec.cells_quality.append(CellQuality(slot=c.slot, sub=c.sub, char_id=getattr(c, "id", None), bbox_page=bp,
                                                 foreign=round(float(sc[i, 0]), 3), trunc=round(float(sc[i, 1]), 3),
                                                 merge=round(float(sc[i, 2]), 3), split=round(float(sc[i, 3]), 3), hold=True))
            if thr is None:
                thr = page_threshold(gray)
            f = foreign_ink(gray, boxes[i], boxes, i, cc["period"], thr, erase=(cc.get("masks") or [None] * len(chs))[i])
            rec.cells_foreign.append(CellForeign(slot=c.slot, sub=c.sub, char_id=getattr(c, "id", None), bbox_page=bp,
                                                 nb=round(f["nb"], 4), out=round(f["out"], 4), hl_rows=int(f["hl_rows"]),
                                                 own_h=round(f["own_h"], 3), hold=True, hits=["cell_quality_low"]))
        if rec.cells_quality:
            out.append(rec)
    return out


def judge_min_score(net: str, img, content_x, cells, period: float):
    """本列「正文字｜正文字」内部切线的判官最低分（及所在格号）；没有这种线或没图返回 None。"""
    from ..impl.keben import boundary_net as bnet
    body = sorted((c for c in cells if c.kind != "blank"), key=lambda c: (c.y0, c.sub or ""))
    ys, slots = [], []
    for u, v in zip(body, body[1:]):
        if u.kind == "char" and v.kind == "char" and not u.sub and not v.sub:
            ys.append(int(round((u.y1 + v.y0) / 2)))
            slots.append(v.slot)
    if img is None or not ys or not period:
        return None
    x0, x1 = (int(round(content_x[0])), int(round(content_x[1]))) if content_x else (0, img.shape[1])
    sc = bnet.score(net, img[:, max(0, x0):max(x0 + 1, x1)], ys, period)
    k = int(np.argmin(sc))
    return float(sc[k]), slots[k]


#: 劈字对判据：相邻两矮格合起来（上格顶到下格底）不到这么多×格距，才像一个字被劈开
SPLIT_PAIR_SPAN = 1.1
#: 孤格夹注判据里「缝两侧都通高」的门槛（× 格高）。全唐文 053：唯一新误报「劉」两侧 1.00；真孤格夹注两侧 0.44–0.92
LONE_FULL_H = 0.95


def lone_jiazhu_slots(img, content_x, cells, ref_w) -> list[int]:
    """正文字格（非夹注半格）里墨呈「双列小字」的格号（`jiazhu_split.gap_center`）；没图返回空。"""
    if img is None:
        return []
    x0, x1 = (int(round(content_x[0])), int(round(content_x[1]))) if content_x else (0, img.shape[1])
    out = []
    for c in cells:
        if c.kind != "char" or c.sub:
            continue
        patch = img[max(0, int(c.y0)):int(c.y1), max(0, x0):max(x0 + 1, x1)]
        g = jiazhu_split.gap_center(patch, ref_w) if patch.size else None
        if g is None:
            continue
        # 缝两侧的墨都上下顶满格（≥ LONE_FULL_H×格高）是一个左右结构的大字（「劉」：金、刂都通高），不是两个小字
        b = jiazhu_split._binary(patch)
        gx = int(round(g[0]))
        full = 0
        for side in (b[:, :gx], b[:, gx:]):
            rows = np.flatnonzero(side.sum(axis=1) >= 2)
            full += bool(len(rows)) and (rows[-1] - rows[0] + 1) >= LONE_FULL_H * patch.shape[0]
        if full < 2:
            out.append(c.slot)
    return out


def book_flag_thresholds(man, cells, p: CutGateParams, col_img=None) -> None:
    """写本书级旗档阈值（见 `CutGateParams.touching_min` 一节）：就地改格级闸各列的旗，只动旗、不动拦。"""
    by_col = {cc.col: cc for cc in (cells.columns if cells is not None else [])}
    for rc in man.columns:
        flags = [f for f in rc.flags
                 if not (f.startswith("cut_touching") and (rc.n_r2s or 0) < p.touching_min)
                 and not (f.startswith("cut_improvable") and (rc.n_r2 or 0) < p.improvable_min)]
        cc = by_col.get(rc.col)
        if (p.short_cell_ratio > 0 and rc.admitted and cc is not None and cc.ok and (cc.period or 0) > 0
                and "roster" not in (cc.flags or [])):
            hs = [(c.y1 - c.y0, c.slot) for c in cc.cells if c.kind == "char" and not c.sub]
            if hs:
                h, slot = min(hs)
                if h < p.short_cell_ratio * cc.period:
                    flags.append(f"cell_short：最矮字格 slot {slot} 高 {h / cc.period:.2f}×格距 < {p.short_cell_ratio:g}"
                                 "（写本书级判据：DP 凑格多半挤歪了相位，待人核）")
        if (p.tall_cell_ratio > 0 and rc.admitted and cc is not None and cc.ok and (cc.period or 0) > 0
                and "roster" not in (cc.flags or [])):
            hs = [(c.y1 - c.y0, c.slot) for c in cc.cells if c.kind == "char" and not c.sub]
            if hs:
                h, slot = max(hs)
                if h > p.tall_cell_ratio * cc.period:
                    flags.append(f"cell_tall：最高字格 slot {slot} 高 {h / cc.period:.2f}×格距 > {p.tall_cell_ratio:g}"
                                 "（书级判据：多半少切一刀、两字并进一格，待人核）")
        if p.split_pair_ratio > 0 and rc.admitted and cc is not None and cc.ok and (cc.period or 0) > 0:
            body = sorted((c for c in cc.cells if c.kind == "char" and not c.sub), key=lambda c: c.y0)
            lim = p.split_pair_ratio * cc.period
            pairs = [v.slot for u, v in zip(body, body[1:])
                     if u.y1 - u.y0 < lim and v.y1 - v.y0 < lim and v.y1 - u.y0 < SPLIT_PAIR_SPAN * cc.period]
            if pairs:
                flags.append(f"cell_split_pair：slot {'、'.join(map(str, pairs[:5]))} 与上一格都矮于 {p.split_pair_ratio:g}×格距、"
                             f"合起来不到 {SPLIT_PAIR_SPAN:g}×格距（书级判据：多半一个字被横劈成两格，待人核）")
        if p.jiazhu_seam_off > 0 and cc is not None and cc.ok and cc.content_x and "roster" not in (cc.flags or []):
            w_ = cc.content_x[1] - cc.content_x[0]
            offs = sorted(abs(c.gap_center - (cc.content_x[0] + cc.content_x[1]) / 2) / w_
                          for c in cc.cells if c.sub and c.gap_center is not None) if w_ > 0 else []
            if offs and offs[len(offs) // 2] > p.jiazhu_seam_off:
                flags.append(f"jiazhu_seam_off：夹注中缝偏离列中线中位 {offs[len(offs) // 2]:.2f}×字带宽 > {p.jiazhu_seam_off:g}"
                             f"（{len(offs)} 个夹注格；书级判据：a／b 分界应居中，多半列窗偏或需折线，待人核）")
        if ((p.height_dev_lo > 0 or p.height_dev_hi > 0) and cc is not None and cc.ok
                and "roster" not in (cc.flags or [])):
            hs_ = [(c.y1 - c.y0, c.slot) for c in cc.cells if c.kind == "char" and not c.sub]
            if len(hs_) >= p.height_dev_min_n:
                med_ = sorted(h for h, _ in hs_)[len(hs_) // 2]
                bad_ = [(s_, h / med_) for h, s_ in hs_ if med_ > 0 and (
                    (p.height_dev_lo > 0 and h / med_ < p.height_dev_lo) or (p.height_dev_hi > 0 and h / med_ > p.height_dev_hi))]
                if bad_:
                    flags.append(f"cell_height_dev：slot {'、'.join(f'{t}（{r:.2f}）' for t, r in bad_[:5])} 格高偏离列内中位"
                                 f"（[{p.height_dev_lo:g}, {p.height_dev_hi:g}]；书级判据：格高应较均匀，离群多半并格／劈格，待人核）")
        if p.overlap_ratio > 0 and cc is not None and cc.ok and (cc.period or 0) > 0:
            ov = overlap_slots(cc.cells, cc.period, p.overlap_ratio)
            if ov:
                flags.append(f"cell_overlap：slot {'、'.join(f'{t}（{r:.2f}）' for t, r in ov[:5])} 压过下一格上沿超过 "
                             f"{p.overlap_ratio:g}×格距（多半人定切分两格的框叠了，待人核）")
        if (p.jiazhu_lone and col_img is not None and rc.admitted and cc is not None and cc.ok
                and (p.jiazhu_lone_roster or "roster" not in (cc.flags or []))):
            slots = lone_jiazhu_slots(col_img(rc.col), cc.content_x, cc.cells, cc.ref_w)
            if slots:
                flags.append(f"jiazhu_lone：正文字格 slot {'、'.join(map(str, slots[:5]))} 墨呈双列小字"
                             "（书级判据：疑似孤格夹注没认出、当一个正文字切了，待人核）")
        if (p.end_ink_rows and col_img is not None and rc.admitted and cc is not None and cc.ok
                and cc.border_bottom is not None and "roster" not in (cc.flags or [])):
            body = [c for c in cc.cells if c.kind != "blank" or c.sub]
            if body:
                img_ = col_img(rc.col)
                if img_ is not None:
                    y0_, y1_ = min(c.y0 for c in cc.cells), max(c.y1 for c in cc.cells)
                    tail = end_ink_rows(img_, cc.content_x, y1_, cc.border_bottom - END_FRAME_MARGIN, p.ink_threshold)
                    head = 0 if cc.n_raised else end_ink_rows(img_, cc.content_x, (cc.border_top or 0.0) + END_FRAME_MARGIN,
                                                               y0_, p.ink_threshold)
                    if max(head, tail) >= p.end_ink_rows:
                        flags.append(f"cell_end_missing：{'末' if tail >= head else '首'}格之外还有 {max(head, tail)} 行墨"
                                     f"（≥ {p.end_ink_rows}；书级判据：列端有整个字没切进格，待人核）")
        if (p.judge_net and col_img is not None and rc.admitted and cc is not None and cc.ok and (cc.period or 0) > 0
                and "roster" not in (cc.flags or [])):
            r = judge_min_score(p.judge_net, col_img(rc.col), cc.content_x, cc.cells, cc.period)
            if r is not None and r[0] < p.judge_min:
                flags.append(f"cut_judge_low：slot {r[1]} 上沿切线判官分 {r[0]:.3f} < {p.judge_min:g}"
                             "（写本书级判据：判官看这条线不像两字之间，待人核）")
        rc.flags = flags


CUT_GATE_SPEC = GateSpec(
    id="cut_gate", unit="column", on_fail="block",
    levels=COLUMN_GATE_SPEC.levels + (
        GateLevel(id="L2c", unit="column",
                  desc="左/右切点是否比框内缘之后最少墨处靠里过多（算时忽略上下边框前后各一段）——拒收，疑似切进字里",
                  name="cut_too_inward"),
    ) + ROW_SEGMENT_GATE_SPEC.levels + (
        GateLevel(id="L4s", unit="column",
                  desc="最矮的正文字格远矮于格距（书级开关，缺省关）——flag，不拦（写本上 DP 凑格挤歪相位的信号）",
                  name="cell_short"),
        GateLevel(id="L4t", unit="column",
                  desc="最高的正文字格远高于格距（书级开关，缺省关）——flag，不拦（少切一刀、两字并进一格的信号）",
                  name="cell_tall"),
        GateLevel(id="L4z", unit="column",
                  desc="正文字格墨呈双列小字（书级开关，缺省关）——flag，不拦（孤格夹注没认出）",
                  name="jiazhu_lone"),
        GateLevel(id="L4p", unit="column",
                  desc="相邻两正文字格都矮、合起来约一个字高（书级开关，缺省关）——flag，不拦（一个字被横劈成两格）",
                  name="cell_split_pair"),
        GateLevel(id="L4m", unit="column",
                  desc="夹注 a／b 分界线偏离列字带中线（书级开关，缺省关）——flag，不拦（列窗偏或需折线）",
                  name="jiazhu_seam_off"),
        GateLevel(id="L4g", unit="column",
                  desc="正文字格高偏离列内中位过多（书级开关，缺省关）——flag，不拦（并格／劈格）",
                  name="cell_height_dev"),
        GateLevel(id="L4e", unit="column",
                  desc="最末格下沿以下或最首格上沿以上还有整字的墨（书级开关，缺省关）——flag，不拦（等距格网少给一格、列端字没切）",
                  name="cell_end_missing"),
        GateLevel(id="L4j", unit="column",
                  desc="字间界线判官给本列某条正文字间切线的分过低（书级开关，缺省关）——flag，不拦（写本上切线落进字内）",
                  name="cut_judge_low"),
        GateLevel(id="L4f", unit="column",
                  desc="字框里带进上下邻字的墨（缺省开）——flag，不拦（邻字长笔伸进矩形框、切偏）",
                  name="cell_foreign_ink"),
        GateLevel(id="L4o", unit="column",
                  desc="字框里带进不属任何字的墨：版框、界行、污渍（缺省开）——flag，不拦",
                  name="cell_frame_ink"),
        GateLevel(id="L4h", unit="column",
                  desc="字框上下沿压进穿出框两边的横框线（缺省开）——flag，不拦",
                  name="cell_frame_line"),
        GateLevel(id="L4r", unit="column",
                  desc="列首／尾字框带着上下版框线，框里从列端边连进来 ≥1 行（缺省开，`end_frame_rows`）——flag，不拦（`end_rule_trim` 剥不掉的残留）",
                  name="cell_end_frame"),
        GateLevel(id="L4k", unit="column",
                  desc="字框里的墨不成笔画：印章残墨、折痕、污点被当成字，或格里没墨（缺省开）——flag，不拦",
                  name="cell_nonchar_ink"),
        GateLevel(id="L4x", unit="column",
                  desc="字框上／下沿外条带里墨多：框偏、大字只框一部分（缺省关，`edge_ink_min`）——flag，不拦",
                  name="cell_edge_ink"),
        GateLevel(id="L4v", unit="column",
                  desc="同道相邻两格上下重叠超过 0.1×格距（缺省开）——flag，不拦（人定切分两格的框叠了）",
                  name="cell_overlap"),
        GateLevel(id="L4a", unit="column",
                  desc="字框宽高比 >1.6 或 <0.42 且框外一圈（页宽 0.09%）墨占比 >0.15（缺省开）——flag，不拦（夹注两字并一格、窄条叠字、框偏）",
                  name="cell_aspect_ring"),
        GateLevel(id="L4r", unit="column",
                  desc="字框外一圈（页宽 0.09%）墨占比 ≥ ring_flag_min（书级，缺省关，建议 0.3）——flag，不拦（框偏、劈字、并格、粘邻笔）",
                  name="cell_ring_high"),
        GateLevel(id="L4w", unit="column",
                  desc="字框宽÷高 >1.5 且框高 ≥0.6×格距（缺省开）——flag，不拦（夹注两字并成一格）",
                  name="cell_wide_pair"),
        GateLevel(id="L4q", unit="column",
                  desc="本列 3 格以上字框左右沿切在字里、框外还留着半个字（书级开关 `side_clip_min`，缺省关）——flag，不拦（列窗斜了或切点太靠里）",
                  name="cell_side_clip"),
    ),
)
attach_gate("cell_shrink", CUT_GATE_SPEC)
