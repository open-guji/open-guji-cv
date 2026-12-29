"""收尾 char_decide 的页准备（自 `seed_admit._run_page` 开头逐字搬出，2026-12-15 CV4 整理第一步：只拆分、不改逻辑）。

两段，由 `_run_page` 依次调：

1. `prepare_verdicts`：页级参数（无参照页／参校本准确度调整）、字形变体表、人裁与排除名单、撤库回放表；
2. `prepare_tables`：按字位 id 建 glyph_match／上下文／切字等各读表，整理本对位，铁证与近似指纹上下文，4c 格况读口。

函数体与原来逐字相同（缩进少一级）；返回值是后面主循环与各后处理阶段要用的局部状态，由 `_run_page` 解包。
"""

from __future__ import annotations

from ..clustering.exclusions import excluded_ids
from ..clustering.variants import VariantMap
from ..products.kinds.recog import ColumnAdmit, PageAlignRef, PageDecision, PageMatch, PageOcr
from ..clustering.col_order import last_col
from ..utils.cellkey import split_slot
from ..utils.jiazhu_order import sort_by_reading
from ..variant_ledger import BookLedger
from ..core.step import RunContext
from .decide import _opt, open_set_claims, open_set_unsure, text_refs as _text_refs_of
from .seed_admit_common import PatchUnavailable, _demote, _log
from .seed_admit_groups import _human_lib_events, _human_lib_ts, _human_machine_rule_ids, drop_revoked_library, revoked_event_cells, revoked_lib_cells, _lib_cell_sims, _human_relabeled_at, _human_shapes, set_vis_skip_human as _set_vis_skip_human
from .seed_admit_page_params import accuracy_page_params, no_ref_page_params
from .seed_admit_params import SeedAdmitParams
from .seed_admit_pick import (
    _CodepointMap,
    _ExtraSemanticMap,
    _approx_index,
    _consensus_fallback,
    _iron_context,
    _iron_page_scale,
    _parse_semantic_extra,
)



def lib_event_conflicts(human_shapes: dict, human_texts: dict, human_voided: dict, semantic, machine_keys=frozenset(),
                        same_image=frozenset(), human_at=None, lib_ts=None) -> tuple[set, dict]:
    """格上的事件人裁与字形库同一刻例的人裁字（语义不同，码位归一按 `semantic`）冲突时怎么办。→ (要从 human_shapes 摘掉的格, 退待审的 human_lost 条目)。

    ① 格上有效的人裁（`human_texts`）与库字不同：
       - 库刻例的图对不上本格（不在 `same_image`）／库刻例是机器规则改标（`machine_keys`）：库那条不是针对这格的人裁，摘掉，格人裁照放（只进冲突清单）；
       - 库刻例是同图的真人裁：比先后（库 `lib_ts`、格 `human_at` 的 ts，前 19 位）——库更晚→库字照放（史記01:32:2:9：用户 11-30 看图把 告 改成 竣）；
         库更早→格人裁照放；任一时刻缺／相等＝分不出先后 → 退待审（entry 带 `conflict`，候选＝两边的字）。
    ② 格人裁已被库的撤下／改标标记作废（`human_voided`）、库里另有人裁字且与它不同：两边都是人点的，改刻例标签说的是「这张图是哪个字」、格人裁说的是「这一格录哪个字」，
       形近字下两者可以不同，**不自动选一边**，退待审（CV0 12-22 16:55Z，史記01:26:6:17a 東／束、03:7:1:10a 瑜／踰、02:99:3:19b 蕝／絶）：库刻例是机器规则改标 →
       status `lib_conflict:stale_voided`；是用户改的 → `lib_conflict:user_relabel`。entry 的 `char`＝被作废的格人裁字，`other`＝库字。
    `machine_keys`／`same_image`：现格号集合；`same_image` 缺省空＝都按「图对不上」处理。"""
    drop: set = set()
    lost: dict = {}
    human_at = human_at or {}
    lib_ts = lib_ts or {}
    for k, lib in human_shapes.items():
        if not lib:
            continue
        if k in human_texts:
            ev_ch = human_texts[k]
            if not ev_ch or semantic(ev_ch) == semantic(lib):
                continue
            if k not in same_image or k in machine_keys:
                drop.add(k)
                continue
            ev_ts = str((human_at.get(k) or {}).get("ts") or "")[:19]
            lt = str(lib_ts.get(k) or "")[:19]
            if ev_ts and lt and lt > ev_ts:
                continue                    # 库更晚：库字照放（human_texts 压不过 human_shapes：放行取库字）
            if ev_ts and lt and lt < ev_ts:
                drop.add(k)
                continue
            ev_ref = human_at.get(k) or {}
            lost[k] = {"char": ev_ch, "status": "lib_conflict:same_image_unordered", "event": ev_ref.get("event"), "conflict": True, "other": lib}
        elif k in human_voided:
            v = human_voided[k]
            ev_ch = v.get("char")
            if ev_ch and semantic(ev_ch) != semantic(lib):
                lost[k] = {"char": ev_ch, "status": "lib_conflict:" + ("stale_voided" if k in machine_keys else "user_relabel"),
                           "event": v.get("event"), "conflict": True, "other": lib}
    return drop, lost


