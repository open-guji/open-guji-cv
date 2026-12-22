"""字框质量模型（cellq）：看一个字框连同上下文，估「框里带进了别的墨／本字被切掉／吞了邻字／只是半个字」。

出口闸 `cut_gate.cell_quality`（缺省关）与离线扫描 `scripts/cellq_scan.py` 调它。规则判据 `cell_foreign.py` 管得住「邻字整笔越框」
与框线，但刻本字排得密时分不清「擦到一点」与「带进一截」，整块切错（并字、劈字）也看不出；这里用小 CNN 补。

- 输入（每格）：原图灰度里以字框为中心的一块，**分段线性**归一到 112×64——框内映到 64×40，框外上下各 0.5 格距映到 24 行、
  左右各 0.35 列宽映到 12 列；通道 0＝墨（0 纸 1 墨，按页级纸色／墨色拉伸），通道 1＝本列别的字框的掩码。另 6 个标量：
  格高÷格距、框宽÷列内正文框宽中位、是否夹注半格、是否列首、是否列尾、笔画宽÷本页正文笔画宽中位。
  进模型前页面先抹掉面积 < 30px 的墨点（网点底、污渍页）。
- 输出四个分（0–1）：`foreign` 越框带进的墨（邻字、版框线、界行）；`trunc` 本字笔画被框切在外面；`merge` 整块吞了邻字或
  两字并一格；`split` 只是半个字。训练目标＝sqrt(外来墨或缺失墨占框内墨的比例 ÷ 0.25)：0.5 约等于占 6%，0.8 约 16%。
- 训练：四书 cut-2e-frame bench 现行切法里「与金标格对得上、规则无旗」的干净格上合成扰动（把框扩进邻字／框线、切掉本字一截、
  在字内空白带劈开、吞邻字一块、并字、小注并格、画框线、把框放宽到空白里），加第一轮 186 张人标的单边约束。
  做法、数字与局限见 ai-team `domain/CV/A22/字框怀疑分-2026-11-30/字框质量模型.md`。
- **列级判官**（`col_feats`／`col_wrong_p`）：把一列各格的四个分与格高聚成 20 个特征，过一个逻辑回归，出「本列切错」的概率；
  出口闸落 `col_score`＝1−它（「本列切对」的概率，只用第二步内的特征，与识字、对位的融合归第四步）。系数按组校准，
  存 `models/<名>/col_<组>.json`（刻本组 `keben`：全唐文 046／050／053／054＋脉经 1／2 册共 7143 列、人钉切错列 201）。
- 权重 `models/<名>/model.pt`（目录名带版本，重训出 `_v2`，不动 `_v1`），走模型表按 sha 钉。要 torch；开关开着而缺 torch
  或缺权重时**报错**，不悄悄不算（同一册在两台机器上产物要一样）。
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from open_guji_cv.cv_root import cv_root

from .cell_foreign import page_threshold

H_IN, H_M, W_IN, W_M = 64, 24, 40, 12
OUT_H, OUT_W = H_IN + 2 * H_M, W_IN + 2 * W_M
HEADS = ("foreign", "trunc", "merge", "split")
#: 页级去噪点：小于这么多像素的连通域抹成纸色（同 `cell_foreign.MIN_CC` 的口径）
SPECK_AREA = 30
_NETS: dict[str, object] = {}


def model_path(name: str) -> Path:
    return cv_root() / "models" / name / "model.pt"


def calib_path(name: str, calib: str) -> Path:
    return cv_root() / "models" / name / f"col_{calib}.json"


def _registry_sha(rel: str) -> str:
    from ..core import model_pack
    for i in model_pack.load_registry():
        if i.get("path") == rel:
            return i.get("sha256") or ""
    return ""


def weight_sha(name: str) -> str:
    """模型表里这份权重的 sha256（没登记返回空串）。进 cut_gate 参数，权重一换产物就判过期。"""
    return _registry_sha(f"models/{name}/model.pt")


def calib_sha(name: str, calib: str) -> str:
    """模型表里列级判官系数表的 sha256（没登记返回空串）。同样进 cut_gate 参数。"""
    return _registry_sha(f"models/{name}/col_{calib}.json")


def unusable(name: str) -> str | None:
    """这台机器算不了的原因（一句人话）；能算返回 None。"""
    import importlib.util
    if importlib.util.find_spec("torch") is None:
        return "没装 torch"
    if not model_path(name).is_file():
        return f"缺权重 {model_path(name)}（guji model fetch）"
    return None


#: 列级判官的特征名，顺序同 `col_feats` 的返回；系数表里的 `feats` 必须与它（或 `COL_FEATS_V2`）逐项相同
COL_FEATS = ("top1", "top2", "top3", "sum3", "n5", "n7", "n9", "f_max", "f_sum", "t_max", "t_sum", "m_max", "m_sum",
             "s_max", "s_sum", "ln_n", "ln_sub", "hp_max", "hp_min", "hp_out")
#: v2 扩展特征（2026-12-21，针对文渊阁双行小注与单刀偏移）：补齐夹注半格高统计（原 `col_feats` 跳过夹注格）、
#: 相邻正文格高度非对称性 `adj_h_asym_max`（抓单刀偏进字身导致一矮一高）、首尾格最大高 `end_hp_max` 及夹注占比 `sub_frac`。
COL_FEATS_V2 = COL_FEATS + ("jz_hp_max", "jz_hp_min", "jz_hp_out", "adj_h_asym_max", "end_hp_max", "sub_frac")
#: **文渊阁列级判官特征**（2026-12-22，CV2；`models/cellq_v2/col_wenyuange.json`）。与 `COL_FEATS(_V2)` 的区别有两处：
#: ①格分取自**整格四边形**（row_segment 的 `quad_page`，含邻字墨）而不是 cell_shrink 之后的紧框——紧框把越界的邻字墨缩掉了，
#: 列级「一格最大分」在生产口径下 AUC 只有 0.78；四边形口径 0.88；②加列内字间线的判官分与线上墨量（`boundary_net` 小 CNN＋行墨）。
#: 只有 6 个特征：top1（本列单格最大分）、t_max（trunc 头最大）、s_max（split 头最大）、bn_min（字间线判官分最小，没有线记 1）、
#: bn_low5（字间线里判官分 <0.5 的比例）、ink_mean（字间线处行墨占比的均值）。依据与数字：ai-team domain/CV/A22/文渊阁切分质量模型-2026-12-22/。
COL_FEATS_W = ("top1", "t_max", "s_max", "bn_min", "bn_low5", "ink_mean")
BNET_DEFAULT = "boundary_net_shiji_v1"
_CALIBS: dict[tuple[str, str], dict | None] = {}


def col_feats(P: np.ndarray, S: np.ndarray) -> list[float]:
    """一列的特征。`P[n,4]`＝进了模型的各格四头分，`S[n,6]`＝这些格的标量（`S[:,0]` 格高÷格距，`S[:,2]` 是否夹注半格）。"""
    q = P.max(1)
    qs = np.sort(q)[::-1]

    def top(k: int) -> float:
        return float(qs[k]) if len(qs) > k else 0.0

    f = [top(0), top(1), top(2), float(np.log1p(q[q >= .3].sum())), float(np.log1p((q >= .5).sum())),
         float(np.log1p((q >= .7).sum())), float(np.log1p((q >= .9).sum()))]
    for h in range(4):
        f += [float(P[:, h].max()), float(np.log1p(P[:, h][P[:, h] >= .3].sum()))]
    sub = S[:, 2] > 0.5
    hp = S[~sub, 0] if (~sub).any() else np.array([1.0], np.float32)
    f += [float(np.log(len(q))), float(np.log1p(sub.sum())), float(min(3.0, hp.max())), float(hp.min()),
          float(np.mean((hp > 1.4) | (hp < .6)))]
    return f


def col_feats_v2(P: np.ndarray, S: np.ndarray) -> list[float]:
    """一列的 v2 特征（`COL_FEATS_V2`，在 `col_feats` 基础上补夹注格高、相邻正文格高差与首尾格高）。"""
    base = col_feats(P, S)
    sub = S[:, 2] > 0.5
    if sub.any():
        jhp = S[sub, 0]
        jz_max = float(min(3.0, jhp.max()))
        jz_min = float(jhp.min())
        jz_out = float(np.mean((jhp > 1.35) | (jhp < 0.45)))
    else:
        jz_max, jz_min, jz_out = 0.0, 1.0, 0.0
    body_hp = S[~sub, 0]
    adj_asym = float(min(2.0, np.abs(np.diff(body_hp)).max())) if len(body_hp) >= 2 else 0.0
    ends = (S[:, 3] > 0.5) | (S[:, 4] > 0.5)
    end_max = float(min(3.0, S[ends, 0].max())) if ends.any() else 0.0
    sub_frac = float(sub.mean()) if len(sub) else 0.0
    return base + [jz_max, jz_min, jz_out, adj_asym, end_max, sub_frac]


def col_feats_w(P: np.ndarray, S: np.ndarray, bn: np.ndarray, ink: np.ndarray) -> list[float]:
    """文渊阁列的 6 个特征（`COL_FEATS_W`）。`P[n,4]`＝进了模型的各格（四边形口径）四头分；`bn`／`ink`＝本列正文字间线的判官分与行墨占比。"""
    q = P.max(1)
    return [float(q.max()), float(P[:, 1].max()), float(P[:, 3].max()),
            float(bn.min()) if len(bn) else 1.0, float((bn < 0.5).mean()) if len(bn) else 0.0,
            float(ink.mean()) if len(ink) else 0.0]


def is_w_calib(calib: dict | None) -> bool:
    return calib is not None and tuple(calib.get("feats") or ()) == COL_FEATS_W


def load_calib(name: str, calib: str) -> dict | None:
    """列级判官系数表 `models/<name>/col_<calib>.json`；`calib` 为空或没有这份表返回 None（不出 col_score）。"""
    if not calib:
        return None
    key = (name, calib)
    if key not in _CALIBS:
        import json
        fp = calib_path(name, calib)
        d = json.loads(fp.read_text(encoding="utf-8")) if fp.is_file() else None
        if d is not None and tuple(d["feats"]) not in (COL_FEATS, COL_FEATS_V2, COL_FEATS_W):
            raise RuntimeError(f"{fp} 的特征表与 cell_quality.COL_FEATS / COL_FEATS_V2 / COL_FEATS_W 不符（系数表与代码不是一版）")
        _CALIBS[key] = d
    return _CALIBS[key]


def col_wrong_p(calib: dict, P: np.ndarray, S: np.ndarray) -> float:
    """本列切错的概率（0–1）；没有进了模型的格返回 0。"""
    if len(P) == 0:
        return 0.0
    if is_w_calib(calib):
        raise RuntimeError("COL_FEATS_W 系数表要用 `score_cols_w`（要字间线判官分与行墨，`col_wrong_p` 只收格分）")
    feats = col_feats_v2(P, S) if tuple(calib.get("feats") or ()) == COL_FEATS_V2 else col_feats(P, S)
    x = (np.asarray(feats, np.float64) - np.asarray(calib["mu"])) / np.asarray(calib["sd"])
    return float(1.0 / (1.0 + np.exp(-(float(x @ np.asarray(calib["w"])) + float(calib["b"])))))


def _net(n_scalar: int = 6, n_out: int = 4, c: int = 16):
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    def blk(i, o):
        return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(),
                             nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU())

    class Net(nn.Module):
        def __init__(s):
            super().__init__()
            s.b1, s.b2, s.b3, s.b4 = blk(2, c), blk(c, 2 * c), blk(2 * c, 4 * c), blk(4 * c, 4 * c)
            s.fc = nn.Sequential(nn.Linear(4 * c * 2 + n_scalar, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, n_out))

        def forward(s, x, sc):
            x = F.max_pool2d(s.b1(x), 2)
            x = F.max_pool2d(s.b2(x), 2)
            x = F.max_pool2d(s.b3(x), 2)
            x = s.b4(x)
            return s.fc(torch.cat([x.mean((2, 3)), x.amax((2, 3)), sc], 1))

    return Net()


def load(name: str):
    if name not in _NETS:
        why = unusable(name)
        if why:
            raise RuntimeError(f"cut_gate.cell_quality={name} 开着，但{why}：字框质量分算不了（关掉开关或装齐）")
        import torch
        torch.set_num_threads(1)
        m = _net()
        m.load_state_dict(torch.load(model_path(name), map_location="cpu", weights_only=True))
        m.eval()
        _NETS[name] = m
    return _NETS[name]


def page_levels(gray: np.ndarray) -> tuple[float, float]:
    """(纸色, 墨色)：页级分位数。黑白图就是 255／0。"""
    s = gray[::6, ::6]
    paper = float(np.percentile(s, 75))
    ink = float(np.percentile(s, 1))
    if paper - ink < 40:
        ink = max(0.0, paper - 120)
    return paper, ink


def clean_page(gray: np.ndarray, thr: int, paper: float, min_area: int = SPECK_AREA) -> np.ndarray:
    """二值后面积 < `min_area` 的连通域（连一圈浅灰边）抹成纸色。没有小墨点时原样返回。

    2026-12-15 提速：连通域改 `cv2.connectedComponentsWithStats`（8 邻接），膨胀改 `cv2.dilate`（十字核、
    界外当 0）——与原先 `ndimage.label(b, 3×3)`＋`ndimage.binary_dilation(m, iterations=1)`（缺省十字结构、
    border_value=0）得到的掩码逐像素相同（编号可以不同，按面积挑出的小连通域集合相同），整页快 3–4 倍。"""
    b = gray < thr
    n, lab, stats, _ = cv2.connectedComponentsWithStats(b.view(np.uint8), connectivity=8, ltype=cv2.CV_32S)
    if n <= 1:
        return gray
    small = stats[:, cv2.CC_STAT_AREA] < min_area
    small[0] = False
    if not small.any():
        return gray
    m = small[lab]
    m = cv2.dilate(m.view(np.uint8), _CROSS3).view(bool) & ~(b & ~m)
    out = gray.copy()
    out[m] = int(paper)
    return out


_CROSS3 = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))


def _axis_map(a0: float, a1: float, m: float, n_in: int, n_m: int) -> np.ndarray:
    """输出下标 → 原图坐标（分段线性）：[a0-m,a0)→n_m 格，[a0,a1)→n_in 格，[a1,a1+m)→n_m 格。取像素中心。"""
    o = np.empty(n_in + 2 * n_m, np.float32)
    k = (np.arange(n_m) + 0.5) / n_m
    o[:n_m] = a0 - m + k * m
    o[n_m:n_m + n_in] = a0 + (np.arange(n_in) + 0.5) / n_in * (a1 - a0)
    o[n_m + n_in:] = a1 + k * m
    return o - 0.5


def norm_crop(gray: np.ndarray, levels, box, others, period: float, wref: float) -> np.ndarray:
    """→ uint8 [2, OUT_H, OUT_W]。`box`、`others` 为左上原点整数框 [x0,y0,x1,y1)。"""
    x0, y0, x1, y1 = box
    mv, mh = 0.5 * period, 0.35 * wref
    ys = _axis_map(y0, y1, mv, H_IN, H_M)
    xs = _axis_map(x0, x1, mh, W_IN, W_M)
    H, W = gray.shape
    cy0, cy1 = int(np.floor(y0 - mv)) - 2, int(np.ceil(y1 + mv)) + 2
    cx0, cx1 = int(np.floor(x0 - mh)) - 2, int(np.ceil(x1 + mh)) + 2
    py0, px0 = max(0, -cy0), max(0, -cx0)
    py1, px1 = max(0, cy1 - H), max(0, cx1 - W)
    sub = gray[max(0, cy0):min(H, cy1), max(0, cx0):min(W, cx1)]
    paper, ink = levels
    if py0 or py1 or px0 or px1:
        sub = cv2.copyMakeBorder(sub, py0, py1, px0, px1, cv2.BORDER_CONSTANT, value=int(paper))
    sy = max(1.0, (y1 - y0) / H_IN)
    sx = max(1.0, (x1 - x0) / W_IN)
    if sy > 1.3 or sx > 1.3:          # 缩小前先模糊，近似面积平均
        sub = cv2.GaussianBlur(sub, (0, 0), sigmaX=max(0.01, 0.4 * sx), sigmaY=max(0.01, 0.4 * sy))
    mx, my = np.meshgrid(xs - cx0, ys - cy0)
    g = cv2.remap(sub, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR,
                  borderMode=cv2.BORDER_CONSTANT, borderValue=int(paper))
    v = np.clip((paper - g.astype(np.float32)) / max(1.0, paper - ink), 0, 1)
    out = np.zeros((2, OUT_H, OUT_W), np.uint8)
    out[0] = (v * 255).astype(np.uint8)
    yy, xx = ys + 0.5, xs + 0.5
    m = np.zeros((OUT_H, OUT_W), bool)
    for (a0, b0, a1, b1) in others:
        ry = (yy >= b0) & (yy < b1)
        rx = (xx >= a0) & (xx < a1)
        if ry.any() and rx.any():
            m |= ry[:, None] & rx[None, :]
    out[1] = m.astype(np.uint8) * 255
    return out


def stroke_w(binimg: np.ndarray, box) -> float:
    """框内墨的平均笔画宽（≈2·面积÷边界像素数）。没墨返回 0。"""
    x0, y0, x1, y1 = box
    s = binimg[max(0, y0):y1, max(0, x0):x1]
    a = int(s.sum())
    if a < 20:
        return 0.0
    p = np.pad(s, 1)
    inner = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return 2.0 * a / max(1, a - int(inner.sum()))


def page_inputs(gray: np.ndarray, cols: list[dict]) -> tuple[np.ndarray, np.ndarray, list[tuple[int, int]]]:
    """一页 → (X uint8 [n,2,112,64], S float32 [n,6], [(列下标, 列内下标)…])。

    `cols`：每列 `{"boxes": [左上原点整数框…], "subs": [夹注半格标记…], "period": 格距或 None}`，列内顺序任意。
    宽或高 < 6px 的框不进模型（分数记 0）。列里可带 `"skip": [bool…]`：标了的格不进模型、不进列特征（分数记 0），
    但仍算作别的格的邻框（人钉的格用：框是人定的、不收缩，不该由模型评）。
    列里可带 `"masks": [None 或 框高×框宽的布尔掩码…]`（`cell_foreign.seam_erase`）：带折线的格，缝另一侧的像素先抹成纸色
    再取图——模型看到的＝管线实际交给识字的字块，不把折线已经抠掉的邻字算进来（只影响本格自己的输入，邻格取图时不抹）。"""
    thr = page_threshold(gray)
    lev = page_levels(gray)
    gray = clean_page(gray, thr, lev[0])
    binimg = gray < thr
    if any(m is not None for c in cols for m in (c.get("masks") or [])):
        gray = gray.copy()              # 逐格临时抹、取完还原；别动调用方的原图
    sws = [stroke_w(binimg, b) for c in cols for b, s in zip(c["boxes"], c["subs"]) if not s]
    sws = [v for v in sws if v > 0]
    swref = float(np.median(sws)) if sws else 0.0
    X, S, idx = [], [], []
    for ci, c in enumerate(cols):
        boxes, subs = [tuple(int(v) for v in b) for b in c["boxes"]], list(c["subs"])
        if not boxes:
            continue
        order = sorted(range(len(boxes)), key=lambda i: (boxes[i][1], boxes[i][0]))
        ws = [boxes[i][2] - boxes[i][0] for i in order if not subs[i]] or [b[2] - b[0] for b in boxes]
        wref = float(np.median(ws))
        period = float(c.get("period") or 0) or float(np.median([b[3] - b[1] for b in boxes]))
        skip = list(c.get("skip") or [])
        masks = list(c.get("masks") or [])
        for k, i in enumerate(order):
            box = boxes[i]
            if box[3] - box[1] < 6 or box[2] - box[0] < 6 or (i < len(skip) and skip[i]):
                continue
            others = [boxes[j] for j in order if j != i]
            m = masks[i] if i < len(masks) else None
            if m is not None:
                y0, y1, x0, x1 = max(0, box[1]), min(gray.shape[0], box[3]), max(0, box[0]), min(gray.shape[1], box[2])
                m = m[y0 - box[1]:y1 - box[1], x0 - box[0]:x1 - box[0]] if m.shape == (box[3] - box[1], box[2] - box[0]) else None
            if m is not None:
                keep_g, keep_b = gray[y0:y1, x0:x1].copy(), binimg[y0:y1, x0:x1].copy()
                gray[y0:y1, x0:x1][m] = int(lev[0])
                binimg[y0:y1, x0:x1][m] = False
            sw = stroke_w(binimg, box)
            X.append(norm_crop(gray, lev, box, others, period, wref))
            S.append([(box[3] - box[1]) / max(1.0, period), (box[2] - box[0]) / max(1.0, wref), 1.0 if subs[i] else 0.0,
                      1.0 if k == 0 else 0.0, 1.0 if k == len(order) - 1 else 0.0,
                      min(3.0, sw / swref) if swref > 0 and sw > 0 else 1.0])
            idx.append((ci, i))
            if m is not None:
                gray[y0:y1, x0:x1], binimg[y0:y1, x0:x1] = keep_g, keep_b
    if not X:
        return np.zeros((0, 2, OUT_H, OUT_W), np.uint8), np.zeros((0, 6), np.float32), []
    return np.stack(X), np.asarray(S, np.float32), idx


def score_page(name: str, gray: np.ndarray, cols: list[dict], batch: int = 256,
               calib: dict | None = None) -> list[np.ndarray] | tuple[list[np.ndarray], list[float]]:
    """一页所有列一批进模型 → 每列一个 [格数, 4] 的分数数组（列序、格序同 `cols`；头的顺序见 `HEADS`）。
    给了 `calib`（`load_calib`）时返回 (分数, 每列「切错」概率)。"""
    net = load(name)              # 先过 unusable()：缺 torch／权重报清楚的错，不是裸 ModuleNotFoundError
    import torch
    X, S, idx = page_inputs(gray, cols)
    out = [np.zeros((len(c["boxes"]), len(HEADS)), np.float32) for c in cols]
    if not idx:
        return (out, [0.0] * len(cols)) if calib is not None else out
    ps = []
    with torch.no_grad():
        for i in range(0, len(X), batch):
            ps.append(torch.sigmoid(net(torch.from_numpy(X[i:i + batch]).float() / 255, torch.from_numpy(S[i:i + batch]))).numpy())
    P = np.concatenate(ps)
    for (ci, i), p in zip(idx, P):
        out[ci][i] = p
    if calib is None:
        return out
    rows: dict[int, list[int]] = {}
    for k, (ci, _i) in enumerate(idx):
        rows.setdefault(ci, []).append(k)
    return out, [col_wrong_p(calib, P[rows[ci]], S[rows[ci]]) if ci in rows else 0.0 for ci in range(len(cols))]


def w_unusable(calib: dict) -> str | None:
    """`COL_FEATS_W` 系数表还要字间线判官权重；这台机器算不了的原因（一句人话），能算返回 None。"""
    bnet = calib.get("bnet") or BNET_DEFAULT
    from ..impl.keben import boundary_net as BN
    if not BN.model_path(bnet).is_file():
        return f"缺字间线判官权重 {BN.model_path(bnet)}（guji model fetch）"
    return None


def w_line_inputs(gray: np.ndarray, boxes, subs, period: float, bnet: str) -> tuple[np.ndarray, np.ndarray]:
    """一列（左上原点整数框）里相邻两正文字格之间的线 → (判官分, 线处行墨占比)。夹注格参与的线不算。

    窗口＝本列文字带（各格左右界的中位）；行墨＝窗口内 <128 的像素占比、5 行平滑（同 `boundary_net` 的行墨）。"""
    from ..impl.keben import boundary_net as BN
    if len(boxes) < 2:
        return np.zeros(0), np.zeros(0)
    order = sorted(range(len(boxes)), key=lambda i: (boxes[i][1], boxes[i][0]))
    x0 = int(np.median([boxes[i][0] for i in order]))
    x1 = int(np.median([boxes[i][2] for i in order]))
    gcol = gray[:, max(0, x0):max(max(0, x0) + 1, x1)]
    sm = np.convolve((gcol < BN.INK_THRESHOLD).mean(axis=1), np.ones(5) / 5, mode="same")
    ys = [(boxes[a][3] + boxes[b][1]) / 2 for a, b in zip(order, order[1:]) if not (subs[a] or subs[b])]
    if not ys:
        return np.zeros(0), np.zeros(0)
    bn = BN.score(bnet, gcol, ys, period)
    ink = np.array([sm[int(min(len(sm) - 1, max(0, round(y))))] for y in ys])
    return bn, ink


def w_features(name: str, gray: np.ndarray, cols: list[dict], bnet: str = BNET_DEFAULT, batch: int = 256) -> list[list[float] | None]:
    """每列的 `COL_FEATS_W` 特征（训练系数表与出闸共用这一条路）。`cols` 同 `page_inputs`，但框是**整格四边形**的外接矩形
    （左上原点整数框），`period` 给页级格高（没给取本列框高中位）；没有进模型的格的列（含整列人钉）返回 None。"""
    import torch
    net = load(name)
    X, S, idx = page_inputs(gray, cols)
    out: list[list[float] | None] = [None] * len(cols)
    if not idx:
        return out
    ps = []
    with torch.no_grad():
        for i in range(0, len(X), batch):
            ps.append(torch.sigmoid(net(torch.from_numpy(X[i:i + batch]).float() / 255, torch.from_numpy(S[i:i + batch]))).numpy())
    P = np.concatenate(ps)
    rows: dict[int, list[int]] = {}
    for k, (ci, _i) in enumerate(idx):
        rows.setdefault(ci, []).append(k)
    for ci, ks in rows.items():
        c = cols[ci]
        boxes, subs = [tuple(int(v) for v in bx) for bx in c["boxes"]], list(c["subs"])
        period = float(c.get("period") or 0) or float(np.median([bx[3] - bx[1] for bx in boxes]))
        bn, ink = w_line_inputs(gray, boxes, subs, period, bnet)
        out[ci] = col_feats_w(P[ks], S[ks], bn, ink)
    return out


def score_cols_w(name: str, gray: np.ndarray, cols: list[dict], calib: dict) -> list[float | None]:
    """文渊阁列级判官：每列「切错」的概率（0–1）；输入同 `w_features`，没有特征的列返回 None。"""
    mu, sd, w = (np.asarray(calib[k], np.float64) for k in ("mu", "sd", "w"))
    out: list[float | None] = []
    for f in w_features(name, gray, cols, calib.get("bnet") or BNET_DEFAULT):
        if f is None:
            out.append(None)
            continue
        z = float(((np.asarray(f, np.float64) - mu) / sd) @ w) + float(calib["b"])
        out.append(float(1.0 / (1.0 + np.exp(-z))))
    return out
