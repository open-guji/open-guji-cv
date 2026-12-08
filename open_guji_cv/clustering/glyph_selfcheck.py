# -*- coding: utf-8 -*-
"""字形库自检：拿本书的每个刻例去和「本书其余刻例 / 另一本书的刻例 / 字体」比。

> **已搬 guji-manager**（`guji_manager.clustering.glyph_selfcheck`，2026-12-08，拆分收尾第三批）：manager 新版用自带的那份。cv 这份只为「新 cv＋旧 manager」留着，**下个 MINOR 删**；在此之前只修 bug、不加功能，修了同步改 manager 那份。

正本见 overview 仓 项目进展/图片初步数字化/进度/字形库/03-库自检与审阅台.md。

## 与 `audit.py` 的关系

`audit.shape_audit` 只在**本书内部**做留一比对（outlier 同字离群 / rival 形似他字），
这里沿用同一把尺子（HOG 召回 + `verify_pair_elastic` 精验，阈值 0.90 同口径），
再加两个参照面：

- **另一本书的刻例**（`rival_xbook`）：本例形上贴死另一本书里一个**别的字**的刻例，
  且比所有同字刻例（两本书都算）都贴。两本书共有 1,026 个字，互为对方的第二意见。
- **字体渲染**（`font_rival`）：本例与自己所定字的字体渲染不像，却与另一个字的渲染
  明显更像——对应「选了个相近字，Unicode 里其实有更像的」。字体是标准字形，
  刻本常有异写，所以这一路只作**弱信号**，要拉开 `FONT_MARGIN` 才标。

另有两个**不看形、只看来路**的加权（排序用，不单独出卡）：人裁 × 人裁冲突（手误嫌疑）、
`context` 放行（Step6 n-gram 会背整理本，见总览/14）。

全部只是**怀疑**，裁决归人（控制台字形库页「体检」tab），走 `glyph_audit` 事件。

## 库指纹：结果过期就不出卡（GUJI-710）

体检一跑一小时，结果落盘后库还会变。09-27 刻例重排编号后没重跑，控制台照旧拿 09-26 的
findings 出卡，实例 id 已指向别的图，9 张卡错位。现在 `run_selfcheck` 开跑时记下
**库指纹**（`library_fingerprint`：本书套刻例的 `(实例 id, 字, 图块 sha)` 排序后哈希）写进
summary.json 的 `db_fp`，每张卡另记本例与本书对手的图块 sha。控制台出卡前 `freshness`：

- 没有 `db_fp`（旧版算的）→ 过期，不出卡；
- 指纹相同 → 新鲜；
- 指纹不同（裁决撤库、改字、新进库都会变）→ 逐卡核对：卡上任何一个还在库里的刻例，
  图块 sha 与体检时不同（id 被挪给了别的图）→ 整份过期，不出卡；只是撤了、改了字的，
  那几张卡不出，其余照出。不这样分，体检页上撤一例，剩下的卡就全成「过期」了。

过期时提示「体检结果已过期（库已变），请重跑 guji glyph-db selfcheck」。

## 语义分组

「同字」按 `VariantMap.semantic` 判（异体算同字），与 `audit.py` 一致：卽/即 的刻例
互为同字参照，不会互相标成 rival。
"""

from __future__ import annotations

from open_guji_cv.cv_root import cv_root
import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .glyph_db import _unpng
from .glyph_ledger import _prov_class, cell_key, connect_ro

TH_OUTLIER = 0.90          # 同字留一最优低于此 → 离群（audit.TH_OUTLIER 同值）
TH_RIVAL = 0.90            # 异字达到此档且反超同字 → 形似他字（audit.TH_RIVAL 同值）
TH_RIVAL_SINGLE = 0.97     # 没有任何同字参照时，异字要贴到这档才标
FONT_TH = 0.90             # 字体异字 cov 至少到这档才算「更像别的字」
FONT_MARGIN = 0.15         # 且要比本字字体 cov 高出这么多（字体是标准形，刻本常异写；
                           # 北行 400 例小集：0.80/0.08 标 11 例几乎全是 三→亖、早→旱 这类噪声）
KNN_GLOBAL = 8             # 全池 HOG 近邻数
KNN_SAME = 3               # 同字补验（本书、他书各取）
KNN_FONT = 4               # 字体 HOG 近邻数

FLAG_LABELS = {
    "rival": "形似本书他字",
    "rival_xbook": "形似他书他字",
    "outlier": "同字离群",
    "font_rival": "更像另一个字的字体",
}