def user_relabel_conflicts(human_voided: dict, human_texts: dict, human_lost: dict, page, semantic) -> dict:
    """格人裁被**用户**的库内改标作废（库里这一刻的图改标成了另一个字）、之后这格没有更晚的有效人裁：两边都是人点的，不自动选一边，退待审。→ `{格: lost 条目}`。
    库快照里没有这条改标（册钉的是旧快照）时 `lib_event_conflicts` 看不到，这里直接按作废记录补上（CV0 12-22 16:55Z，史記01:26:6:17a 東／束）。
    人裁字与改标字按**本册码位表归一后**相同的不算冲突（QTW 12-22 18:18Z：鎭／鎮、絶／絕、凜／凛、彚／彙、旣／既 等 13 格）；`semantic(c)` 传 `book.canonical_char`（只看码位表，不看异体表）。"""
    out: dict = {}
    for k, v in human_voided.items():
        if (v.get("via") == "relabel" and v.get("new") and k not in human_texts and k not in human_lost
                and k.split(":")[1:2] == [str(page)] and semantic(v["new"]) != semantic(v["char"])):
            out[k] = {"char": v["char"], "status": "lib_conflict:user_relabel", "event": v.get("event"), "ts": v.get("ts"),
                      "conflict": True, "other": v["new"]}
    return out


def restore_unsupported(restored: dict, ref_of: dict, top_of: dict, semantic) -> dict:
    """放回的格人裁（本来被机器改标作废，见 `lookup._voided`）再核一道（CV4 12-22，史記01:70:6:3：人裁「郎」绑错了位，图和原句都是「部」）。→ `{格: lost 条目}`，这些格不放回、退待审。

    放回的条件：人裁字与**现在这格**的整理本对位字（`ref_of`）一致；或与库首位（`top_of`）一致、且相邻两三格的整理本对位字里没有这个字（否则人裁多半落在邻格）。
    两样都对不上＝人裁很可能绑到别的格，不放回。`semantic(c)` 把字归到本册码位表／异体表的语义字形。"""
    out: dict = {}
    for k, r in restored.items():
        ch = r["char"]
        ref = (ref_of.get(k) or (None,))[0]
        if ref and semantic(ch) == semantic(ref):
            continue
        top = top_of.get(k)
        near = False
        v, _, rest = k.partition(":")
        pg, _, tail = rest.partition(":")
        col, _, slot = tail.partition(":")
        sp = split_slot(slot)
        if sp:
            for d in (-2, -1, 1, 2):
                nk = f"{v}:{pg}:{col}:{sp[0] + d}{sp[1]}"
                nr = (ref_of.get(nk) or (None,))[0]
                if nr and semantic(ch) == semantic(nr):
                    near = True
                    break
        if top and semantic(ch) == semantic(top) and not near:
            continue
        out[k] = {"char": ch, "status": "restore_unsupported:" + ("neighbor_has_it" if near else "no_agree"),
                  "event": r["event"], "ts": r["ts"], "conflict": True, "other": ref or top or ""}
    return out


def _page_sha(ctx, page: int) -> str | None:
    """本页原图的 sha256；原图不在本机 → None。"""
    p = ctx.book.raw_path(page)
    return ctx.store.raw_sha(ctx.book.id, p) if p.exists() else None


