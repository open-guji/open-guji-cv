"""Step 2（单列射影变换 + 去噪）—— 见 `doc/segmentation_v2_pipeline.md`。

原 `utils/column_projection`，2026-10-30 切分模块化第 3 步拆开：列矫正与列窗口进 `seg/warp`，列投影／去噪／文字带
进 `seg/profile`，这里留殿本版式的界行与版框残墨剥法（含双边框那套）、整列清理 `clean_column`、按版框修列顶、
整页逐列矫正 `warp_page_columns`。

给定 Step 1（`border_geometry.detect_borders`）里某一列的左右两条边线
（`VLine`，新坐标系：右上角原点、y 向下），把该列从原图裁出并做射影
变换矫正成竖直矩形，再做基础去噪（书斑/墨渍等孤立小连通体）。

`row_boundaries.py`/`peak_line_search.py` 探索阶段都各自写过一次性的
`cv2.getPerspectiveTransform` + `warpPerspective` 代码，没有沉淀成独立
函数——这个模块把它收拢成一处。

Step2 的职责后来又扩了一项：**清掉矫正图两侧的残余界行**。界行是 Step1
给的左右边线本身的墨迹，`warp_column` 把边线映射到 x=0/x=out_w，界行有
宽度（约 5~10px），于是半条线必然留在矫正图里——实测 14 页 126 列
**没有一列是干净的**（两侧 6px 内墨占比中位 0.65~0.75）。这些残留会污染
Step3 的行投影和 Step4 的连通体归属，得在这一步就清掉。

`column_profile` / `column_text_band` / `strip_column_rules` 三个函数就是
干这个的，也是 `char-segmentation/column-warp` 金标的量法定义所在。
"""


from __future__ import annotations

import numpy as np

from ...seg.char_bar import char_bar_kept
from ...seg.frame_types import BorderDetectionResult
from ...seg.profile import column_row_profile, column_text_band, denoise_column
from ...seg.warp import ColumnWindow, page_column_windows, warp_column


STAMP_NOISE_MAX = 0.007


def strip_column_rules(warped_gray: np.ndarray, ink_threshold: int = 128,
                        slab_rows: int | None = 240, **kwargs) -> np.ndarray:
    """把矫正图两侧的残余界行抹成背景白，返回**同尺寸**的新图。

    **分横条做，不是整列一个带**（`slab_rows` 给条高，`None` 退回整列一个带）。
    真实界行是**弯的**、`VLine` 是直的，所以界行常常只在列的某一段探进带里——
    整列平均之后那一段被稀释、看不见，抹白就漏掉它。实测 vol01/47 有 5 处
    界行只在列的一端探进来 10~23px，整列口径一处都清不掉，按 240 行分条之后
    全部清掉。

    抹白而不是裁掉——矫正图的局部坐标系是 Step3(`row-boundaries` 金标)、
    Step4 共用的锚，裁一刀所有挂在上面的坐标就全漂了。要裁的调用方自己
    按 `column_text_band` 的返回值裁。
    """
    out = warped_gray.copy()
    h = warped_gray.shape[0]
    if slab_rows is None or h <= slab_rows:
        bounds = [(0, h)]
    else:
        n = max(1, round(h / slab_rows))
        bounds = [(int(i * h / n), int((i + 1) * h / n)) for i in range(n)]
    ink = warped_gray < ink_threshold if kwargs.get("stroke_guard") else None
    for i, (lo, hi) in enumerate(bounds):
        if ink is not None:       # `stroke_guard`：判窄条像不像界行，看本条连同上下各一条的竖直投影
            kwargs["bar_context"] = ink[bounds[max(0, i - 1)][0]:bounds[min(len(bounds) - 1, i + 1)][1]].mean(axis=0)
        left, right = column_text_band(warped_gray[lo:hi], ink_threshold, **kwargs)
        out[lo:hi, :left] = 255
        out[lo:hi, right:] = 255
    return out


