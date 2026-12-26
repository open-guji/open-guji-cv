"""Step5-a 库匹配：字块 → 与 GlyphDB 已验证字形比对，三档判决 + 逐实例证据。

包的是 `clustering/match.GlyphMatcher`（HOG kNN + `verify_pair_elastic` +
形近家族护栏），**算法一行没改**——它有 glyph-match/triplets 与 pairs 两套
金标和一串负结果记录（提分辨率、密度自适应半径、骨架失配都实测否掉了），
重写是浪费。这一步只负责：喂图、带上库指纹、把证据落成 numeric 产物。

**规则的顺序与参数**（2026-11-06 起）：从查库到落判决要过的每一条规则——匹配器层（归一、分级查库、kNN、
摘自身、弹性验证、两道护栏、形区分四对、近形决胜）与判决层（借库降档、共识升档、近形升档）——按执行顺序
登记在 `steps.glyph_rules.RULES`，每条写明管它的参数与写死的常数；判决层由 `glyph_rules.decide()` 按序执行。
加规则、改参数先看那里与 `doc/design/5a规则框架.md`。

## 三档语义（沿用设计 §2）

| 档 | 条件 | 下游怎么用 |
|---|---|---|
| same | cov ≥ 0.996 且 wmax ≤ 12（`same_cov`／`same_wmax` 可调） | 直接继承库里的字，记 (库条目 id, cov, wmax) 为证据 |
| same（共识升档） | unsure 档里 top 字 cov ≥ 0.99、比次优**异字**高 ≥ 0.03、且该字已有 ≥ 3 例人裁（`consensus_count` 可改口径，`consensus_family_guard` 可加形近护栏） | 同上，`via="consensus:<n>"`，无 matched_id |
| unsure | 0.85 ≤ cov < 0.996 | 命中的字进候选集（带 cov 当先验），与 OCR 合并交上下文裁决 |
| diff | 对全部 kNN 候选都 < 0.85 | 库里多半没有这个字，纯 OCR + 上下文 |

## 共识升档（2026-09-19，bxgb 人裁 648 格标定）

单对 cov ≥ 0.996 是给「同一版同一字的两次印」标的，刻本同字异印的 cov 常落在 0.99~0.996：
「𠊓」人裁 18 次进库，top 候选仍是 0.9903 的 unsure，于是每一处都再出卡——用户反映
「很多字反复审了很多遍」。按人裁 confirm 当真值量 top 候选的精确率：

| cov 区间 | n | top 正确 |
|---|---|---|
| ≥ 0.996 | 353 | 96.6% |
| [0.99, 0.996) | 49 | 89.8% |
| [0.985, 0.99) | 23 | 82.6% |
| [0.98, 0.985) | 24 | 54.2% |

单靠降 cov 门槛到 0.99 精确率 95.8%，比现役 same 档（96.7%）还低，不行。再加两条：
与次优**异字**的差距 ≥ 0.03（骑在两字之间的不升）、该字已有 ≥ 3 例人裁（库里只有一两例
时 kNN 邻域太薄）——真值内 79 格 **100%**，全书新增 155 个 same（现役 7910）；把 cov 放到
0.985 是 85 格 100%、新增 206，先取保守的 0.99。护栏照旧：匹配器判了 never_match /
conflict 的不升档。`n_confirmed` 只数人裁（`glyphs.n_confirmed`，排除 `font:*` 版），
产物里 `via` 记来源，出了错能按通道归因。

## ⚠️ 库是外部状态，指纹必须带上它

`GlyphMatcher` 查的是 `output/glyph.db`。库长大了、某个条目改判了，同一张
图块的判决就会变，而 Step 的代码、参数、上游产物一个都没动——指纹里不带它，
产物就永远显示 fresh、拿着过期判决往下走。所以 `db_fingerprint` 进了
`GlyphMatchParams`（参数参与指纹），换库或库变大之后这一步会自动标 stale。

指纹取**库内容**（2026-09-20 起；此前是 `(mtime_ns, size, exemplars 行数)`）：
exemplars / glyphs / admissions / derived 四表各自的 `(条数, 最大 rowid, 最新时间戳)`
拼起来哈希，四条聚合查询合计 <10 ms，**不哈希整库**。换掉 mtime 的原因：mtime 会被
与判决无关的写动到——备份复制、VACUUM、边跑边审时消费者落一条人裁，都让全书
Step5+ 过期；而内容指纹只在**匹配器会读到的东西**变了才变。`instances` 表不进指纹
（扫它的 patch_png 要 140 ms 且会随库线性涨），所以**改 instances/derived 内容的
写路径必须触碰 `exemplars.added_at`**（`GlyphDB.refresh_instance_patch` 就是这么做的，
`_exemplar_matrix` 的常驻缓存也靠这一戳）——只改派生表不碰戳，指纹与缓存都看不见。
`seed_admit` 的人裁通道只读 `provenance='human'` 的 admissions，用更窄的
`human_verdicts_fingerprint`，机器 align 进库不惊动它。

## 库指纹：记录，不判过期（2026-09-25 起，用户定）

上面那套「库一变就全书过期」执行了一周，代价压过了收益：人裁每进一批，指纹就变，
Step5-a 全书过期、格级复用的第一道闸（`self_hash`）也一并失效——一页半分钟、
vol02 一轮一个半小时，而新进的几个字形绝大多数格的判决一动不动。现在
`db_fingerprint` 是 `StepSpec.soft_params`：

- 仍然**记**：参数里有、产物 `PageMatch.db_fingerprint` 里有、manifest 条目 `soft` 里有；
- **不判过期**：不进 `params_hash` / `self_hash`，库变了 `status` 只在「漂移」一列报页数；
  上游（几何）变了照旧重跑，几何没动的格照旧复用——复用的记录是对旧库判的，这是接受的代价；
- **要吃新库**就点名：`guji recheck <book> --chars 𠊓,虜`（记录里出现这些字的格）、
  `--verdicts unsure,diff`（非 same 的格统统再查一遍，≈半价）、`--dead`（命中的库条目
  已撤或已改字头——这类格的 same 已经没有依据，建议每次撤库后跑）、`--all`（整页）。
  它只写 manifest 的格级失效，下一次 `guji pipeline --from glyph_match` 只重算这些格。

## 借来的刻例：降一档、进指纹（2026-10-19，共享方案 S6）

工作区 `glyph_lib.borrow` 借来的字形库（共享刻例库 `glyphlib-<族>-v<N>`、别的书）在重建 glyph.db 时装进来，
记在 `borrowed` 表。它们照旧参与匹配，但**排第二顺位、降一档信任**（sheldon 10-18 定）：
- 判 same 的库条目里有本书的，就用本书那条当 `matched_id`（同字才会到这里，护栏 2 管异字）；
- 只有借来的条目判 same：**降成 unsure**，字进候选（带 cov 当先验），交上下文裁决；`via="borrowed:<条目 id>"`
  记来源，`matched_id` 不填。降下来的格不再走共识升档、近形决胜——那两道看的 cov 正是借来的条目给的。
- 候选试切（`cand_variants`）同样处理。
- `borrow_fingerprint` 是硬参数，自动填被借库的名字（排序、去重），借的库换了版本产物判过期；
  没借库时是空串、不进参数 dump，参数哈希与以前逐位相同。没借库的书判决不变。
"""

from __future__ import annotations

import dataclasses
import hashlib
import logging
import os
import time
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field, model_serializer, model_validator

from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..clustering.glyph_fp import not_ai_sql, unhuman_ids
from ..products.alt_id import carry_alt_id
from ..products.kinds.chars import PageChars
from ..clustering.match import MatchTimeout
from ..clustering.near_shape import NearShapeConfig
from ..products.kinds.recog import CandidateMatch, ColumnMatch, MatchRec, PageMatch
# 判决规则（顺序、参数、判决层实现）在 glyph_rules；这几个名字在此再导出，老的 import 路径照旧能用
from .glyph_rules import (CONSENSUS_GUARDS as _GUARDS, StepState, _family_chars,  # noqa: F401
                          consensus_same, decide, decide_variant, demote_borrowed,
                          family_blocked, family_top_blocked)

log = logging.getLogger(__name__)


def guard_partner_map(pairs) -> dict[str, frozenset[str]]:
    """`guard_pairs`（`["司可", …]`）→ 字 → 对家集合；空表给空字典。每项要恰好两个不同的字。"""
    acc: dict[str, set[str]] = {}
    for pr in pairs or ():
        pr = str(pr)
        if len(pr) != 2 or pr[0] == pr[1]:
            raise ValueError(f"glyph_match.guard_pairs 每项要两个不同的字：{pr!r}")
        acc.setdefault(pr[0], set()).add(pr[1])
        acc.setdefault(pr[1], set()).add(pr[0])
    return {k: frozenset(v) for k, v in acc.items()}


def _default_db() -> str:
    """默认库路径。空串表示「按 workspace 解析」——不在导入时定死，
    因为 `GUJI_WORKSPACE` 可能在导入之后才设（测试、控制台切册都会）。"""
    from ..core.workspace import glyph_db_path
    return str(glyph_db_path())


