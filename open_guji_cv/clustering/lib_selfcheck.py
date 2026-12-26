"""字形库自检 `3-lib-selfcheck`：在一个书库里找标错、放错图的刻例（离线模块，不是管线 Step，不进任何 `code_deps`）。

三块，都只吃向量（`Lib`），不碰中心库、不写库：

- **检测算法**（`DETECTORS`）：统一接口 `f(Feats) -> 分数数组`，分越高越可疑；送审按分从高到低取。
- **注入集**（`inject`）：往库里注入已知错，量算法查得出多少，不用人标。四类：
  `swap` 同列上下邻格互换标签（回库错位）、`near` 改成同组形近字、`variant` 改成同组异体码、`half` 图只留半边（切坏）。
  日曰、己已巳组内互像不算错：不注、不算。
- **记分**（`score_injection`）：送审预算＝注入数时查出的比例，按错类、按本字例数（1／2／3–9／10+）分开报。

bench 接口在 `eval/benches/lib_selfcheck.py`（`guji bench run lib-selfcheck`）。
"""
from __future__ import annotations

import collections
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

TYPES = ("swap", "near", "variant", "half")
BUCKETS = ("1", "2", "3-9", "10+")
#: 组内互像不算错（Sheldon 2026-11-28）
FOLD = (frozenset("日曰"), frozenset("己已巳"))
EXCL_GROUPS = ("ry", "jys")
K = 5


def folded(a: str, b: str) -> bool:
    return any(a in f and b in f for f in FOLD)


def bucket(k: int) -> str:
    return "1" if k <= 1 else "2" if k == 2 else "3-9" if k < 10 else "10+"


@dataclass
class Lib:
    """一个书库的刻例：`Z` 是 L2 归一的向量，逐行对应 `ids`／`labs`。`patch(i)` 取第 i 例字图（半字图注入用）。"""
    ids: list
    labs: list
    Z: np.ndarray
    prov: list = field(default_factory=list)
    patch: Callable[[int], np.ndarray] | None = None

    def __len__(self):
        return len(self.ids)


def _unit(Z):
    Z = np.asarray(Z, np.float32)
    return Z / (np.linalg.norm(Z, axis=1, keepdims=True) + 1e-9)


class EmbedUnavailable(RuntimeError):
    """向量嵌不出来（CNN 权重没取到时 `CnnCandidates.embed` 静默返回 0 行，不抛错）。"""


def require_cnn() -> Callable[[list], np.ndarray]:
    """取共用 CNN 的 `embed`；权重不可用就报错并写明怎么办。依赖：`glyph_cnn_r5` checkpoint（`cnn_candidates.DEFAULT_CKPT`，
    `guji model fetch` 取）。"""
    from .cnn_candidates import shared
    c = shared()
    if not c._ensure():
        raise EmbedUnavailable("CNN 权重不可用（cnn_candidates.DEFAULT_CKPT 没取到或 torch 没装）：先 guji model fetch，"
                               "并确认 python -c 'import torch' 能过；不能带着空向量出清单")
    return c.embed


def load_font() -> tuple:
    """字体模板（emb 包，现役规格）：`(矩阵, {字: 行号})`。本机没有就报错并写明 `--font 0` 的代价。"""
    from .emb_pack import load_current
    pk = load_current(download=False)
    if pk is None:
        raise EmbedUnavailable("本机没有现役规格的字体模板 emb 包：先 guji model fetch；实在没有可加 --font 0（不用字体模板，pair/font 算法不可用，查全会降）")
    return pk.mat, pk.index