def _exclusion_gate(ctx, page: int, path: str):
    from ..clustering.exclusions import load_exclusions, page_gate
    return page_gate(load_exclusions(path), page, lambda: _page_sha(ctx, page))


def _exclusion_lift(ctx, page: int, path: str) -> frozenset[str]:
    """排除失效名单（`clustering/exclusion_lift.py`）：名单格书文／裁定另有依据的，本页不按名单排除。
    本页没有人裁排除行 → 不读文件；有而名单缺、坏、过旧、有格对不上 u → `ExclusionLiftError`（本页停）。"""
    from ..clustering.exclusion_lift import lifted_on_page, page_needs_lift
    from ..clustering.exclusions import load_exclusions
    recs = load_exclusions(path)
    if not page_needs_lift(recs, page):
        return frozenset()
    from .seed_admit_lift import alt_cols_of, lift_umap
    try:
        umap, cur_ids = lift_umap(ctx, page)
    except Exception:  # noqa: BLE001 —— 账读不了当没有：名单格还在的页照样停
        umap, cur_ids = {}, None
    unknown: list[str] = []
    from .seed_admit_altcut import _LIFT_UNADOPTABLE
    ok, gone = lifted_on_page(ctx.book.id, page, path, recs, umap, cur_ids, unknown,
                              alt_cols=frozenset(alt_cols_of(ctx.book.id, page, ctx.store)),
                              unadoptable=_LIFT_UNADOPTABLE.get())
    if unknown:
        ctx.log(f"seed_admit p{page}: 排除失效名单里 {len(unknown)} 项认不出册号、没有处理：{','.join(unknown)}")
    if ok or gone:
        ctx.log(f"seed_admit p{page}: 排除失效名单——放开 {len(ok)} 格{f'；现行切分没有这个格号、跳过 {len(gone)} 格：' + ','.join(gone) if gone else ''}")
    return ok


def _exclusion_off(ctx, page: int, path: str) -> frozenset[str]:
    rule, human, _unknown = _exclusion_gate(ctx, page, path)
    return frozenset(rule) | frozenset(human) | _exclusion_lift(ctx, page, path)


def exclusion_page_pass(ctx, page: int, res, path: str) -> None:
    """收尾：把页图摘要对不上／取不到的排除行记到格上。人裁行对不上的格退待审（doubts `excl_page_changed`）。
    本页没有带 page_sha256 的行时什么都不改。"""
    from ..clustering.exclusions import default_path
    rule, human, unknown = _exclusion_gate(ctx, page, path or str(default_path()))
    if not (rule or human or unknown):
        return
    for col in res.columns or []:
        for rec in col.chars or []:
            if rec.id in rule:
                rec.evidence = {**(rec.evidence or {}), "exclusion_stale": rule[rec.id]}
            elif rec.id in human:
                _demote(rec, "exclusion_page_changed")
                rec.evidence = {**(rec.evidence or {}), "exclusion_stale": {**human[rec.id], "human": True}}
                rec.admit, rec.channel = False, None
                if "excl_page_changed" not in (rec.doubts or []):
                    rec.doubts = [*(rec.doubts or []), "excl_page_changed"]
            elif rec.id in unknown:
                rec.evidence = {**(rec.evidence or {}), "exclusion_page_sha": "unknown"}
    ctx.log(f"seed_admit p{page}: 排除名单页图摘要——规则行失效 {len(rule)}、人裁行失效 {len(human)}（退待审）、取不到本页 sha {len(unknown)}")


