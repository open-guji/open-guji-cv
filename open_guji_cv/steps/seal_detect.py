"""印章定位：原图＋版框 → 本页每方印的类别与外框。印章系统化第 1 期（2026-10-22）。

## 起因

用户 10-22：「在整个页面一开始、整个识别开始的时候就确定出来印章在什么位置，后边就不用再识别了。」
此前印章由四段代码各认一遍（`occlusion.page_occluded` 的格级密度、`occlusion.find_seal_box` 的
窗口模板、`row_segment._empty_zone_seal` 的表空段墨团、碎墨判空），都在切完格之后，判得也不一致。
这一步紧跟 Step1 版框（只用版框定大印的位置，Step1 本身不识别字），在切分、识别之前；
产物 `seals` 是后面各步认印的唯一来源（第 2 期起改各步去读它）。

## 两类印、两条判据（殿本四库总目十册 1,707 页普查）

1. **大印 `stain`**（卷首叶 p2/p3、卷端页的藏书印）：印泥斑驳，页面上是成片的「中等墨点」
   （面积 `DOT_AREA` 内的连通块，太小是噪声、太大是字的笔画）。按 `GRID` 像素网格数墨点、
   3×3 平滑，≥ `HOT` 的格连成区，区内峰值 ≥ `min_peak` 才算印。印近于方形，区的宽高比
   不在 `ASPECT` 内的不算——各册 p2 的书签条（细长，满是碎墨）就是这样排掉的。
   十册：印页峰值 23.9–42.4，无印页 ≤ 19。密度只用来判**有没有**大印；位置有更强的规律
   （Sheldon 10-22）：印紧贴版框上边与右边，宽正好是整个版框（九列），高与宽相等。所以外框
   取版框右上角起、边长＝版框宽的正方形（`stain_square`，`source="frame"`）；页面弯曲带来的
   几十像素误差不管。读不到版框才退回密度区的外接框（`source="density"`）。
   只有宽 ≥ `BIG_FRAC`×版框宽的密度区才按大印套正方形（1.2，殿本 vol21–50 首跑）：卷末小印印得淡时
   碎墨也成一块密度区，但只有 600–900px 宽，原来也套了整页正方形，把大半页正文判成遮挡（vol35 p173 42 格）。
   窄区（≤ `SMALL_FRAC`）落在版框里、页上又没认出小印时，在这块里找模板最像的位置，分数 ≥ `SMALL_SCORE`
   就按小印记，否则不算印。
   印既然紧贴版框上边，版框上边往下一条（高 `GRID`）里就该满是印泥墨点：这条的墨点密度（每 `GRID`² 的个数）
   ≥ `TOP_BAND` 才按大印记（1.4，A20 11-03 报）。换图源 siku-qiefen-v2（缩到约 0.7 倍）后，普通正文页的字也碎成
   中等墨点，整页密度峰到 20–28，过了 `min_peak`，殿本 vol04–99 有 37 册 130 页正文页被套了整版大印、整页格判成「被印遮挡」；
   这些页顶条只有 0–14（顶格字以下多是空白），真大印页 19.7–124。
2. **小印 `crisp`**（卷末「乾隆御覽之寶」）：模板（`config/seal_templates/`）在 1/4 降采样图上
   整页搜。分数不用 NCC——印压在正文上时印里有字，NCC 掉到 0.3（vol09 p265 原来认不出）——
   而用「模板笔画处有墨的比例 − 模板空白处有墨的比例」：印下压字只会抬高第二项一点，
   第一项仍接近 1。笔画覆盖 ≥ `min_cover` 且分数 ≥ `min_score` 才算印。十册：印页覆盖
   0.68–0.87、分数 0.29–0.80；无印页覆盖 ≤ 0.56、分数 ≤ 0.19。vol21–50 卷末印更淡（覆盖 0.50–0.58），
   门槛 1.2 起由 0.6 降到 0.5，分数门槛不变。

3. **实线大印**（书级开关 `unified`，缺省开，2026-11-30 改缺省开，原 `big_seal` 并入）：写本（史記、汉书文渊阁本）的大印不是殿本那种碎点印，是印文清楚的实线轮廓
   方印（宽约 0.30–0.40 倍页宽）。密度判据（碎点）认不出，殿本小印模板又只有一个尺度。`big_seal_hit` 用 `config/seal_templates_big/`
   的模板在页顶一条（印紧贴版框上边）按页宽比例多尺度搜，分数同小印；史記 40 方人核框＋汉书 7 方金标，只用一个模板、排除模板来源页：
   sj05_85 模板 42/42，sj09_164 模板 39/42；无印页分数 ≤ 0.25（门槛 0.28）。认出后取代同页的密度大印与重叠的小印命中——**例外**：
   旧路径已按殿本小印模板认出同一方印（crisp＋template，殿本卷末「乾隆御覽之寶」）时不动它，也保住下游靠「有没有 template」
   分大小印的约定（大印是 stain、不带 template；有模板笔画掩码的是 crisp）。关着时所有书逐字节同旧版。
   第一阶段「旧路径先跑、新检出器只补」是殿本 L0 的过渡，后续再把密度大印、殿本小印收进同一个检出器（那一步殿本会过期，另行评估）。
   `big_seal*` 五个键退役：读了不用、不进参数 dump（组配置 wenyuange@4 还写着）。

## 人核覆盖

书级 `params.seal_detect.overrides`：`{页号: [{kind, bbox}, …]}`，写了的页整页以它为准
（空表＝本页无印），`source="manual"`。bbox 是规范空间（右上原点）。算法认不准的个别页用它补，
不往判据里堆特例。
"""

