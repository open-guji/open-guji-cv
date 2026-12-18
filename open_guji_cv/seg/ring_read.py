"""字头圈里的字（圈增、圈二…圈十七）：封闭词表读字，含上下叠写的两字（CV 接 KX 康熙字典殿本，2026-12-18）。

殿本康熙字典字头行的「圈」圈着一个符号：「增」（增收字）或笔画数（二、三…十、十一…十七；十一以上是「十」压在个位数上，
上下叠成一格，像「土」「圭」「壴」这类单字，所以通用识字会读成 士、亯、𠙐 等）。圈里**只可能**是这十几个形，用不着通用识字。

做法（模板匹配，无模型）：
1. 圈已被 `frame_detect` 抹掉的字块里，只留内切圆盘内的墨（去掉没抹净的圈弧），去碎点；
2. 取墨的外包框，等比缩放进 N×N，做高斯平滑；
3. 两路假设取优：①整形模板（单字：二…九、十、增，加叠写「十一」整形——细横压在十下，上下切不开）与整图等比相关；
   ②叠写「十＋个位数」：在墨的 30%–88% 高度处试切，上半与「十」、下半与个位数各按不等比缩放到 N×N 后相关，取最优切点；
   （「个位数＋十」＝二十、三十…词表可选，`allow_tens`）
4. 整形单字相关 ≥ 0.70 取整形；否则叠写相关 ≥ `min_score` 取叠写；都不到就不下结论（返回 None）。
模板是第 3 册圈格里已认对的字块的均值（`scripts/build_ring_templates.py` 生成 `ring_templates.npz`）；「一」是一条横，只用于叠写时的合成。

只给 `frame_detect.ring_read` 用；结果记在 `in_frame["ring"]`，不改字块、不改 char 的字。下游（导出）据它把一格拆成叠格
`.1/.2` 并写 annotation（guji-format 规范 02 §二、11）。笔画数是部外画还是总画由下游核，这里只读圈里写的数。
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

_N = 48
_DIGITS = "一二三四五六七八九"
_NUM = {c: i + 1 for i, c in enumerate(_DIGITS)}
_NUM["十"] = 10
_TMPL = Path(__file__).with_name("ring_templates.npz")
ZENG = "增"


@dataclass(frozen=True)
class RingRead:
    text: str                  # 圈内全文，如「十五」「增」「七」
    value: int | None          # 笔画数（十五＝15）；「增」为 None
    glyphs: tuple[str, ...]    # 自上而下的字，如 ('十', '五')；单字就一项
    score: float               # 最佳模板的相关系数
    margin: float              # 与次优模板的差（大＝有把握）；叠写的个位数常差不多（八／九、二／三），差 < 0.1 的下游应送人看
    alts: tuple[tuple[str, float], ...] = ()   # 备选 [(全文, 相关系数)]，含本项，按分降序，最多 4 个
    split: float | None = None  # 叠写（两字）时上下两字的分界，占字块高的比例（0–1，自上而下）；导出据此把一格切成 .1/.2 两框；单字为 None

    @property
    def stacked(self) -> bool:
        return len(self.glyphs) > 1


def _crop(a: np.ndarray):
    ys, xs = np.where(a)
    if len(ys) == 0:
        return None
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _fit(a: np.ndarray):
    """墨（bool）取外包框，等比缩放居中进 N×N（float32）。"""
    a = _crop(a)
    if a is None:
        return None
    h, w = a.shape
    s = _N / max(h, w)
    b = cv2.resize(a.astype(np.float32), (max(1, int(round(w * s))), max(1, int(round(h * s)))), interpolation=cv2.INTER_AREA)
    c = np.zeros((_N, _N), np.float32)
    y, x = (_N - b.shape[0]) // 2, (_N - b.shape[1]) // 2
    c[y:y + b.shape[0], x:x + b.shape[1]] = b
    return c


def _blur(c: np.ndarray) -> np.ndarray:
    return cv2.GaussianBlur(c, (0, 0), 1.8)


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    a = a - a.mean()
    b = b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else 0.0


def ring_ink(gray: np.ndarray, thr: int = 128, frac: float = 0.9, min_area: int = 12) -> np.ndarray:
    """字块灰度图 → 圈内的墨（bool）：只留内切椭圆（缩到 frac）里的墨，去掉面积 < min_area 的碎点。"""
    ink = gray < thr
    h, w = ink.shape
    yy, xx = np.mgrid[:h, :w]
    disc = ((xx - (w - 1) / 2) / (w / 2 * frac)) ** 2 + ((yy - (h - 1) / 2) / (h / 2 * frac)) ** 2 <= 1
    ink = ink & disc
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    out = np.zeros_like(ink)
    for i in range(1, n):
        if st[i, 4] >= min_area:
            out |= lab == i
    return out


@lru_cache(maxsize=1)
def _means() -> dict[str, np.ndarray]:
    z = np.load(_TMPL)
    return {k: z[k].astype(np.float32) / 255.0 for k in z.files}


def _free(a: np.ndarray):
    """墨（bool）取外包框，不等比缩放到 N×N 并平滑（叠写的上下半各自用）。"""
    a = _crop(a)
    if a is None:
        return None
    return _blur(cv2.resize(a.astype(np.float32), (_N, _N), interpolation=cv2.INTER_AREA))


@lru_cache(maxsize=1)
def _singles() -> tuple[tuple[str, tuple[str, ...], np.ndarray], ...]:
    """整形模板：[(全文, 自上而下的字, 平滑模板)]。「十一」「十二」…若模板里有就是叠写整形。"""
    out = []
    for k, v in _means().items():
        gl = (k,) if len(k) == 1 else tuple(k)
        out.append((k, gl, _blur(v)))
    return tuple(out)


@lru_cache(maxsize=1)
def _parts() -> dict[str, np.ndarray]:
    """叠写上下半用的不等比模板：十、二…九（单字均值裁外包框后拉成 N×N）。"""
    out = {}
    for k, v in _means().items():
        if len(k) == 1 and k != ZENG:
            f = _free(v > 0.35)
            if f is not None:
                out[k] = f
    return out


def _split_frac(ink: np.ndarray, r: float) -> float:
    """墨外包框内的比例 r（自上而下）→ 占整块高的比例。"""
    ys = np.where(ink.any(1))[0]
    if len(ys) == 0:
        return 0.5
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    return round((y0 + r * (y1 - y0)) / ink.shape[0], 4)


_SPLIT_DEFAULT = 0.55      # 整形模板（十一）与横带改读（十二、十三）没有试切点：十占上约 55%


def _best_pair(ink: np.ndarray, allow_tens: bool) -> tuple[float, tuple[str, str] | None, float, list[tuple[str, float]], float]:
    """叠写「十＋个位数」（allow_tens 时加「个位数＋十」）：试切、分别相关，返回 (最优分, (上字, 下字), 与次优个位数的差)。"""
    a = _crop(ink)
    parts = _parts()
    if a is None or "十" not in parts:
        return -1.0, None, 0.0, [], _SPLIT_DEFAULT
    hgt = a.shape[0]
    digits = [d for d in "二三四五六七八九" if d in parts]
    hyps = [("十", d) for d in digits] + ([(d, "十") for d in digits] if allow_tens else [])
    scores: dict[tuple[str, str], float] = {}
    best_r: dict[tuple[str, str], float] = {}
    for r in np.arange(0.30, 0.89, 0.02):
        y = int(round(hgt * r))
        if y < 4 or hgt - y < 4:
            continue
        t, b = _free(a[:y]), _free(a[y:])
        if t is None or b is None:
            continue
        for h in hyps:
            sc = (_corr(t, parts[h[0]]) + _corr(b, parts[h[1]])) / 2
            if sc > scores.get(h, -1.0):
                scores[h] = sc
                best_r[h] = float(r)
    if not scores:
        return -1.0, None, 0.0, [], _SPLIT_DEFAULT
    srt = sorted(scores.items(), key=lambda kv: -kv[1])
    return (srt[0][1], srt[0][0], srt[0][1] - (srt[1][1] if len(srt) > 1 else 0.0),
            [("".join(h), round(v, 4)) for h, v in srt[:4]], best_r[srt[0][0]])


def text_value(glyphs: tuple[str, ...]) -> int | None:
    """圈内各字（自上而下）→ 笔画数：十＝10，十＋x＝10＋x，x＋十＝10x，单个数字字＝本身；增或不认识的返回 None。"""
    if not glyphs or any(g not in _NUM for g in glyphs):
        return None
    if len(glyphs) == 1:
        return _NUM[glyphs[0]]
    a, b = glyphs
    if a == "十":
        return 10 + _NUM[b]
    if b == "十":
        return 10 * _NUM[a]
    return None


_SINGLE_OK = 0.70
_BANDS = {2: "十一", 3: "十二", 4: "十三"}


def _hbands(ink: np.ndarray, frac: float = 0.5, min_h: int = 3) -> int:
    """墨外包框内「横贯整宽一半以上」的横带数（连续 ≥ min_h 行算一带）：十（横）＋一／二／三的横＝2／3／4。"""
    a = _crop(ink)
    if a is None:
        return 0
    on = a.sum(1) / a.shape[1] >= frac
    n = run = 0
    for v in on:
        if v:
            run += 1
        else:
            n += run >= min_h
            run = 0
    return n + (run >= min_h)


def read_ring(gray: np.ndarray, min_score: float = 0.5, allow_tens: bool = False) -> RingRead | None:
    """读一个已抹圈的字块（灰度）里圈内的字；墨太少或没有够像的假设返回 None。"""
    if gray is None or getattr(gray, "size", 0) == 0:
        return None
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    ink = ring_ink(gray)
    if ink.sum() < 30:
        return None
    f = _fit(ink)
    if f is None:
        return None
    fb = _blur(f)
    sc = sorted(((_corr(fb, t), txt, gl) for txt, gl, t in _singles()), key=lambda x: -x[0])
    s1 = sc[0]
    margin1 = s1[0] - (sc[1][0] if len(sc) > 1 else 0.0)
    alts1 = tuple((t, round(v, 4)) for v, t, _ in sc[:4])
    res: RingRead | None = None
    if s1[0] >= _SINGLE_OK:
        res = RingRead(s1[1], text_value(s1[2]), s1[2], round(s1[0], 4), round(margin1, 4), alts1)
    else:
        s2, hyp, margin2, alts2, r2 = _best_pair(ink, allow_tens)
        if hyp is not None and s2 >= min_score and s2 > s1[0]:
            res = RingRead("".join(hyp), text_value(hyp), hyp, round(s2, 4), round(margin2, 4), tuple(alts2), _split_frac(ink, r2))
        elif s1[0] >= min_score:
            res = RingRead(s1[1], text_value(s1[2]), s1[2], round(s1[0], 4), round(margin1, 4), alts1)
    if res is not None and res.text in ("十一", "十二", "十三"):
        # 十压一／二／三：横画数最可靠（模板对「二」「三」分不开）；带数不在 2–4 的不改
        t = _BANDS.get(_hbands(ink))
        if t is not None and t != res.text:
            alts = ((t, res.score),) + tuple(a for a in res.alts if a[0] != t)
            res = RingRead(t, text_value(tuple(t)), tuple(t), res.score, res.margin, alts[:4], res.split)
    if res is not None and len(res.glyphs) > 1 and res.split is None:
        res = RingRead(res.text, res.value, res.glyphs, res.score, res.margin, res.alts, _split_frac(ink, _SPLIT_DEFAULT))
    return res
