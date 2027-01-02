"""2a 单列拉直：射影变换 + 去噪。

五小步拆分（2026-11-25，`doc/2-切字/五小步.md`）：这里只留 2a——`page_column_windows` → `warp_column` →
`denoise_column`。定字带左右边、抹界行归 2b `column_band`，列端抹版框归 2c `column_end`。numeric 产物
`column_windows` 存窗口几何；列图 `column_raw`（矫正去噪）只进缓存，`render` 现算（确定性函数）。
"""

from __future__ import annotations

import zlib

import numpy as np
from pydantic import BaseModel, Field, model_serializer

from ..core.anchor import bbox_tl_to_tr
from ..core.spec import StepSpec, column_key, parse_key
from ..core.step import RunContext, Step, register_step
from ..products.kinds.border_detect_gate import BorderDetectGateManifest
from ..products.kinds.borders import Borders, VLineRec
from ..products.kinds.columns import ColumnWindowRec, PageWindows
from ..impl.keben.column import refine_top_by_frame
from ..seg.profile import column_profile, denoise_column, stamp_noise_density
from ..seg.edge_expand import expand_windows
from ..seg.seal_clean import MODEL as SEAL_MODEL
from ..seg.warp import ColumnWindow, page_column_windows, warp_column


#: 开关清理 12-23（CV2）：下面这些原是 `ColumnWarpParams` 字段，全库没有一册改过，收成代码常量；退役键登记在 `core/retired_params.py`（写了同值的配置照读不报错、指纹逐位不变）。
#: 抬头列窗口上界再上提（WYG 汉书02线 P0-B，`seg.head_extend`；12-21 起缺省开 360）。>0 是至多上提的页图 px。
#: 抬头列窗口上界只在抬头框线心上开 `head_pad`，两级抬头／夹注抬头的首字整个落在窗口之上，列图里没有（后汉书 24:11:2、30:91:2／5、30:92:6）。
#: 上界之上、紧贴上界处有墨就一路往上量连续墨（遇版框横带、空行超 60 行停），把上界提到最远墨上方 8 行。只对抬头列、只上提。
#: 开关清理 12-23（CV2）：原是 `ColumnWarpParams.head_extend` 字段，全库没有一册写过 360 以外的值（WYG 12-24 核过册／组／书层与页级），收成常量；退役键登记在 `core/retired_params.py`。dump 里只留 `head_extend_rev`。
HEAD_EXTEND = 360.0
BODY_PAD = 0.0   # 列窗上界在版框线之上再开的余量（px，原图尺度），见 seg.warp.page_column_windows
BOTTOM_PAD = 40.0   # 下界额外开的余量，见 column_projection.BOTTOM_PAD
HEAD_PAD = 30.0   # 抬头列上界在抬头框线心之上再开的余量，见 column_projection.HEAD_PAD
INK_THRESHOLD = 128   # 二值门槛：灰度 < 此值算墨（去噪、两侧墨量都用）
MIN_BLOB_AREA = 6   # denoise_column
SIDE_FLOOR_LOOK = 0.25   # 交接闸 L2 用：两侧各看进去多少比例的宽度