def load_lib(db: str | Path, embed: Callable[[list], np.ndarray], cache: Path | None = None) -> Lib:
    """读 glyph.db 里本书自己的刻例（不含字体、借库）并嵌入。`embed(字图列表) -> 向量`；`cache` 给了就按库文件 sha 存向量。"""
    import hashlib
    import sqlite3

    import cv2

    from .normalize import normalize_patch
    db = Path(db)
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = c.execute("select i.instance_id, i.label, a.provenance from instances i "
                     "join exemplars e on e.instance_id=i.instance_id join glyphs g on g.glyph_id=e.glyph_id "
                     "left join admissions a on a.instance_id=i.instance_id "
                     "where g.edition_tag not like 'font:%' order by i.instance_id").fetchall()
    if c.execute("select 1 from sqlite_master where name='borrowed'").fetchone():
        b = {r[0] for r in c.execute("select instance_id from borrowed")}
        rows = [r for r in rows if r[0] not in b]
    seen, rows2 = set(), []
    for r in rows:
        if r[0] not in seen:
            seen.add(r[0])
            rows2.append(r)
    rows = rows2
    ids = [r[0] for r in rows]

    def patch(i):
        png = c.execute("select patch_png from instances where instance_id=?", (ids[i],)).fetchone()[0]
        return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)

    f = None
    if cache is not None:
        h = hashlib.sha256()
        with open(db, "rb") as fh:
            for blk in iter(lambda: fh.read(1 << 20), b""):
                h.update(blk)
        f = Path(cache) / f"lib-{h.hexdigest()[:16]}.npz"
    if f is not None and f.is_file():
        d = np.load(f, allow_pickle=False)
        if list(d["ids"]) == ids and d["Z"].shape[0] == len(ids):
            return Lib(ids, [r[1] for r in rows], d["Z"], [r[2] or "" for r in rows], patch)
    if not ids:
        raise EmbedUnavailable(f"库里没有可用刻例（instances 联 exemplars／glyphs 后为空，排除字体与借库）：{db}")
    Z = []
    for i0 in range(0, len(ids), 256):
        Z.append(embed([normalize_patch(patch(i)) for i in range(i0, min(i0 + 256, len(ids)))]))
    Z = _unit(np.concatenate(Z))
    if Z.shape[0] != len(ids):
        raise EmbedUnavailable(f"嵌出 {Z.shape[0]} 行向量，库有 {len(ids)} 例：CNN 权重不可用时 embed 会静默返回 0 行，先 guji model fetch；缓存没写")
    if f is not None:
        f.parent.mkdir(parents=True, exist_ok=True)
        np.savez(f, ids=np.array(ids), Z=Z)
    return Lib(ids, [r[1] for r in rows], Z, [r[2] or "" for r in rows], patch)


def partners(path: str | Path | None = None) -> dict:
    """形近字组登记表里的同组字：`{"near": {字: {同组字}}, "variant": {…}}`（日曰、己已巳两组不收）。"""
    if path is None:
        from ..cv_root import cv_root
        path = cv_root() / "config" / "near_groups" / "v2.json"
    out = {"near": collections.defaultdict(set), "variant": collections.defaultdict(set)}
    for gid, g in json.loads(Path(path).read_text(encoding="utf-8"))["groups"].items():
        if gid in EXCL_GROUPS or g.get("type") not in out:
            continue
        for a in g["chars"]:
            out[g["type"]][a].update(b for b in g["chars"] if b != a and not folded(a, b))
    return out


# ---------------------------------------------------------------- 注入

@dataclass
class Injected:
    lib: Lib                # 注入后的库（labs、Z 是副本）
    items: dict             # 行号 -> {type, true, new, …}
    n_true: dict            # 行号 -> 本字（真标签）注入前在库里的例数