#: e 档（薄框接低平底）的三个尺子，bxgb 54 页 1026 列 column_raw 上标定（2026-09-17）：
#: - `FLOOR_T` 低平底上限。b 档误判的根源是框后面那段 0.03~0.14 的底噪（界行残迹、
#:   纸纹）超过 `ink_eps`=0.02，把框和整个字身连成一段（71~372 行）；0.25 把它
#:   收进「底」里，而字身行墨中位 0.598，不会被当成底。
#: - `FLOOR_RUN` 低平底至少持续几行。版框与首字之间是天头（`top_slack` ≈ 35px），
#:   字的横笔下方几行内必接其余笔画：上端 b 档 109 列里 floor ≥6 的占 94%、a 档
#:   （已正确切掉的 900 列）99%——同一把尺子在 a 档上给出的切点与现行削行 |d|≤2。
#: - `FLUSH_MAX` 「贴边」的定义。非抬头列的矫正图第 0 行**就是 Step1 拟合的版框线**
#:   （`page_column_windows`：top_y = btop，BODY_PAD=0），贴边的高墨薄段只能是框，
#:   首字离它还有整个天头——所以上端贴边时不需要边距证据。
FLOOR_T = 0.25
FLOOR_RUN = 6
FLUSH_MAX = 3
#: 贴边端的低平底只需这么几行。贴边时框的身份由位置定死（第 0 行就是 Step1 的版框
#: 线），低平底只是用来找**框的下沿**，不必再当「天头」证据；首字离框近（天头 < 6 行）
#: 的列用 6 行会漏：bxgb 1026 个贴边上端里 6 列（p4c3「聞」等）漏抹，改 2 行后 0 列，
#: vol01 1669 个贴边上端零变化。非贴边（下端/抬头列）仍用 FLOOR_RUN + 边距证据。
FLOOR_RUN_FLUSH = 2
#: 非贴边（下端的框被 BOTTOM_PAD 内缩 ~40 行；抬头列的框被 HEAD_PAD 内缩）时要
#: **边距证据**：版框横贯整列宽，文字带外的边距里也是墨；字的横笔止于文字带，
#: 边距里只有界行底噪。实测框行边距墨中位 1.000（p5 0.75），首字行 0.333（p95 0.667）；
#: 阈值 0.7：框行 96.5% 过、首字行 4.9% 过。边距合计不足 `MARGIN_MIN_PX` 时没有证据，
#: 不判 e、退回原有 b/c——宁可留框渣，绝不切「一/二/三」。
MARGIN_T = 0.7
MARGIN_MIN_PX = 6
#: `column_border_trim(b_margin=True)`：b 档逐行削框时边距里的墨至少这么多才算框行（朱楓林集框行 0.56–1.0、
#: 粘着的字顶 0.3–0.38）
B_MARGIN_T = 0.5
#: `column_border_trim(e_fringe_max=…)`：行墨落在文字带左右各这么宽（× 带宽）以内算「碰边」（框横贯整列，残了也贴着边）
E_EDGE_ZONE = 0.03
#: 双线版框（2026-09-26）：册配置 `frame_layers` 声明某端有两层时，剥掉第一道线之后**继续往里
#: 找第二道**。vol02 实测只剥一道：列尾 499/1674 列留着紧贴末字的那道细虚线（内框），列首 352 列
#: 留着第二道——Step4 再把它收进字的图块（列尾约四成的图块底下挂一截虚线），或当成一个「字」。
#: 第二道的判据：离第一道 ≤ `outer_gap`（册配置）× LAYER2_GAP_K + LAYER2_GAP_ADD 行，
#: 本身薄（≤ LAYER2_MAX_ROWS 行），且**横向跨度**（这几行里最左墨到最右墨）≥ LAYER2_EXTENT
#: × 文字带宽——虚线断断续续、墨占比不高，但从头贯到尾；「一」「二」「三」「王」的横
#: 只占文字带六七成，够不上。拿不准就不剥（与 b 档同一纪律）。
LAYER2_GAP_K = 1.5
LAYER2_GAP_ADD = 12
LAYER2_MAX_ROWS = 30     # 外框粗线实测 18~24 行（与 border_max_rows 同一把尺）
LAYER2_EXTENT = 0.85
LAYER2_MARGIN_RISE = 0.3   # 边距证据：这几行的边距墨比全列边距中位高出这么多（界行本底不算）
#: 第二道的**下沿**不按「墨归零」找（2026-09-26）：内框紧贴末字时，线与字之间常只隔几行
#: 0.03~0.1 的淡墨（字的收笔、麻点），按 > ink_eps 连成一段就把字身也算进来，厚度超 30 行判不是线
#: ——vol02 残线 126 列里约九成是这样漏的。改为从这段的起点往里走，过了峰值之后行墨跌破
#: LAYER2_FLOOR 或跌到峰值 × LAYER2_HALF 以下，再带上一路下降的至多 LAYER2_FADE 行淡边，就是线的
#: 下沿；再往里是字，不动（先试过「谷底」判据：字底 0.15~0.25 的收笔尾巴会被当成线的一部分削掉十来行）。
LAYER2_FLOOR = 0.15
LAYER2_HALF = 0.5
LAYER2_FADE = 3
#: 半峰触发（`p[i] < LAYER2_HALF*pk` 但本身没跌破地板）之后，往下再看这么多行，
#: 必须真的见到跌破 LAYER2_FLOOR 的一行才认——字身部首间的波谷也会先跌到半峰以下，
#: 但接下来往下一段仍停在地板以上、很快又爬回去（vol02 t008_p33c2「褚」实测：局部峰
#: 0.38、半峰门槛 0.19，之后 9 行停在 0.16~0.19 从未跌破 0.15，再往下墨又回升到 0.3+）。
#: 真线贴字的淡边本就是「几行 0.03~0.1」，这几行必落在地板以下。
LAYER2_HALF_LOOKAHEAD = 6
#: 线要**尖**：峰值一半以上的行不超过 LAYER2_CORE_MAX 行（内框虚线实测 3~10 行）；只有峰值
#: ≥ LAYER2_BOLD 的粗外框（18~24 行、满宽实墨）才放宽到 LAYER2_MAX_ROWS。字的底部是
#: 0.2~0.45 的宽鼓包、几十行高——不加这条，剥第三道时会把末字下半当成线（vol02 p187c6 实测）。
LAYER2_CORE_MAX = 12
LAYER2_BOLD = 0.8
#: 线要**陡起**：峰值一半之前紧挨着的、行墨 > LAYER2_RAMP_INK 的连续行不超过 LAYER2_RAMP 行。
#: 线是白纸上直接冒出来的（实测 0~3 行），字底是十来行 0.1~0.2 的淡墨慢慢爬上来（p102c1、p31c7）。
#: 粗外框（峰 ≥ LAYER2_BOLD）不管：略斜的粗线投影也是缓起的（p22c9 十行爬到 0.99）
LAYER2_RAMP = 5
LAYER2_RAMP_INK = 0.05
#: 与上一刀之间至少要有这么多行白（≤ ink_eps）：两道框之间隔着纸，一段不断的淡墨后面冒出的「线」是字底
#: （p18c8 实测：第二道之后 17 行 0.05~0.1 的淡墨，接着一段 0.4 的横墨被当成第三道）。两道框可以挨得
#: 很近（p17c4 只隔 2 行、p17c1 隔 1 行），所以只要 1 行；粗线（峰 ≥ LAYER2_BOLD，p178c9 两道粗线只隔一行 0.1）
#: 或上一刀切在粗线身里（切口处行墨 ≥ LAYER2_BOLD，p23c8）不要求
LAYER2_BLANK_MIN = 1
#: **Step1 位置证据**（只用于下端）：Step1 的下版框线多半落在内框上（`border_bottom_in_column`）。
#: 候选线离它 ≤ INNER_SEARCH 行时，跨度只要 ≥ LAYER2_EXTENT_HINT 就认——磨损的内框虚线常只剩
#: 三成到七成宽（vol02 列尾残线 126 列里 87 列靠这一条才认出来）。末格的「一」离版框约半格，落不进
#: 这个窗口；贴着内框的字底另有上面的尖/陡起/隔白三条挡着。Step1 线落在外框上的列（约一成）
#: 这条证据用不上，内框靠跨度或边距证据认。
LAYER2_EXTENT_HINT = 0.35
#: 下端还有一刀：**Step1 的下版框就是内框线**（vol02 实测残线正落在 `border_bottom_in_column` ±8 行），
#: 而字不会越过内框。剥完外面几道之后，若内框线还在（紧贴末字、与字粘连，按行分不出段的那种，
#: vol02 约 200 列），就在 Step1 给的位置 ±INNER_SEARCH 行里找覆盖最高的一行（≥ INNER_COV），
#: 连同它上沿 ≥ INNER_EDGE 的几行一起、往下全抹。只在册配置声明下端有两层时做。
INNER_SEARCH = 10
#: 下端候选线（第二、第三道）起点离 Step1 内框线再远过这么多行就不认（2026-11-25）：vol03 p64c1 只有一道内框，其下是「二」的两横，
#: 横离内框线 34 行起，两道都过了跨度判据、边距带只有 8px（全是界行）也混过了边距判据。殿本真内框在 Step1 线里面 ≤25 行（CV0 评审实测）。
FAR_FROM_INNER = 30
#: 第三道的边距证据门槛（比 MARGIN_T=0.7 严）：殿本边距带只有两边各 5~8px、一半行是界行的墨（中位 0.5），字的横画两端
#: 蹭进带里常有 0.8~0.88（vol04 p207c6、vol05 p23c7/p149c6 末字下横实测）；真框线满带是墨，1.0。
THIRD_MARGIN_T = 0.95
#: 第三道候选与上一道线之间空白不到这么多行的，只认边距证据；空白够的（vol02 夹具里隔着 8~15 行白的第三道虚线）仍按老判据认。
#: 殿本 vol03 内框线之下紧跟的是末字（隔 2~6 行，字横画粘着字身一路连下去），vol02 的第三道虚线与前一道隔 8~15 行。
THIRD_GAP_MIN = 8
#: 第三道候选起点离 Step1 内框线再远过这么多行的也只认边距证据（2026-11-25，CV0 复核 vol04 p207c6、vol05 p149c6）：
#: 末字下横与内框线隔 13 行白，只靠 THIRD_GAP_MIN 放不过；它离 Step1 线 13~15 行，vol02 的第三道虚线离 Step1 线 2~7 行（仅 145:6 为 12，宁可留残线）。
THIRD_NEAR_INNER = 10
#: 第三道里通栏（跨度 ≥HAIRLINE_EXTENT）又只有这么薄的线不看边距证据：字的横画最薄也 6 行（殿本实测），2~3 行厚的通栏线是磨细的框线
#: （vol17 p14c9 空列，外框内框剥完后底下留一条 2 行的发丝线，边距证据 0.93 差一点）。
HAIRLINE_ROWS = 3
HAIRLINE_EXTENT = 0.7
#: 上端内缩第一道线之后，这么多行内又见墨就当它是字的笔画（天头实测 ≥35 行，三字横画间距 24~30 行）。
TOP_NEXT_INK = 32
#: d 档（内缩线）否决：离端点空白 > `INSET_CHAR_BLANK_W`×带宽、厚 ≥ `INSET_CHAR_THICK_W`×带宽、跨度 < `INSET_CHAR_EXT`（占带宽比）、峰 < LAYER2_BOLD 的一段墨是字的单画
#: （列首/列尾「一」「二」「十」），不是版框线——真内缩框线通栏（后汉书 01/02/05/32 四册上端 d 档 ≥0.82 峰、≥0.88 跨度的 60+ 个端口
#: 全部不受影响；离端点 >0.10 带宽的 d 档里跨度<0.75 的只有 15 列，看图全是字：01:168:7、182:6 的「一」，02:8:8、05:187:1 等）。
#: 窗口顶按 top_layers=1 落在内框线上后，列首「一」离窗口顶 51~56 行、薄 16~17 行、跨度 ~0.6，旧判据把它当内缩线削掉，
#: 邻字被补成重复字（换包后「各一等」→「各等等」，CV2 12-22）。尺度按带宽的比例记，不写死像素。
INSET_CHAR_BLANK_W = 0.10
#: 下端（`glued=True` 那一支）要离端点更远才算字：脉经第1册下端内缩框线的黑块离端点 22~32 行（0.12~0.18 带宽，厚 13~29、跨度 0.2~0.65、峰 <0.6，
#: 与「一」的数字重叠，只有离端点的距离分得开），被上面的判据当字留下，底框黑块带进末格（1:44:10:20、22:5:20 等 7 列，CV2 12-22）；
#: 真「一」离端点 ≥51 行（≥0.26 带宽）。取 0.22。上端不变。
INSET_CHAR_BLANK_W_BOTTOM = 0.22
INSET_CHAR_EXT = 0.75
#: 墨段厚度 ≥ 这么多带宽才算字的横画（后汉书「一」薄 14~21 行、带宽 ~195）；磨细的内缩框线只有 5~10 行（01 p24 三列 7~10 行，按版框留着）。
INSET_CHAR_THICK_W = 0.06
#: 下端**第三道**线（剥完内外两道之后第二次找）只认边距证据（2026-11-25，ZM 报殿本列末「二/三」被判成「一」）：
#: 末字的下横（「二」「三」满宽粗横、前面隔白）跨度够 0.85，旧判据把它当第三道线剥掉（vol21 p130c2 剥 82 行、vol03 p64c1
#: 剥 129 行，正常 43）。真框线横贯整列、在文字带外的边距里也有墨，字止于文字带；位置分不开（Step1 线常落在外框内沿，
#: 深剥 59–85 行有对有错），所以第三道不看跨度／Step1 位置，只看边距。第二道（内框）判据不变。
INNER_COV = 0.35
INNER_EDGE = 0.15


