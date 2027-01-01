"""统一反馈事件：信封、只追加的日志、幂等消费记账。

一条事件 = 「谁、在哪一批、对哪个单位、做了什么判断」。存
`<dataset>/feedback/events/<batch>.jsonl`，人产生、体积小、进 git。

**幂等**：消费者把已应用的事件 id 记在 `feedback/consumed/<consumer>.jsonl`，
再次收割同一批只应用新增的（手册「按 batch+seq 去重，不要整文件重灌」的机制化）。

**同一字位的多条事件按 `replay_key` = (ts, batch, seq) 升序应用、后到覆盖**。早先写的是
「按 (batch, seq)」——批次名的字典序不是时间序（`H-mojibake-fix-…` 排在 `vol01-…` 前面，
更正事件反被旧裁决盖回去），2026-09-24 起 `lookup.human_chars` 已改按时间；2026-10-20 全部
「后到覆盖」的地方统一到 `replay_key`（规范见 `doc/formats/裁定事件规范.md` §6）。
"""

from __future__ import annotations

import copy
import json
import logging
import os
import time
from pathlib import Path
from typing import Iterable, Iterator, Literal

from pydantic import BaseModel, Field, model_validator

# 人裁动作。前四种是 P1 就要用的；其余对齐既有 labels.jsonl / seed 事件的动词，
# 收割旧格式时映射到这里，不新造词。
#: ⚠️ **枚举里有 9 个值没有任何前端出口**（2026-09-18 实测：扫全部事件日志 +
#: 前端源码 + 路由表）。别照着它推断「系统支持哪些裁决」——真正的分类真源是
#: `feedback/questions.py` 的问题登记表，`kind` 只是传输层的粗分类。
#:
#: 其中两个容易看走眼：`not_a_char` 与 `skip` **确实在用**，但身份是
#: `payload.v` 的取值（前端整批发 `kind="confirm"`，靠 `v` 二次分流），
#: 不是 kind。后端两条路都认（`consumers.py` 里
#: `e.kind == "not_a_char" or (e.kind == "confirm" and p.get("v") == "not_a_char")`），
#: 走的一直是后一条。
#:
#: **不删这些值**：`Kind` 是 `Literal`，删了之后任何遗留事件（含别人机器上的、
#: 未推送的日志）在 `gold rebuild` 重放时会直接校验失败——而重放是金标的重建
#: 路径，炸在这里等于金标重建不了。标注比删除安全，"误导"这个实际问题靠注释解决。
Kind = Literal[
    "verdict",        # 一档裁决（ok / miss / extra / idk 之类，取值在 payload.verdict）
    "band",           # 拖出的边界（文字带左右、切分点…）
    "border_class",   # 类别裁决（clean / glued / none / idk）
    "recrop",         # 【无出口】拖框重切。消费器 `glyphdb_recrop` 自己就报
                      #   "尚未接入（P1 之后）"，路由表那条规则是死的
    "not_a_char",     # 【无 kind 出口，但语义在用】判非字——实走 confirm + payload.v
    "confirm",        # 确认字（payload: char, admit）
    "relabel",        # 【无出口】改判字
    "skip",           # 【无 kind 出口，但语义在用】存疑跳过——实走 confirm + payload.v
    "damaged",        # 【无 kind 出口，但语义在用】原图破损、字形不可辨——实走 confirm
                      #   + payload.v；payload 另带 guess（最像的那个字，可空）。
                      #   与 skip 的区别：skip 是「我还没想好」（待办），damaged 是
                      #   「看过了，图就这样，认不出」（已了结，文本出 □）。
    "mark",           # 【无出口】实例级标记
    "flag",           # 【无出口】簇级标记
    "split", "merge", # 【无出口】簇操作
    "note",           # 【无出口】纯文字批注
    "cutline",        # 拖切线：粘连格线的理想切点（payload: y / y_old / verdict / slot_above / slot_below）
    "border_offset",  # 整页拖版框：下版框整页坐标金标（payload: y_left / y_right / verdict）
    "head_raise",     # 列级抬头精标（payload: raised / n_raised / head_cut / note）
    "inverted_band",  # 反色带候选人审（payload: verdict∈yes/no, rules = preclean 规则表）；yes 的页 Step0 照 rules 修
    "n_body_slots",   # 逐列字数人裁：chars_per_line 常量在个别列不成立时的覆盖（payload: n_slots）
    # ── Step8 复核裁决（2026-09-22）。问的不是「这是什么字」而是「我们和证人谁对」。
    "collate_ok",     # 维持我方转写：看过图了，我们和证人就是不一样。只记账，
                      #   作用是**下轮不再出这张卡**（否则每次重跑重看同样 71 条）。
    "char_convention",# 本书通例（payload: pair, kind∈人名/物品/通假/避諱/正俗, note）
                      #   → books/<id>.yaml 的 char_conventions。**本书专属**：
                      #   完/元 在别的书里就是两个字，进全局表会污染。
    "mark_jiajie",    # 标为通假（payload: pair）→ jiajie.tsv。异体与通假是**两类**：
                      #   异体是同一个字的不同写法（衞/衛），通假是借字（早/蚤、甫/父）。
                      #   自动判据分不开，新字对先落异体层，人点「这是通假」才搬。
    "variant_deny",   # 推翻一条「异体」边（payload: pair）→ variants.deny.tsv。
                      #   **跨书**负样本：关系图会错（治/冶、輨/轄 实证）。
    # ── Step8 两层分类（2026-09-24）。见 feedback/collate_state.py。
    "collate_verdict",# 把一个字位挪进某一类（payload: pair, who∈ours/theirs/neither/空,
                      #   cat∈variant/jiajie/taboo/other, fix, final, ctx 快照）。**逐字位**、
                      #   后到覆盖，who 空 = 退回待审。改字那部分另写一条带 via 的 confirm。
    "unmark_jiajie",  # 撤一条通假字对（payload: pair, book）→ 从 jiajie.tsv 删掉本书标的那行。
    # ── 字形库体检（2026-09-25，字形库 03）。见 feedback/glyph_audit.py。
    "glyph_audit",    # 库里一个刻例定的字对不对（payload: v∈ok/near_form/evict/relabel/fidelity,
                      #   instance_id, key, target, char, peer, peer_char, flags）
    # ── 打回结案（2026-09-27，总览/13 并入总览/15，见 feedback/returns.py）。
    "return_resolve", # 本步待办卡上人点了「已修」/「不是问题」（payload: resolution∈
                      #   fixed/wontfix, note）。与触发打回的原事件（seg_defect/cutline/
                      #   n_body_slots）按 target.key 同键、取最新一条，见 bindings.py。
    # ── 新候选刻例待纳入（2026-09-28，overview#176）。见 feedback/candidates.py。
    # ── 对齐改字层网格「点一下 = 要细审」（2026-09-30）。见 review/verdict_view.flagged_cells。
    "needs_review",   # 网格里人点了一下：这格有疑问（噪声／整理本字不对／…），**不是裁决**——不进
                      #   DECIDED_KINDS、不配消费者，格仍在待审；只让它从网格挪到「逐张」细审
                      #   （payload: via, client_ts）。后来有了定字裁决即作废（取最新）。
    "admit_candidate",# 还没进库的候选格收不收（payload: v∈admit/reject/unclear, char,
                      #   shape, list, evidence）。**路由表不配消费者**：控制台只写事件，
                      #   进库由 H 道重放完成（人裁状态单写者）。
    # ── 格级审阅（GUJI-364b，2026-10）。见 feedback/cell_review.py。
    "cell_review",    # 单字特写逐格裁「是哪个字」（payload: verdict∈pick/none/unsure/other,
                      #   picked, other_char, note, client_ts）。**路由表不配消费者**：不写定字
                      #   事件、不进 glyph.db、不让产物过期；同格取最新一条。
    # ── 看图结论（2026-10-06，overview#428）。见 feedback/vision.py。
    "vision_check",   # 模型看图判的「这格放行字对不对」（payload: source="vision", judge, v∈ok/wrong/
                      #   unsure, char, shown, note）。**不是人裁**：actor="model"，不进字形库、不算已裁、
                      #   human_chars 不认；只存 `feedback/vision/`（不进 events/），金标来源记 vision，
                      #   判 wrong 的格送回待审队列（doubt `vision_flag`）。
    # ── 大模型的文意裁定（2026-10-28，sheldon 定）。见 feedback/rulings.py。
    "ctx_ruling",     # 形近字组文意 L3 在线：大模型对一个窗口（前后各 20 字）判的字（payload: source="llm", group, char|None,
                      #   conf, why, model, prompt_ver, ctx{left,right,hash}, cell, tok）。**不是人裁**：actor="model"，存
                      #   `<feedback>/rulings/<批次>.jsonl`，不进 events/；管线 L3 先查它，有就按它来、没有才问大模型。
    # ── 第三步看图大模型的答案缓存（2026-11-28，CV3／CV4；目录 GM4 定）。见 feedback/vis_glyph.py。
    "vis_glyph",      # 大模型**只看字块图**判的「刻形像哪个候选」（payload: source="llm", img_sha, prompt_sha, cands, char|None,
                      #   other, conf, why, model, cell, legacy）。**不是人裁、不算钉**：actor="model"，按图寻址
                      #   （target unit="glyph_img"、key=img_sha，格号只在 payload.cell），存 `<feedback>/vis_glyph/`，不进 events/、rulings/。
    # ── 文意判字的答案缓存（2026-11-30，CV3；跨板块接口第八节）。见 feedback/wenyi.py。
    "wenyi_glyph",    # 大模型按文意判的字（己已巳、日曰、未末等；payload: schema, source="llm", vol, u, ctx{left,right,sha},
                      #   model, wenyi_ver, prompt_sha, samples[每次采样], state, char, conf, low_conf, ai_notes）。**证据缓存，
                      #   不是裁定、不算钉**：actor="model"，按册＋u 寻址（target unit="cell_u"），存 `<feedback>/wenyi/`。
    # ── 插图块（GUJI-740，2026-10-24）。见 feedback/figures.py。
    "figure_region",  # 控制台在页上画的插图框：占若干列、半页或整页的图（payload: box=[x,y,w,h] canvas 像素、
                      #   col（图块右边第一列）、span、alt、fig（图 id，可空）；v="delete" 撤掉）。
                      #   **路由表不配消费者**：只由 Step9 导出读（`figures.resolved_figure_regions`），
                      #   写 char 图列、cord `marks.figure`、fig.json；不让任何产物过期。
                      #   图片格（一格是图）不走这里，走 confirm + payload.v="figure"。
]