# 兼容旧引用；新代码用 _default_db() 或 core.workspace.glyph_db_path()
DEFAULT_DB = "output/glyph.db"


def _stat_stamp(p: Path) -> str:
    st = p.stat()
    return f"stat:{st.st_mtime_ns}:{st.st_size}"


def _db_stamp(path: str | Path | None, sql: str) -> str:
    """跑一条聚合 SQL 取库内容戳；库不存在 → "nodb"，读不了（锁/损坏）→ 退回 stat 戳。"""
    p = Path(path or _default_db())
    if not p.exists():
        return "nodb"
    try:
        import sqlite3
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            row = c.execute(sql).fetchone()
        raw = "|".join("" if v is None else str(v) for v in row)
    except Exception:
        raw = _stat_stamp(p)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


_CONTENT_SQL = """SELECT
  (SELECT count(*) || '/' || max(rowid) || '/' || max(added_at)    FROM exemplars),
  (SELECT count(*) || '/' || max(rowid) || '/' || max(updated_at)  FROM glyphs),
  (SELECT count(*) || '/' || max(rowid) || '/' || max(admitted_at) FROM admissions),
  (SELECT count(*) || '/' || max(algo_version)                     FROM derived)"""

_HUMAN_SQL = """SELECT count(*), max(rowid), max(admitted_at)
  FROM admissions WHERE provenance = 'human'""" + not_ai_sql()


def db_fingerprint(path: str | Path | None = None) -> str:
    """库的内容指纹（见模块头「库是外部状态」）。

    只看匹配器会读到的四张表的 (条数, 最大 rowid, 最新时间戳)：加条目、撤条目、
    撤后同秒重进（rowid 单调递增，count/时间戳都不变时它变）、改字头、重算派生
    （`refresh_instance_patch` 会碰 `exemplars.added_at`）都会变；复制文件、VACUUM、
    只读打开、mtime 被 touch 都不变。
    """
    base = _db_stamp(path, _CONTENT_SQL)
    gp = _gold_pending_stamp(path)
    if not gp:
        return base              # 没有 gold_pending 标记：与改动前逐位相同，现有产物不过期
    return hashlib.sha256(f"{base}|gp={gp}".encode()).hexdigest()[:16]


def _gold_pending_stamp(path: str | Path | None) -> str:
    """`evidence.gold_pending=true` 的刻例（暂不参与匹配）戳：`<条数>:<排序后实例号的短哈希>`；没有返回空串。

    打标记只改 admissions.evidence，不动条数／rowid／时间戳，四张表的聚合戳看不见；不并进来，
    打了标记 3a 还会沿用旧匹配（CV0 审，2026-12-24）。去掉标记集合变回空，指纹回到无标记的值。"""
    p = Path(path or _default_db())
    if not p.exists():
        return ""
    try:
        import sqlite3

        from ..clustering.seeding import gold_pending_ids
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            ids = sorted(gold_pending_ids(c))
    except Exception:
        return ""
    if not ids:
        return ""
    return f"{len(ids)}:{hashlib.sha256(chr(10).join(ids).encode()).hexdigest()[:12]}"


def human_verdicts_fingerprint(path: str | Path | None = None) -> str:
    """只看 `provenance='human'` 的准入台账——`seed_admit` 人裁通道的输入。

    机器 align 进库、字头改判都不动它；人裁进库、撤裁（删行或改成
    `human_stale_*`）、撤后重进才动。与 `db_fingerprint` 同一套实现。
    """
    return _db_stamp(path, _HUMAN_SQL)


def _borrow_name(store: str) -> str:
    """`borrowed.store`（被借字形库在本机的路径）→ 被借库的名字，不带本机路径。

    中心库借库拉到 `.borrowed/<工作区>/output/glyph_store`、旧布局写的是 `<工作区仓>/output/glyph_store`，
    都取工作区那一级的目录名；别的路径取最后一级。"""
    parts = Path(str(store).replace("\\", "/")).parts
    if len(parts) >= 3 and parts[-2:] == ("output", "glyph_store"):
        return parts[-3]
    return parts[-1] if parts else ""


def borrowed_ids(db_path: str | Path | None) -> frozenset[str]:
    """库里借来的实例 id（`borrowed` 表）。没这张表、读不了都当没借。"""
    import sqlite3
    p = Path(db_path or _default_db())
    if not p.exists():
        return frozenset()
    try:
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            return frozenset(r[0] for r in c.execute("SELECT instance_id FROM borrowed"))
    except sqlite3.Error:
        return frozenset()


def borrow_fingerprint(db_path: str | Path | None = None) -> str:
    """被借库的名字（排序、去重、逗号连）；没借是空串。见模块头「借来的刻例」。"""
    import sqlite3
    p = Path(db_path or _default_db())
    if not p.exists():
        return ""
    try:
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            names = {_borrow_name(r[0]) for r in c.execute("SELECT DISTINCT store FROM borrowed")}
    except sqlite3.Error:
        return ""
    return ",".join(sorted(n for n in names if n))


#: 2026-12-02 起 `GlyphMatchParams.sim_model` 的缺省（通用底座＋覆盖分平均）；关＝`False`
DEFAULT_SIM_MODEL: dict = {"path": "models/glyph_sim_base_v1/model.pt", "fuse": "mean"}
#: 只给测试夹具用（`tests/conftest.py` 的 `_sim_default_off`，manager `tests/from_cv` 借同一份）：造合成书的测试没有权重，
#: 夹具把缺省关回去；要测真缺省的测试打 `@pytest.mark.real_sim_default`。生产里恒为 True。
_SIM_DEFAULT_ON: bool = True


def _default_sim_model():
    return dict(DEFAULT_SIM_MODEL) if _SIM_DEFAULT_ON else False


