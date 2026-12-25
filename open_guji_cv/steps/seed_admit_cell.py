"""收尾 char_decide 的逐字格准入（自 `seed_admit._run_page` 的主循环体逐字搬出，2026-12-15 CV4 整理第一步：只拆分、不改逻辑）。

`_run_page` 里「逐列逐格」的大循环原来占 520 多行；现在每格的判断在 `admit_cell`：人裁／排除名单／库判决（`admission_decision`）／
整理本与上下文／铁证／近似指纹各道，最后追加一条 `AdmitRec`。页级的只读表（amap／dmap／mmap／人裁表等）打包成 `CellEnv`
传入；四个页头计数（n_auto／n_review／n_excluded／n_seed）进出。次序即语义。函数体与原来逐字相同（缩进少两级）。
"""

from __future__ import annotations

import functools
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import seed_admit_common as _C
from ..clustering.seeding import NEAR_FORM_CHARS, admission_decision
from ..clustering.variant_form import decide_form, group_forms
from ..products.kinds.recog import AdmitRec
from ..utils.gap import GAP_CHARS
from ..utils.ji_yi_si import FAMILY as _JYS
from .seed_admit_common import _direct_variant_edge, _parse_carved_pairs, _parse_follow_ref, unknown_guard
from .seed_admit_pick import (
    _CORPUS_CHANNELS,
    _JUAN_DOUBTS,
    _JUAN_FORMS,
    _PairAwareMap,
    _SOLO_CHANNELS,
    _after_number,
    _approx_hit,
    _context_lib_dissent,
    _context_variant_tie,
    _image_ranks,
    _iron_confusable_witness,
    _iron_coord_dissent,
    _iron_ctx_dissent,
    _iron_decide,
    _nm_runner_gap,
    _pick_char,
    _pure_pair_cell,
    _ref_ctx_carved,
    _same_column_exemplar,
    _solo_coord_dissented,
    _solo_ctx_vetoed,
    _trusted_variant_edge,
    _variant_indirect,
)
from .seed_admit_post import _coord_refs
from .seed_admit_reasons import _context_guard, _doubts, _garble_guard


@dataclass
class CellEnv:
    """逐格准入要读的页级表（只读，除了 `patch_missing`／`iron_*` 等页内累积字典按引用就地写）；字段名＝原 `_run_page` 局部变量名。"""
    _aref: Any
    _ex_records: Any
    always: Any
    amap: Any
    apx_ids: Any
    apx_only: Any
    coord_cache: Any
    coord_conflict: Any
    ctx: Any
    dmap: Any
    excluded: Any
    excluded_note: Any
    human_nochar: Any
    human_shapes: Any
    human_texts: Any
    imap: Any
    iron_cp_tie: Any
    iron_ctx: Any
    iron_ex_missing: Any
    iron_ns: Any
    iron_scale: Any
    ledger: Any
    mmap: Any
    occ: Any
    omap: Any
    os_claims: Any
    p: Any
    page: Any
    page_last_id: Any
    patch_missing: Any
    seed_cells: Any
    soft_patch: Any
    vmap: Any


def _pin_level_ev(human_texts, cell_id, ht) -> dict:
    """人裁通道格的钉级别（`evidence.pin_level`，CV4 12-22）：`human`＝人裁，`ai`＝AI 钉（level=ai，如「AI文意多数放行」批）；
    字来自字形库 provenance='human' 记录、事件里没有这格的（`ht` 空）记 `library`——这一类**级别未知**：库里 human 由 `glyphdb_admit` 写，人裁与 level=ai 的钉都进（`counts_as_pin`），机器自动补刻例（`provenance=auto`、lib_backfill）不进；事件在、但级别优先关着（`GUJI_PIN_LEVELS=0`）读不到级别的不写。
    `channel`／`provenance` 仍记 human 不动（下游老读法照旧）；要分人裁与 AI 钉读这一项。"""
    if not ht:
        return {"pin_level": "library"}
    lv = (getattr(human_texts, "levels", None) or {}).get(cell_id)
    return {"pin_level": lv} if lv else {}


NON_VARIANT_PATH = Path(__file__).resolve().parents[2] / "config" / "dicts" / "non_variant_pairs.json"


