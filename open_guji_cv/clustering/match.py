"""字形库优先匹配器（glyph_db_first_design.md §2 的主干件）。

每个新实例先与已验证字形库做匹配，`verify_pair_elastic` 三档判决直接沿用：

- same（完美匹配）→ 继承库条目的 surface char，识别完成；
- unsure → 命中条目的字进候选集（带 cov 当先验），交 OCR+上下文裁决；
- diff → 纯 OCR+上下文分支（可能是库中没有的新字）。

两道库级护栏（设计 §3，簇级传播错标的教训）：

1. **never-match 表**：形近漏网家族（諭/論、大/太…）的条目互相永不
   判 same——只要库里存在对家的字，命中即降档 unsure，强制走候选+
   上下文。几何判据打不过的敌人交给语义层。
2. **同档冲突降档**：same 档同时命中两个不同的字（库内不自洽，或查询
   本身骑在两字之间）→ 降档 unsure，两个字都进候选。

证据纪律：每次匹配返回完整 `MatchResult`（匹配了哪个条目、cov/wmax、
候选先验、触发了哪条护栏），调用方**必须**随标注结果一起落盘——
库条目改判时靠它重放受影响实例，纠错才能局部化。
"""

from __future__ import annotations

from open_guji_cv.cv_root import cv_root
import dataclasses
import os
import time
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

from .features import get_feature
from .near_shape import NearShapeConfig, decide_pair, trigger_pair
from .verify import (COV_HIGH, ELASTIC_COV_HIGH, MISS_WMAX,
                     verify_pair_cov, verify_pair_elastic)

# 形近家族表搬到 confusable.py 了（三张表：手工核过的 / 人裁确认的 / 字体
# 自动跑的，各自门槛不同的理由写在那边的模块注释里）。这里保留
# `NEVER_MATCH_FAMILIES` 的再导出：seeding.NEAR_FORM_CHARS 与
# build_clustering_dataset.py 的难例对生成都引它，**只认手工那张**——
# 那边命中要拦掉采信通道，代价高，不能拿自动表去喂。
from .confusable import NEVER_MATCH_FAMILIES, partners as _partners  # noqa: F401

# 匹配侧的降档护栏用**并起来的那张**：命中只是 same → unsure，还有候选 +
# 上下文兜底，代价低，宁可多拦。留出实测（eval_guard_ceiling.py）：
# 闸 0.9933 / recall 0.196 → 闸 0.9809 / recall 0.544，precision 仍 0.999。
_PARTNER: dict[str, frozenset[str]] = _partners()


# ## 按形区分四对：局部部件比对（2026-09-27，任务书 R-形近四对）
#
# 用户裁定（字形库 11 §〇）：强/強、却/卻、回/囘、并/幷 两形都能区分，不按书
# 统一、算法要学会分。整字相似度分不开是已知负结果（g3g4_error_analysis §核心
# 负结果）——`_PARTNER` 护栏只能把它们一起降成 unsure、两个字都进候选，
# 决胜靠下游 OCR/上下文。这里加一条**只在这四对命中时生效**的局部信号：
# 命中对里差异部件所在的固定分区（不是全局阈值，只影响这 8 个字自己的候选
# 排序），拿查询图与库里两个候选字各自的刻例在这个窗口内的墨迹重合度
# （Dice）决胜。区域按语义定死（不是拟合出来的）：
#
# - 强/強、却/卻：⿰ 结构，共享部件在左（弓 / 谷-类），差异部件在右
#   （强/強 doc 8 的"弓/虽旁"、却/卻 doc 8 的"卩/⼙"都在字的右半）；
# - 回/囘：⿴ 结构，外框共享，差异是框内内容（doc 8"口中口/已"）；
# - 并/幷：doc 8"并/幷上部"——差异是上半到中段那条横笔连不连
#   （幷比并多一笔贯通的"一"，见 scratchpad 实测 v2:bxgb:17:7:12 vs 26:5:3）。
#
# 负结果：想用字体渲染两两对齐后自动求 diff bbox（不用手定分区），结果两个
# 字哪怕结构近乎一样，弹性对齐后残差仍铺满几乎整个 64×64 画布（笔画粗细/
# 微小错位到处都留痕），求不出一个紧凑的差异框——放弃，改用上面这种按
# 语义写死的固定分区（任务书原话允许"IDS 框或固定分区"二选一）。
_SHAPE_DECIDE_PAIRS: tuple[tuple[str, str], ...] = (
    ("强", "強"), ("却", "卻"), ("回", "囘"), ("并", "幷"),
)
_SHAPE_PAIR_OF: dict[str, tuple[str, str]] = {}
for _a, _b in _SHAPE_DECIDE_PAIRS:
    _SHAPE_PAIR_OF[_a] = (_a, _b)
    _SHAPE_PAIR_OF[_b] = (_a, _b)

#: 每对的差异窗口，(y0, y1, x0, x1)，坐标是 `normalize.NORM_SIZE`（64）归一
#: 图块的像素坐标。窗口故意留宽——宁可多包一点共享部件，不要切太紧漏掉
#: 差异笔画的边缘（归一有量化抖动）。
_SHAPE_BOX: dict[frozenset, tuple[int, int, int, int]] = {
    frozenset(("强", "強")): (0, 64, 28, 64),
    frozenset(("却", "卻")): (0, 64, 28, 64),
    frozenset(("回", "囘")): (10, 54, 14, 50),
    frozenset(("并", "幷")): (6, 36, 0, 64),
}

_FONTS_DIR = cv_root() / "fonts" / "jigmo"


@lru_cache(maxsize=16)
def _shape_font_template(char: str) -> np.ndarray | None:
    """形近对里没有真刻例时的兜底：拿字体渲染当唯一代表（懒加载、按字缓存）。

    只在 `_local_shape_score` 库里一条对应字的刻例都找不到时才用——比如
    bxgb 库目前 `囘` 一例真刻例都没有（回/囘 3 例全标 `回`，用户 09-27 裁 2
    例该改判），没有它就没法跟候选决胜。字体渲染走跟刻本同一条归一管线
    （`to_canonical` → `normalize_patch`），几何上可比。"""
    paths = sorted(_FONTS_DIR.glob("Jigmo*.ttf"))
    if not paths:
        return None
    from .font_glyphs import FontRenderer
    from .normalize import normalize_patch
    renderer = FontRenderer(paths)
    canon = renderer.render(char)
    if canon is None:
        return None
    return normalize_patch(canon)