class GlyphMatchParams(BaseModel):
    db_path: str = ""
    """字形库路径。**留空 = 运行时按 workspace 解析**（`GUJI_GLYPH_DB` →
    `GUJI_WORKSPACE/output/glyph.db` → 仓内样本库），不在导入时定死——
    引擎与书的数据已分仓，路径得能指到别处。显式传值则原样用。"""
    db_fingerprint: str = ""
    """库指纹。**留空会在构造时自动填**（见下面的校验器）——它必须是参数的一
    部分，`params_hash` 才会把它算进 Step 指纹，库一变产物就自动 stale。
    显式传值只在一种场合有用：想按某个历史库的判决重放。"""
    #: 库匹配近邻数：每格取库里最近的几个刻例投票（`GlyphMatcher(k=)`）。2026-11-30 缺省 10→15（与 kNN 每字限额、
    #: 共识升档一起转成殿本／史記／全唐文三书的书级值，写旧值 10 的册指纹不变：这几个键本来就一直进 dump）
    knn_k: int = 15
    edition: str | None = None    # 只用某一版本的字形当库；None 且 Book.edition=modern 时 = modern:<book>
    max_candidates: int = 5       # unsure 档往产物里存几个候选
    norm_stroke: int | None = None
    """两边都骨架化再统一细化到 N px 再比（2026-09-15，现代印刷链）。1-bit 扫描的粗笔画
    （北行日錄归一后 5.5px）让软覆盖饱和：同书留一法错误命中 cov 最高 0.9996、same 闸漏
    2 个假 same；细到 3px 后错误命中最高 0.922、591 对 0 错。刻本链保持 None。"""
    consensus_cov: float = 0.95          # 共识升档三条件，见模块头；min_confirmed = 0 关掉（2026-11-30 缺省 0.99→0.95）
    #: 共识升档条件之二：首位字比次优异字 cov 高至少这么多（2026-11-30 缺省 0.03→0.05）
    consensus_margin: float = 0.05
    #: 共识升档条件之三：该字已有至少这么多例（按 `consensus_count` 数）；0＝关掉共识升档（2026-11-30 缺省 3→1）
    consensus_min_confirmed: int = 1
    consensus_count: Literal["human", "human+auto", "all"] = "human"
    """共识升档「该字已有 N 例」按哪些刻例数（2026-11-06，Sheldon 定全唐文「≥3 例，auto 也算」）：
    - `human`（缺省）：只数 `admissions.provenance='human'`，与此前逐字节相同，不进参数 dump；
    - `human+auto`：再加 `provenance='auto'` 且准入证据 `confirmed='claude_vision'`（机器放行、逐张看图
      确认过）的刻例，口径同借库的 `human+auto`（`clustering.glyph_db.BORROW_SCOPES`）；
    - `all`：库里全部准入（含没确认过的机器入库与未知来源），只做对照，bxgb 实测会大量误升（见
      `human_confirmed_counts`）。
    书级 yaml `params: {glyph_match: {consensus_count: human+auto}}` 可开。"""
    consensus_family_guard: Literal["", "rival", "top"] = ""
    """共识升档的形近护栏（2026-11-06）。缺省 `""` 关（不进参数 dump，逐字节不变）。
    - `rival`：首位字与候选里任一**异字**同在一个字组（`groups.registry.GROUPS`）或互为形近对手
      （`clustering.match._PARTNER`）时不升（千/干、己/已/巳…）；
    - `top`：更严，首位字本身是字组成员或在形近护栏表里有对手（同 `font_tier.family` 的字表）就不升，
      不看候选里有没有对手——留一法里 殿本 入→人、千→十、一→二 这类错，候选里常常只剩首位一个字。"""
    same_cov: float | None = None
    """same 档单对门槛 cov（缺省 None＝`verify.ELASTIC_COV_HIGH` 0.996，不进参数 dump）。"""
    same_wmax: float | None = None
    """same 档单对门槛 wmax 上限（缺省 None＝`verify.MISS_WMAX` 12，不进参数 dump）。"""
    knn_per_char: int = 3
    """kNN 每个字（码位）最多取几个刻例进精验（2026-11-06，Sheldon）。0＝不限（2026-11-30 前的缺省；写 0 时不进参数指纹，
    与改缺省前逐位相同）。**2026-11-30 起缺省 3**（CV3 重测：史記 42 关掉 same −171、首位对参校净 −144；脉经 1 加上
    same 3067→6915，ai-team `domain/CV/CV3/识字开关重测-2026-11-30/`）。
    不限时前 k 名常常全是同一个字，形近的别的字进不了精验；限了以后候选更多样、分差是真对手给的。
    见 `clustering.match.GlyphMatcher.per_char`。开了要按书重标共识升档参数（分差变诚实，现行 0.03 会偏严）。"""
    knn_per_char_top: int = 10
    """首选字的限额（0＝同 `knn_per_char`）。比对基准上 `knn_per_char: 2, knn_per_char_top: 5` 最好；三书 11-07 起用 3／10，
    2026-11-30 起缺省 10（写 0 不进参数指纹）。"""
    near_shape: dict | bool | None = True
    """近形决胜（`clustering.near_shape`，2026-10-01 M5）。**2026-11-30 起缺省开**（CV3 重测：殿本 02、史記 42、脉经 1
    三种版式只增 same、0 真错）；写 None/false = 关（不进参数指纹，与改缺省前的缺省逐位相同）；`true` 或 `{}` = 按默认值开；`{tau: 0.9, ...}` 覆盖 `NearShapeConfig` 的个别字段。
    开了以后：首选与次优异字 cov 差 < 0.03 时用两字人裁刻例求差异区域局部决胜，决出的字挪到候选
    首位，证据落 `MatchRec.near_shape`；匹配器没判护栏的 unsure 格再升 same（`via="near_shape:<s>"`）。
    书级 yaml `params: {glyph_match: {near_shape: true}}` 可开。"""

    sim_model: dict | str | bool | None = Field(default_factory=_default_sim_model)
    """精验改用度量学习 CNN 的逐对相似度（2026-11-10，A23，`clustering.sim_cnn`）。**2026-12-02 起缺省开通用底座**
    `{path: models/glyph_sim_base_v1/model.pt, fuse: mean}`（CV3 重测：殿本 02 前 90 页 same 5500→8707、首位对参校 96.53→97.49%；
    北行 1 册 same 5373→6177，抽 48 格新增 same 47 对）。**关＝`false`**（册／书配置 `params: {glyph_match: {sim_model: false}}`；
    写 `null` 在配置层是「去掉这一层的值」、会落回缺省，关不掉；直接建参数对象时 `None`／`false`／`{}` 都是关）。关着的参数指纹
    与改缺省前逐位相同（`sim_model`／`sim_model_sha` 算指纹时去键）。`{path: models/glyph_sim_qtw/model.pt, same: 0.90, low: 0.50}`：
    分数 ≥ same 判 same、≥ low 判 unsure。权重旁有 `calib.json` 时分数先映射到 cov 尺度、下游 cov 门槛不用重标；没有表时**分数尺度与 cov 不同**，
    要按书重标 `consensus_cov`／`consensus_margin`、`font_tier.cov`。书级 yaml 可换成书自己的模型。"""
    sim_model_sha: str = ""
    """`sim_model` 开着时自动填：权重 sha256＋`clustering.sim_cnn` 代码哈希（`sim_cnn.sim_fingerprint`）。
    硬参数：换权重或改 sim_cnn 这一步判过期；sim_cnn 不进 `code_deps`，不开的书不受它影响。"""

    stages: dict | bool | None = None
    """库匹配之后的分段判定（2026-11-16，`steps.glyph_stages`）：5a.1 形近字组分流、5a.2 起形近字组的字形方法。
    None（缺省）＝不走，不进参数 dump，逐字节不变。要先开 `sim_model`。`{route: {...}, final: [组 id…], shape: true}`：
    判 same 的格里，首位字落形近字组表（或属于注册字组）的降成 unsure、记 `guard=never_match`、对家补进候选；近邻一致度不满的
    降成 unsure、记 `guard=conflict`；`final` 名单里的组字形方法给了字就在这一步定字。证据与真实来由落 `MatchRec.stage`。"""
    stages_sha: str = ""
    """`stages` 开着时自动填（`glyph_stages.stages_fingerprint`：相关模块代码哈希＋形近字组表＋终判组的模板库）。硬参数。"""

    agree: dict | bool | None = None
    """近邻一致度升档（2026-12-01，CV3 Q1，`steps.glyph_agree`）。None（缺省）＝不走，不进参数 dump，逐字节不变。要先开 `sim_model`。
    `true` 或 `{fuse: 0.98, a: 1.0, margin: 0.02, k: 10}`：每格落证据 `MatchRec.agree`；unsure 且无护栏的格，首位分、领先量、
    CNN 前 k 近邻一致度都够、首位字不在形近字组登记表的升 same（`via="agree:<一致度>"`）。`promote: false` 只落证据。"""
    agree_sha: str = ""
    """`agree` 开着时自动填（`glyph_agree.agree_fingerprint`：模块代码哈希＋形近字组登记表哈希）。硬参数。"""
    open_set: dict | bool | None = None
    """库外反证（2026-12-01，CV3 Q2，`steps.glyph_openset`）。None（缺省）＝不走，不进参数 dump，逐字节不变。要 r5 权重与全字表向量包（同 3c）。
    `true` 或 `{lead: 0.03, enforce: false}`：判 same 的格落证据 `MatchRec.open_set`（库外首位字比被认成的字在 r5 全字表上高多少）；
    `enforce: true` 时 `lead` 超阈的 same 降 unsure（`guard="open_set"`）；被认成的字的异体（`variants.are_variants`）不当库外反证。"""
    open_set_sha: str = ""
    """`open_set` 开着时自动填（`glyph_openset.openset_fingerprint`：模块代码哈希＋r5 与向量包版本）。硬参数。"""
    guard_pairs: list[str] = []
    """组／书级追加的形近护栏对（2026-12-01，CV3，文渊阁组合训模型上线时 Sheldon 定补形近对）。空（缺省）＝不走，
    不进参数 dump，逐字节不变。每项两个字，如 `["司可", "奔弃"]`：所有判定之后最终判 same 的格，字落在某一对里就降 unsure、
    `guard=never_match`、对家补进候选末尾（分 0.0），同匹配器护栏 1。只给这一组用，不改全局形近表（全局表一加，
    各书这两个字的 same 都降档）。"""

    variant_graph_fingerprint: str = ""
    """`open_set` 开着时自动填（`config/variants/variants.json` 的语料指纹，算法同 `SeedAdmitParams`）；关着不进 dump。硬参数。"""

    borrow_fingerprint: str = ""
    """被借字形库的名字（`borrow_fingerprint()`，留空自动填）。硬参数：借的库换了，这一步判过期。
    没借库时是空串，不进参数 dump（参数哈希与 S6 之前逐位相同）。见模块头「借来的刻例」。"""

    cell_budget_s: float = 0.0
    """每格时间预算（秒，2026-10-09，overview#493）。0 = 不设限（缺省，产物与参数指纹不变）。
    >0 时一格（含它的候选试切）匹配超时就放弃：记 `verdict="diff"`、`guard="timeout"`、无候选，
    落进人审，不再让一个病态格拖死整页。书级 yaml `params: {glyph_match: {cell_budget_s: 20}}` 可开。
    只在逐个刻例验证之间检查，所以单次验证本身的耗时不在预算内。"""

    font_tier: dict | bool | None = True
    """分级查库（2026-10-21，GUJI-726）。**缺省开**（`true`，用户 10-21 定，v0.5.5 起）；`false`／`null` 关，
    关时不进参数 dump，参数指纹与 v0.5.4 及以前的缺省相同。
    开了以后每格先只查刻本库（库里 id 不以 `font:` 起头的条目，殿本约 1.8 万条）；刻本库「命中弱」时
    再按现行做法查整库（含字体域，约 17.4 万条），那一格的结果与关着时相同。命中强（下面两条之一）
    就用刻本库的结果，字体域不比：
    - 判 same、没触发护栏；
    - 判 unsure、没触发护栏、首选 cov ≥ `cov`、比次优**异字**高 ≥ `margin`（`cov: null` 关掉这一条）。
    另外 `min_n` > 0 时，首选字在刻本库里不到 `min_n` 例的一律算弱；`family: true`（缺省）时，首选字是
    字组成员（`groups.registry.GROUPS`）或在形近护栏表里有对手（`clustering.match._PARTNER`）的也一律算弱——
    这些字下游（字组流程、上下文）靠候选里的另一个码位来判，那个码位常常只在字体域里有：粗校基准上 T98
    把 vol07:96:5:17「旣」放成了「既」（字体域的兼容码位「既」U+FA42 没进候选），vol05:7:4:21「二」放成了「一」。
    这张字表的指纹开着时自动填进 `family_fp`，字表变了产物判过期。
    `true` 或 `{}` 按缺省值开：`cov: 0.98, margin: 0.03, min_n: 0, family: true`（GUJI-726，用户 10-21 定 T98 方向）。
    **会改产物**：命中强的格不再看字体字形，候选与个别格的判决会变。数字见 GUJI-726。"""

    @model_validator(mode="before")
    @classmethod
    def _retired_shape_pair_rerank(cls, data):
        # `shape_pair_rerank`（强強/却卻/回囘/并幷 局部决胜）2026-11-30 删（CV3 重测：史記 42、殿本 02、脉经 1 都 0 格变化，
        # 无书开过；CV0 同意）。老配置写 false 照读、写 true 报错；dump 里仍补 `shape_pair_rerank: false`，参数指纹不变。
        if isinstance(data, dict) and "shape_pair_rerank" in data:
            data = dict(data)
            if data.pop("shape_pair_rerank"):
                raise ValueError("glyph_match.shape_pair_rerank 已删（2026-11-30），书配置里删掉这一键")
        return data

    @model_serializer(mode="wrap")
    def _drop_unset_near_shape(self, handler, info):
        # 没开时不进 model_dump：params_hash 靠它算，否则加这个字段就会把全部现役产物判过期。
        # 2026-11-30 改过缺省的键（near_shape、knn_per_char、knn_per_char_top）：普通 dump 保留显式关（False／0），
        # `type(p)(**p.model_dump())` 重建参数才不会落回新缺省；只在算指纹时（`context={"hash": True}`）按旧缺省去键，
        # 写了旧缺省值的册与改缺省前逐位相同（同 seed_admit `_DUMP_DROP_HASH` 口径）。
        d = handler(self)
        if isinstance(d, dict):
            d["shape_pair_rerank"] = False      # 已删的开关：补回固定值，参数指纹与删前逐位相同
            hashing = bool((info.context or {}).get("hash"))
            if hashing and d.get("near_shape") in (None, False):
                d.pop("near_shape", None)
            if not d.get("cell_budget_s"):
                d.pop("cell_budget_s", None)
            if not d.get("borrow_fingerprint"):
                d.pop("borrow_fingerprint", None)
            if not d.get("sim_model"):
                # 2026-12-02 起缺省开：关着的普通 dump 保留显式关（`type(p)(**p.model_dump())` 重建才不落回缺省），
                # 只在算指纹时去键，与改缺省前的缺省（关）逐位相同
                if hashing:
                    d.pop("sim_model", None)
                d.pop("sim_model_sha", None)
            if not d.get("stages"):
                d.pop("stages", None)
                d.pop("stages_sha", None)
            if not d.get("agree"):
                d.pop("agree", None)
                d.pop("agree_sha", None)
            if not d.get("open_set"):
                d.pop("open_set", None)
                d.pop("open_set_sha", None)
                d.pop("variant_graph_fingerprint", None)
            if not d.get("guard_pairs"):
                d.pop("guard_pairs", None)
            if d.get("font_tier") in (None, False):
                d.pop("font_tier", None)
            if d.get("consensus_count") == "human":
                d.pop("consensus_count", None)
            if not d.get("consensus_family_guard"):
                d.pop("consensus_family_guard", None)
            for k in ("knn_per_char", "knn_per_char_top"):
                if hashing and not d.get(k):
                    d.pop(k, None)
            for k in ("same_cov", "same_wmax"):
                if d.get(k) is None:
                    d.pop(k, None)
        return d

    def model_post_init(self, _ctx) -> None:
        # pydantic v2 的 model_post_init 里改字段要绕过校验（模型非 frozen，
        # 但直接赋值会再触发一轮 validate）——用 object.__setattr__ 最干净。
        if not self.db_path:
            object.__setattr__(self, "db_path", _default_db())
        if not self.db_fingerprint:
            object.__setattr__(self, "db_fingerprint", db_fingerprint(self.db_path))
        if self.sim_model and not self.sim_model_sha:
            from ..clustering.sim_cnn import SimModelConfig, sim_fingerprint
            object.__setattr__(self, "sim_model_sha", sim_fingerprint(SimModelConfig.from_any(self.sim_model).path))
        if self.stages and not self.stages_sha:
            from .glyph_stages import stages_fingerprint
            object.__setattr__(self, "stages_sha", stages_fingerprint(self.stages))
        if self.open_set and not self.open_set_sha:
            from .glyph_openset import openset_fingerprint
            object.__setattr__(self, "open_set_sha", openset_fingerprint(self.open_set))
        if self.open_set and not self.variant_graph_fingerprint:
            from .glyph_openset import variant_graph_fingerprint
            object.__setattr__(self, "variant_graph_fingerprint", variant_graph_fingerprint())
        if self.agree and not self.agree_sha:
            from .glyph_agree import agree_fingerprint
            object.__setattr__(self, "agree_sha", agree_fingerprint(self.agree))
        guard_partner_map(self.guard_pairs)          # 写错（不是两个不同的字）在建参数时就报
        if not self.borrow_fingerprint:
            object.__setattr__(self, "borrow_fingerprint", borrow_fingerprint(self.db_path))
        tier = _FontTier.rule(self.font_tier)
        if tier is not None and tier["family"] and not tier["family_fp"]:
            fp = hashlib.sha256("".join(sorted(_family_chars())).encode()).hexdigest()[:12]
            object.__setattr__(self, "font_tier", {**(self.font_tier if isinstance(self.font_tier, dict) else {}),
                                                   "family_fp": fp})