Actor = Literal["user", "model", "align"]


#: 「模型的判断」类来源：`payload.source` 取这些值的事件**不当人裁用**（overview#428）。
MODEL_JUDGMENT_SOURCES = frozenset({"vision", "llm", "knn_infer", "auto"})


#: 2026-11-26（GM4 批量规则，用户 11-25 定「尽量批量处理」）：`actor="model"` 而没写 `payload.level` 的老事件里，
#: 这 9 个批次（按批次名 `~` 前的部分认）是人授意的重写／重绑，字是人定的，算 human；其余 `actor="model"` 算 ai。
#: 以后新写的事件在 `payload.level` 里写明级别（human／ai），不再靠批次名。与 guji-manager `feedback.levels`、
#: 中心库 `events.level` 虚拟列（guji-workspace-data#37）是同一张表，改要三处一起改。
#: **冻结（2026-11-30，用户定）**：不再增项；新批次一律在事件里声明 `payload.level`。表里与同类批次口径不一致的存量
#: （如 r80/r75/r79/r77-刻形 判 ai 而 r79-v01／r77-重绑 判 human）保持原样。
HUMAN_MODEL_BATCHES = frozenset({
    "H-mojibake-fix-20260927", "r74-v01", "r77-重绑", "r79-v01", "SJ-ry-rebind-1120", "SJ-sheldon-1123",
    "SJ-L1取消归一-human24", "SJ-v02-rebind-1124", "SJ-歲暫歸一-1125",
})
EVENT_LEVELS = ("human", "ai")

#: 待审备注类事件：缺 `payload.level` 时不算钉（同中心库 `events.level` 虚拟列的 note 档，2026-12-11）。
NOTE_KINDS = frozenset({"needs_review", "cell_review", "admit_candidate"})

#: 2026-11-30（用户定，C1 来源三字段清理）：批次名（`~` 之前的部分）以这些前缀开头的事件，`event_level` 一律判 `ai`。
#: 来由：这四族共 402 条的 reviewer／by／voter 全是 AI 名、没有任何真人账号，却被 `cellvotes write` 标成 human，用户 11-30 定改判 ai。
#: **冻结，只收历史**，新批次一律靠写入点声明 `payload.level`，不往这里加。位置：在「`payload.source` 属模型判断来源→None」之后、
#: 读 `payload.level` 之前（lac／pua 显式写了 level=human，不先于它改不了）。与 manager `feedback/levels.py`、
#: 中心库 `events.level` 虚拟列（guji-workspace-data d1/migrations/2026-11-30-events-level-batch-override.sql）三处同表。
#: 12-01 例外加一族（用户 12-01 定「降为 AI（按 T1 做法）」）：`ZM-cmpqc-*` 88 条（殿本 01／02 册 ZM 会话对校质检写的，actor=user 没写 level）。
#: 12-02（待用户点头）：`SJ-cmp-1201-*` 史記 26 条（agent 走 cellvotes 投票路径、投票人名不带 -AI）。
LEVEL_BATCH_OVERRIDES = ("SJ-settle-1127-", "SJ-circle-1127-", "SJ-lac-1129-", "SJ-pua-1129-", "ZM-cmpqc-", "SJ-cmp-1201-", "SJ-歸一-1127",
                         "SJ-tail-1201-")


#: 2026-11-29（清理审计第 5 步）立的 AI 放行批次名单。**2026-12-23 起 `human_chars` 不再看它**：任何 AI 事件都压不过人裁
#: （口径：用户本人裁定＞已确认读者票＞AI）；用户看过并批准的 AI 改字写成 `level=human`，按时间取最新。
#: 名单与 `ai_may_override_human` 只剩撤排除（manager `crop_exclude`）这类**不改人裁字**的用途，不要再往里加。
AI_OVERRIDE_BATCH_PREFIXES: tuple = ()   # 2026-12-25 用户定「取消让 AI 压过人裁的名单」，原六项（confirm-recheck-／confirm-ya-／hc-fix-1104-redo／r65-diff／r18-misanchor-fix-／r16-104-8-fix）清空


def ai_may_override_human(e) -> bool:
    """事件带没带「可越过人裁」的声明：`payload.override_human` 为真，或批次在 `AI_OVERRIDE_BATCH_PREFIXES`。定字（`human_chars`）不认它。"""
    p = getattr(e, "payload", None) or {}
    if p.get("override_human"):
        return True
    base = str(getattr(e, "batch", "") or "").split("~", 1)[0]
    return base.startswith(AI_OVERRIDE_BATCH_PREFIXES) or "-codepoint-unify-" in base