def _crop_dice(a: np.ndarray, b: np.ndarray) -> float:
    """窗口内墨迹重合度（Dice）。两边窗口都是空白当满分——共享部件本就该在
    窗口外，窗口内两边都没墨不代表谁更像谁，不该罚。"""
    na, nb = int(a.sum()), int(b.sum())
    if na == 0 and nb == 0:
        return 1.0
    if na == 0 or nb == 0:
        return 0.0
    inter = int(np.logical_and(a, b).sum())
    return 2.0 * inter / (na + nb)


class MatchTimeout(Exception):
    """单格匹配超过时间预算（`match(deadline=)`）。"""


@dataclass
class MatchResult:
    """一次库匹配的完整证据（设计 §3 纪律 1：逐实例证据，不做盲传播）。"""
    verdict: str                    # "same" | "unsure" | "diff"
    char: str | None                # same 档：继承的 surface char
    matched_id: str | None          # same 档：命中的库条目实例 id
    cov: float                      # same 档命中的覆盖率（或最好一次验证）
    wmax: float                     # 同上的窗口残差
    candidates: list[tuple[str, float]] = field(default_factory=list)
    #                               # unsure 档：字 → cov 先验，降序
    guard: str | None = None        # 触发的护栏："never_match" | "conflict"
    n_verified: int = 0             # 本次做了几对 verify
    near_shape: dict | None = None  # 近形决胜证据（`near_shape.NearShapeDecision.to_dict`）；没开/没触发为 None
    cand_ids: dict = field(default_factory=dict)
    #                               # 字 → 给出该字候选分的那条刻例实例 id（不进 to_dict；glyph_match 按最终候选次序写进 MatchRec.cand_ids）
    same_hits: tuple = ()           # same 档：全部判 same 的库条目 (id, cov, wmax)，cov 降序。只给
    #                               # Step5-a 挑「本书优先」用（借来的刻例降一档，共享方案 S6），不进 to_dict
    img_self: list | None = None    # 按图摘自证（12-25 CV3）：None＝没查（匹配器没挂 machine_rows／GUJI_IMG_SELF=0／没传 exclude_id）；[]＝查过没命中；
    #                               # [[刻例号, "machine"|"other"], …]＝本格被摘掉的同图刻例（machine＝机器／AI 来路，other＝人裁或不明），写全（≤IMG_SELF_TOPN）
    img_self_top: tuple | None = None  # (字, 分)：摘之前相似度最高的被摘刻例，且分高于摘后库里最高分才有（＝摘掉的刻例本来是首位）。不进 to_dict
    near_shape_shadow: tuple | None = None  # (候选, 证据)：AI 判／来源已撤的刻例也算原型时近形决胜的胜局。
    #                               # **只给 Step5-a 查拦截用，不能当放行依据**，不进 to_dict

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "char": self.char,
                "matched_id": self.matched_id,
                "cov": round(self.cov, 4), "wmax": self.wmax,
                "candidates": [[c, round(v, 4)] for c, v in self.candidates],
                "guard": self.guard, "n_verified": self.n_verified,
                **({"near_shape": self.near_shape} if self.near_shape is not None else {})}


def _cell_parts(iid: str, amap: dict[str, str] | None = None):
    """实例 / 字位 id → (册, 页, 列, 格号, 格号是否精确)。

    `amap`：册旧名→新名（`core.volume_alias.alias_map`，册 yaml 的 `aliases`）。给了就把册名
    换成新名再返回，库里挂旧名的刻例（`vol01:…`、`v2:bxgb:…`）与改名后的格（`01:…`、`1:…`）
    认作同一册——不换的话摘自证按字面比册名，改名后整册自证放行（2026-11-30，殿本 01 实测
    24396 格里 12644 格命中本格自己）。

    `v2:`（人裁）与裸 `<册>:页:列:格号`（现管线播种/机器准入）都是重键后的
    **格号坐标**，精确（`exact=True`）。`v1:` 前缀（四庫旧管线约 250 例没对上
    现格的旧刻例）是 **idx 坐标**，按 idx+1 换算成格号，但没经形状确认，
    `exact=False`（2026-09-27，字形库 12 §六）。a/b 子格都认。认不出返回 None。
    """
    p = iid.split(":")
    exact = True
    if p and p[0] == "v2":
        p = p[1:]
    elif p and p[0] == "v1":
        p = p[1:]
        exact = False
    if len(p) != 4:
        return None
    b, pg, col, sl = p
    if amap:
        b = amap.get(b, b)
    sl = sl.rstrip("ab")
    if not (pg.isdigit() and col.isdigit() and sl.isdigit()):
        return None
    slot = int(sl) if exact else int(sl) + 1
    return b, int(pg), int(col), slot, exact


# ── 同一物理格的判定（2026-12-23，CV3；口径 CV0 定）──────────────────────────────
#: 本页格→u（`{格号: u}`，来自字格身份账）。`GlyphMatchStep.run_page` 每页开头设、收尾清；没设＝全空＝只按格号坐标认（旧行为）。
#: 放模块级而不放匹配器上：产线里匹配器会被浅拷贝成刻本子库、再包几层，挂在实例上的会各拿一份旧的。
_PAGE_CELL_U: dict = {}


def _nb(b: str) -> str:
    """册名比较用：纯数字册名按数值认（`02`≡`2`，口径同 `core.volume_alias.same_number`）；带字母的原样。"""
    return str(int(b)) if b.isdigit() else b


def _vol_of(iid: str, amap=None):
    """实例号／格号里的册名（`v2:`／`v1:` 前缀去掉；格号 -1 等特殊格也取得到）；认不出＝None。"""
    p = str(iid).split(":")
    if p and p[0] in ("v1", "v2"):
        p = p[1:]
    if len(p) != 4:
        return None
    return amap.get(p[0], p[0]) if amap else p[0]