CONSENSUS_COUNTS = ("human", "human+auto", "all")


def human_confirmed_counts(db_path: str, scope: str = "human") -> dict[str, int]:
    """每个字的**人裁**例数：`admissions.provenance = 'human'` 的条目按 `instances.label` 计数。

    `scope`（`GlyphMatchParams.consensus_count`）：`human`（缺省，下面这段 SQL 原样）；`human+auto` 再加
    `provenance='auto'` 且证据 `confirmed='claude_vision'` 的；`all` 数全部准入。

    不能用 `glyphs.n_confirmed`：那一列机器准入也累加——bxgb 库里 v1 的 3748 条全是
    `align` 通道（整理本对齐）进的、字体模板版每字都是 1。按它数，bxgb 现役产物上会升档
    2349 格（真值只覆盖 29 格）；只数人裁是 126 格、真值 20/20。共识的前提是「人看过
    这个字的刻例」，机器自证不算。"""
    import sqlite3
    if scope not in CONSENSUS_COUNTS:
        raise ValueError(f"consensus_count 只认 {CONSENSUS_COUNTS}，收到 {scope!r}")
    out: dict[str, int] = {}
    if scope != "human":
        from ..clustering.glyph_db import _vision_confirmed
        try:
            with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as c:
                gone = unhuman_ids(c)
                for iid, ch, prov, ev in c.execute(
                        "SELECT a.instance_id, i.label, a.provenance, a.evidence FROM admissions a "
                        "JOIN instances i ON i.instance_id = a.instance_id WHERE i.label IS NOT NULL"):
                    if scope == "all" or (prov == "human" and str(iid) not in gone) or (prov == "auto" and _vision_confirmed(ev)):
                        out[str(ch)] = out.get(str(ch), 0) + 1
        except Exception:
            return {}
        return out
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as c:
            gone = unhuman_ids(c)
            for iid, ch in c.execute(
                    "SELECT a.instance_id, i.label FROM admissions a "
                    "JOIN instances i ON i.instance_id = a.instance_id "
                    "WHERE a.provenance = 'human' AND i.label IS NOT NULL"):
                if str(iid) not in gone:
                    out[str(ch)] = out.get(str(ch), 0) + 1
    except Exception:
        return {}
    return out