#: 拿来比「本字」的几套字体（2026-09-25，多字体）。Unicode 不给标准字形，码表是各来源的
#: 代表字形；能合法拿来逐像素比的全量字形只有字体。**只和一套不像多半是刻本异写，
#: 和每一套都不像才值得怀疑**——`font_rival` 因此看最优那套。字体档在引擎仓 `fonts/`：
#: iming 传承字形、jigmo 全 Unicode（CC0）、源流/源雲/源樣明體 TC（OFL）、康熙字典体（商业，
#: 只在本机比对，不进任何产物）。
FONT_SETS = {
    "iming": ("iming/I.Ming-8.10.ttf",),
    "jigmo": ("jigmo/Jigmo.ttf", "jigmo/Jigmo2.ttf", "jigmo/Jigmo3.ttf"),
    "genryu": ("genmin/GenRyuMin2TC-R.otf",),
    "genwan": ("genmin/GenWanMin2TC-R.otf",),
    "genyo": ("genmin/GenYoMin2TC-R.otf",),
    "kangxi": ("kangxi/TypeLand-KhangXiDict.otf",),
}
FONT_FAR = 0.80            # 本字在所有字体里的最优 cov 都低于此 = 「与哪套字体都不像」


def _font_root() -> Path:
    import os
    env = os.environ.get("GUJI_FONT_DIR")
    return Path(env) if env else cv_root() / "fonts"


_RENDERERS: dict = {}


def font_renderer(font: str):
    """一套字体的渲染器（缓存；读 cmap 要一两秒）。字体档不在返回 False。"""
    r = _RENDERERS.get(font)
    if r is None:
        from .font_glyphs import FontRenderer
        paths = [_font_root() / x for x in FONT_SETS[font]]
        paths = [x for x in paths if x.exists()]
        r = FontRenderer(paths) if paths else False
        _RENDERERS[font] = r
    return r


def font_norm(font: str, ch: str):
    """某套字体里一个字的归一图（渲染→canonical→归一，同 font_glyphs 导入口径）；缺字 None。"""
    key = (font, ch)
    if key in _RENDERERS:
        return _RENDERERS[key]
    from .normalize import normalize_patch
    r = font_renderer(font)
    out = None
    if r and len(ch) == 1:
        canon = r.render(ch)
        if canon is not None:
            n = normalize_patch(canon, strip_lines=False)
            out = n if n.any() else None
    _RENDERERS[key] = out
    return out


@dataclass
class Entry:
    instance_id: str
    char: str
    semantic: str
    norm: np.ndarray
    provenance: str
    origin: str                 # "" = 本书；否则 = 兄弟工作区 id


@dataclass
class Finding:
    instance_id: str
    char: str
    provenance: str
    flags: list[str] = field(default_factory=list)
    n_same_self: int = 0                  # 本书同字其他刻例数（按格）
    best_same: float = -1.0               # 同字最优（本书或他书）
    best_same_self: float = -1.0          # 本书同字最优（离群只看本书）
    same_peer: str | None = None
    same_peer_ws: str = ""
    rival: float = 0.0                    # 本书异字最优
    rival_char: str | None = None
    rival_peer: str | None = None
    rival_prov: str | None = None
    xrival: float = 0.0                   # 他书异字最优
    xrival_char: str | None = None
    xrival_peer: str | None = None
    xrival_ws: str = ""
    font_own: float | None = None         # 与本字各字体渲染的**最优** cov（都没这个字 = None）
    font_own_by: dict = field(default_factory=dict)   # {字体: cov}，见 FONT_SETS
    font_best: float = 0.0
    font_char: str | None = None
    font_peer: str | None = None
    human_conflict: bool = False          # 人裁 × 人裁互为 rival：手误嫌疑

    @property
    def score(self) -> float:
        """排序用怀疑分：形证据为主，来路加权。"""
        s = 0.0
        if "rival" in self.flags:
            s += 4 + (self.rival - TH_RIVAL) * 10
        if "rival_xbook" in self.flags:
            s += 3 + (self.xrival - TH_RIVAL) * 10
        if "outlier" in self.flags:
            s += 2
        if "font_rival" in self.flags:
            s += 1
        if self.human_conflict:
            s += 1.5
        if self.provenance == "context":
            s += 1
        return round(s, 3)

    def key(self) -> str:
        """白名单键：同一实例、同一组旗、同一对手——对手变了要重新出卡。"""
        peer = self.rival_peer or self.xrival_peer or self.font_char or ""
        return f"{self.instance_id}|{','.join(sorted(self.flags))}|{peer}"