from __future__ import annotations

from open_guji_cv.cv_root import cv_root
from functools import lru_cache

import numpy as np
from pydantic import BaseModel, Field, model_serializer, model_validator

from ..core.anchor import bbox_tl_to_tr
from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..products.kinds.seals import PageSeals, Seal

SEAL_TPL_DIR = cv_root() / "config" / "seal_templates"
#: 写本大印模板（`big_seal` 用）：史記文淵閣本卷末「乾隆御覽之寶」实线轮廓大印，原分辨率二值笔画（黑字白底），
#: 不同册、不同页的印大小只差在 0.30–0.40 倍页宽之间，按页宽比例多尺度搜
BIG_TPL_DIR = cv_root() / "config" / "seal_templates_big"

DOT_AREA = (3, 150)    # 中等墨点的面积（像素），同 occlusion.OCC_AREA_MIN/MAX
GRID = 150             # 墨点计数网格（像素）
HOT = 12               # 平滑后 ≥ 这个数的格连成区
ASPECT = (0.5, 2.0)    # 大印区宽高比
SCALE = 0.25           # 小印模板搜索的降采样比
STROKE_DILATE = 9      # 模板笔画膨胀（原分辨率像素），容纳印的错位与晕染
#: 密度区宽 ≥ 这个比例 × 版框宽才是大印（按版框定正方形外框）。殿本 vol21–50 普查：大印区 1500–1950px（版框约 1650），
#: 卷末小印（乾隆御覽之寶）印得淡、模板没过门槛时，它的碎墨也会成一块密度区，只有 600–900px 宽
BIG_FRAC = 0.75
#: 密度区宽 ≤ 这个比例 × 版框宽、一半以上落在版框里：按小印算，外框取模板在这块里最像的位置
SMALL_FRAC = 0.55
#: 按小印算时模板分数的下限：卷末淡印 0.23–0.43；页底、页角的碎墨块（vol47 p7/p63/p87、vol46 p95）≤ 0.16
SMALL_SCORE = 0.2
#: 小印模板量在的页面尺度：殿本原扫描的版框宽（px）。版框宽与它差出 SCALE_TOL 以上的页，搜小印时按比例降采样，
#: 让模板和页上的印一样大（1.3，换图源 siku-qiefen-v2 缩到 0.66–0.79 倍，模板不缩就认不出卷末小印：vol15 新 p151、
#: vol28 新 p192、vol40 新 p173）。大印的墨点密度不跟着缩放：试过整页缩放回原尺度，卷端大印（vol28 新 p103）反而测不出
FRAME_W_REF = 1650.0
SCALE_TOL = 0.15
#: `frame_scale` 的合理范围 [1/K_MAX, K_MAX]：版框宽读错（左右竖线读到一起等）时 k 可到 30–40，页图放大几十倍，单页吃 8 GB（康熙 05 p2 k=43.4）；超出范围当读不到版框，按 1 算。
K_MAX = 4.0
#: 版框上边往下一条（高 GRID）的墨点密度（每 GRID² 个数）≥ 这个数才是大印。殿本 vol04–99 新图源普查：真大印 19.7–124
#: （最淡的是 vol75 p1、vol74 p1 卷首印 19.7、24.3），正文页误判的 0–13.9（vol29 p158 顶格抬头字）
TOP_BAND = 16.0
#: 大印（source=frame）的密度块形状：真大印是紧贴页顶的方块（殿本 8 页、汉书 3 页：块顶＝0，高宽比 0.93–1.09）。
#: 全唐文／脈經的误报块要么不在页顶（块顶 600–1950）、要么是半页到整页的长块（高宽比 0.56–1.51），
#: 版框方块又大到盖住大半页（边长 2.3–3.2k px）。块顶 > BIG_TOP_MAX 或高宽比出 [BIG_AR_LO, BIG_AR_HI] 的不当大印（CV1 2026-12-01，19 页人核金标原图量）
BIG_TOP_MAX = 150
BIG_AR_LO = 0.8
BIG_AR_HI = 1.25
#: 印下面的纸面噪点把密度块往下拖长、高宽比出了界（史記 36 册 p2：印到 1730、块到 2400，1.37）：块贴页顶，且版框正方形里的
#: 墨点密度 ≥ SQUARE_MIN、是正方形以下那段的 SQUARE_OVER 倍以上，仍按大印记。整页均匀的脏底（全唐文、脈經的半页到整页长块）上下差不多，过不了
SQUARE_MIN = 20.0
SQUARE_OVER = 3.0


#: 12-23 开关清理：下面三个原是 `SealDetectParams` 字段，全库无人改过，收成常量（测试要关掉小印就 monkeypatch `MIN_COVER`）。
MIN_PEAK = 20.0    # 大印：网格里中等墨点密度的峰值下限
MIN_COVER = 0.5    # 小印：模板笔画处有墨的比例下限
MIN_SCORE = 0.25   # 小印：覆盖率减底色墨率的分数下限


