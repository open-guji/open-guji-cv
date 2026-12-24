# -*- coding: utf-8 -*-
"""5a 字形比对基准（match_bench）：新图 × 字形库，按难例分档，另加受控扰动。

被测对象是生产的 Step5-a 比对栈：同一份 glyph.db、**这本书的 glyph_match 配置**（`--params-json`，bench 由
`open_guji_cv.eval.book_cfg` 从书层＋册层配置解析；不给才是 Step 默认）、同一套判决层规则与 `stages`、
按物理格留一（`exclude_id`）。2026-11-30 前这里写死 knn_k=10、不限额、不带 sim_model，量的不是各书现役 3a。查询集 = 三书人裁冻结分片
（open-guji-dataset `char-clustering/samples/00{4,5,6}-*-human`，每书约 3000 格），不另存图；
分档标注见 `glyph-match/bench/tiers-<分片>.jsonl`（本脚本 `--dump-tiers` 生成，只含实例号与特征）。

查询分两类（留一后）：
- **answerable**：留一后库里（刻本条目，含借库，不含字体域）还有别的同字刻例。答对 = same 档且字对，或候选首位对。
- **novel**：留一后库里没有这个字。正确行为是
  不判 same（弃权 / 另给候选）；判了 same 就是**误放**——比 answerable 判错更危险，单列。

难例分档（多标签，来自 64×64 归一图本身，规则见 `crop_flags`；分片自带的 `tier` 全是 clean，分不出）：
`offset` 笔画整体偏离格心、`edge` 墨贴边（疑截断）、`stain` 主体外有孤立墨点（污点／飞白）、
`heavy` / `thin` 本书墨比例最高 / 最低 10%、`clean` 都不是。另外按分片 `hard_pairs` 的字
（千干、十士…，己已巳与日曰已折叠）单列 `hard_pair`，体检标过的 `selfcheck_flag` 单列。

扰动（`--perturb`）：对一个分层子样本（只取 answerable，seed 固定）逐一施加受控扰动，量同一批
查询在扰动下的退化——`shift3/shift6` 平移、`rot4` 旋转、`scale` 缩放、`blot` 贴污块、
`speckle` 撒点、`dilate/erode` 笔画变粗变细、`blur` 模糊再二值、`cut` 一侧截掉。扰动加在
归一后的 64×64 上，近似切分偏移与污染进入匹配的样子（真实切分偏移要看 Step1-4，不在本基准里）。

指标（每书 × 每档 × 每扰动；己已巳、日曰折叠）：
- `cov`：answerable 里判 same 的占比；`prec`：same 里字对的占比；`recall`：same 且字对的占比；
- `rank1/rank5`：answerable 里候选（含 same 的字）首位／前五有金标字的占比；
- `novelFS`：novel 里判 same 的占比（越低越好）；其中认成的字与金标是有据同形异码的另列 `novel_false_same_variant_n`／
  `_pairs`（answerable 的 same 错格同理 `same_err_variant`），只报、不从总数里扣；
- 阈值无关：以首位候选分为置信度，`R@P.999`、`R@P.99`（精度达标时最大召回）与 `auroc`
  （首位字对 / 错的可分性）；
- `verdict` 为生产最终口径：匹配器 same ＋ 共识升档（缺省 0.99/0.03/≥3 例人裁，按留一）；
- 资源：每查询毫秒（中位 / p95）、平均精验对数 `n_verified`。

用法（云端沙箱，不碰正式 products）::

    python scripts/eval_match_bench.py \
        --book 004-siku-v2-human:<殿本 glyph.db> --book 005-shiji-human:<史記 glyph.db> \
        --book 006-qtw-human:<全唐文 glyph.db> --perturb --out bench.json

`--limit N` 每书只取前 N 个（试跑）；`--no-fold` 回旧口径。

库外模拟（`--openset`，2026-12-01，CV3 Q2）：自然的 novel 格每书只有几十到几百格，量不出「库里没有这个字时会不会被
形近字认走」。对每个 answerable 查询再跑一遍 `openset`：把金标字（按折叠组）在库里的刻例**整个摘掉后重新查库重判**
（只从候选里去掉真字的近似法两个方向都会错），判 same 即库外误认。报 `openset` 一节：总数、按「字头在库里的刻例数」
分桶（1–5 是真会库外的长尾字，作头条；高频字被摘掉是人造情形，单列）、按来路（匹配器直判／共识升档／近形升档）、
按是否异体同形（`_is_variant`：异体字表里有据的同形异码，相似度分不开，归库口径）、误认字对排行。
`stages`（书开了才有）里各小步自己查库的地方不受摘字头影响，开 `stages` 的书这一节略偏乐观。
"""