@register_step
class GlyphMatchStep(Step):
    spec = StepSpec(
        id="glyph_match", title="3a 字形库匹配", version="1.1", unit="cell",
        consumes=("char_index", "char_patch"), produces=("glyph_match",),
        params=GlyphMatchParams,
        code_deps=("open_guji_cv.steps.glyph_signals", "open_guji_cv.clustering.match", "open_guji_cv.clustering.verify",
                   "open_guji_cv.clustering.normalize", "open_guji_cv.clustering.bar_rules", "open_guji_cv.clustering.features",
                   "open_guji_cv.steps.glyph_rules", "open_guji_cv.clustering.glyph_fp",
                   "open_guji_cv.feedback.cell_identity"),
        # `norm_stroke` 来自册配置且直接改归一结果——不进指纹的话改了 yaml
        # 产物还报「新鲜」（与 leaf_layout 当初同一个坑）
        book_deps=("norm_stroke",),
        # 库指纹是**软参数**（2026-09-25，用户定）：库变了只报「漂移」不报过期，
        # 要重算点名格走 `guji recheck`。见模块头「库指纹：记录，不判过期」。
        soft_params=("db_fingerprint",),
        # 库放哪是机器属性（2026-09-29 K238）：留空时 model_post_init 填本机绝对路径，
        # 进了指纹云端整包导入服务器必判过期。内容由 db_fingerprint 把关（软参数）。
        path_params=("db_path",),
    )

    def _matcher(self, p: GlyphMatchParams):
        """库 → 内存匹配器。走 `seeding.cached_matcher_from_db` 的进程级
        缓存（控制台 `/api/glyph-match/*` 单点查询路由也走这份），一次
        run 里几十页共用同一个库，每页重建要几秒。"""
        from ..clustering.glyph_db import assert_db_not_silently_empty
        from ..clustering.seeding import cached_matcher_from_db
        # 库路径 P0 自检：库路径解析错了、读到空库/别的文件时直接报错，
        # 不许静默出全 diff（见 glyph_db.assert_db_not_silently_empty 模块头）。
        assert_db_not_silently_empty(p.db_path)
        # 按参数里声明的那份库指纹取匹配器（而不是每页现算）：产物指纹、匹配器缓存键、
        # 产物里记的 db_fingerprint 三处必须是同一个值，否则边跑边审时三者会各说各话
        matcher, _chars = cached_matcher_from_db(
            p.db_path, p.db_fingerprint, edition=p.edition, knn_k=p.knn_k,
            norm_stroke=p.norm_stroke, local_shape_rerank=False,
            near_shape=NearShapeConfig.from_any(p.near_shape))
        _attach_row_meta(matcher, p)
        if p.same_cov is not None or p.same_wmax is not None:
            matcher = _with_same_gate(matcher, p.same_cov, p.same_wmax)
        if p.knn_per_char > 0:
            matcher = _with_knn_cap(matcher, p.knn_per_char, p.knn_per_char_top)
        if p.sim_model:
            matcher = _with_sim_model(matcher, p.sim_model)
        return matcher

    def _stages(self, matcher, p):
        """`stages`：按（匹配器, 配置）缓存一份（整库嵌入只算一次）。"""
        from .glyph_stages import Stages, StagesConfig
        k = (id(matcher), p.stages_sha)
        hit = getattr(self, "_stages_hit", None)
        if hit is None or hit[0] != k or hit[1] is not matcher:
            self._stages_hit = (k, matcher, Stages(matcher, StagesConfig.from_any(p.stages)))
        return self._stages_hit[2]

    def _open_set(self, matcher, p):
        """`open_set`：按（匹配器, 配置）缓存一份探针。"""
        from .glyph_openset import OpenSetConfig, OpenSetProbe
        k = (id(matcher), p.open_set_sha, repr(p.open_set))
        hit = getattr(self, "_open_set_hit", None)
        if hit is None or hit[0] != k or hit[1] is not matcher:
            self._open_set_hit = (k, matcher, OpenSetProbe(matcher, OpenSetConfig.from_any(p.open_set)))
        return self._open_set_hit[2]

    def _agree(self, matcher, p):
        """`agree`：按（匹配器, 配置）缓存一份探针。"""
        from .glyph_agree import AgreeConfig, AgreeProbe
        k = (id(matcher), p.agree_sha, repr(p.agree))
        hit = getattr(self, "_agree_hit", None)
        if hit is None or hit[0] != k or hit[1] is not matcher:
            self._agree_hit = (k, matcher, AgreeProbe(matcher, AgreeConfig.from_any(p.agree)))
        return self._agree_hit[2]

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        # 本页格→u（身份账）：摘自证时两边都有 u 就只按 u 认同一格（`match.same_physical_cell`）；没账＝空＝旧行为
        from ..clustering.match import set_page_cell_u
        from ..feedback.cell_identity import page_cell_uids
        set_page_cell_u(page_cell_uids(ctx.book.id, page, ctx.store))
        try:
            return self._run_page(ctx, page)
        finally:
            set_page_cell_u(None)

    def _run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        from ..clustering.normalize import normalize_patch as _normalize_patch
        p: GlyphMatchParams = ctx.params_for(self)  # type: ignore[assignment]
        # 笔宽归一是**册级**属性（取决于这本书的笔宽 vs 字体模板笔宽），
        # 参数没显式给就用册配置的 `BookSpec.norm_stroke`。必须与播种
        # （`seed-witness --norm-stroke`）同值，否则库被一把尺子筛、又被另一把
        # 尺子查，等于白播。
        if p.norm_stroke is None and getattr(ctx.book, "norm_stroke", None):
            p = p.model_copy(update={"norm_stroke": int(ctx.book.norm_stroke)})
        if p.edition is None and getattr(ctx.book, "edition", "keben") == "modern":
            # 现代链：库域默认 = 这本书自己长的库（三模式方案 §五.2）
            p = p.model_copy(update={"edition": f"modern:{ctx.book.id}"})
        matcher = self._matcher(p)
        stages = self._stages(matcher, p) if p.stages else None
        agree = self._agree(matcher, p) if p.agree else None
        open_set = self._open_set(matcher, p) if p.open_set else None
        extra_partners = guard_partner_map(p.guard_pairs)
        ns_cfg = NearShapeConfig.from_any(p.near_shape)
        # 共识升档要的人裁例数：一次 run 里几十页共用，按库指纹缓存在 step 实例上
        key = (p.db_path, p.db_fingerprint, p.consensus_count)
        if getattr(self, "_confirmed_key", None) != key:
            if p.consensus_min_confirmed <= 0:
                self._confirmed = {}
            elif p.consensus_count == "human":
                self._confirmed = human_confirmed_counts(p.db_path)
            else:
                self._confirmed = human_confirmed_counts(p.db_path, p.consensus_count)
            self._borrowed = borrowed_ids(p.db_path) if p.borrow_fingerprint else frozenset()
            self._confirmed_key = key
        state = StepState(params=p, confirmed=self._confirmed,
                          borrowed=getattr(self, "_borrowed", frozenset()), near_shape_cfg=ns_cfg, agree=agree)

        def normalize_patch(img, punct: bool = False):
            # 标点走等比归一（见 seed_witness 与 normalize.normalize_patch 的 isotropic 说明）：
            # 播种与匹配必须用同一把尺子，否则库被一把尺子筛、又被另一把尺子查。
            return _normalize_patch(img, stroke_width=p.norm_stroke, isotropic=punct)
        chars: PageChars = ctx.product("char_index", page)
        # 格级复用（core/reuse.py）：本步没变、只是上游重写了时，几何没动的格搬旧记录。
        from ..core.reuse import cell_reuse, log_reuse
        reuse = cell_reuse(ctx, self, page, "glyph_match")
        tier = _FontTier.rule(p.font_tier)
        if tier is not None:
            # 两档都合批：刻本库那一档每格都查；整库那一档只在命中弱时查，按块惰性算（某块里有一格要查整库才算这一块）
            sub = _keben_subset(matcher)
            full = matcher
            queries = _page_queries(ctx, page, chars, reuse, normalize_patch)
            sub = _PageBatch(sub, queries)
            full = _PageBatch(matcher, queries)
            full._feats = sub._feats            # 同一批图、同一套特征：只提一次
            matcher = _FontTier(full, sub, tier)
        else:
            matcher = _PageBatch(matcher, _page_queries(ctx, page, chars, reuse, normalize_patch))
        cnt = {"reused": 0, "total": 0, "timeout": 0, "alt_reused": 0, "alt_total": 0}
        alt_main_idx: dict[tuple[int, str], list[tuple]] = {}
        patch_cache: dict[str, np.ndarray] = {}

        def _load_main_patch(key: str) -> np.ndarray:
            arr = patch_cache.get(key)
            if arr is None:
                arr = _patch(ctx, key, page)
                patch_cache[key] = arr
            return arr

        def _match_column(cc, alt: bool = False) -> ColumnMatch:
            # `alt`：row_segment `alt_cut` 备选切法的列（chars.alt_columns）——不走跨轮次格级复用（id 与主切法同号，
            # 复用记录是主切法的），在主切法之后单独判；仅当同列同 sub 存在 IoU≥0.92 且图块像素完全一致的
            # 主格匹配结果（且非 timeout／非自引用）时复用主格结果，不进 _PageBatch 的分块（主切法的浮点结果不受影响）
            if not cc.ok:
                return ColumnMatch(col=cc.col, ok=False, error=cc.error)
            recs: list[MatchRec] = []
            for r in cc.chars:
                if r.cell_type != "char" or not r.patch_key:
                    continue
                cnt["total"] += 1
                if alt:
                    cnt["alt_total"] += 1
                if not alt and r.id in reuse:
                    recs.append(reuse[r.id])
                    cnt["reused"] += 1
                    continue
                # 图块读不到 / 再生不出来 → 整页失败（引擎记 failed、旧产物不动），不降级。
                # 2026-10-05 前这里吞异常记成 diff+`no_patch`，接着往下放行，读图出问题时
                # 整页静默变质而状态显示正常（overview#407）。
                img = _patch(ctx, r.patch_key, page)
                if alt and alt_main_idx:
                    reused_alt = _find_alt_reuse(r, cc.col, img, alt_main_idx, _load_main_patch)
                    if reused_alt is not None:
                        recs.append(reused_alt)
                        cnt["alt_reused"] += 1
                        continue
                is_punct = (getattr(r, "step3_kind", None) == "punct")
                # 预算关着就不传 deadline 关键字（老接口的匹配器替身不认它）
                dl = ({"deadline": time.monotonic() + p.cell_budget_s}
                      if p.cell_budget_s > 0 else {})
                norm = normalize_patch(img, is_punct)
                if agree is not None:
                    agree.begin()
                try:
                    m = matcher.match(norm, exclude_id=r.id, **dl)
                except MatchTimeout:
                    recs.append(_timeout_rec(r, p.cell_budget_s))
                    cnt["timeout"] += 1
                    continue
                agree_ev = agree.evidence(m, norm, r.id) if agree is not None else None
                cand_variants: list[CandidateMatch] = []
                timed_out = False
                for cv in (r.cand_variants or []):
                    try:
                        cimg = ctx.image("char_patch", cv.patch_key)
                    except (KeyError, ValueError):
                        # 候选试切的键（`…_L0`）按设计不可再生（cell_shrink.render 反解不了）：
                        # 缓存里没有就是没有（云端快照不带 cache/），只少这一路证据、不影响本格判决。
                        # 文件在却读不出来是 OSError，不在这里接——照样停页（overview#407）。
                        continue
                    try:
                        cm = matcher.match(normalize_patch(cimg, is_punct),
                                           exclude_id=r.id, **dl)
                    except MatchTimeout:
                        timed_out = True
                        break
                    cvd = decide_variant(cm, state)
                    cv_verdict, cv_char = cvd.verdict, cvd.char
                    cand_variants.append(CandidateMatch(
                        side=cv.side, cand_idx=cv.cand_idx, verdict=cv_verdict, char=cv_char,
                        cov=round(float(cm.cov), 4), wmax=round(float(cm.wmax), 2),
                        candidates=[(cc, round(float(vv), 4))
                                    for cc, vv in cm.candidates[:p.max_candidates]]))
                if timed_out:
                    recs.append(_timeout_rec(r, p.cell_budget_s))
                    cnt["timeout"] += 1
                    continue
                # 判决层规则（借库降档 → 共识升档 → 近形升档），顺序与参数见 glyph_rules.RULES
                state.agree_ev = agree_ev
                d = decide(m, state)
                verdict, char, matched_id, cov, wmax, via = d.verdict, d.char, d.matched_id, d.cov, d.wmax, d.via
                guard, stage_ev, cands = m.guard, None, m.candidates
                if stages is not None:
                    so = stages.apply(verdict, m, normalize_patch(img, is_punct), img, r.id, r.id)
                    stage_ev = so.stage
                    if so.candidates is not None:
                        cands = so.candidates
                    if so.verdict is not None:
                        verdict, guard = so.verdict, so.guard
                        if so.verdict == "same":
                            if so.char != char:
                                matched_id = None
                            char, via = so.char, so.via
                        else:
                            char, matched_id = None, None
                # 库外反证（open_set）：所有升档之后看最终判 same 的格；enforce 时超阈降 unsure
                os_ev = None
                if open_set is not None:
                    verdict, os_guard, char, cands, os_ev = open_set.settle(verdict, char, cov, cands, norm, p.max_candidates)
                    if os_guard is not None:
                        guard, matched_id = os_guard, None
                # 组／书级追加形近护栏（guard_pairs）：最后一道，判 same 且字落表就降 unsure
                if extra_partners and verdict == "same" and char in extra_partners:
                    have = {c for c, _ in cands}
                    cands = list(cands) + [(q, 0.0) for q in sorted(extra_partners[char]) if q not in have]
                    verdict, guard, char, matched_id = "unsure", "never_match", None, None
                # 影子升档：AI 判／来源已撤的刻例不再能把这格升 same，但原来只查 same 格的几道拦截会跟着不跑、
                # 让下游通道照放（殿本02「變」放成「𠮓」，CV0 12-23）。按「它们还在时会不会升 same」照查一遍，只拦不放。
                shadow = getattr(m, "near_shape_shadow", None)
                if shadow is not None and verdict != "same" and guard is None:
                    sm = dataclasses.replace(m, candidates=shadow[0], near_shape=shadow[1])
                    sd = decide(sm, state)
                    if sd.verdict == "same":
                        b_guard, b_stage, b_os = None, None, None
                        if stages is not None:
                            so = stages.apply("same", sm, normalize_patch(img, is_punct), img, r.id,
                                              r.id)
                            if so.verdict == "unsure" and so.guard:
                                b_guard, b_stage = so.guard, so.stage
                        if open_set is not None and b_guard is None:
                            _v, b_guard, _c, b_cands, b_os = open_set.settle("same", sd.char, sd.cov, sm.candidates,
                                                                             norm, p.max_candidates)
                            if b_guard is not None:
                                cands, os_ev = b_cands, b_os
                        if b_guard is None and sd.char in extra_partners:
                            b_guard = "never_match"
                        if b_guard is not None:
                            verdict, guard, char, matched_id = "unsure", b_guard, None, None
                            stage_ev = b_stage or stage_ev
                recs.append(MatchRec(
                    id=r.id, slot=r.slot, sub=r.sub,
                    verdict=verdict, char=char, matched_id=matched_id,
                    cov=round(float(cov), 4), wmax=round(float(wmax), 2),
                    candidates=[(c, round(float(v), 4))
                                for c, v in cands[:p.max_candidates]],
                    guard=guard, n_verified=int(m.n_verified), via=via,
                    cand_id=_cand_id(cands[:p.max_candidates], getattr(m, "cand_ids", None)),
                    img_self=getattr(m, "img_self", None) if _IMG_SELF_REPORT() else None,
                    img_self_top=(list(m.img_self_top) if getattr(m, "img_self_top", None) else None) if _IMG_SELF_REPORT() else None,
                    cand_variants=cand_variants, near_shape=m.near_shape, stage=stage_ev, agree=agree_ev,
                    open_set=os_ev))
            return ColumnMatch(col=cc.col, ok=True, chars=recs)

        out: list[ColumnMatch] = [_match_column(cc) for cc in chars.columns]
        if chars.alt_columns:
            alt_main_idx = _build_alt_reuse_index(chars.columns, out)
        alt_out: list[ColumnMatch] = [carry_alt_id([_match_column(cc, alt=True)], [cc])[0] for cc in chars.alt_columns]
        n_reused, n_total, n_timeout = cnt["reused"], cnt["total"], cnt["timeout"]
        log_reuse(ctx, self, page, n_reused, n_total)
        if cnt["alt_reused"]:
            log.info("glyph_match p%s: 备选列复用主列 %d/%d 格（IoU≥%.2f 且图块一致）",
                     page, cnt["alt_reused"], cnt["alt_total"], ALT_REUSE_IOU)
        if tier is not None:
            log.info("glyph_match p%s: 分级查库 %d 次查询里 %d 次查了整库", page, matcher.n_query, matcher.n_full)
        if n_timeout:
            log.warning("glyph_match p%s: %d/%d 格超过 %gs 预算，记 timeout 转人审",
                        page, n_timeout, n_total, p.cell_budget_s)
        _img_self_report(matcher, page)
        return {"glyph_match": PageMatch(
            page=page, db_fingerprint=p.db_fingerprint, columns=out,
            **({"alt_columns": alt_out} if alt_out else {}),
            **({"img_self_report": True} if _IMG_SELF_REPORT() else {}))}


