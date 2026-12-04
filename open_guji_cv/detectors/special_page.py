"""写本特殊版式页探测（表页／目录职名页），CV1 2026-12-04。

只读原图灰度＋第一步 `borders`，纯函数，**不进任何 Step、不进指纹**：给「建议册配置 page_kinds」和 bench 用。
研究计划 ai-team `domain/CV/CV1/写本特殊版式页自动页型-研究计划-2026-12-04.md`。

判据（汉书 694 页银标上定的，阈值不过拟合到单页，见 `eval/special_page_bench.py`）：
- 表页（table）：版框内长横线 ≥ ``TABLE_HL_MIN`` 条（行占比 ≥ ``HL_ROW_FRAC``，上下各让 6%，纵向 ±2px 膨胀合并斜线）。正文页横线恒 0。
- 目录／职名页（roster）：每个列带都有墨（不是空栏）、但墨伸到列高 90% 的列 ≤ ``ROSTER_FULL_MAX`` 条，
  且各列墨尾平均位置 < ``ROSTER_MEAN_END``。卷末少字页空栏多，不满足「每列都有墨」。
"""
from __future__ import annotations
import numpy as np

TABLE_HL_MIN = 3
HL_ROW_FRAC = 0.18   # 行内最长连续墨段占内宽比例（汉书 0.15–0.20 都满分，0.25 起漏表页）
ROSTER_FULL_MAX = 1
ROSTER_MEAN_END = 0.7
_COL_INSET = 30
_COL_DENS = 0.08


def _binarize(gray: np.ndarray) -> np.ndarray:
    lo = np.percentile(gray, 25)
    return gray < min(160.0, lo + (float(gray.max()) - lo) * 0.5)


def _longest_run(m: np.ndarray) -> np.ndarray:
    """每行最长连续 True 段长度（横线是连续长墨，正文行的墨被字缝断开）。"""
    pad = np.zeros((m.shape[0], 1), dtype=np.int8)
    d = np.diff(np.concatenate([pad, m.astype(np.int8), pad], axis=1), axis=1)
    out = np.zeros(m.shape[0])
    for i in range(m.shape[0]):
        st = np.where(d[i] == 1)[0]
        if len(st):
            en = np.where(d[i] == -1)[0]
            out[i] = (en - st).max()
    return out


def page_features(gray: np.ndarray, top_y: float, bottom_y: float, vline_x: list[float]) -> dict | None:
    """``vline_x``：各界行在原图的 x（左原点）。不足 3 条或框高 <500px 返回 None。"""
    H, W = gray.shape
    xs = sorted(int(x) for x in vline_x if 0 < x < W)
    t, bt = int(top_y), int(bottom_y)
    h = bt - t
    if len(xs) < 3 or h < 500:
        return None
    ink = _binarize(gray)
    reg = ink[t + int(.06 * h):bt - int(.06 * h), xs[0] + 8:xs[-1] - 8]
    rf = _longest_run(reg) / max(1, reg.shape[1])
    k = np.maximum.reduce([np.roll(rf, s) for s in range(-2, 3)])
    hl, run = 0, False
    for r in k >= HL_ROW_FRAC:
        if r and not run:
            hl += 1
        run = bool(r)
    ends = []
    for i in range(len(xs) - 1):
        band = ink[t + int(.04 * h):bt - int(.04 * h), xs[i] + _COL_INSET:xs[i + 1] - _COL_INSET]
        if band.shape[1] < 20:
            continue
        idx = np.where(band.mean(1) > _COL_DENS)[0]
        ends.append(idx.max() / band.shape[0] if len(idx) else 0.0)
    e = np.array(ends) if ends else np.zeros(1)
    return {"hl": hl, "n_cols": len(ends), "n_filled": int((e > 0).sum()), "n_full": int((e > 0.9).sum()),
            "mean_end": float(e.mean()), "ink": float(reg.mean())}


def classify_special(f: dict | None) -> str:
    """'table' | 'roster' | 'body'（body＝没认出特殊，不是确认正文）。"""
    if not f:
        return "body"
    if f["hl"] >= TABLE_HL_MIN:
        return "table"
    if f["n_cols"] and f["n_filled"] >= f["n_cols"] and f["n_full"] <= ROSTER_FULL_MAX and f["mean_end"] < ROSTER_MEAN_END:
        return "roster"
    return "body"