from __future__ import annotations

import argparse
import os
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval_fold import FOLD  # noqa: E402  己已巳、日曰图上分不开，按组折叠
from eval_fold import fold as fold_char  # noqa: E402
from open_guji_cv.clustering.confusable import NEVER_MATCH_FAMILIES  # noqa: E402
from open_guji_cv.clustering.near_shape import NearShapeConfig  # noqa: E402
from open_guji_cv.steps.glyph_match import (GlyphMatchParams, GlyphMatchStep,  # noqa: E402
                                            _FontTier, _keben_subset, borrowed_ids,
                                            human_confirmed_counts)
from open_guji_cv.steps.glyph_rules import StepState, decide  # noqa: E402

HARD_CHARS = frozenset(c for fam in NEVER_MATCH_FAMILIES for c in fam if c not in FOLD)
FLAGS = ("clean", "offset", "edge", "stain", "heavy", "thin")

# ---- 分档规则（常量集中放这，改了要重出 tiers 文件） ----
OFFSET_PX = 4.0        # 墨 bbox 中心离格心 ≥ 4px（64 格）
EDGE_PX = 3            # 墨离边 ≤ 3px（归一后常态留边 4–7px，≤3 是贴边）
SPECK_AREA = 15        # 孤立墨点面积上限
SPECK_FAR = 4.0        # 离主体（面积 ≥ 30 的连通块）至少 4px 才算孤立
SPECK_N = 1            # 至少 1 个才记 stain
INK_Q = 0.10           # heavy / thin = 本书墨比例最高 / 最低的 10%（各书笔画粗细不同，用本书分位）


def crop_flags(norm: np.ndarray) -> dict:
    """64×64 二值（1 = 墨）→ 分档特征与标签。"""
    ink = norm.astype(np.uint8)
    h, w = ink.shape
    ys, xs = np.nonzero(ink)
    if len(xs) == 0:
        return {"flags": [], "dx": 0.0, "dy": 0.0, "margin": 0, "n_speck": 0, "ink": 0.0}
    dx = (xs.min() + xs.max()) / 2 - (w - 1) / 2
    dy = (ys.min() + ys.max()) / 2 - (h - 1) / 2
    margin = int(min(xs.min(), w - 1 - xs.max(), ys.min(), h - 1 - ys.max()))
    ratio = float(ink.mean())
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    core = np.isin(lab, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 30])
    n_speck = 0
    if core.any():
        dist = cv2.distanceTransform((~core).astype(np.uint8), cv2.DIST_L2, 3)
        for i in range(1, n):
            if st[i, cv2.CC_STAT_AREA] <= SPECK_AREA and dist[lab == i].min() >= SPECK_FAR:
                n_speck += 1
    flags = []
    if max(abs(dx), abs(dy)) >= OFFSET_PX:
        flags.append("offset")
    if margin <= EDGE_PX:
        flags.append("edge")
    if n_speck >= SPECK_N:
        flags.append("stain")
    return {"flags": flags, "dx": round(float(dx), 1), "dy": round(float(dy), 1),
            "margin": margin, "n_speck": n_speck, "ink": round(ratio, 3)}


# ---- 受控扰动（输入输出都是 64×64 uint8，1 = 墨；rng 固定种子，逐查询可复现） ----
def _affine(a: np.ndarray, M: np.ndarray) -> np.ndarray:
    out = cv2.warpAffine(a * 255, M, a.shape[::-1], flags=cv2.INTER_LINEAR, borderValue=0)
    return (out >= 127).astype(np.uint8)


def _shift(px: int):
    def f(a, rng):
        ang = rng.uniform(0, 2 * np.pi)
        M = np.float32([[1, 0, round(px * np.cos(ang))], [0, 1, round(px * np.sin(ang))]])
        return _affine(a, M)
    return f


def _rot(a, rng):
    return _affine(a, cv2.getRotationMatrix2D((31.5, 31.5), float(rng.choice([-4, 4])), 1.0))


def _scale(a, rng):
    return _affine(a, cv2.getRotationMatrix2D((31.5, 31.5), 0, float(rng.choice([0.88, 1.12]))))


def _blot(a, rng):
    out = a.copy()
    for _ in range(int(rng.integers(1, 3))):
        cv2.circle(out, (int(rng.integers(8, 56)), int(rng.integers(8, 56))), int(rng.integers(3, 6)), 1, -1)
    return out