def set_page_cell_u(umap) -> None:
    """设置（或清空）本页 {格号: u}，`same_physical_cell` 的本格一侧读它。"""
    global _PAGE_CELL_U
    _PAGE_CELL_U = dict(umap) if umap else {}


def page_cell_u(cell_id: str):
    return parse_u(_PAGE_CELL_U.get(cell_id))


def parse_u(x):
    """u 的写法统一成正整数：整数 `1548`、`"1548"`、`"u1548"` 都认；布尔、非正、认不出＝None。"""
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, int):
        return x if x > 0 else None
    t = str(x).strip()
    if t[:1] in ("u", "U"):
        t = t[1:]
    return int(t) if t.isdigit() and int(t) > 0 else None


#: 按图摘自证（2026-12-24，CV3，CV0 定；12-25 CV4 改成**不分来路**）：库里的刻例，只要它的归一图与本格归一图**近乎逐像素相同**，
#: 不管键绑在哪一格、也不管来路是机器／AI／用户点过的，都当本格自己摘掉（错绑刻例在图所属的那格不摘，等于自己给自己作证；
#: 殿本 198 条错绑刻例里 189 条来路是 human，只摘机器挡不住）。判同一块：整图相等（等价于 sha 相同）直接算，不等再看不同像素占比 ≤ `IMG_SELF_DIFF`。
#: 门槛要严，免得误摘同书里长得像的别格。**只摘「给本格作证」这一项**：用户对本格的人裁走另一条路（char_decide 的人裁），不受影响；
#: 被摘的用户刻例仍留在库里给别的格当刻例用，命中记日志（tag=excluded_human），见 `GlyphMatcher.machine_rows`（只用来标来路）。
IMG_SELF_DIFF = 0.01
#: 墨少的字（「一」「二」，墨 150–250 像素）1% 面积只有 40 来个像素，别册别格的另一个「一」也进得来：回放 4 册 4,922 格里面积差 ≤1% 的 6 条
#: 命中全是这样的跨册误命中（不同像素占墨并集 14–19%）；真同图（殿本册 01 p88，错绑刻例）只占 7%。所以再加一条：不同像素 ≤ 两图墨并集的 `IMG_SELF_INK_REL`。
IMG_SELF_INK_REL = 0.10
IMG_SELF_TOPN = 5


#: `row_cell_meta` 的特殊返回：别书来的刻例（共用库 promote），不参与「同一物理格」判定。
FOREIGN = ("foreign", None)


def row_cell_meta(evidence, event_u=None):
    """刻例证据 → (u, cell_now)。u 取 `evidence.u`，没有取来源事件（`evidence.event`）的 u（`event_u`＝{事件号: u}）；
    `cell_now` 写成 `u<数>`（脉经 25 条旧写法）当 u 认、写「无」当没有。都没有 → (None, None)。"""
    if isinstance(evidence, str):
        try:
            import json as _j
            evidence = _j.loads(evidence)
        except ValueError:
            return None, None
    if not isinstance(evidence, dict):
        return None, None
    if evidence.get("promoted_from"):
        return FOREIGN         # 共用库提升来的刻例：来自别的书，册名／u／格号都是别书的，永远不是本册这一格
    u = parse_u(evidence.get("u"))
    now = evidence.get("cell_now")
    now = str(now).strip() if now is not None else None
    if now:
        nu = parse_u(now) if now[:1] in ("u", "U") else None
        if nu is not None:
            u = u if u is not None else nu
            now = None
        elif now == "无":
            now = None
    else:
        now = None
    if u is None and event_u:
        u = parse_u(event_u.get(str(evidence.get("event") or "")))
    return u, now


def same_physical_cell(cell_id: str, cell_u, row_id: str, row_u=None, row_now=None, amap=None) -> bool:
    """库里这一行（`row_id`）与待查的格（`cell_id`）是不是**同一物理格**——摘自证、放行判「首位刻例是本格自己」两处共用这一个函数。

    1. 两边都有 u：**只按 u**（相等＝同一格，不等＝不是，不再看格号）；
    2. 任一边没有 u：刻例 id 的格号命中（两边精确格号差 0；有一边是 `v1:` idx 坐标留 ±2，同旧口径）**或** `row_now`（刻例
       `evidence.cell_now`，现址完整格号，不核页表 rev）命中本格，取并集。`cell_now` 只读不放开：它不能把格号已命中的行放出去。
    `amap`：册旧名→新名。"""
    if row_u == "foreign":
        return False                 # 别书借来的刻例：同册名同格号也不是本书这一格
    if cell_u is not None and row_u is not None:
        qv, rv = _vol_of(cell_id, amap), _vol_of(row_id, amap)
        if qv is not None and rv is not None:
            # u 每册各自发号：先比册，不同册（含借库借来的别书刻例）一律不是同一格
            return _nb(qv) == _nb(rv) and cell_u == row_u
        # 册认不出（波浪线旧写法等）：不敢拿 u 判，退回格号∪cell_now
    if cell_id == row_id:
        return True
    q = _cell_parts(cell_id, amap)
    if q is None:
        return False
    k = _cell_parts(row_id, amap)
    if k is not None and _nb(k[0]) == _nb(q[0]) and k[1:3] == q[1:3] and abs(k[3] - q[3]) <= (0 if (q[4] and k[4]) else 2):
        return True
    if row_now:
        n = _cell_parts(row_now, amap)
        if n is not None and _nb(n[0]) == _nb(q[0]) and n[1:3] == q[1:3] and n[3] == q[3]:
            return True
    return False


def row_meta_from_db(db_path, event_u=None, ids=None) -> dict:
    """字形库 admissions → {实例号: (u, cell_now)}（只收至少有一项的）。`ids` 给了只查这些。读不到库 → {}。"""
    import sqlite3
    from pathlib import Path
    if not db_path or not Path(db_path).exists():
        return {}
    out: dict = {}
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as c:
            if ids is None:
                it = c.execute("SELECT instance_id, evidence FROM admissions WHERE evidence IS NOT NULL")
                chunks = [it]
            else:
                L = sorted(ids)
                chunks = [c.execute("SELECT instance_id, evidence FROM admissions WHERE evidence IS NOT NULL AND instance_id IN (%s)"
                                    % ",".join("?" * len(L[i:i + 500])), L[i:i + 500]) for i in range(0, len(L), 500)]
            for it in chunks:
                for iid, ev in it:
                    if not isinstance(ev, str) or ('"u"' not in ev and "cell_now" not in ev and '"event"' not in ev and "promoted_from" not in ev):
                        continue
                    u, now = row_cell_meta(ev, event_u)
                    if u is not None or now:
                        out[str(iid)] = (u, now)
    except sqlite3.Error:
        return {}
    return out