def _thin_bar_then_floor(p: np.ndarray, blank: int, bar_coverage: float,
                         floor_t: float, floor_run: int, cap: int = 40,
                         fringe_max: int | None = None, edge_touch: np.ndarray | None = None
                         ) -> tuple[int, int] | None:
    """从 `blank` 起在 `cap` 行内找「高墨薄段（≥bar_coverage）→ 低平底（≤floor_t，
    连续 ≥floor_run 行）」；找到返回 `(bar_start, bar_end)`，`bar_end` 是第一行低平底
    的下标（切到这里正好把框的下沿含进去）。框的下沿常有一两行 0.3~0.5 的过渡，
    过渡行既不算框也不算底，跳过继续看。

    `fringe_max`（2c `column_end.e_fringe_max`，缺省 None＝不限）：过渡行超过这么多行就不是框的下沿，是粘着框的字
    （首字顶横又粗又满宽，朱楓林集 64:6:1「及」顶上 14 行）——只切到高墨段末（过渡行起点）。
    `edge_touch`（逐行：文字带内的墨碰不碰带的左右边）：过渡行一半以上碰边的是磨残、只剩半截的框（104:6:1「主」头上
    框只剩左半、行墨 0.57），照旧整段切。"""
    n = len(p)
    seen = False
    start: int | None = None
    trans: int | None = None
    for j in range(blank, min(n, blank + cap)):
        v = float(p[j])
        if v >= bar_coverage:
            if start is None:
                start = j
            seen = True
            trans = None
        elif seen and v < floor_t:
            k = j
            while k < n and k < j + floor_run and p[k] <= floor_t:
                k += 1
            if k - j >= floor_run and start is not None:
                if fringe_max is not None and trans is not None and j - trans > fringe_max and (
                        edge_touch is None or float(np.mean(edge_touch[trans:j])) < 0.5):
                    return start, trans
                return start, j
            return None
        elif seen and trans is None:
            trans = j
    return None