ALT_REUSE_IOU = 0.92


def _bbox_iou(a, b) -> float:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    iw, ih = ix1 - ix0, iy1 - iy0
    if iw <= 0.0 or ih <= 0.0:
        return 0.0
    inter = iw * ih
    area_a = max(0.0, ax1 - ax0) * max(0.0, ay1 - ay0)
    area_b = max(0.0, bx1 - bx0) * max(0.0, by1 - by0)
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def _build_alt_reuse_index(main_cols, main_out) -> dict[tuple[int, str], list[tuple]]:
    """主列匹配结果索引：(col, sub) -> [(main_char_rec, main_match_rec), ...] 供备选列复用。"""
    idx: dict[tuple[int, str], list[tuple]] = {}
    for cc, cm in zip(main_cols, main_out):
        if not cc.ok or not cm.ok:
            continue
        rec_by_id = {rec.id: rec for rec in cm.chars}
        for mr in cc.chars:
            if mr.cell_type != "char" or not mr.patch_key or not mr.bbox_page or len(mr.bbox_page) != 4:
                continue
            mrec = rec_by_id.get(mr.id)
            if mrec is None:
                continue
            if (mrec.guard == "timeout" or mrec.via == "timeout"
                    or mrec.matched_id == mr.id or mrec.cand_id == mr.id):
                continue
            idx.setdefault((cc.col, mr.sub or ""), []).append((mr, mrec))
    return idx


def _patches_equal(a: np.ndarray, b: np.ndarray) -> bool:
    return a.shape == b.shape and a.dtype == b.dtype and bool(np.array_equal(a, b))