class SealDetectParams(BaseModel):
    overrides: dict[int, list[dict]] = Field(default_factory=dict)
    """页号 → 人核的印列表 `[{"kind": "stain"|"crisp", "bbox": [x0, y0, x1, y1]}]`（规范空间）；空表＝无印。"""
    stain_pages: list[int] | None = None
    """大印只认这些页（2026-11-02，A32）。None＝每页都找（缺省，殿本）。写本扫描纸面噪点多，整页会被当成大印
    （史記文渊阁 fgon 包：册01 p54、册02 p48–194 等 14 页没有印却判了大印，115 格误判遮挡；真印页与误判页的
    密度峰值 22–63 互相重叠，调门槛分不开）。史記各册真印只在首叶，书级配 `[2]`。小印不受影响；**模板检出的大印框（`source="template"`，unified）也不受影响**
    （2026-12-01：史記册末人核大印 02:202／09:164／12:126 不在名单，被这条清单整页删掉，bench 量成漏检；模板框自带页内证据，不该再被页清单限制）。"""

    unified: bool = True
    """统一检出（缺省开，2026-11-30 起，CV1；书层写 `unified: false` 可关，关着逐字节同旧版）：不分大印小印，旧路径（密度大印、殿本小印模板）照旧先跑，再用
    `config/seal_templates_big/` 的实线大印模板在页顶一条按页宽比例多尺度搜，补认旧路径认不出的实线大印（史記卷末、汉书卷首
    的「乾隆御覽之寶」），分数 ≥ `BIG_MIN_SCORE` 且笔画覆盖 ≥ `BIG_MIN_COVER` 记一方 `stain`（不带 template，下游据此分大小印），
    取代同页的密度大印与重叠的小印；旧路径已按殿本小印模板认出同一方 crisp 的页不动。关着时所有书逐字节同旧版。
    缺省开不进参数 dump：没写键、写 false 的书指纹与缺省关时相同（不判过期；证据见 `code_equiv` 登记），书层／组层显式写 true 的书照常进指纹。"""
    stain_fit: bool = False
    """**2026-12-22 缺省开复测仍保持关**：史記 83 页 seal-box 金标开后 iou_median 0.80→0.92、过覆盖印 70→30、recall 不变，汉书 15 页过覆盖 6→3；但 SJ 把 19:2／23:2／25:2／29:2 重放到 char_decide（cv 0.11.23、清 overrides），开后印框四边内缩 70–140px，第 1、8 列落到框外、印色沾到的字读乱（23:2「欽定四庫全書」→瞰定擲驪全驕，25:2 第 8 列错 7 字，四页待审合计 4→24）：框更贴人标，坏的是下游对框外列不做去印处理。大印压正文的页框贴得越准、框外被印色沾到的列反而读坏。要开，先让下游对印框外沾色的列去印。大印外框贴真污迹（**缺省关**，2026-12-06 CV0／总管改回；2026-11-30 起曾缺省开，CV1，CV0 定汉书 01:38；要贴污迹的书层写 `stain_fit: true`）：大印本来取版框右上角起、边长＝版框宽的正方形（殿本约定）；
    写本卷首污迹比版框正方形小一圈（汉书 3 页人核框：左缘少约 105px、右缘少约 60–75px、底边少约 100–165px），多出来的边会
    压到印外的正文字格。开着时，框内中等墨点（`ink_dots`）横纵坐标各取 1%–99% 分位作外框；汉书 hs06:2、hs02:2、hs01:38
    三页对人核框 IoU 0.97–0.98（正方形 0.80–0.83）。只改 `source="frame"` 的大印框，模板检出的框不动；点太少（< `FIT_MIN_DOTS`）
    就保留正方形。**殿本约定就是版框正方形（Sheldon 10-22），开着殿本大印页的框会变（本机 8 页 frame 大印框对人核框 IoU 0.89–1.0 → 0.89–0.97，多数略降）**。
    **12-06 改回缺省关的原因**：史記 19/23/25/29 册 p2 开着时大印框缩 70–120px，最左最右列出印章通道、读字乱（写本卷首页大印压满整页，缩框把边列排除在外）；关后与老包大印框逐位相同。各书吃新缺省 false；确有证据要贴污迹的书在书层写 `true` 并在登记表写明理由（12-05 开关审计：不再写旧值保指纹）。缺省开且进参数 dump（12-01 CV0 改口径）：没写键的书从 seal_detect 起判过期；升钉写旧值 false 的书（殿本）指纹与没写键的不同。"""
    big_seal: bool = False
    """**已退役**（原书级开关，并入 `unified`）：旧键 `big_seal: true` 当 `unified: true` 的别名（组配置 wenyuange@4 还钉着），
    与 `unified` 同写且矛盾报错；不进参数 dump。其余四个 `big_seal_*` 键读了不用。"""

    @model_validator(mode="before")
    @classmethod
    def _big_seal_is_unified(cls, data):
        """旧键 `big_seal: true` 是 `unified: true` 的别名（组配置 wenyuange@4 还钉着：只写 `big_seal` 的书不能一个大印都检不出）。
        两者同写且矛盾（一真一假）报错；其余四个 `big_seal_*` 键读了不用。"""
        if isinstance(data, dict) and "big_seal" in data:
            data = dict(data)
            old = bool(data.pop("big_seal"))
            if "unified" in data and bool(data["unified"]) != old:
                raise ValueError(f"seal_detect.big_seal（旧键，等同 unified）与 unified 矛盾：{old} vs {bool(data['unified'])}")
            data["unified"] = bool(data.get("unified", old))
        return data

    @model_serializer(mode="wrap")
    def _drop_default(self, handler, info):
        d = handler(self)
        if isinstance(d, dict):
            if self.stain_pages is None:
                d.pop("stain_pages", None)          # 缺省不进参数哈希，殿本等书产物不过期
            if "unified" not in self.model_fields_set or not self.unified:
                # 缺省开（11-30）：没写键的书、写 false 的书，指纹都与缺省关时相同，不判过期（殿本 7 册 1484 页开关开着也逐页同）；
                # 显式写 true 的书（史記、汉书）进指纹。写 false 的只在算指纹时去键：普通 dump 留着，重建参数时才不会落回缺省开。
                if self.unified or (info.context or {}).get("hash"):
                    d.pop("unified", None)
            d.pop("big_seal", None)      # 旧键 `big_seal` 并入 `unified`（别名，组配置 wenyuange@4 还写着），不进参数 dump
        return d