def column_border_trim(warped_gray: np.ndarray, band: tuple[int, int] | None = None,
                        ink_threshold: int = 128, ink_eps: float = 0.02,
                        border_max_rows: int = 30, inset_look: int = 70,
                        glue_px: int = 3, bar_probe: int = 8,
                        bar_coverage: float = 0.65, inset_min_peak: float = 0.15,
                        margin_profile: np.ndarray | None = None,
                        floor_t: float = FLOOR_T, floor_run: int = FLOOR_RUN,
                        flush_max: int = FLUSH_MAX, margin_t: float = MARGIN_T,
                        layers: tuple[int, int] = (1, 1),
                        layer_gap: tuple[float | None, float | None] = (None, None),
                        layer_hint: tuple[float | None, float | None] = (None, None),
                        e_fringe_max: int | None = None, b_margin: bool = False,
                        inset_char_veto: bool = False,
                        ) -> tuple[tuple[int, str], tuple[int, str]]:
    """上下版框残墨该削掉几行 —— 返回 `((top_px, top_case), (bottom_px, bottom_case))`。

    **e 档（2026-09-17 加，bxgb 列端残框 89 列的病根）**：边缘一段薄高墨、之后是一段
    **持续的低平底**、再往里才是首字——这是「版框 → 天头 → 首字」的形态，框应当整段
    削掉。此前它落进 b 档只削 `glue_px`=3 行，框剩 3~7 行留在列图里，Step4 再把它
    带进首字的图块（人裁看到的「含有边框噪点」）。原因是天头那段有 0.03~0.14 的
    界行/纸纹底噪，超过 `ink_eps`，于是 `run` 一路走到字身、`thick` 71~372 行，被
    当成「框粘着字」。判 e 要两条：`_thin_bar_then_floor` 找到形态，且 **贴边**
    （`blank <= flush_max`，见 FLUSH_MAX 注）或 **边距里也是墨**（`margin_profile`，
    见 MARGIN_T 注）二者之一。只在 `thick > border_max_rows` 这一支里判——a/d 档
    的行为一位不动。`margin_profile` 由 `clean_column` 在 **抹界行之前** 的图上算，
    别的调用方不传就只认贴边这一条。

    上下界用的是 `column_bounds` 的口径（页面右端 x=0 锚点），落点未必正好压在
    版框上，所以矫正图的头尾常常带进一截版框线。判据在水平投影上分四档：

    * **a 档**：边缘就有墨，且**迅速归零**（连续墨行 <= `border_max_rows`）——
      那一段就是版框本体，整段削掉。
    * **b 档**：边缘有墨且**不归零**（连续墨行很长）——版框跟首字粘连，分不出
      界在哪，只削 `glue_px`（默认 3）行，宁可留一点也不切字。
    * **c 档**：边缘那一片是空白，往里第一段墨又厚又是字——这一端没带进版框，
      **不动**。
    * **d 档**：边缘先是一段空白，往里才碰到一条**薄横线**——版框"内缩"了，
      把空白连同横线一起削掉。这是 `column_bounds` 取 x=0 锚点的直接后果：
      锚点越过了该列真实版框，版框线就落在图里面而不是边上。32 列金标里
      **下端有 8 条是这种**（空白 5~47 行），锚点偏移量 10~49px，只按"边缘
      有没有墨"判会全部漏掉。

    分 a/b/c/d 靠两把尺子，都是拿 32 列金标标定的：

    1. **厚度**（`border_max_rows`）分"版框线"和"字"：跳过前导空白之后第一段
       连续墨的厚度实测**要么 3~13 行（版框线）、要么 91~121 行（首字，跟
       `row-boundaries` 金标的字格高 108.8px 对得上）**，中间 13→91 完全没有
       样本，阈值取 30 落在空档里、且离两边都有余量。
    2. **起始陡度**（`bar_coverage` / `bar_probe`）分"厚墨段是纯首字"还是
       "版框粘着首字"：版框粘着字时墨占比在头 3~4 行就冲到 0.74~0.93，纯首字
       的头 8 行最高只到 0.50。

    书级开关（`column_end` 参数，缺省关＝旧行为；朱楓林集四周單邊、墨重，首字常粘着上框，CV2 11-30）：

    * `e_fringe_max`（只管上端）：e 档「高墨段 → 低平底」之间的过渡行超过这么多行，只切到高墨段末（见 `_thin_bar_then_floor`）。
      下端不用：列尾框线内沿常挂着一串墨疙瘩，几行到十几行、行墨一路往下淡，过渡段长却不是字（41:1、41:2 列尾空着）。
    * `b_margin`（只管上端）：b 档（框粘着字）不再只削 `glue_px`：从边缘起行墨 ≥`bar_coverage`、**边距里也是墨**（≥B_MARGIN_T）的
      连续行整段削掉（框横贯整列、伸进文字带外的边距；字止于文字带）。没有边距证据（边距窄于 MARGIN_MIN_PX）照旧只削 glue_px。
      下端不用：列尾粘框由 2e `cell_shrink.frame_band_dense` 管，这里再削，列尾格界跟着挪、紧框反把界行残段圈进来（55:8:20「紀」）。

    **行墨占比本身不能当判据**（负结果，试过了）：正文中段的字身行墨占比最高
    能到 0.747、中位 0.598，跟内缩版框横线的 0.56~0.93 **完全重叠**——带长
    横画的字（一/三/王之类）整行就是满的。只有把探测限制在"某段墨的头几行"
    才分得开，因为字的顶边必然是细的。
    """
    prof = column_row_profile(warped_gray, band, ink_threshold)
    lo_, hi_ = band if band is not None else (0, warped_gray.shape[1])
    bink = warped_gray[:, lo_:hi_] < ink_threshold
    bw = max(1, hi_ - lo_)
    ez = max(1, int(round(E_EDGE_ZONE * bw)))
    etouch = bink[:, :ez].any(axis=1) | bink[:, -ez:].any(axis=1)

    def line_end(p: np.ndarray, j: int) -> int | None:
        """从线段起点 `j` 往里找线的下沿（LAYER2_FLOOR / LAYER2_HALF 注）；厚过 LAYER2_MAX_ROWS 返回 None。"""
        n = len(p)
        pk = 0.0
        i = j
        while i < n:
            if i - j > LAYER2_MAX_ROWS:
                return None
            pk = max(pk, float(p[i]))
            if pk >= inset_min_peak and (p[i] < LAYER2_FLOOR or p[i] < LAYER2_HALF * pk):
                # 线的淡边（**严格**一路往下走的至多 LAYER2_FADE 行）一起剥掉，别留一两行渣；持平或回升就是字了
                e = i
                while e < min(n, i + LAYER2_FADE) and p[e] > ink_eps and (e == i or p[e] < p[e - 1]):
                    e += 1
                return e
            i += 1
        return i

    def second_layer(p: np.ndarray, ink2: np.ndarray, cut: int, gap: float | None,
                     m: np.ndarray | None = None, hint: float | None = None,
                     glued: bool = False, margin_only: bool = False) -> int | None:
        """`cut` 之后找第二道框线（见 LAYER2_* 注）；找到返回它的下沿，否则 None。

        `hint`：Step1 内框线离这一端的行数（位置证据，见 LAYER2_EXTENT_HINT 注）。
        `glued`：认不认与字粘着的线（只给下端：列首第二道之后紧跟首字的顶横，
        分不清是线还是字——vol02 p101c6、p35c4 试过，削掉的是首字的顶，列首照旧要求线后归零）。"""
        if gap is None:
            return None
        j = cut
        limit = cut + int(gap * LAYER2_GAP_K + LAYER2_GAP_ADD)
        # 上一刀留下的淡尾（行墨仍在**严格**往下掉，p11c1：e 档切在 0.64→0.21→0.16 的半截上）算上一道的，跳过
        while 0 < j < len(p) and p[j] > ink_eps and p[j] < p[j - 1]:
            j += 1
        tail = j
        while True:
            while j < len(p) and j < limit and p[j] <= ink_eps:
                j += 1
            if j >= len(p) or j >= limit:
                return None
            k = j
            while k < len(p) and p[k] > ink_eps:
                k += 1
            if float(p[j:k].max()) >= inset_min_peak:
                break
            j = k                                # 噪点段（vol02 p123c9：两道框之间 3 行麻点）：跳过接着找
        thin = int((np.cumprod(p[j:j + HAIRLINE_ROWS + 1] > ink_eps)).sum()) <= HAIRLINE_ROWS    # 墨段只有发丝线那么厚（见 HAIRLINE_ROWS）
        if glued and hint is not None and not thin and j > hint + INNER_SEARCH and not (
                p[max(0, int(hint) - INNER_SEARCH):int(hint) + INNER_SEARCH + 1] > ink_eps).any():
            return None                          # Step1 说内框在这儿、这儿却是白纸（内框磨没了），再往里的墨是字（vol05 p23c7）
        if glued and hint is not None and not thin and j > hint + FAR_FROM_INNER:
            return None                          # 候选起点远在 Step1 内框线之外 FAR_FROM_INNER 行以上：是字（见该常量注）
        if glued:
            k = line_end(p, j)
        else:                                    # 老口径：线之后必须归零，下沿就是归零处
            k = j
            while k < len(p) and p[k] > ink_eps:
                k += 1
            k = None if k - j > LAYER2_MAX_ROWS else k
        if k is None:
            return None
        pk = float(p[j:k].max())
        if int((p[tail:j] <= ink_eps).sum()) < LAYER2_BLANK_MIN and pk < LAYER2_BOLD \
                and not (cut < len(p) and p[cut] >= LAYER2_BOLD):
            return None                          # 两道框之间必隔着白纸；紧接上一道的淡墨是字的底
        core = int((p[j:k] >= 0.5 * pk).sum())
        if core > LAYER2_CORE_MAX and pk < LAYER2_BOLD:
            return None
        c0 = j + int(np.argmax(p[j:k] >= 0.5 * pk))
        r = c0
        while r - 1 >= j and p[r - 1] > LAYER2_RAMP_INK:
            r -= 1
        if c0 - r > LAYER2_RAMP and pk < LAYER2_BOLD:
            return None                          # 缓起：字的底边，不是线
        cols = np.where(ink2[j:k].any(axis=0))[0]
        extent = (cols[-1] - cols[0] + 1) / bw if len(cols) else 0.0
        if margin_only and k - j <= HAIRLINE_ROWS and extent >= HAIRLINE_EXTENT:
            return k                             # 通栏发丝线（≤HAIRLINE_ROWS 行厚）：字的笔画至少 6 行，这是磨出来的框线（vol17 p14c9 空列底）
        if margin_only and (j - cut < THIRD_GAP_MIN or hint is None or j > hint + THIRD_NEAR_INNER):   # 第三道只认边距证据（见 THIRD_MARGIN_T 注）
            if m is not None and float(m[j:k].max()) >= THIRD_MARGIN_T and \
                    float(m[j:k].max()) - float(np.median(m)) >= LAYER2_MARGIN_RISE:
                return k
            return None
        if extent >= LAYER2_EXTENT:
            return k
        if hint is not None and j - INNER_SEARCH <= hint <= k + INNER_SEARCH \
                and extent >= LAYER2_EXTENT_HINT:
            return k
        # 跨度不够（磨损的框线只剩几截，vol02 实测列首第二道常只有 0.5~0.8 宽）时看**边距证据**：
        # 框线横贯整列、在文字带外的边距里也是墨；字止于文字带（口径同 e 档的 MARGIN_T）
        # 边距里常年有界行（每一行都是墨），所以比的是**高出这一列边距的常态**多少，不是绝对值
        # 下端候选已远在 Step1 内框线里面（j > hint + THIRD_NEAR_INNER）时，界行抖 1~2px 就让单行 m 飙到 0.75~0.82
        # （skzm03 p97c9「士→十」、zm01 p45c2/p149c7、zm10 p98c8 实测，四处全是真字横笔），与第三道同口径用 THIRD_MARGIN_T。
        mt = THIRD_MARGIN_T if glued and hint is not None and j > hint + THIRD_NEAR_INNER else margin_t
        if m is not None and float(m[j:k].max()) >= mt and \
                float(m[j:k].max()) - float(np.median(m)) >= LAYER2_MARGIN_RISE:
            return k
        return None

    def two(p: np.ndarray, m: np.ndarray | None, ink2: np.ndarray, n_layers: int,
            gap: float | None, hint: float | None = None, glued: bool = False,
            b_cut: bool = False, et: np.ndarray | None = None, fringe: int | None = None) -> tuple[int, str]:
        px, case = one(p, m, b_cut, et, fringe)
        if inset_char_veto and case == "d" and px:
            # 内缩线通栏；离端点远、跨度不够的一段薄墨是字的单画（INSET_CHAR_* 注）
            s0 = px
            while s0 > 0 and p[s0 - 1] > ink_eps:
                s0 -= 1
            bw_ = ink2.shape[1]
            cols_ = np.where(ink2[s0:px].any(axis=0))[0]
            ext_ = (cols_[-1] - cols_[0] + 1) / max(1, bw_) if len(cols_) else 0.0
            if s0 > (INSET_CHAR_BLANK_W_BOTTOM if glued else INSET_CHAR_BLANK_W) * bw_ and px - s0 >= INSET_CHAR_THICK_W * bw_ and ext_ < INSET_CHAR_EXT \
                    and float(p[s0:px].max()) < LAYER2_BOLD:
                return 0, "c"
        if n_layers >= 2 and not glued and case == "d" and px and int(np.argmax(p > ink_eps)) > FLUSH_MAX \
                and float(p[:px].max()) < LAYER2_BOLD:
            # 上端内缩（离顶 > FLUSH_MAX 行）冒出来的「第一道线」，紧接着 TOP_NEXT_INK 行内又有墨：是首字的一道横画，不是框
            # （vol16 p164c3「三」首横离顶 9 行、与次横隔 24 行，被当第一、二道框剥掉只剩「一」）。真框残线之后是天头，
            # 空 ≥35 行（vol03 上端 17 列框残线之后都是空或 150 行外）；粗框条（峰 ≥LAYER2_BOLD，vol03 p98c7 峰 0.95）不算，字的一道横画峰值 ≤0.5
            k = px
            while k < len(p) and p[k] < inset_min_peak:
                k += 1
            if k < len(p) and k - px <= TOP_NEXT_INK:
                return 0, "c"
        if n_layers >= 2 and case in ("a", "d", "e") and px:
            # 至多再剥两道：vol02 有的列尾除了内外两道框，最外还压着一截页边/上一道框的残墨
            # （第一刀削掉的是那截，外框粗线与内框虚线都还在，p17c4 实测）
            got = 0
            for it in range(2):
                k = second_layer(p, ink2, px, gap, m, hint, glued, margin_only=glued and it >= 1)
                if k is None:
                    break
                px, got = k, got + 1
            if got:
                return px, case + str(got + 1)
        return px, case

    def one(p: np.ndarray, m: np.ndarray | None, b_cut: bool = False,
            et: np.ndarray | None = None, fringe: int | None = None) -> tuple[int, str]:
        # 从边缘往里找「第一段够格的墨」。噪点段要**跳过去接着找**，不能
        # 见到一段弱墨就收工（2026-09-18 修）——原先判成噪点直接 `return c`，
        # 于是扫描停在噪点上，再也看不到它后面的真框：
        # bxgb p16c17 下端实测，外缘 7 行白 → 7 行弱墨（峰值 0.062）→ 22 行白
        # → **真框（峰值 1.000）**，判了 c「这一端没带进版框」，框墨整条留在
        # 列图里。全书 53 个 c 档端口里 46 个是这么漏的（峰值 0.93~1.00）。
        #
        # 连带影响：`column_gate` 量墨跨度推 `n_raised_hint` 时把这条框墨算成
        # 字，跨度多出 0.5~0.7 格 → 误判「这列多一个字」→ DP 多切一格。
        start = 0
        blank = run = 0
        while True:
            blank = start
            while blank < len(p) and p[blank] <= ink_eps:
                blank += 1
            if blank > inset_look or blank >= len(p):
                return 0, "c"                 # 边缘一大片空白，里面是正文
            run = blank
            while run < len(p) and p[run] > ink_eps:
                run += 1
            thick = run - blank
            if thick > border_max_rows:
                break                          # 厚墨段：交给下面的 e/b/c 判据
            if blank == 0:
                return run, "a"                 # 贴着边缘，削掉几行无害
            # 内缩档：要求这条线本身有像样的墨，否则那是噪点不是版框
            # （vol01/142 c6 上端：空白 30 行后 3 行、墨占比只有 0.03，
            #   人裁的结论是"没残墨"，早先按 d 档削了 33 行是假阳性）
            if float(p[blank:run].max()) >= inset_min_peak:
                return run, "d"
            start = run                        # 是噪点——跳过它继续往里找
        # e 档：run 很长只是因为天头底噪 > ink_eps。头部若是「薄高墨段 → 持续低平底」，
        # 那就是框接天头，不是框粘着字（理由与实测见函数 docstring 及 FLOOR_T 注）。
        flush = blank <= flush_max
        e = _thin_bar_then_floor(p, blank, bar_coverage, floor_t,
                                 min(floor_run, FLOOR_RUN_FLUSH) if flush else floor_run,
                                 fringe_max=fringe, edge_touch=et)
        if e is not None:
            bar_start, bar_end = e
            margin_ok = (m is not None and bar_end > bar_start
                         and float(np.median(m[bar_start:bar_end])) >= margin_t)
            if flush or margin_ok:
                return bar_end, "e"
        # 厚墨段：是版框粘着字，还是**压根就是字**？看起始陡度——版框线一上来
        # 就满宽（头 3~4 行冲到 0.74~0.93），字的顶/底边必然是细的、缓起。
        # 这一条以前只在内缩档用，贴边档一律判 b（粘连），结果把"末字顶到
        # 边缘"整批误报成版框：64 条端裁决实测错 7 条，全是底端的 b→金标 none。
        if float(p[blank:blank + bar_probe].max()) >= bar_coverage:
            if b_cut and m is not None:
                k = blank
                while k < len(p) and k - blank < border_max_rows and p[k] >= bar_coverage and m[k] >= B_MARGIN_T:
                    k += 1
                if k - blank > glue_px:
                    return k, "b"              # 框粘着字，削到伸进边距的满宽段为止
            return blank + glue_px, "b"        # 版框粘着字，只削一点
        return 0, "c"                           # 是字不是版框，什么都不削

    mrev = None if margin_profile is None else margin_profile[::-1]
    return (two(prof, margin_profile, bink, layers[0], layer_gap[0], layer_hint[0], b_cut=b_margin, et=etouch,
                fringe=e_fringe_max),
            two(prof[::-1], mrev, bink[::-1], layers[1], layer_gap[1], layer_hint[1], glued=True))