class GlyphMatcher:
    """内存字形索引：kNN(特征) 粗排 → verify_pair_elastic 精验 → 三档判决。

    与 GlyphDB（SQLite，跨书持久层）解耦：本类只管「一批已验证
    (id, char, 归一图) → 匹配判决」，基准协议与册内增量识别都用它；
    持久层在外面负责准入（provenance）与落盘。
    """

    def __init__(self, feature_backend: str = "hog", k: int = 10,
                 cov_high: float | None = None,
                 miss_wmax: float = MISS_WMAX,
                 verify_method: str = "elastic",
                 local_shape_rerank: bool = False,
                 near_shape: NearShapeConfig | None = None,
                 trusted_ids: set[str] | None = None):
        self._feature = get_feature(feature_backend)
        self._verify = (verify_pair_elastic if verify_method == "elastic"
                        else verify_pair_cov)
        if cov_high is None:      # 两个判据各标各的闸，别互相借用
            cov_high = (ELASTIC_COV_HIGH if verify_method == "elastic"
                        else COV_HIGH)
        self.verify_method = verify_method
        self.k = k
        self.cov_high = cov_high
        self.miss_wmax = miss_wmax
        self._ids: list[str] = []
        #: {实例号: (u, cell_now)}，同一物理格判定用（`same_physical_cell`）；没有＝空，只按格号坐标认。装库的人填（`row_meta_from_db`）。
        self.row_meta: dict = {}
        self._chars: list[str] = []
        self._patches: list[np.ndarray] = []
        self._feats: list[np.ndarray] = []
        self._F: np.ndarray | None = None      # _feats 堆成的矩阵缓存（add 时失效）
        self._char_set: set[str] = set()
        # 护栏 1 要不要求「对家的字已经在库里」。
        #
        # 曾经要求过，是个**盲区**：库里有 千、没有 干 时，第一个 干 进来，
        # 匹配判 same→千，而护栏去查「千 的对手 干 在不在库里」——不在，
        # 于是不拦。可这正是会出错的那一刻：一个字**第一次出现**时，库里
        # 只有它的形近对家，没有它自己。闸放到 0.97 实测，两条错配
        # （vol01:43:1:4 干←千、vol02:145:6:17 長←畏）**全是这个形态**，
        # 而 干/千、長/畏 两对在形近表里都在（0.999 / 0.9915），表没漏，
        # 是这个 `& self._char_set` 把护栏关掉了。
        # 默认改成不要求；GUJI_GUARD_IN_DB=1 可切回老行为做对照。
        self.guard_needs_partner_in_db = os.environ.get("GUJI_GUARD_IN_DB") == "1"
        # 按形区分四对的局部部件决胜（模块头「按形区分四对」）。缺省关——
        # 任务书要求「别动全局阈值」，这条只在显式开启时改候选排序，且只
        # 影响候选首位落在这 8 个字上的那些查询，别的字一格都不碰。
        self.local_shape_rerank = local_shape_rerank
        # 近形决胜（clustering/near_shape.py）。None = 关，行为逐位不变。
        # `trusted_ids`：哪些库条目算「人裁刻例」可拿来建原型；None = 全算（评测集全是金标时用）。
        self.near_shape = near_shape
        self.trusted_ids = trusted_ids

    per_char: int = 0
    """kNN 每个字（码位）最多取几个刻例进精验（2026-11-06，Sheldon）。0 = 不限（缺省，行为逐位不变）。
    不限时相似度前 k 名常常全是同一个字的刻例，形近的别的字进不了精验，候选与分差都失真；限了以后
    按相似度从高往低取，同字满额就跳过，直到凑满 k 个（在前 `per_char_pool` 名里找）。"""
    per_char_pool: int = 400
    per_char_top: int = 0
    """相似度第一名那个字的限额（0＝同 `per_char`）。设大一些＝首选字多验几个刻例（same 档要的是同字里最像的那一个），
    其余字各验 `per_char` 个当对手。"""

    def _diverse_top(self, sims: np.ndarray, excl: set[int]) -> list[int]:
        """相似度从高到低取 k 个刻例，每字至多 `per_char` 个（见 `per_char`）。"""
        n = len(sims)
        pool = min(n, max(self.per_char_pool, self.k))
        cand = np.argpartition(-sims, pool - 1)[:pool] if pool < n else np.arange(n)
        cand = cand[np.argsort(-sims[cand], kind="stable")]
        cnt: dict[str, int] = {}
        out: list[int] = []
        first: str | None = None
        for j in cand:
            j = int(j)
            if j in excl:
                continue
            c = self._chars[j]
            if first is None:
                first = c
            cap = (self.per_char_top or self.per_char) if c == first else self.per_char
            if cnt.get(c, 0) >= cap:
                continue
            cnt[c] = cnt.get(c, 0) + 1
            out.append(j)
            if len(out) >= self.k:
                break
        return out

    def __len__(self) -> int:
        return len(self._ids)

    def add(self, instance_id: str, char: str, norm: np.ndarray,
            feat: np.ndarray | None = None) -> None:
        """入库一个已验证实例。feat 可传预计算特征（批量场景省重复提取）。"""
        if feat is None:
            feat = self._feature.extract(norm[None, ...])[0]
        self._ids.append(instance_id)
        self._chars.append(char)
        self._patches.append(norm)
        self._feats.append(np.asarray(feat, dtype=np.float32))
        self._F = None
        self._char_set.add(char)
        self._rows_of = None

    def library_matrix(self) -> np.ndarray:
        """整库特征矩阵（N×D float32）。

        性能（2026-09-14）：库有几万条时 `np.asarray(self._feats)` 每次要把整张特征表重新堆一遍
        （一页 179 字位 6.3s，占 Step5-a 43%）。堆一次缓存起来，`add()` 时失效；矩阵内容逐位相同。"""
        F = getattr(self, "_F", None)          # getattr：测试里有绕过 __init__ 构造的 matcher
        if F is None or F.shape[0] != len(self._feats):
            F = np.asarray(self._feats)
            self._F = F
        return F

    def _vol_aliases(self) -> dict[str, str]:
        """册旧名→新名（读当前工作区 `books/*.yaml` 的 `aliases`，每个 matcher 读一次）。
        没有工作区或没有任何册写 aliases 时是空表，摘自证与改名前逐位相同。"""
        amap = getattr(self, "_amap", None)      # getattr：测试里有绕过 __init__ 构造的 matcher
        if amap is None:
            from ..core.volume_alias import alias_map
            try:
                amap = alias_map(None)
            except (OSError, ValueError):
                amap = {}
            self._amap = amap
        return amap

    def _same_cell_rows(self, cell_id: str) -> set[int]:
        """库里与 ``cell_id`` 是**同一个物理格**的所有行（2026-09-26，字形库 08；
        2026-09-27 v1 重键后收紧，字形库 12 §六）。

        同一格在库里不止一种 id：人裁 ``v2:<格>``、播种/机器准入 ``<格>``、四庫 v1 旧管线
        ``<册>:页:列:idx``（``v1:`` 前缀，idx 从 0，按 idx+1 换算格号）。v1 重键之后
        ``v2:``／裸格号前缀都已经是**精确的格号坐标**——两边都精确时格号差要求 ``=0``，
        不然「同列相邻两格恰是同一字」这条真证据会被平白摘掉（08 卡记的代价，v1 重键前
        格号坐标不可信、只能靠 ±2 兜底防自证；重键后前缀是 ``v1:`` 的约 250 例仍是
        idx 换算来的、没经形状确认，**这些仍按 ±2 兜底**）。所以：只要 ``cell_id`` 与某一行
        两边都是精确坐标，格号差必须 ``=0``；只要有一边是未确认的 ``v1:``，保留 ±2 容差。
        """
        amap = self._vol_aliases()
        q = _cell_parts(cell_id, amap)
        if q is None:
            return {j for j, iid in enumerate(self._ids) if iid == cell_id}
        # 按 (册, 页, 列) 分桶（2026-10-20，提速）：原来每格把整库 1.8 万条 id 扫一遍，
        # 占 Step5-a 约 6%；结果是同一个集合。
        index = getattr(self, "_cell_index", None)
        if index is None or getattr(self, "_cell_index_n", -1) != len(self._ids):
            index = {}
            for j, iid in enumerate(self._ids):
                k = _cell_parts(iid, amap)
                if k is not None:
                    index.setdefault((_nb(k[0]),) + k[1:3], []).append(j)
            self._cell_index = index
            self._cell_index_n = len(self._ids)
        meta = getattr(self, "row_meta", None) or {}
        by_u = now_idx = None
        if meta:
            aux = getattr(self, "_cell_aux", None)
            if aux is None or aux[0] is not self._ids or aux[1] != len(self._ids) or aux[2] is not meta:
                by_u, now_idx = {}, {}
                for j, iid in enumerate(self._ids):
                    m = meta.get(iid)
                    if not m:
                        continue
                    if m[0] is not None:
                        by_u.setdefault(m[0], []).append(j)
                    n = _cell_parts(m[1], amap) if m[1] else None
                    if n is not None:
                        now_idx.setdefault((_nb(n[0]),) + n[1:3], []).append(j)
                self._cell_aux = (self._ids, len(self._ids), meta, by_u, now_idx)
            else:
                by_u, now_idx = aux[3], aux[4]
        qu = page_cell_u(cell_id)
        qk = (_nb(q[0]),) + q[1:3]
        cand = set(index.get(qk, ()))
        if meta:
            cand.update(now_idx.get(qk, ()))
            if qu is not None:
                cand.update(by_u.get(qu, ()))
        rows = set()
        for j in cand:
            iid = self._ids[j]
            m = meta.get(iid) if meta else None
            if same_physical_cell(cell_id, qu, iid, m[0] if m else None, m[1] if m else None, amap):
                rows.add(j)
        return rows

    def extract(self, patches: np.ndarray) -> np.ndarray:
        """暴露特征提取，供调用方批量预计算后喂给 add()。"""
        return self._feature.extract(patches)

    def _img_self_stats(self, norm, top, same_rows, exclude_id) -> None:
        """回放量误差用（`GUJI_IMG_SELF_STATS=<路径>`）：本格前 N 名邻居和本格自己的旧刻例（按格号／u 认出的同格行）到本格归一图的不同像素占比，逐行追加 json。"""
        import json
        path = os.environ.get("GUJI_IMG_SELF_STATS")
        if not path:
            return
        mr = getattr(self, "machine_rows", None)
        with open(path, "a", encoding="utf-8") as fh:
            for kind, rows in (("neighbor", [int(j) for j in top]), ("same_cell", sorted(int(j) for j in same_rows))):
                for rank, j in enumerate(rows):
                    a = self._patches[j]
                    d = None if a.shape != norm.shape else float(np.count_nonzero(a != norm)) / a.size
                    ink_q = int(np.count_nonzero(norm)); ink_r = int(np.count_nonzero(a))
                    uni = int(np.count_nonzero((a != 0) | (norm != 0))) if a.shape == norm.shape else None
                    ds = None
                    if a.shape == norm.shape:                      # 平移 ±2 像素内的最小差（重切后裁图略挪）
                        b = norm != 0
                        ds = min(float(np.count_nonzero(np.roll(np.roll(a != 0, dy, 0), dx, 1) != b)) / a.size
                                 for dy in range(-2, 3) for dx in range(-2, 3))
                    if kind == "neighbor" and d is not None and d > float(os.environ.get("GUJI_IMG_SELF_STATS_MAX", "1")):
                        continue                                   # 只记差异不大的邻居（全册回放省盘）
                    fh.write(json.dumps({"cell": exclude_id, "row": self._ids[j], "kind": kind, "rank": rank, "diff": d,
                                         "ink_q": ink_q, "ink_r": ink_r, "union": uni, "diff_s2": ds,
                                         "char": self._chars[j], "machine": bool(mr is not None and self._ids[j] in mr),
                                         "size": int(norm.size)}, ensure_ascii=False) + "\n")

    def _img_self_rows(self, norm: np.ndarray, sims: np.ndarray, exclude_id: str | None, same_rows=()) -> set[int]:
        """按图摘自证：相似度前 `IMG_SELF_TOPN` 行里，归一图与 `norm` 近乎逐像素相同的行（见 `IMG_SELF_DIFF`），**不分来路**都摘。
        环境变量 `GUJI_IMG_SELF=0` 不摘（只给回放对照用）、`GUJI_IMG_SELF=machine` 只摘机器／AI 来的（12-24 旧行为，回放对照用；
        `machine_rows` 没装（None）一律不摘）。命中的都记进 `img_self_kept`（(格号, 刻例号, excluded／excluded_human／kept)；
        excluded_human＝来路不是机器／AI、被摘掉的；kept 只在 `GUJI_IMG_SELF=machine` 下出现）。"""
        mode = os.environ.get("GUJI_IMG_SELF")
        mr = getattr(self, "machine_rows", None)
        self._img_info = None
        if mr is None or mode == "0" or not len(self._ids):
            return set()           # 没查：img_self 记 None（machine_rows 没装＝没挂在 glyph_match 流程里，与改前逐位相同）
        self._img_info = []
        n = min(IMG_SELF_TOPN, len(sims))
        top = np.argpartition(-sims, n - 1)[:n] if n < len(sims) else np.arange(len(sims))
        out: set[int] = set()
        self._img_self_stats(norm, [j for j in top if np.isfinite(sims[int(j)])], same_rows, exclude_id)
        for j in top:
            j = int(j)
            if not np.isfinite(sims[j]):
                continue
            a = self._patches[j]
            if a.shape != norm.shape:
                continue
            if not np.array_equal(a, norm):
                nd = np.count_nonzero(a != norm)
                if nd / a.size > IMG_SELF_DIFF or nd > IMG_SELF_INK_REL * max(1, np.count_nonzero((a != 0) | (norm != 0))):
                    continue
            is_machine = mr is not None and self._ids[j] in mr
            if mode == "machine" and not is_machine:
                tag = "kept"
            else:
                out.add(j)
                tag = "excluded" if is_machine else "excluded_human"
                self._img_info.append([str(self._ids[j]), "machine" if is_machine else "other", int(j)])
            log = getattr(self, "img_self_kept", None)
            if log is not None and len(log) < 200000:
                log.append((exclude_id, self._ids[j], tag))
        if mode == "machine":
            self._img_info = None      # 对照模式不摘其他来路的同图刻例：img_self 记「没查」，不能写 []（会被误当摘干净）
        return out

    def _local_shape_score(self, norm: np.ndarray, char: str,
                           excl: set[int], box: tuple[int, int, int, int]
                           ) -> float | None:
        """`char` 在库里的刻例（排除 `excl`）与查询图在 `box` 窗口内的最佳
        Dice。库里一条这个字的刻例都没有（排除后）就退到字体渲染模板；
        两边都没有返回 None（这个字没法比，交给调用方决定怎么处理）。"""
        y0, y1, x0, x1 = box
        q = norm[y0:y1, x0:x1]
        best: float | None = None
        for j, c in enumerate(self._chars):
            if c != char or j in excl:
                continue
            s = _crop_dice(q, self._patches[j][y0:y1, x0:x1])
            if best is None or s > best:
                best = s
        if best is None:
            tmpl = _shape_font_template(char)
            if tmpl is not None:
                best = _crop_dice(q, tmpl[y0:y1, x0:x1])
        return best

    def _apply_shape_rerank(self, result: "MatchResult", norm: np.ndarray,
                            exclude_id: str | None) -> "MatchResult":
        """按形区分四对：候选首位落在这四对某个字上时，拿差异窗口的局部
        Dice 在它和对手之间决胜（模块头「按形区分四对」）。只可能改
        `candidates` 的顺序/内容，`verdict`/`char`/`guard`/`cov`/`wmax`
        原样不动——不是新判决，只是给下游"首选是哪个字"多一条证据。"""
        if not getattr(self, "local_shape_rerank", False) or not result.candidates:
            return result
        top_char = result.candidates[0][0]
        pair = _SHAPE_PAIR_OF.get(top_char)
        if pair is None:
            return result
        other = pair[1] if top_char == pair[0] else pair[0]
        box = _SHAPE_BOX[frozenset(pair)]
        excl = (self._same_cell_rows(exclude_id) | getattr(self, "_img_excl", set())) if exclude_id is not None else set()
        s_top = self._local_shape_score(norm, top_char, excl, box)
        s_other = self._local_shape_score(norm, other, excl, box)
        if s_other is None or (s_top is not None and s_other <= s_top):
            return result
        new_cands = [(other, s_other)] + [(c, v) for c, v in result.candidates
                                          if c != other]
        return dataclasses.replace(result, candidates=new_cands)

    def _rows_for(self, char: str) -> list[int]:
        rows_of = getattr(self, "_rows_of", None)
        if rows_of is None:
            rows_of = {}
            for j, c in enumerate(self._chars):
                rows_of.setdefault(c, []).append(j)
            self._rows_of = rows_of
        return rows_of.get(char, [])

    def _apply_near_shape(self, result: "MatchResult", norm: np.ndarray,
                          feat: np.ndarray, excl: set[int]) -> "MatchResult":
        """近形决胜（`near_shape.py`）：首选与次优异字 cov 差不足时，用两字的人裁刻例
        求差异区域局部决胜。决出 → 胜者挪到候选首位、证据记进 `near_shape`；
        弃权 → 候选不动、只记弃权理由。`verdict`/`char`/`guard` 一律不动——升档是
        调用方（Step5-a）的事，跟 `consensus_same` 同层。"""
        cfg = getattr(self, "near_shape", None)
        if cfg is None or result.verdict == "same":
            return result
        pair, why = trigger_pair(result.candidates, cfg)
        if pair is None:
            return result
        if why is not None:
            return dataclasses.replace(result, near_shape={"pair": list(pair), "winner": None,
                                                           "reason": why})
        trusted = getattr(self, "trusted_ids", None)
        out = self._near_shape_with(result, norm, feat, excl, pair, trusted)
        block = getattr(self, "block_ids", None)
        if trusted is not None and block is not None and block != trusted:
            shadow = self._near_shape_with(result, norm, feat, excl, pair, block)
            if (shadow.near_shape or {}).get("winner") is not None and shadow.near_shape != out.near_shape:
                out = dataclasses.replace(out, near_shape_shadow=(shadow.candidates, shadow.near_shape))
        return out

    def _near_shape_with(self, result: "MatchResult", norm: np.ndarray, feat: np.ndarray,
                         excl: set[int], pair, trusted) -> "MatchResult":
        """用 `trusted` 里的刻例建原型跑一次决胜。"""
        cfg = self.near_shape
        F = getattr(self, "_F", None)
        if F is None or F.shape[0] != len(self._feats):
            F = np.asarray(self._feats)
        q = np.asarray(feat, dtype=np.float32)
        groups = []
        for c in pair:
            rows = [j for j in self._rows_for(c) if j not in excl
                    and (trusted is None or self._ids[j] in trusted)]
            rows.sort(key=lambda j: (-float(F[j] @ q), j))
            groups.append([self._patches[j] for j in rows[:cfg.max_exemplars]])
        d = decide_pair(norm, groups[0], groups[1], cfg, pair)
        cands = result.candidates
        if d.winner is not None and d.winner != pair[0]:
            # 推翻整字 cov 排序要更硬的条件：只有整字几乎打平时才让局部证据翻盘
            # （char-clustering 回归里 世←但 就是 cov 差 0.027 被局部翻错的）
            gap = cands[0][1] - next(v for c, v in cands if c == pair[1])
            if gap >= cfg.flip_margin:
                d = dataclasses.replace(d, winner=None, reason="flip_blocked")
        if d.winner is not None and d.winner != cands[0][0]:
            w = next(t for t in cands if t[0] == d.winner)
            cands = [w] + [t for t in cands if t[0] != d.winner]
        return dataclasses.replace(result, candidates=cands, near_shape=d.to_dict())

    def match(self, norm: np.ndarray,
              feat: np.ndarray | None = None,
              exclude_id: str | None = None,
              deadline: float | None = None,
              sims: np.ndarray | None = None) -> MatchResult:
        """见 `_match`；开了近形决胜（`near_shape`）时在其结果上再走一道 `_apply_near_shape`。

        ``deadline``：`time.monotonic()` 的绝对时刻，None = 不设限。逐个库刻例验证之间检查，
        到点抛 `MatchTimeout`（由 Step5-a 的每格预算接住，记 timeout 转人审）。
        ``sims``：调用方已算好的「整库特征 · 本格特征」（Step5-a 整页合批，`batch_knn`）；None 照旧逐格算。"""
        self._img_info = self._img_top = None      # 每格先清，免得上一格的结果串过来
        if getattr(self, "near_shape", None) is None or not self._ids:
            return self._attach_img_self(self._match(norm, feat, exclude_id, deadline, sims))
        if feat is None:
            feat = self._feature.extract(norm[None, ...])[0]
        r = self._match(norm, feat, exclude_id, deadline, sims)
        excl = (self._same_cell_rows(exclude_id) | getattr(self, "_img_excl", set())) if exclude_id is not None else set()
        return self._attach_img_self(self._apply_near_shape(r, norm, feat, excl), snap=(self._img_info, self._img_top))

    def _attach_img_self(self, r: "MatchResult", snap=None) -> "MatchResult":
        """把这一格按图摘自证的结果挂到判决上（`MatchResult.img_self`／`img_self_top`，语义见字段注释）。"""
        info, top = snap if snap is not None else (getattr(self, "_img_info", None), getattr(self, "_img_top", None))
        r.img_self = None if info is None else [[i, o] for i, o, _ in info]
        r.img_self_top = top
        return r

    def _match(self, norm: np.ndarray,
               feat: np.ndarray | None = None,
               exclude_id: str | None = None,
               deadline: float | None = None,
               sims: np.ndarray | None = None) -> MatchResult:
        """``exclude_id`` 把该实例自己从库里摘掉再比（2026-08-25 加）。

        字位一旦进过库，重跑 seed / 复裁时它自己就在 matcher 里，于是
        「库匹配」这一路拿到的是**自证**：cov 1.00、matched_id 就是它
        自己。用户在审查页看到「最近刻例 vol01:22:5:4 cov 1.00」——刻例
        编号和被审的字位是同一个，一眼就露馅。自证不是证据：进库通道
        的整套设计前提是「文本 × 形状两路同源性为零」，自比把形状那一路
        变成了「上次进库时定的字」，独立性归零；``match_solo``（无整理本、
        库 cov≥0.99 单独放行）更是会被自证直接喂饱。
        实测 vol01 队列：1333 行的 matched_id 指向自己，1136 条 cov=1.0。

        2026-09-26 起按**同一物理格**摘（见 `_same_cell_rows`），不再只摘字面相同的那一个 id。
        """
        if not self._ids:
            return MatchResult("diff", None, None, 0.0, 0.0)
        if sims is None:
            if feat is None:
                feat = self._feature.extract(norm[None, ...])[0]
            sims = self.library_matrix() @ np.asarray(feat, dtype=np.float32)
        excl: set[int] = set()
        if exclude_id is not None:
            # 摘自身：把相似度压到最低，排序自然把它甩到末尾。
            excl = self._same_cell_rows(exclude_id)
            if excl:
                sims = sims.copy()
                sims[list(excl)] = -np.inf
            img = self._img_self_rows(norm, sims, exclude_id, same_rows=excl)
            # 同格号的库行里有没带 u 的：它可能是本格自己的刻例（换图源后图已不同），也可能是旧格号撞来的别格——认不准，
            # 这一格的自证不能算「查清了」，img_self 记未查（12-25 CV0；各书补 u 之后这类行会没有）。
            if self._img_info is not None and excl:
                _meta = getattr(self, "row_meta", None) or {}
                if any((_meta.get(self._ids[j]) or (None,))[0] is None for j in excl):
                    self._img_info = None
            self._img_excl = img
            self._img_top = None
            if img:
                jb = max(img, key=lambda j: float(sims[j]))
                sims = sims.copy() if not excl else sims
                before = float(sims[jb])
                sims[list(img)] = -np.inf
                excl = excl | img
                after = float(np.max(sims)) if len(sims) else -np.inf
                if before > after:
                    self._img_top = (self._chars[jb], round(before, 4))
        else:
            self._img_excl = set()
            self._img_info = None
            self._img_top = None
        if getattr(self, "per_char", 0) > 0:
            top = self._diverse_top(sims, excl)
            if not top:
                return MatchResult("diff", None, None, 0.0, 0.0)
        else:
            top = np.argsort(-sims)[: self.k]
            if excl:
                top = [j for j in top if int(j) not in excl]
                if not top:
                    return MatchResult("diff", None, None, 0.0, 0.0)

        same_hits: list[tuple[float, float, str, str]] = []   # cov,wmax,char,id
        unsure_best: dict[str, float] = {}                    # char -> max cov
        best_cov, best_wmax = 0.0, 0.0
        best_char: str | None = None       # 最好那次验证对应的库字，diff 档拿它当唯一候选
        best_cid: str | None = None
        vbest: dict[str, tuple[float, str]] = {}   # 字 → (候选分, 给出它的刻例 id)；只记 same／unsure 的验证（与 cands 同口径）
        n_verified = 0
        # wmax 按需算（见 verify_pair_elastic 的 wmax_floor）：这一对 cov 不够 same、
        # 也刷新不了目前最高 cov 时，它的 wmax 下面用不上。只对真的 elastic 判据传。
        lazy_wmax = self._verify is verify_pair_elastic
        for j in top:
            j = int(j)
            if deadline is not None and time.monotonic() > deadline:
                raise MatchTimeout(f"已验证 {n_verified}/{len(top)} 个刻例")
            v = self._verify(norm, self._patches[j],
                             cov_high=self.cov_high,
                             miss_wmax=self.miss_wmax,
                             **({"wmax_floor": best_cov} if lazy_wmax else {}))
            n_verified += 1
            if v.f1 > best_cov:
                best_cov, best_wmax = v.f1, v.diff_blob_ratio
                best_char, best_cid = self._chars[j], self._ids[j]
            if v.verdict in ("same", "unsure"):
                _c = self._chars[j]
                if v.f1 > vbest.get(_c, (-1.0, ""))[0]:
                    vbest[_c] = (v.f1, self._ids[j])
            if v.verdict == "same":
                same_hits.append((v.f1, v.diff_blob_ratio,
                                  self._chars[j], self._ids[j]))
            elif v.verdict == "unsure":
                c = self._chars[j]
                unsure_best[c] = max(unsure_best.get(c, 0.0), v.f1)

        if same_hits:
            same_hits.sort(key=lambda t: -t[0])
            cov, wmax, char, iid = same_hits[0]
            same_chars = {c for _, _, c, _ in same_hits}
            cands = dict(unsure_best)
            for c2, w2, ch2, _ in same_hits:
                cands[ch2] = max(cands.get(ch2, 0.0), c2)
            if len(same_chars) > 1:                            # 护栏 2
                return self._apply_shape_rerank(MatchResult(
                    "unsure", None, None, cov, wmax,
                    sorted(cands.items(), key=lambda t: -t[1]),
                    guard="conflict", n_verified=n_verified, cand_ids={c: i for c, (_, i) in vbest.items()}), norm, exclude_id)
            partners = _PARTNER.get(char, frozenset())
            if self.guard_needs_partner_in_db:
                partners = partners & self._char_set
            if partners:                                       # 护栏 1
                # sorted：frozenset 的迭代顺序随进程哈希种子变，同分（0.0）候选的先后
                # 原来每次跑都不一样，产物逐字节不可复现（2026-09-14 对比时发现）。
                for p in sorted(partners):
                    cands.setdefault(p, 0.0)
                return self._apply_shape_rerank(MatchResult(
                    "unsure", None, None, cov, wmax,
                    sorted(cands.items(), key=lambda t: -t[1]),
                    guard="never_match", n_verified=n_verified, cand_ids={c: i for c, (_, i) in vbest.items()}), norm, exclude_id)
            return MatchResult("same", char, iid, cov, wmax,
                               sorted(cands.items(), key=lambda t: -t[1]),
                               n_verified=n_verified, cand_ids={c: i for c, (_, i) in vbest.items()},
                               same_hits=tuple((i, c, w) for c, w, _, i in same_hits))
        if unsure_best:
            return self._apply_shape_rerank(MatchResult(
                "unsure", None, None, best_cov, best_wmax,
                sorted(unsure_best.items(), key=lambda t: -t[1]),
                n_verified=n_verified, cand_ids={c: i for c, (_, i) in vbest.items()}), norm, exclude_id)
        # diff 档也要把「最像的那个字」带出来。逐对 verify 全判 diff 时
        # `unsure_best` 是空的，这里原先返回空 candidates——于是界面上只剩
        # 一个「? 99%」：cov 明明 0.99，却连它像哪个字都不说。
        #
        # 2026-09-12 实测（vol02 顺序闸那 1078 条待裁切线）：空候选池的 2702
        # 个候选变体里 p50 cov=0.984、810 个 ≥0.99——都是 `verify.py` 那条
        # 「cov≥0.996 **且** wmax≤12」里 cov 够而 wmax 超标（形近护栏）掉下来的。
        # 人要拿这个信息裁切法，只给问号等于没给。
        #
        # ⚠️ 只补证据，不动判决：verdict 仍是 diff、char 仍是 None，下游
        # （seed_admit/context_decide）该弃权还是弃权。候选带 cov 供人和
        # 自动判据参考，不是"库认了这个字"。
        best_cand: list[tuple[str, float]] = []
        if best_char is not None:
            best_cand = [(best_char, best_cov)]
        return self._apply_shape_rerank(MatchResult(
            "diff", None, None, best_cov, best_wmax,
            best_cand, n_verified=n_verified,
            cand_ids=({best_char: best_cid} if best_char is not None and best_cid else {})), norm, exclude_id)