@functools.lru_cache(maxsize=1)
def non_variant_pairs() -> frozenset:
    """`config/dicts/non_variant_pairs.json`：异体关系图有边、实为通假／异义（按文意判）的字对，不当同义异体拦。guji-manager 读同一份。"""
    try:
        cfg = json.loads(NON_VARIANT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    return frozenset(frozenset(it["pair"]) for it in cfg.get("pairs") or [] if len(it.get("pair") or "") == 2)


#: 事件 `payload.basis_class` 的六类依据（协调者 2026-12-24 定；只看这个字段，`basis` 是给人看的说明）。
BASIS_CLASSES = ("文意", "全书固定写法", "整理本同字", "机器首选同字", "机器测量", "用户定口径")


AI_PIN_EXEMPT_CELLS_PATH = NON_VARIANT_PATH.with_name("ai_pin_exempt_cells.tsv")


@functools.lru_cache(maxsize=None)
def ai_pin_exempt_cells() -> frozenset:
    """按格例外 `{(u 或 格号, AI 批名, 字)}`：用户定口径／人裁／已过门槛的机器测量，协调者令按格列、不按批名整批放。"""
    out = set()
    for line in AI_PIN_EXEMPT_CELLS_PATH.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            u, cell, batch, ch = line.split("\t")[:4]
            out.add((int(u) if u else cell, batch, ch))
    return frozenset(out)


def ai_pin_hold(p, human_texts, cell_id: str, ch: str, canon=None, cands=(), ref: str | None = None) -> dict | None:
    """`cell_id` 的现役 AI 钉该不该退待审；该退返回 `{doubt, why, batch}`。`cands`＝识字候选字（首位在前），`ref`＝整理本对位字。

    同义异体**按格判**：这一格两个形之间真有争议（库前 3 或整理本出现了登记异体伴字）才退；库首位就是钉的字算有字形依据，不退。
    识字候选和整理本两样都缺时不能当「没有争议」，钉字有异体伴字就退；只缺一样按有的那样判。
    通假／异义对（`non_variant_pairs`）不算同义异体，但库首位是另一字时按刻的字挂待审。用户确认过／点名豁免的批次、`basis_class=用户定口径` 不退。"""
    from ..feedback.lookup import USER_CONFIRMED_AI_BATCHES
    pin = (getattr(human_texts, "ai_pins", None) or {}).get(cell_id)
    if not pin or pin[0] != ch:
        return None
    _, payload, batch = pin[:3]
    u = pin[3] if len(pin) > 3 else None
    if any((k, batch, ch) in ai_pin_exempt_cells() for k in (u, cell_id) if k is not None):
        return None
    exempt = set(USER_CONFIRMED_AI_BATCHES) | {x.strip() for x in str(getattr(p, "ai_pin_exempt_batches", "") or "").split(",") if x.strip()}
    basis_class = str(payload.get("basis_class") or "")
    if batch in exempt or basis_class == "用户定口径":
        return None
    top = cands[0] if cands else None
    if getattr(p, "ai_pin_variant_hold", True) and top != ch:
        from .seed_admit_pick import variant_partners
        nv = non_variant_pairs()
        if top and frozenset((ch, top)) in nv:
            # 刻本常刻「解」而意思是「懈」，按文意会把刻的字改成本字
            return {"doubt": "variant_tie", "why": "通假对上的 AI 钉与识字首选不同", "batch": batch, "rival": [top]}
        seen = {c for c in [*cands[:3], ref] if c}
        all_partners = [c for c in variant_partners(ch) if frozenset((c, ch)) not in nv
                        and not (canon and canon(c) == canon(ch))]
        partners = [c for c in all_partners if c in seen]
        if partners:
            return {"doubt": "variant_tie", "why": "登记异体对上的 AI 钉", "batch": batch, "rival": sorted(partners)}
        # 识字候选和整理本对位两样都缺，判不了，不能当「没有争议」：异体对上的字退；只缺一样按有的那样判
        if all_partners and not cands and not ref:
            return {"doubt": "variant_tie", "why": "异体对上的 AI 钉，识字候选和整理本都缺", "batch": batch, "rival": sorted(all_partners)}
    if getattr(p, "ai_pin_require_basis", False):
        ok = (basis_class in ("文意", "全书固定写法", "机器测量")
              or (basis_class == "整理本同字" and ref == ch) or (basis_class == "机器首选同字" and top == ch)
              or (bool(payload.get("landed_only")) and top == ch))      # 只认已落字的补记（manager basis-supplement）：首选仍是这个字就不退，重跑后首选变了按没依据
        if not ok:
            return {"doubt": "ai_no_basis", "why": "AI 钉没有看图以外的依据", "batch": batch, "basis_class": basis_class}
    return None


def admit_cell(env: CellEnv, cc, r, recs, note_char, n_auto, n_review, n_excluded, n_seed):
    """一个字格的准入（主循环体：人裁／排除名单／库判决／各通道／上下文／铁证／近似指纹 → 追加一条 AdmitRec）。

    自 `SeedAdmitStep._run_page` 的逐格循环体逐字搬出（2026-12-15 CV4 整理，纯搬家、逻辑未改）：页级只读表经 `CellEnv`
    传入并在函数头解包（名字与原局部变量相同）；原循环里的 `continue` 改成 `return n_auto, n_review, n_excluded, n_seed`；返回四个页头计数。"""
    _aref = env._aref
    _ex_records = env._ex_records
    always = env.always
    amap = env.amap
    apx_ids = env.apx_ids
    apx_only = env.apx_only
    coord_cache = env.coord_cache
    coord_conflict = env.coord_conflict
    ctx = env.ctx
    dmap = env.dmap
    excluded = env.excluded
    excluded_note = env.excluded_note
    human_nochar = env.human_nochar
    human_shapes = env.human_shapes
    human_texts = env.human_texts
    imap = env.imap
    iron_cp_tie = env.iron_cp_tie
    iron_ctx = env.iron_ctx
    iron_ex_missing = env.iron_ex_missing
    iron_ns = env.iron_ns
    iron_scale = env.iron_scale
    ledger = env.ledger
    mmap = env.mmap
    occ = env.occ
    omap = env.omap
    os_claims = env.os_claims
    p = env.p
    page = env.page
    page_last_id = env.page_last_id
    patch_missing = env.patch_missing
    seed_cells = env.seed_cells
    soft_patch = env.soft_patch
    vmap = env.vmap
    # 排除名单命中：这块图人已判过切坏/带残留/非字。既不进库也不出
    # 审查卡，只落一行留账（v1 的 seeding 同款处理）。放在最前面——
    # 后面那些证据都建立在「这块图是完整的一个字」之上，图都不成立
    # 就没什么可判的。
    if r.id in human_nochar and r.id not in excluded:
        # 无字人裁（按 u 绑到现格，human_by_u 开时）：同排除名单的人判图形／非字——名单按事件原编号记，
        # 格号变了挂不上，这里按绑后的现格号补上（CV4 12-02，史記 22:83:7:9a、38:51:3:21a）
        n_excluded += 1
        hn = human_nochar[r.id]
        evd = {"excluded": f"human:{hn.get('v')}",
               "human_nochar": {k: hn.get(k) for k in ("event", "prev")}}
        damaged = hn.get("v") == "damaged"       # 原图破损：字位占住、出 □（同下面排除名单那路）
        if damaged:
            evd["damaged"] = True
            if hn.get("guess"):
                evd["guess"] = hn["guess"]
        recs.append(AdmitRec(
            id=r.id, slot=r.slot, sub=r.sub, admit=False,
            channel=None, char=("□" if damaged else None), provenance="",
            doubts=["excluded"],
            evidence=evd))
        return n_auto, n_review, n_excluded, n_seed
    if r.id in excluded:
        n_excluded += 1
        # 原图破损档（2026-09-19）：字位**占住**，文本层出 `□`，
        # 人给的 `guess`（最像哪个字）挂在 evidence 上供渲染括注。
        # 与其余排除原因（切坏/非字）不同——那些是「这块图不可用」，
        # 这一档是「原刻就残，字确实在这儿但认不出」，字位不能消失，
        # 否则整列字数对不上（cv-segmentation §九 的逐列对账）。
        exrec = _ex_records().get(r.id, {})
        damaged = exrec.get("reason") == "damaged"
        guess = ""
        for tag in exrec.get("evidence") or []:
            if isinstance(tag, str) and tag.startswith("guess="):
                guess = tag[6:]
        evd = {"excluded": excluded_note(r.id)}
        if damaged:
            evd["damaged"] = True
            if guess:
                evd["guess"] = guess
        elif exrec.get("reason") != "not_a_char":
            # 切坏／裁坏（seg_defect／crop_defect）但人已给了字（overview#403 缺口 B）：
            # 图块照旧不进库、不出卡，字挂在 evidence 上供文本层出字——「不入库」说的是
            # 这块图不当范本，不是「这个字没定」（同 `lookup.human_chars` 的口径）。
            hs_x, ht_x = human_shapes.get(r.id), human_texts.get(r.id)
            hc = ht_x if (ht_x and hs_x in _JYS and ht_x in _JYS) else (hs_x or ht_x)
            if hc:
                evd["human_char"] = hc
        recs.append(AdmitRec(
            id=r.id, slot=r.slot, sub=r.sub, admit=False,
            channel=None, char=("□" if damaged else None), provenance="",
            doubts=["excluded"],
            evidence=evd))
        return n_auto, n_review, n_excluded, n_seed
    # 人裁过的位：一票定案，后面所有自动通道都不再看（2026-09-06）。
    # 人是**看着图**判的，库匹配/上下文/整理本对齐全是间接证据；实测
    # vol02:18:9:5 图上刻 曾、用户裁 曾 已进库，整理本这一处印 會，
    # `context` 通道就把它放行成了 會——人裁被机器覆盖，判据 A 的
    # 「对你的裁决」掉到 210/211。放在排除名单之后、其余通道之前。
    hs = human_shapes.get(r.id)
    ht = human_texts.get(r.id)
    # AI 级钉（level=ai）不当人裁一票定案：登记异体对上一律退待审；开了 `ai_pin_require_basis` 时没有看图以外依据的也退（CV0 2026-12-24，用户同日「AI 只看图不算依据」）。
    if ht and not hs and r.id not in seed_cells:
        why = ai_pin_hold(env.p, human_texts, r.id, ht, getattr(getattr(env.ctx, "book", None), "canonical_char", None),
                          [c for c, _v in r.candidates[:3]], (amap.get(r.id) or (None,))[0])
        if why:
            n_review += 1
            recs.append(AdmitRec(
                id=r.id, slot=r.slot, sub=r.sub, admit=False, channel=None, char=ht, provenance="",
                doubts=[why["doubt"]], evidence={"pin_level": "ai", "ai_pin_hold": why}))
            return n_auto, n_review, n_excluded, n_seed
    if hs or ht:
        n_auto += 1
        # 字优先取库里那份（进库时经过清洗）；库里没有（人勾了不入库）就取事件里的。
        # 己/已/巳 例外：事件侧已按人当时的文意判断归好（`lookup.human_chars`），
        # 库里存的可能是「看着像的那个」——本族字形不分，取事件的（utils/ji_yi_si.py）。
        char = ht if (ht and hs in _JYS and ht in _JYS) else (hs or ht)
        if r.id in seed_cells and not hs:
            # 冷启动种子（字形卡页人点，不是对这格上下文的人裁）：默认仍给种子字，但标 provenance=seed、不当人裁；
            # 文意缓存读口照读，AI 高置信判字≠种子字时由 `_seed_wenyi_pass` 挂待审
            n_seed += 1
            recs.append(AdmitRec(
                id=r.id, slot=r.slot, sub=r.sub, admit=True,
                channel="seed", char=char,
                provenance="seed", doubts=[],
                evidence={"seed": True, "seed_event": seed_cells[r.id].get("event")}))
            return n_auto, n_review, n_excluded, n_seed
        recs.append(AdmitRec(
            id=r.id, slot=r.slot, sub=r.sub, admit=True,
            channel="human", char=char,
            provenance="human", doubts=[],
            evidence={"human": True, **({} if hs else {"no_glyph_lib": True}),
                      **_pin_level_ev(human_texts, r.id, ht)}))
        return n_auto, n_review, n_excluded, n_seed
    # 印章／污损遮挡：一律不放行、不进库，默认字取整理本（坐标对位优先）。
    # 放在人裁之后——人已经看着图定过的字照旧一票定案。
    if r.id in occ:
        n_review += 1
        dens, dflt, via = occ[r.id]
        oev = {"density": round(dens, 2), "via": via}
        if via == "coord_blank":
            oev["ref_blank"] = True
        recs.append(AdmitRec(
            id=r.id, slot=r.slot, sub=r.sub, admit=False, channel=None,
            char=dflt, provenance="", doubts=["occluded"],
            evidence={"verdict": r.verdict, "cov": r.cov, "occluded": oev}))
        return n_auto, n_review, n_excluded, n_seed
    o = omap.get(r.id)
    # OCR 只供候选，**置信度不参与任何自动判断**（见模块头）
    ocr_in = ({"char": o.topk[0][0], "prob": o.topk[0][1]}
              if o and o.topk else None)
    # **near_form 疑问要自己判**（2026-09-04 修）。`judge_doubts`
    # 在 v1 里靠整理本/载体产出六条疑问，这里没有整理本，但
    # `near_form` 只看候选字属不属于形近家族，自己就能判——
    # 不判的话 `admission_decision` 的形近防线整条失效。
    # 实锤：vol01:151:8:4 库候选 諭 0.9923 / 論 0.9898 只差
    # 0.0025，matcher 已把它从 same 降档 unsure（但 guard 字段
    # 是 None，v1 就没填），match_solo 只看 cov ≥ 0.99 就放行，
    # 结果把「論」认成「諭」——**dev_set 1619 条金标里唯一的错**。
    cand_chars = {c for c, _v in r.candidates[:3]}
    if r.char:
        cand_chars.add(r.char)
    # 注意口径：`near_form` ＝ 候选前三＋本格字里**任一**个属**手工形近表**（NEVER_MATCH_FAMILIES，20 对）。
    # 它不要求那个字是真字、也不要求与整理本字成对，所以「家族字碰巧排进候选」也会记；
    # 与匹配层 `guard=never_match`（三表并集）、待审原因 N01（参校字与候选成表内对）是三个不同口径，
    # 见 guji-manager doc/01-粗校/待审原因/near_form_guard/流程.md 第一节。
    doubts = (["near_form"] if cand_chars & NEAR_FORM_CHARS else [])
    # 整理本这一路（2026-09-04 接上）。v1 标定过 match_ref 144/144、
    # match_replace 70/70、match_margin 102/102，靠的就是「文本证据 ×
    # 形状证据同源性为零」；v2 此前一直传 align_char=None，这些通道
    # 一条都没生效，于是每个库 unsure 都要人点。
    # replace 段照 v1 记 DOUBT_REPLACE_ALIGN（那层有独立的更严闸）。
    al = amap.get(r.id)
    align_char = al[0] if al else None
    if al and al[1] == "replace":
        doubts.append("replace_align")
    note_ch = note_char.get(r.id)
    # 账本人确认过的 T2 对（variant_strategy.md §4.3 第 6 行）：两头都是正字、
    # 语义表不合并（注/註、鍾/鐘），但本书人裁明确记过「刻 X 读 Y」——对这一位
    # 把 X 当 Y 的同义看，让 match_ref / match_replace 照常评。只影响这一次调用。
    lib_top = r.char or (r.candidates[0][0] if r.candidates else None)
    vm_here = vmap
    if (align_char and lib_top and lib_top != align_char
            and vmap.semantic(lib_top) != vmap.semantic(align_char)
            and ledger.pair_confirmed(lib_top, align_char)):
        vm_here = _PairAwareMap(vmap, {lib_top: vmap.semantic(align_char)})
    ok, channel = admission_decision(
        ocr=ocr_in, align_char=align_char, ref_char=None,
        doubts=doubts, vmap=vm_here,
        match_char=r.char if r.verdict == "same" else None,
        match_candidates=list(r.candidates),
        match_guard=r.guard, match_wmax=r.wmax,
        solo_cov=p.solo_cov)
    # 书级收紧（overview#155）：关通道 / match_solo 形近闸。放在所有兜底通道之前，
    # 作废的格后面仍可能被别的独立证据接住。
    if (ok and p.solo_ctx_veto and channel in _SOLO_CHANNELS
          and _solo_ctx_vetoed(dmap.get(r.id), r.candidates, vm_here, p.solo_ctx_veto)):
        ok, channel = False, None
        doubts.append("solo_ctx_veto")
    elif (ok and p.solo_coord_dissent and channel in _SOLO_CHANNELS
          and _solo_coord_dissented(r, vm_here, _coord_refs(ctx, page, coord_cache))):
        ok, channel = False, None
        doubts.append("solo_coord_dissent")
    elif (ok and p.solo_self_exemplar and channel in _SOLO_CHANNELS
          and _same_column_exemplar(r.id, getattr(r, "matched_id", None))):
        ok, channel = False, None
        doubts.append("solo_self_exemplar")
    # 异体等价只经间接路径成立的撤回（`variant_indirect_guard`）。库形取
    # 这几条通道自己比的那个字：match_ref 库 same 时是 r.char，其余是 cov 最高的候选。
    if (ok and align_char and r.candidates
            and channel in ("match_ref", "match_replace", "match_margin")):
        _shape = (r.char if channel == "match_ref" and r.verdict == "same" and r.char
                  else max(r.candidates, key=lambda t: t[1])[0])
        if _variant_indirect(_shape, align_char, ledger, ctx.book):
            ok, channel = False, None
            doubts.append("variant_indirect")
    # 库 × 整理本不放两路对位打架的格（A23 2026-10-23，常开、无开关）：`align_ref.coord_conflict_ids`
    # 里坐标字≠现役 equal 字的格，现役字恰是存疑那一路，「库 top == 现役字」不再是两路独立证据
    # （vol14 cv0.5.9：60:1:5 拱→撰，库 撰 0.9393／撤 0.9391；103:2:7 双行小注两字被切一格，库 diff 仍放「中」）。
    # 只拦 match_ref；落人审，doubt `coord_conflict`。vol14 两版产物回放每版拦 8 格，看图确认拦中 2 个真错、误伤 1。
    if ok and channel == "match_ref" and r.id in coord_conflict:
        ok, channel = False, None
        doubts.append("coord_conflict")
    if ok and channel == "match_ref" and p.match_ref_diff_guard and r.verdict == "diff":
        ok, channel = False, None
        doubts.append("match_ref_diff")
    if (ok and channel == "match_ref" and p.match_ref_nm_gap > 0 and r.guard == "never_match"
            and _nm_runner_gap(r.candidates, vm_here) < p.match_ref_nm_gap):
        ok, channel = False, None
        doubts.append("match_ref_nm_gap")
    # ── 版本注闭集通道 note_lexicon（2026-09-06）──────────
    # 走到这里还没放行、而段级匹配给出了读法时补一刀。判据与
    # match_ref 同构（文本证据 × 形状证据、来源独立），但证据来自
    # **整段**而不是单格，所以另立通道名，出了错能按通道归因。
    # 四条护栏：
    #   1. 只对夹注格（sub 非空）——正文有整理本逐字对齐，用不着它；
    #   2. 库候选里要有语义同字的（形状不背书就不算两路互证）；
    #   3. 形近家族、never_match/db_inconsistent 护栏照拦；
    #   4. always_review 的字不碰（下面那道闸也会再拦一次）。
    #   5. **字级证据强时不许短语改写字形**（2026-09-06 异体字线实锤）：
    #      vol02:157:2:12b 库判 same cov 0.9984、OCR top1 也同字，两路形状
    #      证据一致，而短语把它读成了别的字——产物因此留下一条假转换，
    #      在账本的「关系图外转换对」才露头。段级匹配的价值是「整段比逐字稳」，
    #      但短语只差一个字也能匹配上，于是那个字被短语的读法改写。
    #      所以：库 same 且 cov ≥ solo_cov 时，短语只能**同意**不能**改写**。
    #      全书实测该通道只放行 5 条，加这条护栏一条都不损失。
    lib_same_strong = (r.verdict == "same" and r.char
                       and r.cov >= p.solo_cov)
    if (not ok and note_ch and r.sub
            and r.guard is None
            and "db_inconsistent" not in doubts
            and not (lib_same_strong
                     and vmap.semantic(r.char) != vmap.semantic(note_ch))):
        cands_sem = {vmap.semantic(c) for c, _v in r.candidates[:5]}
        if (vmap.semantic(note_ch) in cands_sem
                and note_ch not in NEAR_FORM_CHARS):
            ok, channel = True, "note_lexicon"
            align_char = align_char or note_ch
    # 己/已/巳 不采信字形/OCR 通道的判决（用户 2026-09-04 定，2026-09-11
    # 改口己也算同词异写）。这几个字的字形与文意会分岔，字形层护栏拦不住
    # align×库 这种跨源一致，任何自动通道都不该替人决定读法——但清空判决
    # 不等于直接人审，下面 split_ref/context 两条通道仍可能重新放行。
    if (align_char in always
            or (r.candidates and r.candidates[0][0] in always)
            or (r.char in always)):
        if align_char in always:
            # 己已巳：字形只定「是这一族」，哪个字按上下文（用户 2026-09-06 / 09-26）。
            # 这里先放行、字取整理本；页末 `group_flow`（jys 组）按文意复核，没文意证据或文意给了别的字就降审。
            ok, channel = True, "split_ref"
        elif ok:
            ok, channel = False, None

    char = _pick_char(
        ok=ok, channel=channel, align_char=align_char,
        match_char=r.char, verdict=r.verdict,
        candidates=list(r.candidates))
    # note_lexicon 只定「读法」（哪个字），形（刻本刻的是异体里的哪一个）看库：库首位与短语字同义、字面不同时，
    # 取库首位的形（异体看刻形，Sheldon 11-24 复核殿本 𨽾→𨽻 6 格：库首位 𨽾 cov 0.97，短语写的是 𨽻）
    if (ok and channel == "note_lexicon" and p.note_lexicon_lib_form and r.candidates and char
            and r.candidates[0][0] != char and r.candidates[0][0] not in NEAR_FORM_CHARS
            and vm_here.semantic(r.candidates[0][0]) == vm_here.semantic(char)):
        char = r.candidates[0][0]
    if channel == "split_ref":
        # 己/已/巳：刻本三字刻法常不分，库 top1 定不了是哪个字，先取整理本字；
        # 页末 `group_flow`（jys 组）再按文意复核。
        char = align_char
    # variant_form 分支要用**改名前**的 channel 判——见下面「⚠️ dual 档判 variant_form
    # 判早了」。这里先存一份，改名（下一段）之后再用它，别被 "dual" 字符串盖掉。
    is_corpus_channel = channel in _CORPUS_CHANNELS
    # `admission_decision` 给 dual 档返回 None（历史口径，别去改它
    # ——`_pick_char` 与 seeding 的一串标定注释都按 None 写的）。但
    # **产物里不许有匿名准入**：每条自动进库都得说清走的哪条通道，
    # 否则出了错没法按通道归因（test_seed_admit_step 有护栏）。
    # 所以在取完字之后、写产物之前补上名字。
    if ok and channel is None:
        channel = "dual"
    prov = "match" if ok else ""
    # 「义定形未定」（2026-09-05，variant_strategy.md §4.2）：整理本通道
    # 放行的、库又没下 same 断言的位，`_pick_char` 把整理本形当成了刻本形。
    # 整理本对多数组只用一种形，它定得了义定不了形——刻 髪 存 髮 就是这么
    # 来的。组里有 ≥2 个可能的形时，用形状证据（库候选 / 组内三源检索）
    # 定形；定不了就落人审，卡片只列组内的形，人点一次账本就记住。
    #
    # ⚠️ dual 档判 variant_form 判早了（2026-09-06 实锤）：本该判的是
    # 「这条通道用没用整理本」，但这里一度直接拿**改名后**的 channel 去比
    # `_CORPUS_CHANNELS`（里面收的是 None，不是字符串 "dual"），于是 dual
    # 档永远进不了这个分支——隸/𨽾、變/𠮓 这些账本已经改判优先形（preferred=
    # 𨽾/𠮓）的组，dual 位还是照写库 unsure 时的整理本形，E 报 82/91 才发现。
    form_ev = None
    form_open = False
    replaced_form = None
    if ok and align_char and is_corpus_channel and r.verdict != "same":
        forms = group_forms(ledger, align_char)
        if len(forms) >= 2:
            ranks = None
            fd = decide_form(align_char, forms, list(r.candidates), ledger)
            if fd.state == "open":
                ranks = soft_patch(r.id, "form", _image_ranks,
                                   ctx, page, cc.col, r.slot, r.sub, forms)
                if ranks:
                    fd = decide_form(align_char, forms, list(r.candidates), ledger, ranks)
            form_ev = fd.to_evidence()
            _top = r.candidates[0][0] if r.candidates else None
            if fd.state == "open" and _top in forms:
                # 用户 2026-09-06「整理本和字形分析一致时直接放行」：组里哪个形
                # 没定，但库 top1 就是组内的一个形——拿它当形（最好的猜测）。证据里 state=guess，判据 E 的分母（_multi_form）会把
                # 它算进抽审；错了走 audit_glyph_consistency 那套人裁子库复查。
                char = _top
                form_ev = {**form_ev, "state": "guess"}
            elif fd.state == "open":
                ok, channel, prov, form_open = False, None, "", True
                doubts = doubts + ["form_open"]
                char = None
            else:
                char = fd.char
    # match_replace 的码位（overview#155）：整理本字与库 top1 语义同、字面不同，
    # 而用字账没接手定形（form_ev 为空）时，按 `replace_form` 取库形或落审。
    if (ok and channel == "match_replace" and p.replace_form != "align"
            and form_ev is None and r.verdict != "same" and r.candidates):
        _top = r.candidates[0][0]
        if align_char and _top != align_char \
                and vm_here.semantic(_top) == vm_here.semantic(align_char):
            if p.replace_form == "lib":
                if not (p.replace_form_edge_exclude and _C._edge_pair_excluded(_top, align_char)):
                    char = _top
            else:
                ok, channel, prov, char = False, None, "", None
                doubts = doubts + ["replace_form"]
    # 纯简体清单兜底（`ref_simplified_lib`，CV3 2026-12-02）：三条整理本通道放行的格，整理本字是清单里的纯简体、
    # 库首位恰是它的语义正字时放库字（v1 `seeding.ref_admit_char`，v2 选字一直不经它）。只作用于整理本字 `align_char`。
    if (ok and p.ref_simplified_lib and channel in ("match_replace", "match_ref_weak", "match_margin")
            and form_ev is None and r.verdict != "same" and r.candidates and align_char and char == align_char):
        from ..clustering.seeding import ref_admit_char as _ref_admit_char
        _new = _ref_admit_char(align_char, list(r.candidates), vm_here) or char
        if _new != char:
            replaced_form = {"from": char, "to": _new, "src": "simplified_refs"}
            char = _new
    # 上下文当第三路：库没定下来、但 Step6 过了门槛，仍可进库
    # （provenance=context，设计 §3.2 的分级）。字形层照录 —— 这里
    # 用的是候选内选出的 surface，不引入候选外的字。形未定时不走：
    # 上下文只能定义，定不了形。
    # 己/已/巳 现在**允许**走 context 通道（用户 2026-09-11 改口，推翻下面
    # 2026-09-06 那版「永远人审」）：「没有整理本兜底时，也允许走 Step6 上下文
    # 判定通道」——这道题字形本就不重要，只要文意判定给了结果就该放行，没结果
    # 才降级人审。
    #
    # 历史教训存档，不再适用：2026-09-06 曾在这里加过 `d.char not in always`
    # 排除，因为 vol01 有 30 条 context 放行的 已/巳，抽审 18 条里 16 条「形不对」
    # （刻 巳 存成整理本的 已）。但那次担心的是「字形库被污染」——2026-09-11 起
    # 己已巳组的样本数在 `glyph_db.admit_instance` 里被封顶（见
    # `CONFUSABLE_SAMPLE_CAP`），达到上限后这组字不再新增 exemplar，字形匹配层
    # 不会继续被这条通道的判决污染，旧顾虑不再成立。
    d = dmap.get(r.id)
    # 2026-09-20 加互证：上下文定的字与整理本对齐字语义不同就不放行
    # （`seeding.context_conflicts_ref`，bxgb 7 条 context 误放行全是这一型）。
    # 用 `vm_here`（账本确认过的 T2 对已并进去），别用裸 vmap。
    from ..clustering.seeding import context_conflicts_ref
    if (not ok and not form_open and p.use_context and d and d.source == "context"
            and d.char and d.margin >= p.context_margin):
        _ir = imap.get(r.id)
        if context_conflicts_ref(d.char, align_char, vm_here):
            doubts.append("context_vs_ref")
        elif _ir is not None \
                and _ir.ink_ratio < p.context_min_ink:
            doubts.append("context_blank_cell")
        elif p.context_max_aspect > 0 and _ir is not None and not r.sub and _ir.width > 0 \
                and _ir.height / _ir.width > p.context_max_aspect:
            doubts.append("context_tall_cell")
        elif p.context_garble_guard and (_gg := _garble_guard(
                p, r, d.char, (align_char, _coord_refs(ctx, page, coord_cache).get(r.id),
                               *(c for c, _ in (o.topk if o else []))),
                vm_here)):
            doubts.append(_gg)
        elif p._context_guard_on() and (_g := _context_guard(
                p, r, d.char, _coord_refs(ctx, page, coord_cache), vm_here)):
            doubts.append(_g[0])
            char = _g[1] or char
        elif _context_variant_tie(
                d, r.candidates, vm_here, p.context_variant_ratio, p.context_variant_lib_gap,
                ctx.book.canonical_char if (ctx is not None and ctx.book.codepoints) else None):
            doubts.append("context_variant_form")
        elif r.id == page_last_id:
            doubts.append("context_page_end")
        elif p.context_lib_dissent_gap > 0 and _context_lib_dissent(
                d.char, r.candidates, vm_here,
                min(p.context_lib_dissent_gap, p.context_lib_dissent_gap_book or p.context_lib_dissent_gap),
                p.context_lib_dissent_cov):
            doubts.append("context_lib_dissent")
        else:
            ok, channel, char, prov = True, "context", d.char, "context"

    # 整理本 × 形状/上下文 一致 → 放行（用户 2026-09-06「很多都是整理本存在时
    # 非常明显的选择，能不能放松要求」）。走到这里还没放行的位，若整理本字与库
    # top1 语义同字（刻本形归一后是同一个字），或与 Step6 上下文定字相同，就放行：
    # 形取库 top1（它是刻本形）。两册人审位实测（关掉人裁通道的
    # 产物）整理本≡库top1 10/10、==上下文 4/4；全部人裁真值上反例 0（relax_study）。
    # 己已巳 不走这里（上面 split_ref 单独处理）。
    if (not ok and align_char and align_char not in always and "match_ref_nm_gap" not in doubts):
        _top = r.candidates[0][0] if r.candidates else None
        _d = dmap.get(r.id)
        if _top and _top not in always and r.verdict == "diff" \
                and vmap.semantic(_top) == vmap.semantic(align_char):
            doubts.append("ref_lib_diff")
        elif _top and _top not in always and p.ref_lib_coord_dissent \
                and vmap.semantic(_top) == vmap.semantic(align_char) \
                and (_cr := _coord_refs(ctx, page, coord_cache).get(r.id)) not in (None, "", *GAP_CHARS) \
                and vmap.semantic(_cr) != vmap.semantic(align_char):
            doubts.append("ref_lib_coord_dissent")
        elif _top and _top not in always \
                and vmap.semantic(_top) == vmap.semantic(align_char):
            # 字面相同不受加闸影响，照放（任务书「字面相同的放行照旧」）。
            # 字面不同——变体放行——才要过闸：可信边，或 Step6 margin 过线
            # （复用 context_margin，同一把生产已在用的尺子），否则记
            # doubt、退回人审，不采信这条判决（ref_lib_variant_guard）。
            # 间接路径（经共同正字才同义）不许靠 margin 过闸（variant_indirect_guard）。
            _indirect = (_top != align_char
                         and not _direct_variant_edge(_top, align_char))
            if _top == align_char:
                ok, channel, prov = True, "ref_lib", "match"
                char = _top
            elif (_trusted_variant_edge(_top, align_char, ledger, ctx.book)
                  or (not _indirect
                      and _d is not None and _d.margin >= p.context_margin)):
                ok, channel, prov = True, "ref_lib", "match"
                char = _top
            else:
                doubts.append("ref_lib_variant")
                if _indirect and "variant_indirect" not in doubts:
                    doubts.append("variant_indirect")
        elif _d and _d.char and _d.char == align_char:
            if p.ref_ctx_lib_dissent and _context_lib_dissent(
                    align_char, r.candidates, vmap,
                    min(p.context_lib_dissent_gap, p.context_lib_dissent_gap_book or p.context_lib_dissent_gap),
                    p.context_lib_dissent_cov):
                doubts.append("ref_ctx_lib_dissent")
            else:
                ok, channel, prov = True, "ref_ctx", "context"
                char = align_char
                if p.ref_ctx_carved_gap > 0 or p.ref_carved_pairs:
                    _act, _cb = _ref_ctx_carved(
                        align_char, r.candidates, p.ref_ctx_carved_gap, p.ref_ctx_carved_review_gap,
                        _parse_follow_ref(p.follow_ref), p.ref_ctx_carved_cov,
                        _parse_carved_pairs(p.ref_carved_pairs))
                    if _act == "switch":
                        replaced_form = {"from": align_char, "to": _cb, "src": "ref_ctx_carved"}
                        char = _cb
                    elif _act == "review":
                        ok, channel = False, None
                        doubts.append("ref_ctx_variant_form")

    # 正文格有「被筛掉的整理本字提示」（`align_ref.ref_hint`，coord_dp 配出但没字形证据，不进 coord）、
    # 而参校类通道放的字与它不同：坐标对位说这格是另一个字，现役 ngram 对位与库 top 互证不独立
    # （汉书 28:104:3:15 跼→躅：同页邻格的 躅 刻例把 跼 顶成 躅，ngram 取最左 equal；29:96:8:15 筐 篋 互换）。
    # 落人审，doubt `ref_hint_dissent`。夹注半格的提示常错位，不查；全唐文／殿本没开 coord_ref_hint 时 ref_hint 为空，不影响。
    if p.ref_hint_dissent and ok and channel in ("match_ref", "ref_lib", "ref_ctx") and not r.sub and _aref is not None:
        _rh = (_aref.ref_hint or {}).get(r.id)
        if _rh and _rh not in GAP_CHARS and align_char and vmap.semantic(_rh) != vmap.semantic(align_char):
            ok, channel = False, None
            doubts.append("ref_hint_dissent")
    # 文意（context）通道放的字与 ref_hint（含 gap_hint 按位置给的参校字）语义不同：不放行（001：夹注格 又／反、立／泣、竹／財 等 10 格放错，提示是对的）。
    # 含夹注半格；提示只在没有整理本字的格上有，所以不会和上面有整理本字的互证重复。
    if p.context_hint_dissent and ok and channel == "context" and _aref is not None and char:
        _rh = (_aref.ref_hint or {}).get(r.id)
        if _rh and _rh not in GAP_CHARS and vmap.semantic(_rh) != vmap.semantic(char):
            ok, channel = False, None
            doubts.append("ref_hint_dissent")
    # `match_ref_nm_gap` 延伸到 context／ref_lib／ref_ctx 放行（脉经 1:24:11:13 干/千：整理本、库首位、文意三方都是干，
    # 库第二名千只差 .008、匹配层护栏 never_match 已报形近；match_ref 被拦后改由 context 放，三方同错不独立）。
    if (ok and channel in ("context", "ref_lib", "ref_ctx") and p.match_ref_nm_gap > 0
            and r.guard == "never_match" and _nm_runner_gap(r.candidates, vm_here) < p.match_ref_nm_gap):
        ok, channel = False, None
        doubts.append("match_ref_nm_gap")
    # `ref_unsure_min_cov`：整理本×库首位互证在库判 unsure 且 cov 不高时不放（北行 髮→鬚／圍→圉／席→蓆，缺省关）。
    if (ok and channel in ("match_ref", "ref_lib") and p.ref_unsure_min_cov > 0
            and r.verdict != "same" and r.cov < p.ref_unsure_min_cov):
        ok, channel = False, None
        doubts.append("ref_unsure_cov")
    # 异体放行库判 unsure 不放（CV4 12-23，全上古文 008／020 换包核对：ref_lib／context 放库里的异体字、整理本才是刻的字——
    # 霍→靃、眾→衆、壽→夀、隱→隠、歷→厯，两册能判的 20 格全错；库分都在 0.91–0.95、verdict unsure）。
    # 放行字≠整理本字、两字语义同（异体）、库判不是 same，只管 ref_lib／context 两条通道；match_ref 放的是整理本字本身，不在这里。
    # 不加开关：本机 8 本旧包（后汉书、汉书、康熙、脉经、三国志）同条件只有 26 格／46 万放行，见 ai-team domain/CV/CV4/换包核对复核-008-020-1223。
    # 坐标对位的整理本字＝放行字时不退（整理本两路里有一路支持放行字，008:129:13:9 歲、020:76:7:25 發 这类被连带退过）。
    if (ok and channel in ("ref_lib", "context") and align_char and char and char != align_char
            and r.verdict != "same" and vm_here.semantic(char) == vm_here.semantic(align_char)
            and _coord_refs(ctx, page, coord_cache).get(r.id) != char):
        ok, channel = False, None
        doubts.append("ref_lib_variant_unsure")
    # 纯文意字对不自动放（`pure_meaning_pairs`）：放行了也改回待审；后面铁证分支也看这条。
    if p.pure_meaning_pairs and _pure_pair_cell(p.pure_meaning_pairs, align_char, r.candidates):
        doubts.append("pure_meaning_pair")
        if ok:
            ok, channel = False, None
    # 「数字＋卷」（`juan_rule`，Y1）。放在 context／ref_lib 之后、铁证之前：前面都
    # 没放行才补，不覆盖任何已放行的判决。
    if (not ok and p.juan_rule and not form_open and not r.sub and r.guard is None
            and r.candidates and r.candidates[0][0] == "卷"
            and r.candidates[0][1] >= p.juan_cov
            and set(doubts) <= _JUAN_DOUBTS
            and (align_char is None or align_char in _JUAN_FORMS)
            and recs and not recs[-1].sub
            and _after_number(recs[-1], amap, dmap, mmap)):
        ok, channel, char, prov = True, "juan", "卷", "match"
        doubts = []

    # 铁证放行（用户 2026-09-27 批准转正，`iron_evidence` 模块）：本格与一个
    # 人裁过、别的格的实例比对，够像就放行文本——不看整理本、不看 OCR，只认
    # 字形库里已确认的刻例。**只当兜底**：放在这里、`if not ok` 之后——只给
    # 上面所有通道都没定下来的格再补一次机会，不覆盖任何已经放行的判决（哪怕
    # 铁证跟它不一致）。开关前后产物 diff 因此只应该多出 `channel="iron"` 的新
    # 增格，一个已有的格都不会变——这是这次转正验证的判据，也是「先不进库」
    # 那种谨慎口子该配的谨慎版本：铁证闸更擅长的「揪出 dual/match_ref 语义对
    # 但字形错的位」（王/玉 那类）这次先不做，只扩覆盖率，不动存量判决。
    if not ok and iron_ctx is not None and "solo_self_exemplar" not in doubts and "pure_meaning_pair" not in doubts and not unknown_guard(r.guard) and r.id not in os_claims:
        ex_miss: list[str] = []
        cp_ties: list[str] = []
        iron_char = soft_patch(r.id, "iron", _iron_decide, ctx, page, cc.col, r,
                               iron_ctx, iron_scale, iron_ns,
                               ex_miss,
                               p.db_path,
                               cp_ties if p.iron_cp_tie else None,
                               ctx.book.canonical_char)
        if cp_ties:
            doubts.append("iron_cp_tie")
            iron_cp_tie[r.id] = "".join(cp_ties)
        if iron_char is not None and ex_miss:
            # 对照刻例原图缺（缓存里没有）：结果随缓存内容变，不放，转待审（overview#554）
            doubts.append("iron_ex_missing")
            iron_ex_missing[r.id] = len(ex_miss)
            iron_char = None
        if iron_char is not None \
                and context_conflicts_ref(iron_char, align_char, vm_here):
            doubts.append("iron_vs_ref")
        elif iron_char is not None \
                and _iron_confusable_witness(
                    iron_char, (align_char, _coord_refs(ctx, page, coord_cache).get(r.id)),
                    vm_here):
            doubts.append("iron_confusable_ref")
        elif iron_char is not None and not align_char \
                and _iron_coord_dissent(iron_char, _coord_refs(ctx, page, coord_cache).get(r.id),
                                        vm_here):
            doubts.append("iron_vs_coord")
        elif iron_char is not None and _iron_ctx_dissent(
                iron_char, dmap.get(r.id), r.candidates, vm_here, p.iron_ctx_prob, p.iron_ctx_gap):
            doubts.append("iron_vs_ctx")
        elif iron_char is not None:
            ok, channel, char, prov = True, "iron", iron_char, "iron"
            doubts = []
    # 近似例（overview#276）：这一格的字就是库给的字、而库给它的依据是近似例 →
    # 照常放行、在 evidence 里标注（文本侧表与卡片读它）。
    apx_ev = (_approx_hit(r, char, apx_ids, apx_only)
              if (apx_ids or apx_only) else None)
    # 库匹配超时（Step5-a `cell_budget_s`，overview#493）：没有任何库证据，哪条通道都不放行
    # （含 match_solo／OCR／上下文／CNN）。放在所有通道之后；后面各遍用 _LANE_HARD／
    # _hard_blocked 认这个码，也不会补放。没开预算就没有 timeout 格，缺省行为不变。
    if r.guard == "timeout":
        ok, channel, prov = False, None, ""
        doubts.append("glyph_timeout")
    # 库分饱和的异体对（`match_ref_tie_gap` 的 tie_to_ref 标 guard=variant_tie，2026-12-22）：库首位与整理本字是同一字的两种刻形、
    # 两边都不可信（CV3 三国志抽 20 格：取整理本字 9 错 11 对），哪条机器通道都不放行（含 ref_lib 取库首位形、match_replace 取整理本形）。
    # 放在所有通道之后；人裁不动。后面各遍认非 KNOWN_GUARDS 的 guard 当硬护栏，不会补放。只在 match_ref_tie_gap>0 时才有这个 guard。
    if r.guard == "variant_tie" and channel != "human":
        ok, channel, prov = False, None, ""
        doubts.append("variant_tie")
    # 书级刻形字对表（`ref_carved_pairs`）：任一机器通道放行的字与库首位恰是表里一对 → 取表字（人裁不动）。
    if ok and p.ref_carved_pairs and channel != "human" and replaced_form is None and r.candidates:
        _pick = _parse_carved_pairs(p.ref_carved_pairs).get(
            frozenset((char, max(r.candidates, key=lambda t: t[1])[0])))
        if _pick and _pick != char:
            replaced_form = {"from": char, "to": _pick, "src": "ref_carved_pairs"}
            char = _pick
    if ok:
        n_auto += 1
    else:
        n_review += 1
    recs.append(AdmitRec(
        id=r.id, slot=r.slot, sub=r.sub, admit=ok, channel=channel,
        char=char, provenance=prov,
        doubts=[] if ok else (_doubts(r, d) + doubts),
        evidence={"verdict": r.verdict, "cov": r.cov, "wmax": r.wmax,
                  "guard": r.guard,
                  # 按图摘自证（CV3 12-25，CV4 定判据）：缺键＝3a 没查（旧包／没装来路表），[]＝查过没命中，非空＝摘掉的同图刻例；与 guard 同层
                  **({"img_self": r.img_self} if getattr(r, "img_self", None) is not None else {}),
                  **({"img_self_top": r.img_self_top} if getattr(r, "img_self_top", None) else {}),
                  "ocr": (o.topk[:3] if o else []),
                  "ctx_margin": (d.margin if d else None),
                  **({"form": form_ev} if form_ev else {}),
                  # match_ref_tie_gap 路径标记（CV4 12-22，CV3 read_admit 要）：整理本字被 tie_to_ref 提到库首位，这里记原库首位；只加证据、判定不变
                  **({"tie_gap": r.via.split(":", 1)[1]} if isinstance(r.via, str) and r.via.startswith("tie_ref:") else {}),
                  **({"replaced_form": replaced_form} if replaced_form else {}),
                  **({"approx": apx_ev} if apx_ev else {}),
                  **({"patch_missing": patch_missing[r.id]}
                     if r.id in patch_missing else {}),
                  **({"iron_ex_missing": iron_ex_missing[r.id]}
                     if r.id in iron_ex_missing else {}),
                  **({"iron_cp_tie": iron_cp_tie[r.id]}
                     if r.id in iron_cp_tie else {})}))
    return n_auto, n_review, n_excluded, n_seed