#: 裁定事件的**来源三字段**（2026-11-27，用户定「裁定事件要能区分来源」；规范见 `doc/formats/裁定事件规范.md` §4.1）：
#: `payload.level`（这个字是谁判的：human／ai／machine）、`payload.by`（具体是谁：人的账号、模型名、脚本名）、
#: `payload.channel`（从哪条路进来）。缺省按旧规则推（`event_level`），新写的要写全；`EventLog.append` 缺了只告警不拒。
#: 2026-11-27 起 `machine` 也是合法的 `payload.level`：规则自动补的，**不算钉**（`event_level` 给 None）。
PROVENANCE_LEVELS = ("human", "ai", "machine")
PROVENANCE_CHANNELS = ("console", "web_vote", "opinion", "script", "llm", "vision")
PROVENANCE_FIELDS = ("level", "by", "channel")
#: 严格模式（`GUJI_PROVENANCE_STRICT`）只管这些 `payload.v` 的定字类 confirm；批次名以这些后缀结尾的（u_migrate 抄件、rebase 换算件）豁免。
#: `unrec`＝无法识别字（2026-12-06 用户定从 `figure`＋`unk` 拆出）：新写法同样要求来源三字段；旧的 `figure`＋`unk` 事件照旧按 `figure` 管。
STRICT_PROVENANCE_VERBS = frozenset({"confirm", "seg_defect", "not_a_char", "damaged", "figure", "unrec"})
STRICT_EXEMPT_BATCH_SUFFIXES = ("~u", "~r")

_log = logging.getLogger(__name__)


def is_ruling_event(e) -> bool:
    """要带来源三字段的事件：对一个字格下了定字结论的（`kind=confirm`，单位是格）。切线、版框这类几何裁决、
    复核台的 collate_*、体检的 glyph_audit 暂不要求（2.4 再定要不要扩）。"""
    t = getattr(e, "target", None)
    return getattr(e, "kind", None) == "confirm" and getattr(t, "unit", None) == "cell"


def is_ai_by(by) -> bool:
    """`payload.by` 是不是 AI 名。**这是命名约定，不是白名单**：AI 的 `by` 一律用 `claude-…` 或 `*-AI`（`anon:…-AI` 同理），
    人的账号（email、`member:…`、控制台登录名）不得带这些特征，否则会被当成 AI。

    判据（小写后）：含 `claude`；或以 `-ai` 结尾；或恰等于 `model`；或以 `anon:` 开头且以 `-ai` 结尾（已被前一条覆盖，写出来是为了读得懂）。
    空／None 返回 False。纯函数，manager `feedback/levels.py` 有同名同逻辑镜像，改要两处一起改。"""
    if not by:
        return False
    s = str(by).strip().lower()
    if not s:
        return False
    return "claude" in s or s.endswith("-ai") or s == "model" or (s.startswith("anon:") and s.endswith("-ai"))


def provenance(level: str, by: str, channel: str) -> dict:
    """裁定事件来源三字段（并进 `payload`）。取值不合法 ValueError。与 guji-manager `feedback.levels.provenance` 同口径，
    脚本写 confirm 时用它，不要自己拼。`level=human` 时 `by` 必须是点按钮的人的账号，不能是 AI 名（`is_ai_by`）。"""
    if level not in PROVENANCE_LEVELS:
        raise ValueError(f"payload.level 须是 {PROVENANCE_LEVELS} 之一，拿到 {level!r}")
    if channel not in PROVENANCE_CHANNELS:
        raise ValueError(f"payload.channel 须是 {PROVENANCE_CHANNELS} 之一，拿到 {channel!r}")
    if not by or not str(by).strip():
        raise ValueError("payload.by 不能为空：写人的账号、模型名或脚本名")
    if level == "human" and is_ai_by(by):
        raise ValueError(f"level=human 时 by 必须是点按钮的人的账号，不能是 AI 名：{by!r}（AI 自己写入的用 level=ai）")
    return {"level": level, "by": str(by), "channel": channel}


def missing_provenance(e) -> list[str]:
    """这条事件缺哪几个来源字段（空列表＝齐了或不要求）。取值不在枚举里的也算缺。"""
    if not is_ruling_event(e):
        return []
    p = getattr(e, "payload", None) or {}
    out = [k for k in PROVENANCE_FIELDS if not p.get(k)]
    if p.get("level") and p["level"] not in PROVENANCE_LEVELS and "level" not in out:
        out.append("level")
    if p.get("channel") and p["channel"] not in PROVENANCE_CHANNELS and "channel" not in out:
        out.append("channel")
    return out


def event_level(e) -> str | None:
    """这条事件的**级别**：`"human"`（人裁）、`"ai"`（模型写的、已放行的钉）、None（不算钉：看图结论、
    文意裁定、`payload.source` 是模型判断来源的）。

    先认 `payload.level`（`machine` 给 None）；没有的：只有批次名在 `HUMAN_MODEL_BATCHES` 的算 human，其余 None
    （2026-12-11 去读口兜底，此前按 actor 推：非 model 算 human、model 算 ai）。"""
    if getattr(e, "kind", None) in ("vision_check", "ctx_ruling", "vis_glyph", "wenyi_glyph"):
        return None
    p = getattr(e, "payload", None) or {}
    if p.get("source") in MODEL_JUDGMENT_SOURCES:
        return None
    if str(getattr(e, "batch", "") or "").split("~", 1)[0].startswith(LEVEL_BATCH_OVERRIDES):   # 批次覆盖表（冻结）
        return "ai"
    lv = p.get("level")
    if lv in EVENT_LEVELS:
        return lv
    if lv == "machine":      # 规则自动补的：不算钉（同中心库 `events.level` 的 machine，Worker 落定条件只认 human／ai）
        return None
    if getattr(e, "kind", None) in NOTE_KINDS:   # 待审备注类缺 level：不算钉（同中心库 `events.level` 的 note）
        return None
    if str(getattr(e, "batch", "") or "").split("~", 1)[0] in HUMAN_MODEL_BATCHES:   # 人授意批（236 条，冻结）
        return "human"
    return None          # 2026-12-11 去读口兜底（GM2 方案、CV0 定，同 manager levels.event_level、D1 events.level）：缺 level 不再按 actor 推


def counts_as_pin(e) -> bool:
    """这条事件能不能**当钉用**（进字形库、算已裁、human_chars 认、进绑定表）：人裁或已放行的 AI 钉。

    看图结论（`kind="vision_check"`，或任何 `payload.source="vision"` 的事件）一律不算——模型判的
    可能有错，不能和人亲裁混在一起。`source="auto"`（`scripts/book_lib_auto.py` 的机器高可信刻例）
    2026-11-05 起也不算：它们只是刻例来源记账，当钉的话会进绑定表，按格号绑，重切后挪格就把别处的字
    压上去（全唐文 r11 约 45 格）。新的「模型判断」来源要排除时加进 `MODEL_JUDGMENT_SOURCES`。

    2026-11-26 前这就是 `counts_as_human` 的口径；那时 `events/` 里 `actor="model"` 的 confirm
    （文意多路、码位统一、乱码还原、错锚修复…约 5,100 条）都当人裁。现在分出级别（`event_level`），
    但**会改产物的读者一律用本函数**，产物与改前逐字节相同：AI 钉照旧放行（GM4：文本不动、老账不回头重审）；
    「人裁压过后写的 AI」等书线复核完 AI 盖过人裁的 25 格再做。"""
    return event_level(e) is not None


# 白名单与用户本人匿名号移到 `core.voters`（CV0 2026-12-23：`core.decision_rows` 读口也要用，core 不许 import feedback）；这里重导出，读法不变。
from ..core import voters as _voters
from ..core.voters import OWNER_ANON_SHA256, U_BIND_ANON_ALLOW, is_owner_anon  # noqa: F401,E402