def strip_column_borders(warped_gray: np.ndarray, band: tuple[int, int] | None = None,
                          **kwargs) -> np.ndarray:
    """把上下版框残墨抹成背景白，返回**同尺寸**的新图（理由同 `strip_column_rules`）。

    调用顺序是**先侧后上下**：`strip_column_rules` -> `column_text_band` ->
    这个函数，因为"归不归零"必须在排除了两侧界行的水平投影上判。
    """
    (top_px, _), (bot_px, _) = column_border_trim(warped_gray, band, **kwargs)
    out = warped_gray.copy()
    if top_px:
        out[:top_px] = 255
    if bot_px:
        out[warped_gray.shape[0] - bot_px:] = 255
    return out


def band_strip(warped_gray: np.ndarray, ink_threshold: int = 128, **bar_kw
               ) -> tuple[np.ndarray, tuple[int, int], np.ndarray]:
    """2b 定字带左右边：返回 `(去噪图, band, 界行抹白后的图)`。

    `clean_column` 的前半（2026-11-25 五小步拆分，算法一字未改）：`column_text_band` 必须在抹白之前的图上定带，
    `strip_column_rules` 再抹带外的界行。`bar_kw` 是写本／全唐文的书级开关（`first_valley`、`inner_bar_span`、
    `bar_after_min_peak`）。
    """
    denoised = denoise_column(warped_gray, ink_threshold=ink_threshold)
    band = column_text_band(denoised, ink_threshold=ink_threshold, **bar_kw)
    no_rules = strip_column_rules(denoised, ink_threshold=ink_threshold, **bar_kw)
    return denoised, band, no_rules