def assign_flags(f: Finding) -> Finding:
    """由量出的分数定旗。与量分分开，改阈值不必重跑比对（小集迭代用）。"""
    f.flags = []
    best_same = max(f.best_same, 0.0)
    # 没有任何同字参照（单例字，两本书都没有）时，「最像的别的字」到 0.90 很平常
    # （樗/榜、俶/俄），要贴到 TH_RIVAL_SINGLE 才算可疑（北行 400 例小集标定）
    th = TH_RIVAL if f.best_same >= 0 else TH_RIVAL_SINGLE
    if f.n_same_self and f.best_same_self < TH_OUTLIER:
        f.flags.append("outlier")
    if f.rival >= th and f.rival > best_same:
        f.flags.append("rival")
    if f.xrival >= th and f.xrival > best_same:
        f.flags.append("rival_xbook")
    if (f.font_own is not None and f.font_best >= FONT_TH
            and f.font_best >= f.font_own + FONT_MARGIN):
        f.flags.append("font_rival")
    f.human_conflict = ("rival" in f.flags and f.provenance == "human"
                        and f.rival_prov == "human")
    return f


CLEAN_INVARIANT_LOSS = 0.03   # 库图再清一遍删掉的墨占比到这档就算违例
CLEAN_INVARIANT_ALARM = 0.002  # 违例占库的比例到这档就该停下来查清边规则，不是逐例撤图
DERIVED_CHECK_SAMPLE = 400     # 抽多少例核对 derived 归一图是不是现装 cv 算的


