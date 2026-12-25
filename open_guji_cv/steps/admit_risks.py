# -*- coding: utf-8 -*-
"""证据计分二期的风险标记（CV0 2026-12-23）。

**ref_only_form**：整理本不能单独证明字形。三条说的是同一件事，合成一条、同一格只算一次（协调者 12-23）：

- U1（CV4 `ref_pair_not_alone`）：放行字＝整理本字 R，库首位 L≠R，(R, L) 是登记过的同对字（形近字组登记表 v2 的字对，含单立字对；
  外加简繁对 `simp_pairs`）→ 字形这一路不撑 R，只剩整理本。康熙04 30 页：多拦 184 格，用户点选证实写错形 137、误拦 7、未知 40，改字 0、人裁 0 变。
- 自动刻例不独立（CV3／CV4 12-23；康熙「為」自我加强 174 格）：库首位＝R，但命中的刻例按来源现算是机器自动入库（`auto`）或 AI 级，
  且第二候选与 R 是登记异体对 → 库首位与整理本其实是一路证据。唯一真源是刻例来源（字形库 evidence.level，GM2 按 CV3 表写回），
  不读 `cand_ref_only`（协调者 12-23 03:42Z：不留死代码）。
- 库推翻整理本（lib_replaces_ref）：放行字＝库首位≠R、两者是登记异体对、撑它的刻例来源不独立 → 退待审。
- 没有整理本字、只靠不独立刻例放行（lib_alone）：只记 probe，数各书多少再定。
- 库首位分差太小（协调者 12-23）：库首位＝R、次选是登记异体、分差 <`LIB_TIE_GAP` → 库首位不单独作证（人裁刻例撑着也一样，如史記「擊／撃」）。
- match_ref 只差字形（SJ 史記 24、25 册码位归一 A/B）：同上两种情形之一，不另判。

只管看整理本的放行通道（`REF_CHANNELS`）；人裁、序列定字、文意通道不动；只放→审，不改字。
降下的格疑问码 `ref_only_form`，待审原因按现行规矩（形近字按文意，拿不准挂网站待审）。
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from pathlib import Path

#: 看整理本的放行通道（CV4 U1 口径＋witness3／ref_lib：协调者 12-23「凡是拿库首位去放行的通道都算」）
REF_CHANNELS = frozenset({"match_ref", "match_replace", "match_ref_weak", "match_margin", "rare_ref", "follow_ref",
                          "match_solo", "witness3", "ref_lib"})


@lru_cache(maxsize=1)
def _pairs() -> tuple[frozenset, frozenset]:
    """(同对字集合, 其中登记成异体的子集)；元素是无序字对 frozenset。读不到登记表 → 空（不拦）。"""
    allp, var = set(), set()
    try:
        from ..groups.near_registry import load
        for g in load().groups.values():
            cs = list(g.chars)
            for i, a in enumerate(cs):
                for b in cs[i + 1:]:
                    if a != b:
                        allp.add(frozenset((a, b)))
                        if g.type == "variant":
                            var.add(frozenset((a, b)))
    except Exception:            # noqa: BLE001
        pass
    try:
        from .seed_admit_lanes import simp_pairs
        for t, s in simp_pairs():
            allp.add(frozenset((t, s)))
    except Exception:            # noqa: BLE001
        pass
    return frozenset(allp), frozenset(var)


#: 库首位证据按「首位－次位（登记异体）」分差分段给权重（CV4 12-23 康熙03 曲线，协调者采纳；参数 `ref_only_form.gap_weights` 可覆盖）：
#: [(上界, 权重)]，分差 < 上界取该权重；超过最后一段权重 1。<0.005 首位对约 55–60%；0.005–0.02 约 80%；0.02–0.03 约 93%；≥0.03 约 98%。
GAP_WEIGHTS: tuple = ((0.005, 0.0), (0.02, 0.4), (0.03, 0.8))
#: 分差权重低于这个数就退待审（参数 `ref_only_form.min_weight`，书层可覆盖）。协调者 12-23 03:41Z 定：全书缺省 0＝只记录不拦
#: （三史、全唐文分差 <0.005 时库首位仍对 93%～100%，拐点不跨书）；康熙书层设 0.4（只退 <0.005 那段）。来源不独立的不受这个数管，照样退。
MIN_LIB_WEIGHT = 0.0
#: 对手形刻例少于这个数：库首位不能当判别证据（只记录）。暂按本书全部刻例数算，不分来源（CV4 原议「独立人裁刻例 ≥3」，回放后再收紧）
OPP_MIN = 3
#: 非登记异体对（形近组、登记表外）的小分差只记 probe 的上限
PROBE_GAP = 0.02
LIB_TIE_GAP = GAP_WEIGHTS[0][0]   # 兼容：carved_form 等只要单线的地方


def gap_weight(gap: float | None, weights=GAP_WEIGHTS) -> float:
    """分差 → 库首位证据权重（0～1）；没有次选（gap None）→ 1。"""
    if gap is None:
        return 1.0
    for hi, w in weights:
        if gap < hi:
            return float(w)
    return 1.0


def gap_band(gap: float | None, weights=GAP_WEIGHTS) -> str:
    """回放分段报数用的段名，如 "<0.005"、"0.005-0.02"、">=0.03"。"""
    lo = 0.0
    if gap is not None:
        for hi, _w in weights:
            if gap < hi:
                return f"<{hi}" if lo == 0 else f"{lo}-{hi}"
            lo = hi
    return f">={lo}"


def _lib_origin(cell_id: str, mid: dict, origins: dict) -> str | None:
    """库首位这一路为什么不是独立的字形证据；是独立的（或读不到来源）返回 None。

    - "auto_exemplar"：命中的刻例按来源现算（`glyph_signals.origin_of`）是 auto／ai（含旧的 AI 误记人裁，level=ai）／voided，
    - "no_level"：provenance=human 但没记 level（origin_of 给 unknown）。协调者 12-23 03:19Z 定：刻例是不是人裁由来源事件的
      level 定（levels.is_human_truth），CV3 全量查出「刻例→level」表，GM2 一次写回字形库 evidence.level，cv 只读库、不现查中心库。
      写回后还剩 unknown 的就是「找不到来源事件」——**不算独立**（缺省 `no_level="hold"`），回放单独计数。
      **写回前别开这条**：康熙、史記、漢書的人裁刻例写回前全是 unknown，会拦下全部登记异体字。
    - "no_origin"：缺 matched_id 或库里读不到这条刻例——不拦，只记 probe 计数。
    按该格命中的那条刻例（matched_id）判，不按字。人裁（origin=human）返回 None。"""
    o = origins.get(mid.get(cell_id))
    if o in ("auto", "ai", "voided"):
        return "auto_exemplar"
    if o == "unknown":
        return "no_level"
    if o is None:
        return "no_origin"
    return None


def _top_cand_id(c: dict) -> str | None:
    """glyph_match 格记录里库首位候选的刻例号：`cand_id`（只存首位），或 `cand_ids[0]`（与 candidates 等长的旧写法）。"""
    if c.get("cand_id"):
        return c["cand_id"]
    ci = c.get("cand_ids") or []
    cs = c.get("candidates") or []
    return ci[0] if ci and cs and len(ci) == len(cs) and ci[0] else None


def _is_human(rec) -> bool:
    return rec.channel == "human" or rec.provenance == "human"


def ref_only_form_pass(res, align: dict | None, gm: dict | None, origins: dict, *,
                      weights=GAP_WEIGHTS, min_weight: float = MIN_LIB_WEIGHT, no_level: str = "hold",
                      source: str = "probe", counts: dict | None = None, counts_trusted: dict | None = None) -> int:
    """就地把命中 ref_only_form 的放行格降成待审，返回降了几格。`origins`：刻例 id → 来源（`glyph_signals.origin_of`）。
    一格只落一档、只扣一次（CV4 12-23 三节）：U1 → 退；否则「库证据」＝min(来源权重, 分差权重 S(gap))，来源不独立时来源权重 0；
    库证据 < `min_weight` 退待审（why＝来源原因码或 lib_tie）。只管次选是登记异体对的格；`no_level`："hold"／"pass"。
    没退的登记异体格在 evidence.ref_only_probe 记下 {why, gap, band, w}（回放按段数数用）。
    `source`："probe"（缺省：来源不独立、找不到事件只记录——协调者 12-23 07:12Z 定，康熙03 已知错 6 格修库后 U1 单独 6/6）／"hold"（书层可开：只对登记异体对生效）。
    `counts`：本书字形库每字刻例数（`seed_admit_pick._keben_counts`）。登记异体对的对手形刻例 < `OPP_MIN` 时，库首位必然是有刻例那侧、
    不能当判别证据——只记 evidence.lib_rival_absent，不拦（CV4／协调者 12-23；某书×字对确有错放由 GM4 补对手形刻例）。"""
    from .seed_admit_common import _demote
    allp, var = _pairs()
    if not allp:
        return 0
    align = align or {}
    ref = {c["id"]: c.get("align_char") for c in align.get("chars", []) if c.get("align_char")}
    for c in align.get("coord") or []:
        if c.get("ref_char") and c["id"] not in ref:
            ref[c["id"]] = c["ref_char"]
    cands, mid = {}, {}
    for col in (gm or {}).get("columns", []):
        for c in col.get("chars", []):
            cands[c["id"]] = c.get("candidates") or []
            # 库首位候选命中的刻例号（CV3：cand_id，协调者 12-23 选只存首位；兼容 cand_ids 列表）：有就用它判来源，
            # 覆盖 unsure 格（库首位只是候选、格上没 matched_id）；旧包没有这个字段照 matched_id，再没有就 no_origin 只记。
            top_id = _top_cand_id(c)
            if top_id:
                mid[c["id"]] = top_id
                continue
            if c.get("matched_id"):
                mid[c["id"]] = c["matched_id"]
    partners: dict = {}
    for pr in var:
        a, b = tuple(pr)
        partners.setdefault(a, set()).add(b)
        partners.setdefault(b, set()).add(a)
    n = 0
    for col in res.columns or []:
        for rec in col.chars or []:
            if not rec.admit or _is_human(rec) or rec.channel not in REF_CHANNELS or "excluded" in (rec.doubts or []):
                continue
            r = ref.get(rec.id)
            cs = cands.get(rec.id) or []
            if not cs or not rec.char:
                continue
            top = cs[0][0]
            second = cs[1][0] if len(cs) > 1 else None
            gap = round(float(cs[0][1]) - float(cs[1][1]), 4) if second is not None else None
            why = probe = None
            if not r:
                # 情形 4（协调者 12-23 03:42Z）：没有整理本字、放行字＝库首位、撑它的刻例来源不独立——这次只记录、数各书有多少
                if rec.char == top and _lib_origin(rec.id, mid, origins) in ("auto_exemplar", "no_level"):
                    rec.evidence = {**(rec.evidence or {}), "ref_only_probe": {
                        "why": "lib_alone", "origin": _lib_origin(rec.id, mid, origins), "gap": gap}}
                continue
            if rec.char != r:
                # 放行字＝库首位≠整理本、两者是登记异体对：机器拿库推翻整理本。来源不独立 → 退（why=lib_replaces_ref）；
                # 来源独立的只记录（分差小的也先不拦，有意收窄）。
                if rec.char == top and frozenset((r, top)) in var:
                    o = _lib_origin(rec.id, mid, origins)
                    if (o == "auto_exemplar" or (o == "no_level" and no_level != "pass")) and source != "probe":
                        why = "lib_replaces_ref"
                    elif o in ("auto_exemplar", "no_level"):
                        probe = {"why": "lib_replaces_ref", "src": o, "gap": gap, "ref": r, "only": "probe"}
                    elif gap is not None and gap < PROBE_GAP:
                        probe = {"why": "lib_over_ref", "gap": gap, "band": gap_band(gap, weights), "ref": r}
                if why is None:
                    if probe:
                        rec.evidence = {**(rec.evidence or {}), "ref_only_probe": probe}
                    continue
            sec_var = second is not None and frozenset((r, second)) in var
            if why is not None:
                pass                                   # lib_replaces_ref 已定
            elif top != r and frozenset((r, top)) in var:
                why = "lib_other_form"                 # U1：库首位是登记异体对的另一形
            elif top != r and frozenset((r, top)) in allp:
                # 形近组（非异体）只记录、定案不拦（协调者 12-23）：三本盲看可评估 18 格拦对 2 拦错 16；拦对的 申中、水氷 无信号能单独分出；
                # 漢書40 248 格再过文意盲判，指向另一字的 7 格看图真错 0（ai-team domain/CV/CV4/盲看-二期回放-1223/）。不加窄闸、不加文意步。
                probe = {"why": "lib_other_near", "gap": gap, "band": gap_band(gap, weights), "lib": top}
            elif top == r and sec_var:
                # 有意收窄（协调者 12-23 03:41Z）：只管「放行字＝库首位＝整理本、次位是登记**异体**对」。
                # ①放行字＝库首位≠整理本（汉书 17:133:2:8 禄／祿）②形近组（康熙 丸／九）③登记表外的对，都先只记 probe 不拦，量够再扩。
                o = _lib_origin(rec.id, mid, origins)
                w_src = 0.0 if (o == "auto_exemplar" or (o == "no_level" and no_level != "pass")) else 1.0
                w_gap = gap_weight(gap, weights)
                if w_src == 0.0 and source == "probe":
                    # 书层只记来源：来源这一条不退审，但分差规则照走（CV4 12-23 复核）
                    probe = {"why": o, "gap": gap, "band": gap_band(gap, weights), "w": 0.0, "only": "probe"}
                    w_src = 1.0
                if w_src == 0.0:
                    why = o                            # 来源不独立：库证据 0，不看分差（取较小值，一格只计一次）
                elif w_gap < min_weight:
                    why = "lib_tie"                    # 分差权重低于本书门槛（缺省 0＝只记录；康熙书层 0.4）
                elif probe is None and (w_gap < 1.0 or o in ("no_level", "no_origin")):
                    probe = {"why": o or "lib_tie", "gap": gap, "band": gap_band(gap, weights), "w": w_gap}
            elif top == r and second is not None and gap is not None and gap < PROBE_GAP:
                # 只记录：次位与 R 同在形近组（不是异体）或登记表外——用来找登记表漏的对（pairkind.tsv 漏 爲／為）
                kind = "near_pair_gap" if frozenset((r, second)) in allp else "nonpair_gap"
                probe = {"why": kind, "gap": gap, "band": gap_band(gap, weights), "second": second}
            if why is None and counts is not None and rec.char == r == top:
                thin = sorted(b for b in partners.get(r, ()) if counts.get(b, 0) < OPP_MIN)
                if thin:
                    rec.evidence = {**(rec.evidence or {}), "lib_rival_absent": {
                        "opp": thin, "n": [counts.get(b, 0) for b in thin], "n_self": counts.get(r, 0),
                        **({"n_trusted": [counts_trusted.get(b, 0) for b in thin]} if counts_trusted is not None else {})}}
            if why is None:
                if probe:
                    rec.evidence = {**(rec.evidence or {}), "ref_only_probe": probe}
                continue
            _demote(rec, "ref_only_form")
            rec.admit, rec.channel = False, None
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "ref_only_form"]))
            rec.evidence = {**(rec.evidence or {}), "ref_only_form": {"why": why, "ref": r, "lib": top, "gap": gap,
                                                                        "band": gap_band(gap, weights)}}
            n += 1
    return n


#: 「本书该异体对两形平局」的分差线：首位−次位小于它才算平局格（与 `ai-team domain/CV/CV4/分不开字对表-1223/tie_pairs.py` 的 GAP 同值）
TIE_PAIR_GAP = 0.02


def tie_pair_pass(res, align: dict | None, gm: dict | None, tie_pairs, *, gap_line: float = TIE_PAIR_GAP) -> int:
    """就地把命中「分不开字对」的放行格降成待审，返回降了几格（CV4 12-23，CV0 定）。
    `tie_pairs`：书层 `char_decide.tie_pairs` 里 active 的无序字对，`[{"a": 㑹, "b": 會, "basis": …, "note": …}, …]`（也认 [a, b] 两字）；空＝什么都不做。
    命中条件：放行字＝整理本字 R＝库首位，库首位与次位是表里的字对（两个方向都算），首位−次位 < `gap_line`，通道看整理本（`REF_CHANNELS`）。
    不动：人裁、provenance=seed 的种子格、疑问码带 excluded 的格、没有整理本字的格；只放→审、不改字；已有放行格由重算决定，这里只管这一遍新出的格。
    退下的格疑问码 `lib_tie_pair`，evidence.lib_tie_pair 记 {pair, gap, ref, basis}。"""
    from .seed_admit_common import _demote
    pairs = {}
    for t in tie_pairs or ():
        a, b = (t.get("a"), t.get("b")) if isinstance(t, dict) else (t[0], t[1])
        if a and b and a != b:
            pairs[frozenset((a, b))] = (t.get("basis") if isinstance(t, dict) else None)
    if not pairs:
        return 0
    align = align or {}
    ref = {c["id"]: c.get("align_char") for c in align.get("chars", []) if c.get("align_char")}
    for c in align.get("coord") or []:
        if c.get("ref_char") and c["id"] not in ref:
            ref[c["id"]] = c["ref_char"]
    cands = {c["id"]: c.get("candidates") or [] for col in (gm or {}).get("columns", []) for c in col.get("chars", [])}
    n = 0
    for col in res.columns or []:
        for rec in col.chars or []:
            if not rec.admit or _is_human(rec) or rec.provenance == "seed" or rec.channel not in REF_CHANNELS \
                    or "excluded" in (rec.doubts or []):
                continue
            r, cs = ref.get(rec.id), cands.get(rec.id) or []
            if not r or len(cs) < 2 or rec.char != r or cs[0][0] != r:
                continue
            key = frozenset((r, cs[1][0]))
            if key not in pairs:
                continue
            raw = float(cs[0][1]) - float(cs[1][1])      # 用未取整的差比线（0.01996 取整成 0.02 会漏拦）；evidence 里才记取整值
            if raw >= gap_line:
                continue
            gap = round(raw, 4)
            _demote(rec, "lib_tie_pair")
            rec.admit, rec.channel = False, None
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "lib_tie_pair"]))
            rec.evidence = {**(rec.evidence or {}), "lib_tie_pair": {"pair": "".join(sorted(key)), "gap": gap, "ref": r,
                                                                      **({"basis": pairs[key]} if pairs[key] else {})}}
            n += 1
    return n


def pair_opposite_pass(res, align: dict | None, gm: dict | None) -> int:
    """就地把「反着 3b＋整理本放」的格降成待审，返回降了几格（归类表 B14；CV4 12-23，CV0 定并进形近护栏，不加开关）。
    命中条件：放行字＝库首位≠整理本字 R、通道看整理本（`REF_CHANNELS`，即库首位替换了整理本字），且 3b（`stage.pair`）对
    {放行字, R} 这一对有终判档（tier ≥3）、倾向 R。3b 与整理本两路同指一形，库首位单独反对。只放→审、不改字。
    不动：人裁、provenance=seed 的种子格、疑问码带 excluded 的格、没有整理本字的格。退下的格疑问码 `pair_clf_opposite`
    （待审原因归 near_form_guard），evidence.pair_clf_opposite 记 {pair, tier, p, ref}。"""
    from .seed_admit_common import _demote
    align = align or {}
    ref = {c["id"]: c.get("align_char") for c in align.get("chars", []) if c.get("align_char")}
    for c in align.get("coord") or []:
        if c.get("ref_char") and c["id"] not in ref:
            ref[c["id"]] = c["ref_char"]
    cells = {c["id"]: c for col in (gm or {}).get("columns", []) for c in col.get("chars", [])}
    n = 0
    for col in res.columns or []:
        for rec in col.chars or []:
            if not rec.admit or _is_human(rec) or rec.provenance == "seed" or rec.channel not in REF_CHANNELS \
                    or "excluded" in (rec.doubts or []):
                continue
            r, m = ref.get(rec.id), cells.get(rec.id) or {}
            cs = m.get("candidates") or []
            if not r or not rec.char or rec.char == r or not cs or cs[0][0] != rec.char:
                continue
            row = next((x for x in ((m.get("stage") or {}).get("pair") or [])
                        if set(x.get("pair") or "") == {rec.char, r} and x.get("lean") == r
                        and isinstance(x.get("tier"), int) and x["tier"] >= 3), None)   # tier="context" 是字符串，不是终判档
            if row is None:
                continue
            _demote(rec, "pair_clf_opposite")
            rec.admit, rec.channel = False, None
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "pair_clf_opposite"]))
            rec.evidence = {**(rec.evidence or {}), "pair_clf_opposite": {"pair": row.get("pair"), "tier": row["tier"],
                                                                          "p": row.get("p"), "ref": r}}
            n += 1
    return n


#: 3b 终判档下限（`pair_clf_oppose`）：`stage.pair` 里 tier 是整数的才是终判档，"context" 之类字符串不算
PAIR_OPPOSE_MIN_TIER = 3
#: `no_exemplar` 的库首位把握线：首位低于它不算「库说是另一字」
NO_EXEMPLAR_TOP_COV = 0.90


def pair_clf_oppose_pass(res, gm: dict | None, *, min_tier: int = PAIR_OPPOSE_MIN_TIER) -> int:
    """就地把「3b 终判档反对放行字」的格降成待审，返回降了几格（CV4 2026-12-25，全唐文误字成因，CV0 令做成开关）。
    与 `pair_opposite_pass` 的区别：不要求放行字＝库首位、不要求整理本字、不限放行通道——任何非人裁通道放的字 C，只要
    3b（`stage.pair`）对 {C, X} 这一对有终判档（tier ≥ `min_tier`）且倾向 X ≠ C，就不放。全唐文 272 个误字格里 3b 本来
    站在对的一边、被后面的通道改掉的有 57 格（tier≥2 口径）。
    不动：人裁、provenance=seed 的种子格、疑问码带 excluded 的格、通道 pair_clf（分类器自己的放行）、vis_ruling。
    退下的格疑问码 `pair_clf_oppose`（待审原因归 near_form_guard），evidence.pair_clf_oppose 记 {pair, tier, p, lean}。"""
    from .seed_admit_common import _demote
    cells = {c["id"]: c for col in (gm or {}).get("columns", []) for c in col.get("chars", [])}
    n = 0
    for col in res.columns or []:
        for rec in col.chars or []:
            if not rec.admit or _is_human(rec) or rec.provenance == "seed" or rec.channel in ("pair_clf", "vis_ruling") \
                    or "excluded" in (rec.doubts or []) or not rec.char:
                continue
            rows = ((cells.get(rec.id) or {}).get("stage") or {}).get("pair") or []
            row = next((x for x in rows if rec.char in (x.get("pair") or "") and len(x.get("pair") or "") == 2
                        and x.get("lean") and x["lean"] != rec.char and x["lean"] in x["pair"]
                        and isinstance(x.get("tier"), int) and x["tier"] >= min_tier), None)
            if row is None:
                continue
            _demote(rec, "pair_clf_oppose")
            rec.admit, rec.channel = False, None
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "pair_clf_oppose"]))
            rec.evidence = {**(rec.evidence or {}), "pair_clf_oppose": {"pair": row.get("pair"), "tier": row["tier"],
                                                                        "p": row.get("p"), "lean": row["lean"]}}
            n += 1
    return n


def no_exemplar_pass(res, gm: dict | None, counts: dict | None, *, top_cov: float = NO_EXEMPLAR_TOP_COV,
                     absent_cov: float = 0.0) -> int:
    """就地把「放行字在本书字形库里没有刻例、库首位又是另一字」的格降成待审，返回降了几格（CV4 2026-12-25，CV0 12-25 定第 1 条）。
    命中条件：非人裁通道放的字 C，C 不在 3a 候选里、字形库里 C 的刻例数为 0（`counts`，读不到＝空表＝不拦），
    库首位 T≠C 且把握 ≥ `top_cov`（库明说是另一字）。只放→审、不改字。
    `absent_cov`>0 时另加一支「候选缺席」：C 不在 3a 候选里（候选只有前几名，C 有刻例也可能排不进）、库首位把握 ≥ `absent_cov`，
    不看刻例数——真回放里 御／葈 被放成 witness3／rare_ref，库首位銜／𦯧 0.96／0.94，御 在库里其实有刻例，只按刻例数拦不住。
    不动：人裁、provenance=seed 的种子格、疑问码带 excluded 的格、vis_ruling。
    退下的格疑问码 `no_exemplar`（待审原因归 near_form_guard），evidence.no_exemplar 记 {lib, cov}。"""
    from .seed_admit_common import _demote
    if not counts and not absent_cov:
        return 0
    counts = counts or {}
    cells = {c["id"]: c for col in (gm or {}).get("columns", []) for c in col.get("chars", [])}
    n = 0
    for col in res.columns or []:
        for rec in col.chars or []:
            if not rec.admit or _is_human(rec) or rec.provenance == "seed" or rec.channel == "vis_ruling" \
                    or "excluded" in (rec.doubts or []) or not rec.char:
                continue
            cs = (cells.get(rec.id) or {}).get("candidates") or []
            if not cs or cs[0][0] == rec.char or any(c[0] == rec.char for c in cs):
                continue
            cov = float(cs[0][1])
            if not ((counts and cov >= top_cov and counts.get(rec.char, 0) == 0) or (absent_cov and cov >= absent_cov)):
                continue
            _demote(rec, "no_exemplar")
            rec.admit, rec.channel = False, None
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "no_exemplar"]))
            rec.evidence = {**(rec.evidence or {}), "no_exemplar": {"lib": cs[0][0], "cov": round(float(cs[0][1]), 4)}}
            n += 1
    return n


#: 上下文强烈反对的把握线
CTX_OPPOSE_P = 0.99
#: 两字的字形分最多差多少还算「字形也说得通」（放行字−上下文选的字，3a 候选分）。70 册回放、按已看书影的格算：
#: ≤0.01 真错 31／刻本如此 15，≤0.02 是 37／42，不设是 42／67
CTX_OPPOSE_GAP = 0.01


@lru_cache(maxsize=1)
def ctx_oppose_pairs() -> frozenset:
    """上下文可以拦的字对（无序对）：近形登记表 `handling.context` 为真的组，加混用字组登记表（`wenyi.json`，用户定按文意判的，如天夭）。
    登记成异体的对、`VariantMap` 同语义的对不算：同义异体只按字形判（用户 12-23）；没登记的组缺省不拦（CV0／CV4 12-24）。"""
    from ..clustering.variants import VariantMap
    from ..groups import near_registry, wenyi
    groups = [g.chars for g in near_registry.load().groups.values() if g.type != "variant" and g.handling["context"]]
    groups += wenyi.groups().values()
    sem, var = VariantMap.load().semantic, _pairs()[1]
    return frozenset(p for cs in groups for a in cs for b in cs if a != b
                     for p in [frozenset((a, b))] if p not in var and sem(a) != sem(b))


def ctx_oppose_pass(res, gm: dict | None, layered: dict | None) -> int:
    """就地把「语料上下文强烈反对、字形也说得通」的放行格降成待审，返回降了几格（2026-12-24，用户定「记录和拦错一起上」）。
    命中条件：`context_layered` 对放行字所在字组选了另一个字、把握 ≥ `CTX_OPPOSE_P`，且那个字也在 3a 候选里、
    字形分最多比放行字低 `CTX_OPPOSE_GAP`，两字是 `ctx_oppose_pairs` 里的对。只放→审、不改字；不看放行通道（整理本与刻本不同的格正是要找的）。
    不动：人裁、已有看图裁定（`vis_ruling`）、provenance=seed 的种子格、疑问码带 excluded 的格。
    退下的格疑问码 `ctx_oppose`（待审原因归 near_form_guard），evidence.ctx_oppose 记 {char, p, gap, ctx, seen}。"""
    from .seed_admit_common import _demote
    said = {(c["id"], ch): c for col in (layered or {}).get("columns", []) for c in col.get("chars", [])
            if c["p"] >= CTX_OPPOSE_P for ch in c["group"] if ch != c["char"]}
    if not said:
        return 0
    allowed = ctx_oppose_pairs()
    cands = {c["id"]: c.get("candidates") or [] for col in (gm or {}).get("columns", []) for c in col.get("chars", [])}
    n = 0
    for col in res.columns or []:
        for rec in col.chars or []:
            if not rec.admit or _is_human(rec) or rec.channel == "vis_ruling" or rec.provenance == "seed" \
                    or "excluded" in (rec.doubts or []):
                continue
            o = said.get((rec.id, rec.char))
            sims = {c: float(s) for c, s in cands.get(rec.id) or []}
            if o is None or frozenset((rec.char, o["char"])) not in allowed or rec.char not in sims or o["char"] not in sims:
                continue
            gap = round(sims[rec.char] - sims[o["char"]], 4)      # 候选分本身是四位小数，取整只去浮点尾差
            if gap > CTX_OPPOSE_GAP:
                continue
            _demote(rec, "ctx_oppose")
            rec.admit, rec.channel = False, None
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "ctx_oppose"]))
            rec.evidence = {**(rec.evidence or {}), "ctx_oppose": {"char": o["char"], "p": o["p"], "gap": gap,
                                                                    "ctx": o.get("ctx"), "seen": dict(zip(o["group"], o.get("seen") or []))}}
            n += 1
    return n


def count_why(res) -> Counter:
    return Counter(((r.evidence or {}).get("ref_only_form") or {}).get("why")
                   for col in res.columns or [] for r in col.chars or [] if (r.evidence or {}).get("ref_only_form"))

#: `meaning_ctx_only_pass` 不降的通道：文意（context）、字组流程（group_flow）、人裁与不看字形的通道（印章、空白、符号、折行）。
#: 其余通道（match_ref／match_replace／match_margin／match_ref_weak／ref_lib／ref_ctx／rare_ref／witness3／coord_fallback／
#: match_solo／book_knn／near_knn／iron／consensus_lib／split_ref／edge_pair／rr_shape／pair_shape 等）都靠字形库或整理本，对
#: 「字形分不开、含义不同」的字对不能当依据。
MEANING_ONLY_KEEP = frozenset({"context", "group_flow", "human", "seed", "seal", "blank_ink", "symbol_ref_blank", "symbol_shape",
                               "fold", "juan", "vis_ruling"})


@lru_cache(maxsize=2)
def meaning_only_pairs(path: str | None = None) -> frozenset:
    """`config/dicts/meaning_only_pairs.tsv` → {frozenset({甲, 乙})}（表里加行即生效；文件缺＝空）。"""
    from open_guji_cv.cv_root import cv_root
    p = Path(path) if path else cv_root() / "config" / "dicts" / "meaning_only_pairs.tsv"
    out = set()
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            f = line.split("\t")
            if line.strip() and not line.startswith("#") and len(f) >= 2 and len(f[0]) == 1 and len(f[1]) == 1 and f[0] != f[1]:
                out.add(frozenset((f[0], f[1])))
    return frozenset(out)


MEANING_ONLY_GAP = 0.008   # 抽样定的库分差界：整理本与首选同字、对位稳时，对手字在库第二、与首选 cov 差 < 此值才退（脉经 1:24:11:13 差 .0073、1:22:3:18a 差 .0022 必须退住）


def meaning_ctx_only_pass(res, gm: dict | None, align: dict | None = None, pairs=None, gap: float = MEANING_ONLY_GAP) -> int:
    """就地把「牵涉纯文意字对、却凭库匹配／整理本通道放行」且证据站不稳的格降成待审，返回降了几格（CV4 2026-12-25，CV0 令；缺省关）。
    牵涉＝放行字在某对里，且对里另一个字（对手）是整理本字或 3a 候选前三之一。通道不在 `MEANING_ONLY_KEEP` 才看，且只退「站不稳」的：
    ① 没有整理本字（只靠库）；② 整理本对位不是 equal（replace 等，对位不稳）；③ 对手字是库首位（库反对放行字）；
    ④ 对手字在库第二、与首选 cov 差 < `gap`（库分近平分）。整理本与首选同字、对位 equal、库分差明显的照放。`gap`≥1＝不看分差全退。
    抽样（汉书、史記、后汉书、全唐文各 100 个被全量规则退掉的格，opus／sonnet 两路只凭文意盲判）：0 格两路都不同意放行字，
    所以不收窄的全量规则（汉书 3.12%）多退的几乎都是本来对的，才有这几条。
    疑问码 `pure_meaning_pair`（待审原因归 near_form），evidence.meaning_only 记 {pair, channel, why}。
    不动：人裁、provenance=seed、疑问码带 excluded 的格、`MEANING_ONLY_KEEP` 里的通道。只放→审，不改字。"""
    from .seed_admit_common import _demote
    pairs = meaning_only_pairs() if pairs is None else frozenset(pairs)
    if not pairs:
        return 0
    cells = {c["id"]: c for col in (gm or {}).get("columns", []) for c in col.get("chars", [])}
    aln = {c["id"]: c for c in (align or {}).get("chars", [])}
    n = 0
    for col in res.columns or []:
        for rec in col.chars or []:
            if not rec.admit or _is_human(rec) or rec.provenance == "seed" or rec.channel in MEANING_ONLY_KEEP \
                    or "excluded" in (rec.doubts or []) or not rec.char:
                continue
            cs = sorted((cells.get(rec.id) or {}).get("candidates") or [], key=lambda t: -t[1])
            a = aln.get(rec.id) or {}
            ref = a.get("align_char")
            led_ref = ((rec.evidence or {}).get("ledger") or {}).get("ref")
            ref_op = a.get("align_op")
            if not ref and isinstance(led_ref, (list, tuple)) and led_ref and led_ref[0]:
                ref, ref_op = led_ref[0], (led_ref[1] if len(led_ref) > 1 else None)
            top3 = [c[0] for c in cs[:3]]
            hit = next((pr for pr in pairs if rec.char in pr and (pr - {rec.char}) <= (set(top3) | ({ref} if ref else set()))), None)
            if hit is None:
                continue
            (partner,) = hit - {rec.char}
            why = None
            if not ref:
                why = "no_ref"
            elif ref_op not in (None, "equal"):
                why = "ref_unstable"
            elif cs and cs[0][0] == partner:
                why = "lib_opposes"
            elif len(cs) > 1 and cs[1][0] == partner and float(cs[0][1]) - float(cs[1][1]) < gap:
                why = "lib_tie"
            if why is None:
                continue
            ch = rec.channel
            _demote(rec, "meaning_ctx_only")
            rec.admit, rec.channel = False, None
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "pure_meaning_pair"]))
            rec.evidence = {**(rec.evidence or {}), "meaning_only": {"pair": "".join(sorted(hit)), "channel": ch, "why": why}}
            n += 1
    return n
