"""第四步「定字」的公共读口（CV4 整理 P1a，2026-11-28）。

`seed_admit` 以前在两处各自读 `align_ref` 产物：`_align`（8-gram 文本对位 `chars`）、`_coord_refs`（坐标对位 `coord`），
读法与「缺了怎么办」各写一遍。这里收成一处：

- `text_refs(ref)`  → `{字位: (整理本字, equal|replace)}`（只认锚定了的页；产物缺失或未锚定 → 空表，所有整理本通道自动失效）；
- `coord_refs(ref)` → `{字位: 整理本字}`（空串＝坐标对位说是空格位；缅甸字母占位按缺字〓看，见 `_ref_placeholder_norm`）；
- `ref_of(ctx, page)` → `{字位: {ref, via: text|coord|pin, op, coord?}}`：对外的合并读口（不改落盘，decide-bench、gate、manager 读它）。

`seed_admit._align`／`_coord_refs` 仍在原处（测试靠 `seed_admit._opt` 换产物），只是不再自己解析 `PageAlignRef`。
"""

from __future__ import annotations

from ..core.step import RunContext
from ..utils.gap import GAP_IMAGE, GAP_PUA, is_gap, is_ref_missing
from ..products.kinds.recog import PageAlignRef


def _opt(ctx: RunContext, kind: str, page: int):
    """可选上游：缺了就 None，不炸——OCR 要引擎、上下文要语料，都可能没有。"""
    try:
        return ctx.product(kind, page)
    except Exception:
        return None


def agree_unsure(match):
    """3a 一致度升档的 same（`via` 以 `agree` 起头）退回升档前的 unsure（`verdict=unsure`、`char`／`matched_id`／`via` 空）。
    主列与备选列都处理；没有 agree 格时原样返回同一对象。第四步各读口的 `agree_as_unsure`（缺省开）用。"""
    if match is None:
        return match

    def back(r):
        if r.verdict == "same" and str(getattr(r, "via", None) or "").startswith("agree"):
            return r.model_copy(update={"verdict": "unsure", "char": None, "matched_id": None, "via": None})
        return r

    def cols(cs):
        out, changed = [], False
        for cc in cs or []:
            if getattr(cc, "ok", True):
                chars = [back(r) for r in cc.chars]
                if any(a is not b for a, b in zip(chars, cc.chars)):
                    cc, changed = cc.model_copy(update={"chars": chars}), True
            out.append(cc)
        return out if changed else cs

    new_cols, new_alt = cols(match.columns), cols(getattr(match, "alt_columns", None))
    if new_cols is match.columns and new_alt is getattr(match, "alt_columns", None):
        return match
    return match.model_copy(update={"columns": new_cols, "alt_columns": new_alt} if new_alt is not None else {"columns": new_cols})


#: guard 值：3a `glyph_match.open_set` 降档（库外字拒识）。open_set 是**已知 guard**，不走「未知值失败就关」那支。
OPEN_SET_GUARD = "open_set"
#: guard=open_set 的格仍可放行的通道：只认参校类（整理本字给的字），且放行字须 ≠ `open_set.claim`（3a 被拒识的那个字）。
#: 依赖 3a 字的通道（match_solo、iron、via=agree、group_flow 的库字等）一律关。
OPEN_SET_REF_CHANNELS = frozenset({"match_ref", "coord_fallback", "rare_ref", "follow_ref"})


def open_set_claims(match) -> dict[str, str]:
    """本页 guard=open_set 的格 → {格 id: 3a 被拒识的字（`open_set.claim`，没有记 ""）}。主列与备选列都看。"""
    out: dict[str, str] = {}
    for cs in (getattr(match, "columns", None), getattr(match, "alt_columns", None)):
        for cc in cs or []:
            if not getattr(cc, "ok", True):
                continue
            for r in cc.chars:
                if getattr(r, "guard", None) == OPEN_SET_GUARD:
                    out.setdefault(r.id, str((getattr(r, "open_set", None) or {}).get("claim") or ""))
    return out