def trim_ends(denoised: np.ndarray, band: tuple[int, int], no_rules: np.ndarray, ink_threshold: int = 128,
              **kwargs) -> tuple[np.ndarray, dict]:
    """2c 列端字：上下端抹版框，返回 `(清干净的图, {"top": …, "bottom": …})`。

    `clean_column` 的后半（算法一字未改）。`denoised` 是抹界行**之前**的图——e 档的边距证据要在它上面算
    （抹白之后带外全是白，版框横贯整列这一特征就看不见了，见 `column_border_trim` 的 `MARGIN_T` 注）。
    """
    margin_profile = None
    lo, hi = band
    if lo + (denoised.shape[1] - hi) >= MARGIN_MIN_PX:
        binm = denoised < ink_threshold
        margin_profile = np.concatenate([binm[:, :lo], binm[:, hi:]], axis=1).mean(axis=1)
    inner_bottom = kwargs.pop("inner_bottom", None)
    hint = (None, None if inner_bottom is None else denoised.shape[0] - inner_bottom)
    (top_px, top_case), (bot_px, bot_case) = column_border_trim(
        no_rules, band, ink_threshold=ink_threshold, margin_profile=margin_profile,
        layer_hint=hint, **kwargs)
    layers = kwargs.get("layers", (1, 1))
    if inner_bottom is not None and layers[1] >= 2:
        prof = column_row_profile(no_rules, band, ink_threshold)
        h = len(prof)
        y0 = max(0, int(round(inner_bottom)) - INNER_SEARCH)
        y1 = min(h, int(round(inner_bottom)) + INNER_SEARCH + 1)
        if y1 > y0:
            r = y0 + int(np.argmax(prof[y0:y1]))
            if prof[r] >= INNER_COV:
                t = r
                while t - 1 >= y0 - 4 and prof[t - 1] >= INNER_EDGE:
                    t -= 1
                if h - t > bot_px:
                    bot_px, bot_case = h - t, bot_case + "i"
    text = no_rules[:, lo:hi] < ink_threshold
    top_px, bot_px = char_bar_kept(text, top_px), char_bar_kept(text[::-1], bot_px)
    out = no_rules.copy()
    if top_px:
        out[:top_px] = 255
    if bot_px:
        out[out.shape[0] - bot_px:] = 255
    return out, {"top": {"px": top_px, "case": top_case}, "bottom": {"px": bot_px, "case": bot_case}}