def clean_invariant(db_path: str | Path, loss: float = CLEAN_INVARIANT_LOSS,
                    max_list: int = 200) -> dict:
    """清边不变式：库图是 canonical，入库时已经清过边，匹配前 `normalize_patch` 再清一遍
    **理应什么都不删**。删了成块的墨，说明清边规则在这本书的字号、分辨率上把本字的笔画
    当成了界行或残片——查询格也过同一步，库和查询一起残，体检的形状比对两边同时误报，
    自己发现不了。

    2026-11-17 立（全唐文清边丢笔画，569 例残图）：出事时全唐文 3.9 万例里违例 459 例
    （1.16%：伽 成 加、州 成 川），同期殿本 2.2 万例、史記 7530 例都是 0；修复后三套书
    都是 0。所以这个数**不该是一个需要调的阈值，健康值就是 0**：占比到
    `CLEAN_INVARIANT_ALARM` 就是规则在这本书上失效了，要修规则。

    只读库、不要原图，约每千例 3 秒。返回 `n`（本书刻例数）、`n_bad`、`rate`、`alarm`、
    `worst`（按删掉的墨占比从大到小，至多 `max_list` 条 `{instance_id, char, loss}`）。
    另抽至多 `DERIVED_CHECK_SAMPLE` 例核对 **`derived` 里存的归一图是不是现装的 cv 算出来的**
    （`derived_checked`、`derived_stale`）：`glyph.db` 是用建库那一刻装着的 cv 算派生的，之后
    升级 cv 不会自动重算；拿旧归一图跑体检，修好的清边等于没修（2026-11-17 自检线实遇：
    刚重入的 高、宣、享 又被报成缺笔）。不一致就先 `guji glyph-db rebuild`。
    看不到入库那一遍删了什么（库里存的已经是清过的图）；那一遍要拿原始字块量，
    见 guji-manager `doc/参考/字形图清边与归一.md`。"""
    import cv2
    from .normalize import _drop_stray_components, remove_edge_specks, sauvola_binarize
    c = connect_ro(db_path)
    try:
        fe = {r[0] for r in c.execute("SELECT edition_tag FROM sources WHERE kind='font'")}
        rows = c.execute(
            "SELECT e.instance_id, g.char, g.edition_tag, i.patch_png, d.data "
            "FROM exemplars e JOIN glyphs g ON g.glyph_id=e.glyph_id "
            "JOIN instances i ON i.instance_id=e.instance_id "
            "LEFT JOIN derived d ON d.instance_id=e.instance_id AND d.kind='norm'").fetchall()
    finally:
        c.close()
    from .normalize import normalize_patch
    step = max(1, len(rows) // DERIVED_CHECK_SAMPLE)
    n, bad, checked, stale = 0, [], 0, 0
    for k, (iid, ch, ed, png, dnorm) in enumerate(rows):
        if ed in fe or str(ed).startswith("font:"):
            continue
        gray = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            continue
        n += 1
        if dnorm is not None and k % step == 0:
            old = cv2.imdecode(np.frombuffer(dnorm, np.uint8), cv2.IMREAD_GRAYSCALE)
            now = normalize_patch(gray)
            checked += 1
            if old is None or old.shape != now.shape or ((old < 128) != (now > 0)).any():   # 存的是白底黑字
                stale += 1
        b = sauvola_binarize(gray)
        total = int(b.sum())
        if not total:
            continue
        kept = int(_drop_stray_components(remove_edge_specks(b)).sum())
        lost = (total - kept) / total
        if lost >= loss:
            bad.append({"instance_id": iid, "char": ch, "loss": round(lost, 4)})
    bad.sort(key=lambda d: -d["loss"])
    rate = len(bad) / n if n else 0.0
    return {"n": n, "n_bad": len(bad), "rate": round(rate, 5),
            "alarm": rate >= CLEAN_INVARIANT_ALARM, "loss_th": loss,
            "derived_checked": checked, "derived_stale": stale,
            "worst": bad[:max_list]}


def load_entries(db_path: str | Path, origin: str = "", vmap=None) -> list[Entry]:
    """一个库的本书套刻例（非字体来源），带归一图。"""
    if vmap is None:
        from .variants import VariantMap
        vmap = VariantMap.load()
    c = connect_ro(db_path)
    try:
        fe = {r[0] for r in c.execute("SELECT edition_tag FROM sources WHERE kind='font'")}
        rows = c.execute(
            "SELECT e.instance_id, g.char, g.edition_tag, d.data, a.provenance "
            "FROM exemplars e JOIN glyphs g ON g.glyph_id=e.glyph_id "
            "JOIN derived d ON d.instance_id=e.instance_id AND d.kind='norm' "
            "LEFT JOIN admissions a ON a.instance_id=e.instance_id").fetchall()
    finally:
        c.close()
    out = []
    for iid, ch, ed, data, prov in rows:
        if ed in fe or str(ed).startswith("font:"):
            continue
        out.append(Entry(iid, ch, vmap.semantic(ch), _unpng(data), _prov_class(prov), origin))
    return out


def load_font(db_path: str | Path, edition: str | None = None) -> tuple[list[str], np.ndarray] | None:
    """字体域的 (字表, 归一图堆)。库里没有字体域返回 None。"""
    c = connect_ro(db_path)
    try:
        eds = [r[0] for r in c.execute("SELECT edition_tag FROM sources WHERE kind='font'")]
        if not eds:
            return None
        ed = edition if edition in eds else eds[0]
        rows = c.execute(
            "SELECT g.char, d.data FROM glyphs g JOIN exemplars e ON e.glyph_id=g.glyph_id "
            "JOIN derived d ON d.instance_id=e.instance_id AND d.kind='norm' "
            "WHERE g.edition_tag=?", (ed,)).fetchall()
    finally:
        c.close()
    if not rows:
        return None
    return [r[0] for r in rows], np.stack([_unpng(r[1]) for r in rows])


def _hog(stack: np.ndarray) -> np.ndarray:
    from .features import get_feature
    F = np.asarray(get_feature("hog").extract(stack), dtype=np.float32)
    n = np.linalg.norm(F, axis=1, keepdims=True)
    return F / np.maximum(n, 1e-6)


#: 体检里「异字」要排除的 Unihan 异体边（2026-09-26，任务书 H §四·4）。`VariantMap.semantic`
#: 只收整理本用形方向的归并，強/强、內/内 这类码位异体不在里面，于是互判「形似他字」。
#: 只在体检这一处认，不动 VariantMap（它的表进 Step7 指纹）。kSpoofingVariant 是形近字，不算。
UNIHAN_SAME = frozenset({"unihan:kSemanticVariant", "unihan:kZVariant"})
#: 再加简繁两属性：內/内、別/别 在 Unihan 里只有这两条边（码位习惯见字形库 11，待用户定）。
UNIHAN_SAME_WIDE = UNIHAN_SAME | {"unihan:kSimplifiedVariant", "unihan:kTraditionalVariant"}


def _unihan_same(sources: frozenset[str] = UNIHAN_SAME):
    """(a, b) → 是否 Unihan 异体（`sources` 里任一属性）。关系层表缺席时恒 False。"""
    try:
        from ..variants import VariantGraph
        g = VariantGraph.load()
    except Exception:
        return lambda a, b: False
    return lambda a, b: a != b and any(s in sources for s in g.sources_of(a, b))


def _same_physical_cell(a: tuple | None, b: tuple | None) -> bool:
    """两个 `match._cell_parts()` 结果是否是同一物理格（2026-09-27 收紧，字形库 12 §六）。

    与 `GlyphMatcher._same_cell_rows` / `CnnCandidates._real_index._excluded` 同口径：
    两边都是重键后的精确格号坐标（非 `v1:`，`parts[4] is True`）时格号差要求 `=0`；
    只要有一边是未确认的 `v1:`（idx 坐标换算、没经形状确认）就保留 ±2 容差兜底。
    `a`/`b` 为 `None`（无法解析，例如跨书 `origin` 条目）时恒不算同格。
    """
    if a is None or b is None or a[:3] != b[:3]:
        return False
    diff = abs(a[3] - b[3])
    if a[4] and b[4]:
        return diff == 0
    return diff <= 2


def run_selfcheck(db_path: str | Path,
                  others: list[tuple[str, str | Path]] = (),
                  font_db: str | Path | None = None,
                  only: set[str] | None = None,
                  progress: bool = False,
                  unihan_variants: bool | frozenset[str] = True) -> dict:
    """体检一本书的库。`others` = [(工作区 id, 库路径)]；`only` 只查这些实例（小集迭代用）。
    `unihan_variants`：Unihan 异体的两字按同字算（不互判 rival）；True = `UNIHAN_SAME`，也可传属性集合。"""
    from .variants import VariantMap
    from .verify import verify_pair_elastic

    t0 = time.time()
    lib = library_rows(db_path)             # 开跑时的库：指纹与各卡图块 sha 都按这一刻记
    # 先查清边不变式（两三分钟）：它一报警，下面的形状比对结论都不可信（库和查询一起残）
    inv = clean_invariant(db_path) if only is None else None
    if progress and inv is not None:
        print(f"清边不变式：{inv['n']} 例里库图再清一遍还删墨 ≥{inv['loss_th']:.0%} 的 {inv['n_bad']} 例"
              f"（{inv['rate']:.2%}）" + ("  ← 报警：清边规则在这本书上删真笔画，先修规则"
                                        if inv["alarm"] else ""), flush=True)
        if inv.get("derived_stale"):
            print(f"派生归一图过期：抽 {inv['derived_checked']} 例有 {inv['derived_stale']} 例与现装 cv 算的不一致。"
                  "这个 glyph.db 是旧版 cv 建的，下面的体检结果不可信，先 `guji glyph-db rebuild`。", flush=True)
    vmap = VariantMap.load()
    uv = (_unihan_same(UNIHAN_SAME if unihan_variants is True else unihan_variants)
          if unihan_variants else (lambda a, b: False))
    mine = load_entries(db_path, "", vmap)
    pool = list(mine)
    for ws, p in others:
        pool.extend(load_entries(p, ws, vmap))
    F = _hog(np.stack([e.norm for e in pool]))
    n_self = len(mine)

    # 本书 v1/v2 同格去重：同一格的另一份不能当自己的同字参照
    c = connect_ro(db_path)
    from .glyph_ledger import _v1_sources
    v1 = _v1_sources(c)             # v1（idx 坐标）刻例的实例 id
    c.close()
    cells = [cell_key(e.instance_id, v1) if not e.origin else f"{e.origin}|{e.instance_id}"
             for e in pool]
    # 同一物理格判据与 GlyphMatcher._same_cell_rows 同口径（2026-09-27 收紧，字形库 12 §六）：
    # 两边都是重键后的精确格号坐标（非 v1:）时格号差要求 =0；只要有一边是未确认的
    # v1:（idx 坐标、没经形状确认）才保留 ±2 容差兜底。
    from .match import _cell_parts
    parts = [_cell_parts(e.instance_id) if not e.origin else None for e in pool]

    def same_cell(i: int, j: int) -> bool:
        return cells[i] == cells[j] or _same_physical_cell(parts[i], parts[j])

    by_sem: dict[tuple[str, str], list[int]] = {}
    for i, e in enumerate(pool):
        by_sem.setdefault((e.origin, e.semantic), []).append(i)

    font = load_font(font_db) if font_db else None
    if font:
        fchars, fnorms = font
        FF = _hog(fnorms)

    cache: dict[tuple[int, int], float] = {}

    def cov(i: int, j: int) -> float:
        k = (i, j) if i < j else (j, i)
        if k not in cache:
            cache[k] = float(verify_pair_elastic(pool[i].norm, pool[j].norm).f1)
        return cache[k]

    findings: list[Finding] = []
    todo = [i for i in range(n_self) if only is None or pool[i].instance_id in only]
    for n, i in enumerate(todo):
        e = pool[i]
        sims = F @ F[i]
        order = np.argsort(-sims)
        neigh = [int(j) for j in order[: KNN_GLOBAL + 4]
                 if int(j) != i and not same_cell(i, int(j))][:KNN_GLOBAL]
        same_self = [j for j in by_sem.get(("", e.semantic), []) if not same_cell(i, j)]
        for grp in [same_self] + [by_sem.get((ws, e.semantic), []) for ws, _ in others]:
            for j in sorted(grp, key=lambda j: -float(sims[j]))[:KNN_SAME]:
                if j not in neigh and j != i:
                    neigh.append(j)

        f = Finding(e.instance_id, e.char, e.provenance, n_same_self=len(same_self))
        for j in neigh:
            o = pool[j]
            v = cov(i, j)
            if o.semantic == e.semantic or uv(o.char, e.char):
                if not o.origin and v > f.best_same_self:
                    f.best_same_self = v
                if v > f.best_same:
                    f.best_same, f.same_peer, f.same_peer_ws = v, o.instance_id, o.origin
            elif not o.origin:
                if v > f.rival:
                    f.rival, f.rival_char, f.rival_peer, f.rival_prov = v, o.char, o.instance_id, o.provenance
            elif v > f.xrival:
                f.xrival, f.xrival_char, f.xrival_peer, f.xrival_ws = v, o.char, o.instance_id, o.origin
        # 本字 × 每套字体（字不在某套里就跳过那套）
        for fname in FONT_SETS:
            fn = font_norm(fname, e.char)
            if fn is None and e.semantic != e.char:
                fn = font_norm(fname, e.semantic)
            if fn is not None:
                f.font_own_by[fname] = round(float(verify_pair_elastic(e.norm, fn).f1), 4)
        if f.font_own_by:
            f.font_own = max(f.font_own_by.values())
        if font:
            fs = FF @ F[i] if FF.shape[1] == F.shape[1] else None
            if fs is not None:
                for k in np.argsort(-fs)[:KNN_FONT]:
                    ch = fchars[int(k)]
                    if ch == e.char or vmap.semantic(ch) == e.semantic or uv(ch, e.char):
                        continue
                    v = float(verify_pair_elastic(e.norm, fnorms[int(k)]).f1)
                    if v > f.font_best:
                        f.font_best, f.font_char, f.font_peer = v, ch, f"font:{ch}"
        assign_flags(f)
        findings.append(f)
        if progress and (n + 1) % 500 == 0:
            print(f"  {n + 1}/{len(todo)}  {time.time() - t0:.0f}s", flush=True)

    # 本书每个字与字体的距离：刻例对本字最优字体 cov 的中位数。整字都低 = 本书这个字的
    # 写法与哪套字体都不同——「最近似码位 / 刻本异写」的首选排查对象（按字，不按例出卡）
    per_char: dict[str, list[float]] = {}
    per_font: dict[str, list[float]] = {}
    for f in findings:
        if f.font_own is not None:
            per_char.setdefault(f.char, []).append(f.font_own)
        for k, v in f.font_own_by.items():
            per_font.setdefault(k, []).append(v)
    char_font = {ch: round(float(np.median(v)), 4) for ch, v in per_char.items()}
    best_font_count: dict[str, int] = {}
    for f in findings:
        if f.font_own_by:
            k = max(f.font_own_by, key=f.font_own_by.get)
            best_font_count[k] = best_font_count.get(k, 0) + 1

    flagged = [f for f in findings if f.flags]
    # 极形近字组（己已巳、日曰、一二…，`groups.registry.GROUPS`）内互撞的卡不出：字组流程专管，
    # 人在体检页看形也分不出（Sheldon 2026-11-03）。只砍「对手全在同一字组」且没有离群旗的卡。
    n_group_pair = sum(1 for f in flagged if group_pair_only(f))
    flagged = [f for f in flagged if not group_pair_only(f)]
    flagged.sort(key=lambda f: -f.score)
    counts: dict[str, int] = {}
    for f in flagged:
        for fl in f.flags:
            counts[fl] = counts.get(fl, 0) + 1
    ref_ids = {i for f in flagged for i in _card_refs(asdict(f))}
    return {
        "db": str(db_path),
        "db_fp": _fingerprint(lib),
        "inst_sha": {i: lib[i][1] for i in sorted(ref_ids) if i in lib},
        "others": [ws for ws, _ in others],
        "font_db": str(font_db) if font_db else None,
        "n_checked": len(findings),
        "n_flagged": len(flagged),
        "flag_counts": counts,
        "human_conflict": sum(f.human_conflict for f in flagged),
        "n_group_pair": n_group_pair,
        "singletons_no_peer": sum(1 for f in findings if f.n_same_self == 0),
        "fonts": {k: {"n": len(v), "median": round(float(np.median(v)), 4),
                      "p10": round(float(np.percentile(v, 10)), 4),
                      "best_for": best_font_count.get(k, 0)} for k, v in per_font.items()},
        "no_font": sum(1 for f in findings if f.font_own is None),
        "char_font": char_font,
        "chars_font_far": sorted((ch for ch, v in char_font.items() if v < FONT_FAR),
                                 key=lambda c: char_font[c]),
        "params": {"TH_OUTLIER": TH_OUTLIER, "TH_RIVAL": TH_RIVAL,
                   "TH_RIVAL_SINGLE": TH_RIVAL_SINGLE, "FONT_TH": FONT_TH,
                   "FONT_MARGIN": FONT_MARGIN, "KNN_GLOBAL": KNN_GLOBAL,
                   "KNN_SAME": KNN_SAME, "KNN_FONT": KNN_FONT, "FONT_FAR": FONT_FAR,
                   "FONT_SETS": list(FONT_SETS)},
        "clean_invariant": inv,
        "seconds": round(time.time() - t0, 1),
        "findings": flagged,
        "all": findings,
    }


def _same_group(a: str | None, b: str | None) -> bool:
    if not a or not b or a == b:
        return False
    from ..groups.registry import GROUPS
    return any(a in g.members and b in g.members for g in GROUPS.values())


def group_pair_only(f) -> bool:
    """这张卡的对手（本书他字 / 他书他字 / 字体）是不是全和本字同在一个极形近字组里，且没有离群旗。

    `f` 是 `Finding` 或 findings.jsonl 的一行（dict）。是 → 不出卡（见 `run_selfcheck`）。"""
    g = f.get if isinstance(f, dict) else lambda k, d=None: getattr(f, k, d)
    flags = set(g("flags") or [])
    if not flags or "outlier" in flags:
        return False
    rivals = [g(c) for fl, c in (("rival", "rival_char"), ("rival_xbook", "xrival_char"),
                                 ("font_rival", "font_char")) if fl in flags]
    return bool(rivals) and all(_same_group(g("char"), r) for r in rivals)


# ── 落盘与白名单 ─────────────────────────────────────────


def out_dir() -> Path:
    from ..core.workspace import glyph_db_path
    return Path(glyph_db_path()).parent / "glyph_selfcheck"


def save(result: dict, out: Path | None = None) -> Path:
    out = out or out_dir()
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "findings.jsonl", "w", encoding="utf-8") as fh:
        for f in result["findings"]:
            d = asdict(f)
            d["score"] = f.score
            d["key"] = f.key()
            shas = result.get("inst_sha") or {}
            d["sha"] = shas.get(f.instance_id)
            d["peer_sha"] = {i: shas[i] for i in _card_refs(d)[1:] if i in shas}
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
    meta = {k: v for k, v in result.items() if k not in ("findings", "all", "inst_sha")}
    meta["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    (out / "summary.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    return out


def load_findings(out: Path | None = None) -> tuple[dict, list[dict]]:
    out = out or out_dir()
    meta_p, f_p = out / "summary.json", out / "findings.jsonl"
    if not f_p.exists():
        return {}, []
    meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}
    with open(f_p, encoding="utf-8") as fh:
        rows = [json.loads(l) for l in fh if l.strip()]
    return meta, rows