def prepare_verdicts(ctx, page, *, self):
    """页准备（一）：页级参数（无参照页／准确度）、字形变体表、人裁与排除名单、撤库回放表；返回后面各段要用的局部状态。

    自 `SeedAdmitStep._run_page` 逐字搬出（2026-12-15 CV4 整理，纯搬家、逻辑未改）。"""
    p: SeedAdmitParams = ctx.params_for(self)  # type: ignore[assignment]
    p = no_ref_page_params(p, page, ctx.book)
    p = accuracy_page_params(p, page, ctx.book)
    _set_vis_skip_human(p.vis_ruling_skip_human)
    vmap = VariantMap.load(p.variants or None)
    if p.semantic_extra:
        vmap = _ExtraSemanticMap(vmap, _parse_semantic_extra(p.semantic_extra))
    if ctx.book.codepoints:
        vmap = _CodepointMap(vmap, ctx.book)
    ledger = BookLedger.load_or_empty(p.edition)
    # 排除名单：人裁标过「切坏 / 带残留 / 非字」的图块**不进库也不出审查卡**
    # （用户 2026-08-25 定的口径，exclusions.py 模块头）。v1 的 seeding 一直
    # 查它，v2 此前漏了——于是标了缺陷的格子下一轮照样出现在待审队列里。
    from ..clustering.exclusions import default_path as _ex_default
    _ex_path = p.exclusions or str(_ex_default())
    _origins = tuple(s.strip() for s in (p.exclusion_origins or "").split(",") if s.strip())
    excluded = excluded_ids(_ex_path, _origins or None)
    # 行带 page_sha256、与本页现行原图对不上的（换过图）：本页不按它排除（`exclusions.page_gate`）
    ex_off = _exclusion_off(ctx, page, _ex_path)
    if ex_off:
        excluded = excluded - ex_off
    # 人裁过的位：**人裁是最强证据，任何自动通道都不许改写它**（2026-09-06）。
    # 实测 vol02:18:9:5——图上刻的是 曾（八字头），用户人裁 曾 且已进库
    # （provenance=human），但整理本这一处印 會，`context` 通道就按整理本放行成了
    # 會，判据 A 的「对你的裁决」因此掉到 210/211。库匹配、上下文、整理本对齐
    # 全都是间接证据，人看着图下的判断不是——它该一票定案。
    human_shapes = _human_shapes(p.db_path) if p.use_human_verdicts else {}
    _lost_lib: dict = {}
    _revoked_rv: dict = {}
    if p.use_human_verdicts:
        # 写库刻例的事件已作废（u_void）或钉已删：库这一路不再当人裁（CV0 12-22，康熙 03 KX 撤的 12-10 AI 确认 56 格）
        from ..core.workspace import feedback_root as _fb_root
        from ..feedback.bindings import removed_pin_events, voided_event_ids
        try:
            _root = _fb_root()
            _revoked = voided_event_ids(_root) | removed_pin_events(_root)
        except Exception:  # noqa: BLE001  没有工作区（单测等）就不过滤
            _revoked = frozenset()
        _shapes_before, _lib_ev = human_shapes, _human_lib_events(p.db_path)
        human_shapes, _gone = drop_revoked_library(human_shapes, _lib_ev, _revoked)
        # 来源被撤的格：之后若由别的通道放行、而放行字≠被撤刻例字，退回待审（借撤库重审闸 evict_review→X06 evict_recheck；
        # 「来源被撤只剩一份证据」CV4 12-22；放行字＝被撤字、或之后另有人裁的不拦）
        _revoked_rv = {**revoked_event_cells(ctx.book.id, _revoked), **revoked_lib_cells(p.db_path, frozenset(_revoked)),
                       **{k: {"char": _shapes_before.get(k), "event": _lib_ev.get(k), "revoked": True} for k in _gone}}
        if _gone:
            _log.info("revoked_library: p%s 库人裁刻例的来源事件已作废／钉已删 %d 格，不当人裁：%s", page, len(_gone), _gone[:8])
    if human_shapes:
        # 按入库时的编号记的人裁，先过绑定表找回现在对应的格（总览/15；重切后挂错格的根治）
        from ..feedback.bindings import rebind_library_shapes
        _lib_origin: dict = {}
        _same_img = None             # None＝没核图，库刻例都按「同图」
        human_shapes = rebind_library_shapes(
            ctx.book.id, human_shapes, lost=_lost_lib, origin=_lib_origin,
            lib_ts=_human_lib_ts(p.db_path), machine=_human_machine_rule_ids(p.db_path),
            relabeled_at=_human_relabeled_at(p.db_path), by_u="prefer")
        # 库里的人裁刻例按「格号」记；重切后格号可能指到别的字。库里存的图对不上现格字块的，不当本格人裁（CV4 12-22，殿本01:87:5:2、史記03 9 格）
        if human_shapes:
            _sims = _lib_cell_sims(ctx, page, p.db_path, human_shapes, _lib_origin)
            _foreign = {k: v for k, v in _sims.items() if v < p.human_lib_cell_sim}
            _same_img = {k for k, v in _sims.items() if v >= p.human_lib_cell_sim}
            if _foreign:
                _log.info("human_lib_cell_check: p%s 库人裁刻例图与现格不符 %d 格不当本格人裁：%s", page, len(_foreign),
                          {k: round(v, 2) for k, v in list(_foreign.items())[:8]})
                human_shapes = {k: v for k, v in human_shapes.items() if k not in _foreign}
    # 事件侧的人裁定字（2026-09-20）：勾了「字形不入库」的裁决不进字形库，上面那份就
    # 没有它——但字是定了的，文本采信不能丢。见 `feedback/lookup.human_chars`。
    from ..feedback.lookup import human_chars
    _lost_ev: dict = {}
    human_skip: dict = {}      # 同格更晚的人跳过盖掉的格（human_by_u 开时；CV4 12-02，脉经 2:26:12:18）
    human_nochar: dict = {}    # 同格更晚的无字人裁（图形／非字），按 u 绑后的现格号（human_by_u 开时；CV4 12-02，史記 22:83:7:9a）
    ai_veto: dict = {}         # 同格最新一条是 AI 判「不对」（level=ai 的 not_a_char）的格（CV4 12-21，字貫册3 单横错放；`_ai_veto_pass` 退回待审）
    seed_cells: dict = {}      # 现役字是冷启动种子的格（不算人裁，provenance=seed；CV4 12-14，GM3 口径 A）
    human_voided: dict = {}    # 因字形库撤下／改标标记而作废的格人裁（CV4 12-22，人裁与库刻例冲突）
    human_at: dict = {}        # 现役格人裁的时刻
    human_restored: dict = {}  # 本来被机器规则改标作废、现在放回的格人裁（再核一道，见 `restore_unsupported`）
    stale_cut: dict = {}       # 过期的切分类旧票（`feedback/stale_cut.py`）：这格没有别的钉时退回待审
    u_unverified: dict = {}    # 按框／格号绑上、但查不出那一格编号的裁定（照旧认，写进产物看得见）
    human_texts = (human_chars(ctx.book.id, stale_cut=stale_cut, u_unverified=u_unverified, lost=_lost_ev, by_u="prefer",
                               skipped=human_skip, nochar=human_nochar, seeds=seed_cells, ai_veto=ai_veto,
                               voided=human_voided, human_at=human_at, restored=human_restored)
                   if p.use_human_verdicts else {})
    if p.use_human_verdicts:
        from ..feedback.lookup import check_revgate_strict
        check_revgate_strict(ctx.book.id, p.revgate_strict)
    if p.use_human_verdicts:                # 页表 rev 闸丢的人裁事件 id 与裁定位置核对统计留痕（只进内部产物，不进指纹；CV0 12-23 / PATCH E）
        try:
            from ..feedback.lookup import write_revgate_dropped, write_ruling_pos_stats
            from ..core.decide_names import ADMIT_STEP_ACTIVE
            _step_dir = ctx.store.step_dir(ctx.book.id, ADMIT_STEP_ACTIVE)
            write_revgate_dropped(_step_dir, ctx.book.id)
            write_ruling_pos_stats(_step_dir, ctx.book.id)
        except Exception as _e:  # noqa: BLE001
            import logging as _lg; _lg.getLogger(__name__).warning("revgate 丢事件 / ruling_pos 留痕写不出：%r", _e)
    for k, v in stale_cut.items():      # 与 AI 否决走同一道退审闸，按 `stale_cut` 标记分开记账
        ai_veto.setdefault(k, {**v, "stale_cut": True})
        human_shapes.pop(k, None)       # 字形库里按同一张旧票记的字也不认
    for k, ev_id in u_unverified.items():   # 只记不降级
        ai_veto.setdefault(k, {"u_unverified": ev_id})
    # 只管格号变了的：原编号仍是现格号的，排除名单（按事件原编号记）照旧命中，结果与改前相同
    human_nochar = {k: h for k, h in human_nochar.items() if k != h.get("orig")}
    # 人裁绑丢闸（见 `SeedAdmitParams.human_unbound_review`）：绑定后不采信的人裁，按原编号
    for k in (*human_skip, *human_nochar):
        human_shapes.pop(k, None)           # 字形库里的旧字也让位给更晚的人跳过／无字人裁
    human_lost: dict = {}
    if p.use_human_verdicts:
        human_lost = {**_lost_lib, **_lost_ev}
        # 无字人裁盖过的格：同格（现格号或事件原编号）更早绑丢的人裁（含字形库的）不再记丢
        _nc_ts: dict = {}
        for k, h in human_nochar.items():
            for kk in (k, h.get("orig")):
                if kk:
                    _nc_ts[kk] = max(_nc_ts.get(kk, ""), str(h.get("ts") or ""))
        for k in [k for k, h in human_lost.items() if k in _nc_ts and str(h.get("ts") or "") <= _nc_ts[k]]:
            del human_lost[k]
        for k in [k for k in human_lost if k in human_shapes or k in human_texts]:
            del human_lost[k]
        # 格人裁与字形库同一刻例的人裁字不同（CV4 2026-12-22；规则按 CV0 13:50Z 定）：格上有效的人裁优先、照放（库里那条只列进冲突清单、不影响这格）；
        # 格人裁已被库的撤下／改标标记作废、库里另有人裁字 → 退待审（复用 `_human_unbound_pass`，entry 带 conflict 标记）。见 `lib_event_conflicts`。
        if human_shapes:
            _mach = _human_machine_rule_ids(p.db_path)
            _lts = _human_lib_ts(p.db_path)
            _drop, _lib_conf = lib_event_conflicts(
                human_shapes, human_texts, human_voided, vmap.semantic,
                frozenset(nk for nk in human_shapes if _lib_origin.get(nk, nk) in _mach),
                same_image=(frozenset(human_shapes) if _same_img is None else frozenset(_same_img)),
                human_at=human_at, lib_ts={nk: _lts.get(_lib_origin.get(nk, nk), "") for nk in human_shapes})
            for k in _drop:
                human_shapes.pop(k, None)
            human_lost.update(_lib_conf)

    if human_voided and p.use_human_verdicts:
        # 归一只看本册**码位表**（canonical_char），不看异体表：用户定过「两码位都保留」的异体（𨼆／隠、嵗／歲 等）不能被当成同字
        human_lost.update(user_relabel_conflicts(human_voided, human_texts, human_lost, page,
                                                 ctx.book.canonical_char if ctx.book.codepoints else (lambda c: c)))

    if human_restored and p.use_human_verdicts:
        _rest_pg = {k: r for k, r in human_restored.items() if k in human_texts and k.split(":")[1:2] == [str(page)]}
        if _rest_pg:
            _ref_of = _align(ctx, page)
            _top_of = {}
            try:
                _pm = ctx.product("glyph_match", page)
                _top_of = {r.id: next((c for c, _v in (r.candidates or ()) if c), None)
                           for cc in _pm.columns if cc.ok for r in cc.chars}
            except Exception:
                _top_of = {}
            _bad = restore_unsupported(_rest_pg, _ref_of, _top_of, vmap.semantic)
            if _bad:
                _log.info("seed_admit p%s: 放回的格人裁对不上现格（整理本／库首位都不是人裁字）%d 格退待审：%s", page, len(_bad),
                          "；".join(f"{k}「{b['char']}」" for k, b in _bad.items()))
            for k, b in _bad.items():
                human_texts.pop(k, None)
                human_lost[k] = b

    evict_rv: dict = {}
    if p.use_human_verdicts:
        from ..feedback.lookup import evict_review_cells
        evict_rv = evict_review_cells(ctx.book.id)
    for _k, _h in _revoked_rv.items():
        evict_rv.setdefault(_k, _h)
    _ex_cache: dict = {}

    def _ex_records() -> dict:
        # 名单一页要查几十次，load_exclusions 每次重读整个文件——缓存在本次
        # run_page 内（名单是外部状态，不跨页缓存）。
        if not _ex_cache:
            from ..clustering.exclusions import load_exclusions
            _ex_cache.update({k: v for k, v in load_exclusions(_ex_path).items() if k not in ex_off} or {"": {}})
        return _ex_cache

    def excluded_note(iid: str) -> str:
        rec = _ex_records().get(iid, {})
        return f"{rec.get('origin', '?')}:{rec.get('reason', '?')}"
    return _ex_records, ai_veto, evict_rv, excluded, excluded_note, human_lost, human_nochar, human_shapes, human_skip, human_texts, ledger, p, seed_cells, vmap