def clean_column(warped_gray: np.ndarray, ink_threshold: int = 128,
                  **kwargs) -> tuple[np.ndarray, dict]:
    """去噪 + 清两侧界行 + 清上下版框（= `band_strip` ＋ `trim_ends`），返回 `(清干净的图, 诊断)`。

    五小步拆分（2026-11-25）后刻本链的 Step 分开调 `band_strip`（2b）与 `trim_ends`（2c）；这个合起来的入口
    留给评测、脚本和测试。**顺序是有讲究的**：定带在抹白之前，削端在抹白之后只看文字带宽度内。
    """
    bar_kw = {k: kwargs.pop(k) for k in ("bar_after_min_peak", "first_valley", "inner_bar_span", "stroke_guard", "guard_narrow", "guard_rows", "guard_narrow_reach", "guard_inner_ink") if k in kwargs}
    denoised, band, no_rules = band_strip(warped_gray, ink_threshold, **bar_kw)
    out, diag = trim_ends(denoised, band, no_rules, ink_threshold, **kwargs)
    return out, {"band": band, **diag}


#: `refine_top_by_frame`（2026-09-20）：列窗上界之上再看这么多行找版框。
TOP_REFINE_PROBE = 90
#: 认框用满宽段——行墨占比 ≥ 此值且连续 ≥ TOP_REFINE_MIN_RUN 行。与 Step2 `frame_residue` /
#: Step4 `FRAME_BAND_COV` 同一把尺（bxgb 1065 个削干净端口零误报；二/三 的横笔 ≤0.7 够不着）。
TOP_REFINE_COV = 0.85
TOP_REFINE_MIN_RUN = 3
#: 框下沿离 top_y 至少这么多行才动（≤2 行是正常的贴框，别为几像素折腾）。
TOP_REFINE_MIN_GAP = 3
#: 探针要越过 top_y 往下再看这么多行（2026-09-19）。**不看下面就会认错框**：
#: Step1 把 top_y 正正切在真框上时，真框被探针窗口的下边界腰斩、凑不满 MIN_RUN，
#: 于是函数转而抓住更上面那条**外框/上欄線**，把 top_y 提到它下沿——真框反被圈进列图。
#: vol02 实测被上移的列里 47% 属于这种（Step1 本来就是对的）。越过下界多看几行，
#: 真框就能完整成段、被认出来，`_frame_covers_top` 据此否决这次上移。
TOP_REFINE_BELOW = 6
#: 「top_y 已在框上」否决的例外（2026-11-05，SJ 查史記 02:5）：top_y 附近的满宽段可能是首字的顶横（「姓」）或夹注两字
#: 顶齐（「岳時」）。上面另有一道满宽段、两段之间夹着连续这么多行的字墨，就说明 top_y 落在字里，照常提到上面那道框下沿。
#: 真框压在 top_y 上、上面是外框／上欄線时两者之间是白的，否决照旧。
TOP_REFINE_VETO_INK_ROWS = 20
#: 行墨占比到这个就算「有字墨」（字的横笔、竖笔都够得着，纸面噪点够不着）。
TOP_REFINE_VETO_INK_COV = 0.04
#: 上面那道满宽段与字墨之间要先有这么多行白（行墨 < TOP_REFINE_VETO_BLANK_COV），见 `_ink_between`。
TOP_REFINE_VETO_GAP_ROWS = 3
TOP_REFINE_VETO_BLANK_COV = 0.02