# ── 库指纹（GUJI-710）────────────────────────────────────

STALE_MSG = "体检结果已过期（库已变），请重跑 guji glyph-db selfcheck"


def library_rows(db_path: str | Path) -> dict[str, tuple[str, str]]:
    """本书套刻例（与 `load_entries` 同口径：去掉字体域）→ {实例 id: (字, 图块 sha256 前 16 位)}。"""
    c = connect_ro(db_path)
    try:
        fe = {r[0] for r in c.execute("SELECT edition_tag FROM sources WHERE kind='font'")}
        rows = c.execute(
            "SELECT e.instance_id, g.char, g.edition_tag, i.patch_png "
            "FROM exemplars e JOIN glyphs g ON g.glyph_id=e.glyph_id "
            "JOIN instances i ON i.instance_id=e.instance_id").fetchall()
    finally:
        c.close()
    return {iid: (ch, hashlib.sha256(bytes(png)).hexdigest()[:16])
            for iid, ch, ed, png in rows
            if not (ed in fe or str(ed).startswith("font:"))}


def _fingerprint(lib: dict[str, tuple[str, str]]) -> str:
    """`k1:<刻例数>:<哈希>`：(实例 id, 字, 图块 sha) 排序后取 sha256 前 16 位。
    复制、VACUUM、从中心库重建都不变；进库、撤库、改字、id 换了图都变。"""
    h = hashlib.sha256()
    for iid in sorted(lib):
        h.update(json.dumps([iid, *lib[iid]], ensure_ascii=False).encode("utf-8"))
        h.update(b"\n")
    return f"k1:{len(lib)}:{h.hexdigest()[:16]}"