def open_set_unsure(match):
    """guard=open_set 的格（3a 已降成 unsure、`char` 空）把 guard 摘掉，当没有 3a 字的普通 unsure 走原通道
    （参校类通道照常，3a 字依赖的通道本来就没有 same 可用）；放行与否在收尾 `open_set_pass` 里按「参校字≠claim」把关。
    没有 open_set 格时原样返回同一对象。"""
    if match is None:
        return match

    def back(r):
        if getattr(r, "guard", None) == OPEN_SET_GUARD:
            return r.model_copy(update={"guard": None, "verdict": "unsure", "char": None, "matched_id": None, "via": None})
        return r

    def cols(cs):
        out, changed = [], False
        for cc in cs or []:
            if getattr(cc, "ok", True):
                chars = [back(r) for r in cc.chars]
                if any(a is not b for a, b in zip(chars, cc.chars)):
                    cc, changed = cc.model_copy(update={"chars": chars}), True
            out.append(cc)
        return out if changed else cs

    new_cols, new_alt = cols(match.columns), cols(getattr(match, "alt_columns", None))
    if new_cols is match.columns and new_alt is getattr(match, "alt_columns", None):
        return match
    return match.model_copy(update={"columns": new_cols, "alt_columns": new_alt} if new_alt is not None else {"columns": new_cols})


def ref_only_view(match, refs: dict[str, str]):
    """库命中只来自 ref_only 刻例（glyph_match 记录的可选键 `cand_ref_only`，CV3 2026-12-23）的候选字，
    **且这个字就是本格整理本字**时，第四步当「库里没有这个字的独立证据」：从候选里摘掉；首位本身就是它的 same 格
    退成 unsure。`refs` ＝ {格 id: 整理本字}。

    ref_only 刻例＝标签在异体组、放行只靠整理本入库的 auto 刻例，对整理本字不是第二路独立证据；
    放行通道（match_ref／match_replace／rare_ref／ref_lib／witness3／U1 比较…）一律读这个视图。
    **只能减少放行依据，不会消掉冲突**：ref_only 的字不是整理本字时（库首位甲＝ref_only、整理本乙）原样不动，
    甲仍是首位，冲突照旧送审；摘掉的字记在 `cand_ref_only` 里保留（别处要给人看候选，读原产物）。
    没有 `cand_ref_only` 键或键里没有整理本字的格原样返回，整页都没有时返回同一对象。"""
    if match is None:
        return match

    def fix(r):
        ro = set(getattr(r, "cand_ref_only", None) or ())
        ref = refs.get(r.id)
        if not ro or not ref or ref not in ro:
            return r
        cands = [(c, v) for c, v in (r.candidates or []) if c != ref]
        upd: dict = {"candidates": cands, "cov": float(cands[0][1]) if cands else 0.0}
        if r.char == ref:
            upd.update(verdict="unsure", char=None, matched_id=None, via=None, n_verified=0)
        return r.model_copy(update=upd)

    def cols(cs):
        out, changed = [], False
        for cc in cs or []:
            if getattr(cc, "ok", True):
                chars = [fix(r) for r in cc.chars]
                if any(a is not b for a, b in zip(chars, cc.chars)):
                    cc, changed = cc.model_copy(update={"chars": chars}), True
            out.append(cc)
        return out if changed else cs

    new_cols, new_alt = cols(match.columns), cols(getattr(match, "alt_columns", None))
    if new_cols is match.columns and new_alt is getattr(match, "alt_columns", None):
        return match
    return match.model_copy(update={"columns": new_cols, "alt_columns": new_alt} if new_alt is not None else {"columns": new_cols})


def open_set_ref_chars(ctx, page: int) -> dict[str, str]:
    """本页 {格 id: 整理本单字}（排除空格位占位），给 open_set 格当邻格上下文用。读 align_ref，缺了给空表。"""
    from ..utils.gap import is_gap
    out: dict[str, str] = {}
    for i, v in ref_view(_opt(ctx, "align_ref", page)).items():
        c = v.get("ref")
        if isinstance(c, str) and len(c) == 1 and not is_gap(c):
            out[i] = c
    return out


def _same_char(a: str, b: str) -> bool:
    """放行字与 claim 比较前先按异体折叠：相同或有直接异体关系（现有异体表 `variants.are_variants`）都算相等。
    异体表读不到 → fail-closed 返回 True（当相同，进人审）。"""
    if a == b:
        return True
    try:
        from ..variants import are_variants
        return bool(are_variants(a, b))
    except Exception as e:  # noqa: BLE001 —— fail-closed：异体表读不到当相同（不放行、进人审），不是当不同字
        import logging
        logging.getLogger(__name__).warning("open_set：异体表读不到（%s: %s），参校字与 claim 一律当相同、不放行", type(e).__name__, e)
        return True