def _find_alt_reuse(alt_r, col: int, alt_img: np.ndarray, main_idx: dict,
                    load_patch) -> "MatchRec | None":
    """备选格在同列同 sub 的主格中找 IoU≥ALT_REUSE_IOU 且图块像素完全一致的匹配结果。"""
    if not alt_r.bbox_page or len(alt_r.bbox_page) != 4 or alt_r.cand_variants:
        return None
    cands = main_idx.get((col, alt_r.sub or ""))
    if not cands:
        return None
    alt_is_punct = (getattr(alt_r, "step3_kind", None) == "punct")
    scored: list[tuple[float, object, MatchRec]] = []
    for mr, mrec in cands:
        if (getattr(mr, "step3_kind", None) == "punct") != alt_is_punct:
            continue
        if mrec.matched_id == alt_r.id or mrec.cand_id == alt_r.id:
            continue
        iou = _bbox_iou(alt_r.bbox_page, mr.bbox_page)
        if iou >= ALT_REUSE_IOU:
            scored.append((iou, mr, mrec))
    if not scored:
        return None
    scored.sort(key=lambda t: t[0], reverse=True)
    for _iou, mr, mrec in scored:
        if _patches_equal(alt_img, load_patch(mr.patch_key)):
            return mrec.model_copy(
                update={"id": alt_r.id, "slot": alt_r.slot, "sub": alt_r.sub, "cand_variants": []},
                deep=True,
            )
    return None


def _IMG_SELF_REPORT() -> bool:
    """`GUJI_IMG_SELF_REPORT=1`：各格写 `img_self`／`img_self_top`（缺省不写，产物与改前逐字节相同；开关不进指纹，页上记 `img_self_report`）。"""
    return os.environ.get("GUJI_IMG_SELF_REPORT") == "1"


def _cand_id(cands, by_char) -> "str | None":
    """库首位候选（最终候选的第一个字）的分是哪条刻例给的：按字查匹配器记的 `cand_ids`，在分段判定、库外反证、对家补位
    都做完之后取，所以就是最终首位字的刻例；对家补位／库外首位等匹配器没验过的字、没候选、没命中都返回 None（不落盘）。"""
    if not by_char or not cands:
        return None
    return by_char.get(cands[0][0])


def _page_queries(ctx: RunContext, page: int, chars: "PageChars", reuse: dict,
                  normalize_patch) -> list[np.ndarray]:
    """`batch_knn` 的第一遍：本页要匹配的图（格与它的候选试切）的归一结果，顺序与 `run_page`
    逐格判时调匹配器的顺序相同。读图出错的照逐格判时的规矩：格的图读不出来整页失败，
    候选试切的键再生不了就跳过。"""
    out: list[np.ndarray] = []
    for cc in chars.columns:
        if not cc.ok:
            continue
        for r in cc.chars:
            if r.cell_type != "char" or not r.patch_key or r.id in reuse:
                continue
            is_punct = (getattr(r, "step3_kind", None) == "punct")
            out.append(normalize_patch(_patch(ctx, r.patch_key, page), is_punct))
            for cv in (r.cand_variants or []):
                try:
                    cimg = ctx.image("char_patch", cv.patch_key)
                except (KeyError, ValueError):
                    continue
                out.append(normalize_patch(cimg, is_punct))
    return out


class _PageBatch:
    """`batch_knn`：包住匹配器，按本页查询顺序每 `CHUNK` 个做一次「查询特征 × 整库特征」矩阵乘，
    逐格判时把现成的那一行相似度递给 `GlyphMatcher.match(sims=…)`。查询按归一图内容（sha1）认，
    认不出的（不该有）照旧逐格算。其余属性原样转给被包的匹配器。"""
    CHUNK = 64

    def __init__(self, matcher, norms: list[np.ndarray]):
        self._m = matcher
        self._norms = norms
        self._idx: dict[bytes, int] = {}
        for i, n in enumerate(norms):
            self._idx.setdefault(self._key(n), i)
        self._feats: dict[int, np.ndarray] = {}
        self._c0 = -1
        self._S: np.ndarray | None = None

    @staticmethod
    def _key(norm: np.ndarray) -> bytes:
        return hashlib.sha1(repr((norm.shape, norm.dtype.str)).encode() + norm.tobytes()).digest()

    def __getattr__(self, name):
        return getattr(self._m, name)

    def _feat(self, i: int) -> np.ndarray:
        f = self._feats.get(i)
        if f is None:
            f = np.asarray(self._m._feature.extract(self._norms[i][None, ...])[0], dtype=np.float32)
            self._feats[i] = f
        return f

    def match(self, norm: np.ndarray, **kw):
        i = self._idx.get(self._key(norm))
        if i is None:
            return self._m.match(norm, **kw)
        F = self._m.library_matrix()
        if F.ndim != 2 or not F.shape[0]:      # 库是空的（新书刻本库还没有字）：没有可合批的，逐格判
            return self._m.match(norm, **kw)
        c0 = i - i % self.CHUNK
        if c0 != self._c0:
            t0 = time.monotonic()
            Q = np.stack([self._feat(j) for j in range(c0, min(c0 + self.CHUNK, len(self._norms)))])
            self._S = Q @ F.T
            self._c0 = c0
            if kw.get("deadline") is not None:      # 这一块的矩阵乘是 64 格共用的，不算进这一格的预算
                kw["deadline"] += time.monotonic() - t0
        return self._m.match(norm, feat=self._feat(i), sims=self._S[i - c0], **kw)


FONT_PREFIX = "font:"
_SUBSETS: dict[int, tuple] = {}


_GATED: dict = {}


def _with_same_gate(matcher, cov: float | None, wmax: float | None):
    """`same_cov`／`same_wmax`：缓存匹配器的浅拷贝，只换 same 档单对门槛（库表共用，不复制）。
    不改缓存里那份——控制台单点查询共用它。按 (原匹配器, 门槛) 缓存，只留最近一份。"""
    import copy
    k = (id(matcher), cov, wmax)
    hit = _GATED.get(k)
    if hit is not None and hit[0] is matcher:
        return hit[1]
    g = copy.copy(matcher)
    if cov is not None:
        g.cov_high = float(cov)
    if wmax is not None:
        g.miss_wmax = float(wmax)
    _GATED.clear()
    _GATED[k] = (matcher, g)
    return g


_CAPPED: dict = {}


def _with_knn_cap(matcher, per_char: int, per_char_top: int):
    """`knn_per_char`：缓存匹配器的浅拷贝，只设 kNN 每字限额（同 `_with_same_gate`，不改缓存里那份）。"""
    import copy
    k = (id(matcher), per_char, per_char_top)
    hit = _CAPPED.get(k)
    if hit is not None and hit[0] is matcher:
        return hit[1]
    g = copy.copy(matcher)
    g.per_char = int(per_char)
    g.per_char_top = int(per_char_top)
    _CAPPED.clear()
    _CAPPED[k] = (matcher, g)
    return g


_SIM: dict = {}


def _with_sim_model(matcher, cfg):
    """`sim_model`：缓存匹配器的浅拷贝，精验换成 CNN 逐对相似度（`clustering.sim_cnn.CnnVerifier`）。
    整库嵌入只算一次（按 (原匹配器, 配置) 缓存，只留最近一份）；不改缓存里那份。"""
    import copy
    from ..clustering.sim_cnn import CnnVerifier, SimModelConfig
    c = SimModelConfig.from_any(cfg)
    k = (id(matcher), c)
    hit = _SIM.get(k)
    if hit is not None and hit[0] is matcher:
        return hit[1]
    g = copy.copy(matcher)
    g._verify = CnnVerifier(c, matcher._patches)
    from ..clustering.lib_emb_cache import install
    install(g._verify, c.path)             # 整库嵌入走盘缓存（同库同权重第二次起不重算，结果逐位相同）
    g.verify_method = "cnn"
    _SIM.clear()
    _SIM[k] = (matcher, g)
    return g


def _attach_row_meta(matcher, p) -> None:
    """给匹配器装上每条刻例的 (u, cell_now)（`evidence.u`／来源事件的 u／`evidence.cell_now`）；按库指纹只装一次。"""
    key = (str(p.db_path), p.db_fingerprint)
    if getattr(matcher, "_row_meta_key", None) == key:
        return
    from ..clustering.match import row_meta_from_db
    from ..feedback.cell_identity import event_uids
    matcher.row_meta = row_meta_from_db(p.db_path, event_uids())
    matcher.machine_rows = _machine_rows(p.db_path)
    matcher.img_self_kept = []
    matcher._row_meta_key = key


def _img_self_report(matcher, page: int) -> None:
    """本页按图摘自证的命中：日志一行；设了环境变量 `GUJI_IMG_SELF_DUMP=<路径>` 时每条追加一行 json（回放量数／给 GM2 的清单用）。"""
    hits = getattr(matcher, "img_self_kept", None)
    if not hits:
        return
    n_ex = sum(1 for h in hits if h[2] == "excluded")
    n_hu = sum(1 for h in hits if h[2] == "excluded_human")
    log.info("glyph_match p%s: 按图摘自证 摘 %d 条机器刻例、%d 条用户点过的同图刻例，留 %d 条", page, n_ex, n_hu, len(hits) - n_ex - n_hu)
    path = os.environ.get("GUJI_IMG_SELF_DUMP")
    if path:
        import json
        with open(path, "a", encoding="utf-8") as fh:
            for cell, row, tag in hits:
                fh.write(json.dumps({"page": page, "cell": cell, "row": row, "tag": tag}, ensure_ascii=False) + "\n")
    hits.clear()