def _ink_between(rows: np.ndarray, a: int, b: int) -> bool:
    """`rows[a:b]` 里先有一段白（≥ TOP_REFINE_VETO_GAP_ROWS 行、行墨 < TOP_REFINE_VETO_BLANK_COV）、白之后有连续
    ≥ TOP_REFINE_VETO_INK_ROWS 行的字墨（行墨占比 ≥ TOP_REFINE_VETO_INK_COV）。
    要先见白：粗框条的下沿是一片渐淡的墨（殿本 vol20 p179、vol40 p143 双线框，框条下 20 多行 0.6→0.05 一路连着里层细线），
    紧贴着上面那道满宽段，不是字。框和首字之间总隔着白。"""
    k, blank = a, 0
    while k < b and blank < TOP_REFINE_VETO_GAP_ROWS:
        blank = blank + 1 if rows[k] < TOP_REFINE_VETO_BLANK_COV else 0
        k += 1
    if blank < TOP_REFINE_VETO_GAP_ROWS:
        return False
    run = 0
    for v in rows[k:b]:
        run = run + 1 if v >= TOP_REFINE_VETO_INK_COV else 0
        if run >= TOP_REFINE_VETO_INK_ROWS:
            return True
    return False


def refine_top_by_frame(gray: np.ndarray, win: ColumnWindow,
                        probe: int = TOP_REFINE_PROBE, cov: float = TOP_REFINE_COV,
                        min_run: int = TOP_REFINE_MIN_RUN,
                        min_gap: int = TOP_REFINE_MIN_GAP, det: bool = False, ruled: bool = False) -> float:
    """列窗上界之上若还看得见**版框**（离上界 ≥ min_gap 行），把上界提到框的下沿。
    返回上移的行数（0 = 没动）。

    Step1 的上版框是整页一条直线；线拟合被首行字的顶边带偏时（bxgb p48/p54：整页首字
    顶边齐平，投影上是一条比厚框更「尖」的峰），这条线落在**首行字的顶边**而不是框上，
    离真框 12~22px。后果分两种，都是首字丢顶：
    - 首字比上界高（二十/三 这类），顶部整块不在列图里；
    - 首字顶边恰在上界，`column_border_trim` 见「贴着列图顶端的一条薄横」就按 a 档当框线
      削掉 6~16 行——二 变一、三 变二、六 丢点、冢 丢宀（用户审阅标的首字 seg_defect 16 条，
      13 条在这两页）。
    第一版只在「框与上界之间夹着字墨」时才动，漏掉第二种。列图本来就该从框的内缘起，
    框在上界之上多远都是错，所以只要看见框、离上界 ≥ min_gap 行就提；多出来的几行白
    由 Step3 的候选/`trim` 的 c 档照常处理。全书实测只有 p48/p54 两页触发。

    判据用满宽段（`TOP_REFINE_COV`），不用「像不像线」：二/三 的顶横再宽也到不了 0.85；
    上界之上是页边，除了框没有别的满宽墨。只对普通列（`border_top_in_column == 0`、非抬头）
    做，且只往上提、不往下推。下版框不需要镜像（探针全书 0 列，`BOTTOM_PAD` 早多开 40 行）。
    """
    if win.raised or win.border_top_in_column > 0.5 or win.top_y < probe:
        return 0.0
    # 往下多看 TOP_REFINE_BELOW 行：真框正压在 top_y 上时，只看上方会把它腰斩，
    # 反而去抓更上面的外框（见 TOP_REFINE_BELOW 的注释）。
    below = int(TOP_REFINE_BELOW)
    strip = warp_column(gray, win.left, win.right, win.top_y - probe, win.top_y + below, det=det, ruled=ruled)
    if strip.ndim == 3:
        strip = strip[:, :, 0]
    if strip.shape[1] < 20:
        return 0.0
    rows = (strip[:, 6:-6] < 128).mean(axis=1)
    full = rows >= cov
    # `top_y` 已经落在框上（或框刚好在它下面一点）——Step1 是对的，别动；
    # 除非上面另有一道满宽段、中间夹着字墨（top_y 附近那道是首字顶横，见 TOP_REFINE_VETO_INK_ROWS）。
    near = max(0, probe - min_run)
    veto = bool(full[near:].any())
    runs: list[tuple[int, int]] = []
    a = None
    for i, v in enumerate(list(full) + [False]):
        if v and a is None:
            a = i
        if not v and a is not None:
            if i - a >= min_run:
                runs.append((a, i - 1))
            a = None
    if not runs:
        return 0.0
    if veto:
        # 上面那道满宽段：完全落在 top_y 附近那道之上（中间至少隔一行非满宽）
        first_near = near + int(np.argmax(full[near:]))
        while first_near > 0 and full[first_near - 1]:
            first_near -= 1
        above = [r for r in runs if r[1] < first_near - 1]
        if not above or not _ink_between(rows, above[-1][1] + 1, first_near):
            return 0.0
        runs = above
    # 只认 top_y 之上的段（下面那几行是为了看清真框才多取的，不能当搬迁目标）。
    runs = [r for r in runs if r[1] < probe]
    if not runs:
        return 0.0
    fb = runs[-1][1]
    delta = float(probe - 1 - fb)
    if delta < min_gap:
        return 0.0
    win.top_y -= delta
    win.border_top_y = win.top_y
    return delta


def warp_page_columns(gray: np.ndarray, result: BorderDetectionResult,
                       denoise: bool = False, **window_kwargs
                       ) -> list[tuple[ColumnWindow, np.ndarray]]:
    """整页逐列矫正，返回 `[(窗口, 列图), ...]`。Step 2 的正门。"""
    out = []
    for win in page_column_windows(result, **window_kwargs):
        img = warp_column(gray, win.left, win.right, win.top_y, win.bottom_y)
        if denoise:
            img = denoise_column(img)
        out.append((win, img))
    return out