def _speckle(a, rng):
    out = a.copy()
    for _ in range(int(rng.integers(6, 12))):
        cv2.circle(out, (int(rng.integers(2, 62)), int(rng.integers(2, 62))), 1, 1, -1)
    return out


def _dilate(a, rng):
    return cv2.dilate(a, np.ones((3, 3), np.uint8))


def _erode(a, rng):
    return cv2.erode(a, np.ones((3, 3), np.uint8))


def _blur(a, rng):
    return (cv2.GaussianBlur(a.astype(np.float32), (0, 0), 1.6) > 0.35).astype(np.uint8)


def _cut(a, rng):
    out = a.copy()
    k = int(rng.integers(5, 9))   # 约 10%–15%
    side = int(rng.integers(0, 4))
    if side == 0:
        out[:, :k] = 0
    elif side == 1:
        out[:, -k:] = 0
    elif side == 2:
        out[:k] = 0
    else:
        out[-k:] = 0
    return out


PERTURB = {"shift3": _shift(3), "shift6": _shift(6), "rot4": _rot, "scale": _scale, "blot": _blot,
           "speckle": _speckle, "dilate": _dilate, "erode": _erode, "blur": _blur, "cut": _cut}


def _auroc(pos: list[float], neg: list[float]) -> float | None:
    if not pos or not neg:
        return None
    s = np.array(pos + neg)
    r = s.argsort().argsort() + 1.0
    for v in np.unique(s):          # 并列取平均秩
        m = s == v
        if m.sum() > 1:
            r[m] = r[m].mean()
    n1, n0 = len(pos), len(neg)
    return float((r[:n1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def _recall_at_p(conf: list[tuple[float, bool]], total: int, p_min: float) -> dict | None:
    """按置信度从高到低累计：精度 ≥ p_min 时最大的召回（对数 / total）。"""
    best = None
    ok = 0
    for i, (c, good) in enumerate(sorted(conf, key=lambda t: -t[0]), 1):
        ok += good
        if ok / i >= p_min:
            best = {"recall": round(ok / total, 4), "n": i, "gate": round(c, 4), "prec": round(ok / i, 4)}
    return best


# 同形异码（库里同一个形标成两个码位，图上看是同一个字）。来源：A23 11-05 L2 证人标定看图确认的殿本例
# （ai-team 字形领域/L2图一致证人标定 第四节）。徃/往、閒/間、捜/搜 只在基准高置信错例里见过，没看图确认，
# 先不收，等 A24 确认再加。
SAME_SHAPE = {"删": "刪", "槪": "概", "歩": "步", "黙": "默", "徳": "德", "黄": "黃", "苖": "苗"}
_FOLD_VARIANTS = False   # --fold-variants：评测时同形异码与语义异体表（VariantMap）也折叠


def _fold_all(c: str) -> str:
    c = fold_char(c)
    if _FOLD_VARIANTS:
        from open_guji_cv.clustering.variants import VariantMap
        c = SAME_SHAPE.get(c, c)
        c = _variant_map().semantic(c)
    return c


_VM = None


def _variant_map():
    global _VM
    if _VM is None:
        from open_guji_cv.clustering.variants import VariantMap
        _VM = VariantMap.load()
    return _VM


def fold_row(r: dict) -> dict:
    best: dict[str, float] = {}
    for c, v in r["cand"]:
        k = _fold_all(c)
        best[k] = max(best.get(k, 0.0), v)
    return {**r, "gold": _fold_all(r["gold"]),
            "char": _fold_all(r["char"]) if r["char"] else None,
            "cand": sorted(best.items(), key=lambda kv: -kv[1])}


def metrics(rows: list[dict]) -> dict:
    ans = [r for r in rows if r["answerable"]]
    nov = [r for r in rows if not r["answerable"]]
    out: dict = {"n": len(rows), "n_ans": len(ans), "n_novel": len(nov)}
    if ans:
        same = [r for r in ans if r["verdict"] == "same"]
        ok = [r for r in same if r["char"] == r["gold"]]
        out.update(same_cov=round(len(same) / len(ans), 4),
                   same_prec=round(len(ok) / len(same), 4) if same else None,
                   same_err=len(same) - len(ok), recall=round(len(ok) / len(ans), 4),
                   same_err_variant=sum(_is_variant(r["gold"], r["char"]) for r in same if r["char"] != r["gold"]),
                   rank1=round(sum(bool(r["cand"]) and r["cand"][0][0] == r["gold"] for r in ans) / len(ans), 4),
                   rank5=round(sum(r["gold"] in [c for c, _ in r["cand"][:5]] for r in ans) / len(ans), 4))
        conf = [(r["cand"][0][1], r["cand"][0][0] == r["gold"]) for r in ans if r["cand"]]
        out["auroc"] = _auroc([c for c, g in conf if g], [c for c, g in conf if not g])
        out["recall@P0.999"] = _recall_at_p(conf, len(ans), 0.999)
        out["recall@P0.99"] = _recall_at_p(conf, len(ans), 0.99)
    if nov:
        out["novel_false_same"] = round(sum(r["verdict"] == "same" for r in nov) / len(nov), 4)
        out["novel_false_same_n"] = sum(r["verdict"] == "same" for r in nov)
        # 只报不改计数（ZM 12-01）：误放里「认成的字与金标是有据的同形异码」（渺／𣺌 一类，相似度分不开，归库口径）单列
        var = [r for r in nov if r["verdict"] == "same" and _is_variant(r["gold"], r["char"])]
        out["novel_false_same_variant_n"] = len(var)
        out["novel_false_same_variant_pairs"] = sorted({f'{r["gold"]}→{r["char"]}' for r in var})
    ms = sorted(r["ms"] for r in rows)
    if ms:
        out["ms_p50"] = round(ms[len(ms) // 2], 1)
        out["ms_p95"] = round(ms[int(len(ms) * 0.95)], 1)
        out["n_verified_mean"] = round(float(np.mean([r["n_verified"] for r in rows])), 2)
    return out


def load_queries(shard: Path, limit: int | None) -> list[dict]:
    exp = json.loads((shard / "expected.json").read_text(encoding="utf-8"))
    inst = exp["instances"][:limit] if limit else exp["instances"]
    out = []
    for x in inst:
        img = cv2.imread(str(shard / x["crop"]), cv2.IMREAD_GRAYSCALE)
        norm = (img > 127).astype(np.uint8)
        f = crop_flags(norm)
        out.append({"id": x["instance_id"], "gold": x["char"], "norm": norm, "flags": f["flags"],
                    "feat": {k: f[k] for k in ("dx", "dy", "margin", "n_speck", "ink")},
                    "answerable": x.get("book_count", 2) > 1,   # 占位，跑前由 mark_answerable 按库改写
                    "hard": x["char"] in HARD_CHARS, "sc_flag": x.get("selfcheck_flag") or ""})
    ink = np.array([q["feat"]["ink"] for q in out])
    lo, hi = (np.quantile(ink, INK_Q), np.quantile(ink, 1 - INK_Q)) if len(out) else (0, 1)
    for q in out:
        r = q["feat"]["ink"]
        if r >= hi:
            q["flags"].append("heavy")
        if r <= lo:
            q["flags"].append("thin")
        if not q["flags"]:
            q["flags"] = ["clean"]
    return out


def apply_pair_map(qs: list[dict], path: str, use: str) -> list[dict]:
    """成对比较：只留 pair map 里 ok 的查询；`use=new` 时把归一图换成新字块（64×64 二值 png）。
    分档（flags）仍按原字块算，两遍同一批、同一分档，差别只来自字块来源。"""
    pm = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("ok") and r.get("path"):
                pm[r["id"]] = r["path"]
    out = []
    for q in qs:
        if q["id"] not in pm:
            continue
        if use == "new":
            img = cv2.imread(pm[q["id"]], cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            q = {**q, "norm": (img > 127).astype(np.uint8)}
        out.append(q)
    return out


class _LooCounts(dict):
    """共识升档要的人裁例数，按留一：查询自己是库里一例，首位字 == 金标时减 1。"""

    def __init__(self, counts: dict, gold: str):
        super().__init__(counts)
        self._gold = gold

    def get(self, k, d=0):
        return int(super().get(k, d) or 0) - (1 if k == self._gold else 0)


def run_matcher(rt: dict, q: dict, norm: np.ndarray, variant: str) -> dict:
    """一格按产线口径判：匹配器 → 判决层规则（`glyph_rules.decide`：借库降档、共识升档、近形升档）→ `stages`（书开了才有）。
    与 `GlyphMatchStep.run_page` 同一套函数、同一份书参数；人裁例数按留一。字块用分片冻结的归一图（不再过一遍归一）。"""
    p, matcher = rt["params"], rt["matcher"]
    t0 = time.perf_counter()
    m = matcher.match(norm, exclude_id=(q["id"] if p.exclude_self else None))
    st = StepState(params=p, confirmed=_LooCounts(rt["confirmed"], q["gold"]), borrowed=rt["borrowed"],
                   near_shape_cfg=rt["near_shape_cfg"])
    d = decide(m, st)
    verdict, char, via, guard, cands = d.verdict, d.char, d.via, m.guard, m.candidates
    if rt["stages"] is not None:
        so = rt["stages"].apply(verdict, m, norm, (norm * 255).astype(np.uint8), q["id"], q["id"] if p.exclude_self else None)
        if so.candidates is not None:
            cands = so.candidates
        if so.verdict is not None:
            verdict, guard = so.verdict, so.guard
            char, via = (so.char, so.via) if so.verdict == "same" else (None, via)
    os_ev = None
    if rt.get("open_set") is not None:
        verdict, os_guard, char, cands, os_ev = rt["open_set"].settle(verdict, char, d.cov, cands, norm, p.max_candidates,
                                                                      absent=q.get("absent"))
        guard = os_guard or guard
    ms = (time.perf_counter() - t0) * 1000
    cand = [(c, round(float(v), 4)) for c, v in cands[:5]]
    if verdict == "same" and char and not any(c == char for c, _ in cand):
        cand = [(char, round(float(d.cov), 4))] + cand
    return {"id": q["id"], "variant": variant, "gold": q["gold"], "flags": q["flags"],
            "answerable": q["answerable"], "hard": q["hard"], "sc_flag": q["sc_flag"],
            "verdict": verdict, "char": char, "guard": guard, "via": via, "cov": round(float(d.cov), 4),
            "n_verified": m.n_verified, "ms": round(ms, 2), "cand": cand, **({"open_set": os_ev} if os_ev else {})}


class _HoldOut:
    """库外模拟：`with hold.char(字)` 期间，匹配器（整库与刻本子库）留一时把这个字（折叠组）的刻例一并排除。

    靠包一层 `_same_cell_rows`（留一用的「同一物理格的行」）：匹配器按它返回的行号从粗排与精验里排除。"""

    def __init__(self, matcher):
        ms = [getattr(matcher, "_full", matcher)]
        sub = getattr(matcher, "_sub", None)
        if sub is not None and sub is not ms[0]:
            ms.append(sub)
        self._ms, self._extra = [], {}
        for m in ms:
            by: dict[str, set[int]] = {}
            for j, c in enumerate(m._chars):
                by.setdefault(fold_char(c), set()).add(j)
            orig = m._same_cell_rows
            m._same_cell_rows = (lambda cid, o=orig, k=id(m): set(o(cid)) | self._extra.get(k, set()))
            self._ms.append((m, by))

    def char(self, ch: str):
        import contextlib

        @contextlib.contextmanager
        def cm():
            k = fold_char(ch)
            for m, by in self._ms:
                self._extra[id(m)] = by.get(k, set())
            try:
                yield
            finally:
                self._extra.clear()
        return cm()


_HZ = None


def _is_variant(a: str, b: str) -> bool:
    """a、b 是不是有据的异体同形（同形异码）：异体字表（yitizi／Unihan）记 variant，或构件库判同构件（related）。

    只有 zi／twedu／hydzd 一类来源记 variant 的不算（宇字、太大、兩雨 都在里面）。汉字库打不开时一律 False。"""
    global _HZ
    if _HZ is None:
        try:
            from open_guji_cv.hanzi.db import shared
            _HZ = shared()
        except Exception:   # noqa: BLE001
            _HZ = False
    if not _HZ or not a or not b:
        return False
    try:
        es = _HZ.family(a).get(b, []) + _HZ.family(b).get(a, [])
    except Exception:   # noqa: BLE001
        return False
    return any((e.rel == "variant" and (e.src == "yitizi" or e.src.startswith("unihan")))
               or (e.rel == "related" and e.src.startswith("charcomp")) for e in es)


OPENSET_BUCKETS = (("1-5", 1, 5), ("6-20", 6, 20), ("21+", 21, 10 ** 9))


def openset_metrics(rows: list[dict]) -> dict:
    """`openset` 遍（未折叠的行）：库外误认总数与分桶。`rows` 须带 `lib_n`（摘字头前库里的同字刻例数）。"""
    def part(xs):
        fa = [r for r in xs if r["verdict"] == "same"]
        var = sum(_is_variant(r["gold"], r["char"]) for r in fa)
        return {"n": len(xs), "false_same_n": len(fa), "false_same": round(len(fa) / len(xs), 4) if xs else None,
                "variant_n": var, "other_n": len(fa) - var}
    out = part(rows)
    out["by_lib_n"] = {name: part([r for r in rows if lo <= r.get("lib_n", 0) <= hi]) for name, lo, hi in OPENSET_BUCKETS}
    out["no_hard"] = part([r for r in rows if not r["hard"]])
    via: dict[str, int] = {}
    pairs: dict[str, int] = {}
    for r in rows:
        if r["verdict"] == "same":
            k = (r.get("via") or "matcher").split(":")[0]
            via[k] = via.get(k, 0) + 1
            pk = f'{r["gold"]}→{r["char"]}'
            pairs[pk] = pairs.get(pk, 0) + 1
    out["by_via"] = dict(sorted(via.items(), key=lambda kv: -kv[1]))
    out["pairs"] = [{"pair": k, "n": n, "variant": _is_variant(*k.split("→"))}
                    for k, n in sorted(pairs.items(), key=lambda kv: -kv[1])[:60]]
    return out


def mark_answerable(matcher, qs: list[dict]) -> None:
    """留一后库里（刻本条目，含借来的，不含 font: 字体域）还有没有金标字：有 = answerable。

    只看分片自带的 `book_count`（本书自有刻例数）不够：史記、全唐文借了别书的库，本书只有
    1 条的字，借库里可能有，判 same 就是对的，不能算 novel。"""
    full = getattr(matcher, "_full", matcher)
    cnt: dict[str, int] = {}
    for iid, ch in zip(full._ids, full._chars):
        if not str(iid).startswith("font:"):
            k = fold_char(ch)
            cnt[k] = cnt.get(k, 0) + 1
    for q in qs:
        k = fold_char(q["gold"])
        selfn = sum(fold_char(full._chars[j]) == k and not str(full._ids[j]).startswith("font:")
                    for j in full._same_cell_rows(q["id"]))
        q["lib_n"] = cnt.get(k, 0) - selfn
        q["answerable"] = q["lib_n"] > 0


def build_runtime(db: str, kv: dict | None = None) -> tuple[dict, int]:
    """产线那一套：`kv`＝这本书 glyph_match 的显式参数（bench 经 `eval.book_cfg` 从书层＋册层配置取；None／空＝Step 默认），
    字形库路径是资源、由调用方给。返回（运行时 {params, matcher, stages, confirmed, borrowed, near_shape_cfg}, 库条数）。"""
    p = GlyphMatchParams(**{**(kv or {}), "db_path": db})
    step = GlyphMatchStep()
    full = step._matcher(p)
    stages = step._stages(full, p) if p.stages else None
    tier = _FontTier.rule(p.font_tier)
    matcher = _FontTier(full, _keben_subset(full), tier) if tier is not None else full
    from open_guji_cv.eval.physical_cell import build_u_hooks, widen_self_exclusion
    hooks = build_u_hooks(db) if os.environ.get("GUJI_SELF_EXCL_U") == "1" else {}     # 另列一组：再按 u 摘自己（评测实验开关，缺省关）
    widen_self_exclusion(matcher, u_of=hooks.get("u_of"), inst_u=hooks.get("inst_u"))   # 留一摘自己改按物理格（坐标并集；产线匹配不动）。2026-12-23
    if p.consensus_min_confirmed <= 0:
        confirmed = {}
    elif p.consensus_count == "human":
        confirmed = human_confirmed_counts(p.db_path)
    else:
        confirmed = human_confirmed_counts(p.db_path, p.consensus_count)
    rt = {"params": p, "matcher": matcher, "stages": stages, "confirmed": confirmed,
          "borrowed": borrowed_ids(p.db_path) if p.borrow_fingerprint else frozenset(),
          "near_shape_cfg": NearShapeConfig.from_any(p.near_shape),
          "open_set": step._open_set(full, p) if p.open_set else None}
    return rt, len(full)


def build_matcher(db: str, kv: dict | None = None):
    """老调用（analyze_match_*.py）：只要匹配器。"""
    rt, n = build_runtime(db, kv)
    return rt["matcher"], n


def report_for(rows: list[dict], fold: bool) -> dict:
    raw = rows
    rows = [fold_row(r) for r in rows] if fold else rows
    base = [r for r in rows if r["variant"] == "orig"]
    clean_pop = [r for r in base if not r["hard"] and not r["sc_flag"]]
    rep: dict = {"headline": metrics(clean_pop), "all": metrics(base)}
    rep["by_flag"] = {f: metrics([r for r in clean_pop if f in r["flags"]]) for f in FLAGS}
    rep["hard_pair"] = metrics([r for r in base if r["hard"] and not r["sc_flag"]])
    rep["selfcheck_flagged"] = metrics([r for r in base if r["sc_flag"]])
    pert = {}
    ops = [r for r in raw if r["variant"] == "openset"]   # 不折叠：异体判定要原码位
    if ops:
        rep["openset"] = openset_metrics(ops)
    for v in sorted({r["variant"] for r in rows} - {"orig", "openset"}):
        pr = [r for r in rows if r["variant"] == v]
        ids = {r["id"] for r in pr}
        pert[v] = {"perturbed": metrics(pr),
                   "orig_same_queries": metrics([r for r in clean_pop if r["id"] in ids])}
    if pert:
        rep["perturb"] = pert
    rep["same_errors"] = [{"id": r["id"], "gold": r["gold"], "claim": r["char"], "cov": r["cov"],
                           "flags": r["flags"]}
                          for r in clean_pop if r["verdict"] == "same" and r["char"] != r["gold"]][:60]
    return rep


def _fmt(x, pct=True):
    if x is None:
        return "     - "
    return f"{x * 100:7.2f}" if pct else f"{x:7.3f}"


def print_report(shard: str, rep: dict) -> None:
    h = rep["headline"]
    print(f"\n=== {shard}  头条 n={h['n']}（answerable {h['n_ans']} / novel {h['n_novel']}；不含 hard_pair、体检标记）")
    print(f'{"档":<14}{"n":>5}{"cov":>7}{"prec":>7}{"recall":>7}{"rank1":>7}{"rank5":>7}{"auroc":>7}'
          f'{"R@P.999":>8}{"R@P.99":>8}{"novelFS":>8}{"ms50":>6}')

    def line(name, m):
        r999 = (m.get("recall@P0.999") or {}).get("recall")
        r99 = (m.get("recall@P0.99") or {}).get("recall")
        print(f'{name:<14}{m["n"]:>5}{_fmt(m.get("same_cov"))}{_fmt(m.get("same_prec"))}{_fmt(m.get("recall"))}'
              f'{_fmt(m.get("rank1"))}{_fmt(m.get("rank5"))}{_fmt(m.get("auroc"), False)}'
              f'{_fmt(r999):>8}{_fmt(r99):>8}{_fmt(m.get("novel_false_same")):>8}{m.get("ms_p50", 0):>6}')
    line("头条", h)
    for f in FLAGS:
        if rep["by_flag"][f]["n"]:
            line(f, rep["by_flag"][f])
    line("hard_pair", rep["hard_pair"])
    if rep["selfcheck_flagged"]["n"]:
        line("体检标记", rep["selfcheck_flagged"])
    for v, d in rep.get("perturb", {}).items():
        line(f"扰动·{v}", d["perturbed"])
        line("  (同批原图)", d["orig_same_queries"])
    if (o := rep.get("openset")):
        print(f'库外模拟（摘字头重查库）：{o["n"]} 格，误认 {o["false_same_n"]}（{_fmt(o["false_same"]).strip()}%；'
              f'异体同形 {o["variant_n"]}、其余 {o["other_n"]}）；来路 {o["by_via"]}')
        for name, b in o["by_lib_n"].items():
            print(f'  字头库内刻例 {name:<5} {b["n"]:>5} 格，误认 {b["false_same_n"]:>4}（异体同形 {b["variant_n"]}、其余 {b["other_n"]}）')
        print("  字对：" + " ".join(f'{x["pair"]}{x["n"]}{"(异)" if x["variant"] else ""}' for x in o["pairs"][:20]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", action="append", required=True, help="<分片>[:<glyph.db>]，可重复；不给 db 按 GUJI_GLYPH_DB / GUJI_WORKSPACE 解析")
    ap.add_argument("--dataset", default="../open-guji-dataset/char-clustering")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--perturb", action="store_true", help="加受控扰动子集")
    ap.add_argument("--perturb-n", type=int, default=300, help="每书扰动子样本数（answerable，抽样）")
    ap.add_argument("--perturb-only", default=None, help="逗号分隔，只跑这几种扰动")
    ap.add_argument("--openset", action="store_true",
                    help="库外模拟：每个 answerable 查询再跑一遍，把金标字整个字头从库里摘掉后重查库重判（见模块头）")
    ap.add_argument("--no-fold", action="store_true")
    ap.add_argument("--fold-variants", action="store_true",
                    help="评测再折叠同形异码（SAME_SHAPE）与语义异体表；头条另给「严格口径」不变")
    ap.add_argument("--dump-tiers", default=None, help="分档标注写到这个目录：tiers-<分片>.jsonl")
    ap.add_argument("--rows", default=None, help="逐查询结果写到 <前缀>.<分片>.jsonl")
    ap.add_argument("--params-json", default=None,
                    help="这本书 glyph_match 的显式参数（JSON 文件；bench 由 eval.book_cfg 从书层＋册层配置解析）。不给＝Step 默认")
    ap.add_argument("--params", default=None, help="再叠一层运行覆盖（JSON 字符串，如 '{\"knn_k\": 10}'；A/B 用）")
    ap.add_argument("--config-src", default="step-default", help="配置来源说明，原样记进报告")
    ap.add_argument("--pair-map", default=None,
                    help="成对比较（换图源核查）：jsonl，每行 {id, ok, path}；只留 ok 的查询，金标、分档、留一 id 不变")
    ap.add_argument("--pair-use", choices=("old", "new"), default="new",
                    help="--pair-map 时用哪份字块：old＝分片原字块（A 遍），new＝path 指的新字块（B 遍）")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    global _FOLD_VARIANTS
    _FOLD_VARIANTS = a.fold_variants
    samples = Path(a.dataset) / "samples"
    kinds = a.perturb_only.split(",") if a.perturb_only else list(PERTURB)
    kv = json.loads(Path(a.params_json).read_text(encoding="utf-8")) if a.params_json else {}
    kv.update(json.loads(a.params) if a.params else {})
    report: dict = {"protocol": {"config_src": a.config_src if (a.params_json or a.params) else "step-default", "glyph_match": kv,
                                 "fold": not a.no_fold, "perturb": kinds if a.perturb else [], "perturb_n": a.perturb_n,
                                 "openset": bool(a.openset)}}
    for spec in a.book:
        shard, _, db = spec.partition(":")   # 缺 db = 留空，按 GUJI_GLYPH_DB / GUJI_WORKSPACE 解析（登记表用这个）
        qs = load_queries(samples / shard, a.limit)
        if a.pair_map:
            qs = apply_pair_map(qs, a.pair_map, a.pair_use)
        if a.dump_tiers:
            Path(a.dump_tiers).mkdir(parents=True, exist_ok=True)
            with open(Path(a.dump_tiers) / f"tiers-{shard}.jsonl", "w", encoding="utf-8") as f:
                for q in qs:
                    f.write(json.dumps({"id": q["id"], "flags": q["flags"], **q["feat"]}, ensure_ascii=False) + "\n")
        rt, nlib = build_runtime(db, kv)
        mark_answerable(rt["matcher"], qs)
        print(f"[{shard}] 库 {nlib} 条，查询 {len(qs)}（answerable {sum(q['answerable'] for q in qs)}）", flush=True)
        rows, t0 = [], time.time()
        for i, q in enumerate(qs):
            rows.append(run_matcher(rt, q, q["norm"], "orig"))
            if (i + 1) % 500 == 0:
                print(f"  {i + 1}/{len(qs)}  {time.time() - t0:.0f}s", flush=True)
        if a.perturb:
            ans = [q for q in qs if q["answerable"] and not q["hard"] and not q["sc_flag"]]
            pick = sorted(np.random.default_rng(7).permutation(len(ans))[: a.perturb_n])
            sub = [ans[i] for i in pick]
            for k, name in enumerate(kinds):
                rng = np.random.default_rng(11 + k)
                for q in sub:
                    rows.append(run_matcher(rt, q, PERTURB[name](q["norm"], rng), name))
                print(f"  扰动 {name}: {len(sub)} 条  {time.time() - t0:.0f}s", flush=True)
        if a.openset:
            hold = _HoldOut(rt["matcher"])
            sub = [q for q in qs if q["answerable"] and not q["sc_flag"]]
            for i, q in enumerate(sub):
                with hold.char(q["gold"]):
                    r = run_matcher(rt, {**q, "absent": q["gold"]}, q["norm"], "openset")
                rows.append({**r, "answerable": False, "lib_n": q["lib_n"]})
                if (i + 1) % 500 == 0:
                    print(f"  库外模拟 {i + 1}/{len(sub)}  {time.time() - t0:.0f}s", flush=True)
        if a.rows:
            with open(f"{a.rows}.{shard}.jsonl", "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
        rep = report_for(rows, not a.no_fold)
        report[shard] = rep
        print_report(shard, rep)
    if a.out:
        Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n→ {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
