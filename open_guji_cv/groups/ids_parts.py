"""IDS 路的每段二选一（M7 块 C4，GUJI-563）：切好的一段图，在「该位置可选部件」里选哪个。

- 模板：用仓里的自由字体（`fonts/` 里 Jigmo／I.Ming／GenMin，OFL/CC0 等）把成员字渲染出来，
  再按同样的三段切分（直线基线；字体字形干净，直线够用）取每段，得到每个位置每个可选部件的模板；
  实刻例的最近邻（用户标注的 42 格）在 C5 里与它合并，本模块只做字体模板这一路。
- 部件图先裁到墨迹外框、缩到固定大小，再和各候选模板比较：分数＝软 IoU（高斯模糊后的 Dice）。
- `choose` 返回 `(best, margin, scores)`；`margin`（第一名减第二名）不够就弃权（`best=None`），不猜。
- 依赖 numpy、PIL、fontTools；不被任何 Step 引用。分层 L2。
"""
from __future__ import annotations

from open_guji_cv.cv_root import cv_root
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .ids_segment import ink_of, polylines_to_mask, straight_baseline

_ROOT = cv_root()
FONT_FILES = (
    "fonts/jigmo/Jigmo.ttf", "fonts/jigmo/Jigmo2.ttf", "fonts/iming/I.Ming-8.10.ttf",
    "fonts/genmin/GenRyuMin2TC-R.otf",
)
PART_SIZE = 32


@lru_cache(maxsize=None)
def _cmap(path: str) -> frozenset:
    from fontTools.ttLib import TTFont
    return frozenset(TTFont(path, lazy=True).getBestCmap())


def fonts_for(ch: str) -> list[str]:
    """含有 `ch` 的字体文件（按 FONT_FILES 顺序）。"""
    out = []
    for f in FONT_FILES:
        p = _ROOT / f
        if p.exists() and ord(ch) in _cmap(str(p)):
            out.append(str(p))
    return out


def render(ch: str, font_path: str, size: int = 128) -> np.ndarray:
    """把单字渲染成灰度图（深墨浅底），居中，留边。"""
    font = ImageFont.truetype(font_path, int(size * 0.86))
    img = Image.new("L", (size, size), 255)
    d = ImageDraw.Draw(img)
    l, t, r, b = d.textbbox((0, 0), ch, font=font)
    d.text(((size - (r - l)) / 2 - l, (size - (b - t)) / 2 - t), ch, fill=0, font=font)
    return np.asarray(img)


def norm_part(part_gray: np.ndarray, size: int = PART_SIZE) -> np.ndarray | None:
    """部件图 → 裁墨迹外框 → 缩成 size×size 的 0–1 墨迹图（无墨迹返回 None）。"""
    ink = ink_of(part_gray)
    if not ink.any():
        return None
    ys, xs = np.where(ink)
    crop = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.uint8) * 255
    im = Image.fromarray(crop).resize((size, size), Image.BILINEAR)
    return np.asarray(im, dtype=np.float32) / 255.0


def _blur(a: np.ndarray) -> np.ndarray:
    k = np.array([1, 4, 6, 4, 1], dtype=np.float32) / 16
    a = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 0, a)
    return np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 1, a)


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    """模糊后的 Dice：越大越像。"""
    a, b = _blur(a), _blur(b)
    den = float(a.sum() + b.sum())
    return 0.0 if den == 0 else float(2 * np.minimum(a, b).sum() / den)


def font_parts(ch: str, font_path: str) -> list[np.ndarray | None]:
    """一个字在一种字体里的三段（直线基线切）→ 归一部件图。"""
    g = render(ch, font_path)
    y1, y2 = straight_baseline(ink_of(g), smooth=5)
    mask = polylines_to_mask(g.shape, [[0, y1], [1, y1]], [[0, y2], [1, y2]])
    out = []
    for k in range(3):
        part = np.full_like(g, 255); part[mask == k] = g[mask == k]
        out.append(norm_part(part))
    return out


def build_bank(slot_of_char: dict) -> dict:
    """`slot_of_char = {字: (上部件名, 中部件名, 下部件名)}` → `{位置: {部件名: [模板图,…]}}`（每种字体一张）。"""
    bank: dict = {0: {}, 1: {}, 2: {}}
    for ch, names in slot_of_char.items():
        for fp in fonts_for(ch):
            for k, img in enumerate(font_parts(ch, fp)):
                if img is not None:
                    bank[k].setdefault(names[k], []).append(img)
    return bank


