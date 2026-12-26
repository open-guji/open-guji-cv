"""seed_admit 的参数（`SeedAdmitParams`）、退役／恒开参数表与参数指纹的去键规则。

2026-11-23 CV4 整理 seed_admit 时从 `steps/seed_admit.py` 原样搬出（纯搬家，代码一字未改；`seed_admit` 照旧
re-export 这里的名字，外面 `from open_guji_cv.steps.seed_admit import SeedAdmitParams` 不用改）。
本模块在 `seed_admit` 的 `code_deps` 里，改了照常让各书 seed_admit 过期。
"""

from __future__ import annotations

import copy
import logging
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_serializer, model_validator

from ..hanzi.slices import BASELINE_SIMP
from ..hanzi.symbols import auto_admit_symbols, ref_blank_confusables, shape_confusables
from .seed_admit_params_tables import (  # noqa: F401  参数表搬到 seed_admit_params_tables（2026-12-15），这里 re-export
    _ALWAYS_ON,
    _ALWAYS_ON_IN_DUMP,
    _CONSTANTS,
    _DUMP_DROP,
    _DUMP_DROP_HASH,
    _MOVED_TO_BOOK,
    _RARE_REF_COORD_MIN_COV,
    _RETIRED,
    _RETIRED_IN_DUMP,
    _SAME_WRITING_KEEP,
    _SEAL_LIB_COV,
    NEAR_FROM_3B_DEFAULT,
    SOLVER_FROM_3B_DEFAULT,
)

#: 符号放行缺省名单：由 `config/symbol_admit.tsv` 派生（2026-12-10，GUJI-784；改名单改表，不改这里）
_SYM_AUTO = auto_admit_symbols()
_SYM_REF_FROM = ref_blank_confusables()
_SYM_SHAPE_FROM = shape_confusables()

_log = logging.getLogger("open_guji_cv.steps.seed_admit")

REFERENCE_TRUST_SHAPE_GROUPS = ("guang", "yh", "fc", "em", "weiw", "lv", "qik", "lih", "jue", "jiao", "weim", "zh")
REFERENCE_TRUST_ABSTAIN_GROUPS = ("jys", "zh")
REFERENCE_TRUST_LIFT_SHAPE_GROUPS = ("ry",)
FOLLOW_REF_VARIANTS_REV = 1


def _flow_groups():
    from ..groups.registry import FLOW_GROUPS
    return FLOW_GROUPS


def _default_flow_groups() -> tuple:
    from ..groups.registry import generic_flow_names
    return generic_flow_names()