def inject(lib: Lib, seed: int = 0, rate: float = 0.004, partner: dict | None = None,
           embed: Callable[[list], np.ndarray] | None = None, strat: bool = True, types=TYPES) -> Injected:
    """每类注入 `rate`（至少 20 例）。`strat`：near／variant／half 按本字例数分层，四层各取四分之一（不够由别的层补）。
    `half` 要 `lib.patch` 与 `embed`，缺了跳过这一类。同一 `seed` 同一库结果相同。"""
    rnd = random.Random(seed)
    n = len(lib)
    labs0, labs, Z = list(lib.labs), list(lib.labs), lib.Z.copy()
    cnt0 = collections.Counter(labs0)
    partner = partner if partner is not None else {"near": {}, "variant": {}}
    m = max(20, int(n * rate))
    inj: dict = {}

    def same_grp(a, b):
        return folded(a, b) or any(b in partner[t].get(a, ()) for t in partner)

    def pick(cand):
        rnd.shuffle(cand)
        if not strat:
            return cand[:m]
        bk = {b: [] for b in BUCKETS}
        for i in cand:
            bk[bucket(cnt0[labs0[i]])].append(i)
        out = [i for b in BUCKETS for i in bk[b][: m // 4]]
        rest = [i for b in BUCKETS for i in bk[b][m // 4:]]
        rnd.shuffle(rest)
        return (out + rest)[:m]

    if "swap" in types:
        pos = {}
        for i, s in enumerate(lib.ids):
            p = str(s).split(":")
            if len(p) >= 4 and p[-1].isdigit():
                pos[(tuple(p[:-1]), int(p[-1]))] = i
        pairs = [(i, pos[(c, r + 1)]) for (c, r), i in pos.items() if (c, r + 1) in pos]
        pairs = [(a, b) for a, b in pairs if labs0[a] != labs0[b] and not same_grp(labs0[a], labs0[b])]
        rnd.shuffle(pairs)
        k = 0
        for a, b in pairs:
            if k >= m:
                break
            if a in inj or b in inj:
                continue
            labs[a], labs[b] = labs0[b], labs0[a]
            inj[a] = {"type": "swap", "true": labs0[a], "new": labs[a]}
            inj[b] = {"type": "swap", "true": labs0[b], "new": labs[b]}
            k += 2
    for t in ("near", "variant"):
        if t not in types:
            continue
        for i in pick([i for i in range(n) if i not in inj and partner[t].get(labs0[i])]):
            ps = sorted(partner[t][labs0[i]])
            inlib = [c for c in ps if cnt0.get(c)]
            new = rnd.choice(inlib or ps)
            labs[i] = new
            inj[i] = {"type": t, "true": labs0[i], "new": new}
    if "half" in types and lib.patch is not None and embed is not None:
        from .normalize import normalize_patch
        half = pick([i for i in range(n) if i not in inj])
        buf = []
        for i in half:
            g = lib.patch(i)
            h, w = g.shape[:2]
            side = rnd.choice("tblr")
            g2 = {"t": g[: h // 2], "b": g[h // 2:], "l": g[:, : w // 2], "r": g[:, w // 2:]}[side]
            buf.append(normalize_patch(np.ascontiguousarray(g2)))
            inj[i] = {"type": "half", "true": labs0[i], "new": labs0[i], "side": side}
        if half:
            Z[half] = _unit(embed(buf))
    return Injected(Lib(lib.ids, labs, Z, lib.prov, lib.patch), inj, {i: cnt0[v["true"]] for i, v in inj.items()})


# ---------------------------------------------------------------- 特征与检测算法

@dataclass
class Feats:
    """逐例特征（长度都是库的例数）。没有的量是 0。"""
    n_lab: np.ndarray       # 本标签在库里的例数（含自己）
    ob: np.ndarray          # 前 K 近邻里最近的异字刻例有多近（没有记 -9）
    sb: np.ndarray          # 库里最近的同字刻例有多近（单例记 0）
    votes: np.ndarray       # 前 K 近邻里票数最多的异字的票数（首位是本字记 0）
    same_k: np.ndarray      # 前 K 近邻里本字的个数
    suggest: list           # 前 K 近邻票数最多的字
    f_lab: np.ndarray | None = None     # 字体模板：本码分
    f_best: np.ndarray | None = None    # 字体模板：首位分
    f_rank: np.ndarray | None = None    # 字体模板：本码排在第几（0 起）
    f_part: np.ndarray | None = None    # 字体模板：同组字（形近、异体）里最高分 − 本码分；没有同组字记 0
    xs: np.ndarray | None = None        # 参照库里最近的同字刻例
    xo: np.ndarray | None = None        # 参照库前 K 近邻里最近的异字刻例
    xh: np.ndarray | None = None        # 参照库里有没有同字刻例


def features(lib: Lib, font: tuple | None = None, refs: list | None = None, k: int = K, partner: dict | None = None) -> Feats:
    """`font`＝(模板矩阵, {字: 行号})；`refs`＝别的书库 `Lib` 列表（跨书库参照）；`partner`＝`partners()` 的同组字表（算 `f_part` 用）。"""
    n = len(lib)
    Z, labs = lib.Z, lib.labs
    by = collections.defaultdict(list)
    for i, l in enumerate(labs):
        by[l].append(i)
    by = {l: np.array(v) for l, v in by.items()}
    n_lab = np.array([len(by[l]) for l in labs])
    ob = np.full(n, -9.0, np.float32)
    sb = np.zeros(n, np.float32)
    votes = np.zeros(n, np.int16)
    same_k = np.zeros(n, np.int16)
    suggest: list = [None] * n
    M = idx = None
    if font is not None:
        M, idx = _unit(font[0]), font[1]
        f_lab, f_best, f_rank, f_part = (np.zeros(n, np.float32) for _ in range(4))
        mates: dict = collections.defaultdict(set)
        for t in (partner or {}).values():
            for a, bs in t.items():
                mates[a] |= set(bs)
        mates = {a: [idx[c] for c in bs if c in idx] for a, bs in mates.items()}
    RZ = RL = rby = None
    if refs:
        RZ = np.concatenate([r.Z for r in refs])
        RL = [l for r in refs for l in r.labs]
        rby = collections.defaultdict(list)
        for i, l in enumerate(RL):
            rby[l].append(i)
        rby = {l: np.array(v) for l, v in rby.items()}
        xs, xo, xh = np.zeros(n, np.float32), np.zeros(n, np.float32), np.zeros(n, bool)
    kk = min(k, max(n - 1, 1))
    for i0 in range(0, n, 1024):
        z = Z[i0:i0 + 1024]
        S = z @ Z.T
        F = z @ M.T if M is not None else None
        X = z @ RZ.T if RZ is not None else None
        xtp = np.argpartition(-X, min(k, X.shape[1] - 1), axis=1)[:, :k] if X is not None else None
        for j in range(len(z)):
            i = i0 + j
            l = labs[i]
            s = S[j]
            s[i] = -1
            tp = np.argpartition(-s, kk - 1)[:kk]
            tp = tp[np.argsort(-s[tp])]
            nl = [labs[x] for x in tp]
            top, cc = collections.Counter(nl).most_common(1)[0]
            suggest[i] = top
            same_k[i] = sum(1 for x in nl if x == l)
            votes[i] = cc if top != l else 0
            oth = [float(s[x]) for x in tp if labs[x] != l and not folded(labs[x], l)]
            if oth:
                ob[i] = max(oth)
            if n_lab[i] > 1:
                sb[i] = float(s[by[l]].max())
            if F is not None:
                f_best[i] = F[j].max()
                li = idx.get(l)
                if li is not None:
                    f_lab[i] = F[j, li]
                    f_rank[i] = (F[j] > f_lab[i]).sum()
                    if mates.get(l):
                        f_part[i] = float(F[j][mates[l]].max()) - f_lab[i]
            if X is not None:
                if l in rby:
                    xs[i] = float(X[j][rby[l]].max())
                    xh[i] = True
                xo[i] = max([float(X[j, x]) for x in xtp[j] if RL[x] != l and not folded(RL[x], l)] or [0.0])
    ft = Feats(n_lab, ob, sb, votes, same_k, suggest)
    if M is not None:
        ft.f_lab, ft.f_best, ft.f_rank, ft.f_part = f_lab, f_best, f_rank, f_part
    if RZ is not None:
        ft.xs, ft.xo, ft.xh = xs, xo, xh
    return ft


def det_loo(f: Feats) -> np.ndarray:
    """库内留一差值分：最近的异字有多近 − 最近的同字有多近；单例字头没有同字可比，排到后面。"""
    return np.where(f.n_lab <= 1, f.ob - 1.0, f.ob - f.sb)


def det_vote(f: Feats) -> np.ndarray:
    """库内留一票数分：前 K 近邻里投别的字的票数为主，差值分定先后；近邻里有本字的、单例字头排到后面。"""
    sing = f.n_lab <= 1
    return f.votes + (f.ob - np.where(sing, 0.9, f.sb)) - 3 * (f.same_k > 0) - 2 * sing


def det_font(f: Feats) -> np.ndarray:
    """只看字体模板：首位分 − 本码分（不靠任何库）。"""
    return f.f_best - f.f_lab


def det_combo(f: Feats) -> np.ndarray:
    """库内＋跨书库参照的差值分；哪儿都没有同字可比的，字体模板里本码排不进前 5 才往前排。"""
    has = f.n_lab > 1
    sbx, obx = np.where(has, f.sb, -9.0), f.ob
    if f.xs is not None:
        sbx = np.maximum(sbx, np.where(f.xh, f.xs, -9.0))
        obx = np.maximum(obx, f.xo)
        has = has | f.xh
    far = (f.f_rank >= 5) if f.f_rank is not None else np.zeros(len(sbx), bool)
    return np.where(has, obx - sbx, np.where(far, obx - 0.8, obx - 1.0))


def det_pair(f: Feats) -> np.ndarray:
    """`combo` 加上同组字的字体模板差：标签在形近字／异体字组里、图更像同组另一个字的字体模板的，往前排。
    专补 `combo` 查不出的形近字、异体码（本字只有一两例时库里没得比）。"""
    return det_combo(f) + f.f_part


#: 检测算法登记：名 -> (函数, 要的特征)。新算法在这里加一行，bench 自动量。
DETECTORS: dict = {
    "loo": (det_loo, ()),
    "vote": (det_vote, ()),
    "font": (det_font, ("font",)),
    "combo": (det_combo, ()),
    "pair": (det_pair, ("font",)),
}


def available(feats: Feats) -> list:
    have = {"font": feats.f_lab is not None, "refs": feats.xs is not None}
    return [k for k, (_, need) in DETECTORS.items() if all(have[x] for x in need)]


# ---------------------------------------------------------------- 记分

def score_injection(inj: Injected, score: np.ndarray) -> dict:
    """送审预算＝注入数时查出的比例（此时查全＝查准），按错类、按本字例数分开；另报每千例送 5／10／20／30 时的查全。"""
    n = len(score)
    J = np.array(sorted(inj.items))
    order = np.argsort(-score, kind="stable")
    rank = np.empty(n, int)
    rank[order] = np.arange(n)
    hit = rank[J] < len(J)
    typ = np.array([inj.items[i]["type"] for i in J])
    bk = np.array([bucket(inj.n_true[i]) for i in J])

    def part(mask):
        return {"n": int(mask.sum()), "recall": round(float(hit[mask].mean()), 4)} if mask.any() else {"n": 0, "recall": None}

    return {"recall": round(float(hit.mean()), 4), "n": len(J),
            "by_type": {t: part(typ == t) for t in TYPES if (typ == t).any()},
            "by_count": {b: part(bk == b) for b in BUCKETS},
            "at_budget": {str(b): round(float((rank[J] < n * b / 1000).mean()), 4) for b in (5, 10, 20, 30)},
            "hit": {int(i): bool(h) for i, h in zip(J, hit)}}


# ---------------------------------------------------------------- 已裁集

def png_shas(db: str | Path) -> dict:
    """本书库每个刻例字图 PNG 字节的 sha256 前 16 位：`{instance_id: sha}`（已裁集按图对位，不按格号）。"""
    import hashlib
    import sqlite3
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    return {i: hashlib.sha256(b).hexdigest()[:16] for i, b in c.execute("select instance_id, patch_png from instances")}


def read_adjudicated(path: str | Path) -> list:
    """dataset `lib-selfcheck/<书>/adjudicated.tsv` → [{sha, cur, verdict, to}…]。"""
    import csv
    rows = csv.DictReader(open(path, encoding="utf-8"), delimiter="\t")
    return [{"sha": r["图sha256前16"], "cur": r["原标"], "verdict": r["裁决"], "to": r["改为"]} for r in rows]


def score_adjudicated(lib: Lib, shas: dict, score: np.ndarray, rows: list) -> dict:
    """已裁集上的查全：按图 sha 在库里找到的刻例，看现在的标签还是不是裁决时的原标（已被改标、撤库的不算，库里已经没有了），
    再看分数排在每千例送审多少以内。只有正例，没有误报率。"""
    n = len(score)
    pos = {}
    for i, iid in enumerate(lib.ids):
        pos.setdefault(shas.get(iid), i)
    rank = np.empty(n, int)
    rank[np.argsort(-score, kind="stable")] = np.arange(n)
    hit, gone, fixed = [], 0, 0
    for r in rows:
        i = pos.get(r["sha"])
        if i is None:
            gone += 1
        elif lib.labs[i] != r["cur"]:
            fixed += 1
        else:
            hit.append((i, r["verdict"]))
    out = {"n": len(rows), "found": len(hit), "gone": gone, "fixed": fixed}
    ranks = np.array([rank[i] for i, _ in hit])
    for b in (5, 10, 20, 30):
        out[f"recall@{b}"] = round(float((ranks < n * b / 1000).mean()), 4) if len(ranks) else None
    out["by_verdict"] = {v: {"n": sum(1 for _, x in hit if x == v),
                             "recall@20": round(float(np.mean([rank[i] < n * 20 / 1000 for i, x in hit if x == v])), 4)}
                         for v in sorted({x for _, x in hit})}
    return out


# ---------------------------------------------------------------- 命令行：对一个真库出可疑刻例清单

_OC: dict = {}


def simp_only(c: str) -> bool:
    """是不是「只在简体里有繁体对应」的字（opencc：s2t 会换成别的字、t2s 不变）。史記等繁体书的标签／建议字落在这里要人看一眼：
    不一定错（干、于、云、后、里、并、占、斗、恒、内…繁体里也正常用），但自检的建议字不当默认建议它们，另列一列。
    opencc 没装返回 False（`run.json` 里记 `simp_check: false`）。"""
    if len(c) != 1:
        return False
    if not _OC:
        try:
            from opencc import OpenCC
            _OC.update(s2t=OpenCC("s2t"), t2s=OpenCC("t2s"))
        except ImportError:
            _OC["none"] = True
    if "none" in _OC:
        return False
    return _OC["s2t"].convert(c) != c and _OC["t2s"].convert(c) == c


#: 简体独有字和它的繁体字在本库里都至少这么多例，就当「同字异形、按刻形记」（呂吕、脫脱、宮宫、幷并，SJ 12-02 口径），不标。
SIMP_COMMON = 20


def simp_flag(c: str, cnt: dict) -> bool:
    """`simp_only(c)` 且不是「两形库里都常见」：繁体对应字在库里少于 `SIMP_COMMON` 例，或 c 自己少于 `SIMP_COMMON` 例才标。"""
    if not simp_only(c):
        return False
    t = _OC["s2t"].convert(c)
    return not (cnt.get(c, 0) >= SIMP_COMMON and cnt.get(t, 0) >= SIMP_COMMON)


def trad_forms(c: str, cnt: dict) -> list:
    """简体独有字 c 在本库里**实际存在**的繁体码位（库标签里 t2s 后等于 c 的别的字），按例数多到少。一简对多繁时只列库里有的；没有返回空。"""
    if not simp_only(c):
        return []
    t2s = _OC["t2s"]
    return [t for t, n in sorted(cnt.items(), key=lambda kv: -kv[1]) if t != c and len(t) == 1 and t2s.convert(t) == c]


def relation(a: str, b: str, part: dict | None = None) -> str:
    """标签 a 与建议字 b 的关系：`fold`（日曰、己已巳）、`variant`（异体，不一定是标错，常是同形多码，归码位核对）、
    `near`（形近字组）、`other`（无关）；b 为空返回空串。"""
    if not b:
        return ""
    if folded(a, b):
        return "fold"
    from ..variants import variant_edge
    part = part if part is not None else partners()
    ve = variant_edge(a, b)
    if (ve.has_edge and not ve.never_only) or b in part["variant"].get(a, ()):
        return "variant"
    return "near" if b in part["near"].get(a, ()) else "other"


#: 已有人裁、不用再标出的裁决（`glyph_audit` 的 `ok` 没问题、`near_form` 两个都没错只是形近／异体）。
SETTLED_VERDICTS = ("ok", "near_form")


def _norm_iid(x: str) -> str:
    """事件里的实例号可能带 `<书id>|` 前缀（审阅页点选转的事件），库里没有；只留后半。"""
    return str(x or "").rsplit("|", 1)[-1].strip()


def read_decided(db: str | Path, path: str | Path | None = None) -> dict:
    """已裁的卡：`{实例号: {"v": 裁决, "char_self": 当时的标签或 None}}`。读 `glyph_audit` 消费者写在库旁的
    `glyph_selfcheck/decisions.jsonl`（`path` 可改；后到覆盖，同 `glyph_selfcheck.decisions`）。文件没有就返回空。
    `char_self` 是裁决当时的标签（manager 记了才有；没有就按「实例没变」处理）。"""
    p = Path(path) if path else Path(db).parent / "glyph_selfcheck" / "decisions.jsonl"
    out: dict = {}
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        iid = _norm_iid(r.get("instance_id") or r.get("key"))
        if iid:
            out[iid] = {"v": r.get("v"), "char_self": r.get("char_self") or r.get("old_char")}
    return out


def settled_mask(lib: Lib, decided: dict) -> np.ndarray:
    """已有人裁（ok／near_form）且实例与标签都没变的刻例：True＝这次不再标出。裁决之后实例撤了（库里已无该号）自然不在 `lib`；
    改过标签（裁决里记了当时的标签、和现在不同）的重新标出；后来又被裁成 relabel／evict 等的（后到覆盖）不在此列。"""
    m = np.zeros(len(lib), dtype=bool)
    for i, iid in enumerate(lib.ids):
        d = decided.get(_norm_iid(iid))
        if d and d["v"] in SETTLED_VERDICTS and (not d["char_self"] or d["char_self"] == lib.labs[i]):
            m[i] = True
    return m


def flag_rows(lib: Lib, ft: Feats, score: np.ndarray, per_1000: float, vols=None, skip: np.ndarray | None = None) -> list:
    """分数从高到低取每千例 `per_1000` 例；每行：实例号、标签、建议改成（前 K 近邻票数最多的异字，没有就空）、分与各分量，
    另有 `tier` 与 `relation`：`tier` A＝近邻有 ≥2 票指向别的字（有「像别的字」的证据），B＝0–1 票（只因同字不像或字体模板异议被排上来，
    史記目测几乎都是好刻例，别当错标送审）；`relation` 见 `relation`，`variant` 的多是同形不同码，不是图错。"""
    n = len(lib)
    part = partners()
    cnt = collections.Counter(lib.labs)
    order = np.argsort(-score, kind="stable")
    if skip is not None and skip.any():
        order = order[~skip[order]]          # 已裁没问题的不占名额，名额顺延给后面的
    top = order[: max(1, int(n * per_1000 / 1000))]
    rows = []
    for rk, i in enumerate(top):
        sug = ft.suggest[i] if ft.suggest[i] != lib.labs[i] else ""
        sug_simp = sug_trad = ""
        if sug and simp_flag(sug, cnt):          # 简体独有字不当默认建议，另列，并列库里实际有的繁体
            sug, sug_simp = "", sug
            sug_trad = "".join(trad_forms(sug_simp, cnt))
        rows.append({"rank": rk + 1, "instance_id": lib.ids[i], "label": lib.labs[i], "suggest": sug,
                     "tier": "A" if ft.votes[i] >= 2 else "B", "relation": relation(lib.labs[i], sug, part),
                     "votes": int(ft.votes[i]), "score": round(float(score[i]), 4), "n_label": int(ft.n_lab[i]),
                     "sim_same": round(float(ft.sb[i]), 4), "sim_other": round(float(ft.ob[i]), 4),
                     "font_part": round(float(ft.f_part[i]), 4) if ft.f_part is not None else "",
                     "prov": lib.prov[i] if lib.prov else "",
                     "label_simp": 1 if simp_flag(lib.labs[i], cnt) else 0, "suggest_simp": sug_simp, "suggest_trad": sug_trad})
    return rows


def sanity(lib: Lib, ft: Feats, score: np.ndarray) -> dict:
    """库和特征有没有退化：向量没嵌出来（全 0／NaN）、标签全一样、分数几乎全相同（没有排序信号），一律不能出清单。
    注意「前 K 近邻里没有异字」在干净的库里是常态（史記 84%），不是退化信号。
    返回诊断量（进 run.json）；退化时抛 `ValueError`，写明哪一项。"""
    n = len(lib)
    nz = np.linalg.norm(lib.Z, axis=1)
    d = {"n": n, "labels": len(set(lib.labs)), "z_norm_min": round(float(nz.min()), 4) if n else 0.0,
         "z_nan": int(np.isnan(lib.Z).sum()), "no_other_nbr": round(float((ft.ob <= -9).mean()), 4) if n else 1.0,
         "multi_example_labels": int((ft.n_lab > 1).sum()), "score_distinct": int(len(np.unique(np.round(score, 4)))),
         "score_min": round(float(score.min()), 4) if n else 0.0, "score_max": round(float(score.max()), 4) if n else 0.0}
    bad = []
    if n < 100:
        bad.append(f"库只有 {n} 例")
    if d["z_nan"] or d["z_norm_min"] < 0.5:
        bad.append(f"向量没嵌好（NaN {d['z_nan']} 个，行范数最小 {d['z_norm_min']}）：多半是 CNN 权重没取到，先 guji model fetch")
    if d["labels"] < 2:
        bad.append("库里只有一种标签（label 列读空了？）")
    if d["score_distinct"] < max(10, n // 100):
        bad.append(f"分数只有 {d['score_distinct']} 种取值，没有排序信号")
    if bad:
        raise ValueError("自检结果退化，不出清单：" + "；".join(bad) + f"（诊断：{d}）")
    return d


def main(argv=None):
    """`python -m open_guji_cv.clustering.lib_selfcheck --db <glyph.db> --out <目录>`：只读库，不写库，出 `flagged.tsv`。

    `--refs a.db,b.db` 跨书库参照；`--det pair|combo|loo|vote|font`（缺省 pair，要字体模板）；`--font 0` 不用字体模板；
    `--per-1000 20` 每千例取多少；`--cache` 向量缓存目录（缺省 `<out>/emb`，按库文件 sha 缓存，同一份库第二次跑只要几分钟）。"""
    import argparse
    import csv
    ap = argparse.ArgumentParser(description=main.__doc__.split("\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--refs", default="")
    ap.add_argument("--det", default="pair")
    ap.add_argument("--font", default="1")
    ap.add_argument("--per-1000", type=float, default=20.0)
    ap.add_argument("--cache", default=None)
    ap.add_argument("--decisions", default=None, help="已裁记录 decisions.jsonl（缺省 <库目录>/glyph_selfcheck/decisions.jsonl）")
    ap.add_argument("--no-skip-decided", action="store_true", help="不跳过已裁 ok／near_form 的刻例")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        embed = require_cnn()
    except EmbedUnavailable as e:
        (out / "run.json").write_text(json.dumps({"db": str(a.db), "error": str(e)}, ensure_ascii=False), encoding="utf-8")
        raise SystemExit(str(e))
    cache = Path(a.cache) if a.cache else out / "emb"
    try:
        lib = load_lib(a.db, embed, cache)
        refs = [load_lib(p, embed, cache) for p in a.refs.split(",") if p]
        font = load_font() if a.font != "0" else None
    except EmbedUnavailable as e:
        (out / "run.json").write_text(json.dumps({"db": str(a.db), "error": str(e)}, ensure_ascii=False), encoding="utf-8")
        raise SystemExit(str(e))
    ft = features(lib, font, refs, partner=partners())
    if a.det not in available(ft):
        raise SystemExit(f"det {a.det} 不可用（可用：{available(ft)}；pair／font 要字体模板）")
    score = DETECTORS[a.det][0](ft)
    try:
        diag = sanity(lib, ft, score)
    except ValueError as e:
        (out / "run.json").write_text(json.dumps({"db": str(a.db), "error": str(e)}, ensure_ascii=False), encoding="utf-8")
        raise SystemExit(str(e))
    skip = None if a.no_skip_decided else settled_mask(lib, read_decided(a.db, a.decisions))
    rows = flag_rows(lib, ft, score, a.per_1000, skip=skip)
    with open(out / "flagged.tsv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]), delimiter="\t")
        w.writeheader()
        w.writerows(rows)
    (out / "run.json").write_text(json.dumps({"db": str(a.db), "n": len(lib), "refs": [len(r) for r in refs], "det": a.det,
                                              "font": font is not None, "per_1000": a.per_1000, "flagged": len(rows), "skipped_decided": int(skip.sum()) if skip is not None else 0, "sanity": diag,
                                              "tiers": {f"{t}/{r or '-'}": c for (t, r), c in sorted(collections.Counter((x["tier"], x["relation"]) for x in rows).items())}},
                                             ensure_ascii=False), encoding="utf-8")
    print(f"库 {len(lib)} 例，参照 {[len(r) for r in refs]}，算法 {a.det}，出 {len(rows)} 例 → {out/'flagged.tsv'}")


if __name__ == "__main__":
    main()