#: 按 u 绑格是否要求 `payload.level` 明写 `human`。CV0 12-02 定（更正稿）：人裁＝actor=user 且 level 为 human 或缺失，
#: 故缺省 False：actor=user 而没写 level 的按 `event_level` 认作人裁（与中心库 `events.level` 虚拟列同口径）——
#: 2026-11-27 前写的人裁都没有 level（中心库 12-02 实查带 u 的：殿本 9,104、史記 11,325、全唐文 15,522、脉经 1,583、
#: 朱楓林集冷启动字卡 H-cold-* 等 159），要求明写会让这些全部退回按框绑（殿本 210 格人裁又丢）。改 True 即严格口径。
U_BIND_REQUIRE_LEVEL = False


def is_user_ruling(e) -> bool:
    """**人裁**（按 u 绑格专用的严格口径，CV4 2026-12-02，脉经 2:26:12:18 例）：

    - `actor == "user"`：actor 缺失／认不出的（unknown）生产不认（评测口径另见下）；actor=model 的不管 `payload.level` 写什么一律不是人裁（史記 `SJ-歸一-1127` 2,131 条 actor=model
      却写 level=human，属误写）；
    - `event_level(e) == "human"`：`payload.level` 是 ai／machine 的、批次覆盖表（`LEVEL_BATCH_OVERRIDES`，如 `ZM-cmpqc-`）、
      看图／文意等模型判断来源一律不是；actor=user 缺 level 的按 `U_BIND_REQUIRE_LEVEL`（缺省认）；
    - `payload.by` 以 `anon:` 开头的不认，除非在 `U_BIND_ANON_ALLOW` 白名单里。

    只管**按 u 绑格**和 `human_chars` 的「人跳过」：AI 钉（level=ai）照旧按框／格号走老路径当钉用（`counts_as_pin`），
    不因本函数改变；它们只是不再借 u 绑到现格（脉经 MJ-ai-1201-look 只带 u 的「鼠」就是这样被绑上、走了 human 通道）。
    评测口径（decide-bench `vis_ruling_skip_human`，cv #2461）另有规则：level 缺失／unknown 的裁定当人判跳过，与本函数无关。"""
    if getattr(e, "actor", None) != "user":
        return False
    p = getattr(e, "payload", None) or {}
    if U_BIND_REQUIRE_LEVEL and p.get("level") != "human":
        return False
    if event_level(e) != "human":
        return False
    by = str(p.get("by") or "")
    if by.startswith("anon:"):
        return _voters.anon_allowed(by, getattr(e, "batch", ""))
    return True


def _boxless_ai(e) -> bool:
    a = getattr(e.target, "anchor", None) or {}
    return not a.get("bbox") and a.get("u") is None and event_level(e) == "ai"


def u_shadowed_ids(evs) -> set[str]:
    """补过 `~u` 抄件的无框无 u **AI 钉**原件（CV0 2026-12-23）：同一裁定只按 `~u` 生效，原件不再进绑定表、不再取字——
    它只有旧格号，重切后按原号会压到邻格。人裁（含会员票）与带框／带 u 的事件不在内。"""
    ids = {e.id for e in evs}
    return {e.id for e in evs if f"{e.id}~u" in ids and _boxless_ai(e)}


def counts_as_human(e) -> bool:
    """这条事件是不是**人裁**（严格，`event_level == "human"`）。只给统计、评测这类「人裁有多少、
    准不准」的读者用；会改产物的读者用 `counts_as_pin`。"""
    return event_level(e) == "human"


#: 字形库冷启动种子（字形卡页人点，`payload.source=cold_start_char_card`；GM4 12-06 口径、用户 12-10 定）：对字形库仍算人，
#: 但**不算对该格上下文的人裁**——AI 放行（文意判字、majority）不让它压住。名字与 manager `feedback/levels.py` 一致。
SEED_SOURCES = frozenset({"cold_start_char_card"})


def is_seed_event(e) -> bool:
    """事件是不是冷启动种子（`payload.source` 属 `SEED_SOURCES`）。`e` 可以是 Event 或事件 dict。"""
    g = e.get if isinstance(e, dict) else (lambda k, d=None: getattr(e, k, d))
    return (g("payload") or {}).get("source") in SEED_SOURCES


def counts_as_human_ruling(e) -> bool:
    """**对该格上下文的人裁**：`counts_as_human` 且不是种子。产物读者暂不用（`counts_as_pin`／`counts_as_human` 口径不动，
    种子照常是钉）；第四步按它把种子格标 `provenance="seed"`、不让种子压 AI 文意。"""
    return counts_as_human(e) and not is_seed_event(e)


class EventTarget(BaseModel):
    """事件指向的东西。step + key 是主键；anchor 让它在产物重生后仍可定位。"""
    step: str                       # 产出该单位的 Step id，如 border_detect
    unit: str = "page"              # book | page | column | cell
    key: str                        # 单位键（p0042c03s17）或卡片 id（cols:vol02:171）
    book: str | None = None
    page: int | None = None
    col: int | None = None
    slot: int | None = None
    anchor: dict | None = None      # §3.4 的锚点：space / bbox / quad / content_sha / product_key

    @model_validator(mode="after")
    def _fill_from_key(self) -> "EventTarget":
        """book/page/col/slot 全空、key 解析得出 → 从 key 补上（2026-10-20）。

        这四个字段本来就是 key 的拆分。放在构造时补，所有写入口（控制台、H 道脚本直写 `EventLog.append`）
        都不会再落全空的行。09-17 之前 `parse_card_id` 不认 `vol\\d+` 以外的册名，bxgb 822 条定字、100 条
        切线落盘时四项全空，按 `target.book` 过滤的读者（`bindings._return_trigger_events`、控制台按册列事件）
        漏了它们；那批原行 10-21 已迁（`migrate_v1`）。只补全空的，有值的一律不动（不替人改账）。"""
        if self.book is None and self.page is None and self.col is None and self.slot is None:
            from .keys import parse_card_id
            for k, v in parse_card_id(self.key).items():
                if v is not None:
                    setattr(self, k, v)
        return self


class Event(BaseModel):
    id: str
    ts: str
    batch: str
    seq: int
    actor: Actor = "user"
    kind: Kind
    target: EventTarget
    payload: dict = Field(default_factory=dict)
    source_format: str | None = None   # 从旧格式收割来的，记原格式名：verdicts / seed / seg / marks
    #: 校对者 email（控制台接入网站账号后填，2026-09-26）。**只加字段，不改写入
    #: 流程**：老事件没有这个键，pydantic 缺省 `None`，照读不受影响；`actor` 的
    #: 语义不变（它答的是「谁的动作触发了这条」——user/model/align，`reviewer`
    #: 答的是「网站账号里具体哪个人」，两者独立，`actor="model"` 也可以有 `reviewer`
    #: ——比如模型判定是复核台上某个校对者确认落库的）。
    reviewer: str | None = None

    @property
    def order(self) -> tuple[str, int]:
        return (self.batch, self.seq)


def replay_key(e: Event) -> tuple[str, str, int]:
    """「后到覆盖」的唯一排序键：写入时间 `ts`，同一秒内再按 (batch, seq)。

    凡是「同一单位多条事件取最新」「按序重放」都用它，别用 `Event.order`——那是批内序号，
    跨批次比的是批次名字典序。2026-10-20 实测殿本（10-18 快照，1.5 万条）里有 351 个单位（confirm 291、
    cutline 60）两种排序取到的最终裁决不同：`gold rebuild` 按批次名重放，金标裁决表与
    文本层（`human_chars` 按时间）对不上。"""
    return (e.ts, e.batch, e.seq)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def make_event(batch: str, seq: int, kind: Kind, target: EventTarget, payload: dict | None = None,
               actor: Actor = "user", source_format: str | None = None, ts: str | None = None,
               reviewer: str | None = None) -> Event:
    return Event(id=f"evt_{batch}_{seq:06d}", ts=ts or _now(), batch=batch, seq=seq, actor=actor,
                 kind=kind, target=target, payload=payload or {}, source_format=source_format,
                 reviewer=reviewer)