def library_fingerprint(db_path: str | Path) -> str:
    return _fingerprint(library_rows(db_path))


def _card_refs(d: dict) -> list[str]:
    """一张卡涉及的本书刻例：本例在前，再是本书对手、本书同字参照（他书、字体的不算）。"""
    out = [d["instance_id"]]
    for k in ("rival_peer",):
        if d.get(k):
            out.append(d[k])
    if d.get("same_peer") and not d.get("same_peer_ws"):
        out.append(d["same_peer"])
    return list(dict.fromkeys(out))


def freshness(meta: dict, rows: list[dict], db_path: str | Path) -> dict:
    """体检结果对当前库还作不作数（见模块头「库指纹」）。

    返回 `{"fresh": bool, "reason": str, "db_fp": 当前指纹, "drop": {不出的卡 key}}`。
    `fresh=False` 时整份不出卡；`drop` 是撤了、改了字的刻例所在的卡。"""
    out = {"fresh": True, "reason": "", "db_fp": None, "drop": set()}
    if not rows:
        return out
    rec = meta.get("db_fp")
    if not rec:
        out.update(fresh=False, reason="这份结果没有库指纹（旧版 selfcheck 算的）")
        return out
    lib = library_rows(db_path)
    cur = out["db_fp"] = _fingerprint(lib)
    if cur == rec:
        return out
    moved: list[str] = []
    for r in rows:
        shas = {r["instance_id"]: r.get("sha"), **(r.get("peer_sha") or {})}
        chars = {r["instance_id"]: r.get("char"), r.get("rival_peer"): r.get("rival_char")}
        for iid in _card_refs(r):
            now = lib.get(iid)
            if now is None:                          # 撤了
                out["drop"].add(r["key"])
                continue
            sha = shas.get(iid)
            if sha is None or now[1] != sha:         # 没记 sha，或 id 换了图
                moved.append(iid)
            elif iid in chars and chars[iid] and now[0] != chars[iid]:
                out["drop"].add(r["key"])            # 改了字：这张卡的前提变了
    if moved:
        out.update(fresh=False, reason=f"{len(set(moved))} 个刻例 id 对应的图与体检时不同"
                                       f"（例 {sorted(set(moved))[0]}；刻例重排编号？）"
                                       f"；体检时库 {rec}，现在 {cur}")
    return out