def ink_dots(gray: np.ndarray) -> np.ndarray:
    """中等墨点（面积在 `DOT_AREA` 内的连通块）的质心 [(x, y)]，左上原点。"""
    import cv2
    ink = (gray < 128).astype(np.uint8)
    _n, _lab, st, cen = cv2.connectedComponentsWithStats(ink, connectivity=8)
    area = st[:, 4]
    dot = (area >= DOT_AREA[0]) & (area <= DOT_AREA[1])
    dot[0] = False
    return cen[dot]


def stain_seals(gray: np.ndarray, *, min_peak: float, dots: np.ndarray | None = None
                ) -> list[tuple[tuple[int, int, int, int], float]]:
    """大印：[(左上原点 bbox [x0, y0, x1, y1], 峰值密度)]。"""
    import cv2
    dots = ink_dots(gray) if dots is None else dots
    H, W = gray.shape[:2]
    grid = np.zeros((H // GRID + 1, W // GRID + 1), np.float32)
    for x, y in dots:
        grid[int(y) // GRID, int(x) // GRID] += 1
    dens = cv2.blur(grid, (3, 3), borderType=cv2.BORDER_CONSTANT)
    hot = (dens >= HOT).astype(np.uint8)
    n, lab, rs, _ = cv2.connectedComponentsWithStats(hot, connectivity=4)
    out = []
    for i in range(1, n):
        peak = float(dens[lab == i].max())
        gx, gy, gw, gh = rs[i, :4]
        if peak < min_peak or not ASPECT[0] <= gw / gh <= ASPECT[1]:
            continue
        out.append(((int(gx * GRID), int(gy * GRID), int(min(W, (gx + gw) * GRID)), int(min(H, (gy + gh) * GRID))),
                    round(peak, 2)))
    return out


@lru_cache(maxsize=1)
def _templates() -> tuple[tuple[str, np.ndarray], ...]:
    """[(文件名, 降采样后的笔画掩码 float32)]；目录缺失就是空元组（认不出小印）。"""
    import cv2

    from ..utils.image_io import imread
    out = []
    if SEAL_TPL_DIR.is_dir():
        for f in sorted(SEAL_TPL_DIR.glob("*.png")):
            im = imread(str(f), cv2.IMREAD_GRAYSCALE)
            if im is None:
                continue
            k = np.ones((STROKE_DILATE, STROKE_DILATE), np.uint8)
            stroke = cv2.dilate((im < 128).astype(np.uint8), k).astype(np.float32)
            small = cv2.resize(stroke, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_AREA)
            out.append((f.name, (small > 0.5).astype(np.float32)))
    return tuple(out)


def crisp_seals(gray: np.ndarray, *, min_cover: float, min_score: float, templates=None, k: float = 1.0
                ) -> list[tuple[tuple[int, int, int, int], float, str]]:
    """小印：各模板整页最好的一处里、过了门槛的最高分那个 [(左上原点 bbox, 分数, 模板名)]；都不过就是空表。
    `k`：页图相对原扫描的放大倍数（`frame_scale`）；页图按 SCALE×k 降采样，印和模板一样大。"""
    import cv2
    templates = _templates() if templates is None else templates
    f = SCALE * k
    ink = cv2.resize((gray < 128).astype(np.float32), None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    ink = (cv2.dilate(ink, np.ones((2, 2), np.uint8)) > 0.2).astype(np.float32)   # 降采样后补一像素，笔画细处不断
    best = None
    for name, stroke in templates:
        h, w = stroke.shape
        if ink.shape[0] < h or ink.shape[1] < w:
            continue
        blank = 1.0 - stroke
        cover = cv2.filter2D(ink, -1, stroke / stroke.sum(), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
        noise = cv2.filter2D(ink, -1, blank / blank.sum(), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
        cover, noise = cover[:ink.shape[0] - h + 1, :ink.shape[1] - w + 1], noise[:ink.shape[0] - h + 1, :ink.shape[1] - w + 1]
        score = cover - noise
        _mn, mx, _ml, (px, py) = cv2.minMaxLoc(score)
        if cover[py, px] >= min_cover and mx >= min_score and (best is None or mx > best[0]):
            best = (float(mx), px, py, w, h, name)
    if best is None:
        return []
    score, px, py, w, h, name = best
    x0, y0 = int(round(px / f)), int(round(py / f))
    return [((x0, y0, x0 + int(round(w / f)), y0 + int(round(h / f))), round(score, 4), name)]


@lru_cache(maxsize=1)
def _big_templates() -> tuple[tuple[str, np.ndarray], ...]:
    """[(文件名, 原分辨率笔画掩码 float32 0/1)]；目录缺失就是空元组。"""
    import cv2

    from ..utils.image_io import imread
    out = []
    if BIG_TPL_DIR.is_dir():
        for f in sorted(BIG_TPL_DIR.glob("*.png")):
            im = imread(str(f), cv2.IMREAD_GRAYSCALE)
            if im is not None:
                stroke = cv2.dilate((im < 128).astype(np.uint8), np.ones((STROKE_DILATE, STROKE_DILATE), np.uint8))
                out.append((f.name, stroke.astype(np.float32)))
    return tuple(out)


BIG_MIN_SCORE = 0.28                 # 实线大印：分数下限（史記 40 方人核框 + 汉书 7 方金标；无印页 ≤0.25）
BIG_MIN_COVER = 0.5                  # 实线大印：笔画覆盖下限
BIG_WIDTH = (0.28, 0.44)             # 印宽占页宽的范围
BIG_TOP = 0.075                      # 印上缘离页顶不超过这个比例 × 页高
BIG_SCALE = 0.2                      # 大印搜索的降采样比
BIG_REL_ASPECT = (0.92, 1.0, 1.08)   # 相对模板宽高比的偏差
BIG_WIDTH_STEPS = 9                  # 印宽范围内的取样点数


def big_seal_hit(gray: np.ndarray, *, min_score: float, min_cover: float, width_frac: tuple[float, float],
                 top_frac: float, templates=None) -> tuple[tuple[int, int, int, int], float, str] | None:
    """实线大印：模板在页顶一条里按页宽比例多尺度搜，分数＝笔画处有墨比例 − 空白处有墨比例（同小印）。
    返回 (左上原点 bbox, 分数, 模板名)；都不过门槛返回 None。"""
    import cv2
    templates = _big_templates() if templates is None else templates
    H, W = gray.shape[:2]
    f = BIG_SCALE
    ink = cv2.resize((gray < 128).astype(np.float32), None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    ink = (cv2.dilate(ink, np.ones((2, 2), np.uint8)) > 0.2).astype(np.float32)
    best = None
    for name, stroke in templates:
        th, tw = stroke.shape
        for wf in np.linspace(width_frac[0], width_frac[1], BIG_WIDTH_STEPS):
            for ra in BIG_REL_ASPECT:
                w = int(round(W * wf * f))
                h = int(round(w * th / tw * ra))
                band = int(top_frac * H * f) + h + 1
                if w < 8 or h < 8:
                    continue
                sub = ink[:band]
                if sub.shape[0] < h or sub.shape[1] < w:
                    continue
                s = (cv2.resize(stroke, (w, h), interpolation=cv2.INTER_AREA) > 0.5).astype(np.float32)
                bl = 1.0 - s
                cover = cv2.filter2D(sub, -1, s / s.sum(), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
                noise = cv2.filter2D(sub, -1, bl / bl.sum(), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
                nh, nw = sub.shape[0] - h + 1, sub.shape[1] - w + 1
                score = (cover - noise)[:nh, :nw]
                _mn, mx, _ml, (px, py) = cv2.minMaxLoc(score)
                if mx >= min_score and cover[py, px] >= min_cover and (best is None or mx > best[0]):
                    best = (float(mx), px, py, w, h, name)
    if best is None:
        return None
    score, px, py, w, h, name = best
    return ((int(round(px / f)), int(round(py / f)), int(round((px + w) / f)), int(round((py + h) / f))),
            round(score, 4), name)


def frame_scale(square) -> float:
    """页图相对殿本原扫描的放大倍数（原尺度版框宽 `FRAME_W_REF` ÷ 本页版框宽）；读不到版框、差不到 `SCALE_TOL`、或超出 [1/`K_MAX`, `K_MAX`]（版框宽读错）为 1。"""
    if square is None or square[2] <= square[0]:
        return 1.0
    k = FRAME_W_REF / (square[2] - square[0])
    if not (1.0 / K_MAX <= k <= K_MAX):      # 版框宽明显不合理（读错），不据此缩放，也不放大页图
        return 1.0
    return k if abs(k - 1) > SCALE_TOL else 1.0


def top_band_density(dots: np.ndarray, square, width: int) -> float:
    """版框上边往下一条（高 `GRID`、宽＝大印正方形 `square`，右上原点）里的墨点密度，每 `GRID`² 的个数。"""
    xr, ty, xl, _ = square
    if xl <= xr or len(dots) == 0:
        return 0.0
    x = width - 1 - dots[:, 0]                  # 左上原点 → 右上原点
    n = int(((x >= xr) & (x < xl) & (dots[:, 1] >= ty) & (dots[:, 1] < ty + GRID)).sum())
    return n * GRID / (xl - xr)


def square_stands_out(dots: np.ndarray, square, width: int, bottom: float) -> bool:
    """版框正方形 `square`（右上原点）里的墨点密度（每 `GRID`² 个数）够高，且比它以下到 `bottom` 的那段高得多。"""
    xr, ty, xl, by = square
    if xl <= xr or by <= ty or bottom - by < GRID or len(dots) == 0:
        return False
    x, y = width - 1 - dots[:, 0], dots[:, 1]
    col = (x >= xr) & (x < xl)
    inside = (col & (y >= ty) & (y < by)).sum() / ((xl - xr) * (by - ty)) * GRID ** 2
    below = (col & (y >= by) & (y < bottom)).sum() / ((xl - xr) * (bottom - by)) * GRID ** 2
    return bool(inside >= SQUARE_MIN and inside >= SQUARE_OVER * below)


FIT_Q = 1.0            # `stain_fit`：墨点坐标取的分位（百分）
FIT_MIN_DOTS = 200     # `stain_fit`：版框正方形里至少这么多墨点才贴，否则保留正方形


def fit_stain(dots: np.ndarray, square: tuple[float, float, float, float], W: int):
    """贴真污迹：版框正方形（右上原点）里的中等墨点，横纵各取 `FIT_Q`%–(100−`FIT_Q`)% 分位当外框（规范空间）。
    点太少、或贴出来比正方形还大时返回 None（保留正方形）。"""
    x0, y0, x1, y1 = square
    xl, xr = W - x1, W - x0                       # 规范空间 → 左上原点
    sel = dots[(dots[:, 0] >= xl) & (dots[:, 0] <= xr) & (dots[:, 1] >= y0) & (dots[:, 1] <= y1)]
    if len(sel) < FIT_MIN_DOTS:
        return None
    lo_x, hi_x = np.percentile(sel[:, 0], [FIT_Q, 100 - FIT_Q])
    lo_y, hi_y = np.percentile(sel[:, 1], [FIT_Q, 100 - FIT_Q])
    return (float(W - hi_x), float(lo_y), float(W - lo_x), float(hi_y))


def stain_square(borders) -> tuple[float, float, float, float] | None:
    """大印外框（右上原点）：版框右上角起、边长＝版框宽的正方形。量在上框处；读不到上框或竖线返回 None。"""
    if borders is None or borders.top is None or len(borders.verticals) < 2:
        return None
    ty = float(borders.top.y_at_right)
    xs = [float(v.x_at_top) + float(v.slope) * ty for v in borders.verticals]
    xr, xl = min(xs), max(xs)
    return (xr, ty, xl, ty + (xl - xr))


@lru_cache(maxsize=8)
def _template_stroke(name: str):
    """模板 `name` 原分辨率的笔画掩码（膨胀 `STROKE_DILATE`，uint8 0/1）；读不到为 None。"""
    import cv2

    from ..utils.image_io import imread
    try:
        im = imread(str(SEAL_TPL_DIR / name), cv2.IMREAD_GRAYSCALE)
    except OSError:
        im = None
    if im is None:
        return None
    return cv2.dilate((im < 128).astype(np.uint8), np.ones((STROKE_DILATE, STROKE_DILATE), np.uint8))


def stroke_mask(seal: Seal, height: int, width: int) -> np.ndarray | None:
    """小印笔画在整页上的覆盖区（左上原点、页图大小的 0/1 掩码）：命中模板的笔画放到外框处。大印或读不到模板为 None。"""
    if seal.kind != "crisp" or not seal.template:
        return None
    st = _template_stroke(seal.template)
    if st is None:
        return None
    x0, y0, x1, y1 = (int(round(v)) for v in bbox_tl_to_tr(seal.bbox, width))
    out = np.zeros((height, width), np.uint8)
    if x1 > x0 and y1 > y0 and abs((x1 - x0) / st.shape[1] - 1) > SCALE_TOL:
        import cv2                  # 缩小了的页图（`frame_scale`）：模板笔画按印框大小缩放
        st = cv2.resize(st, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST)
    h, w = st.shape
    a, b = max(0, y0), min(height, y0 + h)
    c, d = max(0, x0), min(width, x0 + w)
    if a < b and c < d:
        out[a:b, c:d] = st[a - y0:b - y0, c - x0:d - x0]
    return out


def _in_frame(b, frame, W) -> float:
    """左上原点的框 `b` 落在版框（右上原点 (x0, y0, x1, y1)）里的面积比例。"""
    x0, y0, x1, y1 = bbox_tl_to_tr(b, W)
    fx0, fy0, fx1, fy1 = frame
    ov = max(0.0, min(x1, fx1) - max(x0, fx0)) * max(0.0, min(y1, fy1) - max(y0, fy0))
    return ov / max((x1 - x0) * (y1 - y0), 1.0)


def _overlap(a, b) -> float:
    """框 `a` 与 `b`（同空间）相交面积占 `a` 的比例。"""
    ov = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return ov / max((a[2] - a[0]) * (a[3] - a[1]), 1.0)


def _crisp_in(gray: np.ndarray, b, k: float = 1.0) -> tuple[tuple[int, int, int, int], float, str] | None:
    """在密度区 `b`（左上原点）外扩一格的范围里找模板最像的位置（不设门槛）；区太小放不下模板就返回 None。"""
    H, W = gray.shape[:2]
    x0, y0 = max(0, b[0] - GRID), max(0, b[1] - GRID)
    x1, y1 = min(W, b[2] + GRID), min(H, b[3] + GRID)
    hits = crisp_seals(gray[y0:y1, x0:x1], min_cover=0.0, min_score=-1.0, k=k)
    if not hits:
        return None
    (a, c, d, e), score, name = hits[0]
    return (a + x0, c + y0, d + x0, e + y0), score, name


#: 网点斑块印（`halftone`）：版框内中等墨点的 HT_GRID 网格密度（3×3 平滑）。全上古文 002 p88／012 p2：印块峰值 23–59，
#: 同页正文最高 14（块只有 200×200）；印宽 800–1000px，版框宽约 3000–3200
HT_GRID = 100
HT_HOT = 12.0
HT_PEAK = 18.0
HT_MIN_SIDE = 0.12     # 块宽、高下限，× 版框宽
HT_MAX_SIDE = 0.45     # 块宽、高上限，× 版框宽
HT_FILL = 0.6          # 块面积 ÷ 外接矩形
HT_BIG_AREA = 1500     # 「大连通块」面积（版框宽 HT_REF_W 时，随版框宽平方缩放）
HT_REF_W = 3100.0
HT_BIG_FRAC = 0.65     # 块里大连通块的墨占比上限：印 0.15–0.54（002 p2/p28/p88、012 p2），正文块 0.72–0.86（002 的 11 个误报块）
HT_CELL_MIN = 4        # 取外框时，原始网格（未平滑）至少这么多点才算印的格
HT_INSET = 150         # 版框上下边各内缩这么多 px 再数点：粗框线、框边阴影本身就是一串碎点（002 p88 下框把印框拉到框底）；左右不缩，印常贴边


def halftone_seals(gray: np.ndarray, borders) -> list[tuple[tuple[int, int, int, int], float]]:
    """网点斑块印：[(左上原点 bbox, 峰值密度)]。只数版框里的中等墨点；没有版框返回空表。"""
    import cv2
    height, width = gray.shape[:2]
    sq = stain_square(borders)
    if sq is None:
        return []
    _n, _lab, ccs, cen = cv2.connectedComponentsWithStats((gray < 128).astype(np.uint8), connectivity=8)
    carea = ccs[:, 4]
    dot = (carea >= DOT_AREA[0]) & (carea <= DOT_AREA[1])
    dot[0] = False
    dots = cen[dot]
    if len(dots) == 0:
        return []
    xr, ty, xl, _ = sq
    fw = xl - xr
    bottom = getattr(getattr(borders, "bottom", None), "y_at_right", None)
    fy1 = float(bottom) if bottom is not None else float(height)
    fx0, fx1 = width - xl, width - xr                 # 右上原点 → 左上原点
    sel = dots[(dots[:, 0] >= fx0) & (dots[:, 0] <= fx1)
               & (dots[:, 1] >= ty + HT_INSET) & (dots[:, 1] <= fy1 - HT_INSET)]
    if len(sel) == 0:
        return []
    raw = np.zeros((height // HT_GRID + 1, width // HT_GRID + 1), np.float32)
    np.add.at(raw, (sel[:, 1].astype(int) // HT_GRID, sel[:, 0].astype(int) // HT_GRID), 1)
    dens = cv2.blur(raw, (3, 3), borderType=cv2.BORDER_CONSTANT)
    n, lab, st, _ = cv2.connectedComponentsWithStats((dens >= HT_HOT).astype(np.uint8), connectivity=4)
    out = []
    for i in range(1, n):
        gx, gy, gw, gh, area = (int(v) for v in st[i])
        w, h = gw * HT_GRID, gh * HT_GRID
        peak = float(dens[lab == i].max())
        if (peak < HT_PEAK or min(w, h) < HT_MIN_SIDE * fw or max(w, h) > HT_MAX_SIDE * fw
                or area / (gw * gh) < HT_FILL):
            continue
        bx0, by0, bx1, by1 = gx * HT_GRID, gy * HT_GRID, (gx + gw) * HT_GRID, (gy + gh) * HT_GRID
        inb = (cen[:, 0] >= bx0) & (cen[:, 0] < bx1) & (cen[:, 1] >= by0) & (cen[:, 1] < by1)
        inb[0] = False
        big = carea >= HT_BIG_AREA * (fw / HT_REF_W) ** 2
        if carea[inb & big].sum() > HT_BIG_FRAC * max(1, carea[inb].sum()):
            continue                                  # 正文块：墨多半在大笔画连通块里；印是碎点
        core = (lab[gy:gy + gh, gx:gx + gw] == i) | (dens[gy:gy + gh, gx:gx + gw] >= HT_HOT)   # 块内的点，外框取实有点的格
        cells = np.argwhere((raw[gy:gy + gh, gx:gx + gw] >= HT_CELL_MIN) & core)
        if len(cells) == 0:
            continue
        y0, x0 = cells.min(axis=0)
        y1, x1 = cells.max(axis=0)
        out.append((((gx + int(x0)) * HT_GRID, (gy + int(y0)) * HT_GRID,
                     min(width, (gx + int(x1) + 1) * HT_GRID), min(height, (gy + int(y1) + 1) * HT_GRID)), round(peak, 2)))
    return out


def detect_seals(gray: np.ndarray, p: SealDetectParams, borders=None) -> list[Seal]:
    out = _detect_seals(gray, p, borders)
    W = gray.shape[1]
    for b, s in halftone_seals(gray, borders):
        box = bbox_tl_to_tr(b, W)
        if not any(_overlap(box, x.bbox) >= 0.5 or _overlap(x.bbox, box) >= 0.5 for x in out):
            out.append(Seal(kind="crisp", bbox=box, score=s, source="density"))
    return out


def _detect_seals(gray: np.ndarray, p: SealDetectParams, borders=None) -> list[Seal]:
    W = gray.shape[1]
    dots = ink_dots(gray)
    stains = stain_seals(gray, min_peak=MIN_PEAK, dots=dots)
    full = stain_square(borders)
    k = frame_scale(full)
    crisp = crisp_seals(gray, min_cover=MIN_COVER, min_score=MIN_SCORE, k=k)
    square = full if stains else None
    out = []
    if square is None:
        out += [Seal(kind="stain", bbox=bbox_tl_to_tr(b, W), score=s, source="density") for b, s in stains]
    else:
        fw = square[2] - square[0]
        bottom = getattr(getattr(borders, "bottom", None), "y_at_right", None)
        bottom = float(bottom) if bottom is not None else float(gray.shape[0])
        big = [s for b, s in stains if b[2] - b[0] >= BIG_FRAC * fw and b[1] <= BIG_TOP_MAX
               and (BIG_AR_LO <= (b[3] - b[1]) / (b[2] - b[0]) <= BIG_AR_HI
                    or ((b[3] - b[1]) / (b[2] - b[0]) > BIG_AR_HI and square_stands_out(dots, square, W, bottom)))]
        if big and top_band_density(dots, square, W) >= TOP_BAND:   # 一页只有一方大印，位置按版框定、紧贴上边
            fit = fit_stain(dots, square, W) if p.stain_fit else None
            out.append(Seal(kind="stain", bbox=fit or square, score=max(big), source="frame"))
        frame = (square[0], square[1], square[2], bottom)
        if not crisp:
            # 卷末小印印得淡、模板没过门槛（vol35 p173、vol46 p225），碎墨成了一小块密度区：按小印记，
            # 不再按大印套整个版框宽的正方形（那会把大半页正文判成遮挡）
            for b, _s in stains:
                if b[2] - b[0] <= SMALL_FRAC * fw and _in_frame(b, frame, W) >= 0.5:
                    hit = _crisp_in(gray, b, k)
                    if hit is not None and hit[1] >= SMALL_SCORE:
                        crisp = [hit]
                        break
    out += [Seal(kind="crisp", bbox=bbox_tl_to_tr(b, W), score=s, source="template", template=t)
            for b, s, t in crisp]
    if not p.unified:
        return out
    # 统一检出（`unified`，2026-11-30）：旧路径已先跑，这里只补／取代
    hit = big_seal_hit(gray, min_score=BIG_MIN_SCORE, min_cover=BIG_MIN_COVER,
                       width_frac=BIG_WIDTH, top_frac=BIG_TOP)
    if hit is not None:
        b, sc, _name = hit
        # 大印是 stain、不带 template：下游（row_segment 的 stroke_mask、2e 的 seal_region）靠「有没有模板」分大小印
        big = Seal(kind="stain", bbox=bbox_tl_to_tr(b, W), score=sc, source="template")
        if any(x.kind == "crisp" and _overlap(x.bbox, big.bbox) >= 0.5 for x in out):
            # 殿本卷末「乾隆御覽之寶」也是实线大印，多尺度模板同样命中；但旧路径已按殿本小印模板认出同一方印（有 template、
            # 下游据此取笔画掩码），保持不动：殿本 7 册 1484 页开关开着也与旧代码逐字节相同
            return out
        # 殿本小印模板在同一方印上偶尔也过门槛（尺度不对、位置偏），与大印框重叠过半的小印去掉，免得一方印记两次
        # 实线大印认出来了，密度判据在同一页的「大印」多半是纸面底纹（写本）或同一方印的碎点，以模板为准
        out = [x for x in out if x.kind != "stain" and (x.kind != "crisp" or _overlap(x.bbox, big.bbox) < 0.5)] + [big]
    return out


@register_step
class SealDetectStep(Step):
    spec = StepSpec(
        id="seal_detect", title="1c 印章定位", version="1.5", unit="page",   # 1.5：实线大印多尺度模板检出并进缺省流程（旧路径已认出同一方 crisp 的不动）；1.4：大印要紧贴版框上边——上边往下一条的墨点密度 ≥ TOP_BAND，新图源正文页不再误判大印；1.3：版框宽偏离原扫描尺度 15% 以上的页（换图源 siku-qiefen-v2），小印模板按比例匹配、笔画覆盖区按印框大小缩放；1.2：只有够宽的密度区才按大印套版框正方形，窄的按小印取模板位置；小印覆盖门槛 0.6→0.5（vol21–50 卷末印淡）；1.1：大印外框按版框定（正方形）
        consumes=("raw_page", "borders"), produces=("seals",), params=SealDetectParams,
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: SealDetectParams = ctx.params_for(self)  # type: ignore[assignment]
        gray = ctx.raw_page(page)
        H, W = gray.shape[:2]
        if page in p.overrides:
            seals = [Seal(kind=s["kind"], bbox=tuple(s["bbox"]), score=1.0, source="manual")
                     for s in p.overrides[page]]
        else:
            seals = detect_seals(gray, p, ctx.product("borders", page))
            if p.stain_pages is not None and page not in p.stain_pages:
                seals = [x for x in seals if x.kind != "stain" or x.source == "template"]   # 模板检出的大印框自带页内证据，不受页清单限制
        return {"seals": PageSeals(page=page, width=W, height=H, seals=seals)}