def default_feedback_root() -> Path:
    """`GUJI_FEEDBACK_DIR` > `GUJI_WORKSPACE`/feedback > 仓内 feedback（core.workspace）。

    09-03 设计放在 open-guji-dataset/feedback/，09-13 改归 workspace（用户裁定：
    人裁事件是这本书审查过程的账，运行时不该写测试集仓）。"""
    from ..core.workspace import feedback_root
    return feedback_root()


_CONSUMED_CACHE: dict[tuple[str, int, int], frozenset[str]] = {}


def _same_content(a: Event, b: Event) -> bool:
    """两条事件除 `ts`/`id`/`seq` 外是否一样——用来分辨「真重复」与「seq 碰撞」。"""
    return (a.kind == b.kind and a.actor == b.actor and a.target == b.target
            and a.payload == b.payload and a.reviewer == b.reviewer)


#: `EventLog.read_cached` 的解析结果：批次文件路径 → [(大小, mtime_ns), 事件列表, 过闸结果]。
#: 过闸结果 `(册 yaml 目录, {册: 当时的 (source_rev, source_rev_compat)}, 采信的事件, 丢掉的条数)`，见 `_gate_cached`。
_NO_EVENTS: list = []   # 只读，见 `EventLog._read_cached`
_READ_CACHE: dict[str, list] = {}

#: `EventLog._decision_events` 的缓存：feedback 根 → (各决定文件签名, {<safe_batch>.jsonl: [Event]})。
_DECISION_CACHE: dict[str, tuple[tuple, dict]] = {}


_UNSET = object()


def _jcopy(v):
    """JSON 型数据（dict／list／标量）的深拷贝，比 `copy.deepcopy` 快几倍；别的类型退回 deepcopy。"""
    t = type(v)
    if t is dict:
        return {k: _jcopy(x) for k, x in v.items()}
    if t is list:
        return [_jcopy(x) for x in v]
    if v is None or t is str or t is int or t is float or t is bool:
        return v
    return copy.deepcopy(v)


def _clone_event(e: "Event") -> "Event":
    """`e.model_copy(deep=True)` 的快写法（2026-12-17，GM2 报殿本收单 14.7 万次深拷贝 26 秒）：Event／EventTarget
    各浅拷一份，可变的 `payload`、`target.anchor` 再按 JSON 型深拷；其余字段都是不可变标量。字段值、`model_fields_set`
    与深拷贝相同，改拷贝不会串回缓存里的共享对象（`tests/feedback/test_events_decision_read.py` 守着）。"""
    t = e.target
    tc = t.model_copy()
    if t.anchor is not None:
        tc.__dict__["anchor"] = _jcopy(t.anchor)
    c = e.model_copy()
    c.__dict__["target"] = tc
    c.__dict__["payload"] = _jcopy(e.payload)
    return c


def _target_dict(t: EventTarget) -> dict:
    return {"book": t.book, "page": t.page, "key": t.key, "anchor": t.anchor}