class ColumnWarpParams(BaseModel):
    det_warp: bool = True
    """列射影改用跨 CPU 逐位确定的 numpy 双精度实现（`seg.warp._warp_perspective_det`，S9 2026-11-05）。
    cv2.warpPerspective 在 OpenCV 5 走浮点 SIMD，执行机与本机列图差 1 级灰度（册12 p99 每列 100+ 像素），
    下游切点跟着翻（012:99:1 dis_unet 151/154）。开了与 cv2 版也只在取整边上差 1 级，但仍改产物。
    2026-11-18 起缺省开（A22 切分开关收敛 11-13 定、A20 转缺省）：殿本、史記、全唐文早已写 true，`params_hash` 不变；
    没写的书（脉经、北行）column_warp 起过期。要旧行为写 `det_warp: false`（关时不进 dump，与转缺省前的缺省指纹相同）。"""
    ruled_warp: bool = False
    """列图不做射影，改「竖向线性、横向逐行按左右线插值」（`seg.warp.ruled_src_coords`，2026-11-08 A22）。缺省关＝射影。
    射影把左右线不平行（梯形）当透视，竖向按 1/(a+by) 伸缩。殿本 Commons 新图（第 7 轮换源）版面有真实弯曲，
    一列上下宽差可到 10%，列图竖向被拉伸 ±9%（r6 旧图 ±1–3%）：Step3 等距格网的相位对不上，整列错半格／一格，
    列首多出一条碎片格、列尾一格装两个字（vol49 p187 c7、vol80 p75 c1、vol81 p113 c1）。纸面字距是匀的，竖向该线性。
    开了下游 Step3/Step4 的列图→原图逆映射（`ColumnMapper.of`）按产物里的 `ruled` 跟着换。"""

    edge_expand: float = 0.0
    """列窗左右外扩（CV2 2026-12-03，CV0 派，`seg.edge_expand`）。缺省 0＝关；>0 时是每侧至多外扩的量，**按半页宽的比例**记（建议 0.03）。
    拉直前把窗各向外放宽到这个上限再量一遍：有墨块跨着窗沿、窗外多出一截（雙行小注右行的字、个别宽字被窗沿切半，
    殿本 09:37:3:20a 等，出口闸 `cell_side_clip`），就把那一侧的窗外扩到刚好含住这块墨（加一点余量）。只外扩不收；竖线、版框横条、
    碎点、一路连到放宽边上的（邻列、界行）不算。外扩量写进 `column_windows` 的左右线，下游不用动。关时不进 dump。"""

    edge_expand_min: float = 0.0
    """外扩的最小越界量（CV2 2026-12-13，脉经 GUJI-788）。缺省 0＝沿用 `seg.edge_expand.MIN_GAIN_FRAC`（半页宽的 0.003，约 3px）；
    >0 时越界量小于它的列不外扩，**按半页宽的比例**记（脉经建议 0.012，约 18px）。窗一动，同页别的列的行切线也可能跟着变
    （脉经册6 p26 外扩 9px 一列，邻列「熊」的灬被切走），所以只在窗外确有一大截字笔（左偏旁整个在窗外）时才值得动。
    `edge_expand` 为 0 时无效；缺省不进 dump。"""

    edge_expand_flat_bar: float = 0.0
    """外扩量窗沿时「太宽的块是版框横条」的判据加上「扁」（CV2 2026-12-21，脉经 4:16:1「麻」、4:12:8「脉」，MJ 报）。缺省 0＝只看宽 ≥ 窗宽 0.6（旧行为）；
    >0 时块还要高 ≤ 此值×宽才当横条跳过（建议 0.25，框条宽高比 ≥ 9）。字连着越窗的左撇可以宽到窗宽的 0.8，旧判据把它当横条，越界量量成 12px、
    低于 `edge_expand_min` 不外扩，左撇整条留在窗外。`edge_expand` 为 0 时无效；缺省不进 dump。"""

    top_layers: int | None = None
    """列窗上界按上框几层处理（只管「单线框才上提列窗上界」`refine_top_by_frame` 做不做：<2 做、≥2 不做）。
    不填（缺省）＝跟册配置 `frame_layers.top`。写本（史記）版面上框是两层（框型 2），但多数页上方没有第二道内线，
    框型声明不该连带改列窗：组里声明 `frame_layers.top: 2`、这里写 1，列窗与不声明时相同（CV2 2026-11-29，SJ 版面 bench 报）。
    不填时不进 dump。"""

    rebinarize: bool = False
    """拉直后把列图重新二值（CV2 2026-12-08，Sheldon 定：管线按二值设计，处理一开始就二值）。
    原图已二值（册 `ink` 二值化／`binarized_input`）时，射影／逐行插值的双线性取样会在笔画边缘重新长出灰度（殿本字块 12% 像素是灰），
    灰边挂在去框、去污后的字块上成「灰色残留」。开了：页图是两值的才做，拉直后按 `ink_threshold` 重新二值成 {0,255}；
    页图本身是灰度（没开墨层二值）的书不动。缺省关，关时不进 dump。"""

    seal_keep: dict[int, list[int]] = Field(default_factory=dict)
    """人点名退回原图的地方：`{页: [列…]}`，空表＝整页。去印章底色（`seg.seal_clean`）去坏了字时写这里，重跑这一页，
    点名的列就用没去过印的原图切（2027-01-02，用户要的回退）。按页进指纹，别的页不过期；没写不进 dump。"""

    @model_serializer(mode="wrap")
    def _drop_off_switches(self, handler):
        """缺省关的开关不进 dump：没开的书 `params_hash` 与加字段之前逐位相同。"""
        d = handler(self)
        if isinstance(d, dict) and not self.edge_expand:
            d.pop("edge_expand", None)
        if isinstance(d, dict) and not self.edge_expand_min:
            d.pop("edge_expand_min", None)
        if isinstance(d, dict) and not (self.edge_expand and self.edge_expand_flat_bar):
            d.pop("edge_expand_flat_bar", None)
        if isinstance(d, dict) and self.top_layers is None:
            d.pop("top_layers", None)
        if isinstance(d, dict) and not self.ruled_warp:
            d.pop("ruled_warp", None)
        if isinstance(d, dict) and not self.det_warp:
            d.pop("det_warp", None)
        if isinstance(d, dict) and not self.rebinarize:
            d.pop("rebinarize", None)
        if isinstance(d, dict) and not self.seal_keep:
            d.pop("seal_keep", None)
        if isinstance(d, dict):
            from ..seg.head_extend import HEAD_EXTEND_REV   # 不进 code_deps：把修订号记进 dump（head_extend 收成常量后一直开着）
            d["head_extend_rev"] = HEAD_EXTEND_REV
        return d