def choose(part_gray: np.ndarray, templates: dict, min_margin: float = 0.0):
    """在 `{部件名: [模板图,…]}` 里选最像的。返回 `(best|None, margin, {名: 分数})`。"""
    x = norm_part(part_gray)
    if x is None or len(templates) < 2:
        return None, 0.0, {}
    scores = {n: max(similarity(x, t) for t in ts) for n, ts in templates.items() if ts}
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    margin = ranked[0][1] - ranked[1][1] if len(ranked) > 1 else ranked[0][1]
    return (ranked[0][0] if margin >= min_margin else None), margin, scores


def hog(p: np.ndarray, cells: int = 4, bins: int = 8) -> np.ndarray:
    """归一部件图 → 梯度方向直方图特征（cells×cells 格、无符号方向 bins 个，整体 L2 归一）。"""
    p = np.asarray(p, np.float32)
    gy, gx = np.gradient(p)
    mag = np.hypot(gx, gy)
    b = np.minimum(((np.arctan2(gy, gx) % np.pi) / np.pi * bins).astype(int), bins - 1)
    n = p.shape[0] // cells
    out = np.zeros((cells, cells, bins), np.float32)
    for i in range(cells):
        for j in range(cells):
            sl = (slice(i * n, (i + 1) * n), slice(j * n, (j + 1) * n))
            np.add.at(out[i, j], b[sl].ravel(), mag[sl].ravel())
    f = out.ravel()
    return f / (np.linalg.norm(f) + 1e-6)


_HOG_CACHE: dict = {}
_CAP = 256
"""缓存条数上限（2026-12-06）：条目钉着模板库对象（按 id 键），库被 lru 换出后重读会得到新对象、旧条目不再命中却一直占内存；超限丢最旧的（只是重算，结果不变）。"""



def _ridge(templates: dict, names: tuple, lam: float, cells: int = 4):
    """模板库 → 二类岭回归（目标 ±1）权重；按模板库对象缓存（库对象常驻内存，持引用保证 id 不复用）。"""
    key = (id(templates), names, lam, cells)
    hit = _HOG_CACHE.get(key)
    if hit is not None and hit[0] is templates:
        return hit[1]
    xs, ts = [], []
    for sign, n in zip((-1.0, 1.0), names):
        for t in templates.get(n, ()):
            xs.append(np.r_[hog(t, cells), 1.0]); ts.append(sign)
    X = np.array(xs); reg = lam * np.eye(X.shape[1]); reg[-1, -1] = 0
    w = np.linalg.solve(X.T @ X + reg, X.T @ np.array(ts))
    _HOG_CACHE[key] = (templates, w)
    while len(_HOG_CACHE) > _CAP:
        _HOG_CACHE.pop(next(iter(_HOG_CACHE)))
    return w


def choose_hog(part_gray: np.ndarray, templates: dict, min_margin: float = 0.0, lam: float = 0.3, cells: int = 4):
    """两类部件的线性判别：HOG 特征＋岭回归（模板就是训练集）。返回 `(best|None, |判别值|, {名: 判别值})`。
    比 `choose` 的软 IoU 近邻更能区分笔画结构相近的部件（彝组中段 糸／分，留一错 5→1）。只支持恰好两类。"""
    x = norm_part(part_gray)
    names = tuple(sorted(n for n, ts in templates.items() if ts))
    if x is None or len(names) != 2:
        return None, 0.0, {}
    d = float(np.r_[hog(x, cells), 1.0] @ _ridge(templates, names, lam, cells))
    m = abs(d)
    return (names[1] if d > 0 else names[0]) if m >= min_margin else None, m, {names[0]: -d, names[1]: d}


def window_part(gray: np.ndarray, y0: float, y1: float, x0: float = 0.0, x1: float = 1.0) -> np.ndarray | None:
    """整格墨迹外框内按比例取一块窗口（高 y0–y1、宽 x0–x1，均占外框的比例）→ 灰度图（同其他部件图，交 `norm_part`／`choose_hog`）。
    不依赖自动缝：缝切歪时（如把上段笔画从中间切开）窗口仍稳定。无墨迹返回 None。"""
    ink = ink_of(gray)
    if not ink.any():
        return None
    ys, xs = np.where(ink)
    t, l = ys.min(), xs.min()
    h, w = ys.max() + 1 - t, xs.max() + 1 - l
    sub = np.full(ink.shape, 255, np.uint8)
    sl = (slice(t + int(y0 * h), t + int(y1 * h)), slice(l + int(x0 * w), l + int(x1 * w)))
    sub[sl] = np.where(ink[sl], 0, 255)
    return sub