def decisions(out: Path | None = None) -> dict[str, dict]:
    """已裁的卡：{key: 最后一条裁决}（`glyph_audit` 消费者写的 decisions.jsonl）。"""
    p = (out or out_dir()) / "decisions.jsonl"
    got: dict[str, dict] = {}
    if p.exists():
        with open(p, encoding="utf-8") as fh:
            for l in fh:
                if l.strip():
                    d = json.loads(l)
                    got[d["key"]] = d
    return got


def sibling_libraries() -> list[tuple[str, Path]]:
    """兄弟工作区的字形库 [(工作区 id, 库路径)]，不含当前工作区。"""
    from ..core.workspace import GLYPH_DB_REL, discover_workspaces, workspace_root
    cur = workspace_root()
    cur = cur.resolve() if cur else None
    out = []
    for w in discover_workspaces(cur):
        p = Path(w["path"])
        if cur is not None and p.resolve() == cur:
            continue
        if (p / GLYPH_DB_REL).exists():
            out.append((w["id"], p / GLYPH_DB_REL))
    return out


def pick_font_db(*dbs) -> Path | None:
    """第一个带字体域的库（字体字形与书无关，哪本书的库里导过都一样）。"""
    for p in dbs:
        c = connect_ro(p)
        try:
            if c.execute("SELECT 1 FROM sources WHERE kind='font' LIMIT 1").fetchone():
                return Path(p)
        finally:
            c.close()
    return None