class EventLog:
    """只追加的事件日志。一批一个文件，便于按批收割与回看。"""

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else default_feedback_root()
        #: 最近一次读各批时，因换图源页表 rev 不符没采信的条数：{批: {册: 条数}}
        self.dropped: dict[str, dict[str, int]] = {}
        #: 最近一次 `append` 里缺来源三字段的裁定事件数（只告警不拒，见 `missing_provenance`）
        self.provenance_missing = 0

    # ── 路径 ─────────────────────────────────────────────────────────
    @property
    def events_dir(self) -> Path:
        return self.root / "events"

    @property
    def consumed_dir(self) -> Path:
        return self.root / "consumed"

    #: 批次名里不能进文件名的字符 → 统一换成 `-`。
    #:
    #: 2026-09-16 吃过一次亏：定字面板的批次名默认是 `<book>-<pages>-decide`，
    #: 用户把页码框填成 `list:regress_vol02_p1_30`（点名清单模式），批次名就带了冒号。
    #: **Windows 上冒号是 NTFS 数据流分隔符**——`open("…/list:x.jsonl","a")` 不报错，
    #: 而是往名为 `list` 的 0 字节文件里写一条隐藏流 `x.jsonl`。于是：裁了 30 条、
    #: 面板显示正常、`ls` 看不到任何 jsonl、下次读回来是空的。静默丢数据，最坏的一种。
    #: （那批数据事后用 `Get-Content -Stream` 捞回来了，见 vol02-regress-p1-30-decide.jsonl）
    _BAD_IN_NAME = ':*?"<>|/\\\x00'

    @classmethod
    def safe_batch_name(cls, batch: str) -> str:
        """批次名 → 可安全当文件名的形式。只改文件名，事件里的 `batch` 字段保持原样。"""
        from ..core.decision_rows import safe_batch_name
        return safe_batch_name(batch)

    def batch_path(self, batch: str) -> Path:
        return self.events_dir / f"{self.safe_batch_name(batch)}.jsonl"

    @property
    def decisions_dir(self) -> Path:
        """单字决定（confirm）的本地落盘（2026-12-12 起，中心库 text_decision 表；见 `core.decision_rows`）。"""
        from ..core.decision_rows import decisions_dir
        return decisions_dir(self.root)

    def pending_decision_path(self, batch: str) -> Path:
        """本地新写、还没推中心库的 confirm：`decisions/pending/<batch>.jsonl`（表行格式）。"""
        from ..core.decision_rows import pending_dir
        return pending_dir(self.root) / f"{self.safe_batch_name(batch)}.jsonl"

    @property
    def _uses_decisions(self) -> bool:
        """只有人裁主日志 `events/` 才并读/分写 `decisions/`（text_decision 表）；
        子类日志（`vis_glyph/`、`wenyi/`、`rulings/`）各自单开目录，不能混入 confirm 批名。"""
        return self.events_dir == self.root / "events"

    def _decision_events(self) -> dict[str, list[Event]]:
        """本地全部决定还原成 `Event`，按 `<safe_batch>.jsonl` 分组。按各决定文件的 (大小, mtime_ns) 缓存；返回共享对象，只读。"""
        if not self._uses_decisions:
            return {}
        ps = getattr(self, "_pass", None)
        if ps is not None and "dec" in ps:
            return ps["dec"]          # `cached_parts` 一遍之内决定文件只核一次（以前每批核两次，汉书 112 批）
        from ..core.decision_rows import decision_events_by_file_name, decision_files, decision_files_sig
        sig = decision_files_sig(self.root)            # 每个文件只 stat 一次、不建 Path（2026-12-17）
        key = str(self.root)
        hit = _DECISION_CACHE.get(key)
        if hit is None or hit[0] != sig:
            files = decision_files(self.root)
            grouped = decision_events_by_file_name(self.root, files) if files else {}
            hit = (sig, {name: [Event.model_validate(e) for _f, e in evs] for name, evs in grouped.items()})
            _DECISION_CACHE[key] = hit
        if ps is not None:
            ps["dec"], ps["dsig"] = hit[1], hit[0]
        return hit[1]

    def _decision_sig(self) -> tuple:
        if not self._uses_decisions:
            return ()
        self._decision_events()
        ps = getattr(self, "_pass", None)
        if ps is not None and "dsig" in ps:
            return ps["dsig"]
        hit = _DECISION_CACHE.get(str(self.root))
        return hit[0] if hit else ()

    # ── 读写 ─────────────────────────────────────────────────────────
    def append(self, events: Iterable[Event]) -> int:
        """追加；同 (batch, seq) 已存在**且内容相同**的跳过（重复收割同一页面不会灌重）。

        **调用方多半在锁外算好 `seq`**（`base = latest_seq(batch)` 再 `make_event(batch, base+i, …)`），
        两个进程各自读到同一个 `base` 时会算出同一批 `seq`。这本身不算错——真正需要保证的是
        「最终落盘不丢」。所以这里不是简单按 `(batch, seq)` 去重丢弃：**内容不同**的碰撞
        （不同事件被分到了同一个 seq）顺延到当前 batch 的下一个空 seq 重新入号，而不是
        整条丢弃——这正是 cv `9f1ea8c`（两个 POST 撞 seq、后写覆盖先写、丢了 9 条金标）的根因。
        内容相同的碰撞（同一事件被重复提交，如重复收割）才按原语义跳过。

        **字形字段拒写**（2026-09-27，H 道乱码普查）：`payload.shape`／`reading`／`char`
        不是单字、也不是合法的多码位形态（IDS 拆分串、PUA＋变体选择符）就整批拒绝，
        `BadRequest`（领域层异常，`console/errors.py` 会映射成 HTTP 400，CLI/脚本直接
        `except BadRequest` 打人话）列出具体是哪条哪个字段——这是唯一的写入口
        （`POST /api/events`、`harvest.py` 收割旧格式都经这里），挡在这里能防住
        2026-09-16 那批 UTF-8 被按 cp1252 误解码再存盘的乱码（`"内"` → `"å†…"`）重演。
        这一层只挡**新写入**，老数据的清理走单独的机械还原＋追加更正事件
        （`feedback/mojibake.py`）。"""
        events = list(events)
        if not events:
            return 0
        from ..errors import BadRequest
        from .mojibake import is_legal_shape
        bad = [(e.id, f, e.payload.get(f)) for e in events for f in ("shape", "reading", "char")
               if e.payload.get(f) is not None and not is_legal_shape(e.payload.get(f))]
        if bad:
            detail = "; ".join(f"{eid}: {f}={v!r}" for eid, f, v in bad)
            raise BadRequest(f"字形字段不合法（不是单字，也不是合法多码位），拒绝写入：{detail}")
        self._warn_provenance(events)
        self._strict_provenance(events)
        gate = self._rev_gate(allow_u=False)  # 换图源（GUJI-748 §六）：切过的册，锚里页表 rev 不符的事件不许写；写口永久禁 u 档
        stale = [e for e in events if not gate.admits(e.kind, _target_dict(e.target))]
        if stale:
            ex = "、".join(f"{e.id}（{e.target.key}）" for e in stale[:3])
            raise BadRequest(f"{gate.note()}。拒绝写入 {len(stale)} 条，如 {ex}。这册已换图源、页号重编："
                             f"请在新产物上重新取格（锚由产物来历带 source_rev）；旧页号的裁决用 "
                             f"`guji cellvotes migrate` 按格级对照表迁移")
        from ..utils.cjk_compat import fold_compat
        for e in events:       # 人裁不写兼容汉字（福 U+FA1B → U+798F）
            for f in ("shape", "reading", "char"):
                if isinstance(e.payload.get(f), str):
                    e.payload[f] = fold_compat(e.payload[f])
        n = 0
        by_batch: dict[str, list[Event]] = {}
        for e in events:
            by_batch.setdefault(e.batch, []).append(e)
        from .lock import feedback_write_lock
        with feedback_write_lock(self.root):
            for batch, evs in by_batch.items():
                # 单字决定（confirm）2026-12-12 起不进 events/：写成 text_decision 表行放 decisions/pending/，
                # 由 `guji db push` 交中心库 `/v1/decision/submit`（见 `core.decision_rows`）。seq 碰撞判定两边一起看。
                # 只在已切换的数据目录（有 decisions/，切换后 `guji db pull` 建）这样写；没切的照旧写 events/，
                # 免得切换前用新版 cv 写的 confirm 进了 pending、旧 manager 推不上去。
                from ..core.decision_rows import event_dict_to_row, is_decision_event
                use_dec = self._uses_decisions and self.decisions_dir.is_dir()
                existing = {(e.batch, e.seq): e for e in self.read(batch, raw=True)}
                next_seq = max((s for (_, s) in existing), default=0) + 1
                for e in sorted(evs, key=lambda x: x.seq):
                    prior = existing.get((e.batch, e.seq))
                    if prior is not None:
                        if _same_content(prior, e):
                            continue
                        e = make_event(e.batch, next_seq, e.kind, e.target, e.payload,
                                      e.actor, e.source_format, e.ts, e.reviewer)
                    d = e.model_dump(mode="json")
                    if use_dec and is_decision_event(d):
                        path, line = self.pending_decision_path(batch), event_dict_to_row(d, ws="")
                    else:
                        path, line = self.batch_path(batch), d
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with open(path, "a", encoding="utf-8") as f:
                        f.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")
                    existing[(e.batch, e.seq)] = e
                    next_seq = max(next_seq, e.seq + 1)
                    n += 1
        return n

    def _warn_provenance(self, events: list[Event]) -> None:
        """裁定事件缺 `payload.level／by／channel` 只告警不拒（2026-11-27，计划 1.6；改必填是 2.4）。
        一次 append 只打一行：缺几条、缺哪些字段、哪几批。"""
        lack = [(e, m) for e in events if (m := missing_provenance(e))]
        self.provenance_missing = len(lack)
        if not lack:
            return
        fields = sorted({f for _, m in lack for f in m}, key=PROVENANCE_FIELDS.index)
        batches = sorted({e.batch for e, _ in lack})
        _log.warning("裁定事件缺来源字段 %s：%d 条（批次 %s%s）。新写的 confirm 请在 payload 写明 level／by／channel，"
                     "见 doc/formats/裁定事件规范.md §4.1", "／".join(fields), len(lack), "、".join(batches[:3]),
                     "…" if len(batches) > 3 else "")

    def _strict_provenance(self, events: list[Event]) -> None:
        """严格模式（**缺省开**，用户 2026-11-30 定「严格直接开」；环境变量 `GUJI_PROVENANCE_STRICT` 设为 0/false/no/off 才关）：
        定字类 confirm（`target.unit=cell`、`payload.v` 属 `STRICT_PROVENANCE_VERBS`）缺 `level／by／channel` 或取值非法 →
        `ValueError`，列出事件 id 与缺什么。**只查三个字段在不在、取值合不合法**；`level` 取 human 还是 ai 不拦（用户 11-30：
        具体 human 还是 ai 不重要，不再动）。批次名以 `~u`（u_migrate 的抄件）或 `~r`（rebase 的换算件）结尾的不拒：
        它们复制原 payload，存量 98% 没有三字段。用 `provenance()` 生成三字段即可过。"""
        if os.environ.get("GUJI_PROVENANCE_STRICT", "").strip().lower() in ("0", "false", "no", "off"):
            return
        bad: list[str] = []
        for e in events:
            if not is_ruling_event(e) or (e.payload or {}).get("v") not in STRICT_PROVENANCE_VERBS:
                continue
            if str(e.batch or "").endswith(STRICT_EXEMPT_BATCH_SUFFIXES):
                continue
            miss = missing_provenance(e)
            if miss:
                bad.append(f"{e.id}（缺/非法 {'、'.join(miss)}）")
        if bad:
            raise ValueError(f"来源三字段不合格（严格模式缺省开，GUJI_PROVENANCE_STRICT=0 可关），{len(bad)} 条裁定事件拒绝写入："
                             + "；".join(bad[:10]) + ("…" if len(bad) > 10 else "")
                             + "。见 doc/formats/裁定事件规范.md §4.1，用 `provenance()` 生成")

    def compact(self, batch: str, dry_run: bool = False) -> dict:
        """同一 target.key 的重复裁决只留**最后一条**（用户 2026-09-16）。

        重放语义（后到覆盖）一直是对的，日志膨胀才是问题：定字面板以前每点一次
        「提交裁决」，就把 `verdicts.current` 里**全部**裁决重写一遍——包括刚从
        服务端读回、本轮根本没动过的那些。实测 bxgb：1620 条 confirm 只覆盖 312
        个字位，`bxgb:3:1:19` 累计写了 13 次。前端已改成只发本轮动过的，这个方法
        是把**已经攒下的**重复压掉。

        ⚠️ **保留被留下那条的原 `id` 与 `seq`，绝不重编号**。幂等记账
        （`consumed/<consumer>.jsonl`）认的就是 `evt_<batch>_<seq>` 这个 id，
        重编会让已消费的事件对不上账，被当成新事件**再消费一遍**——压实本是
        为了消重，结果在下游制造重复，那就反了。

        分组键是 `(kind, target.unit, target.key)`：`cutline` 与字位裁决的 key
        形状相同（`bxgb:39:19:12`）而 unit 不同，混在一起会互相顶掉。
        """
        from .lock import feedback_write_lock
        with feedback_write_lock(self.root):
            evs = self._read_file(batch)        # 只压 events/ 里的；decisions/ 归中心库 text_decision，不在本地改
            if not evs:
                return {"batch": batch, "before": 0, "after": 0, "removed": 0, "dry_run": dry_run}
            keep: dict[tuple, Event] = {}
            for e in evs:                       # read() 已按 (batch, seq) 升序 → 后到覆盖
                keep[(e.kind, e.target.unit, e.target.key)] = e
            kept_ids = {e.id for e in keep.values()}
            out = [e for e in evs if e.id in kept_ids]
            res = {"batch": batch, "before": len(evs), "after": len(out),
                   "removed": len(evs) - len(out), "dry_run": dry_run}
            if dry_run or not res["removed"]:
                return res
            path = self.batch_path(batch)
            tmp = path.with_suffix(".jsonl.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                for e in out:                   # 原顺序、原 id、原 seq
                    f.write(json.dumps(e.model_dump(mode="json"), ensure_ascii=False,
                                       sort_keys=True) + "\n")
            os.replace(tmp, path)               # 原子替换：中途挂掉不会留半个日志
            return res

    def read(self, batch: str, raw: bool = False, _dec: dict | None = None) -> list[Event]:
        """读一批。缺省按换图源的页表 rev 判据过滤（`core.event_files`）：切过图源的册，锚里页表 rev
        不符的事件不返回。`raw=True` 原样全读，只给写入、压实、编号这类维护自身日志的地方用。

        `_dec`：内部用，`iter_all` 一次取好的 `_decision_events()`，逐批读时不必每批再扫一遍 decisions/。"""
        out = self._read_ungated(batch, _dec)
        if not out:
            return []
        out.sort(key=lambda e: e.order)
        return out if raw else self._gate(batch, out)

    def _read_ungated(self, batch: str, _dec: dict | None = None) -> list[Event]:
        """events/ 文件并 decisions/，不过换图源闸、不排序。并进来的决定事件给调用方各自一份拷贝（缓存里的是共享的）。"""
        out = self._read_file(batch)
        dec = (self._decision_events() if _dec is None else _dec).get(f"{self.safe_batch_name(batch)}.jsonl") if self._uses_decisions else None
        if dec:
            have = {e.id for e in out}
            out += [_clone_event(e) for e in dec if e.id not in have]
            # 同 id 两边都有：以 events/ 为准，但带上决定读口补的页表锚（`decision_rows.stamped_target`，康熙 03 #30900）
            dup = {e.id: e for e in dec if e.id in have}
            if dup:
                from ..core.decision_rows import stamped_target
                for j, e in enumerate(out):
                    d = dup.get(e.id)
                    if d is None:
                        continue
                    nt = stamped_target(e.target.model_dump(), d.target.model_dump())
                    if nt is not None:
                        out[j] = e.model_copy(update={"target": EventTarget.model_validate(nt)})
        return out

    def _read_file(self, batch: str) -> list[Event]:
        """只读 `events/<batch>.jsonl` 这一个文件（不并 decisions/），按 (batch, seq) 升序。"""
        path = self.batch_path(batch)
        if not path.exists():
            return []
        out = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(Event.model_validate_json(line))
        out.sort(key=lambda e: e.order)
        return out

    def _rev_gate(self, books_dir=_UNSET, *, allow_u: bool | None = None):
        """册 yaml 优先取和这份日志同一数据目录的 `books/`，没有再用工作区的。
        `books_dir` 调用方已找过（`sibling_books_dir`）就传进来，逐批读时不必每批再找一遍。"""
        from ..core.event_files import RevGate, revgate_allow_u_enabled, sibling_books_dir
        use_u = revgate_allow_u_enabled() if allow_u is None else bool(allow_u)
        return RevGate(
            sibling_books_dir(self.root / "events") if books_dir is _UNSET else books_dir,
            feedback_dir=(self.root if use_u else None),
            allow_u=use_u,
        )

    def _gate(self, batch: str, evs: list[Event]) -> list[Event]:
        """换图源的页表 rev 判据（`core.event_files.RevGate`）。丢掉的条数按批记在 `self.dropped`，
        给 `guji db status`、落票命令打印「N 条因页表 rev 不符不采信」用，不静默。
        """
        gate = self._rev_gate()
        out = [e for e in evs if gate.admits(e.kind, _target_dict(e.target))]
        if gate.dropped:
            self.dropped[batch] = dict(gate.dropped)
        else:
            self.dropped.pop(batch, None)
        return out

    def batches(self, _dec: dict | None = None) -> list[str]:
        d = self.events_dir
        names = {p.name for p in d.glob("*.jsonl")} if d.exists() else set()
        if self._uses_decisions:
            names |= set(self._decision_events() if _dec is None else _dec)   # 只在 decisions/ 里有的批（搬表后的纯定字批）
        return sorted(n[:-len(".jsonl")] for n in names)      # 按批名排，同搬表前

    def iter_all(self, raw: bool = False) -> Iterator[Event]:
        dec = self._decision_events()                  # 整遍读只扫一次 decisions/（2026-12-17，原先每批各扫一次）
        for b in self.batches(dec):
            yield from self.read(b, raw=raw, _dec=dec)

    def read_cached(self, batch: str) -> list[Event]:
        """同 `read()`，但按批次文件的 (大小, mtime_ns) 记住解析结果，文件一动就重读。

        为什么（2026-10-20）：Step7 每页要把全书人裁事件读三遍（`lookup.human_chars` 一遍、
        `bindings.book_bindings` 算缓存键两遍），vol04 约 3.8 万条，pydantic 逐行解析每页约 1.7 s，
        占 seed_admit 每页耗时一半以上——而一次跑批里事件文件基本不变。

        ⚠️ 返回的是**共享对象**，调用方只许读、不许改（改了会串到别的调用方）。所以只给审过的
        只读热点用，别的地方照旧 `read()`／`iter_all()`。"""
        return list(self._read_cached(batch, _UNSET))   # 给调用方一份新列表（事件对象仍共享、只读）

    def _read_cached(self, batch: str, books_dir) -> list[Event]:
        path = self.batch_path(batch)
        try:
            st = path.stat()
            fsig = (st.st_size, st.st_mtime_ns)
        except FileNotFoundError:
            fsig = None
        dsig = self._decision_sig()
        if fsig is None and (not self._uses_decisions or f"{self.safe_batch_name(batch)}.jsonl" not in self._decision_events()):
            return _NO_EVENTS     # 共享的空表（只读）：`cached_parts` 的调用方拿列表身份当「没变」的记号
        key, sig = str(path), (fsig, dsig)
        hit = _READ_CACHE.get(key)
        if hit is None or hit[0] != sig:
            hit = [sig, sorted(self._read_ungated(batch), key=lambda e: e.order), None]   # 缓存原样解析结果；判据每次现判（册 yaml 可能刚切）
            _READ_CACHE[key] = hit
        return self._gate_cached(batch, hit, books_dir)

    def _gate_cached(self, batch: str, hit: list, books_dir) -> list[Event]:
        """同 `_gate`，但记住上一次的过闸结果（2026-11-04，seed_admit 每页把全部事件过五遍闸，殿本每页约 0.2 s）。

        一条事件采不采信只看它自己（种类、锚）和它那一册 yaml 的 `source_rev`（`RevGate.admits`）。所以记下
        上一次问过的每一册当时的 rev（连兼容 rev）：这回同一个 yaml 目录、问过的每一册 rev 都没变，结果必然逐条相同，直接用；
        有一册变了（换图源刚切了 yaml）就整批重判。rev 本身按 yaml 的 (mtime, 大小) 缓存，问一遍只 stat。
        `allow_u=True` 时缓存键另含 `allow_u` 与各册身份账签名（见 `RevGate.sig`）；关时签名形状不变。"""
        gate = self._rev_gate(books_dir)
        ps = getattr(self, "_pass", None)
        if ps is not None:
            gs = ps["gsig"].setdefault((str(gate.books_dir), gate.allow_u), {})
            _sig0 = gate.sig
            gate.sig = lambda b: gs[b] if b in gs else gs.setdefault(b, _sig0(b))   # 本实例专用，判完即弃
        memo = hit[2]
        if gate.allow_u:
            hit_ok = (memo is not None and len(memo) == 5 and memo[0] == gate.books_dir
                      and memo[4] is True and all(gate.sig(b) == r for b, r in memo[1].items()))
        else:
            hit_ok = (memo is not None and len(memo) == 4 and memo[0] == gate.books_dir
                      and all(gate.sig(b) == r for b, r in memo[1].items()))
        if hit_ok:
            out, dropped = memo[2], memo[3]
        else:
            out = [e for e in hit[1] if gate.admits(e.kind, _target_dict(e.target))]
            dropped = dict(gate.dropped)
            sig_map = {b: gate.sig(b) for b in gate._rev}
            hit[2] = ((gate.books_dir, sig_map, out, dropped, True)
                      if gate.allow_u else (gate.books_dir, sig_map, out, dropped))
        if dropped:
            self.dropped[batch] = dict(dropped)
        else:
            self.dropped.pop(batch, None)
        return out

    def iter_all_cached(self) -> Iterator[Event]:
        """`iter_all()` 的缓存版，规矩同 `read_cached()`：只读。"""
        for part in self.cached_parts():
            yield from part

    def cached_parts(self) -> list[list[Event]]:
        """逐批的过闸结果（`_read_cached`，**共享对象**，只读）。文件与各册 rev 都没变时，同一批每次给回同一个列表对象，
        调用方可以拿列表的身份当「这批没变」的记号（`bindings._book_events`，CV0 2027-01-01）。"""
        from ..core.event_files import sibling_books_dir
        books_dir = sibling_books_dir(self.events_dir)      # 一遍只找一次（每批都一样）
        # 一遍之内：决定文件签名、各册判据（册 yaml rev、身份账签名）各只核一次，不再每批重核（CV0 2027-01-01）
        self._pass = {"gsig": {}}
        try:
            return [self._read_cached(b, books_dir) for b in self.batches()]
        finally:
            self._pass = None

    def latest_seq(self, batch: str) -> int:
        evs = self.read(batch, raw=True)
        return max((e.seq for e in evs), default=0)

    def resolve(self, batch: str | None = None, kinds: Iterable[str] | None = None,
                unit: str | None = None) -> dict[str, Event]:
        """按 `replay_key` 升序重放，返回每个 target.key 的**最终**事件（后到覆盖）。

        `kinds`／`unit` 给了就只看这些事件：切线（`unit=boundary`）与定字（`unit=cell`）的 key
        长得一样（`vol02:87:2:10`），不过滤的话一条切线会顶掉同 key 的定字裁决。"""
        evs = self.read(batch) if batch else self.iter_all()
        want = set(kinds) if kinds is not None else None
        out: dict[str, Event] = {}
        for e in sorted(evs, key=replay_key):
            if (want is None or e.kind in want) and (unit is None or e.target.unit == unit):
                out[e.target.key] = e
        return out

    # ── 幂等消费 ─────────────────────────────────────────────────────
    def consumers(self) -> list[str]:
        """记账目录里实际存在的消费者名。

        2026-09-18 加：`refresh_counts` 原先写死 `{"gold_add", "glyphdb"}` 两个名字，
        而真实记账文件叫 **`glyphdb_admit`**——`consumed_ids("glyphdb")` 恒返回空集，
        定字裁决的消费数一直算作 0；另外还漏了 `crop_exclude` / `product_invalidate`。
        写死名字就会随消费者改名而静默失准，改成按目录实际内容取。
        """
        d = self.consumed_dir
        if not d.exists():
            return []
        return sorted(p.stem for p in d.glob("*.jsonl"))

    def consumed_ids(self, consumer: str) -> frozenset[str]:
        """记账过的事件 id。按文件 (mtime, size) 缓存（2026-09-26）：gold_add 的记账
        1 MB+、6 万行，控制台每存一条裁决都要读好几份，占保存耗时的三分之一。
        `mark_consumed` 追加写会改 mtime/size，缓存自然失效。"""
        path = self.consumed_dir / f"{consumer}.jsonl"
        if not path.exists():
            return frozenset()
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size)
        hit = _CONSUMED_CACHE.get(key)
        if hit is not None:
            return hit
        ids = set()
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    ids.add(json.loads(line)["event"])
        for k in [k for k in _CONSUMED_CACHE if k[0] == key[0]]:
            del _CONSUMED_CACHE[k]
        _CONSUMED_CACHE[key] = frozenset(ids)
        return _CONSUMED_CACHE[key]

    def mark_consumed(self, consumer: str, events: Iterable[Event], note: str = "") -> int:
        events = list(events)
        if not events:
            return 0
        from .lock import feedback_write_lock
        with feedback_write_lock(self.root):
            path = self.consumed_dir / f"{consumer}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            ts = _now()
            with open(path, "a", encoding="utf-8") as f:
                for e in events:
                    f.write(json.dumps({"event": e.id, "ts": ts, "note": note},
                                       ensure_ascii=False) + "\n")
        return len(events)

    def pending(self, consumer: str, batch: str | None = None) -> list[Event]:
        done = self.consumed_ids(consumer)
        evs = sorted(self.read(batch) if batch else self.iter_all(), key=replay_key)
        return [e for e in evs if e.id not in done]


def iter_events_readonly(log) -> "Iterator[Event]":
    """只读遍历全部事件：`log` 有缓存版就用缓存版（见 `EventLog.read_cached`），测试替身没有就退回 `iter_all()`。"""
    f = getattr(log, "iter_all_cached", None)
    return f() if f is not None else log.iter_all()