def prepare_tables(ctx, page, p):
    """页准备（二）：按字位 id 建 glyph_match／上下文／切字等各读表，整理本对位，铁证与近似指纹上下文，4c 格况读口，补丁缺失登记。

    自 `SeedAdmitStep._run_page` 逐字搬出（2026-12-15 CV4 整理，纯搬家、逻辑未改）。"""
    match: PageMatch = ctx.product("glyph_match", page)
    ocr: PageOcr | None = None          # Step5-c 已删（2026-10-18，sheldon 定）：OCR 这一路恒缺席
    dec: PageDecision | None = _opt(ctx, "context_decision", page)
    chars = _opt(ctx, "char_index", page)

    omap = {r.id: r for cc in (ocr.columns if ocr else []) for r in cc.chars}
    dmap = {r.id: r for cc in (dec.columns if dec else []) for r in cc.chars}
    imap = {r.id: r for cc in (chars.columns if chars else []) for r in cc.chars}
    mmap = {r.id: r for cc in match.columns if cc.ok for r in cc.chars}
    rtop: dict[str, list[str]] = {}
    if p.rare_ref:
        from .align_ref import topk_src_map
        rtop = topk_src_map(ctx, page, 1, getattr(p, "read_3c", False))
    amap = _align(ctx, page)
    mmap_raw = mmap                   # 共识退档前的 glyph_match 记录（solo_5b_same_cov 认库原判 same）
    match = _consensus_fallback(match, amap, consensus=p.consensus_fallback, agree=True)
    n_fb = sum(1 for cc in match.columns if cc.ok for r in cc.chars if r.id in mmap and mmap[r.id] is not r)
    mmap = {r.id: r for cc in match.columns if cc.ok for r in cc.chars}
    if n_fb:
        ctx.log(f"seed_admit p{page}: 共识／一致度升档 same 退回 unsure {n_fb} 格（consensus_fallback／agree_as_unsure）")
    # guard=open_set（3a 库外字拒识降档，CV3 Q2）：摘掉 guard 当没有 3a 字的普通 unsure 走参校类通道，
    # 收尾 `open_set_pass` 再按「通道是参校类且字≠open_set.claim」把关。没有 open_set 格时什么都不改
    os_claims = open_set_claims(match)
    if os_claims:
        match = open_set_unsure(match)
        mmap = {r.id: r for cc in match.columns if cc.ok for r in cc.chars}
        ctx.log(f"seed_admit p{page}: open_set 降档格 {len(os_claims)} 个按参校类通道判（claim 不放行）")
    if p.match_ref_tie_gap > 0:
        from .seed_admit_pick import tie_to_ref
        from .seed_admit_post import _coord_refs
        _refs = {**_coord_refs(ctx, page, {}), **{k: v for k, v in amap.items() if v and v[0]}}
        match, _n_tie = tie_to_ref(match, _refs, p.match_ref_tie_gap)
        if _n_tie:
            mmap = {r.id: r for cc in match.columns if cc.ok for r in cc.chars}
            ctx.log(f"seed_admit p{page}: 库平分让整理本 {_n_tie} 格（match_ref_tie_gap）")
    _aref: PageAlignRef | None = _opt(ctx, "align_ref", page)
    coord_conflict = frozenset(_aref.coord_conflict_ids) if _aref else frozenset()
    coord_cache: dict = {}
    always = set(p.always_review or "")
    if p.replace_form not in ("align", "lib", "review"):
        raise ValueError(f"seed_admit.replace_form 只能是 align/lib/review，不是 {p.replace_form!r}")
    out: list[ColumnAdmit] = []
    n_auto = n_review = n_excluded = n_seed = 0
    # 铁证放行通道（用户 2026-09-27 批：只放行文本，不进字形库）。册配置
    # `iron_gate:` 关时这两个都是 None，下面 `_iron_decide` 直接跳过——
    # 零额外开销，不影响没开这个开关的书。
    iron_ns = getattr(ctx.book, "norm_stroke", None)
    iron_ctx = (_iron_context(p.db_path, iron_ns) if ctx.book.iron_gate else None)
    # 读不到字块：`patch_missing=error` 抛错停页；`skip` 记到 {格 id: [跳过的路]}，落进 evidence。
    patch_missing: dict[str, list[str]] = {}
    iron_cp_tie: dict[str, str] = {}         # {格 id: 铁证平局的同码位组字}（iron_cp_tie）
    iron_ex_missing: dict[str, int] = {}     # {格 id: 铁证判别时缺的刻例原图数}（iron_ex_missing_guard）

    def soft_patch(rid: str, lane: str, fn, *a):
        try:
            return fn(*a)
        except PatchUnavailable:
            if p.patch_missing != "skip":
                raise
            patch_missing.setdefault(rid, []).append(lane)
            return None
    iron_scale = (_iron_page_scale(ctx, page, match,
                                   on_missing=(None if p.patch_missing != "skip" else
                                               lambda rid: patch_missing.setdefault(rid, []).append("iron_scale")))
                  if iron_ctx else None)
    # 印章／污损遮挡（`occluded_gate`，overview#195）：{字位 id: (密度, 默认字, 来源)}
    # 4c 格况（2026-11-28 起缺省开、必需上游）：探测原值一律读 `cell_state` 产物，不再现算；缺产物或缺探测器直接报错
    cstate = ctx.product("cell_state", page)
    _cs_ran = frozenset(cstate.ran)
    _cs_need = {n for n, on in (("occluded", p.occluded_gate), ("seal_blank", p.seal_blank_page and p.lane_seal),
                                ("seg_box", bool(p.seg_box_check)), ("ink", p.ink_marks), ("jiazhu_uneven", True),
                                ("header_formula", p.lane_header_formula)) if on}
    if _cs_need - _cs_ran:
        raise RuntimeError(f"char_decide p{page}: cell_state 产物缺探测器 {sorted(_cs_need - _cs_ran)}"
                           "（4c 与收尾参数不一致，重跑 cell_state）")
    occ = (cstate.occluded_map() if p.occluded_gate else {})
    # 近似字闸（overview#276）：{近似例 id}、{刻例全是近似例的 (字)}；表空时两个都是空集
    apx_ids, apx_only = (_approx_index(p.db_path) if p.approx_fingerprint
                         else ({}, frozenset()))
    # 本页读序最后一格（`context_page_end_review`）：末列（col 最大）按读序的最后一个字位
    _ok_cols = [c for c in match.columns if c.ok and c.chars]
    page_last_id = (sort_by_reading(last_col(_ok_cols).chars)[-1].id
                    if _ok_cols else None)
    return _aref, always, amap, apx_ids, apx_only, coord_cache, coord_conflict, cstate, dmap, imap, iron_cp_tie, iron_ctx, iron_ex_missing, iron_ns, iron_scale, match, mmap, mmap_raw, n_auto, n_excluded, n_review, n_seed, occ, omap, os_claims, out, page_last_id, patch_missing, rtop, soft_patch


def _align(ctx: RunContext, page: int) -> dict[str, tuple[str, str]]:
    """`align_ref` 的产物 → {字位: (整理本字, equal|replace)}。

    Step5-d 已经把 8-gram 锚定 + difflib 挪成正式 Step（`steps/align_ref.py`）：
    这里只读它的产物，不再自己 import `gold.v2_align` 的私有函数现算一遍——
    那是任务书点名的"绕道读金标"，对齐这个动作因此在两处各算一遍、互相漂移。
    产物缺失或未锚定就返回空表，所有整理本通道自动失效，退回改动之前的行为，
    不会把错的/缺的对齐硬塞进准入。这是「拿不准就保持基线」在这一层的落法。
    """
    return _text_refs_of(_opt(ctx, "align_ref", page))   # 解析在 steps/decide.py（读口 ref_of 同一处）