def open_set_pass(recs, claims: dict[str, str], same=_same_char) -> int:
    """收尾遍（降）：guard=open_set 的格，放行了但通道不是参校类、或放行字＝`open_set.claim`（先按异体折叠，有直接异体关系算相同；或空）→ 退回待审。
    人裁（channel=human）不动。给所有 open_set 格的 evidence 标 `guard=open_set`＋`open_set.claim`。→ 降审格数。"""
    n = 0
    for rec in recs:
        if rec.id not in claims:
            continue
        rec.evidence = {**(rec.evidence or {}), "guard": OPEN_SET_GUARD, "open_set": {"claim": claims[rec.id]}}
        if not rec.admit or rec.channel == "human":
            continue
        if rec.channel in OPEN_SET_REF_CHANNELS and rec.char and not same(rec.char, claims[rec.id]):
            continue
        rec.evidence = {**rec.evidence, "demoted_from": {"channel": rec.channel, "by": "open_set"}}
        rec.admit, rec.channel, rec.provenance = False, None, ""
        rec.doubts = [*(rec.doubts or []), f"护栏:{OPEN_SET_GUARD}"]
        n += 1
    return n


def _ref_placeholder_norm(ch: str | None) -> str | None:
    """参校本（整理本）缺字占位的**统一入口**（2026-12-12 彻底修 Kanripo □ 当真参校字）：

    - 缅甸字母占位（U+1000–109F，史記整理本直接留着）→ ▣（以图代字），不然 `ctx_guard_ref` 会把 ခ 当整理本字
      （A24 R01 深挖，史記 03:114:2:20 等；sheldon 11-07 同意）；
    - □（Kanripo 阙字）、〓、▣ 原样（都在 `utils.gap.GAP_CHARS`，`is_gap` 为真）；
    - ■ 等方块、私用区码（没码位的生僻字）→ 〓；
    - 其余原样。判据全在 `utils.gap.is_ref_missing`；对位产物 `text_refs`／`coord_refs` 都过这里，下游不必各自再认。"""
    if not ch or not isinstance(ch, str):
        return ch
    if len(ch) == 1 and 0x1000 <= ord(ch) <= 0x109F:
        return GAP_IMAGE
    if len(ch) == 1 and is_ref_missing(ch) and not is_gap(ch):
        return GAP_PUA
    return ch


def text_refs(ref: PageAlignRef | None) -> dict[str, tuple[str, str]]:
    """`align_ref` 的产物 → {字位: (整理本字, equal|replace)}。未锚定或没有产物 → 空表。"""
    if ref is None or not ref.anchored:
        return {}
    return {c.id: (_ref_placeholder_norm(c.align_char), c.align_op) for c in ref.chars}


def coord_refs(ref: PageAlignRef | None) -> dict[str, str | None]:
    """`align_ref.coord` → {字位 id: 整理本字（空串 = 坐标对位说是空格位）}。没有产物 → 空表。"""
    return {c.id: _ref_placeholder_norm(c.ref_char) for c in (ref.coord if ref else [])}


def ref_view(ref: PageAlignRef | None) -> dict[str, dict]:
    """两路对位合并成一张表：`{字位: {ref, via, op[, coord]}}`。

    `via`：`text`（8-gram 文本对位）、`pin`（同上，但整页是人钉的）、`coord`（只有坐标对位）；
    `op`：`equal`／`replace`（坐标对位没有，给 None）；有坐标对位的格另带 `coord`（整理本字，可为空串）。
    文本对位与坐标对位都有的格，`ref` 取文本对位的字。
    """
    out: dict[str, dict] = {}
    via = "pin" if (ref is not None and ref.anchor_via == "pin") else "text"
    for i, (ch, op) in text_refs(ref).items():
        out[i] = {"ref": ch, "via": via, "op": op}
    for i, ch in coord_refs(ref).items():
        out.setdefault(i, {"ref": ch, "via": "coord", "op": None})["coord"] = ch
    return out


def ref_of(ctx: RunContext, page: int) -> dict[str, dict]:
    """本页每个字位的整理本字（读 `align_ref` 产物）；见 `ref_view`。产物缺失 → 空表。"""
    return ref_view(_opt(ctx, "align_ref", page))