def is_two_valued(img: np.ndarray) -> bool:
    """整页只有 0 和 255 两种值（已二值）。"""
    return bool(((img == 0) | (img == 255)).all())


def rebinarize(img: np.ndarray, thr: int = 128) -> np.ndarray:
    """灰度 < thr 记 0，其余 255（与全管线「< ink_threshold 算墨」同口径）。"""
    return np.where(img < thr, 0, 255).astype(np.uint8)


def side_floor(raw: np.ndarray, look: float = 0.25, ink_threshold: int = 128) -> float:
    """两侧各外 look 里的最低墨占比，取两侧较大者。在**原始矫正图**上量，不是清理后。"""
    prof = column_profile(raw, ink_threshold=ink_threshold)
    k = max(1, int(round(look * len(prof))))
    return max(float(prof[:k].min()), float(prof[-k:].min()))


@register_step
class ColumnWarpStep(Step):
    spec = StepSpec(
        id="column_warp", title="2a 单列拉直（射影 + 去噪）", version="2.0", unit="column",   # 2.0：五小步拆分，只留拉直去噪；定字带归 column_band，列端抹框归 column_end
        consumes=("raw_page", "borders", "border_detect_gate_manifest"),
        optional_consumes=("seals",), optional_consumes_when=(("seals", "edge_expand"),),   # 外扩时避开印章（edge_expand 关着不进指纹）；去印泥也读它，做没做记在产物 `seal_cleaned`
        produces=("column_windows", "column_raw"),
        params=ColumnWarpParams,
        code_deps=("open_guji_cv.seg.warp", "open_guji_cv.seg.profile", "open_guji_cv.impl.keben.column",
                   "open_guji_cv.impl.keben.border", "open_guji_cv.seg.polyline", "open_guji_cv.seg.frame_types", "open_guji_cv.seg.edge_expand"),
    )

    _cleaned: tuple | None = None      # (键, 去过印的页图)：只留最近一页

    # ── 共用的一列计算 ────────────────────────────────────────────────
    def _ink_page(self, ctx: RunContext, page: int, gray: np.ndarray, model: str = SEAL_MODEL) -> tuple[np.ndarray, str]:
        """出列图用的页图：本页有压着字的大印（`stain`）就先去印泥（`seg.seal_clean`，只删墨不添墨，框外逐位不变；列窗几何仍按原图量）。
        没有这种印、页图不是两值的，原样返回。返回 (页图, 用的模型名；没去＝空)。同一页逐列 `render` 时只算一次。"""
        if not model or not ctx.has_product("seals", page) or not is_two_valued(gray):
            return gray, ""
        w = gray.shape[1]
        boxes = [bbox_tl_to_tr(s.bbox, w) for s in ctx.product("seals", page).seals if s.kind == "stain"]   # 规范空间 ↔ 左上原点，同一个翻转
        if not boxes:
            return gray, ""
        key = (ctx.book.id, page, model, tuple(boxes), zlib.crc32(gray))
        if self._cleaned is None or self._cleaned[0] != key:
            from ..seg import seal_clean
            self._cleaned = (key, seal_clean.clean_page(gray, boxes, seal_clean.load(model), INK_THRESHOLD))
        return self._cleaned[1], model

    def _windows(self, ctx: RunContext, page: int) -> tuple[np.ndarray, Borders, list[ColumnWindow]]:
        p: ColumnWarpParams = ctx.params_for(self)  # type: ignore[assignment]
        gray = ctx.raw_page(page)
        borders: Borders = ctx.product("borders", page)
        wins = page_column_windows(borders.to_result(), body_pad=BODY_PAD,
                                   bottom_pad=BOTTOM_PAD, head_pad=HEAD_PAD)
        # 上界之上还看得见版框、框与上界之间夹着字墨的列：把上界提到框下沿
        # （Step1 的整页直线落到真框之下时首字顶部整块不在列图里，见函数注释）
        # 双线版框的册不做：内框是细虚线、满宽段判据认不出，refine 会越过它去抓上面那道粗外框，
        # 把内框整条圈进列图（vol02 1682 列里 491 列被这样上提 15~25px，列首残线的大头）。
        # refine 是给单线框、Step1 线落在首字顶边的册（bxgb p48/p54）准备的。
        top_layers = p.top_layers if p.top_layers is not None else int((ctx.book.frame_layers or {}).get("top", 1))
        if top_layers < 2:
            for win in wins:
                refine_top_by_frame(gray, win, det=p.det_warp, **({"ruled": True} if p.ruled_warp else {}))
        if p.edge_expand:
            try:
                seals = [s.bbox for s in ctx.product("seals", page).seals]
            except Exception:  # noqa: BLE001  没跑印章定位就当没有
                seals = []
            expand_windows(gray, wins, p.edge_expand, INK_THRESHOLD, det=p.det_warp, ruled=p.ruled_warp, avoid=seals,
                           min_gain_frac=p.edge_expand_min or None, bar_flat=p.edge_expand_flat_bar)
        if HEAD_EXTEND:
            from ..seg.head_extend import head_extension
            for win in wins:
                if win.raised:
                    up = head_extension(gray, win, HEAD_EXTEND, INK_THRESHOLD, det=p.det_warp, ruled=p.ruled_warp)
                    if up > 0:
                        win.top_y = float(win.top_y - up)
        return gray, borders, wins

    def _images(self, ctx: RunContext, gray: np.ndarray, win: ColumnWindow) -> tuple[np.ndarray, np.ndarray]:
        """`(去噪后的列图 raw, 去噪前的矫正图 warped)`。"""
        p: ColumnWarpParams = ctx.params_for(self)  # type: ignore[assignment]
        warped = warp_column(gray, win.left, win.right, win.top_y, win.bottom_y, det=p.det_warp, ruled=p.ruled_warp)
        if p.rebinarize and is_two_valued(gray):
            warped = rebinarize(warped, INK_THRESHOLD)
        raw = denoise_column(warped, ink_threshold=INK_THRESHOLD, min_blob_area=MIN_BLOB_AREA)
        return raw, warped

    # ── Step 接口 ───────────────────────────────────────────────────
    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: ColumnWarpParams = ctx.params_for(self)  # type: ignore[assignment]
        gate: BorderDetectGateManifest = ctx.product("border_detect_gate_manifest", page)
        if gate.page_type_policy == "skip":
            # 闸1 判定这页没有正文栏格（封面/书签/牌记）——射影/去噪都是白费功夫（page_type.py 模块头实测：书签页照切
            # 会切出 126 个无意义的块）。产出空列表。
            gray = ctx.raw_page(page)
            h, w = gray.shape[:2]
            borders: Borders = ctx.product("borders", page)
            return {"column_windows": PageWindows(
                page=page, page_size=(int(w), int(h)),
                vline_segments=int(borders.vline_segments), denoised=True, columns=[])}
        gray, borders, wins = self._windows(ctx, page)
        kept = p.seal_keep.get(page)           # None＝没点名；空表＝整页退回原图
        inked, cleaned = (gray, "") if kept == [] else self._ink_page(ctx, page, gray)
        kept = sorted(set(kept or []) & {win.col for win in wins}) if cleaned else []
        recs: list[ColumnWindowRec] = []
        rebin = bool(p.rebinarize and is_two_valued(gray))     # 记进产物，下游才知道列图像素变了
        for win in wins:
            raw, warped = self._images(ctx, gray if win.col in kept else inked, win)
            key = column_key(page, win.col)
            ctx.cache.put(ctx.book.id, "column_raw", key, raw)
            recs.append(ColumnWindowRec(
                col=win.col,
                left_line=VLineRec.of(win.left), right_line=VLineRec.of(win.right),
                top_y=float(win.top_y), bottom_y=float(win.bottom_y),
                border_top_y=float(win.border_top_y), border_bottom_y=float(win.border_bottom_y),
                border_top_in_column=float(win.border_top_in_column),
                border_bottom_in_column=float(win.border_bottom_in_column),
                raised=bool(win.raised),
                head_raise_inner_y=None if win.head_raise_inner_y is None else float(win.head_raise_inner_y),
                warped_size=(int(raw.shape[1]), int(raw.shape[0])),
                **({"ruled": True} if p.ruled_warp else {}),
                **({"rebinarized": True} if rebin else {}),
                side_floor=round(side_floor(raw, SIDE_FLOOR_LOOK, INK_THRESHOLD), 4),
                stamp_noise=round(stamp_noise_density(warped, INK_THRESHOLD), 4),
            ))
        h, w = gray.shape[:2]
        return {"column_windows": PageWindows(
            page=page, page_size=(int(w), int(h)), vline_segments=int(borders.vline_segments),
            denoised=True, seal_cleaned=cleaned, seal_kept=kept, columns=recs)}

    def render(self, ctx: RunContext, kind_id: str, key: str) -> np.ndarray:
        page, col, _ = parse_key(key)
        if col is None:
            raise ValueError(f"{kind_id} 的键必须带列号: {key}")
        gate: BorderDetectGateManifest = ctx.product("border_detect_gate_manifest", page)
        if gate.page_type_policy == "skip":
            raise KeyError(f"第 {page} 页页型判定为「{gate.page_type}」，没有列产物")
        gray, _, wins = self._windows(ctx, page)
        win = next((w for w in wins if w.col == col), None)
        if win is None:
            raise KeyError(f"第 {page} 页没有第 {col} 列")
        # 产物记着当时用的去印模型：老产物没去过印，再生时也不去，格图（人裁按它绑定）才和当时一样
        if ctx.has_product("column_windows", page):
            pw = ctx.product("column_windows", page)
            model = pw.seal_cleaned if pw.cleaned(col) else ""
        else:
            kept = ctx.params_for(self).seal_keep.get(page)
            model = "" if kept is not None and (not kept or col in kept) else SEAL_MODEL
        raw, _ = self._images(ctx, self._ink_page(ctx, page, gray, model)[0], win)
        # 再生的列图尺寸须与产物记的 warped_size 一致（2026-11-25，CV4→CV0）：不一致说明产物是另一份配置／代码出的，
        # 下游按产物里的格坐标裁这张图就裁偏。宁可报错，不悄悄出偏图。产物缺席（还没跑过）不验。
        if ctx.has_product("column_windows", page):
            rec = ctx.product("column_windows", page).column(col)
            want = tuple(int(v) for v in rec.warped_size) if rec is not None and rec.warped_size else None
            got = (int(raw.shape[1]), int(raw.shape[0]))
            if want is not None and want != got:
                from ..core.step import StaleRenderError
                raise StaleRenderError(
                    f"{kind_id} {key} 再生尺寸 {got[0]}×{got[1]} 与产物 warped_size {want[0]}×{want[1]} 不符："
                    f"column_warp 产物不是按现在的代码／册配置出的，先从 column_warp 起重跑第 {page} 页。")
        return raw