class SeedAdmitParams(BaseModel):
    variants: str = ""                  # 异体表；空 = VariantMap 默认
    semantic_extra: str = ""            # 书级补语义对「异体=正字,…」，叠在 VariantMap 之上（如史記 圗=圖：语义同、字形层照刻形）；空＝不补、不进 dump（A22 11-16）
    # ── `solo_cov` = 0.99（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    match_solo 的 cov 闸，实测拐点
    use_context: bool = True            # 把 Step6 的定字当第三路证据
    # ── `context_margin` = 0.7（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    用它时的 margin 门槛（生产值）
    # ── `always_review` = '己已巳'（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    这些字不采信字形/OCR 通道的判决（用户 2026-09-04 定，2026-09-11 改口不再是
    #    「永远人审」）：命中时先清空 `admission_decision` 给的通道，只看 `relax_split_ref`
    #    （整理本给字）与下面的 context 通道（Step6 上下文判定）能不能定下来；两条都没有
    #    结果才落人审。
    #    2026-10-18（S6）起本族「哪个字」只由字组统一流程定：`group_flow` 点名 `jys` 时，这里放进来的格（`split_ref`／
    #    `context`）在页末按文意复核——文意给了别的字就改字，没有文意证据就降审。**没点名 `jys` 的书，`split_ref` 放行的
    #    就是整理本字、不再有任何复核**（旧的 `_resolve_ji_yi_si` 已删）。缺省值不改：vol04 A/B 上它＋`group_flow` 比旧路
    #    放行多 8 格（强真值 40/0 → 48/0）。
    edition: str = "wuyingdian_zongmu"  # 本书用字账（variant_ledger）的键
    # 整理本通道原来在这里配 corpus/corpus_fingerprint，2026-09-09 挪去了
    # `align_ref`（Step5-d，正式 Step，产物带自己的语料指纹）——本步只消费
    # 它的产物，通道开不开看 `align_ref` 锚没锚上，不用再在这里配一份。
    # ── `use_exclusions`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）：查 config/crop_exclusions.jsonl（切坏的图块不进库不出卡）
    exclusions: str = ""                # 名单路径；空 = exclusions.py 默认
    # ── `exclusion_origins` = 'human,gate,pipeline'（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    采信名单里的哪几档来源（逗号分隔）。
    #    **按证据强度分级，别一刀切**（`exclusions.py` 模块头的纪律）：`human` 是人眼实锤；
    #    `gate` / `pipeline` 是管线确定层旗标；`pipeline-suspect` 那 216 条**实测只有约 27%
    #    是真有问题**——全采信会误伤约 150 个好格子（58 页上实测命中 68 条）。所以默认不含它，
    #    要复核时显式打开，或等重扫后逐条判。
    # ── `use_note_lexicon`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）：版本注闭集通道（段级，只作用于夹注格）
    note_lexicon: str = ""              # 词表路径；空 = note_lexicon.py 默认
    # ── `note_min_sim` = 0.7（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    段相似度下限（见 note_lexicon.MIN_SIM）
    note_fingerprint: str = ""          # 自动填：词表变了产物过期
    use_human_verdicts: bool = True     # 人裁过的位直接采信人裁字形（最高优先级）
    # ── `human_unbound_review`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 人裁绑丢闸（2026-10-20，GUJI-697，Sheldon 定：**人裁永远是最高优先级，新放行不许顶掉旧人裁**）。
    #
    # 重切之后，人裁要经绑定表（`feedback/bindings.py`）找回现在对应的格；切开／合并／格没了／锚补不出来的，
    # 绑定表判「不采信」，人裁就从 `_human_shapes`／`human_chars` 里消失了——原来的设计说「回待审」，
    # 但本步并没有把那一格拦下，后面的自动通道照常放行，**人裁被机器悄悄顶掉、没有任何报错**
    # （册2 在 cv dev 上重跑实测：22:6:7 人裁「戕」→ 放行「成」，64:9:21「止」→「什」）。
    #
    # 开着（缺省）时：原编号上有绑丢的人裁、而这一格最后放行的字与人裁的字**不一样** → 退回待审
    # （`doubts` 记 `human_unbound`，`evidence.human_unbound = {char, status, event}`，日志 warning）；
    # 放行的字与人裁一致的照常放行，只在 evidence 上挂标记。只降级、不改字、不放行。放在所有遍之后。
    # 格是不是还是当年那一格不知道（正因为绑不上），所以交给人看图，不拿旧字直接顶上。
    # ── `evict_review`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 撤库重审闸（Sheldon 2026-11-09）：人在库内刻例审阅卡上「撤库」（带 `review` 的 `glyph_audit evict` 事件，
    # 见 `feedback/lookup.evict_review_cells`）的格，多半切坏、看不出是哪个字，**文本撤下来、重新人审**：
    # 这一格机器放行的一律退回待审（`doubts` 记 `evict_review`，待审原因归 seg_defect），之后人再裁的照常采信。
    # 只降级、不改字、不放行，放在所有遍之后。没有这类事件的书产物不变。
    human_unbound_shift_ok: bool = True
    """人裁绑丢闸的顺移豁免（缺省开（2026-11-25 CV4 起缺省改成三本主力书都设的值，Sheldon 11-24 定；参数 dump 仍按旧缺省去键，设了旧值或没设而用新缺省的册指纹分别照旧／改变）；史記 2026-11-01 实测）。

    早期快审的人裁是在旧切分上做的，重切后同列多/少了一格，旧编号上现在是另一个字；补锚档
    （`feedback/anchor_backfill.py`）同列旁证不够时锚不上，人裁按原编号挂到现格上，现格机器放行的字
    （与整理本一致）跟旧人裁不同 → 被闸退回待审。史記册 01–03 这样退回的 401 格里约 360 格是这种。

    开着时，绑丢的人裁只在下面三条**同时**成立时不降级（evidence 照挂 `human_unbound`，另挂 `shift_ok`）：
    绑定状态是 `unanchored`（没有几何，只是编号对不上）；本格放行的字＝整理本在本格的字；
    旧人裁的字＝整理本在同列同半行 ±2 格内某一格的字（即旧编号顺移到了邻格）。只免降级，不改字、不放行。
    「整理本在本格／邻格的字」先看现役对位，缺格的用坐标对位字补（`coord_fallback` 放行的格没有现役对位；2026-11-03，史記第 2 轮 49 格里 32 格因此没被豁免）。"""
    db_path: str = ""    # 读人裁记录用；与 glyph_match 同一个库。留空 = 按 workspace 解析
    human_fingerprint: str = ""         # 自动填：人裁进库了本步要重跑
    iron_config_fingerprint: str = ""
    """自动填：`config/iron_extra_confusable.json`（铁证闸的追加形近/形不可分表）
    变了本步要重跑。开不开铁证闸看册配置 `iron_gate:`（`StepSpec.book_deps`
    已经把这个字段收进指纹了，这里只管配置文件内容本身）。"""
    # ── `iron_ref_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 铁证放行前与整理本互证（2026-09-27 整理 Z7 实测）：铁证定的字与 `align_ref`
    # 对齐字**语义不同**就不放行、落人审（同 `context_conflicts_ref`）。vol03 铁证放行
    # 11 格错 3（曰/白、夬/夫、而/面），三格 align_ref 都标了 replace——库里够像的刻例
    # 是形近字，整理本早就说了不是它。没有对齐字的格不拦。
    # ── `iron_confusable_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 铁证首选与证人（整理本）是**已知形近对**、字又不同就不放行、落人审（overview#426，
    # doubt `iron_confusable_ref`）。证人取现役对位字和坐标对位字（`align_ref.coord`）两路——
    # vol04 铁证放行 20 格错 3（曰/日×2、人/八），三格现役对位都被库分歧过滤掉了
    # （`n_lib_dropped`），`iron_ref_guard` 看不到证人，坐标对位里证人是对的。形近对只认现成表：
    # `confusable.partners()`（手工核过 + 人裁确认 + 字体 τ≥0.988）与铁证补充表
    # `iron_extra_confusable.json`。语义同字（异体、码位）不拦。
    # ── `iron_coord_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 铁证放行前与坐标对位字互证（A20 2026-10-24，A31 vol07:30:4:8 水→木 引出）：现役对位字被库分歧过滤掉
    # （`n_lib_dropped`，`align_char` 为空）时，`iron_ref_guard` 看不到证人，`iron_confusable_guard` 又只认形近表；
    # 坐标对位（`align_ref.coord`）还给得出整理本字，它与铁证字语义不同、两字之间也没有直接异体边
    # （`_direct_variant_edge`，挡住 會/㑹 这类整理本异体写法）→ 不放行，doubt `iron_vs_coord`。现役对位字在时不看坐标对位
    # （归 `iron_ref_guard`）；空格位与 `〓` 不算证人。殿本 17 册 main 包回放命中 14 格（宫/官 ×10、子/予、人/代、木/本、
    # 木/水），看图 13 格是错放、木/本 1 格难分，没有拦下看得出是对的格（cv#522）。戌/戊 有直接异体边（关系层 T1），漏 1 格。
    # ── `iron_ex_missing_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 铁证判别器取候选字的人裁刻例原图做成对复核（每字最多 8 例，`_iron_decide.ex_raws`），
    # 原图在缓存（`GUJI_CACHE_DIR`）里别册别页的 `char_patch`；缓存没有那一例就静默跳过——
    # 同输入、同代码、同 yaml，**只因缓存里有没有别册的字块**，放行结果就会变（overview#554，
    # vol01:90:1:17a／91:1:15 复现：只有 vol01 缓存 vs vol01–07 全在，结果不同）。
    # 开着：铁证本要放行、但判别时有刻例原图缺失（缓存里没有），**不放行**，转待审并记 doubt
    # `iron_ex_missing`，`evidence.iron_ex_missing` 记缺的例数。只会收紧，缓存齐全时与关着逐格一致。
    # v1 旧坐标等「本来就认不出的形状」不算缺（与缓存无关，各环境一样）。
    # ── `iron_ex_from_store`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 铁证判别器的人裁刻例原图改从**字形库**取（A20 2026-11-05，用户「可以修」）：缺省（关）从缓存里
    # 别册别页的 `char_patch` 取，执行机缓存里有哪些册全看它跑过什么——同代码同输入，`iron_ex_missing`
    # 随机器变（史記 01 任务库 #459/#460：8 页只差这一项，两边各缺各的）。开着：刻例图取字形库
    # `instances.patch_png`（与人裁匹配器同一份，册钉了字形库就各机一样），裁到 canonical 图里原裁切
    # 那一块（canonical 只平移不放大，字的像素尺寸不变），缓存一概不读。字形库里人裁实例都有图，
    # `iron_ex_missing` 基本不再出现。会改放行（多出原先缺图转待审的格、刻例图与缓存版本不同的格判别距离变），
    # 2026-11-05 用户定缺省开（史記 01 A/B 见 doc/开关登记表.md）；关着就是老口径（读缓存）。

    # ── `context_blank_gate`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 上下文通道对近空白字块弃权（2026-09-27 D 铁证复核：`vol03:9:9:21` 字块几乎
    # 是空白，`context` 通道仍把它放行成「今」——上下文判定只看文意，不看这一格
    # 到底有没有墨）。字块（`char_index` 的 `ink_ratio`）低于 `context_min_ink`
    # 时不走 context 通道，落人审（`context_blank_cell`）。只挡 context 这一条
    # 通道——`match_solo`/`iron` 等字形通道本身就要求库里能验出「像」，空白格
    # verify 不出 same，链路里已经挡住了，不需要重复设闸。
    # ── `context_min_ink` = 0.05（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `context_blank_gate` 的墨量闸。bxgb + vol03 两书全书 `char_index.ink_ratio`
    #    分布实测（`scripts/measure_context_ink_gate.py`）＋逐格看图定的界：vol03 全
    #    书 `channel=context` 的 262 格里最低 4 格（0.0415~0.0493，含 `vol03:9:9:21`
    #    ink=0.0493、`vol03:67:9:21` ink=0.0415）图上看**都是空白**（碎墨点/划痕，
    #    非字）；再往上第一个「像样」的格是 `vol03:33:2:1`（一，ink=0.0677）——
    #    「一」只有一横，天然低墨，图上确认是真字；中间 0.0604（莫）图上零散不
    #    确定，落在闸的"不拦"一侧（新闸第一版，拿不准就不拦，比错拦一个真字更
    #    安全）。取 **0.05**：压在「确认空白」（≤0.0493）与「确认真字」（0.0677）
    #    之间。bxgb 全书 `channel=context` 134 格最低也有 0.1093（臣），阈值对它
    #    是纯保险栓、不会误伤。
    # ── `context_max_aspect` = 2.5（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `context_blank_gate` 的姊妹闸（A24 11-01，A32 报错放 vol39:176:3:1）：正文字块（不是夹注）高宽比大于它时不走 context 通道，
    #    落人审（`context_tall_cell`）。高宽比 ≥2.5 的字块是印章边框碎块／粘连切多了的残片，字形库「像」只因为十、卜、丨 这类
    #    竖笔字太容易匹配，context 又只看文意。r5 全 93 册 context 通道放行里只有 3 格（vol39:176:3:1 十 3.3、vol82:191:4:4 十 3.9、
    #    vol96:95:9:2 卜 4.0）；字形通道（match_ref 等，库验过 same）不受影响。0＝关。只收紧。
    # ── `relax_split_ref`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 己/已/巳：整理本给了字就放行——文意取整理本，字形取库 top1（用户 2026-09-06：
    # 「没必要每次都单独让我选文意，根据上下文或整理本直接选；字形选哪个都行」）。
    # 实测 41 条人裁：文意对 39、字形对 40。关掉不等于「永远人审」——下面的 context
    # 通道（2026-09-11 起对己已巳不再排除）仍可能在没有整理本时单独放行。放进来的字由 `group_flow`（jys 组）复核，
    # 见 `always_review`。
    group_flow: tuple[str, ...] = Field(default_factory=_default_flow_groups)   # 缺省开通用字组（11-04 起不含码位组 cp_*，它们是殿本的码位结论；2026-10-23 原先缺省开全部）
    """字组统一流程（新 variant-tie，2026-10-18 sheldon 定；2026-10-23 起缺省＝注册表里全部声明了 flow 的字组，书 yaml 写 `[]` 才关）：点名注册表里声明了 `flow` 的字组 id
    （七个异体组 `mn dian can chen li shen zhi`，六个形近组 `jys ry rr ts wm wxs`）。紧接主循环、在其余后处理遍之前。
    2026-10-18 起它是字组的唯一一条路：旧开关 `ji_yi_si_*`、`ry_group`、`rr_clf`、`m7_*`、`variant_tie*` 已并进来删掉。

    - **补放**：没放行、没撞硬护栏的格，库 top1 cov ≥ `group_flow_min_cov`，与 top1 分差 < `group_flow_delta` 的候选
      ＋整理本字（按书级 `codepoints` 归一后）全落在同一组 → 按组声明的解法（字频 `freq`、IDS、库形最近 `top1`、
      文意 `ctx`、量横、入人八字形分类器）给字放行（通道 `group_flow`），给不出就留人审（`group_flow_abstain`／`_conflict`）；
    - **复核**：组声明了 `review`（己已巳、入人八），已放行字在组里的格也过一遍，解法给了别的字（或解法互相冲突）就降为
      人审（`group_flow_disagree`）；己已巳另有 `review_fix`（文意给了别的字就改字）与 `review_abstain`（文意弃权就降审）。
    - 形近护栏（`never_match`／`conflict`／`near_form`）不挡字组：这些格正该由字组判。

    证据写 `evidence.group`（组、入口、每个解法的给字与理由、结论）。见 `groups/flow.py`、
    doc/design/M7-字组统一流程-variant-tie改造方案.md。关着不进参数 dump（`params_hash` 不变）。"""
    group_flow_exclude: list[str] = Field(default_factory=list)
    """书级减法（A22 11-16，史記 勢𫝑 不可分）：从 `group_flow`（缺省＝注册表全部 flow 组）里去掉这几组，免得书配置抄全名单、
    以后新增组跟不上。写法 `[shi]`；组 id 照 `registry.RENAMED` 换新名，不认识的组报错。空＝不减（不进参数 dump）；
    减后的 `group_flow` 照常进 dump，产物随之过期。"""
    group_flow_freq: str = ""               # 字频表（`python -m open_guji_cv.groups.freq <工作区>` 冻结），空＝字频解法弃权
    # ── `group_flow_freq_major` = 10（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    主形人裁数下限；其余成员须为 0（2026-10-20 sheldon 定 20→10）
    # ── `group_flow_freq_min_vols` = 2（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    主形人裁须来自至少这么多册（表里有册数才查；0＝不查）
    group_flow_tables: dict[str, str] = Field(default_factory=dict)   # 组 id → 文意 L3 大模型答案表（ctx_ver 3；目录沿用旧名 l2/）
    group_flow_models: dict[str, str] = Field(default_factory=dict)   # 组 id → 文意 L2 模型小头（`ctx_model/1`，缺省找 config/groups/l2model/<组>.json）
    group_flow_book_knn: dict[str, str] = Field(default_factory=dict)   # 组 id → 书级刻形近邻库（`groups.book_knn`，缺省找 config/groups/book_knn/<组>.json；没有＝不跑，行为不变）
    group_flow_rr_shape: str = ""            # 入人八 书级刻形判法模型（`groups.rr_shape`，缺省找 config/groups/rr_shape.json；没有＝不跑，行为不变）。
    group_flow_near_from_3b: list[str] = Field(default_factory=lambda: list(NEAR_FROM_3B_DEFAULT))  # 这些看图方法（rr_shape、wu_shape、hou_shape、part_shape、pair_shape、book_knn、near_knn、stroke_veto）的判法结果先读 3b `glyph_near` 的原样结论，3b 没有的格（没触发、备选切法列、读不到字块）本地现算；模型须与书级参数同一份，不同则警告、该方法退回本地现算。**缺省 8 个全开**（CV4 11-28 转缺省开，依据 decide-bench 殿本 small／large 8 方法强配回放 0 翻转）；没配 3b／没配这个方法的 4d 模型的书照旧本地现算、产物不变；写 `[]` 关、写子集只开这几个。等于缺省时不进参数 dump（书没写它的参数哈希不变）。
    group_flow_solver_from_3b: list[str] = Field(default_factory=lambda: list(SOLVER_FROM_3B_DEFAULT))  # 字组流程里只看图的解法（`flow.IMG_SOLVERS`：ids、rr_img、ry_shape、zy_strokes、bars、yr_bars、ss_bars，含 hog／Crop 那几个）先读 3b `flow_solver` 的原样结论（evidence＝trail 一行），3b 没有的格（没触发、备选切法列、取不到字块）本地现算并计数；组的模板库／判法指纹须与 3b 同一份（`flow_solver.solver_fingerprint`），不同则警告、该解法本页退回本地现算。缺省全开（CV4 11-28；3b 没配 flow_solver 的书照旧全部本地现算，产物不变）；写 `[]` 关、写子集只开这几个。等于缺省时不进参数 dump。
    group_flow_vis3_agree: bool = False  # 3e 一致才采纳（CV4 11-29，P4）：字组流程里本来没定出字（或要降审）的格，若同页 glyph_analyzer 的 3e 看图答案（FinalRec.vis，只看图）＝3a 候选首位且是组员，就当一路看图证人采纳；不一致一律不理（3e 不单独翻 3a 首位、不改字）。采纳仍要别的证人（整理本字／文意／字形 ids）同字，除非 group_flow_vis3_agree_support 关。缺省关、关时不进参数 dump、不读 glyph_analyzer 产物；推荐层级：书级，评估后由 Sheldon 定默认。
    """【不缺省开·适用范围（12-21 开关扫描，CV4）】放行类，3e 一致采纳；n 不足，Sheldon 定默认前不开"""
    group_flow_vis3_agree_support: bool = True  # 一致采纳时是否仍要别的证人（同现役 vis_llm 的规矩）；False＝3a 首位＋3e 同字即放（更激进，只供 A/B 看增量）
    group_flow_vis3_agree_conf: str = "high"  # 一致采纳要 3e 答案置信度不低于它（high｜mid｜low）：离线 104 格一致格 high 51/51 对、mid 18/19 对（错的一格是殿本 删/刪，人裁 刪）
    vis3_shadow: bool = False  # 影子：读同页 glyph_analyzer 的 FinalRec.vis（3e glyph_vis，vis3）与现行 vis_llm 看图结论逐格对比，只写 evidence.vis3_shadow、不改放行；缺省关、关时不进参数 dump、不读产物（CV4 11-28，P1）。推荐层级：书级，仅评估时按书开（不是放行开关，不进各书册配置主分支，走实验分支或任务单 override）。
    """【不缺省开·适用范围（12-21 开关扫描，CV4）】试验影子：读 3e glyph_vis 产物，只写 evidence.vis3_shadow；产物不是各书都有，「仅评估时按书开」"""
    handling_read: bool = True   # 收尾按 4d `group_decision` 产物里的 handling 快照选证据（CV4 B1 后半，2026-11-28）：快照里各组的 `action`（evidence＝看图判法的结论只出证据、不放行不改字不降审，图像路 `IMG_SOLVERS`／`near_p` 在字组流程里不跑）、`context`（false＝字组流程不问文意、折叠组不用裁定缓存与文意）、`aspect`（false＝折叠组不用字框宽高）、`methods`（看图遍只在组 `methods` 里有它的组里生效）。快照里没有的组（书没配 `group_flow`／`fold_groups`、登记表没有）不受影响；`near_knn` 挂伪组 `_guard`、不按组，不受影响。**快照只在 4d `group_decision` 产物里（4d 缺省开、必需上游），收尾不现算**。缺省关、关时不进参数 dump，逐字节同；开时放行结果与关逐格相同才算合格（登记表初值＝现役行为，有翻转＝初值或书配置要改，先报）。
    wenyi_read: bool = False   # 收尾读文意缓存 `<feedback>/wenyi/` 放行（路径①，CV3 写缓存、CV4 读，2026-11-30，见 doc/4-定字/文意缓存读口.md）。待审格（非人裁、无硬护栏、非夹注半格、非遮挡、有字格永久编号 u）按「册＋u＋前后文哈希＋模型＋提示 sha」五样全对查缓存（上下文由 `wenyi.context` 从**本页当前产物**取、取不到或长度不同＝键对不上＝没缓存，不回退 `lookup_cell`），**只认 `state=settled`**（两次独立判断一致且都高置信）、采样字全同、字与格现字／整理本字同属一个文意组（`wenyi_groups`）、是汉字、越过整理本须过 `ruling_override_groups` → 放行成该字（通道沿用 `vis_ruling`，`evidence.wenyi` 留摘要，不另造通道）。`llm_lowconf`／`pending`／`misread` 一律不动、留人审（路径②，GM4 写 level=ai confirm 事件）；`variant`／`blank` 只记 `evidence.wenyi_seen`、不改放行。同格已放行的不碰；人裁永远优先。缺省关、关时不进参数 dump，逐字节同；开时 `wenyi_cache_pin`（缓存全部记录哈希）进参数 dump，导新缓存＝本步过期
    """【不缺省开·适用范围（12-21 开关扫描，CV4）】放行类，读文意缓存放行；缓存按书导入、wenyi_cache_pin 进指纹，导缓存即过期；需 ≥30 格零错证据（12-15 回放见 dataset wenyi-replay-1215），不能无缓存的书一起开"""
    wenyi_groups: list[str] = Field(default_factory=lambda: ["ry", "wm"])   # 读缓存放行的文意组 id，见 `config/near_groups/wenyi.json`。缺省不含 jys（己已巳多数票低置信，只走路径②）
    wenyi_models: list[str] = Field(default_factory=list)       # 认的缓存记录模型名，键里有 model 须精确，空则不放行任何格。
    wenyi_prompt_shas: list[str] = Field(default_factory=list)  # 认的缓存记录提示 sha，同模型名，空则不放行任何格。
    wenyi_cache_pin: str = ""      # 开读口时自动填缓存哈希，缓存变了本步就过期，不用手填。
    group_flow_wu_shape: str = ""            # 嗚鳴 书级刻形判法模型（`groups.wu_shape`，缺省找 config/groups/wu_shape.json；没有＝不跑，行为不变；全唐文 11-14）。
    group_flow_hou_shape: str = ""           # 候𠋫 书级刻形判法（`groups.hou_shape`，几何量判 亻 右边第二竖长短；缺省找 config/groups/hou_shape.json；没有＝不跑，行为不变；全唐文 11-20）。
    group_flow_part_shape: str = ""          # 书级部件刻形判法模型（`groups.part_shape`，剌刺／疎踈 等差在一块部件的字对，一份文件挂多对；缺省空＝不跑，不自动找文件；全唐文 11-15）。
    group_flow_near_knn: str = ""            # 形近护栏格书级刻形近邻库（`groups.near_knn`，缺省找 config/groups/near_knn.json；没有＝不跑，行为不变）。
                                              # 只补放待审格，候选限 本格字／整理本／库首位，全书刻例近邻也须同意（全唐文形近字线 2026-11-04）
    group_flow_pair_shape: str = ""          # 书级「两字」刻形二选一模型（`groups.pair_shape`，史记之矣；2026-11-03）。空＝不跑，行为不变。
                                              # 只补放：待审格库首位或整理本是这两字之一，模型给的字＝整理本字或库首位才放（不引入第三个字），
                                              # 人裁格、硬护栏格不碰；图上证据（HOG＋逻辑回归，按册留出 对1899 错0（4 个错放格剔除后）），整理本只作第二证据。
                                             # 有模型的书：刻形说了算，可越过整理本补放、改字（全唐文 sheldon 2026-11-02 定）
    group_flow_pair_shapes: dict[str, str] = Field(default_factory=dict)   # 两字 → 书级刻形二选一模型，可挂多对（`pair_shape/2` 墨量图＋组外判别；
                                              # 全唐文 大太／王玉／還遺 2026-11-07）。补放规则同 group_flow_pair_shape；空＝不跑、不进参数 dump，行为不变
    group_flow_pair_shape_veto: bool = True  # 已放行格（非人裁）刻形强烈反对放行字（模型 veto_thr，分值＋组外判别都过）→ 降回待审，doubt pair_shape_veto。
                                              # 只看 group_flow_pair_shapes 里带 veto_thr 的模型；缺省关、关时不进参数 dump
    group_flow_pair_shape_nm_5b: bool = False  # 匹配器护栏 never_match 的待审格，5-b 首位落在这一对里时也交两字刻形判（原先一律不碰）。
    """【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：不一致格的 5-b 首位落在这一对里也交两字刻形判（原先一律不碰）；要 pair_shapes 模型，只全唐文有；未验证零错时不进缺省"""
                                              # 全唐文 001–003 目录页 王 50 格（无整理本对位）：离线判 50 对 0 错；5-b 首位是土的那格挡掉（形近字线 11-10）。
                                              # 缺省关、关时不进参数 dump、行为不变
    group_flow_llm_model: str = "claude-opus-5-5"   # 文意 L3 在线（`groups/ctx_llm`）用的模型；空＝不问。密钥只从环境变量 GUJI_ANTHROPIC_API_KEY 读，没有就弃权
    group_flow_llm_groups: tuple[str, ...] = ("ry", "rm", "mz", "jys", "zy", "yz", "xz", "rr", "guan", "men", "wj", "chuo", "yh", "kgc", "tsh",
                                               "yr", "ly", "dt", "mb", "fc", "ts", "zh", "yt", "em", "wm", "sb", "feng", "liang", "wxs", "hou", "js")   # 哪些组问 L3 在线（要有 config/groups/<组>/prompt.md）
    # ── `group_flow_llm_effort` = 'low'（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `group_flow_llm_panel` = ('claude-opus-5-5:high', 'claude-fable-5-1:high')（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    group_flow_llm_panel_groups: tuple[str, ...] = ("ry", "rm", "mz", "jys", "yr", "ly", "dt", "mb", "fc", "ts", "zh", "yt", "em", "wm", "sb", "feng", "liang", "wxs", "hou", "js")   # 用二审小组的组（别的组的 strong 语义没验过，先不开）
    """L3 二审小组（A24 2026-11-01）：首问不是「组内字、high」、或首问的字与整理本不同时，再让这几个模型（`"模型:effort"`）各自高 effort 独立读：
    全部同字（置信 ≥ mid）→ 给字且记 strong；全部说「其他」→ 共字组接手；其余照首问。空＝不开。见 `groups/ctx_llm.panel_verdict`。"""
    group_flow_vis: bool = True             # 字块图像＋文意 L4（`groups/vis_llm`，FlowSpec.vis 的组才问；用 group_flow_llm_model；没密钥＝不问）
    group_flow_llm_skip_half: bool = True
    """夹注 a/b 半格不走 L3（`Llm` 答案表、`CtxOnline` 在线、二审小组；A24 第 5 轮，SJ 史記 L3 放行核对 14 格错 1 格是 men 组 06:12:5:12a）。
    半格窄、字块切分不稳，文意读出的字常错；A31 11-04 定殿本半格归 S 档不由终审判。缺省关（不进 dump，`params_hash` 不变）。
    只管 L3 与终审裁定放行（`vis_ruling` 通道）；规则层（`CtxRule`）、L2 模型、字形解法不受影响。"""
    vis_ruling_half: bool = False
    """`group_flow_llm_skip_half` 开着时，仍让**有看图裁定事件**（`vis_ruling` 通道，两路对话盲读 high、与整理本对位字同格）的夹注半格按裁定放行；
    没有裁定的半格照旧受保护（本就不放行）。书级，缺省关、关时不进参数 dump、行为不变（SJ 史記 11-12：必 04:26:1:13b、解 03:46:1:4a、遲 等半格裁定放不出，半格是形近待审大头）。
    放行条件（A22 评估 11-12）：裁定记的 cell＝当前格号、裁定字＝整理本字（不走白名单）、本格无 clipped／frame_residue／jiazhu_*／split_* 疑点；放行格 evidence.half=True。
    起因的错放（men 组 06:12:5:12a）是旧在线 L3，不是现在的对话双路裁定；放行前须金标验证 0 错。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：夹注半格按看图裁定放行（要 group_flow_llm_skip_half）；放行条件含裁定库，按书核"""
    vis_ruling_ctx_subclasses: str = ""
    vis_o1_release_batches: str = ""
    """看图判裁定 `vis-o1` 缺省不直接放行（用户 2026-12-24「AI 只看图认字，算不算放行的依据：不算」，CV0 12-25 定），只在待审格记
    `evidence.vis_candidate`。这里列用户点过头的批次名（逗号分隔，不含 `~u` 后缀）照放；人判（level=human）的裁定不受限。
    `*`＝全放（只用于复现旧包与测试）。缺省空（不进参数 dump）。"""
    """文意终审裁定（`ctx-m1`，group=O）在 Z（字组）、N（形近护栏）之外再收哪些子类，逗号分隔（书级，缺省空、空时不进参数 dump、行为不变）。
    粗校第 4 层「AI 处理文意」：没有字组问的待审格（参校本缺字、复审、库缺例等）由两路独立对话盲判，同字且都 high、字在候选内才写
    `admit_ok`，子类按写入方定（全唐文形近字线 11-18 用 `A`）。其余放行条件与 Z/N 相同：整理本对位字须与裁定记的一致、越过整理本要在白名单。
    开之前须用人裁金标量这一类两路判读 0 错（Sheldon 11-18：形近字文意可以用 AI 判断，属第 4 层固定步骤）。"""
    ruling_anchor_loose: bool = False
    """格锚点后备键的宽松档（GM4 合并方案，GM3／CV0 确认 11-24；书级，缺省关、关时不进参数 dump、行为不变；开的册 seed_admit 起往下过期）。
    关：锚点照 #1832——版本＝本问版本或其等价版本，窗口与裁定记的编辑距离 ≤3。
    开（`RulingStore._anchor_loose`）：同格同 cells_sha 同 ref 下，本组 `validate` 认的任意版本（减 `ver_equiv.yaml` 的 `void`，O 组仍按目标版本）、
    多条取最新、字不一致记 `ruling_conflict` 不放行；只收 high（fold 遍也是）；窗口改为前后 2 字至少一侧相同。
    窗口键、版本等价表照旧先查；在线问前查缓存（`RulingCache`）仍按精确键。开之前须 20 册强制锚点回放人裁真错 0。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】裁定锚点后备键宽松档（GM4 合并方案）：改的是人裁怎么找到格，不是单纯修复；殿本 218 册，按书核对"""
    codepoint_no_exempt: tuple = ()
    """书级，缺省空、关时不进参数 dump、行为不变（史記 sui/guanm/yinv/can 统一归一，Sheldon 11-26）。列出的拆判字组 id：册 `codepoints:` 归一时
    不再留「人裁／该组判出的刻形照录」的例外，各出口（match_ref／match_replace／human／字组）放行字都落到册指定码位。"""
    human_by_u: bool = True
    """人裁绑定认字格永久编号 u（CV4 2026-11-29；2026-12-02 起缺省开，CV0 定：殿本 210 格人裁因「图指纹对不上」被丢、按 u 绑回 203＋3 格看图抽查 79 格绑错 0；
    书级可写 false 保旧——写 false 的册参数指纹与改缺省前逐位相同，没写的册 seed_admit 起往下过期）。开：事件只带 `anchor.u`、没有框也没有补锚档的人裁
    （冷启动字卡、`~u` 抄件）按本册字格身份账（`<feedback>/uid/<册>.jsonl`）在本页当前 cells_sha 下反查现格，同号 valid、格号变了 rebound；
    账里没有该 u 照旧。开的册 seed_admit 起往下过期，L1；账不进指纹，变了要 force 重放。朱楓林集 1 册 226 条此类人裁原全 `unanchored`。
    **只认人裁**（CV4 2026-12-02，脉经 2:26:12:18 例；口径 CV0 定，`feedback.events.is_user_ruling`）：actor=user 且 level 为 human 或缺失、
    不在批次覆盖表、by 不是 anon:（白名单除外）才按 u 绑；AI 钉（level=ai）、actor=model（不论 level）等照关时的老路径。
    开时同格（绑后现格）更晚一条人裁是 `skip` → 之前的钉作废、该格回待审（doubt `human_skip`），见 `lookup.human_chars`。"""
    stale_follow_rename: bool = False
    """撤下标记认册旧名（CV3 2026-12-01，CV0 定 opt-in；书级，缺省关、关时不进参数 dump、行为不变）。册改过名（册 yaml `aliases`，殿本 vol01→01）后，
    字形库实例号与作废表 `stale_verdicts.tsv` 的格号还是旧名，按新册名筛对不上，旧名写的撤下标记与「撤库要求重审」都不生效。开：比键前按换名表换成新名
    （`feedback/lookup.stale_human_rules`／`evict_review_cells`）。开之前先逐格核这本书旧标记会作废哪些现行人裁（11-18 前的旧写法会连对的人裁一起作废，
    manager #676）；开的册 seed_admit 起往下过期。殿本影响面见 ai-team `domain/CV/CV3/作废标记换名-2026-12-01/`。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】按 CV0 定 opt-in：册改过名（aliases）才需要，开前须逐格核旧名裁定"""
    human_u_prefer: bool = True
    """人裁绑定 u 优先（CV4 2026-11-30，脉经 1:11:12:4 例；2026-12-02 起与 `human_by_u` 一并缺省开，写 false 的册指纹不变；需同时开 `human_by_u`，否则无效）。
    开：带 `anchor.u` 且账里查得到现格的人裁，**有框也按 u 绑**，框只作旁证（bindings 行记 `box_bound`／`box_iou`、框与 u 不一致记 `warn=rebound_u_mismatch`）；
    账里查不到 u 回退按框。关：照旧（有框按框绑）。脉经 1 册 11:12:4 的「第」u=971，按框 IoU 0.988 绑到 11:12:2（u=969「虚」），整册重算把虚写成第。
    改缺省后没写这两项的册 seed_admit 起往下过期，L1。"""
    vis_ruling_stable_ctx: bool = False
    """看图判裁定（`vis_ruling` 通道）窗口键的新口径（CV0 2026-12-01；书级，缺省关、关时不进参数 dump、行为与产物不变；开的册 seed_admit 起往下过期）。
    旧口径的窗口取邻格**放行中途**的字（已放行用现字、否则整理本字），邻格被别的遍放行或改字，键就漂、缓存读不中
    （同文意缓存 史記 37:83:1:14 的毛病）。开：窗口改取上游稳定字（`wenyi.CTX_SRC`＝`ref_or_3a`：整理本对位字，没有用 3a 首位，
    都没有记 □；`wenyi.stable_maps`），过渡期**先查新口径、查不中再查旧口径**，一格只取先命中的那条、不合并；
    命中记 `evidence.vis_ruling.ctx_hit`＝new|old，每个待审格另记 `evidence.vis_ctx_stable`＝{left,right,src} 供写方按新口径写键。
    只管窗口精确键（含版本等价）；格锚点、按 u、src-1 降审、ref_lead_fail 仍用旧窗口。给判法看的上下文（`_clf_ctx`）不动。
    去掉旧口径的条件：各书 `ruling_by_u` 都开了，或 decide-guards 报的 old 占比连续两个版本为 0。见 `doc/4-定字/看图判裁定窗口键.md`。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】裁定窗口键改口径：开了旧缓存/裁定的键全读不中（放行掉），要整库重键后才能开"""
    vis_ruling_skip_human: bool = False
    """评测口径：裁定库（`<feedback>/rulings/`）里**人判**的裁定一律不读（CV4 2026-12-01，CV0 定；缺省关、关时不进参数 dump、行为与产物逐字节不变；
    只由 manager 评测口径层（decide-bench 各 `bench.yaml` 的 `eval:`）强制开，生产不开）。人判＝事件 `actor="user"` 或 `payload.level="human"`
    （`RulingStore.put(human_by=…)` 写的快审页点选、人看图核）。读口全经 `RulingStore._load`，所以窗口键、版本等价、格锚点、按 u（`ruling_by_u`、
    `vis_ruling_stable_ctx` 的新口径）、字组文意缓存（`RulingCache`）一并跳过。开了它，`use_human_verdicts=false` 才真去掉「评测包吃人裁」。
    来源不明的也跳（CV0 12-01 定）：12-01 之前的老裁定没写 level，认不出是人判还是模型判，评测口径下 level 缺失或 unknown 一律当人判，
    只读明确 level=ai／machine 的（`RulingStore.put` 模型判的现在明写 level=ai；`rulings.skip_in_eval`）。等 GM2 回填 level 后老裁定里的 AI 判才重新可读。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】评测口径：不读人判裁定；生产开了会丢掉全部人裁"""
    vis_ruling_mark_human: bool = False
    """【不缺省开·适用范围（12-21 开关扫描，CV4）】评测口径：给读到人判裁定的格打 human_leak 标记，只 bench 用"""
    ruling_carve_pairs: str = ""
    """放行闸的刻形字对表名（书级；`config/carve_pairs/<名>.tsv`，目前只有 `全唐文`；缺省空＝不用）：AI 字与机器首选或整理本字构成按刻形记的字对
    （剌刺、疎踈…）时不放、留人看图（A 档纯文意组不受它拦）。缺省值不进参数 dump。"""
    ruling_release_gate: bool = True
    """AI 裁定放行闸（缺省开；2026-12-03，用户定「放行要有第二个独立证据」，GM3 口径）：`vis_ruling` 通道命中的裁定字按 `groups/release_gate` 判档——
    等于机器首选或整理本字（B）、纯文意组（A）放；形近组内但与二者都不同（G）须有看图路／检索出处；组外（C）、非 high、两路不一致一律不放，
    记 `evidence.release_gate_hold`。关＝回到闸前口径（只用于复现旧包，不要在生产册上关）。缺省值不进参数 dump。"""
    """审计口径（CV4 2026-12-01）：看图判通道命中的裁定若是人判的（payload.level=human），`evidence.vis_ruling.level` 记 `human`，
    供评测的 `human_leak` 统计（人判记 human、来源不明记 unknown，ai 不写）；缺省关、关时不进参数 dump、产物逐字节不变。与 `vis_ruling_skip_human` 配合：skip 开时根本读不到人判，无需 mark；
    要量「不加 skip 时泄漏了多少」就只开 mark。"""
    ctx_release_gate: bool = True
    """文意放行通道过放行闸（缺省开；2026-12-04，用户「放行要有第二个独立证据」延伸，总管令）：折叠组 `fold_ctx_vias`（`fold.via=ctx`）和字组流程里只靠
    文意大模型（`ctx_l3`／`ctx_llm`／二审小组）给字的补放，按 `groups/release_gate.ctx_release_gate` 判档——B（等于机器首选或整理本字）、A（纯文意组）放；
    strong 的 G（形近组内、与二者都不同）须有看图路；非 strong（mid、单遍）只限 A／B 档；C（组外）不放。被拦的留待审并记 `evidence.release_gate_hold`
    （折叠组）或待审原因 `group_flow_release_gate`（字组流程）。刻形字对表沿用 `ruling_carve_pairs`。关＝回到闸前口径（只用于复现旧包）。缺省值不进参数 dump。"""
    ref_diff_blind_hold: bool = True
    """「机器字≠参校字」不盲二选一放行（缺省开；2026-12-10，Sheldon 令，依据 QTW 全唐文 147 格金标回测：人裁＝机器 48%／参校 39%／都不是 14%，
    没有 ≥30 格 0 错的子类，两路看图一致放行的错率下限 14%）：AI 放行闸（`ruling_release_gate`、`ctx_release_gate` 的 B 档）遇到
    机器首选与整理本字不同义、也不同属一个形近字组／纯文意组、AI 字只是二者之一时不放，留人审（`evidence.release_gate_hold`；原因 ref_ocr_diff）。
    同组（形近字组、日曰己已巳千干）照形近字组办法、同义异体不受影响。关＝回到闸前口径（只用于复现旧包，不要在生产册上关）。缺省值不进参数 dump。"""
    ref_quality_tier: Literal["very_high", "high", "mid"] = "very_high"
    """参校本质量档（书级，缺省 very_high、缺省值不进参数 dump；GM4 规则文档 21.6，2026-12-10）：该书参校本在 ref_ocr_diff 金标上「人裁字＝参校字」占比 p_ref，
    ≥30 格才定档——very_high ≥0.90、high 0.70–0.90、mid <0.70；不足 30 格按 very_high。**由各书线按金标写入，cv 不查库。**
    只影响 `ref_diff_blind_hold`：high／mid 档放宽「AI 字＝机器首选时要不要参校字作证」（照放），取参校字仍不放；very_high 全拦。不开新放行口子；
    放宽前须本书人裁金标回放 ≥30 格 0 错（规则文档 19.1／21.4）。"""
    ref_diff_hold_channels: tuple[str, ...] = ()
    """机器≠整理本且非同组的格，这些**放行通道**一律降回待审（书级，缺省空＝不降、关时不进参数 dump；2026-12-10）。非 AI 的通道（`witness3`、`coord_fallback`、`p_ref`、
    `rare_ref`、`follow_ref`、`ref_ctx`、`match_replace`……）是否也算盲选，要用本书「机器≠参考」人裁金标回放：≥30 格 0 错才可放；
    回放不过的通道写进这里（QTW 全唐文先写）。降下去的格记 doubt `ref_diff_hold`、`replace_align`，落 ref_ocr_diff；
    `evidence.ref_diff_hold={channel, machine, ref}`。人裁、字组通道（`group_flow`、`fold`）不受影响。"""
    ruling_by_u: bool = True
    """裁定按字格永久编号 u 查（CV0 T3 2026-11-24，执行方案 https://claude.ai/artifact/NksDge9ZxaEyebAgnS8s8Q）。
    **2026-12-05 改缺省开**（CV0 开关审计：殿本、全唐文、史記、脉经、北行书层早已开着，汉书、文淵閣诸史、朱楓林集漏开；Sheldon 12-05「不怕改指纹」）。
    书层写 `false` 关回旧行为；关时不进参数 dump，所以写 false 的册指纹与改缺省前没写的册相同；原先没写的册 seed_admit／char_decide 起过期（L1），
    原先写 true 的册指纹不变。开：`_vis_ruling_pass` 与 fold 遍在窗口键、版本等价、格锚点都没中之后再查一档——
    本格的 u 从本册字格身份账（`<feedback>/uid/<册>.jsonl`，`feedback.rulings.UidLedger`）按本页当前 cells_sha 取，
    同组同册同 u 的裁定按格锚点宽松档口径取（`RulingStore.get_by_u`：validate 认的版本减 void、多条取最新、字不一致记 `ruling_conflict` 不放行、
    只收 high、前后 2 字至少一侧相同），且裁定字在库候选或＝整理本对位字；看图判通道其余护栏（ref 一致、子类白名单、越过整理本白名单）照旧。
    账里查不到本页这次切分就当没有 u（不回退格号）。账与裁定数据不进指纹，变了要 force 重放。开之前须试点册回放放行集合不变小、人裁真错 0。"""
    group_flow_ruling_first: list[str] = Field(default_factory=list)
    """这几组的文意解法先查裁定库（对话裁定，`feedback.rulings`），命中就照裁定给字，不再看 L1 规则、L2 表／小头（书级，缺省空、不进参数 dump、行为不变）。
    没命中照旧走 L1 → L2 → L3。复核时（`review_fix` 的组，如己已巳）已放行格的上下文有裁定、字不同 → 改成裁定字。
    全唐文 11-13 Sheldon 定：己已巳 刻形分不开、按文意＋AI 判；L2 小头放错的格（001–030 按文意核 23 格），对话裁定排在小头后面改不动。"""
    # ── `group_flow_delta` = 0.03（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `group_flow_min_cov` = 0.85（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `group_flow_top1_cov` = 0.97（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    group_flow_tolerate_extra: dict[str, str] = Field(default_factory=dict)
    """书级追加的字组陪衬字（组 id → 字串，叠在注册表 `FlowSpec.tolerate` 上；2026-11-01 史記文淵閣本）：写本里
    曰 与借来的殿本库形 田／四／囬／臼 紧咬（分差内），格进不了日曰组、文意小头无从判，01–10 册约 900 格因此送审。
    只放宽进入，给字仍全凭解法；组声明了 `tolerate_ref_agree`（日曰有）时，陪衬带进的格还须与整理本同字。空＝不追加（不进参数 dump）。"""
    group_flow_lift_ref_veto: list[str] = Field(default_factory=list)
    """书级：这几组补放（lift）时，整理本对位字（现役对位缺格时用坐标对位字）是组里另一个字、与组给的字不同 → 不放，留人审
    （`group_flow_ref_dissent`；只降不放）。起因（2026-11-03 史記文淵閣本）：山由出 sy 整字 HOG 的模板来自殿本，史記写本山常被判成出
    （标签山的格里判出 143、判山 27），第 6 轮 06:93:4:1a、alt_cut 02:20:6:2b 山被放成出。空＝不启用（不进参数 dump）。"""
    group_flow_near_p: dict[str, float | dict[str, float]] = Field(default_factory=dict)
    """书级（Sheldon 2026-11-26）：形近含义不同的字组读第三步收尾（`glyph_analyzer`）给的组内各字校准概率 p，`{"guan": 0.98}`＝组内最高 p ≥ 0.98
    才由字形放行（也可按字给：`{"guan": {"宫": 0.955, "官": 0.999}}`，没列的字不放；官宫的校准表只标定宫、官 p＝1−p宫，官样本多、门槛要高），不够高的照旧交文意（`groups.methods.NearP`；组的方法数组里有 `near_p` 的才用，现在只有 官宫宮 guan）。方法与文意都有答案且不同 → 送审；
    复核时放行字与它的字不同 → 降审（只降不改字）。门槛按人核格定，不用现行文本当真值。空＝不启用（缺省，不进参数 dump、不读 `glyph_analyzer`）。"""
    group_flow_hou_shape_late: bool = True
    """书级（全唐文 11-21）：5c vis_ruling 放行之后对 候／𠋫 格再跑一遍 `_hou_shape_pass`，只判还没有 `evidence.hou_shape` 的格。
    hou_shape 那一遍排在字组流程里、5c 之前，5c 补放的 候 格没被刻形判过，到最后码位归一（候→𠋫）一律落成 𠋫
    （ve1 053:23:9:6、053:34:2:9、044:66:8:7）。要 `group_flow_hou_shape` 有模型才生效。缺省关（不进参数 dump）。"""
    group_flow_lift_shape_ref: list[str] = Field(default_factory=list)
    """书级：这几组补放时，`lift_needs`（如日曰要文意给字）没满足、但字形路给的字＝整理本字（现役对位缺格时用坐标对位字），
    且没有任何解法给出别的字（文意只是弃权）→ 照样补放（2026-11-01 史記文淵閣本：写本 曰 在小注里文意 L2 常 low_p 弃权，
    字形宽高比路判 曰、坐标对位也是 曰，01–10 约 100 格因此送审）。空＝不放宽（不进参数 dump）。"""
    group_flow_ref_free: list[str] = Field(default_factory=list)
    """书级「完全不看整理本」的字组（sheldon 2026-11-06：日曰同己已巳，殿本数据：整理本约 7% 错、文意约 90% 读得定）：这几组按 `ref_free` 走——
    入口不看整理本、判法拿不到它、补放与复核都不拿它当证人／兜底（`ref_enter`、`lift_ref_agree`、`tolerate_ref_agree`、`review_ref_agree`、
    `lift_shape_ref`、`abstain_ref_ok`、`lift_ref_guard` 全部失效）。写法 `[ry]`。空＝照注册表（缺省，不进 dump）。"""
    group_flow_dissent_keep: list[str] = Field(default_factory=list)
    """书级（A24 Z02 深挖 2026-11-06，缺省空＝关、不进参数 dump）：这几组复核已放行格时，**已放行字＝整理本字**（现役对位）、至少一路解法给了放行字、
    给别字的解法**全是弱图像票**（`ids` 等记了 margin 的 < `group_flow_dissent_margin`；`yr_bars`、`bars` 这类量笔画的算弱票）→ 不降审（`flow._dissent_keep`，
    留痕 `dissent_keep`）。文意或码位给了别字照旧降审。殿本目视 36 格（遺還、圓圖、面而、傳傅、諭論、甲申、間問、曾會、一二）放行字全对。
    写法 `[em, fc, ly, wj, yh, yt, js, zh, yr]`；入人八 rr 与 日曰 ry 文意不独立，别开（见 doc/字组/判法打架.md）。"""
    group_flow_review_img_need: list[str] = Field(default_factory=list)
    """书级（CV4 2026-11-29，缺省空＝关、不进参数 dump；Sheldon／CV0 定缺省关，翻转清单报回再定默认）：这几组复核别的通道放行的格时，**必须有看图证据同意放行字**
    （组的非文意解法，如 zy 的 `zy_strokes`，用整理本字当护栏照常跑）；图像给了别字降审 `group_flow_img_dissent`，图像全弃权／没有图像解法降审 `group_flow_img_missing`
    （不改字）。只管 `group_flow_review_img_channels` 里的通道（缺省整理本对位类 match_ref／follow_ref／match_replace）。文意同意不算数——
    脉经 1 zy|01:24:11:13 金标「千」、整理本作「干」，上下文「此为阴干阳」文意也通，match_ref 放成了干。写 `["*"]`＝所有形近（kind=near）且有图像解法的组。人裁位不碰。"""
    group_flow_review_img_abstain: bool = True
    """`group_flow_review_img_need` 非空时：图像解法全弃权（或这组没有图像解法、没有模板库）也降审 `group_flow_img_missing`（缺省，宁可送审）；False＝只拦图像明确给了别字的（`group_flow_img_dissent`）。"""
    group_flow_review_img_channels: list[str] = Field(default_factory=lambda: ["match_ref", "follow_ref", "match_replace"])
    """`group_flow_review_img_need` 管哪些放行通道（只在那个开关非空时生效）。"""
    group_flow_ctx_agree: list[str] = Field(default_factory=lambda: ['rr'])
    """书级（A24 Z02 11-07 sheldon 定；缺省 `[rr]`（2026-11-25 CV4 起缺省改成三本主力书都设的值，Sheldon 11-24 定；参数 dump 仍按旧缺省去键，设了旧值或没设而用新缺省的册指纹分别照旧／改变）；写 `[]`＝关、不进参数 dump）：`group_flow_dissent_keep`／`group_flow_ref_pair` 里再列入这里的组，
    放行字（复核）或整理本字（补放／联合判）还要**本组文意（ctx，不含共字组搭档）同意**才生效。入人八 rr：整理本 24 对 3 错、
    文意 10 对 10 错，「整理本＝文意」9 格 8 对 0 错。写法 `[rr]`。"""
    group_flow_dissent_l1: list[str] = Field(default_factory=list)
    """书级（A24 Z02 11-07，缺省空＝关、不进参数 dump；只对 `group_flow_dissent_keep` 里的组有效）：复核时已放行字＝整理本字，
    唯一反对的是文意 L1 规则（`ctx:ctx_l1`，二字组合规则，全册审计冲突率约 1–2%），而本组 ids 等非文意解法同意放行字 → 不降审，
    留痕 `dissent_keep`。殿本 B2／B2x 9 格（曾會、遺還、圓圖，规则收窄后仍命中的）放行字全对。写法 `[zh, yh, yt, js]`。"""
    # ── `group_flow_same_writing_keep` = ['xu', 'feng', 'yi_560', 'guan', 'guang', 'jiao', 'jue']（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    书级（A24 Z03 深挖 2026-11-07，缺省 `[xu, feng, yi_560, guan, guang, jiao, jue]`＝Z03 里实有这类格的组、缺省值不进参数 dump；写 `[]` 关）：这几组复核已放行格时，给了别字的解法给的**全是放行字的另一写法**（`registry.PROVISIONAL` 同组，
    #    外加宫宮）→ 不降审（`flow._same_writing`，留痕 `same_writing`）。殿本／史記 21 格（宮宫、賓賔、敘叙、敎教、絶絕）。
    # ── `group_flow_review_fix_agree` = ['yr']（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    书级（A24 Z03 深挖 2026-11-07，缺省 `[yr]`、缺省值不进参数 dump；写 `[]` 关）：这几组复核时 ≥2 路不同的图像解法（`yr_bars`＋`ids` 等）给了同一个别的组员字、
    #    没人（文意、码位）反对 → 改成那个字（`flow._agree_fix`，通道 `group_flow`）而不是降审。一二：殿本／史記 35 格，目视 24 格 yr_bars 数横画全对。
    #    例外（CV4 2026-11-25）：整理本（或坐标对位字）＝已放行字时不改、照常降审（`flow._ref_backs`）——两路图像吃同一张字块，字块裁偏时一起错（殿本 replay-1125 二→一 37 格）。
    # ── `group_flow_dissent_keep_form`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 书级（A24 Z03 11-08，缺省开、缺省值不进参数 dump）：`group_flow_dissent_keep` 的「至少一路解法给了放行字」也认 ids 弃权票（margin < `group_flow_dissent_margin`）的刻形＝放行字
    # （`flow._dissent_keep(form_support)`）。r7 殿本一二 27 格里 19 格是这样：ids 低 margin 弃权、刻形＝放行字＝整理本，只有 yr_bars 数横反对（目视多为单横，横上方是邻字残笔）。
    # ── `group_flow_dissent_margin` = 1.0（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `group_flow_dissent_keep` 里 `ids` 反对票算弱票的 margin 上限（缺省 1.0；仅 `group_flow_dissent_keep` 非空时进参数 dump）。
    group_flow_ref_pair: list[str] = Field(default_factory=list)
    """书级（A24 Z02 深挖 2026-11-06，缺省空＝关、不进参数 dump）：这几组补放／联合判卡在「字形与文意冲突」或「共字组搭档没裁定」时，若**整理本字（现役对位）＝
    本组解法给的字**、反对的全是图像路（margin < `group_flow_ref_pair_margin`；没有文意支持时须比支持的 ids 弱）→ 取这个字（`flow._ref_pair_pick`，留痕 `ref_pair`）。
    文意、码位、搭档文意给了别字不取。殿本 ★main 全册 309 格已被别的通道放行的，字全与它一致（0 异）；目视 Z02 待审 32 格全对。
    写法 `[men, chuo, zy, yr, wm, zh, ts, sy, rr, rm]`。"""
    # ── `group_flow_ref_pair_margin` = 1.5（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `group_flow_ref_pair` 里图像路反对票的 margin 上限（缺省 1.5；仅 `group_flow_ref_pair` 非空时进参数 dump）。
    group_flow_ref_pair_coord: bool = True
    """书级（A24 Z07 差一路确认 11-07，缺省关、关时不进参数 dump）：`group_flow_ref_pair` 里的组联合判卡在「共字组搭档没表态」、
    现役对位缺这一格时，**坐标对位字＝本组解法给的字、没有任何解法（含搭档）给别字** → 取它（`flow._ref_pair_coord_pick`，留痕 `ref_pair_coord`）。
    夹注半格、〓 不认。殿本＋全唐文 ★main Z07 里 41 格（zy 32、wm 5、men 2…）看图全对。"""
    group_flow_pair_same_skip: bool = True
    """书级（CV4 2026-12-02，缺省关、关时不进参数 dump）：声明了 `pair` 的组（己已巳）读序紧挨两格都进组时，原本一律前格己、后格巳（干支）；
    开后若这两格进组前的稳定字（3a 候选首位，缺则放行字）是同一个字（叠字「不能已已」「己己」），**不套干支**，两格照常走文意／复核（弃权降审）。
    全唐文 001–060 串扫：叠字 6 处被翻成己巳。"""
    group_flow_abstain_ref_ok: list[str] = Field(default_factory=list)
    """书级：这几组复核已放行格时，解法全弃权（`group_flow_abstain`）、没有任何解法给出别的字、已放行字＝整理本字
    （现役对位缺格时用坐标对位字）→ 不降审（2026-11-01 史記文淵閣本，用户定「按整理本走」：己已巳文意 L2 首选同字但 low_p、
    曾會㑹 L1 弃权，01–10 正文约 170 格因此送审）。
    同义异体组（`kind=variant`，如 別别）的补放一支：字组判出组内另一写法、与整理本字不一（`ref_dissent`）→ 取整理本形，
    证据 `ref_dissent_follow`（2026-11-02）；同组没有解法给字（弃权）、整理本字在组内（库首位可以不是它）时同样取整理本形，证据 `abstain_ref_follow`；
    不同义的形近组、整理本在组外、文意明说「其他」的弃权都不适用。空＝不放宽（不进参数 dump）。"""
    # ── `group_flow_joint`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 共字组联合补放（2026-10-22）：分差内候选哪一组都装不下、但装得下「组＋它在点名里的共字组」（日曰目三字紧咬：ry＋rm）时也进流程，
    # 先由该组定字，共字组须同意（字也是它的成员）或明说「其他」（L2 表 abstain:other 且 high），否则留人审（`group_flow_joint`）。
    # 见 `groups.flow.decide_joint`。False＝这类格不进流程（2026-10-22 前的行为）。
    # ── `group_flow_form_open`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 字组流程接「写法待定」格（A24 2026-11-06，Z06 深挖，sheldon 11-07 定缺省开；缺省值不进参数 dump）：准入时用字账里 ≥2 个写法的组、形定不了（`form_open`，
    # 原因码 Z06）的格，过去一律被字组流程当硬护栏挡在门外，哪怕这组本来就有按刻形拆判的解法（li 隸𨽾、sui 歲嵗、yi_560 彝彛彞 整字 HOG／三段 IDS）。
    # 开：`form_open` 不再算字组流程的硬护栏，由组的解法定形：给字且与整理本字互证才补放（放行后 doubts 清空）；弃权、与整理本不一的仍留 `form_open`（Z06）。
    # 殿本 ★main 99 册现算 Z06 共 5 格（彛 1、隸 2、歲／嵗 2），离线用组解法试判全部给字、4 格会放行、目视可判 3 格全对。
    # ── `group_flow_coord_outside_skip`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 字组补放入口（A24 2026-11-06，Z01 深挖）：现役对位缺这一格、坐标对位的整理本字既不是该组成员也不是陪衬字
    # （〓、空格位除外）→ 不进该组。组只会在组员里挑字，这类格进组只会弃权（`group_flow_abstain`，原因码 Z01），
    # 不进组后原因落回 L01／P02。殿本第5轮 Z01 527 格里 394 格现役对位缺位。只改原因、不放行；已放行格不受影响
    # （放行侧本有 `coord_dissent` 闸）。False＝旧行为。
    # ── `group_flow_lift_ref_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 字组补放（lift）与整理本互证（A24 2026-10-23，vol15 118:4:15 面→而：文意 L1 规则 em-而-l1 给 而，整理本对位 面，
    # 字形第二路倾向 面 但分差 0.33 不到 0.4 弃权，lift 仍放 而；图是 面）：整理本字是本组成员、与组给的字不同，且组里
    # 没有任何非文意解法（字频、字形、IDS…）给出同一个字 → 不补放，留人审（`group_flow_ref_dissent`）。
    # 共字组联合判（joint，日曰目）不受此限：sheldon 10-22 定日曰文意高置信可改整理本。
    # 现役对位没有这一格、只有坐标对位（`align_ref.coord`）时，坐标对位字不是本组成员且与补放字不同 → 同样不补放
    # （`group_flow_coord_dissent`；vol18 107:6:7 叔→叙、vol16 109:6:21 樊→彝。坐标对位字只用来拦，不参与组内判字）。
    #: 字组流程是否把「暂归一」登记的组内写法按同字补放；缺省开。
    group_flow_provisional: bool = True
    #: 书级关掉暂归一的字组 id 列表（缺省空＝全按 `registry.PROVISIONAL`；空时不进参数 dump、`params_hash` 不变，非空进）。列表里的组暂归一兜底不触发
    #: （入口、复核、补放都不兜底），拆不开的格照旧留人审。史記 sui 组（嵗歲歳）按刻形不归一，写 `[sui]`（Sheldon 2026-11-30）。
    group_flow_provisional_skip: list[str] = Field(default_factory=list)
    group_flow_provisional_to: dict[str, str] = Field(default_factory=dict)
    #: 暂归一兜底放宽（A24 V01 第 7 轮 11-08）：整理本字（现役对位）与库首位都是某组暂归一的写法、首位 cov ≥ `group_flow_pv_ref_cov`、
    #: 领先最好的组外候选 ≥ 这个数时，分差内有组外形近字也进组兜底（殿本 𨽻→𨽾 被 諫 據 綠 裁 紧咬拦下的 20 格）。None＝关。缺省值不进参数 dump。
    # ── `group_flow_pv_ref_gap` = 0.01（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `group_flow_pv_ref_cov` = 0.95（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    书级暂归一字形：组 id → 字（须是 `registry.PROVISIONAL` 该组 forms 里的字，否则不理），压过表里的 `to`（缺省关；空时不进 dump，
    #    `params_hash` 不变）。全唐文 彝组 yi_560：表里 `to`＝𢑱（殿本放行最多的形），本书刻的是 彝（Sheldon 11-05 同轮人裁 3 格），
    #    r11 复核时 ids 读出 彝（彑米糸廾）而上段 margin 不够改字，兜底就放成了 𢑱（8 格）。
    """同义字组暂归一兜底（sheldon 2026-10-27，见 `groups.flow._provisional`、`groups.registry.PROVISIONAL`）：字组方法拆不开写法、
    与整理本说法不一而留人审／降审的格，只要库形、整理本（或已放行字）都认是这个字，就放成这组最常见的字形，
    `evidence.group.decision` 记 `provisional`。False＝照旧留人审（2026-10-27 前的行为）。"""
    # ── `group_flow_l2_drift` = 2（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    文意 L2 答案表的键（建表时的前后各 20 字）与本次窗口对不上时，若目标字两侧各 3 字内逐字相同、只远处差至多这么多个字位，
    #    仍用表里的答案（证据 `ctx_drift`）；0＝逐字相同才用（2026-10-22 前的行为）。建表后重跑，邻格放行字会变（□→曰、徵→徴），
    #    vol04–10 己已巳／日曰约 40 格因此整条对不上而送审。
    group_flow_fingerprint: str = ""        # 自动填（开关开时）：字频表、规则文件、答案表内容哈希
    witness3_knn_veto: bool = True
    """witness3 本书刻例近邻否决（缺省关；关时不进 dump，`params_hash` 不变；全唐文形近字线 2026-11-04）：`lane_witness3`
    本要放行的格，用 `group_flow_near_knn` 那份本书刻例库在 {库首位, 整理本字} 里判，近邻 ≥ votes_min−1 票指向**库首位**、
    全库近邻多数也是库首位、离库不远 → **不放**，留待审并记 `doubts: witness3_knn_veto`、`evidence.lane_skip = {lane: witness3,
    why: knn_veto}`。异体对（已由 lib_variant 跳过）、模型 `skip_chars`、两字同在 `skip_groups` 某组里（王玉、大太…）不否决；
    没有模型、取不到字块时照旧放（fail-open）。全唐文 r9b：witness3 3,395 格，约 37 格退回，挡掉约 20 格错放（洽→治、有→月…）。"""
    witness3_near_pair_hold: bool = True
    """witness3 不放「库首位高把握 × 整理本字是其形近易混字」的格（CV4 2026-12-22，三国志人点 witness3 在易混对上 8 格错 2：
    16:177:4:3b 图上夫、放了失；08:36:6:4 图上戸、放了尸；库首位 cov 都 ≥0.996 且都是对的）：`lane_witness3` 要把库首位 `lib` 改成
    整理本字 `ref`，两字语义不同、无直接异体边、同在形近表（`confusable.partners()`／铁证追加表）或同属某个 `type=near` 字组
    （含 `p:` 两字对），且库首位覆盖度 ≥ `witness3_near_pair_cov` → **不放**，留待审并记 `doubts: witness3_near_pair`、
    `evidence.lane_skip = {lane: witness3, why: near_pair, lib, ref, cov}`。依据：这类格库认不出（护栏 never_match），整理本、
    坐标对位、证人三路常同源，不是独立证据；cov、上下文 margin 都分不开对错（人点 6 对 2 错，两组 cov／margin 重叠），只有看图能定。
    日／曰、王／玉 这类已在字组里的对同样不放，交文意／字组流程。库首位不高把握、异体对（`lib_variant`）、本书 near_knn 否决不受影响。
    缺省开（全书通用）；写 false 退回旧行为。缺省不进 dump／指纹。
    【适用范围】所有书。依据数：52 册 16,380 格 witness3 放行里约 2,785 格（17%）命中（≥0.97）。"""
    witness3_near_pair_cov: float = 0.97
    """`witness3_near_pair_hold` 的库首位覆盖度门槛（缺省 0.97；缺省不进 dump）。"""
    witness3_top_oppose_hold: bool = True
    """witness3 不放「库首选高把握、且库不支持整理本字」的格（CV4 2026-12-25，殿本错字四问／witness3 漏闸回放）：`lane_witness3` 要放整理本字
    `ref`，字形库首选 `top`（glyph_match 候选首位）≠`ref`、语义不同（异体对另有 lib_variant 先挡）、覆盖度 ≥ `witness3_top_oppose_cov`，
    且库判「同字」（verdict=same）、或 `ref` 不在候选、或首选比 `ref` 的分高 ≥ `witness3_top_oppose_gap` → **不放**，留待审并记
    `doubts: witness3_top_oppose`、`evidence.lane_skip = {lane: witness3, why: top_oppose, top, ref, cov, ref_cov, basis: same|ref_absent|gap}`。
    只走文意的字对（日曰、己已巳）不管。与 `witness3_near_pair_hold` 并用（各拦到不同的错格，两者不同时命中的格里盲看仍有 11–29% 真错）。
    缺省开（全书通用）；写 false 退回旧行为。缺省不进 dump／指纹。
    【适用范围】所有书。依据：殿本 20,918 格 witness3 放行里已知 384 错格拦 202（现行闸 82）；两路盲看抽 146 格：两路都判放行错 15%、任一路 39%
    （总体 7%）；并用后各书多退占放行格 0.1–2.2‰（殿本 2.0、汉书 0.9、后汉书 2.2、三国志 1.3、史記 1.4、全唐文 0.1）。"""
    witness3_top_oppose_cov: float = 0.97
    """`witness3_top_oppose_hold` 的首选覆盖度门槛（缺省 0.97；缺省不进 dump）。"""
    witness3_top_oppose_gap: float = 0.02
    """`witness3_top_oppose_hold` 的「首选比整理本字高多少」门槛（缺省 0.02；缺省不进 dump）。"""
    coord_fallback_top_oppose_hold: bool = True
    """`lane_coord` 的 `coord_fallback` 通道不放「字形库首选高把握、且库不支持要放的字」的格（CV4 2026-12-25，殿本 723 格核对）：与
    `witness3_top_oppose_hold` 同一判官（`_witness3_top_oppose`，门槛共用 `witness3_top_oppose_cov`／`_gap`）：首选 `top`≠要放的字、语义不同、
    非豁免对、cov ≥ 门槛，且库判「同字」／要放的字不在候选／首选比它高 ≥ gap → **不放**，留待审并记 `doubts: coord_fallback_top_oppose`、
    `evidence.lane_skip = {lane: coord_fallback, why: top_oppose, top, ref, cov, ref_cov, basis}`（`ref` 即要放的字）。
    依据：殿本 723 格逐格核对 coord_fallback 书文错 15 格拦 9、书文没错 1 格拦 0；83 格「首选 cov≥.995」用 #2935 `GUJI_IMG_SELF_REPORT=1`
    重放，0 格有被摘的本格同图刻例（首选不是自引）。缺省开，写 false 才进参数 dump。"""
    rare_ref_wenyi_hold: bool = True
    """规则 A `rare_ref` 不放「整理本字是文意组字、而库首位不是它」的格（CV4 2026-12-22，与 `witness3_near_pair_hold` 同口径）：
    文意组（日曰、千干、未末、戍戌、汨汩、冑胄；己已巳由 `_JYS` 另管）的字刻形分不出。`rare_ref` 放行字＝整理本字 `ref`，要求 5-b 首位也作 `ref`；
    库首位 `lib_top`≠`ref`（实测多为同形第三字：目→日／曰、戊→戍／戌、泗→汨／汩，也有同组另一字干→千）时，整理本与 5-b 同向、
    但都按刻形，对文意组不算独立证据 → **不放**，留待审走 3a 文意判（书线 near-wenyi）。只管 `rare_ref` 主支与坐标支；
    少刻例支 `rare_ref_sparse` 本来就不放字组字。缺省开（全书通用）；写 false 退回旧行为。缺省不进 dump／指纹。
    【适用范围】所有书。依据：12-22 对 6 部书 rare_ref 放行里这类格 268 格三路文意盲判，现放行字与文意不同 10 格（3.7%）、
    另 6 格人名两读；不同的 10 格全是库首位为第三字的日曰／戍戌／汨汩（目→日 应曰、戊→戍 应戌、泗→汨 应汩）；干→千 14 格全对但同样退审。"""
    rare_ref_variant_hold: bool = True
    """规则 A `rare_ref` 不放「5-b 同来源（emb）候选里有整理本字的登记异体、且分不低于整理本字」的格（CV4 2026-12-22，康熙 03 尙→尚）：
    `rare_ref` 放行字＝整理本字 `ref`，只要求 5-b **融合首位**也作 `ref`；但融合名次与单源分数不同序——5-b 候选里 emb 分
    登记异体 `o` ≥ `ref` 分 − `rare_ref_variant_margin` 时，刻形更像 `o`（尙 0.9861 > 尚 0.9835，融合首位却是尚），整理本字不能代刻形 → **不放**，
    留待审（`evidence.lane_skip = {lane: rare_ref, why: variant_emb, ref, variant, ref_score, variant_score}`），不加新疑问码。
    书级码位表已把两字归一（`codepoints` 互指）的对不拦。只管 5-b 来源（`read_3c` 开时无分数，不判）。缺省开（全书通用）；写 false 退回旧行为。缺省不进 dump／指纹。
    【适用范围】所有书。依据：康熙 03 册 rare_ref 放行 402 格里命中 15 格（尙尚 9：KX 看图确认的 7 格全在内、青靑 3、緒緖、粤粵）。"""
    rare_ref_variant_margin: float = 0.003
    """`rare_ref_variant_hold` 的分差容限（缺省 0.003；缺省不进 dump）。"""
    near_knn_gap: bool = False
    """near_knn 入口放宽（缺省关；关时不进 dump，`params_hash` 不变；全唐文形近字线 2026-11-04，A24 审过）：`group_flow_near_knn`
    除形近护栏格、字组未定格外，也收「库没把握、库首位≠整理本」的待审格（不在形近护栏、不在字组里；全唐文 r9b 多归 variant_pair）。
    候选＝本格字、整理本、库前三（`glyph_match` candidates）；不因候选互为异体跳过，改为**出口闸**：给出的字须等于整理本字，
    或与整理本字同属本书码位表／异体表一组，否则留审。判法、门槛、`skip_chars`／`skip_groups` 不变；`evidence.near_knn.via = near_gap`。
    全唐文 r9b variant_pair 164 格：给字 63，看图错 2（元←无、尸←戶，都被出口闸拦下），放 61 错 0。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：near_knn 收库没把握格；全唐文 r9b，出口闸要字＝整理本"""
    seg_box_check: list[str] = []
    """字框几何闸（CV2，2026-11-27，朱楓林集 MBJ 报 3:4:7 碎格被放成「一」进了发布文本）：按格高、列宽判字框，命中的一律退回待审，
    doubt 码 `seg_defect`（待审原因 seg_defect）。写要开的判据：`sliver`（Step3 格高 <0.35 格）、`frame_line`（框线扁条）、`speck`（墨点）、
    `split_pair`（一字劈两框，与邻框合起来 <1.25 格）、`tall`（过高框 >1.6 格）；`[all]`＝全开。判据与阈值见
    `seed_admit_lanes.seg_box_defects`。**按书开、按书挑判据**：殿本「一」本来就扁（frame_line 误中），史記卷首大字题会中 tall。
    缺省空＝关，关时不进参数 dump。"""

    ink_marks: bool = False
    """格级墨迹记号判非字（CV2 2026-11-28，朱楓林集 MBJ 报）：读 Step4 `cell_shrink.ink_marks` 打的格旗（要一起开）。
    印（旗 `ink_seal`，或已判 `occluded` 的格）：参校本对位（align_ref）这格无字 → 判非字放行（通道 `seal`，doubt `lane_seal`，
    证据 `lane.via=ink_seal`、`nonchar`）；对位有字 → 按被印遮挡送审（doubt `occluded`）。参校本不分行的书没有坐标对位，
    `lane_seal` 的 coord_blank 分支走不到，这条按逐字对位补上。墨点（旗 `ink_speck`）：对位无字 → 判非字放行（通道 `blank_ink`，
    `lane.via=ink_speck`）；对位有字、或贴着同列别的字（`SPECK_HALF_GAP`，多是切坏的半字）→ 送审（doubt `seg_defect`）。人裁、排除名单不动。缺省关，不进 dump。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】朱楓林集 MBJ 墨迹记号判非字；与 CV2 cell_shrink.ink_marks 同开关，须随它，等 CV2 定"""

    @field_validator("seg_box_check", mode="before")
    @classmethod
    def _seg_box_kinds(cls, v):
        from .seed_admit_lanes import SEG_BOX_CRITERIA
        if v in (None, False):
            return []
        if v is True:
            v = ["all"]
        v = [str(x) for x in ([v] if isinstance(v, str) else v)]
        if "all" in v:
            return list(SEG_BOX_CRITERIA)
        bad = [x for x in v if x not in SEG_BOX_CRITERIA]
        if bad:
            raise ValueError(f"seed_admit.seg_box_check 不认 {bad}，可写 {list(SEG_BOX_CRITERIA)} 或 all")
        return [x for x in SEG_BOX_CRITERIA if x in v]

    symbol_review: bool = True    # 2026-10-24 sheldon 定缺省开（殿本 vol04–20 原本逐册开着）
    """特殊符号送审（`doc/design/特殊符号进字符候选集-设计.md` S3，2026-10-24 起缺省开；关时 `symbol_review`／`symbol_min_human`
    不进 dump，`params_hash` 不变）。与册配置 `font.charset.symbols`（5-b 字表收符号）配套开。

    符号形状简单，墨团、残字容易被配成 ●／○，所以第一版：
    - 放行字是符号（`hanzi.symbols`）→ 退回待审，除非走的是库匹配通道（`match_*`／`dual`／`iron`）且本书库里
      同一符号的人裁 ≥ `symbol_min_human` 条；
    - 库 top1 或 5-b top1 是符号、却由上下文通道（`context*`）放行成别的字 → 退回待审（上下文对符号不投票）；
    - 没放行的格，只要放行字／库 top1／5-b top1 有符号，`doubts` 记 `symbol`（网站原因「可能是符号」）。
    人裁位不动。"""
    #: `symbol_review` 的门槛：本书库里同一符号的人裁条数 ≥ 此值，库匹配通道才可放行符号；`symbol_review` 关时不进 dump。
    symbol_min_human: int = 3
    symbol_ref_blank: str = _SYM_AUTO
    """书级：这些符号（如 `○`，一串字符，每字一个符号）的字块，整理本（坐标对位）在这一位是**空格**、字形库首位就是这个符号
    且 cov ≥ `symbol_ref_blank_cov` → 放行为该符号，通道 `symbol_ref_blank`。
    起因（Sheldon 2026-11-01，史記文淵閣本）：写本篇末／段末的圈号 ○ 整理本不录，对位说这一位是空格、图上是清清楚楚的圆圈；
    `symbol_review` 因本书库里没有 ≥ `symbol_min_human` 条人裁的 ○ 而一律送审（01–10 册约 480 格）。
    只收符号；遮挡（印章）格、排除名单格、人裁格不动；对位没说空格（整理本这一位有字）的不放。2026-12-08 起缺省 `○`（Sheldon 定，所有书默认放；册／书层设空串＝关）。"""
    symbol_ref_blank_cov: float = 0.97
    """`symbol_ref_blank` 的库 cov 下限（库对这个符号的匹配度；本书圈号实测 0.977–0.999）。"""
    symbol_ref_blank_from: str = _SYM_REF_FROM
    """缺省开（2026-12-08 Sheldon 定：圈号 ○ 按符号放行，所有书默认放，不再按册配；缺省值 `口囗□日四`，设空＝关）。`symbol_ref_blank` 再放宽一档：本格字（`rec.char`）在这串字里（如 `口囗□日四`，圈号 ○ 的图被误判成它们）、
    库首位也在这串字里、库前三名里有 `symbol_ref_blank` 的符号且 cov ≥ 门槛、与库首位 cov 差 ≤ 0.03、整理本此位空（或 `symbol_ref_gap` 放宽后无对位）→ 放行为该符号。
    起因：史記 17/40/41 册约 14 格 ○ 被判口（GUJI-777，SJ 11-27）。遮挡、人裁、排除名单照旧不动；证据 lane 记 `from`。**没做单圈形状检测**（本通道拿不到字块图），
    靠「整理本此位空＋库前三含○＋cov 近」收口；日／目误报风险由这三条挡。需 `symbol_ref_blank` 非空才生效。"""
    symbol_shape: str = _SYM_AUTO
    """缺省 `○`（2026-12-09 Sheldon 定，GUJI-784：看图标注＋史記／汉书／殿本／脉经／全唐文影子，真字口囗回日曰四判圈 0；设空串＝关）。符号圈通道（2026-12-01 CV4，判形原型 WYG）：这串字里的符号（目前只有 `○`）——整理本对位字是它、字块判形为
    闭合圈（`symbol_shape_broken` 开时断口圈也算）→ 放行为该符号，通道 `symbol_shape`，不走库匹配（库对 ○ 的近邻口／日／曰总是 unsure）。
    排在 `symbol_review`／`symbol_ref_blank` 之后；不碰人裁格与 occluded／excluded 格。汉书 01–02 册待审里 ○ 约 28%。放错 0 才开（channel_audit 单列）。2026-12-09 起随缺省开，配套阈值 in_band 0.85／center_max 0.05／round_max 1.26（粗圈放宽＋方圆判据，只放 ○，其他符号仍送审）。"""
    symbol_shape_broken: bool = True
    """`symbol_shape` 的断口圈（环带覆盖 ≥ `symbol_shape_broken_cov`）也放行；关则只放闭合圈。"""
    symbol_shape_from: str = _SYM_SHAPE_FROM
    """`symbol_shape` 的近形混淆集：格的放行字／库首位落在这些字上（圈号 ○ 被配成它们），整理本此位又没字或就是该符号时，也交判形。"""
    symbol_shape_gap: bool = False
    """`symbol_shape` 再放宽到「整理本此位没字」（坐标对位没有这一位的条目，或是空格位 `""`）且字块判形为闭合圈／断口圈：不再要求格往符号上靠
    （放行字／库首位在 `symbol_shape_from` 里、或 5-b 有 symbol 提示）。起因：康熙字典第 3 册 14 格清楚的圈号，参校本（四库抄本）此位缺、
    库首位是 巴／說／爲／白／向 这类零散字，`symbol_shape_from` 逐字追加永远追不完（KX 12-10 试过，14 格全对，但是按册补字表）。
    证据换成「参校位无字」＋判形（环带、方圆、空心、四角）两路独立；真字口囗回日曰四判圈 0（见 `symbol_shape`），圈里有字（圈增／圈二）中心有墨判形不过、仍留审。
    整理本此位是别的字的格照旧不碰；人裁、occluded／excluded 照旧不动。只放 `symbol_shape` 名单里的首个符号（○）。缺省关（不进 dump）；按书开，书层写 `params.char_decide.symbol_shape_gap: true`。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：闭合/断口圈放行；康熙字典 14 格，未到 30 格"""
    symbol_shape_in_band: float = 0.85
    """判形阈值：环带 [0.7r,1.3r] 内的墨占全部墨 ≥ 此值（圈外无别的字或大块噪点）。"""
    symbol_shape_center_max: float = 0.05
    """判形阈值：圆心附近（< 0.45r）墨占比上限（空心）。"""
    symbol_shape_ring_cov: float = 0.97
    """判形阈值：环带 36 个角格有墨占比 ≥ 此值为闭合圈。"""
    symbol_shape_broken_cov: float = 0.72
    """判形阈值：环带角格覆盖 ≥ 此值为断口圈。"""
    symbol_shape_round_max: float = 1.26
    """方圆判据（缺省 1.26；0＝关，关时不进参数 dump）：>0 时闭合圈的白化外缘半径比（round95）≥ 此值判方形、不当圈（史記 300 个放行 ○ 最大 1.239、358 个口里 28 个方形口最小 1.277）；开着时放宽粗圈（`symbol_shape_in_band` 0.85、`symbol_shape_center_max` 0.05）只给闭合圈，断口圈仍按 0.90／0.02。"""
    symbol_ref_gap: bool = False
    """`symbol_ref_blank` 放宽到「整理本这里没字」（坐标对位没有这一位的条目，`coord.get(id) is None`，不是空格 `""`；
    A24 第 5 轮，长期计划线程转 SJ 史記 r9：ref_gap 里 17 格库首位是 ○、cov 0.92–0.999）。需 `symbol_ref_blank` 非空才生效。
    护栏：同一列里至少 `symbol_ref_gap_min_col` 个字位有坐标对位条目（防整页没对位、切分错）；cov 用 `symbol_ref_gap_cov`；
    遮挡、人裁、排除名单照旧不动；证据 lane 记 `via=gap`。缺省关（不进 dump）。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：整理本此位无字放圈号；史記 17 格，未到 30 格"""
    # ── `symbol_ref_gap_cov` = 0.97（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `symbol_ref_gap_min_col` = 3（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    stroke_veto: str = ""
    """笔画反向护栏（`groups.stroke_veto`，A23 笔画识别 cv #1474）：书级模型路径（相对路径先找数据目录，模型随中心库走，
    如 `config/groups/stroke_veto.json`，再找工作区）。已放行、非人裁、放行字落在模型某组里（己／已／巳、千／干）的格，
    笔画判给了类、且与放行字的类不同（判 己 而放行 已／巳，判 已巳 而放行 己；千、干 互反）→ 降回待审，
    doubt `stroke_veto`，`evidence.stroke_veto` 留判出的类、似然比领先量与特征。笔画弃权（似然比不够、离群、贴坏）不动。
    排在各补放通道之后、人裁绑丢降审之前，各通道放的格都看。全唐文 001–030 扩组2 已放行格里 24 格放行错，
    笔画判全对（形近字线 11-13）。空＝关（缺省，不进参数 dump，行为不变）。"""
    stroke_veto_fingerprint: str = ""
    """笔画护栏模型文件指纹，由校验器填，进 params_hash（模型换了产物判过期）。"""
    pair_form: str = ""
    """放行字按刻形改（2026-11-19，形近字线，第 5／7 步统一方案第 3 步，缺省关）：形近字对归属表路径（相对路径先找数据目录，
    如 `config/groups/pair_attribution.yaml`；写 `-` ＝不用表、所有对都按刻形）。已放行、非人裁的格，第 5 步 5a.3 在
    `glyph_match.stage.pair` 里给了字（`pair.unsure` 开着时 unsure 格也有；把握过该对的门槛，档 ≥2），该字与放行字是同一对里的两个字，
    且这对在表里归刻形（缺省）→ **改放那个字**（通道、provenance 不变，`evidence.pair_form` 留 {from, to, pair, p, tier, rank}）。
    不改：人裁；归文意／暂归一的对；同一格里同含放行字的几对给了不同的字；改成的字被册 `codepoints:` 归一走（簡→𥳑、候→𠋫）；
    库没有那个字。解决 `witness3`／`match_ref` 照整理本放行字、库改了也不变的格（全唐文 020 册 41 个目标格 13 格如此）。
    空＝关（不进参数 dump，行为不变）。"""
    pair_form_fingerprint: str = ""
    """归属表文件指纹，由校验器填，进 params_hash。"""
    pair_clf_admit: str = ""
    """异体字对分类器按「字对×书」放行（2026-12-24 CV4，CV0 定分工，缺省关）：名单路径（相对路径先找数据目录，如 `config/groups/pair_clf_passlist.tsv`，
    唯一真源是 CV3 过关清单，格式与放行条件见 `groups/pair_clf_admit.py`：没列的书一律不放、合并上界不过一格不放）。**只放待审格**（含整理本缺字的格）：5a.3 在 `glyph_match.stage.pair` 给了字（最高档、
    过 `p_min`，`stages.pair.unsure` 要开着待审格才有证据），整理本字、库首位都不是该对的另一个字（冲突留审）→ 放分类器的字
    （通道 `pair_clf`，`evidence.pair_clf_admit` 留权重指纹、字对、档、p）。不碰已放行格、人裁／种子、夹注半格、专名、遮挡／排除格。
    清单的 `clf` 必须等于 `groups.pair_clf` 现用权重指纹，否则拒跑。空＝关（不进参数 dump，行为不变）。"""
    pair_clf_admit_fingerprint: str = ""
    """名单＋权重的指纹，由校验器填，进 params_hash。"""
    lane_shape_first: str = ""
    """witness3／coord_fallback 照刻形（2026-11-20，形近字线，缺省关）：形近字对归属表路径（同 `pair_form`，相对路径先找数据目录）。
    表里 `attr: shape` 且 `variant: true` 的对（同字异形，如 寇𡨥、奧奥）：①库否决（`lane_lib_veto`）要否的格，要放的字与库首位恰是这样一对 →
    改放库首位的形（同 `lane_lib_veto_pairs`，名单由表生成，两处取并集；同样要 5a.3 终判档证据倾向库形）；②witness3 的 `lib_variant` 跳过（库首位与整理本字是已知异体对，一律送审）
    改成：这一对在表里是刻形同字异形、第 5 步 5a.3 对这一对有终判档（tier ≥3）证据且倾向库首位的形、库首位覆盖度 ≥ `lane_lib_veto`（要开着、非 0）→ 放库首位的形（`evidence.lane.lib_form`），
    其余仍送审。只降「送审」为放行、放的是库形（刻本原字），不放整理本字。空＝关（不进参数 dump，行为不变）。"""
    lane_shape_first_fingerprint: str = ""
    """同上，归属表指纹，由校验器填。"""
    ruling_override_groups: tuple[str, ...] | None = None
    """越过参校本的白名单（书级；A20 对照表第 4 条，A24 第 5 轮）：`ctx-m1` 终审裁定的字≠整理本对位字时，管线再核一遍——
    这个字与整理本字须同属白名单里的某个字组（`groups.registry.FLOW_GROUPS` 成员），否则不放行、留审。
    判读脚本写 `admit_ok` 时已按组判过；这里把白名单放进书级配置（进 `params_hash`、可查），金标证据附在册 yaml 注释。
    `None`＝不核（旧行为，不进 dump）；`()`＝一律不许越过整理本。"""
    #: 终审字形证人口径：该字须是 `candidates` 首位且得分 ≥ 此值；`None`＝旧口径。只进 `params_hash`，本步放行逻辑不读。
    ruling_glyph_min_score: float | None = None
    ruling_glyph_min_margin: float | None = None
    """终审（`final-review`／`finalize`，guji-manager）判「字形证人」的书级口径（A31 11-05，A23 标定见 ai-team
    `domain/CV/字形领域/L2图一致证人标定-2026-11-05.md`）：该字是 `candidates` **首位**、得分 ≥ `ruling_glyph_min_score`、
    比次优的异体字高 ≥ `ruling_glyph_min_margin`。两项都 `None`＝旧口径（该字在前五且 ≥ 0.95）。
    只放进 `params_hash`（册 yaml 可查），本步放行逻辑不读它；殿本 0.98／0.02，史記、全唐文 0.95／0.02。"""
    #: 终审「验证整理本字」证人阈值（人裁 ≤2 例的字）：整理本字为 emb 首位且领先次优异字 ≥ 此值；`None`＝关。只进 `params_hash`，由终审判。
    ruling_ref_lead_min_unseen: float | None = None
    ruling_ref_lead_min_oov: float | None = None
    """5b「验证整理本字」证人的书级阈值（A31／A23 11-05，评测见 ai-team `domain/CV/字形领域/5b验证整理本字评测-2026-11-05.md`）：
    整理本字 X 是 emb **首位**，且领先次优异字（不同折叠组）≥ 阈值。`unseen`＝本书人裁 ≤2 例的字，`oov`＝不在 CNN 类表里的字，
    两层各一个阈值（建议 unseen 0.01、oov 0.02）。**只与 L2 图一致证人（`ruling_glyph_min_*`）同时成立才放行，绝不单独放行。**
    只放进 `params_hash`（册 yaml 可查），本步放行逻辑不读它，由终审（guji-manager）判；证据记 `via=ref_lead`（带层与领先量）。
    `None`＝关（缺省，不进 dump）。"""
    fold_groups: tuple[str, ...] = ()
    """折叠组（书级；A24 第 6 轮，用户 11-05 定「己已巳、日曰折叠，组内任一字算对」，A31 同意管线侧同口径）：字组在名单里、
    字组流程没放行的待审格，整理本对位字就在这个组里 → 直接放整理本字（通道 `fold`，`evidence.fold = {group, ref}`），不再送审。
    整理本字在组外（真异文）、没有整理本对位、遮挡／排除／人裁格、夹注 a/b 半格不动。空＝关（缺省，不进 dump）。"""
    p_ref_admit: bool = False
    """P 类「机器字≠整理本」取整理本字放行（书级，缺省关；A24 第 6 轮，轮次主线转 R/P 小试点结论 11-04）：待审格的机器字≠整理本对位字，
    两字都不在任何字组里（字组自己判）、不是夹注 a/b 半格、没有遮挡／排除／硬疑问、不是人裁格，且同列相邻格（slot±1）不也是这类格
    （成片＝切分错位的征兆，归 S）→ 放整理本字（通道 `p_ref`，`evidence.p_ref`）。
    依据（r3 小试点，Sheldon 标）：这类格整理本字对 6/6（去掉成片格后），机器字 0 次对；样本小，上线前要抽检未标格。
    **三个书级旋钮（A24 P01 深挖 11-06，缺省全关、关时不进参数 dump；框架与 benchmark 见 guji-manager `待审原因/ref_ocr_diff/`）**：
    `p_ref_max_cov`（机器字的库覆盖率 `evidence.cov` 须**低于**它才放；缺 cov 的格不放；`None`＝不核）、`p_ref_adjacent`（放开「同列相邻格也是
    这类格就不放」）、`p_ref_jiazhu`（放开夹注 a/b 半格）。依据：殿本线上 P01 里只开 `p_ref_admit`（旧口径）放 126 格，看图其中机器字对的 13 格全是库覆盖率
    ≥0.94 的格（库认得机器字、整理本是别的版本）；加 `p_ref_max_cov=0.93` 后放 31 格零错，再放开相邻＋夹注放 52 格（看图 48 对 0 错 4 看不清）。史記 `p_ref_max_cov=0.97`＋
    相邻＋夹注放 87／142 格（看图 62 对、24 图糊按文意、0 错）。全唐文整理本是 Kanripo 另一底本，机器字对的多（20/29），**不要开**。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：整理本字≠机器字时取整理本字；成立前提是整理本比机器准（殿本线 31 格零错、史記 87/142 看图 0 错；全唐文整理本是别底本，机器字对 20/29，不要开）。放在「整理本≈刻本同源」的套书层"""
    #: `p_ref_admit` 旋钮：机器字的库覆盖率须低于此值才取整理本字；缺 cov 的格不放，`None`＝不核。
    p_ref_max_cov: float | None = None
    #: `p_ref_admit` 旋钮：放开「同列相邻格也是这类格就不放」；缺省关。
    p_ref_adjacent: bool = False
    """【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：整理本字≠机器字时取整理本字；成立前提是整理本比机器准（殿本线 31 格零错、史記 87/142 看图 0 错；全唐文整理本是别底本，机器字对 20/29，不要开）。放在「整理本≈刻本同源」的套书层"""
    #: `p_ref_admit` 旋钮：放开夹注 a／b 半格；缺省关。
    p_ref_jiazhu: bool = False
    """【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：整理本字≠机器字时取整理本字；成立前提是整理本比机器准（殿本线 31 格零错、史記 87/142 看图 0 错；全唐文整理本是别底本，机器字对 20/29，不要开）。放在「整理本≈刻本同源」的套书层"""
    p_ref_skip_variant: bool = False
    """`p_ref_admit` 的旋钮（A24 P01 深挖 11-06，缺省关、关时不进参数 dump；要同时开 `p_ref_admit`）：机器字与整理本字在关系层有**直接异体边**（`_direct_variant_edge`）的格不取整理本字，
    留给异体对流程按刻形定（殿本不按参校本取异体，`follow_ref_variants` 不适用）。依据：放开相邻／夹注、cov<0.95 后 p_ref 也会碰 L01（库认不出）格，殿本这类格抽 30 格 14 格
    是异体对（羨羡、諫諌、緣縁、奥奧、舟丹…），整理本字都对但会盖掉刻形；其余 16 格整理本对 15（1 格黑条）。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：整理本字≠机器字时取整理本字；成立前提是整理本比机器准（殿本线 31 格零错、史記 87/142 看图 0 错；全唐文整理本是别底本，机器字对 20/29，不要开）。放在「整理本≈刻本同源」的套书层"""
    # ── `p_ref_min_cov` = 0.8（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `p_ref_admit` 的下限闸（A24 P01，2026-11-08，**缺省 0.8 开**，缺省值不进参数 dump，`None`＝关；要同时开 `p_ref_admit`）：库里认不出机器字的格不放——
    #    库判 `diff`（doubt「库里没有这个字」，多是切分坏格：一格两字、残块、墨块）或机器字库覆盖率 `evidence.cov` < 该值。依据：史記 r19 离线重跑 p_ref 新放约 112 格，118 格看图
    #    0 认错字，但 7 格是切分坏格（01:127:8:1、03:88:4:21b、06:26:1:15、06:26:2:-1/1a/1b、06:29:1:10），多为库认不出或 cov<0.8，放了整理本字会盖住切分错（SJ 11-08）。
    #    P01 本身的格必是 unsure 档（cov≥0.85），这条只挡 p_ref 碰到的 L04／切分类格。
    p_ref_irregular_gap: float | None = None
    """`p_ref_admit` 的旋钮（A24 P01 第 8 轮 11-08，缺省 `None`＝关、关时不进参数 dump；要同时开 `p_ref_admit`）：**整理本字是异体写法**（教育部异体字表 twedu／本地表 local:keben 指认它是某正字的异体：
    槪→概、寳→寶、囘→回、竒→奇、厯→歷…）、机器字与它没有直接异体边，且库候选里「整理本字及其正字」的最高 cov 与机器字 cov 的差 ≤ 该值 → 取整理本字，**不受 `p_ref_max_cov` 约束**
    （相邻／夹注旋钮照旧管）。依据：整理本誊抄者不会凭空造冷僻异体，而机器字把冷僻异体判成常见形近字是库样本少的必然（槪 6 例对慨 62 例、寳 1 例；整理本字不在库里时用它的正字 cov 代，
    正字与异体在库里是并列候选）；这类格机器字 cov 多在 0.97 以上，被 `p_ref_max_cov` 挡住。殿本第 7 轮 P01 275 格中按此口径放 113 格（gap 0.03；cov≥0.95 的 99 格是 `p_ref_max_cov` 0.95 放不了的，整理本字在字组里的 46 格，相邻 18、夹注 1），Claude 看图初判放行格及其近邻共 156 格整理本字对为主，非金标；史記 r6 同口径 23 格看图全对，全唐文 0 格。
    **整理本是另一底本的书（全唐文）不要开**。"""
    alt_require_matched: bool = False
    """`align_ref.alt_select="admit"` 换列的护栏（书级，缺省关、关时不进参数 dump；A24 史記 r18 02:106:7 深挖 11-07）：备选格网这一列里**没有坐标对位字的格**
    （备选那份 `align_ref.coord` 查不到这格 id）比主切法那一遍多，就不换。备选格网多出一格（如 `-1` 抬头格、一个多切的大字格）时坐标对位整列后移一格，
    后面夹注逐格错一位，而 coord_fallback 放的字天然等于坐标字，`与坐标字冲突` 一项恒为 0，只剩「待审少 ≥2」撑着换列。02:106 第 7 列：
    主切法 31 格全有坐标字、待审 3，备选 31 格有 1 格没有坐标字（7:5「畤」）、待审 1，刚好差 2 被换。真换对的列（02:100:5、02:108:6／8）
    备选没坐标字的格都比主切法少（4→1、4→0、13→0）。
    【暂缺省关·待补证据（12-21 开关扫描，CV4；CV0 定）】脉经 1 册 6 页小测：开后 alt 换列选择整体变（13 格 id 增减、4 审→放、20 放行字变、13 放→审，其中金标 1:11:10 三格放对→拦住），含这两个护栏合开才复现；谁对未经人裁，待有人裁零新增错再提缺省开。"""
    alt_backed_gain: int = 0
    """`align_ref.alt_select="admit"` 换列再开一条路（书级，缺省 0 关、关时不进参数 dump；脉经 01 10:2 MJ 11-19）：备选那遍这一列
    待审只少 1 格（够不上 `ALT_ADMIT_MIN_GAIN`），但有字形背书的放行格多出 ≥ 这么多、与坐标字冲突的不多，也换。01 10:2 序页句末「則可」
    主切法劈成「貝丁口」，备选两字整格，待审 4→3、背书 2→3；卷一只多换这一列、卷二不变。"""
    gd_alt_ids_guard: bool = True
    """收尾读 4d `group_decision` 入口归属（pre_entry）时的备选列护栏（缺省开、进参数 dump；CV4 2026-12-01，CV0 按「缺省全册开」要求，脉经 2:35:5 候→絶）：
    `group_decision` 只按主切法出、没有备选版，备选列（`alt_cols`）的格号与主切法同号却可能是另一格（备选格网剔了列头空白格，错 2 格），
    读它会把别格的字组入口套上来（候的字块被套 jue 组、ids 解法放行絶）。开着：备选列的格不读 4d 入口归属，退回现算；`group_decision` 自己出了备选版（有 `alt_columns`）时不拦。这是兜底，治本是 4c/4d 按 alt_id 出备选结果。关（false）＝旧行为。"""
    cut_quality_detail: bool = True
    """出口闸字框质量分拦截（`cut_gate.quality_hold_*`）的格，待审细分写 `cut_quality:<头>`（头＝foreign/trunc/merge/split 里分最高的）而不是 `bleed`
    （书级，缺省关、关时不进参数 dump；CV4 2026-12-08，SGW 001/002 要按原因分开统计放行率）。待审原因仍归 seg_defect，不新增取值（GM2/GM3 12-08 定方案 B）；
    需要 guji-manager `seg_kind_of` 认 `cut_quality:` 前缀。放行与否不变，只改 `evidence.seg_kind` 与 `pending_reason_detail`。"""
    hold_keep_ref_agree: float = 0.0
    """字框外来墨闸（foreign_hold／bleed，nb 档）对「机器＝参校」的豁免（撤库闸已拆到 `evict_keep_ref_agree`）（书级，缺省 0＝关、关时不进参数 dump；QTW 12-10 随机看图）：
    已放行、放行字＝整理本字、glyph_match cov ≥ 这个值的格，两道闸不降回待审（只在 `evidence.hold_kept` 记一笔）。不管 cov 以外的条件（人裁照旧不拦）。
    依据：全唐文 1–120 册留在待审的 seg_defect 159 格里，机器＝参校的 90 格（58 bleed＋32 evict_review）逐格看图 90/90 字对框对：bleed 的 nb 集中在
    0.29–0.35（阈值 0.3 正好压在长竖笔字 章言書寧黃 的密度峰上），evict_review 是 11-16 对库标错的撤库，格本身没错。建议 0.95。变体对（宮/宫）不豁免。"""
    evict_keep_ref_agree: float = 0.0
    """撤库重审闸（evict_review）对「机器＝参校」的豁免（书级，缺省 0＝关、关时不进参数 dump；CV4 12-10，从 `hold_keep_ref_agree` 拆出）。
    判据同 `hold_keep_ref_agree`（放行字＝整理本字＝库首位字、cov ≥ 阈值）。**改的是 Sheldon 11-09「撤库的格要重新人审」，开之前要他点头**（Book 12-10 定先不开）。"""
    alt_slot_guard: bool = True
    """`align_ref.alt_select="admit"` 备选列格号错位护栏（**缺省开**，2026-12-22 随「扫描定字开关改缺省开」：缺省不进参数 dump、写 false 才进；回放 三国志01 p46/156/216、脉经4 p60、脉经5 p21 共 5 页 0 翻转；CV4 2026-11-30，脉经 2:23:10 类，CV2 报）：
    备选列的格与主切法的格按页内 y 位置配对，备选格号（slot，不看 a/b）比配到的主切法格号偏大的格 ≥10 个、且错位从列头（格号 ≤2）开始，
    这一列不进候选（留主切法，不挑备选）。起因：备选列头多出一格（版框上沿墨）时整列格 id 错一格，match_ref 照样放行，39 格静默错放。
    主切法一格、备选并排 a/b 小注（同 slot）、备选少切头部格、列中段才开始的局部错位（备选劈字／并字）都不拦（`seed_admit_altcut.shifted_alt_cols`）。
    【暂缺省关·待补证据（12-21 开关扫描，CV4；CV0 定）】脉经 1 册 6 页小测：开后 alt 换列选择整体变（13 格 id 增减、4 审→放、20 放行字变、13 放→审，其中金标 1:11:10 三格放对→拦住），含这两个护栏合开才复现；谁对未经人裁，待有人裁零新增错再提缺省开。"""
    alt_inherit_rare: bool = False
    """`align_ref.alt_select="admit"` 备选那遍读 5-b 生僻字候选（书级，缺省关、关时不进参数 dump；CV4 2026-11-29，脉经 2:25:4）：
    备选列的格框与主切法同号格一维 IoU ≥ `alt_inherit_iou` 时，这一格继承主切法的 5-b 记录（rare_ref、symbol_review 等读口照读），
    框对不上的格仍没有。配 `context_decide.alt_inherit_rare` 一起开。起因：备选切对了的列里靠 5-b 才放行的生僻字（厭聶葉）
    在备选那遍全变待审，整列比较选不上（`products/alt_inherit.py`）。
    【暂缺省关·待补证据（12-21 开关扫描，CV4；CV0 定）】史記03 小测：开后 165:8 整列走备选切法换通道，另有 2 格审→放（03:165:8:10 還 ref_lib_coord、03:165:8:16a 域→棫 rare_ref），属放宽放行，须翻转格有人裁、零新增错才再提缺省开。"""
    alt_pick_k: int = 0
    """一列多份备选（row_segment `alt_k`）的挑路（书级，缺省 0 关、关时不进参数 dump；CV4 2026-12-01，跨板块接口第二节）：
    ≥1 时备选那遍对 `a1…a<k>` 每份各跑一遍（用 `align_ref.alt_more` 的 a2 起草稿），逐列各份都过 `_pick_alt_cols` 的同一套门槛
    （待审少、与坐标字不冲突、墨高一致……护栏 `alt_slot_guard`、`ALT_REQUIRE_BACKED` 原样），过门槛的份里取待审最少者
    （同数取字形背书多者，再同取序号小者）。0＝只认 a1，与只有一份备选时逐字节相同。`PageAdmit.alt_cols` 因此可记 `{列: alt_id}`。"""
    alt_pick_swap: bool = False
    """`alt_pick_k` 的影子开关：False（缺省）＝只记不换，换列结果仍按 a1 算（只多记 `PageAdmit.alt_shadow`＝挑路会选的 `{列: alt_id}`，
    供翻转清单）；True＝真换。只在 `alt_pick_k` 开时有意义。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】alt_pick_k（挑路换列）缺省关的影子开关，没有 alt_pick_k 无意义；alt_pick_k 本身换列有放行影响"""
    alt_inherit_iou: float = 0.85
    """`alt_inherit_rare` 的框重合门槛（只在 `alt_inherit_rare` 开时进参数 dump）。"""
    alt_note_region: bool = False
    """`align_ref.alt_select="admit"` 换列再开一条路（书级，缺省关、关时不进参数 dump；脉经 01 MJ 11-20）：备选这一列有雙行小注格
    （如 `row_segment.alt_cuts` 的整列 cells 把「一作某」小注劈对了），而主切法落在这些小注范围里放行的字备选那份也都放行时，
    小注范围外两遍比：待审不多、与坐标字冲突不多，就换。参照本没有小注，劈对了格多、待审反而多，按原规矩永远换不过来
    （01 29:10「得一／作」主切法并成一格、19:12、65:9 同）；主切法在小注范围里本来也放不出字，换了不丢东西。
    反方向也认：主切法把大字劈成 a/b 小注、备选同处是一个放行的大字格（`_big_region_ok`，01 41:1「脉」劈成「永」「月」照样放行）。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】alt_select=admit 换列的另一条路（雙行小注）；只脉经 6 册，换列放宽，按书"""
    consensus_fallback: bool = True
    """共识升档的 same 退回原档（A23，全唐文 r15 回退 46 格，QTW 看图 11-06；第 7 轮；缺省开（2026-11-25 CV4 起缺省改成三本主力书都设的值，Sheldon 11-24 定；参数 dump 仍按旧缺省去键，设了旧值或没设而用新缺省的册指纹分别照旧／改变），关时不进参数 dump）。
    5a 共识升档（`glyph_match.consensus_*`，`via="consensus:<n>"`）把 unsure 升成 same 后，准入对 same 档另有防线：
    库 same 字 ≠ 对位整理本字（含整理本缺字）时 rare_ref／rare_sparse／整理本诸通道都不放，doubt「库 same 但准入被拦」，
    而升档前它是 unsure、本来走 context／match_ref／coord_fallback 等通道放行。开了以后：来自共识升档的 same、
    库字与对位整理本字不同（或这一位没有整理本字）时，本步把它按升档前的样子看（`verdict=unsure`、`char`／`via` 空，
    与没开共识时逐字节相同），走原通道；库字与整理本字相同的共识 same 照旧。全唐文 r15 这类 46 格 r14 原放行字
    看图全对，其中 35 格共识字与原放行字相同。"""
    consensus_lib_cov: float | None = None
    """共识升档 same 的库字放行（全唐文 f4 字形线，2026-11-11；书级，缺省关，`None`＝关、关时逐字节不变、不进 dump）。
    5a 共识升档（`via="consensus:<n>"`，多条刻例同意）判 same 的格，若库字与整理本对位字不同（或没有对位），
    `consensus_fallback` 会把它退回 unsure，常落进待审。本支只看**仍待审**、非人裁的格：退档前记录是共识 same、
    判的字就是库首位、cov ≥ 本值、无护栏、无硬疑问（`_hard_blocked`）、字不是 己已巳／〓／非汉字 → 放库字，
    通道 `consensus_lib`，evidence `consensus_lib`（cov、via、整理本字）；不入字形库（C4）。只升不降。
    依据：f4 016–030 待审里这类 88 格，cov≥0.97 的 78 格（𥳑19 刺8 珏8 𠋫6…，其中 35 格整理本是另一个字如 剌）
    逐格看图 0 错、存疑 1；同一门槛下普通库 unsure（非共识）错率 35%，故只认共识升档。"""
    agree_as_unsure: bool = True
    """3a 一致度升档的 same（`via="agree:<一致度>"`，CV3 `glyph_match.agree`）按升档前的 unsure 用（2026-12-01，CV4；缺省开，影子期不放行）。
    与 `consensus_fallback` 同位置退档（4c／4d／收尾共用 `_consensus_fallback`），但**不看整理本字**：agree same 一律退回 unsure
    （`verdict=unsure`、`char`／`via` 空），走 context／match_ref／coord_fallback 等原通道，与没开 agree 时逐字节相同。
    关（false）＝agree same 当普通库 same 用（上线前必须过 decide-bench 放错 0，见 `agree_admit`）。
    缺省没有 agree 格，行为不变；缺省值 true 不进参数指纹（`_DUMP_DROP_HASH`），写 false 才进。"""
    iron_cp_tie: bool = True
    """铁证放行遇「同码位组平局」不放行（2026-12-02，CV4；缺省开，写 false 关）。铁证首选与次优异字同在一个码位组
    （`registry.CODEPOINT_GROUPS`，同刻形两码位，如 隱隠𨼆）、cov 差 < `IRON_CP_TIE_GAP`（0.01）、册的 `codepoints` 又没把两字归成一个，
    就落审（doubt `iron_cp_tie`，`evidence.iron_cp_tie` 记平手的字）：同刻形两码位 cov 分不出，谁先跨 0.99 是阈值噪声
    （史記 03:177:5:4b 隠 0.9880／𨼆 0.9910 放成 𨼆，金标 隠；SJ decide-bench 唯一 wrong_admit）。只会收紧：放行→待审，不改任何已放行字；
    缺省值 true 不进参数指纹（`_DUMP_DROP_HASH`），写 false 才进。"""
    agree_admit: bool = False
    """3a 一致度升档 same 的库字放行通道（2026-12-01，CV4；书级，缺省关、关时不进 dump；配 `agree_as_unsure` 开着）。
    只收**仍待审**、非人裁的格：退档前记录是 agree same、判的字就是库首位且 cov 够、无护栏、无硬疑问（`_hard_blocked`）、
    字不是 己已巳／〓／非汉字、形近字组没留审；有整理本对位字时须与库字相同（对不上不放，保守）。放库字，通道 `agree_admit`，
    证据 `agree_admit`（cov、via、整理本字）；不入字形库。排在 `consensus_lib` 之后、笔画反向护栏之前，只升不降。
    开前须：decide-bench 四书回放金标放错不增；unsure→放行翻转格全抽看图无错；`guards_check` 的 channel_audit 里
    `agree_admit` 行抽查放行错 0 且报 Wilson 95% 上限，样本不够不开。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】放行类，3a 一致度升档 same 放库字；12-01 回放脉经新放 5 格全对但 n=5<30，不开任何书"""
    blank_ink_nonchar: bool = False
    """整理本空格位上有墨、库又认不出的格判非字放行（A22 S02 深挖 11-06，Sheldon 定「这几列没有必要完全挡住」；
    缺省关、关时不进参数 dump；配 align_ref `coord_blank_ink`）。条件：坐标对位说这一位是空格（`ref_char=""`）、
    不是坐标冲突格、库不是 same 且首位 cov < `blank_ink_max_cov`、同列有整理本字的格里库首位与整理本字一致的
    至少 `blank_ink_col_min_agree` 格且占比 ≥ `blank_ink_col_min_frac`（这一列的格位对得上）。放法同印章空栏
    （`admit=True`、`char=None`、通道 `blank_ink`）——随整理本不出字。库有把握是汉字（same 或 cov 够高）的留审：
    可能是整理本漏字。起因：vol19 满文字母、vol10 p86 大印漏认的印文、碎笔格。遮挡格（`occluded`）归 R5，不碰。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：整理本空格位上有墨判非字；殿本 S02 线（Sheldon 11-06）；依赖逐列坐标对位的空格位，殿本类套书"""
    # ── `blank_ink_max_cov` = 0.9（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `blank_ink_col_min_agree` = 3（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `blank_ink_col_min_frac` = 0.5（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    fold_ref_char: bool = True
    """`fold_groups` 的落字来源（sheldon 11-05 澄清：己已巳「匹配到其中任一个就归入这组，之后按文意定是哪一个，完全不能参考整理本」）：
    `True`＝旧行为（整理本字在组内就放整理本字，`fold.via=ref`；裁定优先护栏另算）；`False`＝**不取整理本字**，只放文意裁定（`fold.via=ruling`，
    需本组 L3 提示词的裁定）或字形宽高判据（`fold_aspect`，`via=aspect`），都没有就留审，`evidence.fold_pending={group}` 记「已归组、字待文意」。
    缺省 True（不进 dump）。"""
    fold_aspect: tuple[float, float] | None = None
    """日曰组（`ry`）的字形宽高判据（sheldon 11-05：长宽差别大时直接按字形判，居中归组按文意）：字块外框宽/高 ≥ hi 判曰、≤ lo 判日、中间不判。
    写 `(0.85, 1.0)`＝宽高比 ≥1.0 曰、≤0.85 日。只对 `fold_groups` 里的 ry 格、且无人裁无遮挡无半格的待审格；量的是切分后字块框的宽高（`char_index` 的 `width`／`height`），不是字形主体。
    `None`＝关（缺省，不进 dump）。证据 `fold = {group, via: aspect, aspect: 宽高比}`。"""
    fold_aspect_ctx_veto: float | None = None
    """宽高判据的文意否决（书级，缺省关，不进 dump；A24 H01 深挖 11-06：史記 03:43:2:19b「孔安國曰」切分框不准，宽高比 0.68，单靠宽高会判成日）：
    `context_decide` 的 ranked 里组内**另一个字**的概率 ≥ 这个数时，宽高结论作废，改等文意裁定／留审。证据记 `fold.ctx_veto`（只在作废时写进 `fold_pending`）。
    建议 0.5。开着时字组文意解法（`evidence.group` 里 solver `ctx` agree）给了另一个字也作废（记 `group_ctx`；L1 规则不算、带概率的要到这个数；A24 11-08，SJ 史記 01:45 名单页「日講官」没有 context_decide 排名、组内文意给日）。"""
    fold_ctx_vias: list[str] = Field(default_factory=list)
    """折叠组认字组流程里文意路已给的字（书级，缺省空、不进 dump；A24 H01 第 7 轮复盘 11-08）：本格 `evidence.group` 是同一折叠组、
    文意路（solver `ctx`）`agree` 给了组内字、来源层在名单里（`ctx_l1`／`ctx_l2`／`ctx_l3`／`ctx_llm`，取 via 冒号后一段）→ 按这个字放（`fold.via=ctx`）。
    次序：宽高 → 文意裁定库 → 本条 → 整理本字（旧口径）／留审。这些格在字组流程里是被日目搭档没表态（joint）或殿本宽高比路唱反调（conflict）挡下的，
    文意本身已有答案。殿本第 7 轮 H01：L3 答案表 strong 的 68 格与干净会话盲读 high 全同；L3 非 strong 28 格错 1、L2 19 格错 1、L1 37 格错 15（规则 ry-ext-l1／排比曰 在书名「日錄／日志」上误判），
    所以 **L1 不要进名单**。建议殿本 `[ctx_l3]` 配 `fold_ctx_strong: true`。"""
    fold_ctx_strong: bool = True
    """`fold_ctx_vias` 只认 strong 的文意答案（缺省关、不进 dump）。"""
    fold_occluded: bool = False
    """`fold_groups` 对遮挡格也折叠（缺省关，不进 dump；A32 D01 深挖：殿本 28 格己已巳在遮挡格上没折叠）：遮挡格（`occluded` 疑问／证据）平时不碰，
    开了之后只在**整理本字与库首位（`glyph_match` candidates[0]）都在同一折叠组里**时才归组、再按 `fold_ref_char` 的口径落字——
    `fold_ref_char: false` 时整理本字只用来判归组，字仍由文意裁定／字形判据定，没有就留审（记 `fold_pending`）；
    `fold_ref_char: true`（旧口径）才会放整理本字，己已巳不要这样开。排除、glyph_timeout 格照旧不碰。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：fold_groups 对遮挡格也折叠（殿本 28 格己已巳）；依赖整理本字与库首位同组"""
    fold_occluded_lib_max_cov: float | None = None
    """`fold_occluded` 的放宽（书级，缺省 None＝关，不进 dump；A24 D01 深挖 11-08，殿本第 7 轮 D01 里整理本字是己已巳的 19 格：看图 19/19 图上就是这一族的字，
    库首位却是印泥下的噪声——唐、臯、包、道、卑…，只有 4 格首位在组内，其余 15 格被「库首位也得在组里」挡在折叠之外）：遮挡格库首位不在组里时，
    只要**库首位覆盖度 < 此值**（没有一个有把握的别字反对）、整理本字（现役或坐标对位）在组里，就仍然归组。建议 0.9。
    只管归组，字仍由文意裁定／宽高判据定（`fold_ref_char: false` 时不取整理本字），没有就记 `fold_pending` 留审、不放行；库首位覆盖度 ≥ 此值（有把握的别字）照旧不碰。
    需同开 `fold_occluded`。"""
    fold_ruling_first: bool = True
    """`fold_groups` 的护栏一（缺省关；全唐文 QTW 要求）：裁定库里有这格本组的文意裁定（高／中把握、字在组内，键＝本组 L3 提示词版本＋前后文窗口）时，
    先用裁定字，不放整理本字；没有裁定才放整理本字。"""
    fold_lib_top_in_group: bool = True
    """`fold_groups` 的护栏二（缺省开，2026-12-06 CV4 开关审计后改；只在 `fold_groups` 非空时起作用，史記 03 等没开折叠的书是空操作；只会把折叠放行转成送审、不会多放，殿本、全唐文本就写 true）：库首位字（`glyph_match` candidates[0]）也必须在本组里才放；首位在组外或没有候选的格留审。"""
    fold_coord_ref: bool = False
    """`fold_groups` 的扩展（缺省关，只在 fold_groups 非空且开时进 dump；全唐文形近字线 11-05）：
    ① 现役对位缺这一格时用坐标对位字（不取空、〓）当整理本字，`evidence.fold.coord = true`（全唐文日曰格现役对位全空、坐标对位都在）；
    ② 没进字组流程的格（没有 `evidence.group`，如库候选分差内有组外字 田 挡了 曰 的入口），库首位与整理本字同在某个折叠组里，
       就按那个组折。②要求库首位在组内，所以开它最好同开 `fold_lib_top_in_group`（①对已入组的格也生效）。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：fold_groups 用坐标对位字（全唐文日曰格现役对位全空）；全唐文类"""
    # ── `vis_rulings`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 看图判裁定（无组入口，A24 2026-11-03）：待审格的前后文窗口命中裁定库里「看图＋文意」的 `ctx_ruling`
    # （`group=O`、`prompt_ver=vis-o1`，payload.admit_ok、conf=high、有字）→ 放行成那个字，通道 `vis_ruling`。
    # 只收 A24 名下的子类（A68 库有样本机器字≠整理本、B99 整理本漏字、D130 补判）；整理本对位字须与裁定记的一致；
    # 人裁、遮挡、排除、超时格不动。缓存里没有就什么也不做（不调大模型）。关着（False）才进参数 dump。
    pua_code_table: bool = False
    """按私用码表放字（缺省关，殿本开；A24 2026-11-06，A31 X01 派单）：格在新图源文本层里有私用码（离线算好，裁定库 `src-2` 按**格号**取，
    `RulingStore.cell_codes`；每条带当时的整理本对位字 `ref`，对位字变了不认）、码表（`utils/pua_v2_codes`）定了字、
    **非人裁**放行的字≠码表字 → **改放码表字**（通道 `code_table`，`evidence.code_table` 记原字与原通道），不降审。
    一码多字的码（`families`，如 F1001 乖垂埀）：放行字在族内就认，不按码改；落到族外 → 降审 `src_code_conflict`。
    人裁格不动。这一遍在 `vis_rulings` 之前，所以旧的窗口键降审（src-1 code_conflict）对已改字的格不再触发，也不靠窗口命中。
    每页统计：`PageAdmit.n_code_fix`（改字格数）、`n_code_mismatch`（这一遍之后放行字仍≠码表字的格数，如人裁与码表冲突；族内字不算）。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：私用码表放字，码表与 src-2 只有殿本；别的书没有私用码为空操作，但码表数据按书导入"""
    pua_table_digest: str = ""
    """册钉了 `pua_table_pin`（PUA 码表共享层版本）时由 `core/pua_table_pin.with_pua_table_pin` 填的码表内容指纹（`pua-v<N>-<sha 前 16 位>`）；
    没钉为空、空时不进参数 dump（没钉的书指纹不变）。不是书级旋钮，别手写。"""
    # ── `pua_code_family_demote`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # `pua_code_table` 的书级旋钮（缺省开、开时不进参数 dump）：一码多字的码、放行字落到族外 → 降审 `src_code_conflict`；
    # 关则只计入 `n_code_mismatch`、不动格。
    pua_code_admit: bool = False
    """`pua_code_table` 的书级旋钮（缺省关、关时不进参数 dump；A24 R01 深挖 11-07）：**未放行**、非人裁的格，格有私用码（`src-2`，
    对位字核对同上）、码表定了字（或一码多字的族），且库首位＝码表字（或族内字）、cov ≥ `pua_code_admit_cov`、库没判 diff、无护栏、
    无硬疑问 → 放行成库首位字（通道 `code_table`，`evidence.code_table.admit=True`）。码表字是人定的，库首位独立给出同一个字，两路互证。
    殿本 r6 ★main：R01 668 格里 408 格命中（卿 271）；留出核对：人裁 422 格命中，字 416 格同人裁，6 格是录法（勅敕、埀垂、㸃點），无认错字。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：私用码表放字，码表与 src-2 只有殿本；别的书没有私用码为空操作，但码表数据按书导入"""
    # ── `pua_code_admit_cov` = 0.85（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `pua_code_admit` 的库首位 cov 下限（同 `pua_rule_cov`）。

    # ── `relax_ref_agree`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 整理本字 ≡ 库 top1（语义同字）或 == 上下文定字 时直接放行（用户 2026-09-06：
    # 「很多都是在整理本存在时非常明显的选择，能不能放松要求」）。形取库 top1（刻本形），
    # 文意取整理本。两册人审位实测 整理本≡库top1 10/10、==上下文 4/4，全部 1,1xx 条
    # 人裁真值上反例 0。同时让「义定形未定」的位在库 top1 属组内形时直接取它当形
    # （evidence.form.state=guess，判据 E 会把它算进抽审分母）。
    match_ref_diff_guard: bool = True
    """match_ref 通道不放库判 diff 的格（A24 2026-11-06，书级开关，缺省关；sheldon 点头后殿本开）。match_ref 的 equal 层
    只要「现役对位字＝库首位候选」就放，不看库分与 verdict；对位滑格时库只拿整理本字去比、判了 diff 也照放
    （vol05:66:9:15 冻结包：列格数 18＜整理本 19 走 coord_fallback，现役对位给「字」，库 字 0.73 diff，图上是「不」）。
    开了：match_ref 遇库 verdict=diff 不放，doubt `match_ref_diff`（进 `_LANE_HARD`，补放通道不按整理本字放回）。
    70 册 ★main 包里这类放行 177 格（殿本 155、史記 19、全唐文 3），看图 60 格大多是断笔、字对，开了约每册多 2 格人审。"""
    # ── `ref_lib_diff_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # `relax_ref_agree` 的 `ref_lib` 分支在库判 `diff` 时不放行（A24 2026-10-24，殿本 vol06 v0.5.12 重跑）：
    # 149:3:3 图是「也」，框带版框竖线，整理本对位与库 top1 都给「十」，库判 diff（cov 0.83），照旧被
    # `ref_lib` 放成「十」。库已明说「不像」，整理本与 top1 一致不能证明刻的是这个字；记 doubt
    # `ref_lib_diff`、退回人审。vol06 新包 ref_lib 放行 13 格里只有这 1 格库判 diff，vol04–10 旧包 0 格。
    # ── `ref_lib_variant_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # `ref_lib` 通道变体放行加闸（2026-09-27，R 形近溯源实测 `bxgb:52:11:15` 冶→治
    # 揪出，做法参照 `iron_ref_guard`，参数缺省开）：`relax_ref_agree` 里「库候选与整理本字
    # 语义相同（`vmap.semantic` 归一）」这条，此前只要语义相同就放行，完全不看两者字面是否
    # 一致、也不看 Step6 margin——`variants.auto.tsv` 的 `graph` 来源多数是词典单向登记
    # （twedu 那条 冶→治 就是：`directed['冶']={'治':['twedu']}`，没有反向 `directed['治']`），
    # 不代表刻本场景下两字真同义（`open_guji_cv/variants.py` 模块头「来源分级只是先验」）。
    # 加闸后：库候选与整理本字**字面相同**（`_top == align_char`）不受影响，照放；**字面不同**
    # （变体放行）只有满足以下任一条件才放行，否则记 doubt `ref_lib_variant`、退回人审（不改
    # `char`，不采信这条判决）——
    # - **可信边**：变体关系在关系层双向确认（`open_guji_cv.variants.regulars_of` 两个方向都
    # 收，即两个来源都认对方是自己的正字，不是单向词典登记）；或人工审查确认表
    # `config/dicts/variants.tsv` 登记过这一对（该表本就是人工确认，不要求关系层双向）；
    # 或本书用字账人裁过这一对（`BookLedger.pair_confirmed`，双向都查）；或本书
    # `codepoints` 配置把两个码位统一成同一个（`BookSpec.codepoint_equal`，书级实证，
    # 比字典更硬）——见 `_trusted_variant_edge` 的完整判据；
    # - **Step6 margin 过线**：复用 `context_margin`（0.70，同一把已经在生产用的尺子，不另开
    # 一个阈值）——`context_decision` 给这一位的 margin ≥ 它，即便变体边本身单薄也放行。
    # 三书（bxgb dev_set+p52、vol03 107 页快照、vol01 206 页快照）实测 `ref_lib` 通道共 5 格
    # 变体放行、0 格字面相同：`躭→耽`（vol01，双向可信）、`彝→彞`×3（vol03，双向可信）margin
    # 0.12~0.24 全部远低于 0.70；`冶→治`（bxgb，唯一不可信）margin 0.024。加闸后前四格不变，
    # 冶→治 落人审——详见 done 单。
    # ── `variant_indirect_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 异体等价放行拦**间接路径**（2026-09-28，overview#178，缺省开）。
    #
    # `vmap.semantic` 归一只说明两个字挂到了同一个语义正字，不说明它们之间有边：
    # `𢑴→彝`（hydzd）与 `彞→彝`（twedu）各自挂到「彝」，`𢑴`/`彞` 就被判成同义，
    # 关系层里两者却**没有直接边**，是经第三个字间接连起来的（H #62 `vol04:28:3:18a`：
    # 刻「彝」形，库 top1 `𢑴`、整理本 `彞`，按 `ref_lib` 把 `𢑴` 放行、margin 0.0036）。
    # 开着时，库形与整理本字字面不同、语义相同、但关系层（`variants.json`，除
    # kSpoofingVariant/通假）**没有直接边**的——
    # - `match_ref`/`match_replace`/`match_margin`（`admission_decision` 里那几条拿
    # `vmap.semantic` 比库形与整理本的通道）撤回放行，记 doubt `variant_indirect`；
    # - `ref_lib`：不再能靠 Step6 margin 过闸（直接边的 margin 分支照旧），记
    # `ref_lib_variant` + `variant_indirect`。
    # 例外与 `_trusted_variant_edge` 同口径：人工表 `variants.tsv`、本书用字账人裁、
    # 书级 `codepoints` 认过这一对的照放。**直接边（双向、单向）行为一概不变**。
    # 实测（四庫 vol01–04 快照 + 全唐文 v006–v010 快照，见 #178 评论）：靠异体等价放行的
    # 1,321 格里间接路径 2 格，都是 `𢑴`→`彝`→`彞`，1 格存形错；其余全是直接边。
    solo_ctx_veto: float = 0.5
    """match_solo 系的上下文否决（2026-10-09，overview#450）：`context_decide.ranked` 第一名与
    放行字**语义不同**（异体码点差不算），且第一名概率 ≥ 此值，就不单独放行，记 doubt
    `solo_ctx_veto`、落人审。起因：vol05 `147:9:9` 金标士，库候选 土 0.9955／士 0.9813（纯形状），
    而 context_decide 的 ranked 是 士 0.6327／土 0.2218——系统里已有对的答案，match_solo 这条路
    不看。vol05 377 格 match_solo 里 ranked[0] 与放行字不同仅 27 格。0 = 关（旧行为，不进 dump）。"""
    # ── `context_variant_form_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # context 通道不在异体里选形（A24 2026-10-23，殿本 vol11/14/15 用 v0.5.9 重跑后逐格核）：Step6 的 margin 按语义合并算
    # （`semantic_margin`，为的是 珎/珍 不摊薄），于是 參㕘叅 三形各约 0.33、簒/篡 各 0.46 也报 margin 1.0，context 在异体里抓阄
    # （vol14 235:7:4 两版一次 㕘 一次 叅）。放行字的 `ranked` 里有另一个**语义同字、字面不同**的候选，概率 ≥
    # `context_variant_ratio` × 放行字的概率，而库形分不开它俩（放行字的库 cov 领先不到 `context_variant_lib_gap`；
    # 那个候选不在库候选里 = 分得开）→ 不放行，doubt `context_variant_form`，落人审（异体看刻形）。书级码位归一后同字的不算。
    # ── `context_variant_ratio` = 0.25（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `context_variant_lib_gap` = 0.02（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `context_lib_dissent_gap` = 0.03（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    context 通道与库形互证（A24 2026-10-23）：库 top1 与 context 字语义不同，而 context 字在库候选里落后 top1 至少这么多
    #    （或根本不在库候选里、且 top1 cov ≥ `context_lib_dissent_cov`）→ 不放行，doubt `context_lib_dissent`。
    #    `context_guard_diff` 只拦库判 diff 且 cov<0.8；vol14 的错放库判都是 unsure、cov 0.93–0.98（𣏌→相：库 𣏌 0.984／相 0.948；
    #    㳫→書：杳 0.975／書 0.933；牽→事：奉 0.937、事 不在候选）。0 = 关。
    # ── `context_lib_dissent_cov` = 0.93（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    match_ref_nm_gap: float = 0.0
    """书级（CV4 2026-12-02，脉经 1:24:11:13 干/千；缺省 0＝关、关时不进参数 dump、逐字节不变）：`match_ref` 放行的格，匹配层护栏是
    `never_match`（库首位落在形近表里），且库候选里有语义不同的第二名、cov 与首位相差 < 本值 → 不放，doubt `match_ref_nm_gap`，落人审。
    `match_ref` 的依据是「整理本字＝库首位」两路互证，可整理本错字与库的形近混淆会同错（脉经 干 .998／千 .990，图上是千，整理本写干）；
    差距这么小、护栏又已报形近，两路就不再独立。要开先用 `guji bench ab` 看四本金标书的翻转清单。"""
    ref_unsure_min_cov: float = 0.0
    """书级（CV4 2026-12-07，北行日錄 41:11:19 席→蓆、15:7:12 髮→鬚、16:16:3 圍→圉；缺省 0＝关、关时不进参数 dump、逐字节不变）：
    `match_ref`／`ref_lib` 放行的格，库判不是 `same`（verdict unsure）且首位 cov < 本值 → 不放，doubt `ref_unsure_cov`，落人审。
    这两条通道的依据是「整理本字＝库首位」两路互证，没有 cov 下限（库首位 unsure 也算）。整理本是同书异版的现代排印本、
    用字有出入（`accuracy` 未标＝low），库又薄时，库首位常是与图形近的整理本字（髮→鬚、圍→圉），两路不再独立。
    北行本书库重跑放行改字 28 格：unsure 档靠整理本放行 9 格错 3（cov .915／.946／.964），库判 same 的格 0 错；本值 0.98 能全拦、
    误拦 4 格（都只是改送审）。门槛按样本定得很松，开前用 `guji bench ab` 看金标书翻转清单。"""
    match_ref_tie_gap: float = 0.0
    """书级（CV3 2026-12-16，三国志 06 王／主、大／太、日／曰 回库抢首位；缺省 0＝关、关时不进参数 dump、逐字节不变）：`match_ref` 的库首位若不是
    整理本字，但整理本字（语义同字）的库 cov 落后首位 ≤ 本值、且两字同属形近字组登记表里一个组 → 按「库首位＝整理本字」放（evidence 照常是 match_ref）。
    依据：新回库的刻例让两个形近字都像到饱和（cov 差 0.0002–0.001），首位只是噪声；整理本字正好排第一时本来就放。推荐 0.003。"""
    variant_tie_gap: float = 1.0
    """异体对不换整理本形（CV4 2026-12-22，CV3 三史真包核对：库首位与整理本字是同一字的两种刻形，整理本通道／witness3／ref_lib 等照旧取整理本形，
    刻形丢了——后汉书 20／31、三国志 16、汉书 13／17 高把握放错）：缺省 **1.0 开**（12-24 CV4 由 0.003 改，用户 12-22「刻的是什么形状就写什么形状」、12-23「含义相同的异体字只能按字形判」，GUJI-869；
    史記 27 册 1.46%、07 册 0.69% 的放行字≠库首位且互为异体，96% 放成整理本形，CV3 12-24）；写 0 关；≥1 ＝不限分差（含整理本字不在库候选里）；旧缺省 0.003＝只拦近平分；
    小数＝只拦整理本字在候选里且 cov 落后首位 ≤ 该值的。**witness3 通道另用 `variant_tie_gap_witness3`**。缺省值不进参数 dump。
    放行字＝整理本字（对位字或坐标字）、库首位≠它且互为异体（`seed_admit_pick.is_variant_pair`：登记表 variant／注册字组 kind=variant，不含 near／文意组对）、
    库没判 same → 退待审，doubt `variant_tie`（所有通道，含 match_replace／match_ref_weak／match_margin／witness3／ref_lib／context／seal；
    不碰人裁与 group_flow；书级 `ref_carved_pairs`、`follow_ref` 里的对、书层 `codepoints` 同码的对不动）。**不依赖 `match_ref_tie_gap`／`lib_gate_near`**，对所有书生效。
    登记表外的异体对不拦（补登记后代码不用改）。【适用范围】各书翻转数见 ai-team domain/CV/CV4/异体对修复-1222.md；放→审，无审→放。"""
    variant_tie_gap_witness3: float = 1.0
    """`variant_tie_gap` 的 witness3 通道专用值（CV3 分段抽样：witness3 放整理本字的异体对，分差 ≤0.003／0.003–0.01／0.01–0.03／整理本字掉出前五各段放错都约一半）：
    缺省 1.0＝witness3 不看分差全退（含整理本字掉出候选）；其余写法同 `variant_tie_gap`。缺省值不进参数 dump。"""
    alt_select_skip_held: bool = True
    """备选切法选列比待审数时，不把收紧闸退下来的格算待审（CV4 2026-12-22）：`evidence.demoted_from.by` 是 variant_tie／iron_near_pair／ref_diff_hold，
    或 `evidence.lane_skip.why` 是 variant_emb／weak_variant／near_pair 的待审格（`seed_admit_altcut.tighten_held`）。放行率（不分行参照页）按「放行」算。
    理由：新增的只退待审闸会改变主切法的待审数，间接触发「备选少至少 2 个待审就换备选列」，造成换字或审→放（脉经1 1:48:8:13 疾→喉）；
    有了这条，收紧闸只能放→审、不会换列。缺省开、缺省值不进参数 dump。"""
    variant_lane_weak_hold: bool = True
    """按整理本放行异体对的通道（`edge_pair`、`follow_ref_variants` 路径）遇「库 unsure＋上下文 margin 不足＋replace_align」三条同时在时不放（CV4 2026-12-22，
    脉经1 1:48:8:13 金标疾、放成喉：库首位㗋 cov 0.9715 但 verdict unsure，上下文 margin 0.55 不足，整理本按替换对齐）。
    退回待审，不加新疑问码，只写 `evidence.lane_skip={lane, why:weak_variant}`。表路 `follow_ref`（书级人工表）不受影响。缺省开、缺省值不进参数 dump。"""
    ref_simp_tie_hold: bool = True
    """库首位是整理本字的**简笔俗字**时不换成整理本字（CV4 2026-12-22，康熙 03 万→萬 3 格、与→與 1 格，KX 看图确认刻的是万／与）：
    放行字＝整理本字 `ch`（对位字／坐标字／evidence.ref），库首位 `top`≠`ch` 且 `ref_s2t.tsv`（简→繁 1:1 表）里 `top`→`ch`、`ch` 自己不在表里
    （刻本通行的简体字表里不收），库判 same 或 unsure 都算 → 退待审（doubt `variant_tie`、`evidence.variant_tie.kind="simp"`）。
    与 `ref_simplified_veto` 方向相反、互不重叠：那边管「放行字＝整理本字且它是简体」，这边管「放行字是繁体、库首位是它的简笔形」。
    不碰人裁与 group_flow；书级 `ref_carved_pairs`／`follow_ref` 里的对、书层 `codepoints` 同码的对不动。缺省开（全书通用）；写 false 退回旧行为，缺省不进 dump／指纹。
    【适用范围】所有书。依据：旧包回放 6 部书 1,000 万放行格里命中约 470 格（0.005%）。"""
    ai_pin_variant_hold: bool = True
    """AI 级钉（level=ai）**按格**判同义异体：识字前 3 或整理本对位字出现钉字的登记异体伴字（`variant_partners`，本书码位表归一后同字的、
    通假／异义清单里的不算），且识字首选不是钉的字 → 退待审（doubt `variant_tie`、`evidence.ai_pin_hold`）。通假对上首选是另一字同样退。
    起因：脉经 6:14:5:2 宜是两路看图 AI 钉当人裁放行，图上像 冝（CV0 2026-12-24；用户同日：AI 只看图认字不算放行依据；同义异体只按字形判）。
    用户裁定、用户确认过的归一批次、`ai_pin_exempt_batches` 点名批次、`basis_class=用户定口径` 不动。缺省开、缺省值不进参数 dump。"""
    ai_pin_require_basis: bool = False
    """开后：AI 级钉的事件 `payload.basis_class` 不在依据六类里（文意／全书固定写法／机器测量；整理本同字要整理本字＝钉字、机器首选同字要识字首选＝钉字）
    → 退待审（doubt `ai_no_basis`）。缺省关：各书线先用统一命令补依据，补完再开。关时不进参数 dump。"""
    ai_pin_exempt_batches: str = ""
    """逗号分隔的批名：这些 AI 批次用户单独答应过，上面两条不退。缺省空、不进参数 dump。"""
    match_replace_variant_blind_hold: bool = False
    """`match_replace` 放的字有登记异体伴字、库首位却是第三个字（这对里哪一形都没认出）→ 退待审（doubt `variant_tie`、`side="blind"`）：
    同义异体只按字形判，整理本用哪个字形说明不了刻的是哪个（GUJI-869）。`variant_tie_gap`≤0 时一起关。缺省关（按格判口径：库前几名与整理本里都没出现另一形的，不当同义异体；换版丢字由 manager「保现字」门兜住），缺省值不进参数 dump。"""
    variant_tie_top_gap: float = 0.0
    """`variant_tie_gap` 的另一向（CV4 2026-12-22；缺省 0＝关，缺省值不进参数 dump）：放行字本身就是库首位，但库第二名与它互为异体、cov 只落后 ≤ 本值（库 cov 饱和，首位是噪声）→ 同样退待审，
    doubt `variant_tie`、`evidence.variant_tie.side="top"`。依据：汉书 17:133:2:8 禄／祿 cov 0.9714 对 0.9713，库首位恰好是整理本形，看图应放禄；库首位与整理本字哪个在前都是噪声。
    全唐文 40 格抽样（CV4 12-22）这一向 11 格看得清的全是库首位对——开前先按书量翻转与错率，别缺省开。"""
    hold_cols: list[str] = Field(default_factory=list)
    """书级（CV3 2026-12-16，三国志 02:20:8 整列对位落到参校本错误段落、match_ref／match_solo 照放；缺省空＝关、关时不进参数 dump、逐字节不变）：
    点名整列退回待审的名单，每项 `"册:页:列"`（如 `"02:20:8"`，册名写法同产物里的格 id；整列所有格，无论哪条通道放的）。
    放在所有遍之后、只降级不改字不放行；人裁过的格（channel／provenance=human）不拦。降下的格记 doubt `evict_review`、
    `evidence.evict_review.event="param:hold_cols"`（待审原因同撤库重审，归 seg_defect，不新增原因码）。人裁定字之后照常采信。"""
    context_lib_dissent_gap_book: float = 0.0
    """书级（CV4 2026-12-02，脉经 1:54:4:11 胃/冐；缺省 0＝关、关时不进参数 dump、逐字节不变）：覆盖常量 `context_lib_dissent_gap`（0.03）。
    库首位与 context 字语义不同、context 字在库里落后首位的差距 ≥ 本值（比 0.03 小才有意义，如 0.02）→ context 不放，doubt `context_lib_dissent`。
    脉经 冐 .989／胃 .9625 差 .026，常量 0.03 拦不到，context 把图上的 冐 放成 胃（异体看刻形，库首位才是图上的形）。"""
    ref_ctx_lib_dissent: bool = True
    """书级（CV4 2026-12-02，脉经 1:60:7:20 太/大；缺省关、关时不进参数 dump、逐字节不变）：`ref_ctx` 通道（整理本字＝文意字、库首位是别的字）
    放行前，套用 `context` 通道那条库形互证 `context_lib_dissent`（库首位与该字语义不同、该字在库里落后 ≥ gap 〔缺省 0.03，
    `context_lib_dissent_gap_book` 设了取小〕或不在候选且首位 cov ≥ 0.93）→ 不放，doubt `ref_ctx_lib_dissent`，落人审。
    脉经 大.990／太.927，整理本太＋文意太 .89 把图上的大放成太。"""
    ref_ctx_carved_gap: float = 0.0
    """书级（CV4 2026-12-04，全唐文 039:54:9:22b 刻「昵」、整理本「眤」；缺省 0＝关、关时不进参数 dump、逐字节不变）：`ref_ctx` 通道
    （整理本字＝文意字）原样放整理本字，不看库形。异体「看刻形」：整理本字 A 与库首位 B 是关系层**直接**异体边（`variants._direct_variant_edge`，
    不含形近易混／通假来源）、书层 `codepoints` 没把两者归一（归一了语义同字、走 ref_lib）、`follow_ref` 没登记这一对，且 A 在库候选里时：
    库首位 cov − A 的 cov ≥ 本值（如 0.02）→ 取 B（刻形），channel 仍 `ref_ctx`、记 `replaced_form={"from":A,"to":B,"src":"ref_ctx_carved"}`；
    差距在 (0, `ref_ctx_carved_review_gap`) 之间 → 刻形难分，不放，doubt `ref_ctx_variant_form`，落人审；A 不在库候选里（库认的是别的字）→ 不动。
    全唐文 001–060 回放见 ai-team domain/CV/A24/ref_ctx取刻形-1204/。"""
    lane_witness3_carved_gap: float = 0.0
    """书级（CV4 2026-12-04，全唐文 witness3 365 格 朢→望、遥→遙…；缺省 0＝关、关时不进参数 dump、逐字节不变）：`witness3` 补放取整理本字 A 前，
    库首位 B 与 A 是关系层直接异体边（`variant_pair` 按语义字看不见：朢/望、遥/遙 的 T1/T2 边没并进语义字）、A 在库候选里、`follow_ref` 没登记这对：
    B 的 cov − A 的 cov ≥ 本值且 B cov ≥ `ref_ctx_carved_cov` → 放 B（刻形，`lib_form.via=carved_edge`）；0 < 差 < 本值 → 不放，
    `lane_skip.why=lib_variant_edge`，落人审；其余不动。codepoints 已归一的对语义同字，走原 `variant_pair` 分支，不受影响。推荐 0.02（同 `ref_ctx_carved_gap`）。"""
    ref_ctx_carved_cov: float = 0.97
    """配合 `ref_ctx_carved_gap`：库首位 cov 须 ≥ 本值才改取刻形（只管「改取」，近平手送审不看它）（全唐文 045:88:4:6 图上是「而」、库首位「洏」只有 .932，低置信的异体边不换）。"""
    ref_ctx_carved_review_gap: float = 0.02
    """配合 `ref_ctx_carved_gap`：库首位领先整理本字不足本值（但为正）时当作难分，送审。0＝不送审。"""
    ref_carved_pairs: str = ""
    """书级刻形字对表（CV4 2026-12-05，全唐文近平手读回 233 格；缺省空＝关、关时不进参数 dump、逐字节不变）：逗号分隔，
    每项「甲乙>取」，如 `望朢>望,別别>别`。任一机器通道（人裁除外）放行的字与库首位恰是表里一对 → 取表字，不看
    `ref_ctx_carved_gap`／cov：表字＝整理本字照放，表字＝库首位按刻形放库首位（`replaced_form.src=ref_carved_pairs`；
    ref_ctx／witness3 通道内亦认）；`follow_ref` 登记的对优先于本表；没命中的格不受影响。
    只收「读回整簇方向一致、≥8 格」的对；扩表须先用 release_bench 复核（错 0、样本 ≥30）。
    全唐文 061 册起书层可用：`望朢>望,別别>别,遙遥>遥,囘回>囘,㵎澗>澗,隲騭>騭,裦襃>裦`（出处：ai-team
    domain/CV/A24/ref_ctx取刻形-1204/近平手读回分析-1205.md，001–060 读回样本；001–060 已出 v0.1 的册不重跑）。"""
    pure_meaning_pairs: tuple = ()
    """纯文意字对不自动放（2026-12-04 CV4，脉经 1:24:11:13 千→干、1:22:3:18a 干→千；缺省空＝关、不进参数 dump、逐字节不变）：
    列表里的字对（如 `("千干",)`）刻本字形分不开，只能看文意；本格整理本字或库首位属某对、另一个字在整理本字或库前三里时，
    除 `human`（人裁）外所有机器通道（match_ref／context／ref_lib／ref_ctx／铁证等）都不放，doubt `pure_meaning_pair`，落人审。"""
    context_page_end_review: bool = True
    """每页读序最后一格不走 context 通道（A24 2026-10-23）：Step5-d 对位只收两头被 equal 夹住的 replace 段，页末那一格
    没有后一段，库字与整理本不一致时就拿不到对位字，只剩 context 猜。殿本 v0.5.9 vol12／vol14：页末格放行字变率
    1.9%／1.7%，其余格 0.07%／0.05%（vol12 布→補、葬→非、戴→裁，vol14 牽→事、睦→時 都在 9:21）。命中 → doubt
    `context_page_end`，落人审（每册约 2–5 格）。根治在对位侧，另查。"""
    # ── `iron_ctx_prob` = 0.5（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `iron_ctx_gap` = 0.005（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    replace_form: str = "align"
    """`match_replace` 放行时字形（码位）取谁（2026-09-28，overview#155）：
    - `align`（缺省，旧行为）：库没下 same 断言时取整理本字；
    - `lib`：整理本字与库 top1 语义同、字面不同时，取**库 top1**（刻本字形；这条通道要求
      top1 cov ≥ 0.95，形状证据站得住）；
    - `review`：字面不同就不放行，记 doubt `replace_form`、落人审。
    起因：全唐文 v006 `match_replace` 放行「嚐」，图上是「嘗」——整理本（维基）用了
    异体，码位跟着整理本走了。只在 variant_form（本书用字账组内定形）没接手时生效。"""
    replace_form_edge_exclude: bool = True
    """`replace_form: lib` 换库形时，若库首位与整理本字这一对在本书假边表 `config/variants/edge_pair_exclude.tsv`
    里（不是异体，只是语义表连上了），不换、照整理本字（全唐文码位线 11-05：r12 试 `lib` 估约 11 格把「往」记成
    「住」等，往/住 早已在假边表）。缺省关（关时逐字节不变，不进 dump）。"""
    ref_simplified_lib: bool = False
    """书级（CV3 2026-12-02，脉经 2:9:1:5b；缺省关、关时不进参数 dump、逐字节不变）：`match_replace`／`match_ref_weak`／`match_margin` 三条通道放行的格，
    整理本字落在纯简体清单 `config/dicts/simplified_refs.txt`、且库首位候选恰是它在 variants 映射表里的语义正字时，放库字，不放整理本混入的简体
    （数→數、蛰→蟄、禄→祿）。就是 v1 `seeding.ref_admit_char` 的规则；v2 选字不经它，所以清单（#2475）对 v2 一直没用，这个开关把它接上。
    `replace_form: lib` 只管 `match_replace` 且不看清单，两者互不替代；开关与它并开时本规则后跑，只改整理本字在清单里的格。
    形式上只作用于整理本参校字（`align_char`）；库首位就是简体本身（底本真刻简俗写）、库首位是别的字时不动。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】三条通道放库字不放整理本混入的简体；只脉经 2:9:1:5b 一例，且 12-21 b4c5c26 ref_script 已对所有书统一简转繁、ref_simplified_veto 缺省开，本开关大概率已被取代，待脉经回放后删"""
    ref_simplified_veto: bool = True
    """简体字闸（CV4 2026-12-17，CV0 定修法；脉经 2:29:2:13a／4:36:11:4b 参校简体「实」进文本，GM2 全库扫出 186 格明显简体）：缺省**开**
    （关＝旧行为；缺省开时不进参数 dump）。所有通道共用的最后一道（`_ref_simplified_pass`，排在各放行通道之后）：已放行、非人裁、放行字就是整理本字
    （现役对位或坐标对位）的格，若放行字是**强简体字**——`config/dicts/simplified_strong.txt`（126 字：现代简体、刻本不刻这个形；**只认清单**，不泛用 simp_pairs，
    宫／虚／横 这类字典互为异体的字照录参校本异体；况 强 决 冲 种 等刻本通行俗写不在清单；与 A23 的 simplified_refs.txt 分开）：
    - 库首位就是这个字本身（不论判 same 与否；字形库被 auto_backfill 回填污染，same 靠不住，汉书 17:118:6:8a 奂、35:45:5:1 惨）→ 退回待审，刻形本就是简俗写的格（脉经 粮／热）也送审让人看图认；
    - 库首位恰是它的繁体（simp_pairs 或 variants 语义正字）且库没判 diff → 换成库首位繁体、保持放行（`evidence.ref_simplified.via=lib_swap`）；
    - 其余（库首位不是对应繁体、库判 diff、库首位就是它自己但没判 same——字形库被回填污染）→ 退回待审、不改字
      （待审原因 R05 `ref_simplified`，doubt `ref_simplified`，`evidence.ref_simplified.via=list|lib_diff`）。
    与 `ref_simplified_lib`（缺省关，只管 match_replace／match_ref_weak／match_margin 三通道）、`follow_ref_skip_simplified`（缺省关，只管异体对路径）并存、互不依赖；
    本闸覆盖 match_ref／rare_ref／follow_ref／edge_pair／context／coord 等所有通道。书若本来就是简体字录文，书层写 `false`。"""
    flat_bar_veto: bool = True
    """扁条闸（CV4 2026-12-21，字貫册3 单横错放：机器放行 197 格一／二／丁，AI 整列复核判 63 格不是字——框顶线、列端扁条、书名框顶边；用户令「修复要对所有书生效」）：
    缺省**开**（关写 `false`；缺省不进参数 dump）。已放行、非人裁、放行字是 一二三丁 且字框形状像框线残段的格退回待审（`_flat_bar_pass`，在字框几何闸之后）：
    框高 <0.10×本侧格高中位数（thin）、本侧列端且 <0.15×（lane_end）、宽 <0.6×格宽中位数（narrow）、宽高比 >9（long_bar）；本侧不足 4 格不判。
    判据全是相对比值，不分书（另有 `thick_bar`：文意通道放行、无整理本字、宽高比 >2.5 且墨比 ≥0.4 的黑条，2026-12-22，001 页下缘黑条被放成「一」）。待审原因归 seg_defect（细分 frame_residue），疑问码 `flat_bar`。回放与误拦数见 `doc/4-定字/扁条闸.md`。"""
    lone_yi_juan: bool = True
    """孤立「一」放行（CV4 2026-12-25，CV0 转 SGW：全上古文 001 目录页印刷「一」153 格被判 seg_defect／clipped）：缺省**开**（关写 `false`；缺省不进参数 dump）。
    未放行、机器读「一」的正文整格，字框是孤立扁条（宽高比 ≥2.5、墨比 <0.4、扁条闸不判）、库 cov ≥0.99、疑问只有库 unsure／上下文 margin 不足／形近护栏、
    **本列下一格读「卷」**、上一格是正常字框（不是扁条／碎片）→ 放行（通道 `lone_yi`），再照常过后面的降级闸（过小框闸对本通道不判）。
    框形、框距、像素留白分不开「真一」与「别字的一笔」，分得开的是上下文。001 回放 101 格逐格对图全是整字「一」。详见 `doc/4-定字/孤立一放行.md`。"""
    near_agree_veto: bool = True
    """3b 近字组量形冲突闸（CV4 2026-12-22，CV3 核 001 换字形库 g13→g14 的存疑格）：缺省**开**（关写 `false`；缺省不进参数 dump）。已放行、非人裁的格，
    放行字在 `near_agree_groups` 的 3b 近字组候选里，而该组量形解法 `near_agree_solvers`（上下横长比 bars）的 `agree` 结论是同组另一个字（语义不同，异体不算）
    → 退回待审（`near_agree_pass`；疑问码 `near_agree_conflict`，待审原因落 near_form_guard）。依据：001 g14 放行格里 3b 结论与放行字冲突 12 格，看图只有
    166:1:7（图是士、放成土，bars 士 0.17）真错，134:11:12 是切并的格（不归本闸）；其余是 3b 的 ids／ss_bars 解法说错（土、十 放对）。13 个包（001/002/004、康熙03、
    后汉书01/05、汉书13/23、脉经2–6）按「bars 量形解法」只命中 166:1:7 一格，其余 0。不认 ids 解法（冲突 400 余格几乎全是 3b 错或异体）。只认主切法列；人裁不动；只收紧。"""
    near_agree_groups: tuple[str, ...] = ("ts",)
    """`near_agree_veto` 管的 3b 近字组 id（缺省 ts＝土士；只有证据支持的组才进表，未列的组不判，日曰、未末、己已巳这类只走文意的组不在其内）。"""
    near_agree_solvers: tuple[str, ...] = ("bars",)
    """`near_agree_veto` 认的 3b 量形解法名（缺省 bars；`ids` 不认）。"""
    admit_rules: dict = Field(default_factory=dict)
    """证据计分规则表覆盖（CV0 2026-12-23）：`{遍名或风险标记: "hold"|"pass"}`，盖过 `steps/admit_rules.RISKS`；人裁类（LOCKED）写了也不认。
    缺省空＝按表（不进参数 dump）。回放量翻转时用来开关一条规则，如 `{"ref_only_form": "pass"}`＝不拦。"""
    ctx_oppose: bool = True
    """语料上下文（`context_layered`）强烈反对放行字、两字字形分又几乎打平的格退回待审（2026-12-24，用户选「记录和拦错一起上」）。
    缺省**开**（v0.12.44 起，用户 2026-12-25 在决定卡上选「带上，拦错也打开」）；书层写 `char_decide: {ctx_oppose: false}` 可关。见 `doc/4-定字/上下文意见.md`。
    只放→审，不改字，不动人裁；门槛在 `admit_risks.CTX_OPPOSE_P`／`CTX_OPPOSE_GAP`。`context_layered` 没跑就什么都不拦。"""
    pair_clf_oppose: bool = False
    """3b 终判档反对放行字的格退回待审（CV4 2026-12-25，全唐文 272 误字格；CV0 令做成开关、**缺省关**）：任何非人裁通道放的字，
    `glyph_match.stage.pair` 对这字所在的一对有终判档（tier≥3）证据、倾向另一字 → 不放。只放→审，不改字，不动人裁。"""
    no_exemplar: bool = False
    """放行字本书字形库没有刻例、库首位（把握 ≥0.90）又是另一字的格退回待审（CV4 2026-12-25，CV0 12-25 定；**缺省关**）。
    只放→审，不改字，不动人裁；字形库读不到就什么都不拦。"""
    no_exemplar_absent_cov: float = 0.0
    """`no_exemplar` 的「候选缺席」支（CV4 2026-12-25；**缺省 0＝关**）：>0 时，放行字不在 3a 候选里、库首位（把握 ≥ 这个值）是另一字的格也退回待审，
    不看刻例数（候选只有前几名，真回放里御／葈就是有刻例也排不进）。只放→审，不改字，不动人裁。"""
    tie_pairs: list[dict] = Field(default_factory=list)
    """本书「分不开字对」表（CV4 2026-12-23，CV0 定；离线脚本 ai-team domain/CV/CV4/分不开字对表-1223/tie_pairs.py 产 candidate，人定 active 才写这里）：
    `[{a: 㑹, b: 會, basis: …, note: 日期＋依据}, …]`，只列 active。命中（放行字＝整理本字＝库首位、次位是对手形、分差<0.02、看整理本的通道）退待审，
    疑问码 `lib_tie_pair`（admit_risks.tie_pair_pass，走证据计分规则表）。人裁、种子格、已出版放行格不动。缺省空＝不进参数 dump／指纹，行为不变。"""
    alt_noref_hold: bool = True
    """备选列无对位字闸（CV4 2026-12-22，脉经备选列放行格看图；用户令「修复要对所有书生效」）：缺省**开**（关写 `false`；缺省不进参数 dump）。
    选定的备选列（`PageAdmit.alt_cols`）里，已放行、非人裁、走不看整理本的通道（iron／match_solo／coord_fallback／group_flow／context）的格，
    备选那份对位在这一格没有对位字（文字对位、坐标对位都没有）→ 退回待审（`alt_noref_pass`；待审原因归 seg_defect，疑问码 `seg_defect`，
    `evidence.seg_kind=alt_noref`）。成因：备选劈字后 difflib 局部错位，邻格没对位字，只剩这些通道在放。人裁不动；没有参照的页不判。"""
    iron_near_pair_gate: bool = True
    """铁证近形对近平手闸（CV4 2026-12-22，康熙03 正／止 43:1:17a·37:2:19a、氐／氏 39:5:9a、本／木 51:2:6b 四格错放；协调者 12-22 定缺省开、对所有书生效）：
    缺省**开**（关写 `false`；四个参数缺省都不进 dump／指纹）。已放行、通道 `iron`、非人裁的格，放行字与库候选里的近形对伴字（`iron_near_pair_pairs`）cov 差
    < `iron_near_pair_gap` 且整理本对位字不是放行字 → 退回待审（`_iron_near_pair_pass`，排在各放行通道之后；待审原因归 near_form_guard，疑问码 `iron_near_pair`）。
    只收紧：放→审，不改字、不放行新格。形能分的对（大太、千干）不在清单。抽样与回放数见 ai-team `domain/CV/CV4/康熙03-v0.12.11新放行核查-2026-12-22/`。"""
    near_pair_noref_hold: bool = True
    """差一横字对无参照闸（CV4 2026-12-22，CV3 15:31Z 量数；CV0 18:44Z 定**只管 iron**、缺省开、全书）：已放行、**通道 iron**、非人裁、放行字属 `iron_near_pair_pairs`（氏氐、木本、正止、末未）
    且这格没有整理本对位字的格退回待审（`_near_pair_noref_pass`，排在 `iron_near_pair_gate` 之后；疑问码 `iron_near_pair`、`evidence.iron_near_pair.noref=true`，原因沿用 near_form_guard，没有新原因码）。
    起因：康熙宋体细横被入库清边吃掉，库里正／氐／本当主，iron 无整理本时放错：康熙03/04 iron 命中 14 格原图＋文意核全是错放；context／match_solo 命中 9 格全放对，故不管。根因在入库清边：`normalize.remove_edge_specks` 规则2（细线）会删细横（量级约 1.7%）、row_segment 格上沿压低 2–4px 把横留在框外（CV2 `刻例图丢细横-2026-12-22`）；那两处改好后须重量一次这道闸还需不需要。缺省不进参数 dump，写 false 关。"""
    iron_near_pair_gap: float = 0.005
    """`iron_near_pair_gate` 的 cov 差门槛：放行字比伴字高不到这个值（含伴字更高）就算近平手。"""
    iron_near_pair_pairs: tuple[str, ...] = ("氏氐", "木本", "正止", "末未")
    """`iron_near_pair_gate` 的字对（每项两个字，无序）：只放形分不开的对。协调者 12-22 06:53 定先开这四对；日曰、予子 看现行代码重放（iron 是否还放行）再定，
    己已巳不进（CV0 定：仍走大模型按文意，闸不改成看图判）。"""
    iron_near_pair_ctx_margin: float = 0.10
    """`iron_near_pair_gate` 的文意放回门槛：4b context_decide 这格排第一的字就是放行字、且 margin ≥ 它 → 文意站放行字这边，不拦。"""
    iron_pair_gap: float = 0.0
    """`iron_near_pair_gate` 的推广（CV4 2026-12-22，脉经1 第十二～十五 四格十被 iron 放成干；缺省 0＝关，写 0.01 开（实测不开：见下）；缺省值不进参数 dump／指纹）：
    不限 `iron_near_pair_pairs` 字对表——已放行、通道 iron、非人裁的格，候选里任何另一字 cov ≥0.99（铁证「两个人裁字都像」路径，靠成对判别二选一）且与放行字 cov 差
    < 本值，同样判：整理本对位字≠放行字、文意不站放行字 → 退回待审（疑问码 `iron_near_pair`、原因 near_form_guard，`evidence.iron_near_pair.any=True`）。己已巳不进（归文意）。只收紧。
    **缺省关的依据**：全唐文 061/040/099/067、汉书10、脉经 v3 离线重放 18 格新增转审，看图的 11 格（千干 8、文丈、天夭、大太）全是放对的，0 格是错放——没有收益证据、只有待审量成本；
    脉经 十→干 那 4 格已由下面的序数位闸拦住（不需要本通道）。有错放证据再按对开。"""
    iron_ordinal_hold: bool = True
    """序数位闸（CV4 2026-12-22，同上；缺省开、写 false 关；缺省值不进 dump）：iron 放行字是 干／千，同列前一格是 第／卷 →（「第十」「卷十」固定搭配，十／干千 形近）
    退回待审（疑问码 `iron_near_pair`，`evidence.iron_near_pair.ordinal=True`）。不看整理本、不看文意：序数位上不靠字形放干千。
    补（12-22 协调者令）：放行字是 干，且同列紧邻（跳过夹注格）前一格或后一格是 一至九（「二十三」「三十」的十被放成干；全唐文 040:203:4:13、099:96:7:17 原图是千，放成了干）→ 同样退回待审。千不进这条（「三千」「千二百」是对的），千只看 第／卷。"""
    group_flow_variant_weak_margin: float = 0.10
    """字组放行的异体弱证据闸（CV4 2026-12-22，脉经1 1:5:6:12 原图刻「敘」被 group_flow 放成「叙」，ids 解分差仅 0.044；缺省 0.10＝开、对所有书生效，写 0 关；缺省值不进参数 dump／指纹）：
    `group_flow` 放行的格，放行字在组里另有登记异体伴字、整理本对位字≠放行字、且撑放行字的解法 margin 全 <本值 → 退回待审（疑问码 `iron_near_pair`，`evidence.iron_near_pair.weak_group=True`）。只收紧。"""
    ref_conv_hold: bool = True
    """转繁整理本的字要有第二路证据（CV4 2026-12-23，用户 12-22「不区分简繁、按形近字组、刻什么形写什么形」；缺省**开**，缺省不进参数 dump，写 false 才进）。
    只管**转繁转出来的字位**（对位产物 `AlignRec.conv`，册配置 `references[].script` 开了转繁才有；没转繁的册、没转过的位整套不动）：转繁只让简体整理本能和图上的格对上（对位），
    转出来的字不能单独决定写哪个字形。已放行、非人裁、放行字就是整理本字、而字形库首位不是它（没有字形这一路证据），且通道不是 `rare_ref`（5-b 首位＝整理本字才放）——
    退回待审（doubt `ref_simplified`，`evidence.ref_simplified.via="conv"`）。`match_ref`（库首位＝整理本字）、`match_replace`（取库形）、`group_flow` 等取库／组形的通道不受影响。"""
    ref_simplified_veto_chars: tuple[str, ...] = ()
    """`ref_simplified_veto` 的书级追加字（CV4 2026-12-17，MJ 脉经 2:28:8:4a 参校简体「万」被 match_margin 照录、原图萬）：缺省空＝只用强简体清单、空时不进参数 dump。
    万 这类在别的书刻本里常见（殿本等）的字不能进全局清单——进了会把真刻万的格全送审，所以只在参校本是简体语料、本书刻本不用这个字形的书层里加。
    每项须是单字。"""
    ref_error_table: dict[str, str] = Field(default_factory=dict)
    """书级词条字表（CV4 2026-12-02；缺省空＝不生效、空时不进参数 dump、逐字节不变）：整理本系统性错字 → 真字，如全唐文 `{矒: 髠}`
    （整理本把 髠 U+9AE0 写成 矒；注意不是整理本原有的 髡 U+9AE1）。**只拦表里的字**：本格已放行、非人裁、放行字是表里的错字、
    且这字来自整理本（现役／坐标对位的整理本字就是它）时——库首位已是表里的真字 → 改放真字（`evidence.ref_error_table.via=lib`）；
    库 same 且首位就是错字 → 图证认它，不动；其余退回待审（doubt `ref_error_table`，`evidence.ref_error_table.via=none`）。
    作用在 char_decide（seed_admit）后处理最后一遍，排在人裁绑丢闸之前；3a／3b 及以上不变，char_decide 起过期，只含开表的册。
    表由用户人裁批次定，一字一条；键与值都须是单字。**缺省只送审、不改字**（见 `ref_error_table_autofix`）。"""
    ref_error_table_autofix: bool = False
    """`ref_error_table` 的子开关（CV0 2026-12-02 定，缺省关、关时不进参数 dump）：关＝表内错字一律只送审（doubt `ref_error_table`），
    不自动改真字；书层显式打开后，库首位已是表里真字的格才改放真字（`evidence.ref_error_table.via=lib`）。库 same 认错字本身的格两种都不动。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】自动改字（表内错字→真字）：CV0 12-02 定缺省关、书层显式打开"""
    @field_validator("ref_error_table")
    @classmethod
    def _ref_error_table_one_char(cls, v):
        bad = [k for k, t in v.items() if len(k) != 1 or len(t) != 1 or k == t]
        if bad:
            raise ValueError(f"ref_error_table 键值须是互不相同的单字：{bad}")
        return v
    ref_lib_coord_dissent: bool = True
    """`ref_lib` 放行前看坐标对位：坐标对位给了实字、与现役对位字语义不同时，不放行，记 doubt
    `ref_lib_coord_dissent`（硬疑问，补放通道不再按现役字放回）、落人审（全唐文 r11 11-05：去借库后本书库缺
    麒／褚／俘 刻例，库首位落到 麟／諸／俾，现役对位跟着错位成 equal，ref_lib 照放；坐标对位是对的。r11 ref_lib
    226 格里有坐标对位的 14 格、两边不一致 9 格，看图 7 格坐标对、2 格现役对）。缺省开（2026-11-25 CV4 起缺省改成三本主力书都设的值，Sheldon 11-24 定；参数 dump 仍按旧缺省去键，设了旧值或没设而用新缺省的册指纹分别照旧／改变）；关时逐字节同旧行为、不进 dump。"""
    ref_hint_dissent: bool = True
    """正文格有 `align_ref.ref_hint`（coord_dp 配出但没字形证据、不进 coord 的整理本字）、参校类通道（match_ref／ref_lib／ref_ctx）放的字与它语义不同时
    不放行，记 doubt `ref_hint_dissent`（汉书 28:104:3:15 跼→躅、29:96:8:15 筐篋互换；2026-12-15 CV3）。ref_hint 只在 `align_ref.coord_ref_hint` 开着时有；
    夹注半格不查。写 false 回旧行为。"""
    context_hint_dissent: bool = True
    """`context`（4b 文意）通道放行的字与 `align_ref.ref_hint`（含 `gap_hint` 按位置给的参校字，两侧实锚、格数＝参校字数）语义不同时不放行，记 doubt `ref_hint_dissent`
    （全上古文 001 的 38 个 S01 页里，文意通道放行、且有 gap_hint 提示而二者不一致的 12 格，看图 10 格放错——又／反、立／泣、竹／財、吳／誤、么／公、赴／越、手／年、十／北、言／譜；
    余 2 格存疑；脉经 4 全册同类 2 格（子／仁、作／逆）放对、参校异文，改送人审）。含夹注半格（001 的错放集中在夹注）。**缺省开**（2026-12-22，CV4）：没写或写 true 的册参数哈希不变，写 false 回旧行为。
    只收紧：放→审，不增加放行。"""
    solo_coord_dissent: bool = True
    """match_solo 系放行前看坐标对位（同 `ref_lib_coord_dissent` 的判据，GUJI-750）：坐标对位给了实字、与放行字
    （库 same 取库字，否则库候选 top1）语义不同，不单独放行，记 doubt `solo_coord_dissent`（硬疑问，补放通道不再放回）、
    落人审。缺省开（2026-11-27 CV4：殿本 large 基线 撫→廵、鶴→號 两格放错字，开后拦入人审；关时逐字节同旧行为）。起因：史记 r49 十册 match_solo 系放行 68 格里，坐标对位字≠放行字 16 格，看图 6 格坐标对（槨→以、陪→倍、
    毒→毐 ×2、理→里、旱→早）、4 格放行对（二→三 ×2、一→二 ×2：数字处坐标对位常漂）、5 格误报（坐标字是私用码／异体）、1 格不确定。
    故豁免：坐标字不是汉字（私用码、占位）、两边都是数字、语义同字（异体）。"""
    note_lexicon_lib_form: bool = True
    """note_lexicon 通道放行的字：库首位与短语字语义同、字面不同时，取库首位的形（刻形），不取短语写的形。
    起因：殿本 large 基线 𨽾→𨽻 6 格（vol02:134、vol04:16/46/48/58/81 的夹注），库首位 𨽾 cov 0.97–0.98，短语表写 𨽻，
    Sheldon 11-24 复核金标是 𨽾。缺省开（2026-11-27 CV4）；关时逐字节同旧行为、不进指纹。"""
    solo_self_exemplar: bool = True
    """match_solo 系放行前看库判 same 的刻例（matched_id）在哪：就在本页本列（册／页／列同、格号不论；册段 `vol01`／`01` 写法不同按数值比）→ 不放行，记 doubt
    `solo_self_exemplar` 落人审。起因：殿本 vol01:88:6:9b 管→總、vol02:150:3:14 鶴→號，刻例都在本页本列相邻格（刻例是格号重编前自己存进库的，
    图与标可能对不上）。**缺省开**（2026-12-21 CV4，用户令「修复要在所有书里生效」）：11-27 缺省关是因为脉经目录页 17 格被误送审；
    2026-12-21 在 dev 上重放，脉经第 1 册 solo 通道放行 376 格、同列刻例 0 格；殿本 vol01 solo 放行 19 格、同列刻例 8 格（7 对 1 错，
    错的就是 88:6:9b）。同时修了 `_same_column_exemplar` 的册段比对 bug（格号 `01:88:…` 对不上刻例 `vol01:88:…`，此前开了也不触发）。
    写 false 的册仍可关；缺省值不进参数指纹（同 agree_as_unsure）。"""
    human_lib_cell_check: bool = True
    """字形库里的人裁刻例当作「本格人裁」前，核对库里存的那张图（instances.patch_png）与现格字块是同一格：对不上（elastic 相似度 < `human_lib_cell_sim`）
    就不当本格人裁，只当普通刻例参与匹配；查不了（缺字块／库里没图）照旧。起因（CV4 2026-12-22，SJ／ZM 看图）：殿本01:87:5:2 图是「閶」、库刻例「八」是重切前邻格的旧图旧标，
    却被当本格人裁一票定案；史記03 164／39／94 页 9 格同因。**缺省开、对所有书生效**（只收紧不放宽）；写 false 回旧行为。"""
    human_lib_cell_sim: float = 0.9
    """配 `human_lib_cell_check`：相似度低于它算「库里那张图不是这一格」。同 `feedback.bindings.SIM_OK`（0.90）。全唐文004 五页本册库人裁刻例 31 个：28 个 ≥0.95（其中 25 个 1.0＝同一张图），1 个 0.78（175:7:9，库字「刺」是 7:7 的，被绑定表顺移到 7:9，实为「鄭」）。"""
    ledger_fingerprint: str = ""        # 自动填：账本变了产物过期
    variants_fingerprint: str = ""      # 自动填：语义表（auto + 手工）变了产物过期
    variant_graph_fingerprint: str = ""
    """自动填：关系层 `config/variants/variants.json` 变了本步要重跑——`ref_lib_variant_guard`
    的双向判据直接读它（`open_guji_cv.variants.regulars_of`），此前 `variants_fingerprint`
    只盯 `variants.auto.tsv`/`variants.tsv` 派生表，盯不到关系层本身的改动。"""
    exclusions_fingerprint: str = ""    # 自动填：名单变了产物过期
    rare_ref: bool = True    # 2026-10-24 sheldon 定缺省开（殿本 vol02–20 原本逐册开着）
    """规则 A「5-b × 整理本」放行通道 `rare_ref`（2026-10-02，D3 道 overview#349），2026-10-24 起缺省开。

    给**走完所有现行通道仍待审**的格补一次机会：整理本是 `replace` 段、有整理本字，而 5-b
    （`rare_candidates`，字体模板 emb/CNN，与整理本互相独立）首位**逐字**等于整理本字 → 放行，
    字 = 整理本字，`channel`/`provenance` = `rare_ref`。动机：新册字形库冷启动时整理本字不在库
    候选里，库 unsure 一片，而 5-b 首位就是整理本字（vol02/03 人裁 560 格命中、字形全对 558）。

    硬条件（缺一不放）：整理本字不是己已巳；格上没有 `occluded`／`excluded`／`near_form`／
    `context_blank_cell`／`form_open`／`approx_exemplar` 疑问，库匹配无护栏（`never_match`／`conflict`）；
    库没有 `verdict=same` 认成别的字；库首位不是整理本字的异体（`variants.are_variants`；
    注意这条**只拦不放**——「异体就取库形」实测 75 格只对 11，别用）。
    只会把待审挪到放行，不改任何已放行格；人裁位不经这里。evidence 记 `rare_ref={rare, ref, lib, cov}`。
    关着时不读 5-b、不进参数哈希，产物逐字节不变。书 yaml `params: {seed_admit: {rare_ref: true}}` 打开。"""
    # ── `rare_ref_coord`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 规则 A 补坐标对位（2026-10-21，M7「无把握与无对位格」，缺省开；只在 `rare_ref` 开着时起作用）。
    #
    # 现役对位（`align_ref.chars`）里**没有**这一格时（difflib 没配上，或被库证据闸 `lib_gate` 拿掉），
    # 用坐标对位字（`align_ref.coord`）当整理本字再走一遍规则 A：5-b 首位逐字等于坐标对位字 → 放行，
    # 字 = 坐标对位字，evidence `rare_ref.via = "coord"`。殿本 vol04–10（cv0.5.4、语料 12）送审 1,255 格里
    # 约 600 格没有现役对位，其中约 30 格（过完下面的护栏）坐标对位字与 5-b 首位一致却没有任何通道接（多是库里没有的字：
    # 䕶、謫、褣、闕…，库首位只是长得像的常用字）。离线对照：同一规则落在已由别的通道放行的格上，
    # 与放行字一致 311/319，不一致的 8 格全是 `context` 通道放的。排在审路（`_review_lanes_pass`）
    # 之后跑，`coord_fallback` 已接走的格（回放里 179 格，字全同）不改通道。
    #
    # 比现役对位那支多四道护栏（坐标对位比 difflib 对位粗）：坐标对位字是 〓（逐列本的生僻字占位）或空格不放；
    # 库首位覆盖度 < 0.90 不放（`_RARE_REF_COORD_MIN_COV`）；
    # 坐标对位字或库首位落在任一字组（`groups.registry`）里不放（归字组流程判）；库前
    # `lane_variant_topk` 名候选里有坐标对位字的异体不放（同 `lane_variant_guard`，免得把刻本异体改成通用字）。
    # 整页没锚上（现役对位整页为空）时不用坐标对位。关着（或 `rare_ref` 关着）时不进参数哈希。
    rare_ref_coord_min_cov: float = 0.90
    """`rare_ref_coord` 那支的库首位覆盖度下限（原模块常量 `_RARE_REF_COORD_MIN_COV`，2026-11-06 A24 改书级参数）。
    缺省 0.90＝老行为，不进 dump，产物指纹不变；各书自己试（L01 深挖：殿本 5b 首位命中的格里 cov 0.85–0.90 的约 18 格被它挡下，
    放低前先做金标、留出 0 错）。"""
    rare_ref_coord_group_top: bool = False
    """规则 A 坐标对位那支：库首位是字组成员、坐标对位字**不在**任何字组时也放（2026-11-06 A24 L05 深挖，书级，缺省关、关时不进参数 dump）。
    缺省行为「坐标对位字或库首位落在任一字组里都不放」把一类格一起拦了：糊墨格库首位是 刪／冊／衛／王… 这类吸引子字
    （它们是字组成员），而整理本字（坐标对位字）与 5-b 首位一致、不在组里。组里的字之间要分的是组员，这时整理本字不是组员，
    字组流程没有可判的事。开了只放宽库首位在组里这一条，**坐标对位字在组里仍不放**。放前先做金标、留出 0 错（殿本 L05 17 格里 15 格库首位在组、整理本字不在，看图全对）。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：5-b 当证人放整理本字；殿本 L02 线 274/286 与图一致（有错），未达零错"""
    # ── `rare_ref_nf`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 规则 A 坐标对位那支放宽 `near_form` 疑问（2026-10-28，A24「复盘形近护栏 N 类」，缺省开；只在 `rare_ref_coord` 开着时起作用）。
    #
    # `near_form` 只是「库前三名候选里有形近家族的字」，整理本字在库里没有（或只有 ≤2 条刻例）时，那几个候选只是
    # 库里最像的邻居、不是真对手，却把 5-b 首位＝坐标对位字的格整个拦下（N 类 536 格里 174 格如此）。
    # 放宽的条件（缺一不放）：坐标对位字是 BMP 字（扩展 B 以上稀有字 5-b 不可靠，金标里错放的几乎全是它们）；
    # 坐标对位字在库里的刻例数 ≤ `rare_ref_nf_max_n`（库对这个字没有判力）；库候选里除该字外**没有** cov ≥ `rare_ref_nf_cov`
    # 的对手（强对手说明库有把握认成别的字）；候选里 cov ≥ 0.80 的字不是它的异体（`are_variants`）。
    # 护栏 `never_match`／`conflict`、`occluded`／`excluded` 等其余硬条件照旧。金标（5,980 条人裁格）回放：
    # 坐标对位×BMP 字×本规则 83 格 0 错。关着时不进参数哈希。
    # ── `rare_ref_nf_max_n` = 2（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `rare_ref_nf_cov` = 0.96（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    rare_ref_sparse: bool = False
    """规则 A 少刻例支「5-b 当证人」（2026-11-06，A23 L02 深挖，sheldon 11-06 同意；缺省关，关时逐字节不变、不进 dump）。

    待审单 L02「刻例太少·不一致」的格几乎都是整理本字对、机器字错：整理本字在本书库里只有 0～2 个刻例，库首位只能在
    库里有的字里乱挑（殿本 11-06 ★main 361 格，线上单 286 格逐格看图 274 格整理本字与图一致；ai-team
    `domain/CV/质检/待审原因深挖/L02-刻例太少不一致.md`）。规则 A 两支都放不了它们：现役对位那支要 replace 段，
    坐标对位那支要整页有锚、库首位 cov ≥ 0.90（库里没这个字时 cov 本来就低）。这一支给**仍待审**的格再补一次：

    整理本字（现役对位，没有就用坐标对位）在本书库里刻例 ≤ `rare_ref_sparse_max_n`；5-b 首位是整理本字
    （`rare_ref_sparse_variant` 开时，整理本字是扩展 B 以上罕用码位、5-b 首位是它的异体也算——文淵閣本用罕用码位记的
    异体，字体里常只有通行字，如 𮪍／騎）；5-b 首位领先「同来源、组外」最好候选 ≥ `rare_ref_sparse_lead`
    （分数只跟同一来源比，不同来源量纲不同）→ 放行，字＝整理本字，`channel`＝`rare_ref`，evidence
    `rare_ref.via = "sparse"`、带 `lead`、`n_lib`。护栏同规则 A：硬疑问（`_hard_blocked`）、库 same 认成别的字、
    整理本字或库首位在字组里、己已巳、〓 占位、非汉字都不放；人裁位不碰。只升不降。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：5-b 当证人放整理本字；殿本 L02 线 274/286 与图一致（有错），未达零错"""
    # ── `rare_ref_sparse_max_n` = 2（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `rare_ref_sparse_lead` = 0.02（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `rare_ref_sparse_variant`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    char_track_min: int = 5
    """字史通道 `char_track`（2026-12-15，见 doc/4-定字/字史放行.md）：字在本书字史表里「机器首选＝人裁」次数下限。通道对所有书生效，
    但只有本书有字史表 `config/char_track/<书>.json` 才运行；没有表＝整遍不运行、逐字节不变；缺省值不进参数 dump。"""
    char_track_cov: float = 0.95
    """字史通道的库首位分数下限（同上）。"""
    solo_5b_cov: float | None = None
    """无参照页「库首位＋5-b 作证」放行（2026-11-08，全唐文总目／姓氏韵编 001/002，形近字线与 A24 定口径；书级，缺省关，
    `None`＝关、关时逐字节不变、三个键都不进 dump）。

    没有整理本可对的页（总目、韵编多是人名，文意帮不上），`match_solo` 只认 cov ≥ `solo_cov`（0.99），0.98～0.99 的格
    全进待审。这一支给**仍待审**、整格**没有任何整理本对位**（现役与坐标都没有）的格再补一次：库首位 cov ≥ `solo_5b_cov`；
    领先「语义不同」（不是同字也不是直接异体）的最好候选 ≥ `solo_5b_gap`；库首位在本书库里刻例 ≥ `solo_5b_min_n`；
    5-b 首位就是库首位（或其直接异体）→ 放库首位，`channel`＝`match_solo_5b`，evidence `solo_5b`（cov、gap、n_lib、5-b 首位）。
    护栏：硬疑问（`_hard_blocked`，含 near_form／护栏:*）、guard 非空、库首位或第二名属手工形近表、库首位在任一字组里、
    己已巳、〓、非汉字都不放；人裁位不碰。只升不降。
    依据（front1 包 001/002，cov≥0.98 去形近／护栏／字组后 4,026 格，看图 Paddle 不同意 93＋同意随机 350＋5-b 不同意 18）：
    只看 cov 错 36（丸 34＝刻「九」、库 丸 仅 2 例；主→王 1；古→右 1），加 5-b 作证后 0；
    0.98／0.01／3 档 001 放约 2,700 格。"""
    # ── `solo_5b_gap` = 0.01（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    solo_5b_min_n: int = 3
    """库首位在本书库里刻例下限（`solo_5b_cov` 开时用）。PR4 收常量后 11-24 恢复成参数：脉经序页、牒文页经 `no_ref_params` 要设 1（刻例少）。"""
    solo_5b_same_cov: float | None = None
    """`solo_5b_cov` 开着时，库匹配已判 same（`verdict="same"`、判的字就是库首位，多为 consensus 多刻例同意）的格，
    cov 门槛降到这个值（2026-11-08，全唐文 002／003 姓氏韻編，形近字线；书级，缺省关，`None`＝关、不进 dump）。
    其余条件（5-b 作证、领先、可信刻例数、形近表／字组／硬疑问）照 `solo_5b_cov`。依据：front4 002／003 待审里
    cov 0.95–0.98、库判 same、5-b 同意、过其余条件的 1,703 格（张劉德崔孫鄭…442 种字）按字排图看，未见错放（1 格 費 存疑）。"""
    solo_5b_scope: Literal["any", "no_ref"] = "any"
    """`solo_5b_cov` 开着时放哪些格（2026-11-26，Sheldon 定参校本属性：无参照放行只在无参照页，CV0）。

    - `any`（缺省，旧行为）：整格没有任何整理本对位的格都算，不管在哪一页；
    - `no_ref`：只放①无参照页上的格——册配置 `reference_profile` 声明 `kind: none` 的页，或 `page_kinds.no_ref`
      （`no_ref_pages`）的页；②有参校本的页上，坐标对位说参校本这一位是缺字（〓、图位，`GAP_CHARS`）的格。
      有参校本的页上「一个对位字都没拿到」的格多是对位或切分出了事，只靠字形库放更险，留待审。
      全唐文 main 包 8 册实数：none 页 7,513 格不变；有参校本页上 94 格（约 0.06%）改回待审（其中参校本标缺字的仍放）。
    缺省 `any` 不进参数 dump，`params_hash` 不变。"""
    no_ref_pages: list[int | str] = []
    """无参校本页（册配置用 `page_kinds: {no_ref: [...]}` 写，不直接写这里）：参校本里本来就没有这段文字的页
    （脉经 01 林億序、06 牒文，2026-11-19 用户定）。这些页对不上参校本是常态、不是切分坏，按 `no_ref_params`
    换一套放行参数。写法同页号（整数或 "5-7"）。空＝没有这类页（不进 dump）。"""
    no_ref_params: dict = {}
    """无参照页上换用的 seed_admit 参数（书级），如 `{solo_5b_cov: 0.95, solo_5b_min_n: 1}`：只在这些页
    叠在本步参数上，别的页不变。无参照页＝`no_ref_pages`（`page_kinds.no_ref`）或册配置 `reference_profile` 声明
    `kind: none` 的页（11-27 起两种写法同一口径）。键须是本步参数名（不许再嵌 `no_ref_*`）。空＝不换（不进 dump）。"""
    ref_accuracy: str = ""
    """自动填：`reference_profile` 段上压低的准确度摘要（如 `18-19:low`），进指纹；没有压低段为空、不进 dump。
    整册的档由 `references[].accuracy` 推出的 `reference_trust` 等字段本身进指纹（见 `seed_admit_page_params.derive_trust`）。"""
    book_lanes: dict = {}
    """书级无参照补放通道的取值（2026-11-24 CV4，Sheldon 定）：交给书仓 `code/` 覆盖的钩子 `impl/keben/admit_lanes.noref_lanes`，
    cv 不解释其中的键，原样进参数指纹；`data`（路径表，相对数据目录）是通道要读的数据文件，内容哈希进 `book_lanes_fingerprint`。
    全唐文 001–003 原来的 solo_adapt_*／num_run_*／solo_cal_*／lead_5b_* 28 个参数搬进全唐文书仓 k13 后写在这里。
    空＝不调钩子（不进 dump）；写了而书仓没覆盖钩子 → 拒跑。"""
    book_lanes_fingerprint: str = ""          # 自动填：book_lanes.data 的文件内容哈希
    ref_lib_5b_veto: float | None = None
    """「整理本＝库首位」放行（通道 `ref_lib`）的 5-b 否决（A23 2026-11-23，殿本 5a A/B；缺省 None＝关、关时不进 dump）。
    `ref_lib` 不看库分数：整理本字与 5a 库首位字面相同就放。整理本把生僻字规范成常用字（靃→霍）而库里没有这个生僻字时，
    5a 首位恰好落到常用字上，两条弱证据一致就放错了。开着时：`ref_lib` 放行的格，5-b 首位是别的汉字、5-b 分 ≥ 这个值、
    且领先 5-b 其余候选 ≥ `ref_lib_5b_veto_lead` → 不放，记 `ref_lib_5b_veto` 送人审。
    依据：殿本 vol20／vol44 现行产物 ref_lib 放行 42 格，0.95／0.02 拦下 7 格：靃→霍 4 格（现行算法已放错）、
    載（应为戴）1 格、竄／𥨥、涉／渉 各 1 格存疑；新相似度（底座＋平均分）下 vol20 的 8 格 靃→霍 全拦。"""
    #: `ref_lib_5b_veto` 的领先量：5-b 首位须领先其余候选至少这么多才否决 `ref_lib` 放行。
    ref_lib_5b_veto_lead: float = 0.02
    occluded_gate: bool = True
    """印章／大片污损遮挡的格直接拒（2026-09-28，D 道 overview#195，缺省开）。

    检测见 `steps/occlusion.py`（整页中等墨点密度 + 成块，vol03 全册标定只命中 p3 印章）。
    命中的格：**不进任何放行通道**（`admit=False`、`doubts=["occluded"]`）——太脏，字形
    一律不进字形库（用户原话「这些格太脏，全都不能入库」）；`char` = 默认字：整理本的字，
    先取 `align_ref` 的坐标对位（`PageAlignRef.coord`），没有才取现役对位字，都没有为 None；
    坐标对位说这一位是**空格**（印章切出来的假格）的，`char=None` 并记
    `evidence.occluded.ref_blank=True`（文本层当非字跳过，人审卡默认点「非字」）。
    人裁位照旧一票定案，不受这道闸影响。只会把格从放行挪到待审，不会反过来。"""
    # ── `occluded_min_density` = 4.0（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    热格密度门槛（每万像素中等墨点数），标定见 `steps/occlusion.py` 模块头。
    # ── `occluded_min_cells` = 12（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    热格连通块至少多少格才算遮挡。
    # ── `occluded_min_cols` = 3（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    热格连通块至少横跨几列。
    # ── `occluded_min_peak` = 8.0（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    块内最高密度门槛（真印章 9.2~20.2，vol05 p68 碎笔画误报 6.1）。
    # ── `occluded_min_contrast` = 2.5（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    块内密度中位 / 本页其余格中位 的下限（真印章 ≥3.1 倍，碎笔画 1.9 倍）。
    # ── `occluded_seal_min_noise` = 4.0（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    大印框内的格，格内背景噪点密度（每万像素中等墨点数）< 此值且整格墨占比 < 0.5 的不算遮挡（sheldon 10-28 定「印章范围内＋
    #    背景有大量噪点」才算；20–99 册抽样约 14% 遮挡格背景干净）。0＝关。缺省开，进参数哈希。
    occluded_ref_empty_blank: bool = False
    """书级（缺省关，不进 dump）：遮挡格所在列整理本这一行是**空的**（坐标对位退回原因 `整理本行为空`，页已按页钉定位）、
    且这一列没有现役对位字 → 默认字来源记 `coord_blank`，由 R5 判非字（同 `occluded_past_leaf_blank`）。
    起因：卷首页小印盖在整理本空列上（史記 05:85、08:119 等，卷首只有题名、印下几列没有字），印下的格机器认成印纹，
    默认字 None、`via=none`，只能人审。需配合 `seal_detect.overrides` 点名印位（模板按原扫描尺度，这几页的印小一圈没测出）。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：遮挡格整理本整行为空判非字（史記卷首小印）；套书层，要页钉定位"""
    occluded_manual_seal_blank: bool = False
    """书级（缺省关，不进 dump）：**人定印框**（`seal_detect.overrides` 写的印，`source="manual"`）压着的遮挡格，
    坐标对位没给字（没有坐标对位记录；原先 `via=none`，或印纹上被现役对位硬配了字、`via=align`）→ 默认字来源记
    `coord_blank`，由 R5 判非字。人点名这儿是印、参校本又没字，就不再送人审（全唐文 046–060 层 1 一批 37 格，QTW 11-21）。
    坐标对位给了字的格照旧（印压真字）；库认得出的格（判 same，或判 unsure 且首位相似度 ≥ `occluded_seal_keep_cov`）
    也照旧——印压真字时现役对位常给对字（056:77:1:10 三 0.969、054:89:1:9 五 0.965、051:3:1:10 十 0.944），
    印纹硬配的字库都判 diff 或首位偏低（052:91:2:19 一 0.913）。算法认的印（`frame`／`density`／`template`）不受影响。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：人定印框压着的遮挡格判非字；全唐文 046–060 一批 37 格，依赖书线人定印框"""
    # ── `occluded_seal_keep_cov` = 0.93（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `occluded_manual_seal_blank`／`occluded_seal_align_yield` 的「印压真字」保险：库判 unsure 时首位相似度 ≥ 此值不判空。
    #    两个开关都关时不进 dump。全唐文 046–060 人定印框下无坐标字的 120 格里，判空的 117 格首位最高 0.913，保下的 3 格真字 ≥ 0.944。
    occluded_seal_noise_off: bool = False
    """书级（缺省关，不进 dump）：大印（stain）框内的格**不再按背景噪点放过**——缺省框内背景干净（噪点密度 < `OCC_SEAL_MIN_NOISE`、
    墨占比 < `OCC_SEAL_MAX_INK`）的格不算遮挡（Sheldon 10-28），开了就一律算遮挡。起因：殿本 vol01 卷首页（p1）整页大印框，
    人标 92 格里 5 格框内噪点密度 1.9–3.8（<4）被放过判 char，人认是被印压（`decide-bench/cell-state` 0.2.0，4c 漏检）；
    vol01 只有 p1 有大印框、被放过的共 10 格。别的册先看 4c 前后翻转清单再开。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】收紧类但推翻 Sheldon 10-28「印框内背景干净的格不算遮挡」，开后全书大印框内格一律送审；殿本 vol01 p1 才需要，按书开"""
    occluded_seal_align_yield: bool = False
    """书级（缺省关，不进 dump）：`occluded_past_leaf_blank`／`occluded_ref_empty_blank` 判「整理本说这一列没字」时，
    **落在遮挡格里的现役对位字不算**，这些遮挡格的 `align` 默认字也让位给 `coord_blank`。起因：全唐文 057 p90 列 8、9
    过了半叶末行，印纹上被现役对位硬配了「一」（8:19、9:21），整列就不算空列，其余印下格 `via=none` 进待审，
    那两格还被 R5 按 `via=align` 放成了「一」（A22 11-21 查）。遮挡格外有现役对位字的列照旧不算空列。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：人定印框压着的遮挡格判非字；全唐文 046–060 一批 37 格，依赖书线人定印框"""
    # ── `occluded_past_leaf_blank`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 遮挡格所在列过了整理本这半叶的最后一行（align_ref 退回原因 `COORD_PAST_LEAF`，只在按半叶头定位的页上有），
    # 且这一列没有现役对位字 → 默认字来源记 `coord_blank`（整理本说这儿没字），由 R5 判非字（1.29，A32 11-01）。
    # 卷末页整理本只到「…皆附存目」，后面几列是「乾隆御覽之寶」压着的空栏；原先 `via=none` 只能人审。
    # vol20–99 r1 只有 5 页命中（vol21 p225、vol30 p140、vol37 p71、vol39 p176、vol44 p65）。缺省开，进参数哈希。
    seal_blank_page: bool = True
    """盖章空栏判空（2026-10-09，道 B 规格 overview#493；需同开 `lane_seal`；2026-10-22 起缺省开，殿本十册原先逐册开）。

    固定印「乾隆御覽之寶」（`config/seal_templates/`）NCC 命中、印框与格重叠 ≥ `seal_blank_overlap`
    的格，若同时满足：坐标对位无字、且未被强通道（match_ref／match_solo／witness3／match_margin／iron）
    放行、不是人裁格 → 挪成「遮挡待审、默认字 None」，再由 `lane_seal` 的 coord_blank 分支判非字
    （admit=True、char=None、文本层跳过）。context 通道**不算**强通道。只按格判，绝不按列判：印压真字的页
    框内有字的格不动。关着时不进参数哈希，产物逐字节不变。书 yaml `params: {seed_admit: {seal_blank_page: true}}`。"""
    # ── `seal_blank_thr` = 0.35（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    印框 NCC 门槛（留一法 5/5 召回，非印页最高 0.282，阈值两侧余量 ≥0.07）。
    # ── `seal_blank_overlap` = 0.5（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    格与印框重叠面积 ÷ 格面积 的下限。
    # ── `seal_blank_ink_out` = 0.005（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    第四条保险：格内「模板外墨」＝格框内 <128 且落在本页命中模板覆盖区（二值化＋5px 膨胀）外的像素 ÷ 格面积；
    #    ≥ 此值的格不算空（退出候选，仍待审）。只收窄。道 A 量法（overview#493）：真字页 vol02 p188 的 4 格真字
    #    模板外墨 ≥ 0.045，阈值 0.005 与之有 9 倍空档；不是已校准的阈值，只是已知真字都在它外面。

    shadow_veto: bool = True    # 2026-10-24 sheldon 定缺省开（殿本 vol05–20 原本逐册开着，门槛都是 0.8）
    """影子放行闸（overview#305 第一阶段，2026-10-24 起缺省开）：对**现行规则已放行**的格再算一次影子预测，
    影子很有把握选了**不同的字**（`shadow_conf`）就降回待审、evidence 记 `shadow_veto`、doubts 加
    `shadow_veto`。**只降级不升级**；人裁通道不动；信号缺失／本格自身在字形库里／异常 → 弃权。
    关着时下面四个字段都不进 dump：没开的书 `params_hash` 与加字段前逐位相同。"""
    shadow_model: str = ""              # 模型文件；空 = models/shadow_admit/shadow_gate_v1.joblib。路径不进指纹（path_params）
    shadow_conf: float = 0.8           # 影子把握度门槛：殿本 vol05–20 册配置一律 0.8（2026-10-24 收成缺省）；原缺省 0.97 是 vol03 标签上影子 top1 错误率 ≤1% 的最低把握度，见 doc/shadow_gate.md
    shadow_veto_variant_abstain: bool = True
    """影子选的字与现放行字**语义同字**（`vmap.semantic` 相同，即异体／简繁）时影子弃权、不降级
    （overview#431）：vol04 影子拦 61 格只 5 格真错，56 格是放行字＝证人字＝图上字形的刻本异体
    （㫖/旨、旣/既、尙、郞、刋…），影子 pick 的是通用正字——那是标签口径差，不是认错字。
    例外：放行字是罕用码位（不在 U+4E00–9FFF，同 `context_garble_guard` 口径）时不弃权、照常降级——
    vol04 弃权放回的 5 格真错（𠮓→變、𣼣→漏…）都是这一型；代价是 㫖、㓂 这类罕用区刻本异体也会照常降级。
    只在 `shadow_veto` 开着时进 dump。"""
    shadow_model_fingerprint: str = ""  # 自动填：模型文件内容戳——换模型本步要过期
    approx_fingerprint: str = ""
    """自动填：近似字侧表的内容戳（`approx_labels` 条数 + 内容哈希）。表空 = ""。"""

    context_guard_diff: bool = True   # 2026-10-23 sheldon 定缺省开（20 册全开）
    """context 通道放行前，库判 `diff` 且 `cov < context_guard_cov` 就不放行（doubt
    `ctx_guard_diff`，overview#333 建议 1 前半）。库已经明确说「不像」，上下文单凭文意不该
    把它抬成字。缺省关；四个 `context_guard_*` 全是缺省值时都不进 dump，产物逐字节不变。"""
    # ── `context_guard_cov` = 0.8（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `context_guard_diff` 的 cov 门槛。
    context_guard_ref_blank: bool = True   # 2026-10-23 sheldon 定缺省开（20 册全开）
    """坐标对位（`align_ref.coord`）说这一位是**空格**（`ref_char == ''`）、而库判不是 `same`
    时，context 通道不放字（doubt `ctx_guard_ref_blank`，`char=None`，卡片默认非字；建议 2）。"""
    context_guard_ref_prefer: bool = True    # 2026-10-24 sheldon 定缺省开（殿本 vol04/05、11–20 原本逐册开着，06–10 漏开致 vol06 商→而 错放）
    """坐标对位给出整理本字、与 context 定字语义不同、库判又不是 `same` 时，不放行 context 字，
    落人审、默认字取整理本字（doubt `ctx_guard_ref`；建议 3）。不直接放行整理本字：这条路没有
    独立形状证据，放不放留给标定结果。"""
    context_garble_guard: bool = True
    """context 通道放行乱码的护栏（overview#427，C1 道，缺省开）。列切窄、卷末印章被切成字格时，
    字块只剩笔画边缘或印文，库判 diff/低 cov、整理本对不上，Step6 仍可能给 margin 1.0——
    vol04 这样放行了 93 格乱码（`𬑹小𢍺箵㫖是𠳋訁…`）。**没有证人背书**（整理本对齐字、
    坐标对位字、OCR 候选里没有一个与 context 字语义相同；全空也算）时，两条判据任一命中就
    不放行、落人审（字照旧，只是 admit=False）：

    - `ctx_garble_shape`：库 top 相似度 `cov < context_garble_cov`——字块不像任何一个刻例；
    - `ctx_garble_rare`：码位不在 U+4E00–9FFF、且 `cov < context_garble_rare_cov`——
      㫖/㕘/𢑴 这类本书常刻的扩展区字 cov 都在 0.96 以上，不拦；
    （原第三条 `ctx_garble_run`「本列罕用码位成串」2026-10-21 缺省关：vol04–10 只命中 1 格、还是误伤；
    无书再开，2026-11-23 CV4 删。）

    vol04（快照 20261006T0716）：乱码列 context 放行 93 格拦 89；其余 339 格拦 43，看图
    全是错放或非字（版框角、圈号、半字、错位夹注），没有一格是对的。vol03 拦 7/93，同样全是
    错放。数字见 HANDOFF_C1.md（合并后移入 doc/handoffs/），重放脚本 research/garble_guard/replay.py。"""
    # ── `context_garble_cov` = 0.9（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `context_garble_rare_cov` = 0.95（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）

    # ── 待审补放三通道（overview#433，R2 道）。各一个开关，缺省都关，书 yaml 打开 ──────────
    # 接在 iron／ji_yi_si／rare_ref／shadow 之后（页末 `_review_lanes_pass`），只碰仍待审的格：
    # 只升不降、只出文本（`evidence.no_glyph_lib`），人裁位与排除名单不经这里，己/已/巳 一族
    # 一律不走（仍归 `ji_yi_si`）。放行格 `channel`/`provenance` 是通道名，`doubts` 记
    # `lane_<通道名>`，原疑问挪进 `evidence.lane.prev_doubts`。三个开关全关时这一段不进 dump。
    lane_witness3: bool = True   # 2026-10-23 sheldon 定缺省开（20 册全开）
    """R1 三证人一致（通道 `witness3`）：整理本对位来自 `replace` 段、待审类别是 对齐改字层／
    与整理本冲突／形近字（`review.cards.card_class` 同口径），而 `lane_witnesses` 里每家证人
    （逐格读法见 `clustering.witness_cells`）、整理本字、坐标对位字语义全同 → 放行，字 = 整理本字。
    护栏：库首位（刻本原字）与整理本字是已知异体对（语义同、字面不同）→ 不放，照旧送审
    （免得把刻本上的 獘 改成整理本的 弊）。"""
    lane_group_img_veto: float | None = None
    """补放三通道的字组图像判官否决（书级，缺省 None＝关、关时不进参数 dump；A23 11-08，A31 Z02 第 7 轮复查）：
    格进过字组流程、字组没定（`evidence.group`），组里**图像判官**（solver 名以 `_img` 结尾，现只有人入八组 `rr_img`）
    给的字与通道要放的字不同、且自己那个字概率 ≥ 本值 → 不放，记 doubt `lane_group_img`、`evidence.lane_skip.why=group_img`。
    起因：殿本 r7 vol68:160:3:16、vol67:149:9:15 两格图是「入」（舊皆入小說家、咸入版圖），整理本作「人」，
    `rr_img` 判 入 0.77／0.72，字组判待审，`witness3` 照整理本放成 人。r7 殿本 80 册回放：图像判官反对放行字的格只有这 2 格，都拦对。
    字组里别的判官（ids、ry_shape、bars、codepoint、ctx…）反对的 119 格看图几乎全是放行字对，不能一起拦。"""
    lane_coord: bool = True   # 2026-10-23 sheldon 定缺省开（20 册全开）
    """R4 坐标对位兜底（通道 `coord_fallback`）：只碰「其余」类待审格。二选一：库首位 == 坐标
    对位字 == 主证人（`lane_witnesses` 质量最高的那家，四庫即 daizhige 逐列本）→ 字取库首位；
    或每家证人 + 坐标对位字全同、库无护栏 → 字取坐标对位字。库首位与坐标对位字是已知异体对时
    两支都不放（同 R1 的护栏）。"""
    lane_coord_codepoint_variant: bool = False
    """R4 异体护栏放宽（2026-11-04，全唐文码位线，sheldon 定码位表）：库首位与坐标对位字是异体对、但两形在本书
    `codepoints:` 里归一到同一码位（淸/清、兹/茲、勲/勳…）→ 不当「哪个是刻本形说不准」拦下，放归一后的码位
    （`lane.via=lib_coord_codepoint`、`variant_norm=codepoint`）。另要求库候选里归一后不同字的最强对手比首位低
    `lane_coord_codepoint_gap` 以上、首位不是 diff；`lane_coord_codepoint_skip` 列出的字（逗号分隔）不放。
    全唐文 r8 这一类待审 114 格。缺省关，逐书开。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：码位表异体放行，依赖书级 codepoints 表（全唐文）"""
    # ── `lane_coord_codepoint_gap` = 0.005（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    lane_seal: bool = True
    """（2026-10-22 起缺省开，殿本十册原先逐册开。）R5 印章区（通道 `seal`）：`occluded_gate` 拦下的格，默认字来源在 `lane_seal_via` 里且有字 →
    放行默认字；坐标对位说这一位是空格（`via=coord_blank`）→ 判非字（`admit=True`、`char=None`、
    `evidence.occluded.ref_blank`，文本层跳过不占位）。护栏：本列坐标对位字连起来含
    `lane_seal_title_marks` 里任一串（卷端／版心题，坐标对位常错位）→ 整列不放。"""
    # ── `lane_seal_via` = 'coord,align'（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    R5 放行哪些来源的默认字（`_occluded` 的 via）：`coord`；加 `align` 连现役对位字也放。
    #    2026-10-26 起缺省 `coord,align`（A32 印章格研究，sheldon 定：印章区 via=align 的 81 格看图未见错字；108 页回放新放 105 格，看图见 1 错：vol43 p2 整理本漏「有」致对位错一格）。
    lane_seal_title_marks: str = "書總目,四庫全書"
    """卷端／版心题列的标记串（本列坐标对位字连起来含任一串 → 整列不走 R5，除非是 `lane_seal_title_formula`
    套语列）。2026-10-26 由「總目,四庫全書」改为「書總目,四庫全書」：正文里的「崇文總目」之类不再连累整列。"""
    lane_seal_title_formula: str = "^欽定四庫全書總目[卷巻][〇一二三四五六七八九十百]+$"
    """R5 题列套语（2026-10-26，A32，sheldon 定）：本列坐标对位字连起来**整串**匹配这个正则 → 这一列的
    印章格按坐标对位字放行，不受 `lane_seal_title_marks` 整列不放、异体护栏、`lane_seal_lib_veto` 的限制
    （套语本身就是第二证据；印泥斑点下字形库几乎读不出）。殿本 47 册 58 列题列逐格看图：56 列与整理本全同，
    另 2 列坐标对位不全或整页错位，本规则或 `lane_seal_shift_guard` 自然不放。空串＝关。"""
    # ── `lane_seal_title_norm` = '巻卷'（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    lane_seal_title_tolerance: int = 0
    """题列套语容错（2026-11-06，A32 D01 深挖，A31 定；书级开关，缺省 0＝关，殿本开 1）：本列坐标字连起来
    **前 8 字**（欽定四庫全書總目）与套语至多差这么多字、其余（卷＋数字）完全符合时，仍按套语放；不一致的那个字位
    本身不放，留人审（vol77 p119 c1 整理本「錠」误字，其余 10 格可放）。差字数超过容错、或尾部不符 → 照旧按题列整列拦。"""
    lane_seal_title_prefix: str = "欽定四庫全書總目"
    """`lane_seal_title_tolerance` 用的套语前缀。"""
    """题列套语放行时的字形归一，两两一对「原字→新字」（sheldon 10-26：題列「巻」一律写「卷」，是本项目的
    新规矩，不必与整理本一致；刻本图上也是「卷」，9 次人裁全取「卷」）。"""
    # ── `lane_seal_lib_veto` = 0.95（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    R5 库否决（2026-10-26，A32）：印章格的字形库首位覆盖度 ≥ 此值、与默认字不同又不是异体对 → 不放，
    #    照旧送审（`lane_skip.why=lib_veto`）。47 册命中 61 格，看图约 12 格默认字是错的（整理本错字
    #    兀/元、新/浙、一/十、門/開，及 vol40 p2 整页错位）。题列套语不受此限。0＝关。
    # ── `lane_seal_lib_veto_second`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    lane_lib_veto: float = 0.0
    """witness3／coord_fallback 两条补放通道的库否决（2026-11-19，全唐文·形近字线；Sheldon 11-19 同意）：要放的字与
    字形库首位不同（语义也不同、不是异体对），而库首位覆盖度 ≥ 此值 → 不放，照旧送审（`lane_skip.why=lib_veto`，
    doubt `lane_lib_veto`）。维基文库 Page 版对比 001–015 发现这两条通道无视库首位放错（位/蝗、刺/殯、戸/吏…）。
    `lib_coord_primary`（放的就是库首位）不受影响。只降不升。0＝关（缺省，不进参数 dump）。"""
    lane_lib_veto_pairs: list[str] = []
    """库否决的照刻形例外（2026-11-19，全唐文·码位线）：每项两个字（如 "寇𡨥"），是同一个词的异体、本书照刻形记。
    库否决要否的这一格若「要放的字」与「库首位」正好是名单里的一对 → 不否决，改放库首位（库形，刻本原字；
    `evidence.lane.lib_form` 记原字与 cov），其余照旧。d2 轮 lane_lib_veto 退回 518 格里约 300 格是这类异体对
    （寇/𡨥 80、奧/奥 49、遙/遥 47、皐/臯 20、冑/胄 17、冊/𠕋 17）。空＝不例外（缺省，不进参数 dump）。"""
    """库否决放宽（2026-10-31，A32）：默认字正是字形库第二名时不否决（印泥压着，近形两字分差常不到 0.01）。
    vol20–99 r3 包里库否决 340 格，看图默认字错的约 10 格，全在「默认字不在库前二」那一档；默认字是第二名的 150 格看图未见错。"""
    # ── `lane_seal_lib_veto_min_n` = 2（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    库否决只在库认得这个字时才算（2026-11-02，A32）：默认字在字形库里的刻例数 < 此值时不否决——库里没有（或只有
    #    一例）这个字，首位必然是别的近形字，「库反对」不是证据。vol20–99 r1 包库否决 177 格里，默认字刻例 ≤1 的 83 格
    #    看图 0 错；刻例 2 的 12 格有 1 错（母/毋），≥10 的 44 格有 6 错。0＝关（旧行为）。
    lane_header_formula: bool = False
    """题列套语放行（史記文淵閣本 2026-11-02，目錄页题列；需同开 `row_segment.header_ref_flag`）：列级旗 `header_ref:<整理本行>`
    整行匹配 `史記卷N` 或 `X第N[上中下][篇名]`（本紀／世家／列傳／表／書），且本列字格数＝整理本行字数 →
    本列还没放行的格按整理本行逐字放行（`lane_header_formula`）；已放行但与整理本行不一致的格（个别近形放错，如一/二）改成整理本字，不一致超过三分之一视为整列错位、整列不动。同「欽定四庫全書總目卷N」套语（sheldon 10-26）：套语本身是第二证据，
    不受字形库、形近护栏限制；字数对不上（切分错了）整列不动。关（缺省）时不进参数 dump。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：题列套语整行放行，套语格式是文渊阁本（史記卷N／X第N篇）；放文渊阁套层，要同开 row_segment.header_ref_flag"""
    #: `lane_header_formula` 认的题列套语正则（缺省为史記卷N、X第N[上中下]篇名）。
    lane_header_formula_re: str = (r"^(史記卷[一二三四五六七八九十百]+(上|中|下)?"
                                   r"|(本紀|世家|列傳|表|書)第[一二三四五六七八九十百]+(上|中|下)?[^\d]{0,6})$")
    # ── `lane_seal_codepoint_variant`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # R5 异体护栏放宽（2026-10-31，A32）：默认字与库候选是异体对、但两形在本书 `codepoints:` 里归一到同一码位
    # （𩔖→類、巻→卷、别→別…，sheldon 定），或同在 `groups.registry.PROVISIONAL` 暂归一组里 → 不拦，放归一后的字
    # （暂归一组的记 `lane.variant_norm=provisional`）。vol20–99 r3 遮挡格里异体护栏拦下 170 格，这样能放约 155 格。
    # ── `lane_seal_shift_guard`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # R5 整页错位护栏（2026-10-26，A32）：本页印章格里，字形库首位（覆盖度 ≥ 0.9）与「上一格／下一格的
    # 默认字」吻合的格数 ≥ 3 且多过与本格默认字吻合的格数 → 格号整体错了一格，本页印章格一律不放
    # （`lane_skip.why=page_shift`）。47 册只有 vol40 p2 命中（切分漏了列首一行）。
    # ── `occluded_variant_first`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 异体形近规则先于印章遮挡（A31 2026-10-28，sheldon 定：「异体字能处理的就让它处理，处理不了再按印章走」）。
    # 遮挡格原先在主循环里直接拒、并被所有放行通道当硬护栏，结果库首位＝整理本字的格也因「候选里有异体」留在待审
    # （vol20–99 遮挡卡 220 格）。开着时：
    # ① R5：默认字＝库首位且库首位覆盖度 ≥ `seal_lib_cov` 时不受 `lane_variant_guard` 限制（放的就是库形，没有把刻本异体改成通用字的风险）；
    # ② `follow_ref`（登记的异体对）不再把遮挡当硬护栏，条件不变；
    # ③ `group_flow`（字组统一流程）不再把遮挡当硬护栏，但遮挡格只在它给出的字＝默认字（整理本字）时放行，给别的字照旧待审
    # （印章底下字形类解法不可靠，不让它单独改字）。
    # 都不能处理的，仍按 R5 的印章规则走。放行的格字形一律不进库（`no_glyph_lib`）。关着＝回到 1.24 行为。
    lane_variant_guard: bool = True
    """三通道统一的异体护栏（overview#433 vol04 实测）：要放的字与图上字形的线索——现候选字
    `rec.char`、库匹配前 `lane_variant_topk` 名候选——任一是**已知异体对**（语义同、字面不同）时
    不走通道、送审，免得把刻本异体改成通用字（vol04 coord_fallback 把 6 格刻本「㫖」放成「旨」：
    库首位是「旨」，㫖 只在候选里）。只在三通道任一开着时进 dump。"""
    #: 三通道异体护栏看库匹配前几名候选（含现候选字）。
    lane_variant_topk: int = 3
    # ── `lane_variant_keep_rare`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # `lane_variant_guard` 的一个例外（A24 2026-10-24，殿本 vol11–20）：坐标对位通道（`lib_coord_primary`）
    # 要放的字＝坐标对位字＝库首位，**三者字面相同、且是少见异体**（语义归一后不是它自己，如 䟦 䘮 𤨏）时不拦。
    # 护栏防的是「把刻本异体改成通用字」；这里放的就是刻本异体本身，整理本照录、库首位同形，两路独立证据对同一字形。
    # vol11–20 有约 50 格因此误送审，看图 䟦 26、䘮 13、𤨏 8 全是整理本对。属任一字组的字（㕘 㸃 䜟 𢑴 㫖 …）不走这条，
    # 由字组按刻形判。只在三通道任一开着时进 dump。
    # ── `lane_keep_ref_review`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 护栏拿整理本字拦下的格不再走待审补放（A24 2026-10-23，vol20 实跑）：`ctx_guard_ref`（ref_prefer）、
    # `group_flow_ref_dissent`／`group_flow_coord_dissent` 降审的格，R1/R4 会拿同一个整理本字、再加文渊阁系证人又放回去。
    # 证人与整理本同源，跟殿本刻字不一致时（其/萁、諸/諧）它们照样一致；vol20 这样放回 23 格里改错 5 格
    # （45:5:18 諸→諧、144:5:20 其→萁、109:5:10 本→木、178:3:16、178:3:19）。开着 = 这些格留人审，默认字仍是整理本字。
    # rare_ref（两遍）同样不碰这些格（A24 10-23 九册核对：vol18:115:6:3 刻「本」由 rare_ref 放成整理本的「木」）。
    # 只在三通道或 rare_ref 开着时进 dump；False＝放回（2026-10-23 前的行为）。
    #: 三通道所用整理本证人的内容指纹，留空自动填；证人换了产物判过期。
    lane_witness_fingerprint: str = ""
    pua_rules: str = ""
    """整理本缺字特殊规则表（通道 `pua_rule`，A24 2026-10-24 sheldon 定「缺字三层」的第一层）。
    整理本在这一位写 〓（坐标对位或现役对位字是逐列本的 PUA 生僻字占位）、库首位字在表里 → 按表录字。
    表是人看过刻形定下的「这个刻形录哪个码位」，所以只认库首位，不看文意。第二层「库高置信放行」是现有
    `match_solo`（cov ≥ `solo_cov`）；其余照旧送审。格式：逗号分隔，`库首位字` 或 `库首位字=录入字`，
    如 `絃,鉉,確,埀=垂,點=㸃`。表是一套书的数据，写在册 yaml；空 = 关（不进 dump）。
    殿本 vol11–20：sheldon 看图定 9 族 299 格（玄旁缺笔 絃鉉炫弦眩 录正字、確、㽔、邦、鬼、直、垂、㸃、負）。"""
    # ── `pua_rule_cov` = 0.85（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `pua_rules` 的库首位 cov 下限。殿本 9 族 299 格最低 0.89，全是 verdict=unsure、无护栏。
    """自动填（R1/R4 开着时）：`references` 证人文件内容戳，证人改了本步要过期
    （`core.step._with_witness_fingerprint`）。"""
    follow_ref: str = ""
    """照录整理本的异体对（通道 `follow_ref`，A24 2026-10-26「压低组外异体对送审」）。格式：逗号分隔的 `整理本形=库里另一形`，
    如 `㓜=幼,劔=劍,勅=敕,盖=蓋`。登记的是**殿本两种刻法都有、整理本码位就是刻形**的对（看图定，库里少见形没刻例或很少，
    库首位总给常见形）。整理本这一位（坐标对位字，没有时看现役对位字）是表里的整理本形时：
    - 已放行、非人裁、放行字是表里的另一形 → 字改回整理本形（`evidence.follow_ref`）；殿本 vol02–99 看图 21 格全是整理本形；
    - 待审格：库首位是这一对里的一形、cov ≥ `follow_ref_cov`、库没判 diff、无护栏，且首位领先对外最好的候选 ≥ `follow_ref_gap`
      → 放行整理本形。带 `ctx_guard_ref` 的格只在上下文字也是这一对时放。
    不同义的形近对不进这张表。表是一套书的数据，写在册 yaml；空 = 关（不进 dump）。"""
    follow_ref_variants: bool = False
    """**派生，不从册配置读**（2026-11-28 Sheldon 定：参校本四维是唯一入口）：由本页参照的 `references[].accuracy`／`script`／`form`
    推出（`seed_admit_page_params.derive_trust`），册里写了也不采用（迁移期并存，起跑时提示）。下面是这一档的行为说明。
    书级：`follow_ref` 不限表——整理本字（坐标对位字，没有时看现役对位字）与库首位／已放行字**同义异体**
    （本步异体关系 `vmap.semantic` 相同、字面不同）的对子都照录整理本形，判据同 `follow_ref`（待审格放行、已放行格改回）。
    Sheldon 2026-11-01（史記文淵閣本）：「四库全书有一个置信度非常高的参校本，与其暂归一，不如按参校本取字；
    万一参校本有错，我们还可以回过头来再次整理」——字组拆不开的写法、码位异体（隠𨼆隱、傳𫝊）落整理本码位，
    暂归一放行的格也改回整理本形；证据 `follow_ref.via=variants`／`lane.via=variants` 留痕，方便按参校本错误回查。
    没有参校本的书别开。False＝只认 `follow_ref` 表（不进 dump）。
    【派生字段·适用范围（12-21 开关扫描，CV4）】由 references[].accuracy/script/form 派生，册配置里写了也不采用（11-28 定）；缺省值无意义，建议从开关清单剔除"""
    follow_ref_skip_simplified: bool = True
    """书级（CV4 2026-11-29，MJ 定方案 a；缺省关、关时不进参数 dump）：`follow_ref` 的异体对路径（`follow_ref_variants`）遇到**整理本字是本格字的简体**
    （`config/hanzi/core/edges.tsv` 里 relation=simp、≥2 个简繁来源，如 雖→虽）时不照录，字留在原来放行的库形（`replace_form: lib` 取的刻本字形）。
    只管异体对路径，`follow_ref` 表项不受影响。起因：脉经 2:28:11:7a 刻「雖」，lib 放成雖，随后 follow_ref 照录整理本的简体「虽」改回去。
    副作用：简繁同形的合法繁体（后／後 这类 simp 边里的 后）也不照录，开前看翻转清单。"""
    simp_hanzi: str = ""
    """简繁对那片库内容的摘要（`hanzi.slices.simp_digest`；`seed_admit_lanes.simp_pairs()` 读的就是它），**自动填**，只在 `follow_ref_skip_simplified`
    开着时填，yaml 里不用写；与接入时的基线相同不进参数 dump（开着的册指纹逐位不变），库这一片变了才进、产物才过期。"""
    reference_trust: Literal["none", "high", "very_high"] = "none"
    """**派生，不从册配置读**（2026-11-28 Sheldon 定：参校本四维是唯一入口）：由本页参照的 `references[].accuracy`／`script`／`form`
    推出（`seed_admit_page_params.derive_trust`），册里写了也不采用（迁移期并存，起跑时提示）。下面是这一档的行为说明。
    书级「参校本可信度」（缺省 `none`＝不额外信任，不进参数 dump；史記文淵閣本 2026-11-02，用户定：把「按参校本走」收成一个有语义的参数）。

    四库系书有一个置信度很高的参校本（同一底本的整理文本）。机器认的字与参校本一致、又没有强反证时，就按参校本走，
    不再因为某个弱解法弃权或反对而送人审。档位逐级叠加：

    - `high`：
      ① 参校字＝库首位＝本格字（含只有坐标对位、没有现役对位的格）、库首位 cov ≥ 0.90、库没判 diff、无护栏、库里没有语义不同的
        对手紧咬（差 < 0.005）→ 放行（通道 `ref_lib_coord`，字形不进库）；人裁绑丢的格只在旧人裁字＝放行字时放；
        日曰目／己已巳／入人八／一二 有专门解法，不碰；
      ② 字组复核：解法全弃权的己已巳、曾會㑹（`abstain_ref_ok`）、字组补放只有字形路给参校字的日曰（`lift_shape_ref`）、
        只有字形路 ids 反对而字＝参校字的廣賔 還遺 衞衛 等（`REFERENCE_TRUST_SHAPE_GROUPS`）→ 不降审、不退人审；
      ③ 异体拆不开的写法取参校本码位并留痕（`follow_ref_variants`，2026-11-28 起由准确度另推，`script: faithful` 且库不压时才开，
        不再由本档隐含）。
    - `very_high`：另加「库认不出」的格——库首位不是参校字、但格带 `ctx_guard_ref`（文意与参校本不同）、库首位 cov < 0.975、
      且本列对位健康（列内已放行格字＝参校字占比 ≥ 0.8、至少 3 格）→ 也按参校本放，evidence `lane.blind=true` 留痕。

    这几项原先是 `group_flow_abstain_ref_ok`／`group_flow_lift_shape_ref`／`follow_ref_variants` 等分散开关，现在由本参数一并导出；
    旧开关仍可单独写（取并集），按书微调用它们。史記 01–10 册 F／G 类看图核对：廣 23、還 12、G 类 89 格几乎全是参校本对。"""
    ref_lib_coord: bool = False
    """**派生，不从册配置读**（2026-11-28 Sheldon 定：参校本四维是唯一入口）：由本页参照的 `references[].accuracy`／`script`／`form`
    推出（`seed_admit_page_params.derive_trust`），册里写了也不采用（迁移期并存，起跑时提示）。下面是这一档的行为说明。
    只开 `reference_trust: high` 的第 ① 项（整理本字＝库首位＝本格字 → 放行，通道 `ref_lib_coord`），不带 ②③ 与书级其他放宽
    （A24 2026-11-03，第 3 轮 N 类）。殿本整理本不是整本可信（不能开 `reference_trust`），但「整理本坐标对位字、库首位、
    本格字三方一致」只被 `near_form`／上下文 margin 不足挡下的格，看图 28/28 读对（页错位的 vol56 p75 除外，那页带 never_match 护栏）。
    判据同 `ref_lib_coord_decide`，门槛用 `ref_lib_coord_cov`／`ref_lib_coord_gap`（比 reference_trust 的 0.90／0.005 严）。
    `reference_trust` 开着时本开关不起作用（以它的门槛为准）。False＝关（不进 dump）。
    【派生字段·适用范围（12-21 开关扫描，CV4）】由 references[].accuracy/script/form 派生，册配置里写了也不采用（11-28 定）；缺省值无意义，建议从开关清单剔除"""
    lane_coord_blind_guard: bool = True
    """`coord_fallback` 的 `witnesses_coord` 一支（库首位≠参校字、只靠证人同意参校字）的护栏（A23 建议并回放，A24 Z04 深挖 11-07；
    殿本 飲→餘、二→三 图上是库首位）：库首位 cov ≥ `lane_coord_blind_lib_cov`，参校字在库候选里但比库首位低 ≥ `lane_coord_blind_gap`，
    且参校字在本书库里刻例 ≥ `lane_coord_blind_min_n` → 不放，留审（`lane_skip.why=ref_blind`）。参校字不在候选里的不拦
    （r6 回放：不在候选一支 10 格拦对 1 错拦 8）。第 6 轮殿本 80 册 ★main 回放：4051 格里恰拦 2 格，都拦对。缺省关，关时不进参数 dump。"""
    # ── `lane_coord_blind_min_n` = 3（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `lane_coord_blind_lib_cov` = 0.98（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `lane_coord_blind_gap` = 0.05（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `ref_lib_coord_cov` = 0.96（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    # ── `ref_lib_coord_gap` = 0.01（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    只在 `ref_lib_coord` 开着、`reference_trust` 关着时用：库首位 cov 下限，与语义不同的最好对手的领先下限。
    ref_topk_follow: bool = False
    """**派生，不从册配置读**（2026-11-28 Sheldon 定：参校本四维是唯一入口）：由本页参照的 `references[].accuracy`／`script`／`form`
    推出（`seed_admit_page_params.derive_trust`），册里写了也不采用（迁移期并存，起跑时提示）。下面是这一档的行为说明。
    库前 5 名候选里有整理本字、且与首位 cov 差 ≤ `REFERENCE_TRUST_TOPK_GAP` 时按整理本放（史記文淵閣本 2026-11-03，
    第 2 轮 P 类「机器字≠整理本」90 + 「整理本改字层」71 格看图：161 格里整理本字对的 ≥ 95%，库首位是形近字抢先；
    整理本字在库前 5 名的 59 格逐格看图全是整理本对，整理本字不在前 5 的 102 格里才出现机器对、整理本错的几例）。
    要 `reference_trust: very_high`、本列对位健康（列内已放行格字＝整理本字占比 ≥ 0.8、至少 3 格）、
    无护栏、库没判 diff、无字组解法反对，疑问码只限 `_REF_LIB_COORD_DOUBTS`；日曰目／己已巳／入人八／一二 不碰。
    通道 `ref_lib_coord`，evidence `lane.topk_rank` 留痕，方便按参校本错误回查。False＝关（不进 dump）。
    【派生字段·适用范围（12-21 开关扫描，CV4）】由 references[].accuracy/script/form 派生，册配置里写了也不采用（11-28 定）；缺省值无意义，建议从开关清单剔除"""
    follow_ref_seen: str = ""
    """看图核实过的字对（通道 `follow_ref`，证据 `via=seen`，A24 2026-11-02，全唐文 Z 弃权／N 形近护栏）。格式同 `follow_ref`：
    逗号分隔的 `整理本形=库里另一形`（王=玉,天=大,永=氷 …）。这些对子在本书按字对抽样看图（每对 16 格）整理本形全对、机器读错，
    所以**不限同义异体**：待审格的库首位是这一对里的一形、cov ≥ `follow_ref_cov`、库没判 diff、无硬疑问（遮挡、乱码、护栏冲突、
    字组解法／文意给了别的字）时，放整理本形。与 `follow_ref` 的区别：不拦 `near_form`、`group_flow_abstain` 和文意不足的疑问码
    （这类对子的库首位本来就是形近字护栏拦下的）；只升待审格，不改已放行格。每对要在本书逐对看图后才许写进来。空＝不启用（不进 dump）。"""
    follow_ref_seen_conflict: bool = False
    """`follow_ref_seen` 也接「护栏 conflict」格（书级，缺省关、关时不进 dump；A24 N01 第 7 轮复查 11-08，殿本 七／𠤎 28 格）：库把这一对里的两个字都判 same
    （候选前两名恰是 ref 与 seen 对里的另一形、护栏 `conflict`）——字形本就相同，只有整理本文意能定，放整理本形。只认 `护栏:conflict`，
    `never_match`／`timeout` 和别的 `护栏:*` 照旧拦；候选前两名里混进这一对以外的字也不放。要在本书看图确认这一对字形一样才开。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：护栏 conflict 格放整理本形；殿本 七／𠤎 28 格，未到 30 格"""
    # ── `follow_ref_cov` = 0.92（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `follow_ref` 待审格的库首位 cov 下限。殿本回放放行 27 格最低 0.939；0.87–0.89 的 2 格是切坏的残字。
    # ── `follow_ref_gap` = 0.005（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `follow_ref` 待审格：库首位领先这一对以外最好候选的下限。
    # ── `edge_pair`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 异体边表自动暂归一（通道 `edge_pair`，A24 2026-10-31，r5 重放 V 类单格长尾约 360 对）：整理本字与库首位互为「自动对」
    # （`edge_pairs.is_auto_pair`：边表 T1 纯异体且 ≥2 个异体来源、不在字组、不在 `config/variants/edge_pair_exclude.tsv`）的待审格，
    # 库首位 cov ≥ `edge_pair_cov`、领先对外最好候选 ≥ `edge_pair_gap`、库没判 diff、无护栏 → 放 `edge_pairs.pair_to`（两形里已放行字频
    # 较高的一形，都罕见放库首位）。同义异体暂归一（sheldon 10-25／10-27 只限同义）：证据 `edge_pair.decision=provisional`，将来按它筛出来再拆。
    # 只升不降、不改已放行格、不碰人裁。r5 回放（vol07–99 产物包）看图 94 格全对。False＝照旧留人审。
    edge_pair_to: str = "freq"
    """`edge_pair` 放哪一形（A24 V01 定案 11-09，sheldon 经 ZM GUJI-756）：
    - `freq`（缺省，旧行为）：`edge_pairs.pair_to`，两形里已放行字频较高的一形（同义异体暂归一）；
    - `lib`：放库首位（刻形证据）——按刻形转写的书（殿本）用，「同字」只表示这格可以不人审、不写暂归一；
    - `ref`：放整理本字——按整理本录的书（史記、全唐文）用。
    缺省 `freq` 逐字节不变、不进参数 dump。"""
    edge_pair_follow_ref: bool = True
    """`edge_pair_to=freq` 时，书若照录参校本异体（`follow_ref_variants` 开，即参校本 high 档以上、`script: faithful`）则 `edge_pair` 放整理本字、
    不按字频换成另一形（缺省开，2026-12-12 CV4；关＝旧行为按字频）。依据：脉经 v0.10.61 重标后 3:46:12:12、4:9:1:3、4:56:6:11、4:66:10:8
    四格刻形「糓」被 `edge_pair` 放成高频的「穀」（v0.10.36 同格 `follow_ref` 放的是整理本字糓）：`edge_pair` 与 `follow_ref` 判据同源，
    只差放哪一形，照录参校本的书该与 `follow_ref` 一致；库首位 cov 虽高也只是「像」，刻形证据不足时不改整理本字。同 `follow_ref` 的
    跳过条件：整理本字是本格字的简体、整理本字是新字体（関）、本格字是新字体而参校本只到 mid 档——这几类仍按字频（`pair_to`），
    不照录。`edge_pair_to` 为 lib／ref 时不受本开关影响。"""
    # ── `edge_pair_cov` = 0.92（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `edge_pair` 库首位 cov 下限（同 `follow_ref_cov`）。
    # ── `edge_pair_gap` = 0.005（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    `edge_pair` 库首位领先这一对以外最好候选的下限（同 `follow_ref_gap`）。
    edge_pair_group_seam: bool = False
    """`edge_pair` 补字组缝（A24 V01 深挖 11-06，第 7 轮）：整理本字与库首位是纯异体强边、但有一字是字组成员（`is_auto_pair` 不认），
    且这一格字组没接（evidence 里没有 group）→ 也按 `edge_pair` 判；涉及形近组时领先要 ≥ `edge_pair_group_seam_nf_gap`。
    殿本三书 ★main 包回看 9 格看图字都对（衞衛、隸隷、陰隂、尙尚、歲歳、𩀱雙、呂吕、嘗甞、廹迫）。缺省关（2026-11-25 CV4 起缺省改成三本主力书都设的值，Sheldon 11-24 定；参数 dump 仍按旧缺省去键，设了旧值或没设而用新缺省的册指纹分别照旧／改变）。
    【留套书／书层·适用范围（12-21 开关扫描，CV4）】放行类：异体强边补字组缝放行；殿本三书仅 9 格看图全对，未到 30 格"""
    # ── `edge_pair_group_seam_nf_gap` = 0.03（门槛，2026-11-24 CV4 起收成常量 `_CONSTANTS`、不再是参数）
    #    字组缝涉及形近组时，库首位领先对外最好候选的下限（同字组入口的 delta）。

    # ── `codepoint_semantic`（护栏／通道，2026-11-23 CV4 起恒开、不再是参数）
    # 书级 `codepoints:` 并进语义判等（缺省开）：册配置声明过的码位对（巻→卷、别→別、岀→出、晩→晚、內→内 …）
    # 在本步所有「语义同字」比较里按同一个字算（`context_vs_ref`、`replace_align`、`relax_ref_agree`、
    # `match_ref` 各通道都读 `vmap.semantic`），放行的字也落到册指定的码位。此前 `codepoints` 只进
    # 可信边判据，`vmap` 不认 巻/卷、别/別 等，于是整理本排异体、刻本与文意都对的格全被 `context_vs_ref`
    # 拦下（殿本 vol04–10 送审里这一类 217 格）。没配 `codepoints` 的册行为不变；关掉回到旧行为。

    juan_rule: bool = False
    """「数字＋卷」放行（Y1，overview#454，缺省关）：库 top1 是「卷」、cov ≥ `juan_cov`、这一格
    前一个正文字是数字（一…十百千）或「幾」，且别无护栏／疑问（只允许 `replace_align`、
    `context_vs_ref` 两条）→ 放行，字取库形「卷」，通道 `juan`。

    起因：vol05 与整理本冲突 45 格里 42 格是书名后的「一卷」，整理本（daizhige）排的是异体
    「巻」，`vmap` 不把巻卷并成同义，于是 `context_vs_ref` 拦下、`replace_align` 再记一笔。
    书名后「数字＋卷」是闭集套语，库形又高覆盖，两路互证。只作用于正文格（夹注格的
    相邻字要按阅读序排，另议）；整理本给了别的字（不是 卷／巻／空）一律不放。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】放行类，「数字＋卷」放库形；无书在用，证据只有 vol05 单册一例，不足 30 格零错"""
    juan_cov: float = 0.98
    """`juan_rule` 的库 top1 cov 门槛（任务书口径）。"""

    patch_missing: str = "error"
    """铁证 / CNN 背书 / 组内检索三路读本格字块读不到时怎么办（overview#407，2026-10-05）。

    - `error`（缺省，本地真书）：抛 `PatchUnavailable`，这一页 failed。
    - `skip`（云端快照沙箱：只带 products、不带原图与 cache，字块现算不出来）：这几路**不参与**
      这一格，但不静默——该格 `evidence.patch_missing` 记下跳过了哪几路（`iron_scale`／`iron`／
      `cnn`／`form`），日志汇总一行。真书别开：开了等于回到 10-05 前「没图就悄悄关掉」。

    `glyph_match` 没有这个开关：本格没图就没法判，停页是对的。
    缺省值不进 dump，`params_hash` 与加字段前逐位相同。"""

    def _rt_rank(self) -> int:
        return {"none": 0, "high": 1, "very_high": 2}[self.reference_trust]

    def _rt_on(self, item: str) -> bool:
        """`reference_trust` ≥ high（`item` 只作说明：原 `reference_trust_skip` 逐项豁免无书用，2026-11-23 删）。"""
        return self._rt_rank() >= 1

    def _rt_shape_ref_ok(self) -> frozenset:
        return frozenset(REFERENCE_TRUST_SHAPE_GROUPS) if self._rt_on("shape_ref_ok") else frozenset()

    def _rt_abstain_ref_ok(self) -> frozenset:
        return frozenset(self.group_flow_abstain_ref_ok) | (frozenset(REFERENCE_TRUST_ABSTAIN_GROUPS) if self._rt_on("abstain_ref_ok") else frozenset())

    def _rt_lift_shape_ref(self) -> frozenset:
        return frozenset(self.group_flow_lift_shape_ref) | (frozenset(REFERENCE_TRUST_LIFT_SHAPE_GROUPS) if self._rt_on("lift_shape_ref") else frozenset())

    def _follow_variants(self) -> bool:
        """照录参校本异体：只看派生的 `follow_ref_variants`（very_high/high＋script faithful＋不按刻形录字，见 `derive_trust`）。"""
        return self.follow_ref_variants

    read_3c: bool = False
    """「按图首位」读口（`rare_ref`、`symbol_review`、`group_flow_pair_shape_nm_5b`）改读 3c `glyph_candidate` 首位，不读 5-b `rare_candidates`
    （A7，2026-11-28）；`solo_5b_cov` 只用 5-b 首位字、没有分数阈值，后一并入（3c 余弦首位）。**缺省关、关时不进参数 dump**，产物逐字节同。
    用分数／来源／阈值的通道（`rare_ref_sparse`、`ref_lib_5b_veto`、shadow_veto）仍读 5-b，阈值按 5-b 标的，换余弦要重标，本开关不动它们。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】改读 3c 候选（余弦）而非 5-b：3c 余弦跨书差 0.03，阈值要按书重标（CV3 11-28）；是读口迁移不是修复，等 3c 全书落地与 QTW lead_5b 重标"""

    @property
    def rare_ref_5b(self) -> bool:
        """给 `optional_consumes_when`：`rare_ref` 开且没改读 3c。"""
        return bool(self.rare_ref) and not self.read_3c

    @property
    def symbol_review_5b(self) -> bool:
        return bool(self.symbol_review) and not self.read_3c

    @property
    def solo_5b_5b(self) -> bool:
        return self.solo_5b_cov is not None and not self.read_3c

    @property
    def cand_3c_on(self) -> bool:
        """给 `optional_consumes_when`：改读 3c 且有读口在用。"""
        return self.read_3c and bool(self.rare_ref or self.symbol_review or self.group_flow_pair_shape_nm_5b
                                     or self.solo_5b_cov is not None)

    @model_serializer(mode="wrap")
    def _drop_off_rare(self, handler, info):
        """参数 dump（进 `params_hash`）：补回退役／恒开参数的固定值，再按 `_DUMP_DROP` 去掉关着的、取缺省值的键；
        算指纹时（`context={"hash": True}`）再按 `_DUMP_DROP_HASH` 去改过缺省的键。"""
        d = handler(self)
        if not isinstance(d, dict):
            return d
        d.update(_RETIRED_IN_DUMP)
        d.update(_ALWAYS_ON_IN_DUMP)
        d.update({k: copy.deepcopy(v) for k, v in _CONSTANTS.items()})
        rules = _DUMP_DROP + _DUMP_DROP_HASH if (info.context or {}).get("hash") else _DUMP_DROP
        for cond, keys in rules:
            if cond(self):
                for k in keys:
                    d.pop(k, None)
        if not self.group_flow:                  # 没开字组流程：group_flow* 一概不进 dump
            for k in [k for k in d if k.startswith("group_flow")]:
                d.pop(k, None)
        if self.follow_ref and self._follow_variants():
            # 表项不再接管 variants 路径（史記 r45 嵗=歳，cv#1438）：只有「表非空且按参校本取异体」的书输出会变，
            # 修订号进 dump 只让它们过期（别的书 dump 不变，代码改动登 code_equiv）。
            d["follow_ref_variants_rev"] = FOLLOW_REF_VARIANTS_REV
        return d

    @model_validator(mode="before")
    @classmethod
    def _retired_keys(cls, data):
        """退役参数（`_RETIRED`）：写的是退役前的缺省值就丢掉；写了别的值报错，免得那本书的开关悄悄失效。"""
        if not isinstance(data, dict):
            return data
        # 11-27 的过渡开关（#1979），11-28 起准确度分档恒开：写了也丢掉
        data = {k: v for k, v in data.items() if k not in ("trust_from_accuracy", "ref_variants_off")}
        bad = []
        for k in [k for k in data if k in _RETIRED]:
            v = data[k]
            want = _RETIRED[k]
            same = (list(v) == list(want)) if isinstance(v, (list, tuple)) and isinstance(want, (list, tuple)) else v == want
            if not same:
                bad.append(f"{k}={v!r}")
        moved = [f"{k}={data[k]!r}" for k in data if k in _MOVED_TO_BOOK and data[k] != _MOVED_TO_BOOK[k]]
        if moved:
            raise ValueError(f"seed_admit 参数已搬进书仓（2026-11-24 CV4，全唐文书仓 code/admit_lanes.py，k13 起）：{', '.join(moved)}；"
                             "改写进 book_lanes（见书仓 admit_lanes 模块头），并钉 code: 13 以上")
        data = {k: v for k, v in data.items() if k not in _MOVED_TO_BOOK}
        if bad:
            raise ValueError(f"seed_admit 参数已退役（无书改过，2026-11-23／24 CV4 删、改恒开或收常量）：{', '.join(bad)}；"
                             "要用请找 CV4，说明哪本书、为什么")
        return {k: v for k, v in data.items() if k not in _RETIRED}

    @field_validator("patch_missing")
    @classmethod
    def _check_patch_missing(cls, v: str) -> str:
        if v not in ("error", "skip"):
            raise ValueError(f"seed_admit.patch_missing 只能是 error/skip，不是 {v!r}")
        return v

    @field_validator("group_flow")
    @classmethod
    def _rename_groups(cls, v) -> tuple:
        """并掉的组照新 id 读（`registry.RENAMED`：千干 qg → 于千子干 zy，2026-10-24）。"""
        from ..groups.registry import flow_names
        return flow_names(v)

    def _context_guard_on(self) -> bool:
        return (self.context_guard_diff
                or self.context_guard_ref_blank or self.context_guard_ref_prefer)

    def model_post_init(self, _ctx) -> None:
        if self.follow_ref_skip_simplified and not self.simp_hanzi:
            from ..hanzi.slices import simp_digest
            object.__setattr__(self, "simp_hanzi", simp_digest())
        from .seed_admit import (_approx_fingerprint, _l3_fingerprint, _l3_groups, _resolve_book_lanes_data,  # noqa: 循环引用，用时再取
                                 _resolve_data_path, _resolve_group_flow_paths, _shadow_model_path)
        if not self.db_path:
            from ..core.workspace import glyph_db_path
            object.__setattr__(self, "db_path", str(glyph_db_path()))
        from ..steps.context_decide import corpus_fingerprint
        # 用字账与语义表同理（2026-09-05）：两张表都是派生物，重建就该让准入重跑
        if not self.ledger_fingerprint:
            from ..variant_ledger import ledger_path
            object.__setattr__(self, "ledger_fingerprint",
                               corpus_fingerprint([str(ledger_path(self.edition))]))
        if not self.variants_fingerprint:
            from ..clustering.variants import (DEFAULT_AUTO_PATH, DEFAULT_VARIANTS_PATH,
                                               NEVER_GROUP_PATH)
            # never_group.json 也管语义层（2026-09-28 overview#201），名单改了产物要过期
            paths = [self.variants] if self.variants else [
                str(DEFAULT_AUTO_PATH), str(DEFAULT_VARIANTS_PATH), str(NEVER_GROUP_PATH)]
            object.__setattr__(self, "variants_fingerprint", corpus_fingerprint(paths))
        if not self.variant_graph_fingerprint:
            from ..variants import DEFAULT_VARIANTS_JSON
            object.__setattr__(self, "variant_graph_fingerprint",
                               corpus_fingerprint([str(DEFAULT_VARIANTS_JSON)]))
        if not self.exclusions_fingerprint:
            from ..clustering.exclusions import default_path as _ex_default
            object.__setattr__(self, "exclusions_fingerprint",
                               corpus_fingerprint([self.exclusions or str(_ex_default())]))
        # 人裁表直接读 glyph.db，这一步自己带库指纹——上游 glyph_match 的指纹只保证
        # 它自己重跑，不会让本步过期（人裁进库时 match 产物可能没变）。
        # 只看 provenance='human' 那部分（2026-09-20）：机器 align 进库、字头改判与本步
        # 的人裁通道无关，用整库指纹会让本步跟着白跑。
        # 2026-10-19 起（GUJI-609，v0.4.0）取人裁通道真正读到的 (实例 id, 字头) 的内容哈希：
        # glyph.db 改成从中心库重建后 rowid 会重排，旧的 (条数, 最大 rowid, 时间戳) 会白白变。
        if self.use_human_verdicts and not self.human_fingerprint:
            from ..clustering.glyph_fp import human_shapes_fingerprint
            object.__setattr__(self, "human_fingerprint",
                               human_shapes_fingerprint(self.db_path))
        # 版本注词表也是派生物（scripts/build_note_lexicon.py），同理
        if not self.note_fingerprint:
            from ..clustering.note_lexicon import DEFAULT_LEXICON
            object.__setattr__(self, "note_fingerprint",
                               corpus_fingerprint([self.note_lexicon or str(DEFAULT_LEXICON)]))
        if self.shadow_veto and not self.shadow_model_fingerprint:
            from ..shadow.model import file_fingerprint
            object.__setattr__(self, "shadow_model_fingerprint",
                               file_fingerprint(_shadow_model_path(self)) or "missing")
        if not self.approx_fingerprint:
            object.__setattr__(self, "approx_fingerprint", _approx_fingerprint(self.db_path))
        if self.wenyi_read and not self.wenyi_cache_pin:
            from ..feedback.wenyi import open_store as _wy_open
            object.__setattr__(self, "wenyi_cache_pin", _wy_open().cache_pin() or "empty")
        if self.book_lanes and not self.book_lanes_fingerprint:
            data = self.book_lanes.get("data") or []
            if isinstance(data, str) or not all(isinstance(x, str) for x in data):
                raise ValueError("seed_admit.book_lanes.data 须是路径表（相对数据目录）")
            paths = [_resolve_book_lanes_data(x) for x in data]
            object.__setattr__(self, "book_lanes_fingerprint",
                               corpus_fingerprint([x for x in paths if x]) + ("" if all(paths) else ":missing")
                               if data else "")
        if self.group_flow_exclude:
            from ..groups.registry import FLOW_GROUPS as _FG, flow_names as _fn
            _ex = _fn(self.group_flow_exclude)
            if bad := [g for g in _ex if g not in _FG]:
                raise ValueError(f"seed_admit.group_flow_exclude 有不认识的组：{bad}")
            object.__setattr__(self, "group_flow_exclude", list(_ex))
            object.__setattr__(self, "group_flow", tuple(g for g in self.group_flow if g not in _ex))
        if self.group_flow:
            from ..groups.flow import check_groups
            check_groups(self.group_flow)
            _resolve_group_flow_paths(self)
            if not self.group_flow_fingerprint:
                from ..groups.freq import fingerprint as _fq_fp
                from ..groups.flow import ctx_fingerprint as _ctx_fp
                from ..utils.rr_clf import model_fingerprint as _rr_fp
                from ..groups.registry import FLOW_GROUPS as _G
                _ctx_groups = tuple(g for g in self.group_flow if "ctx" in _G[g].flow.solvers)
                parts = [_fq_fp(self.group_flow_freq), _ctx_fp(_ctx_groups, self.group_flow_tables)]
                if self.group_flow_models:           # 文意 L2 模型小头（没有小头的书不加，旧指纹不变）
                    from ..groups.ctx_l2 import head_fingerprint as _hd_fp
                    parts.append("m" + "".join(_hd_fp(self.group_flow_models[g]) for g in sorted(self.group_flow_models)))
                if _l3_groups(self):                 # 文意 L3 在线：模型、档位、提示词（没开的书不加，旧指纹不变）
                    parts.append("l" + _l3_fingerprint(self))
                if self.group_flow_vis and self.group_flow_llm_model and any(_G[g].flow.vis for g in self.group_flow):
                    from ..groups import vis_llm as _vis
                    import hashlib as _hl
                    parts.append("v" + _hl.sha256((_vis.VER + _vis.SYSTEM + self.group_flow_llm_model).encode()).hexdigest()[:12])
                if self.group_flow_rr_shape:         # 入人八 书级刻形判法（没有模型的书不加，旧指纹不变）
                    from ..groups.rr_shape import fingerprint as _rs_fp
                    parts.append("rs" + _rs_fp(self.group_flow_rr_shape))
                if self.group_flow_wu_shape:         # 嗚鳴 书级刻形判法（没有模型的书不加，旧指纹不变）
                    from ..groups.wu_shape import fingerprint as _ws_fp
                    parts.append("ws" + _ws_fp(self.group_flow_wu_shape))
                if self.group_flow_hou_shape:        # 候𠋫 书级刻形判法（没有配置的书不加，旧指纹不变）
                    from ..groups.hou_shape import fingerprint as _hs_fp
                    parts.append("hs" + _hs_fp(self.group_flow_hou_shape))
                if self.group_flow_part_shape:       # 书级部件刻形判法（没有模型的书不加，旧指纹不变）
                    from ..groups.part_shape import fingerprint as _pt_fp
                    parts.append("pt" + _pt_fp(self.group_flow_part_shape))
                if self.group_flow_pair_shape:       # 书级两字刻形二选一（没有模型的书不加，旧指纹不变）
                    from ..groups.pair_shape import fingerprint as _ps_fp
                    parts.append("ps" + _ps_fp(self.group_flow_pair_shape))
                if self.group_flow_pair_shapes:      # 多对两字刻形模型（没有的书不加，旧指纹不变）
                    from ..groups.pair_shape import fingerprint as _ps_fp
                    parts.append("pp" + "".join(k + _ps_fp(self.group_flow_pair_shapes[k]) for k in sorted(self.group_flow_pair_shapes)))
                if self.group_flow_book_knn:         # 书级刻形近邻库（没有库的书不加，旧指纹不变）
                    from ..groups.book_knn import fingerprint as _bk_fp
                    parts.append("bk" + "".join(g + _bk_fp(self.group_flow_book_knn[g]) for g in sorted(self.group_flow_book_knn)))
                if self.group_flow_near_knn:         # 形近护栏格书级刻形近邻（没有库的书不加，旧指纹不变）
                    from ..groups.near_knn import fingerprint as _nk_fp
                    parts.append("nk" + _nk_fp(self.group_flow_near_knn))
                if any("rr_img" in _G[g].flow.solvers for g in self.group_flow):
                    parts.append(_rr_fp(None) or "missing")
                from ..groups.ids_online import fingerprint as _ids_fp
                if _ids_fp(self.group_flow):        # IDS 模板库＋判法（方案 S7）；没有在线 IDS 的组不加，旧指纹不变
                    parts.append(_ids_fp(self.group_flow))
                object.__setattr__(self, "group_flow_fingerprint", ":".join(parts))
        if self.pair_form and not self.pair_form_fingerprint:
            from ..groups.pair_attr import fingerprint as _pf_fp
            if self.pair_form != "-":
                object.__setattr__(self, "pair_form", _resolve_data_path(self.pair_form))
            object.__setattr__(self, "pair_form_fingerprint", _pf_fp(self.pair_form) if self.pair_form != "-" else "all-shape")
        if self.pair_clf_admit and not self.pair_clf_admit_fingerprint:
            from ..groups import pair_clf_admit as _pca
            object.__setattr__(self, "pair_clf_admit", _resolve_data_path(self.pair_clf_admit))
            _clf = _resolve_data_path("config/groups/pair_clf.json")
            if not __import__("pathlib").Path(self.pair_clf_admit).is_file():     # 读不到清单＝明确报出、拒跑（一格不放，不静默沿用旧名单；没开这个参数的书不受影响）
                raise ValueError(f"pair_clf_admit 读不到过关清单 {self.pair_clf_admit}（config/ 不随包安装，非可编辑安装读不到）：开着这个参数就必须有清单，没开请置空")
            _pca.check(_pca.load(self.pair_clf_admit), _clf)
            object.__setattr__(self, "pair_clf_admit_fingerprint", _pca.fingerprint(self.pair_clf_admit, _clf))
        if self.lane_shape_first and not self.lane_shape_first_fingerprint:
            from ..groups.pair_attr import fingerprint as _pf_fp
            object.__setattr__(self, "lane_shape_first", _resolve_data_path(self.lane_shape_first))
            object.__setattr__(self, "lane_shape_first_fingerprint", _pf_fp(self.lane_shape_first))
        if self.stroke_veto and not self.stroke_veto_fingerprint:
            from ..groups.stroke_veto import fingerprint as _sv_fp
            object.__setattr__(self, "stroke_veto", _resolve_data_path(self.stroke_veto))
            object.__setattr__(self, "stroke_veto_fingerprint", _sv_fp(self.stroke_veto))
        if not self.iron_config_fingerprint:
            from ..clustering.iron_evidence import _CONFIG as _IRON_CONFIG
            object.__setattr__(self, "iron_config_fingerprint",
                               corpus_fingerprint([str(_IRON_CONFIG)]))


def _const_prop(k: str) -> property:
    return property(lambda self: copy.deepcopy(_CONSTANTS[k]), doc=f"常量 `{k}`（见 `_CONSTANTS`）")


for _k in _CONSTANTS:
    setattr(SeedAdmitParams, _k, _const_prop(_k))
del _k