def _machine_rows(db_path) -> "frozenset | None":
    """库里机器／AI 来的刻例号（来源现算 `glyph_signals.origin_of` ∈ auto／ai）；按图摘自证只摘这些（用户点过的、来源不明的不摘）。
    读不到库／表＝None（不摘，与改前逐位相同）。"""
    import sqlite3
    from pathlib import Path

    from .glyph_signals import origin_of
    if not db_path or not Path(str(db_path)).exists():
        return None
    out = set()
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as c:
            for iid, prov, ev in c.execute("SELECT instance_id, provenance, evidence FROM admissions"):
                if origin_of(prov, ev) in ("auto", "ai"):
                    out.add(str(iid))
    except sqlite3.Error:
        return None
    return frozenset(out)


def _keben_subset(matcher):
    """整库匹配器里刻本那部分（id 不以 `font:` 起头）组成的匹配器，`font_tier` 用。

    浅拷贝原匹配器（配置、护栏、近形决胜原样），只换装库的几张表；特征矩阵抽成一份连续的（殿本 1.8 万条约
    130 MB），归一图与特征行是原匹配器那几行本身，不复制。按原匹配器对象缓存，fork 出的 worker 共用主进程建的那份。"""
    import copy
    hit = _SUBSETS.get(id(matcher))
    if hit is not None and hit[0] is matcher:
        return hit[1]
    rows = [j for j, iid in enumerate(matcher._ids) if not str(iid).startswith(FONT_PREFIX)]
    sub = copy.copy(matcher)
    sub._ids = [matcher._ids[j] for j in rows]
    sub._chars = [matcher._chars[j] for j in rows]
    sub._patches = [matcher._patches[j] for j in rows]
    sub._feats = [matcher._feats[j] for j in rows]
    sub._F = np.ascontiguousarray(matcher.library_matrix()[rows]) if rows else None
    sub._char_set = set(sub._chars)
    sub._rows_of = None
    sub._cell_index = None
    sub._cell_index_n = -1
    n_of: dict[str, int] = {}
    for c in sub._chars:
        n_of[c] = n_of.get(c, 0) + 1
    sub.n_keben = n_of
    _SUBSETS.clear()                       # 只留最近一个库状态（同 seeding._MATCHER_CACHE）
    _SUBSETS[id(matcher)] = (matcher, sub)
    return sub


class _FontTier:
    """`font_tier`：先查刻本库，命中弱再查整库（见 `GlyphMatchParams.font_tier`）。其余属性转给整库匹配器。"""

    def __init__(self, full, sub, rule: dict):
        self._full = full
        self._sub = sub
        self._rule = rule
        self._n_of = getattr(sub, "n_keben", {})          # 包了 _PageBatch 也取得到（它把属性转给被包的）
        self.n_query = 0
        self.n_full = 0

    @staticmethod
    def rule(cfg) -> dict | None:
        if cfg is None or cfg is False:
            return None
        d = {"cov": 0.98, "margin": 0.03, "min_n": 0, "family": True, "family_fp": None}
        if isinstance(cfg, dict):
            unknown = set(cfg) - set(d)
            if unknown:
                raise ValueError(f"font_tier 不认识的键：{sorted(unknown)}")
            d.update(cfg)
        return d

    def __getattr__(self, name):
        return getattr(self._full, name)

    def strong(self, m) -> bool:
        """刻本库这一结果够不够用（够用就不查字体域）。"""
        if m.guard is not None or not m.candidates:
            return False
        top, cov = m.candidates[0]
        if self._rule["family"] and top in _family_chars():
            return False
        if self._rule["min_n"] > 0 and self._n_of.get(top, 0) < self._rule["min_n"]:
            return False
        if m.verdict == "same":
            return True
        if m.verdict != "unsure" or self._rule["cov"] is None or cov < self._rule["cov"]:
            return False
        nxt = next((v for c, v in m.candidates[1:] if c != top), None)
        return cov - (nxt if nxt is not None else 0.85) >= self._rule["margin"]

    def match(self, norm, **kw):
        self.n_query += 1
        m = self._sub.match(norm, **kw)
        if self.strong(m):
            return m
        self.n_full += 1
        kw.pop("feat", None)
        kw.pop("sims", None)
        return self._full.match(norm, **kw)


def _timeout_rec(r, budget_s: float) -> MatchRec:
    """超时格：没有任何库证据，当「库里没有」处理，但带 `guard="timeout"`，下游不当护栏外的普通 diff。"""
    return MatchRec(id=r.id, slot=r.slot, sub=r.sub, verdict="diff", guard="timeout")


class PatchUnavailable(RuntimeError):
    """本页某个字块读不到也再生不出来——这一页必须停下，不能降级成垃圾判决（overview#407）。"""


def _patch(ctx: RunContext, key: str, page: int):
    try:
        return ctx.image("char_patch", key)
    except Exception as e:                  # noqa: BLE001 —— 换成带页号与键的错误再抛，不吞
        raise PatchUnavailable(f"p{page} 字块 {key} 读不到: {type(e).__name__}: {e}") from e


def glyph_match_summary(book_id: str, pages: list[int] | None = None,
                        store=None) -> dict:
    """Step5-a 板块②聚合数字：匹配档位分布（same/unsure/diff 计数）+
    护栏触发计数。`glyph_match` 产物落盘的是逐字位 `MatchRec`，没有跨页
    聚合统计——07号任务卡已指出这个缺口，风格照抄 `align_ref_summary`。
    """
    from ..core.book import load_book
    from ..core.spec import page_key
    from ..products.store import ProductStore

    store = store or ProductStore()
    book = load_book(book_id)
    pages = pages if pages is not None else book.all_pages()
    n_pages = 0
    n_missing = 0
    verdict_counts = {"same": 0, "unsure": 0, "diff": 0}
    guard_counts: dict[str, int] = {}
    for pg in pages:
        pm: PageMatch | None = store.read(book_id, "glyph_match", page_key(pg), "glyph_match")
        if pm is None:
            n_missing += 1
            continue
        n_pages += 1
        for col in pm.columns:
            if not col.ok:
                continue
            for r in col.chars:
                verdict_counts[r.verdict] = verdict_counts.get(r.verdict, 0) + 1
                if r.guard:
                    guard_counts[r.guard] = guard_counts.get(r.guard, 0) + 1
    return {
        "n_pages": n_pages, "n_missing": n_missing,
        "verdict_counts": verdict_counts, "guard_counts": guard_counts,
    }


# ── 点名重算（`guji recheck`，见模块头「库指纹：记录，不判过期」）──────────────

def live_exemplars(db_path: str, edition: str | None = None) -> dict[str, set[str]]:
    """库里现役条目：{instance_id: {字头…}}，口径与 `seeding.load_matcher_from_db` 相同
    （exemplars ⋈ glyphs，按 edition 过滤）。`--dead` 拿它判「命中的条目还在不在、字头改没改」。"""
    import sqlite3
    sql = ("SELECT e.instance_id, g.char FROM exemplars e "
           "JOIN glyphs g ON g.glyph_id = e.glyph_id")
    args: tuple = ()
    if edition:
        sql += " WHERE g.edition_tag = ?"
        args = (edition,)
    out: dict[str, set[str]] = {}
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as c:
        for iid, ch in c.execute(sql, args):
            out.setdefault(str(iid), set()).add(str(ch))
    return out


def _rec_chars(r: MatchRec) -> set[str]:
    """一条记录里出现过的所有字：判定字、候选、候选试切的判定字与候选。"""
    out = {c for c, _ in r.candidates}
    if r.char:
        out.add(r.char)
    for cv in r.cand_variants:
        if cv.char:
            out.add(cv.char)
        out.update(c for c, _ in cv.candidates)
    return out


def recheck_reasons(r: MatchRec, chars: set[str] | frozenset = frozenset(),
                    verdicts: set[str] | frozenset = frozenset(),
                    live: dict[str, set[str]] | None = None) -> list[str]:
    """这一格为什么该重算（空表 = 不用）。三条相互独立，任一命中即点名：

    - `char`：记录里出现了点名的字（判定字 / 候选 / 候选试切）——那个字的库条目
      变了（新进、撤掉、改判），这些格的判决最可能跟着变；
    - `verdict`：判档在点名之列（如 unsure/diff：库长大后最可能升档的就是它们）；
    - `dead`：same 档命中的库条目已不在库里，或字头已不是记录里的字——
      判决的依据没了，必须重算（`live` 为 None 不查这一条）。
    """
    why: list[str] = []
    if chars and _rec_chars(r) & set(chars):
        why.append("char")
    if verdicts and r.verdict in verdicts:
        why.append("verdict")
    if live is not None and r.matched_id and r.char not in live.get(r.matched_id, ()):
        why.append("dead")
    return why
