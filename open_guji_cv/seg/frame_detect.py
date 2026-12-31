"""列图上整框探测与按轮廓抹线（cell_shrink `frame_detect`，CV2 2026-12-10，接 KX 康熙字典殿本第 3 册研究）。

殿本康熙字典的「带框」两种：①书名框——夹注里一个小行中的 1–6 字（廣韻、集韻、說文…）外套的细线八角框，跨 2–5 格；
②圈——字头行上的圆圈（「增」、笔画数）。`seg.frame_strip` 逐格看，看不出跨格的框：只见一截会残留、还会把字自己的笔画（三、盤、集的横）当框线剥掉。
这里改在**整列图**上先找整个框，再按真线位置抹线、给框内格打标记，字块只被抹掉框线自己那几个像素。

判据（KX 原型 `tools/frame_proto/octa.py detect3`，12-09 第 3 册 80 框抽查准确率约 95%、框内召回约 92%）：
- 书名框是八角轮廓（上、下、左、右、四个斜角），八段各算墨覆盖率；框宽≈一个小行（0.8–1.2 行距），高 0.7–5.6 行距。
- 框必有一条竖边落在两小行的中缝上，须连贯（≥ `mid_cov`）；界行一侧的边可断。
- 框首、框尾在中缝竖边上要有「缺口」（斜角把直角切掉），字里的横笔下面中缝线是连着的；缺口没有时，中缝竖线、斜角、横线须连成一片。
- 框内格须全是夹注格（排除字头大字、版框边上的空框）。
- 圈：Hough 找圆，圆周墨覆盖 ≥ `ring_cov`，圆内外各一圈要空。

长度全部以「列宽÷190」为单位换算（原型在 190px 列宽、94px 小行距的原图上调的，换分辨率照比例缩）。
抹线：每条边先在 ±6 单位内找真线位置，只抹该线 ±3 内顺边方向的长墨段；斜角在轮廓带里抹；圈按圆环抹。
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

import numpy as np
from pydantic import BaseModel, model_serializer

_REF_COLW = 190.0        # 原型的列宽（px）
_REF_PITCH = 94.0        # 原型的小行距（px）


class FrameDetectParams(BaseModel):
    shuming: bool = True       # 探书名框（八角细线框）
    circle: bool = True        # 探圈
    mid_cov: float = 0.88      # 中缝竖边覆盖率下限
    mid_cov_loose: float = 0.75  # >0：覆盖率在 [loose, mid_cov) 且中缝线上最长空档 ≤ mid_gap_max×行距也放行（亮度图上中缝线常有小缺口）
    mid_gap_max: float = 0.2
    mid_end_cov: float = 0.6   # 中缝边两端各一段（0.3 行距）的覆盖率下限；mid_cov_loose>0 时改用 mid_end_loose
    mid_end_loose: float = 0.3
    loose_other_cov: float = 0.88  # 放宽放行的框，另一侧（界行）竖边覆盖率下限
    end_fallback: bool = True      # 框首、框尾那格抹完轮廓后再跑一遍逐格 frame_strip 兜底（框帽框底常落在字中）；False＝框内格一律只按轮廓抹
    fallback_keep_center: float = 0.12   # 框首框尾格的兜底 frame_strip 只许动字块外圈：中间区域（四边各留这个比例以外）兜底抹掉的墨还回去（兜底会连笔画一起抹）；0＝不还
    cap_stroke_keep: bool = False  # 上下边抹线时，紧贴线的字笔画（线外侧紧挨着一行有墨）所在列不抹（方、其、官、獨 横画被连线抹）
    thin_rel: float = 1.3          # 只抹比本框上下边线自己的粗细（量出来的）粗不过这个倍数的墨；与 thin_max 取大（粗线册不被 thin_max 一刀切光）
    thin_max: float = 4.4      # 只抹局部线粗（距离变换×2 取 5×5 邻域最大）≤ 这个（×列宽/190，px）的墨：框线细（约 3.8），字的笔画粗；框线与笔画粘在一起处整块留下
    vline_erase_cov: float = 0.7   # 竖边整段抹线位的覆盖率门槛（连虚线量）；不到的只抹长直墨段
    side_cov: float = 0.6      # 左右边覆盖率下限
    edge_cov: float = 0.7      # 上下边覆盖率下限
    short_corner: float = 0.45  # 单字短框四角覆盖率下限
    ring_cov: float = 0.72     # 圈周覆盖率下限
    split_inner: bool = False  # 框内部有帽（相邻两框被连成一个）就切开
    fringe_grow: int = 2       # 抹后向外吞抗锯齿灰边的圈数
    recall: bool = False       # 二遍找框：先按本参数找，再用放宽的中缝判据（recall_*）补找，只收与已有框不重叠的（细淡框、虚线框；康熙 04 约 +9%，只增不减）
    recall_mid_cov: float = 0.8
    recall_mid_cov_loose: float = 0.7
    recall_loose_other_cov: float = 0.75
    recall_x_tol: float = 0.0   # >0：二遍把左右边的搜索窗（缺省 ±12，参考列宽 190 下的 px）放宽到这个值（框相对半行偏位，如 p55「制」单字框左边在 +18）
    recall_dash: float = 0.0   # >0（recall 开时有效）：补找遍再放宽——中缝竖边覆盖率 ≥ 它（虚线、点线框）就收，且上下边 ≥0.9、四斜角各 ≥0.8 时不要求中缝与上下边的角连成一片（虚线框的角常断）；0＝关（康熙 04 左傳、詩小雅等一整批虚线框原先整框漏检）
    seam_open: bool = False    # 量每个框两端的竖边是否直通版框线（`Frame.ends`、`frame_open_ends`），据此给 in_frame 记「框口开着」（跨小行续框的片：上片下口开、下片上口开）与跨小行链接 `fid`／`part`；缺省关（关时不进 dump／指纹，产物逐字节同旧）
    open_recall: bool = True   # `seam_open` 开时，按行段首尾位置补找框口开着的片（单格、短框首轮判据过严：要框帽框底）；False＝只量开合、不补找
    open_thr: float = 0.8      # 框端两侧竖边（端点上方 3–9 单位一段）覆盖率都不低于它，且框端贴着版框线，算「框口开着」（实测开口端两侧 1.0，封口端至少一侧 ≤0.57）
    geometry: bool = False     # in_frame 里带框几何（书名框八点 `poly`、圈 `circ`，页面右上原点）：校对页据此抹框线；缺省关（关时不进 dump／指纹，产物逐字节同旧）
    circle_recall: bool = False  # 圈二遍：拉直列图上细淡、圆心偏的圈（Hough 候选首遍覆盖率不够）放宽圆心半径搜索再收；缺省关（关时不进 dump／指纹）
    manual_cols: bool = False  # 人钉列（manual_cells，走 _roster_crops）也过整列找框抹线；缺省关（关时不进 dump／指纹）
    ring_read: bool = False    # 圈格抹圈后，在封闭词表（一…九、十、增，含十＋个位数的叠写）里读圈内的字，记 in_frame["ring"]（seg.ring_read）。缺省关，关时不进 dump
    ring_min_score: float = 0.5   # 圈内读字：最佳模板相关系数下限，不到不记
    ring_allow_tens: bool = False  # 圈内读字：词表加「个位数＋十」的叠写（二十、三十…）
    exact_poly_erase: bool = False  # 整框八角轮廓环带抹线：严格保护框内（dist_in>in_band）全部笔画、仅沿真八角线与窄外晕用无膨胀距离变换抹细框与斜角（不伤字笔画），并关闭框首框尾逐格 frame_strip 兜底；缺省关

    @model_serializer(mode="wrap")
    def _drop_ring_if_off(self, handler):
        """圈内读字缺省关：关时三个键不进 dump／指纹（开了 `frame_detect` 的书参数哈希与加字段之前逐位相同）。"""
        d = handler(self)
        if isinstance(d, dict) and not self.ring_read:
            for k in ("ring_read", "ring_min_score", "ring_allow_tens"):
                d.pop(k, None)
        if isinstance(d, dict) and not self.exact_poly_erase:
            d.pop("exact_poly_erase", None)
        if isinstance(d, dict) and not self.manual_cols:
            d.pop("manual_cols", None)
        if isinstance(d, dict) and not self.geometry:
            d.pop("geometry", None)
        if isinstance(d, dict) and not self.circle_recall:
            d.pop("circle_recall", None)
        if isinstance(d, dict) and not self.recall_x_tol:
            d.pop("recall_x_tol", None)
        if isinstance(d, dict) and not self.seam_open:
            for k in ("seam_open", "open_thr", "open_recall"):
                d.pop(k, None)
        if isinstance(d, dict) and not self.recall:
            for k in ("recall", "recall_mid_cov", "recall_mid_cov_loose", "recall_loose_other_cov", "recall_dash"):
                d.pop(k, None)
        if isinstance(d, dict) and not self.recall_dash:
            d.pop("recall_dash", None)
        return d


@dataclass
class Frame:
    x0: int
    y0: int
    x1: int
    y1: int
    ks: tuple[int, int, int, int]      # 四个斜角边长（左上、右上、右下、左下）
    score: float = 0.0
    half: int = 0                      # 0＝左半行，1＝右半行
    weak: bool = False                 # 二遍（`recall`）放宽判据才找到的：框线细淡，误报率比首遍高，标注层不收
    dash: bool = False                 # `recall_dash` 那一遍（虚线／点线框）才找到的（同时 weak）；多格框才收，下游当「更弱」的框
    open_rec: str = ""                 # 按行段首尾位置补找的开口片（`seam_open`＋`open_recall`）：'top'＝上口开（接着上一行）、'bottom'＝下口开（接着下一行），另一端封口
    ends: tuple[bool, bool, tuple[float, float, float, float]] | None = None   # （上口开, 下口开, 上左／上右／下左／下右竖边覆盖率）：`seam_open` 开时才量，见 `frame_open_ends`
    strong_1c: bool = False            # `exact_poly_erase` 下八边齐全的强单格八角框（如 註／漢），不因 `dash=True` 被下游 `len(members)<2` 误丢

    def outline(self) -> np.ndarray:
        a, b, c, d = self.ks
        return np.array([(self.x0 + a, self.y0), (self.x1 - b, self.y0), (self.x1, self.y0 + b), (self.x1, self.y1 - c),
                         (self.x1 - c, self.y1), (self.x0 + d, self.y1), (self.x0, self.y1 - d), (self.x0, self.y0 + a)])

    def contains(self, cx: float, cy: float) -> bool:
        return self.x0 <= cx <= self.x1 and self.y0 <= cy <= self.y1


@dataclass
class Circle:
    cx: int
    cy: int
    r: int
    cov: float = 0.0
    rec: bool = False          # circle_recall 二遍才找到的：下游只收框住恰一个大字格的（夹注小字上的是噪点）

    def contains(self, cx: float, cy: float) -> bool:
        return (cx - self.cx) ** 2 + (cy - self.cy) ** 2 <= self.r ** 2


@dataclass
class Detection:
    frames: list[Frame] = field(default_factory=list)
    circles: list[Circle] = field(default_factory=list)
    kill: np.ndarray | None = None     # 列图大小的 bool：要抹白的框线像素（所有框、圈的并集）
    frame_kills: list[np.ndarray] = field(default_factory=list)    # 与 frames 一一对应：各框自己的掩膜
    circle_kills: list[np.ndarray] = field(default_factory=list)   # 与 circles 一一对应


def _gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 3:
        img = img.min(axis=2)
    return img if img.dtype == np.uint8 else img.astype(np.uint8)


def _binar(g: np.ndarray, k: float, c: int = 12) -> np.ndarray:
    import cv2
    blk = max(5, int(round(41 * k)) | 1)
    return cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, blk, c)


class _Scorer:
    def __init__(self, b: np.ndarray, k: float):
        import cv2
        v = max(1, int(round(5 * k)) | 1)
        self.dc = cv2.dilate(b, np.ones((v, 1), np.uint8)) > 0     # 横线：竖向放宽
        self.ds = cv2.dilate(b, np.ones((1, v), np.uint8)) > 0     # 竖线：横向放宽
        self.dd = cv2.dilate(b, np.ones((3, 3), np.uint8)) > 0
        self.R = np.pad(np.cumsum(self.dc, 1), ((0, 0), (1, 0)))
        self.C = np.pad(np.cumsum(self.ds, 0), ((1, 0), (0, 0)))
        self.H, self.W = b.shape

    def hcov(self, y, xa, xb):
        if xb < xa or not (0 <= y < self.H):
            return 0.0
        xa = max(0, xa)
        xb = min(self.W - 1, xb)
        if xb < xa:
            return 0.0
        return float((self.R[y, xb + 1] - self.R[y, xa]) / (xb - xa + 1))

    def vcov(self, x, ya, yb):
        if not (0 <= x < self.W):
            return 0.0
        ya = max(0, ya)
        yb = min(self.H - 1, yb)
        if yb < ya:
            return 0.0
        return float((self.C[yb + 1, x] - self.C[ya, x]) / (yb - ya + 1))


def _side_line_x(vc: np.ndarray, x: int, ya: int, yb: int, k: float) -> int:
    """竖边的真线位：在 `x` 左右 9 单位内找覆盖率（`vc`＝竖向闭运算后的墨）最高的一列。"""
    W = vc.shape[1]
    best, bx = -1.0, x
    if yb <= ya:
        return x
    for xx in range(max(0, x - int(round(9 * k))), min(W, x + int(round(9 * k)) + 1)):
        c = float(vc[max(0, ya):yb, xx].mean())
        if c > best:
            best, bx = c, xx
    return bx


def _band_cov(vc: np.ndarray, x: int, ya: int, yb: int, k: float) -> float:
    """竖线位 `x`（±2 单位）在 [ya, yb] 一段里的墨覆盖率最大值。"""
    H, W = vc.shape
    ya, yb = max(0, ya), min(H - 1, yb)
    if yb < ya:
        return 0.0
    return max(float(vc[ya:yb + 1, xx].mean()) for xx in range(max(0, x - int(round(2 * k))), min(W, x + int(round(2 * k)) + 1)))


def frame_open_ends(b: np.ndarray, f: "Frame", k: float, cb: int, y_lo: int, thr: float) -> tuple[bool, bool, tuple[float, float, float, float]]:
    """框首／框尾是否「框口开着」（跨小行续框：框线直通版框线、没有框帽框底）。

    封口的框端有斜角（框角切掉的一小段），竖边在离端点 ~15 单位处就拐进斜边，端点上方 3–9 单位的一段竖边至少一侧已不在原位；口开着的端竖边两侧都直通到版框线。
    故：框端离版框线（顶：框顶 y0 距列顶 45 单位内；底：框底 y1 距列底 `cb` 45 单位内）近，且两侧竖边在端点上方 3–9 单位（底端点＝版框内线那条薄横线，顶端点＝框顶 y0）
    的覆盖率都 ≥ `thr` 才算开口。不贴版框线的框端不判（返回 False）。返回（上口开, 下口开, 四个覆盖率：上左、上右、下左、下右）。"""
    import cv2
    H = b.shape[0]
    s = lambda v: max(1, int(round(v * k)))    # noqa: E731
    vc = cv2.morphologyEx(b, cv2.MORPH_CLOSE, np.ones((max(3, s(9)), 1), np.uint8)) > 0
    ya, yb = f.y0 + s(25), f.y1 - s(25)
    if yb <= ya:
        ya, yb = f.y0 + s(10), f.y1 - s(10)
    xl, xr = _side_line_x(vc, f.x0, ya, yb, k), _side_line_x(vc, f.x1, ya, yb, k)
    tl = _band_cov(vc, xl, f.y0 + s(3), f.y0 + s(10), k)
    tr = _band_cov(vc, xr, f.y0 + s(3), f.y0 + s(10), k)
    top_open = f.y0 <= y_lo + s(45) and min(tl, tr) >= thr
    bl = br = 0.0
    bot_open = False
    if f.y1 >= cb - s(45):
        # 版框内线（薄横线）：列底上方 6–26 单位内横向墨最多的一行；封口框的底边也压在它上面
        w0, w1 = f.x0 + s(10), f.x1 - s(10)
        cands = [(float((b[r, w0:w1] > 0).mean()), r) for r in range(max(0, cb - s(26)), min(H - 1, cb - s(6)))] if w1 > w0 else []
        yref = max(cands)[1] if cands else f.y1
        bl = _band_cov(vc, xl, yref - s(9), yref - s(3), k)
        br = _band_cov(vc, xr, yref - s(9), yref - s(3), k)
        bot_open = min(bl, br) >= thr
    return top_open, bot_open, (round(tl, 2), round(tr, 2), round(bl, 2), round(br, 2))


def _thin_row(b: np.ndarray, x0: int, x1: int, cb: int, k: float) -> int | None:
    """版框内线（薄横线）所在行：列底 `cb` 上方 6–26 单位内、框宽范围里横向墨最多的一行。"""
    H = b.shape[0]
    s = lambda v: max(1, int(round(v * k)))    # noqa: E731
    w0, w1 = x0 + s(10), x1 - s(10)
    if w1 <= w0:
        return None
    cands = [(float((b[r, w0:w1] > 0).mean()), r) for r in range(max(0, cb - s(26)), min(H - 1, cb - s(6)))]
    return max(cands)[1] if cands else None


def detect_open_pieces(b: np.ndarray, x_lo: int, x_hi: int, cb: int, k: float, p: FrameDetectParams,
                       segs: dict, existing: list[Frame]) -> list[Frame]:
    """按行段首尾位置补找「框口开着」的片（跨小行续框时每行里只见半个框：上一行的下口开、下一行的上口开）。
    首轮 `detect_shuming` 要求框首有帽、框尾有底（贴列顶列底的才豁免），单格或几格的开口片（廣｜韻 的「韻」、詩小｜雅 的「雅」）会漏。
    `segs`＝{半行号 0 左／1 右: [{y0: 行段首格顶, y1: 行段尾格底, cuts: [格间界 y…（升序）]}]}。
    开口在首：从行段首起，往下找最近一个封口（有底边＋两个斜角），两侧竖边一路连贯，首端两侧竖边直通上方（`frame_open_ends` 同法）；
    开口在尾：从行段尾起往上找最近一个封口（有帽＋斜角），尾端两侧竖边直通下方。已有框盖住的位置不补。"""
    import cv2
    S = _Scorer(b, k)
    H, W = b.shape
    pitch = _REF_PITCH * k
    sc = lambda v: max(1, int(round(v * k)))    # noqa: E731
    ins, step = sc(20), sc(2)
    ks_range = list(range(sc(8), sc(22), step))
    vc = cv2.morphologyEx(b, cv2.MORPH_CLOSE, np.ones((max(3, sc(9)), 1), np.uint8)) > 0
    mid = (x_lo + x_hi) / 2.0
    cache: dict = {}

    def corner(x, sx, dy):
        key = (x, sx, dy)
        if key not in cache:
            cache[key] = _dbest(S.dd, x, sx, dy, ks_range)
        return cache[key]

    def covered(half, ya, yb):
        for f in existing:
            if f.half == half and min(f.y1, yb) - max(f.y0, ya) > 0.3 * min(f.y1 - f.y0, yb - ya):
                if p.exact_poly_erase and (yb - ya) >= 1.5 * (f.y1 - f.y0) and ya <= f.y0 + sc(12) and yb >= f.y1 - sc(12):
                    continue
                return True
        return False

    out: list[Frame] = []
    for half, segments in segs.items():
        A, B = (x_lo, mid) if half == 0 else (mid, x_hi)
        for sg in segments:
            ys, ye, cuts = int(sg["y0"]), int(sg["y1"]), [int(c) for c in sg["cuts"]]
            for mode in ("top", "bottom"):
                cands = ([c for c in cuts if c - ys <= 6 * pitch] + [ye]) if mode == "top" else ([c for c in reversed(cuts) if ye - c <= 6 * pitch] + [ys])
                hit = None
                for yc in cands:
                    ya, yb = (ys, yc) if mode == "top" else (yc, ye)
                    if yb - ya < 0.6 * pitch:
                        continue
                    _dbg = (lambda *a: _DBG_OPEN.append((half, mode, yc) + a)) if _DBG_OPEN is not None else (lambda *a: None)
                    rows = range(max(0, yc - sc(8)), min(H, yc + sc(8) + 1))
                    x0 = _side_line_x(vc, int(A), ya + sc(25), yb - sc(25), k) if yb - ya > 2 * sc(25) else _side_line_x(vc, int(A), ya + sc(8), yb - sc(8), k)
                    x1 = _side_line_x(vc, int(B), ya + sc(25), yb - sc(25), k) if yb - ya > 2 * sc(25) else _side_line_x(vc, int(B), ya + sc(8), yb - sc(8), k)
                    if not (0.8 * pitch <= x1 - x0 <= 1.2 * pitch):
                        _dbg("width", x0, x1)
                        continue
                    if mode == "top":
                        edge, (c1, k1), (c2, k2) = None, corner(x0, 1, -1), corner(x1, -1, -1)       # 封口＝底：左下、右下斜角
                    else:
                        edge, (c1, k1), (c2, k2) = None, corner(x0, 1, 1), corner(x1, -1, 1)          # 封口＝帽：左上、右上斜角
                    best = None
                    for r in rows:
                        e = S.hcov(r, x0 + ins, x1 - ins)
                        if e >= p.edge_cov and min(c1[r], c2[r]) >= p.short_corner and c1[r] + c2[r] >= 1.0:
                            sc_ = float(e + c1[r] + c2[r])
                            if best is None or sc_ > best[0]:
                                best = (sc_, r)
                    if best is None:
                        _dbg("closure", x0, x1, [(r, round(float(S.hcov(r, x0 + ins, x1 - ins)), 2), round(float(c1[r]), 2), round(float(c2[r]), 2)) for r in rows][::4])
                        continue
                    r = best[1]
                    top_y, bot_y = (ys, r) if mode == "top" else (r, ye)
                    lef = S.vcov(x0, top_y + ins, bot_y - ins) if bot_y - top_y > 2 * ins else S.vcov(x0, top_y, bot_y)
                    rig = S.vcov(x1, top_y + ins, bot_y - ins) if bot_y - top_y > 2 * ins else S.vcov(x1, top_y, bot_y)
                    if min(lef, rig) < p.side_cov:
                        _dbg("sides", round(lef, 2), round(rig, 2), r)
                        continue
                    # 开口端：竖边直通（首端：框首上方 3–10 单位；尾端：版框内线或行段尾上方 3–9 单位）
                    hh = float(sg.get("h", pitch))
                    if mode == "top":      # 首格顶下 0.05–0.35 格高一段：两侧竖边都在
                        c0 = float(sg.get("c0", ys))
                        oc = min(_band_cov(vc, x0, int(c0 + 0.05 * hh), int(c0 + 0.35 * hh), k), _band_cov(vc, x1, int(c0 + 0.05 * hh), int(c0 + 0.35 * hh), k))
                    else:                  # 尾格底上 0.05–0.35 格高一段；贴列底的看版框内线上方
                        c1 = float(sg.get("c1", ye))
                        yref = _thin_row(b, x0, x1, cb, k) if ye >= cb - sc(60) else None
                        yb0, yb1 = (yref - sc(9), yref - sc(3)) if yref is not None else (int(c1 - 0.35 * hh), int(c1 - 0.05 * hh))
                        oc = min(_band_cov(vc, x0, yb0, yb1, k), _band_cov(vc, x1, yb0, yb1, k))
                    if oc < p.open_thr:
                        _dbg("open", round(oc, 2), r)
                        continue
                    hit = (x0, top_y, x1, bot_y, (0, 0, int(k1[r]), int(k2[r])) if mode == "top" else (int(k1[r]), int(k2[r]), 0, 0), round(float(best[0] + lef + rig), 2))
                    break
                if hit is None:
                    continue
                x0, ty, x1, by, kk, tot = hit
                if covered(half, ty, by) or any(f.half == half and min(f.y1, by) - max(f.y0, ty) > 0.3 * min(f.y1 - f.y0, by - ty) for f in out):
                    continue
                out.append(Frame(x0=x0, y0=ty, x1=x1, y1=by, ks=kk, score=tot, half=half, open_rec=mode))
    return out


def _dcol(dd: np.ndarray, x: int, c: int, dx: int, dy: int) -> np.ndarray:
    """对所有 y：从 (x, y) 起按 (dx,dy) 走的墨覆盖率（只量斜角中段）。"""
    H, W = dd.shape
    acc = np.zeros(H, np.float32)
    ts = range(c // 4, c - c // 4 + 1)
    n = 0
    for t in ts:
        xx = x + dx * t
        n += 1
        if not (0 <= xx < W):
            continue
        col = dd[:, xx].astype(np.float32)
        sh = dy * t
        if sh >= 0:
            acc[:H - sh] += col[sh:]
        else:
            acc[-sh:] += col[:H + sh]
    return acc / max(1, n)


def _dbest(dd, x, sx, dy, ks):
    best = None
    bk = None
    for k in ks:
        v = _dcol(dd, x + sx * k, k, -sx, dy)
        if best is None:
            best = v.copy()
            bk = np.full(v.shape, k, np.int16)
        else:
            m = v > best
            best[m] = v[m]
            bk[m] = k
    return best, bk


_DBG_FOUND: list | None = None     # 调试：收集所有通过判据的候选（只给离线分析用）
_DBG_OPEN: list | None = None     # 调试：补找开口片每个候选的取舍原因（只给离线分析用）
_DBG: tuple | None = None     # 调试：(y0下,y0上,y1下,y1上,x0下,x0上) 区间内的候选打印各判据（只给离线分析用）


def _max_run(a: np.ndarray) -> int:
    """布尔数组里最长一段连续 True 的长度。"""
    if not a.any():
        return 0
    d = np.diff(np.concatenate(([0], a.astype(np.int8), [0])))
    return int((np.where(d == -1)[0] - np.where(d == 1)[0]).max())


def _y0_has_candidate(ys0, pitch, ins, H, Cl, Cr, top, bl, br, hi_, p, cb, sc):
    """哪些上沿 y0 可能有候选下沿（宽松判据，只用来跳过一定没有候选的 y0，不改任何 y0 的处理顺序和结果）。
    原来对每个 y0 都在 Python 里算一遍整窗口的数组（康熙 04 的 detect_shuming 占预热 76–88%，每页 40–80 秒）；
    base 里与 y0 无关的三项（下边覆盖、下角）只和 y1 有关、很稀疏，先挑出这些 y1，再只对「窗口里有这样 y1 的 y0」配对算左右边覆盖。
    mid 取 mid_cov 与 mid_cov_loose 的较小者（loose 的中缝空档检查留给原循环）；mb（列底 ±）分支单独按小窗口算。"""
    lo = (ys0 + 0.7 * pitch).astype(np.int64)
    hi = np.minimum(H - 1 - ins, (ys0 + 5.6 * pitch).astype(np.int64))
    keep = np.zeros(len(ys0), dtype=bool)
    ok = hi > lo
    if not ok.any():
        return keep
    thr = min(p.mid_cov, p.mid_cov_loose) if p.mid_cov_loose > 0 else p.mid_cov

    def cand(rows, y1s):
        """rows＝ys0 下标，y1s＝对应的下沿；返回满足（宽松的）左右边＋中缝覆盖的布尔数组"""
        n = (y1s - ys0[rows] - 2 * ins + 1)
        lef = (Cl[y1s - ins + 1] - Cl[ys0[rows] + ins]) / n
        rig = (Cr[y1s - ins + 1] - Cr[ys0[rows] + ins]) / n
        return lef, rig, (rig if hi_ == 0 else lef)

    # ① base 分支：先找满足与 y0 无关的三项的下沿 y1
    G = (top >= p.edge_cov) & (np.minimum(bl, br) >= 0.2) & ((bl + br) >= 1.0)
    gi = np.flatnonzero(G)
    if len(gi):
        i0 = np.searchsorted(gi, lo, side="left")
        i1 = np.searchsorted(gi, hi, side="left")
        cnt = np.where(ok, np.maximum(i1 - i0, 0), 0)
        tot = int(cnt.sum())
        if tot:
            rows = np.repeat(np.arange(len(ys0)), cnt)
            offs = np.arange(tot) - np.repeat(np.cumsum(cnt) - cnt, cnt)
            y1s = gi[np.repeat(i0, cnt) + offs]
            lef, rig, ms = cand(rows, y1s)
            hit = (lef >= p.side_cov) & (rig >= p.side_cov) & (ms >= thr)
            keep[rows[hit]] = True
    # ② mb 分支：列底附近的窗口（ys 在 [cb-25, cb+6]，不要求 base）
    wa, wb = cb - sc(25), cb + sc(6)
    if wb >= wa:
        for_rows = np.flatnonzero(ok & ~keep)
        if len(for_rows):
            offs = np.arange(wa, wb + 1, dtype=np.int64)
            rr = np.repeat(for_rows, len(offs))
            yy = np.tile(offs, len(for_rows))
            good = (yy >= lo[rr]) & (yy < hi[rr])
            rr, yy = rr[good], yy[good]
            if len(rr):
                lef, rig, ms = cand(rr, yy)
                hit = (lef >= p.side_cov) & (rig >= p.side_cov) & (ms >= p.mid_cov)
                keep[rr[hit]] = True
    return keep


def detect_shuming(b: np.ndarray, x_lo: int, x_hi: int, y_lo: int, y_hi: int, cb: int, k: float,
                   p: FrameDetectParams, x_tol: float = 12) -> list[Frame]:
    """列图二值图 `b`（墨＝255）上找书名框。`x_lo/x_hi`＝列格左右缘，`y_lo/y_hi`＝框帽可出现的 y 范围，`cb`＝列底。"""
    import cv2
    S = _Scorer(b, k)
    H, W = b.shape
    pitch = _REF_PITCH * k
    sc = lambda v: max(1, int(round(v * k)))    # noqa: E731
    tol, ins, step = sc(x_tol), sc(20), sc(2)
    ks_range = list(range(sc(8), sc(22), step))
    q = max(sc(8), int(0.3 * pitch))
    mid = (x_lo + x_hi) / 2.0
    found: list[tuple] = []
    cache: dict = {}

    def corner(x, sx, dy):
        key = (x, sx, dy)
        if key not in cache:
            cache[key] = _dbest(S.dd, x, sx, dy, ks_range)
        return cache[key]

    def gap2(ya_, yb_, xl):
        r = (b[max(0, ya_):yb_, max(0, xl - 1):xl + 2] > 0).any(1)
        e = ~r
        return bool((e[:-1] & e[1:]).any()) if len(e) > 1 else False

    mcache: dict = {}

    def mcorner(yc, down, xl, hi_):
        key = (yc, down, xl, hi_)
        v = mcache.get(key)
        if v is None:
            mcache[key] = v = _mcorner(yc, down, xl, hi_)
        return v

    def _mcorner(yc, down, xl, hi_):
        inward = -1 if hi_ == 0 else 1
        xa, xb = sorted((xl - inward * sc(4), xl + inward * sc(30)))
        ya_, yb_ = (yc - sc(28), yc + sc(5)) if down else (yc - sc(5), yc + sc(28))
        ya_ = max(0, ya_)
        xa = max(0, xa)
        w = cv2.dilate(b[ya_:yb_, xa:xb + 1], np.ones((3, 3), np.uint8))
        if w.size == 0:
            return False
        _, lab = cv2.connectedComponents((w > 0).astype(np.uint8), connectivity=8)
        vy = (yc - sc(22) - ya_) if down else (yc + sc(22) - ya_)
        vx = xl - xa
        vs = set(lab[max(0, vy - 3):vy + 4, max(0, vx - 2):vx + 3].ravel()) - {0}
        hy = yc - ya_
        hx = (xl + inward * sc(26)) - xa
        hs = set(lab[max(0, hy - 4):hy + 5, max(0, min(hx, w.shape[1] - 1) - 2):hx + 3].ravel()) - {0}
        return bool(vs & hs)

    def notch(yc, xl):
        return float((b[max(0, yc - 2):yc + 3, max(0, xl - 1):xl + 2] > 0).any(1).mean())

    for hi_, (A, B) in enumerate(((x_lo, mid), (mid, x_hi))):
        for x0 in range(int(A) - tol, int(A) + tol + 1, step):
            if x0 < 0:
                continue
            tl, tlk = corner(x0, 1, 1)
            bl, blk = corner(x0, 1, -1)
            for x1 in range(int(B) - tol, int(B) + tol + 1, step):
                if not (0.8 * pitch <= x1 - x0 <= 1.2 * pitch) or x1 >= W:
                    continue
                tr, trk = corner(x1, -1, 1)
                br, brk = corner(x1, -1, -1)
                top = (S.R[:, x1 - ins + 1] - S.R[:, x0 + ins]) / max(1, (x1 - x0 - 2 * ins + 1))
                ys0 = np.where((top >= p.edge_cov) & (np.minimum(tl, tr) >= 0.4) & (tl + tr >= 1.2))[0]
                ys0 = ys0[(ys0 >= y_lo) & (ys0 <= y_hi)]
                Cl = S.C[:, x0]
                Cr = S.C[:, x1]
                if len(ys0):
                    ys0 = ys0[_y0_has_candidate(ys0, pitch, ins, H, Cl, Cr, top, bl, br, hi_, p, cb, sc)]
                for y0 in ys0:
                    lo, hi = int(y0 + 0.7 * pitch), min(H - 1 - ins, int(y0 + 5.6 * pitch))
                    if hi <= lo:
                        continue
                    ys = np.arange(lo, hi)
                    n = (ys - y0 - 2 * ins + 1)
                    lef = (Cl[ys - ins + 1] - Cl[y0 + ins]) / n
                    rig = (Cr[ys - ins + 1] - Cr[y0 + ins]) / n
                    bot = top[ys]
                    ms = rig if hi_ == 0 else lef
                    base = ((bot >= p.edge_cov) & (lef >= p.side_cov) & (rig >= p.side_cov)
                            & (np.minimum(bl[ys], br[ys]) >= 0.2) & (bl[ys] + br[ys] >= 1.0))
                    m = np.where(base & (ms >= p.mid_cov))[0]
                    if p.mid_cov_loose > 0:
                        ml = np.where(base & (ms >= p.mid_cov_loose) & (ms < p.mid_cov))[0]
                        if len(ml):
                            seam = S.ds[:, x1 if hi_ == 0 else x0]
                            gmax = int(p.mid_gap_max * pitch)
                            ok = [i for i in ml if _max_run(~seam[y0 + ins:int(ys[i]) - ins + 1]) <= gmax]
                            m = np.union1d(m, np.array(ok, dtype=m.dtype)) if ok else m
                    mb = np.where((ys >= cb - sc(25)) & (ys <= cb + sc(6)) & (lef >= p.side_cov) & (rig >= p.side_cov)
                                  & (ms >= p.mid_cov))[0]
                    if len(mb):
                        m = np.union1d(m, mb[:1])
                    for i in m:
                        y1 = int(ys[i])
                        sl = min(S.vcov(x0, y0 + ins, y0 + ins + q), S.vcov(x0, y1 - ins - q, y1 - ins))
                        sr = min(S.vcov(x1, y0 + ins, y0 + ins + q), S.vcov(x1, y1 - ins - q, y1 - ins))
                        gi = max(S.hcov(y0 + sc(9), x0 + ins, x1 - ins) if y0 > y_lo + sc(25) else 0,
                                 0.77 * S.hcov(y1 - sc(9), x0 + ins, x1 - ins) if y1 < cb - sc(25) else 0)
                        xm = x1 if hi_ == 0 else x0
                        xs_ = range(max(0, xm - sc(4)), min(W, xm + sc(4) + 1))
                        if not len(xs_):
                            continue
                        # 一次切片求各列和（原为逐列 int(b[..., x].sum())）；argmax 取首个最大，同原
                        prof = b[y0 + ins:y1 - ins, xs_.start:xs_.stop].sum(axis=0)
                        xl = xs_.start + int(np.argmax(prof))

                        # 以下判据都是纯函数（不改任何状态），所以按「便宜的先、贵的后」重排，结果与原顺序逐项相同：
                        # 原来每个候选都先算 mcorner（连通域），而绝大多数候选在便宜的判据上就被拦下。
                        def nxt_ok():
                            return any(top[yy] >= 0.8 and min(tl[yy], tr[yy]) >= 0.4 for yy in range(y1 + sc(8), min(H, y1 + sc(31))))
                        strongb = (bot[i] >= 0.85 and min(bl[y1], br[y1]) >= 0.5 and nxt_ok()) or (bot[i] >= 0.9 and min(bl[y1], br[y1]) >= 0.7)
                        strongt = top[y0] >= 0.85 and min(tl[y0], tr[y0]) >= 0.5
                        endok = notch(y1, xl) <= 0.4 or gap2(y1 - sc(3), y1 + sc(11), xl) or strongb or y1 >= cb - sc(25)
                        begok = notch(y0, xl) <= 0.4 or gap2(y0 - sc(10), y0 + sc(4), xl) or strongt or y0 <= y_lo + sc(25)
                        sm, so = (sr, sl) if hi_ == 0 else (sl, sr)
                        short = y1 - y0 < 1.3 * pitch
                        force = False
                        strong_1c = False
                        if p.recall_dash > 0:         # 虚线放宽：中缝覆盖率落在放宽区间的只收多格框（单格短框证据太少，字笔画易拼出假框）
                            if ms[i] < p.recall_mid_cov_loose and short:
                                continue
                            if top[y0] >= 0.9 and bot[i] >= 0.9 and min(tl[y0], tr[y0], bl[y1], br[y1]) >= 0.8 and y1 - y0 >= 1.3 * pitch:
                                force = True          # 上下边与四角都强，中缝角断开不拦
                            elif p.exact_poly_erase and top[y0] >= 0.85 and bot[i] >= 0.85 and min(tl[y0], tr[y0], bl[y1], br[y1]) >= 0.70 and ms[i] >= 0.85 and so >= 0.40:
                                force = True          # exact_poly_erase 下八边齐全的单格强八角框（如 註/漢），底角 1px 断开不拦（二轮实证 7/7 真框）
                                strong_1c = True
                        if _DBG and _DBG[0] <= y0 <= _DBG[1] and _DBG[2] <= y1 <= _DBG[3] and _DBG[4] <= x0 <= _DBG[5]:
                            _eb = force or y1 >= cb - sc(25) or mcorner(y1, True, xl, hi_)
                            _et = force or y0 <= y_lo + sc(25) or mcorner(y0, False, xl, hi_)
                            print('dbg', x0, x1, y0, y1, 'eb', _eb, 'et', _et, 'endok', endok, 'begok', begok, 'sm', round(sm, 2), 'so', round(so, 2), 'gi', round(gi, 2))
                        if not (endok and begok and sm >= (p.mid_end_loose if p.mid_cov_loose > 0 else p.mid_end_cov) and so >= 0.3 and gi <= 0.5):
                            continue
                        if short and min(tl[y0], tr[y0], bl[y1], br[y1]) < p.short_corner:
                            continue
                        ge = gap2(y1 - sc(3), y1 + sc(11), xl)
                        gb = gap2(y0 - sc(10), y0 + sc(4), xl)
                        loose = bool(ms[i] < p.mid_cov)       # 靠 mid_cov_loose 放行的：另一侧竖边要强、两端要有帽（连角），防字笔画拼出假框
                        if loose and so < p.loose_other_cov:
                            continue
                        # 到这里只剩 eb／et 相关的判据；mcorner 贵，按需算并缓存（同一个 y0 的上帽对所有 y1 候选都一样）
                        eb = force or y1 >= cb - sc(25) or mcorner(y1, True, xl, hi_)
                        if short and not eb:
                            continue
                        et = force or y0 <= y_lo + sc(25) or mcorner(y0, False, xl, hi_)
                        if short and not et:
                            continue
                        if not ((eb or ge) and (et or gb)):
                            continue
                        if loose and not (eb and et):
                            continue
                        tot = float(top[y0] + bot[i] + lef[i] + rig[i] + (tl[y0] + tr[y0] + bl[y1] + br[y1]) / 4)
                        kk = (int(tlk[y0]), int(trk[y0]), int(brk[y1]), int(blk[y1]))
                        tent = False
                        if not eb and y1 < cb - sc(45) and S.vcov(xl, y1 + sc(8), y1 + sc(40)) >= 0.6:
                            if not any(top[yy] >= 0.75 and mcorner(yy, False, xl, hi_) for yy in range(y1 + sc(6), min(H - sc(30), y1 + sc(36)), 2)):
                                tent = True
                        found.append((tot, x0, int(y0), x1, y1, kk, not tent, hi_, strong_1c))
                        if _DBG_FOUND is not None:
                            _DBG_FOUND.append((round(tot, 2), x0, int(y0), x1, y1, hi_, not tent))
                        if not tent:
                            break

    ov_m = sc(10)

    def ov(f, kk):
        return not (f[3] < kk[1] + ov_m or f[1] > kk[3] - ov_m or f[4] < kk[2] + ov_m or f[2] > kk[4] - ov_m)

    found.sort(key=lambda t: -t[0])
    keep: list[tuple] = []
    for f in found:
        if f[6] and not any(ov(f, kk) for kk in keep):
            keep.append(f)
    for f in found:      # 暂定的：另一半此处正有框（共用中缝线）才收
        if f[6] or any(ov(f, kk) for kk in keep):
            continue
        xm = f[3] if f[7] == 0 else f[1]
        if any(kk[6] and kk[7] != f[7] and abs((kk[1] if kk[7] == 1 else kk[3]) - xm) <= sc(12) and kk[2] < f[4] + sc(20) < kk[4] for kk in keep):
            keep.append(f)
    drop = set()          # 镜像误报：另一半的框借了同一条中缝线和界行、上下沿又相近 → 留分高的
    for i, f in enumerate(keep):
        for j, kk in enumerate(keep):
            if i == j or f[7] == kk[7]:
                continue
            xmf = f[3] if f[7] == 0 else f[1]
            xmk = kk[3] if kk[7] == 0 else kk[1]
            if abs(xmf - xmk) > sc(12):
                continue
            ovl = min(f[4], kk[4]) - max(f[2], kk[2])
            if ovl >= 0.6 * min(f[4] - f[2], kk[4] - kk[2]) and abs(f[2] - kk[2]) < sc(60) and abs(f[4] - kk[4]) < sc(60) and kk[0] - f[0] >= 0.3:
                drop.add(i)
    frames = [Frame(x0=kk[1], y0=kk[2], x1=kk[3], y1=kk[4], ks=kk[5], score=round(kk[0], 2), half=kk[7], strong_1c=bool(kk[8]))
              for i, kk in enumerate(keep) if i not in drop]
    if p.split_inner:
        frames = [g for fr in frames for g in _split_inner(fr, S, corner, pitch, ins, p)]
    if p.seam_open:
        frames = [dataclasses.replace(f, ends=frame_open_ends(b, f, k, cb, y_lo, p.open_thr)) for f in frames]
        if p.exact_poly_erase:
            frames = [_square_open_ks(f) for f in frames]
    return frames


def _square_open_ks(f: Frame) -> Frame:
    """开口端（直通版框线、无斜角，如 03:71:8:24a 漢）把对应两端斜角归零为直角，避免轮廓抹线切偏。"""
    if not f.ends:
        return f
    top_o, bot_o, _ = f.ends
    if not (top_o or bot_o):
        return f
    a, b, c, d = f.ks
    if top_o:
        a = b = 0
    if bot_o:
        c = d = 0
    return dataclasses.replace(f, ks=(a, b, c, d))


def _split_inner(fr: Frame, S: "_Scorer", corner, pitch: float, ins: int, p: FrameDetectParams) -> list[Frame]:
    """相邻两个书名框常被连成一个大框（中间的上下帽落在组中间）。框内部若有「帽」——一行横线（≥ edge_cov）、两端各连斜角（≥0.4）
    ——就在那里切开：底帽（斜角向上）收上一个框，顶帽（斜角向下）起下一个框；两帽相距不到 0.5 行距的算一对接缝。"""
    tl, tlk = corner(fr.x0, 1, 1)
    tr, trk = corner(fr.x1, -1, 1)
    bl, blk = corner(fr.x0, 1, -1)
    br, brk = corner(fr.x1, -1, -1)
    w_in = max(1, fr.x1 - fr.x0 - 2 * ins + 1)
    lo, hi = fr.y0 + int(0.6 * pitch), fr.y1 - int(0.6 * pitch)
    if hi <= lo:
        return [fr]

    def rows(up: bool):
        c1, c2 = (tl, tr) if up else (bl, br)
        out = []
        for r in range(lo, hi):
            cov = (S.R[r, fr.x1 - ins + 1] - S.R[r, fr.x0 + ins]) / w_in
            if cov >= p.edge_cov and min(c1[r], c2[r]) >= 0.4 and c1[r] + c2[r] >= 1.2:
                out.append((r, float(cov + c1[r] + c2[r])))
        # 连续行合并取分最高
        cl, cur = [], []
        for r, sc_ in out:
            if cur and r - cur[-1][0] > 2:
                cl.append(cur)
                cur = []
            cur.append((r, sc_))
        if cur:
            cl.append(cur)
        return [max(c, key=lambda t: t[1])[0] for c in cl]

    tops, bots = rows(True), rows(False)
    cuts = sorted([(r, "b") for r in bots] + [(r, "t") for r in tops])
    if not cuts:
        return [fr]
    out, cur_y0, cur_ks = [], fr.y0, fr.ks
    i = 0
    while i < len(cuts):
        r, kind = cuts[i]
        nxt = cuts[i + 1] if i + 1 < len(cuts) else None
        if kind == "b" and nxt and nxt[1] == "t" and nxt[0] - r < 0.5 * pitch:
            yb, yt = r, nxt[0]
            i += 2
        elif kind == "b":
            yb, yt, i = r, r, i + 1
        else:
            yb, yt, i = r, r, i + 1
        if yb - cur_y0 >= 0.6 * pitch:
            out.append(Frame(fr.x0, cur_y0, fr.x1, yb, (cur_ks[0], cur_ks[1], int(brk[yb]), int(blk[yb])), fr.score, fr.half))
            cur_y0, cur_ks = yt, (int(tlk[yt]), int(trk[yt]), fr.ks[2], fr.ks[3])
    out.append(Frame(fr.x0, cur_y0, fr.x1, fr.y1, (cur_ks[0], cur_ks[1], fr.ks[2], fr.ks[3]), fr.score, fr.half))
    return out


def _ringcov(dd, cx, cy, r, n=180):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    xs = (cx + r * np.cos(t)).astype(int)
    ys = (cy + r * np.sin(t)).astype(int)
    ok = (xs >= 0) & (xs < dd.shape[1]) & (ys >= 0) & (ys < dd.shape[0])
    return float(dd[ys[ok], xs[ok]].mean()) if ok.all() else 0.0


def detect_circles(g: np.ndarray, b: np.ndarray, k: float, p: FrameDetectParams) -> list[Circle]:
    import cv2
    rmin, rmax = int(round(55 * k)), int(round(90 * k))
    if rmax < 8 or min(g.shape) < 2 * rmin:
        return []
    dd = cv2.dilate(b, np.ones((3, 3), np.uint8)) > 0
    sm = cv2.GaussianBlur(g, (5, 5), 1.5)
    cs = cv2.HoughCircles(sm, cv2.HOUGH_GRADIENT, dp=2, minDist=max(8, int(120 * k)), param1=80, param2=45,
                          minRadius=rmin, maxRadius=rmax)
    out: list[Circle] = []
    weak: list[tuple[float, float, float]] = []
    if cs is None:
        return out
    d10, d4 = max(1, int(round(10 * k))), max(1, int(round(2 * k)))
    for cx, cy, r in cs[0]:
        best = None
        for dx in range(-2 * d4, 2 * d4 + 1, d4):
            for dy in range(-2 * d4, 2 * d4 + 1, d4):
                for dr in range(-2 * d4, 2 * d4 + 1, d4):
                    v = _ringcov(dd, cx + dx, cy + dy, r + dr)
                    if best is None or v > best[0]:
                        best = (v, cx + dx, cy + dy, r + dr)
        v, cx, cy, r = best
        inn = _ringcov(dd, cx, cy, r - d10)
        out_ = _ringcov(dd, cx, cy, r + d10)
        if v >= p.ring_cov and out_ <= 0.35 and inn <= 0.45:
            out.append(Circle(int(cx), int(cy), int(r), round(v, 2)))
        elif p.circle_recall:
            weak.append((cx, cy, r))
    if p.circle_recall and weak:
        # 二遍（recall）：拉直列图上细淡的圈，Hough 圆心偏几像素、线被二值化丢成虚线（康熙第3册 58:5:11 十三），
        # 首遍 ±2 步长的小范围找不到。放宽：圆心半径多搜几步、圈线用 5×5 膨胀量；仍守内外圈空的判据，且不与已收的圈重叠。
        dd5 = cv2.dilate(b, np.ones((5, 5), np.uint8)) > 0
        st = max(1, int(round(2 * k)))
        for cx, cy, r in weak:
            if any((cx - c.cx) ** 2 + (cy - c.cy) ** 2 < (0.6 * c.r) ** 2 for c in out):
                continue
            best = None
            for dx in range(-5 * st, 5 * st + 1, st):
                for dy in range(-5 * st, 5 * st + 1, st):
                    for dr in range(-4 * st, 4 * st + 1, st):
                        v = _ringcov(dd5, cx + dx, cy + dy, r + dr)
                        if best is None or v > best[0]:
                            best = (v, cx + dx, cy + dy, r + dr)
            v, cx, cy, r = best
            if v >= p.ring_cov and _ringcov(dd5, cx, cy, r - d10 - st) <= 0.45 and _ringcov(dd5, cx, cy, r + d10 + st) <= 0.35 \
                    and not any((cx - c.cx) ** 2 + (cy - c.cy) ** 2 < (0.6 * c.r) ** 2 for c in out):
                out.append(Circle(int(cx), int(cy), int(r), round(v, 2), rec=True))
    return out


def erase_mask(b: np.ndarray, frames: list[Frame], circles: list[Circle], k: float, p: FrameDetectParams | None = None,
               thin: np.ndarray | None = None) -> np.ndarray:
    """按框轮廓、圈圆环给出要抹的像素（bool，同列图大小）。只抹框线自己：每条边先找真线位置、只抹顺边方向的长墨段。"""
    import cv2
    p = p or FrameDetectParams()
    H, W = b.shape
    sc = lambda v: max(1, int(round(v * k)))    # noqa: E731
    band = sc(5)
    hrun = cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((1, sc(15)), np.uint8))
    vrun = cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((sc(15), 1), np.uint8))
    vclose = cv2.morphologyEx(b, cv2.MORPH_CLOSE, np.ones((sc(9), 1), np.uint8))
    kill = np.zeros_like(b)
    lts: list[float] = []      # 各条上下边线自己的粗细（量出来的）
    r6, r3 = sc(6), sc(3)
    for f in frames:
        kmax = max(f.ks)
        for yy in (f.y0, f.y1):       # 上下边
            xa, xb = f.x0 + kmax, f.x1 - kmax
            if xb <= xa:
                continue
            rows = [(int((hrun[r, xa:xb] > 0).sum()), r) for r in range(max(0, yy - r6), min(H, yy + r6 + 1))]
            if not rows:
                continue
            cov, r = max(rows)
            if cov < 0.5 * (xb - xa):
                continue
            ra = rb = r          # 只抹这条线自己的行：从线位向上下延伸到覆盖率掉下去为止（紧挨着的字的横画与线之间有缝就不连带）
            while ra - 1 >= max(0, r - r3) and int((hrun[ra - 1, xa:xb] > 0).sum()) >= 0.5 * (xb - xa):
                ra -= 1
            while rb + 1 <= min(H - 1, r + r3) and int((hrun[rb + 1, xa:xb] > 0).sum()) >= 0.5 * (xb - xa):
                rb += 1
            cap = hrun[ra:rb + 1, f.x0 + 2:f.x1 - 1].copy()
            if p.cap_stroke_keep:       # 线与字的横画／竖笔贴在一起：线贴字那一侧紧挨着线的行上有墨的列（笔画连着线），线位不抹，免得把字笔画连线一起抹掉
                g = sc(2)
                side = b[rb + 1:rb + 1 + g, f.x0 + 2:f.x1 - 1] if yy == f.y0 else b[max(0, ra - g):ra, f.x0 + 2:f.x1 - 1]
                if side.size:
                    cap[:, (side > 0).any(axis=0)] = 0
            kill[ra:rb + 1, f.x0 + 2:f.x1 - 1] |= cap
            if thin is not None and (cap > 0).any():
                lts.append(float(np.median(thin[ra:rb + 1, f.x0 + 2:f.x1 - 1][cap > 0])))
        for xx in (f.x0, f.x1):       # 左右边：虚线（点划）框线也要抹——先竖向闭运算把点连起来量覆盖，找到线位后抹线位 ±2 内的墨（框边在字外，字笔画极少贴到）
            ya_, yb_ = f.y0 + kmax, f.y1 - kmax
            if yb_ <= ya_:
                continue
            cols = [(int((vclose[ya_:yb_, cc] > 0).sum()), cc) for cc in range(max(0, xx - r6), min(W, xx + r6 + 1))]
            if not cols:
                continue
            cov, cc = max(cols)
            r2 = max(1, int(round(2 * k)))
            if cov >= p.vline_erase_cov * (yb_ - ya_):      # 贯穿框全高的竖边（含点划）：线位 ±2 内整段抹
                kill[f.y0 + 2:f.y1 - 1, max(0, cc - r2):cc + r2 + 1] |= b[f.y0 + 2:f.y1 - 1, max(0, cc - r2):cc + r2 + 1]
                continue
            colsv = [(int((vrun[ya_:yb_, c2] > 0).sum()), c2) for c2 in range(max(0, xx - r6), min(W, xx + r6 + 1))]
            covv, cv_ = max(colsv)
            if covv >= 0.4 * (yb_ - ya_):                   # 否则只抹顺边的长直墨段（旧做法）
                kill[f.y0 + 2:f.y1 - 1, max(0, cv_ - r3):cv_ + r3 + 1] |= vrun[f.y0 + 2:f.y1 - 1, max(0, cv_ - r3):cv_ + r3 + 1]
        m = np.zeros_like(b)
        pts = f.outline()
        for i in (1, 3, 5, 7):        # 四条斜边
            cv2.line(m, tuple(int(v) for v in pts[i]), tuple(int(v) for v in pts[(i + 1) % 8]), 255, 2 * band + 1)
        cv2.line(m, tuple(int(v) for v in pts[7]), tuple(int(v) for v in pts[0]), 255, 2 * band + 1)
        kill |= cv2.bitwise_and(b, m)
    for c in circles:
        m = np.zeros_like(b)
        cv2.circle(m, (c.cx, c.cy), c.r, 255, 2 * band + 3)
        kill |= cv2.bitwise_and(b, m)
    out = kill > 0
    if thin is not None:
        thr = max(p.thin_max * k, p.thin_rel * float(np.median(lts))) if lts else p.thin_max * k
        out &= thin <= thr
    if p.exact_poly_erase and frames:
        # 整框八角轮廓环带抹线：先把封口上下边吸附到真实细横线中心（±5px，消掉膨胀探测造成的 2–3px 偏移残边），
        # 再严格不碰框内（dist_in > in_band）像素，仅在轮廓环带内用无膨胀距离变换连通泛洪抹除框线与四斜角。
        pe = np.zeros(b.shape, bool)
        for f in frames:
            sf = _snap_frame_y(b, f, k)
            pe |= poly_erase_mask(b, sf.outline(), k)
        if not circles:
            return pe
        # circles 仍沿用原圆环抹线逻辑，只替换 frames 部分
        circ_kill = erase_mask(b, [], circles, k, p.model_copy(update={"exact_poly_erase": False}), thin)
        return pe | circ_kill
    return out


def _snap_frame_y(b: np.ndarray, f: Frame, k: float) -> Frame:
    """将封口上下边（ks 之和 > 0）吸附到 ±5px 内最强细横线中心（厚度 <= 7k，覆盖 >= 0.55）。
    开口端（如 bottom_open/top_open，ks 归零）或找不到细横线时保持原值不动。"""
    H, W = b.shape
    sc = lambda v: max(1, int(round(v * k)))    # noqa: E731
    win = sc(5)
    max_t = max(6, sc(7))
    ny0, ny1 = f.y0, f.y1

    def _snap_one(yy: int, ka: int, kb: int, is_top: bool) -> int:
        if ka + kb <= 0:
            return yy
        xa, xb = max(0, f.x0 + max(ka, kb)), min(W, f.x1 - max(ka, kb))
        if xb - xa < max(8, sc(16)):
            return yy
        lo, hi = max(0, yy - win), min(H, yy + win + 1)
        span = xb - xa
        covs = [(int((b[r, xa:xb] > 0).sum()), r) for r in range(lo, hi)]
        if not covs:
            return yy
        best_c, best_r = max(covs)
        if best_c < 0.55 * span:
            return yy
        ra = rb = best_r
        while ra - 1 >= max(0, best_r - max_t) and int((b[ra - 1, xa:xb] > 0).sum()) >= 0.45 * span:
            ra -= 1
        while rb + 1 < min(H, best_r + max_t + 1) and int((b[rb + 1, xa:xb] > 0).sum()) >= 0.45 * span:
            rb += 1
        if rb - ra + 1 > max_t:
            return yy
        # 顶边取条带中心（不越出原 y0 太多）；底边同理
        ctr = int(round((ra + rb) / 2.0))
        return ctr

    ny0 = _snap_one(f.y0, f.ks[0], f.ks[1], True)
    ny1 = _snap_one(f.y1, f.ks[2], f.ks[3], False)
    if ny1 - ny0 < max(12, sc(20)):
        return f
    if ny0 == f.y0 and ny1 == f.y1:
        return f
    return dataclasses.replace(f, y0=ny0, y1=ny1)


def poly_erase_mask(b: np.ndarray, poly_pts: np.ndarray, k: float) -> np.ndarray:
    """按整框八角轮廓（`poly_pts`, Nx2 列图坐标）生成抹线掩膜（bool）。

    - 严格保护框内区域（`dist_in > max(3.6, 4.2*k)`）：绝不抹任何一像素，避免误伤字笔画；
    - 窄外晕（`0 < dist_out <= max(4.5, 6.0*k)`）：清掉贴外缘的框线墨迹；
    - 轮廓环带（含四个斜角交界）：以原始距离变换（不做 5×5 膨胀，免得斜角被误判为粗笔画）
      量本框自身线粗 `f_rad`，只沿贴着八角线的细墨连通泛洪，遇到伸入的粗字笔画自动停下。
    """
    import cv2
    H, W = b.shape
    if H < 4 or W < 4 or len(poly_pts) < 3:
        return np.zeros((H, W), bool)
    poly_i = np.round(poly_pts).astype(np.int32)
    inside = np.zeros((H, W), np.uint8)
    cv2.fillPoly(inside, [poly_i], 255)
    dist_in = cv2.distanceTransform(inside, cv2.DIST_L2, 3)
    dist_out = cv2.distanceTransform(255 - inside, cv2.DIST_L2, 3)

    # distanceTransform 在边界像素本身值为 1.0，4.2*k 可完整覆盖吸附中心上下各 ~3px 的细横线
    in_band = max(3.6, 4.2 * k)
    out_band = max(4.5, 6.0 * k)
    ring = ((dist_in <= in_band) & (inside > 0)) | ((dist_out <= out_band) & (inside == 0))

    ink = (b > 0).astype(np.uint8)
    dt_ink = cv2.distanceTransform(ink, cv2.DIST_L2, 3)
    edge_sample = (ink > 0) & (dist_in <= max(3.0, 3.4 * k)) & (dist_out <= max(2.8, 3.2 * k))
    f_rad = float(np.median(dt_ink[edge_sample])) if int(edge_sample.sum()) >= 20 else 1.5 * k
    stroke_rad_thr = max(f_rad * 1.45 + 0.6, 2.4 * k)
    thick_ink = (ink > 0) & (dt_ink >= stroke_rad_thr)

    seed = (ink > 0) & (dist_in <= max(2.8, 3.2 * k)) & (dist_out <= max(2.8, 3.2 * k))
    allowed = (ink > 0) & ring & ~thick_ink
    _, lab = cv2.connectedComponents(allowed.astype(np.uint8), connectivity=8)
    seed_labs = np.unique(lab[seed])
    seed_labs = seed_labs[seed_labs > 0]
    flood_kill = np.isin(lab, seed_labs)
    out_halo_kill = (ink > 0) & (inside == 0) & (dist_out <= out_band)
    return flood_kill | out_halo_kill


def detect_column(img: np.ndarray, x_lo: float, x_hi: float, y_lo: float, y_hi: float,
                  p: FrameDetectParams, open_segs: dict | None = None) -> Detection:
    """列图 `img`（灰度或彩色，白底黑字）→ 框与圈、要抹的像素。`x_lo/x_hi`＝格左右缘，`y_lo/y_hi`＝列的有字范围（框帽的 y 范围按它放）。"""
    g = _gray(img)
    H, W = g.shape
    k = max(0.2, float(x_hi - x_lo) / _REF_COLW)
    if H < 8 or W < 8 or x_hi - x_lo < 20:
        return Detection()
    b = _binar(g, k)
    det = Detection()
    cb = int(min(H - 1, y_hi))
    if p.shuming:
        p1 = p.model_copy(update={"recall_dash": 0.0}) if p.recall_dash > 0 else p      # 虚线放宽只在补找遍
        det.frames = detect_shuming(b, int(round(x_lo)), int(round(x_hi)), int(max(0, y_lo - 10 * k)), int(max(0, y_hi - 20 * k)), cb, k, p1)
        if p.recall:
            p2 = p.model_copy(update={"mid_cov": p.recall_mid_cov, "mid_cov_loose": p.recall_mid_cov_loose, "loose_other_cov": p.recall_loose_other_cov, "recall_dash": 0.0})
            passes = [p2]
            if p.recall_dash > 0:      # 虚线放宽单独再跑一遍，只补前面都没找到的（不动前两遍的结果）
                passes.append(p2.model_copy(update={"mid_cov_loose": min(p.recall_mid_cov_loose, p.recall_dash),
                                                   "loose_other_cov": min(p.recall_loose_other_cov, p.recall_dash), "recall_dash": p.recall_dash}))
            for pp in passes:
                for f2 in detect_shuming(b, int(round(x_lo)), int(round(x_hi)), int(max(0, y_lo - 10 * k)), int(max(0, y_hi - 20 * k)), cb, k, pp, p.recall_x_tol if p.recall_x_tol > 0 else 12):
                    if not any(min(f2.x1, f1.x1) - max(f2.x0, f1.x0) > 0.5 * (f2.x1 - f2.x0) and min(f2.y1, f1.y1) - max(f2.y0, f1.y0) > 0.3 * min(f2.y1 - f2.y0, f1.y1 - f1.y0)
                               for f1 in det.frames):
                        det.frames.append(dataclasses.replace(f2, weak=True, dash=pp.recall_dash > 0))
    if p.shuming and p.seam_open and p.open_recall and open_segs:
        extra = detect_open_pieces(b, int(round(x_lo)), int(round(x_hi)), cb, k, p, open_segs, det.frames)
        if extra:
            def _ends(f):
                t, bt, v = frame_open_ends(b, f, k, cb, int(max(0, y_lo - 10 * k)), p.open_thr)
                return (t or f.open_rec == "top", bt or f.open_rec == "bottom", v)      # 补找时已按开口端验过竖边直通，开合按构造记
            extra = [dataclasses.replace(f, ends=_ends(f)) for f in extra]
            if p.exact_poly_erase:
                pad_s = max(1, int(round(12 * k)))
                det.frames = [
                    f for f in det.frames
                    if not any(
                        e.half == f.half
                        and (e.y1 - e.y0) >= 1.5 * (f.y1 - f.y0)
                        and e.y0 <= f.y0 + pad_s
                        and e.y1 >= f.y1 - pad_s
                        for e in extra
                    )
                ]
                extra = [_square_open_ks(f) for f in extra]
            det.frames = det.frames + extra
    if p.circle:
        det.circles = detect_circles(g, b, k, p)
    if det.frames or det.circles:
        import cv2
        dt = cv2.distanceTransform((b > 0).astype(np.uint8), cv2.DIST_L2, 3)
        thin = 2.0 * cv2.dilate(dt, np.ones((5, 5), np.uint8))
        det.frame_kills = [erase_mask(b, [f], [], k, p, thin) for f in det.frames]
        det.circle_kills = [erase_mask(b, [], [c], k, p, thin) for c in det.circles]
        det.kill = np.zeros(b.shape, bool)
        for m in det.frame_kills + det.circle_kills:
            det.kill |= m
    return det


def erase_patch(patch: np.ndarray, kill: np.ndarray, origin: tuple[int, int], fringe_grow: int = 2) -> np.ndarray:
    """字块 `patch`（左上角在列图 `origin`=(x0,y0)）按整列 `kill` 掩膜抹白；没有要抹的、尺寸对不上就原样返回（同一对象）。
    抹后向外吞抗锯齿灰边（同 `frame_strip._grow_fringe`），不吞贴着剩余字墨的。"""
    from .frame_strip import FrameStripParams, _grow_fringe
    h, w = patch.shape[:2]
    x0, y0 = origin
    H, W = kill.shape
    if x0 < 0 or y0 < 0 or x0 + w > W or y0 + h > H:
        return patch
    m = kill[y0:y0 + h, x0:x0 + w]
    if not m.any():
        return patch
    m = _grow_fringe(patch, m, FrameStripParams(fringe_grow=fringe_grow))
    out = patch.copy()
    out[m] = 255
    return out


def wide_gray_column(raw: np.ndarray, mapper, w: int, h: int, pad: int) -> np.ndarray | None:
    """从整页灰度原图 `raw` 按列的拉直映射 `mapper`（`steps._warpmap.ColumnMapper`）重建一份**灰度**列图，左右各多 `pad` 像素（带上界行）。
    列图（column_image／column_raw）已是 0／255 二值、裁掉了界行，浅灰细框线会成虚线、外侧竖边没了，框探测靠不住；原图灰度没有这些毛病。
    只支持单应带（`mapper.bands`）；`ruled`／自由版式列返回 None（调用方退回列图）。"""
    import cv2
    bands = getattr(mapper, "bands", None)
    if not bands or getattr(mapper, "ruled", None) is not None or h < 8 or w < 8:
        return None
    if raw.ndim == 3:
        raw = raw.min(axis=2)
    out = np.full((h, w + 2 * pad), 255, np.uint8)
    for lo, hi, inv in bands:
        a, b = int(round(lo)), min(h, int(round(hi)))
        if b <= a:
            continue
        # 逆矩阵的 dst 是带内局部坐标 [0, out_h]；取 [a, b) 行：局部 y = 行号 - lo
        m = np.asarray(inv, np.float64) @ np.array([[1, 0, -pad], [0, 1, -lo], [0, 0, 1]], np.float64)
        warped = cv2.warpPerspective(raw, m, (w + 2 * pad, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                     borderMode=cv2.BORDER_CONSTANT, borderValue=255)
        out[a:b] = warped[a:b]
    return out
