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
        if list(d["ids"]) == ids:
            return Lib(ids, [r[1] for r in rows], d["Z"], [r[2] or "" for r in rows], patch)
    Z = []
    for i0 in range(0, len(ids), 256):
        Z.append(embed([normalize_patch(patch(i)) for i in range(i0, min(i0 + 256, len(ids)))]))
    Z = _unit(np.concatenate(Z)) if Z else np.zeros((0, 1), np.float32)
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
