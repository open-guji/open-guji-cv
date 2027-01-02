"""收尾（char_decide，现名 seed_admit）直接写每格的送审原因 `pending_reason`、`pending_reason_detail`、`form_src`。

CV4 P3a-2（2026-11-28，Sheldon 定：收尾总是最后，直接给放行／送审和原因）。判法**逐条搬自** guji-manager
`review/reasons.py`（`classify`，enum 真源 `review/pending_reasons.yaml`），产物读法也照 `book_cells`：同一批层
（align_ref／glyph_match／cell_shrink／row_segment／border_detect_gate／字形库）、同一个优先级顺序。

- **只写第四步名下的原因**（enum 副本 `ops/pending_reasons.json` 里 `owner == "CV4"` 的值，见 `FINAL_PENDING_REASONS`）。
  按优先级第一个命中的原因若归别人（切分 S、遮挡 D、库刻例 L02／L04、复审 X02–X03……），这格写 `None`：
  manager 自判类照旧覆盖，缺或 `unknown` 回退 `reasons_for_pending` 反推；过渡期两边都算，出差异表。
- 已放行的格、排除名单上的格一律 `None`。`form_src`（选形来源）每个非排除格都写。
- 不放行、不改字，只读本页的产物与 `PageAdmit`（`stamp_page`）；写进 `AdmitRec` 的三个字段（缺省 None，None 不落盘）。
- 判法有变，**先改 manager 的 reasons.py 与测试，再同步这里**，对照用 `scripts/diff_pending_reason.py`。

manager 看不到、这里看得到的差别（过渡期会进差异表）：列级「无参照」（`reference_profile` 的 `col_none`）这里认，manager 暂按整页。
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable

from ..core.table_cols import is_table_col
from ..utils.gap import PLACEHOLDERS, top_real_cand

#: 本模块拿 `PendingReason` 的取值与优先级：cv 存的 manager enum 副本（测试核对两边一致）。
SPEC_PATH = Path(__file__).resolve().parents[1] / "ops" / "pending_reasons.json"
OWNER = "CV4"

#: 极难形近：机器字、整理本字、库首选全落在这几个字里
HARD_CHARS = frozenset("日曰己已巳")
#: 整理本字在字形库的刻例 ≤ 这个数算「刻例太少」
LIB_SPARSE = 2
PAGE_MIN, COL_MIN = 10, 5
COL_AGREE_MAX = 0.5
FRAG_REL, FRAG_ASPECT = 0.6, 0.35
#: 并格判据（manager T27，QTW 12-10 随机看图：宽高比>1.6 的格抽样约 85% 是夹注双字并一格）：cell_shrink 格框 宽/高 超过它归 seg_defect。
#: 不同步这条时，并格被机器读成怪字、库判 diff，会被本模块写成 lib_missing／ref_gap（CV4 名下），盖掉 manager 的 seg_defect。
WIDE_ASPECT = 1.6
#: 同 manager（2026-12-11 并格判据收紧）：宽高比在 (WIDE_ASPECT, WIDE_ASPECT_MAX] 且框高 ≥ WIDE_MIN_H×本页同类格框高中位数；一／入／八 这类本来就扁的字不算并格。
WIDE_ASPECT_MAX = 3.0
WIDE_MIN_H = 0.7
#: 机器字＝参校字＝库首位且分 ≥ 它：并格嫌疑、seg_defect 疑问码遇到它不归切分（同 manager）
STRONG_AGREE_COV = 0.95
#: 高置信无对位豁免（U9）：库首位非占位候选分 ≥ 它且列内邻格亦高置信时，不误报 seg_page_unaligned／seg_col_unaligned。
HIGH_CONF_UNALIGNED_COV = STRONG_AGREE_COV
_ROW_RE = re.compile(r"^\d+")
_JIAZHU_ID_RE = re.compile(r"^(\d+)([abAB])$")
#: 符号格（manager SJ 12-08）：整理本这位空，机器字落在口囗□日四，或库前三含圈号○；框没切坏，不归 seg_defect
SYMBOL_CELL_CHARS = "口囗□日四"
SYMBOL_CIRCLE = "○"
_GARBLE = {"ctx_garble_shape", "shadow_veto", "ctx_garble_rare"}
_VARIANT = {"ref_lib_variant", "ref_lib_variant_unsure", "variant_indirect", "replace_form", "channel_off"}
PIN_REMAPPED_DOUBT = "manual_cells_remapped"
JIAZHU_UNEVEN = "jiazhu_uneven"
EVICT_REVIEW = "evict_review"
SELFCHECK_SRC = "seg_selfcheck"
GROUP_SETTLED = frozenset({"admit", "keep", "provisional"})
GROUP_SCENES = ("lift", "joint", "review")
HARD_GROUPS = frozenset({"jys", "ry"})
VARIANT_TIERS = frozenset({"T1", "T2"})
NOT_VARIANT_PAIRS = frozenset(frozenset(p) for p in ("兩雨", "味未", "玉王", "傅傳", "箸著", "住往", "奕弈", "寥𡚶", "虯蚪"))
LIB_UNREC_COV, LIB_UNREC_GAP = 0.96, 0.01
REF_LIB_COORD_OK_CODES = frozenset({"ctx_guard_ref", "context_variant_form", "group_flow_abstain", "group_flow_joint",
                                    "group_flow_ref_dissent", "group_flow_coord_dissent", "human_unbound",
                                    "lane_coord_fallback", "near_form", "context_page_end"})
NOREF_NOTES = ("未配置整理本", "未配置证人", "整理本读不到", "本页无参照（配置）")
_EXTRA_SAME_WRITING = (frozenset("宫宮"),)
LIB_MISSING_KINDS = ("ref_blank", "all_zero", "own_zero_borrow_has", "own_has")


# ── enum 副本 ─────────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def spec() -> dict:
    """`ops/pending_reasons.json`：`python -m guji_manager.review.pending_reason --json` 导出的精简副本
    （version、renamed、reasons{值: {code, owner, priority, route, reviewer, category}}）。"""
    return json.loads(SPEC_PATH.read_text(encoding="utf-8"))


def reason_names() -> tuple[str, ...]:
    return tuple(spec()["reasons"])


def final_reasons_set() -> frozenset[str]:
    """第四步名下的原因（owner == CV4）：收尾直接写的就是这些。"""
    return frozenset(k for k, v in spec()["reasons"].items() if v["owner"] == OWNER)


def _ordered() -> list[str]:
    rs = spec()["reasons"]
    return sorted((k for k in rs if k != "unknown"), key=lambda k: rs[k]["priority"])


# ── 格与上下文 ────────────────────────────────────────────────────────

def doubt_codes(doubts) -> list[str]:
    """`doubts` 里的码（小写标识符）；中文说明不取（同 manager `review/cards.doubt_codes`）。"""
    import re
    pat = re.compile(r"^[a-z][a-z0-9_]*$")
    return [d for d in (doubts or []) if isinstance(d, str) and pat.match(d)]


def _same_sem(a: str | None, b: str | None) -> bool:
    """两字相同或同语义（码位异体：宫/宮、彝/彞）；变体表读不到时退回字面相等。与 manager review/reasons.py 同口径。"""
    if not a or not b:
        return False
    if a == b:
        return True
    try:
        vm = _variant_map()
        return vm.semantic(a) == vm.semantic(b)
    except Exception:
        return False


@lru_cache(maxsize=1)
def _variant_map():
    from ..clustering.variants import VariantMap
    return VariantMap.load()


def ref_missing(ch: str | None) -> bool:
    """整理本这位是〓、▣、□（Kanripo 阙字占位，与 align_ref `_is_lacuna` 一致）、缅甸文占位或私用码。"""
    from ..utils.gap import is_ref_missing        # 唯一判据（utils/gap.py）
    return is_ref_missing(ch)


def _top_real_pair(cands) -> tuple[int, str, float | None] | None:
    """Return `(index, char, score)` for the first non-placeholder candidate in `cands`."""
    for idx, cd in enumerate(cands or ()):
        if not cd:
            continue
        ch = cd[0] if isinstance(cd, (list, tuple)) else cd
        if isinstance(ch, str) and ch and ch not in PLACEHOLDERS:
            score = cd[1] if isinstance(cd, (list, tuple)) and len(cd) > 1 else None
            return idx, ch, score
    return None


def _all_placeholder_cands(c: "Cell") -> bool:
    """True when `c.cands` is non-empty yet contains only placeholder chars (〓/□/○)."""
    return bool(c.cands) and top_real_cand(c.cands) is None


@dataclass
class Cell:
    id: str
    char: str | None = None
    ref: str | None = None
    ref_op: str | None = None
    cands: list = field(default_factory=list)
    doubts: list = field(default_factory=list)
    evidence: dict = field(default_factory=dict)
    seg_kind: str | None = None
    pua_code: str | None = None
    src: str | None = None
    page_kind: str | None = None
    col_agree: float | None = None
    bleed: bool = False
    ref_by_design: bool = False
    #: 参校本在这一位有字、只是没对进链（align_ref `gap_hint`：两侧实锚、载体格数＝参校字数，`cell_ref_kind=gap`），且本列没有夹注格／切分疑问信号。
    #: 这样的格不是「整页／整列没对上」（S01／S02），落 ref_gap；字只作点校候选，不是放行证据。
    gap_fill: bool = False
    frag: bool = False
    wide: bool = False
    #: 本格所在页的管线缺件（C01 detail）：ref_corpus（align_ref `ref_unreadable`）；空＝无。字组缺件（group_*）、alt_cols 由 manager 判（要书层配置／整书对位）。
    stage_gap: str = ""
    ref_left: str = ""          # 本页整理本前后文（没对上的位置是 □），只给 ref_gap 细分用
    ref_right: str = ""
    #: 夹注半格信息（U9）：`sub` 为 `a`／`b`，`is_jiazhu` 为夹注格，`col_jiazhu_ok` 由 page_cells 按整列
    #: （含已放行格）给出是否含有效成对 a/b 且无切分疑问（None＝由 build_context 按传入格推断）。
    sub: str | None = None
    is_jiazhu: bool = False
    col_jiazhu_ok: bool | None = None
    #: 列内相邻格（r±1）亦有高置信候选（page_cells 跨已放行格预计算；False 时 build_context 仍按未放行格推断）。
    adj_high_conf: bool = False
    #: v2：align_ref.ref_hint 与 glyph_ocr 首位字／概率、复审字段（与 manager Cell 对齐）
    ref_hint: str | None = None
    ocr_top: str | None = None
    ocr_prob: float | None = None
    recheck: bool = False
    recheck_origin: str = ""
    note: str = ""

    @property
    def dt_reason(self) -> str:
        dt = (self.evidence or {}).get("decision_trace")
        return str(dt.get("reason") or "") if isinstance(dt, dict) else ""

    @property
    def codes(self) -> set[str]:
        return set(doubt_codes(self.doubts))

    @property
    def lib_miss(self) -> bool:
        return "lib_miss" in self.codes or any(isinstance(d, str) and d.startswith("库里没有") for d in self.doubts)

    @property
    def top(self) -> str | None:
        return top_real_cand(self.cands)

    @property
    def group(self) -> dict | None:
        return (self.evidence or {}).get("group")

    @property
    def has_ref(self) -> bool:
        return bool(self.ref) and not ref_missing(self.ref)

    @property
    def strong_agree(self) -> bool:
        try:
            raw_top = self.cands[0][0] if self.cands else None
            if raw_top in PLACEHOLDERS:
                return False
            return (self.has_ref and bool(self.char) and _same_sem(self.char, self.ref) and _same_sem(raw_top, self.ref)
                    and float(self.cands[0][1]) >= STRONG_AGREE_COV)
        except (TypeError, ValueError, IndexError):
            return False

    @property
    def top_clear(self) -> bool:
        """机器字＝库首位且分 ≥ STRONG_AGREE_COV（不看整理本）：并格嫌疑（宽高比）遇到它不成立
        （全唐文 12-15 回测 65 册：宽高比命中 13,859 格，13,810 格库首位≥0.95，都是旦/且/之/王/人/入 这类扁字）。与 manager review/reasons.py 同改。"""
        try:
            raw_top = self.cands[0][0] if self.cands else None
            if raw_top in PLACEHOLDERS:
                return False
            return bool(self.char) and self.char == raw_top and float(self.cands[0][1]) >= STRONG_AGREE_COV
        except (TypeError, ValueError, IndexError):
            return False


@dataclass
class Context:
    page_noref: Counter = field(default_factory=Counter)
    page_weak: Counter = field(default_factory=Counter)
    col_noref: Counter = field(default_factory=Counter)
    col_diff: dict = field(default_factory=dict)
    col_high_conf: dict = field(default_factory=dict)
    col_paired_jiazhu: set = field(default_factory=set)
    col_seg_bad: set = field(default_factory=set)
    are_variants: Callable[[str, str], bool] | None = None
    edge_tier: Callable[[str, str], str | None] | None = None   # 异体边分型 T1／T2／T3；给了就只认 T1、T2（V01 收窄）
    same_writing: Callable[[str, str], bool] | None = None
    lib_split: Callable[[str], tuple[int, int]] | None = None
    lib_own: Callable[[str], int] | None = None
    near_pairs: frozenset = frozenset()
    glyph_pending: frozenset[str] = frozenset()


def _page(cid: str) -> str:
    return ":".join(cid.split(":")[:-2])


def _row(cid: str) -> int:
    m = _ROW_RE.match(cid.split(":")[-1])
    return int(m.group()) if m else -1


def ref_ocr_kind(c: Cell, ctx) -> str:
    """P01 细分（逐句同 manager `ref_ocr_kind`，GUJI-788 #41）：no_top／shift／codepoint／near／other。"""
    real_char = c.char if (c.char and c.char not in PLACEHOLDERS) else None
    if top_real_cand(c.cands) is None and not real_char:
        return "no_top"
    if ctx is not None:
        rows = ctx.col_diff.get(_col(c.id)) or set()
        r = _row(c.id)
        if r >= 0 and (r - 1 in rows or r + 1 in rows):
            return "shift"
        if c.has_ref and c.char and ctx.are_variants and ctx.are_variants(c.ref, c.char):
            return "codepoint"
        if c.has_ref and c.char and tuple(sorted((c.ref, c.char))) in (ctx.near_pairs or ()):
            return "near"
    return "other"


def _col(cid: str) -> str:
    return ":".join(cid.split(":")[:-1])


def _jiazhu_slot_sub_raw(cid: str, sub: str | None) -> tuple[int, str] | None:
    """从 cell_id 与 sub 字段提取夹注 `(slot, 'a'|'b')`；非 a/b 半格返回 None。"""
    s = (sub or "").lower()
    last = cid.rsplit(":", 1)[-1]
    if s in ("a", "b"):
        m = _ROW_RE.match(last)
        return (int(m.group()) if m else -1, s)
    m = _JIAZHU_ID_RE.match(last)
    if m:
        return (int(m.group(1)), m.group(2).lower())
    return None


def _jiazhu_slot_sub(c: Cell) -> tuple[int, str] | None:
    return _jiazhu_slot_sub_raw(c.id, c.sub)


def _is_jiazhu_cell(c: Cell) -> bool:
    return c.is_jiazhu or _jiazhu_slot_sub(c) is not None


def _is_paired_jiazhu_sub(c: Cell, x: Context) -> bool:
    """有效成对夹注（a/b 双行小注且本列无切分疑问信号）：参校本缺小注时不误报 S01／S02。"""
    if not _is_jiazhu_cell(c):
        return False
    col = _col(c.id)
    if col in x.col_seg_bad:
        return False
    if c.col_jiazhu_ok is not None:
        return c.col_jiazhu_ok
    return col in x.col_paired_jiazhu


def _high_conf_cand_raw(char: str | None, cands) -> bool:
    """True when `cands[0]` is a non-placeholder char with score >= HIGH_CONF_UNALIGNED_COV
    and does not conflict with a real (non-placeholder) `char`."""
    if not cands:
        return False
    try:
        raw = cands[0]
        raw_top = raw[0] if isinstance(raw, (list, tuple)) else None
        raw_score = raw[1] if isinstance(raw, (list, tuple)) and len(raw) > 1 else None
        if not isinstance(raw_top, str) or not raw_top or raw_top in PLACEHOLDERS or raw_score is None:
            return False
        if float(raw_score) < HIGH_CONF_UNALIGNED_COV:
            return False
    except (TypeError, ValueError, IndexError):
        return False
    if char and char not in PLACEHOLDERS:
        return _same_sem(char, raw_top)
    return True


def _high_conf_cand(c: Cell) -> bool:
    return _high_conf_cand_raw(c.char, c.cands)


def _is_coherent_high_conf(c: Cell, x: Context) -> bool:
    """U9：高置信非占位候选（≥0.95）且列内邻格（r±1）亦高置信时，不按整页／整列未对位误报或抹空。"""
    if not _high_conf_cand(c):
        return False
    if c.adj_high_conf:
        return True
    r = _row(c.id)
    hc_rows = x.col_high_conf.get(_col(c.id))
    return r >= 0 and bool(hc_rows) and ((r - 1 in hc_rows) or (r + 1 in hc_rows))


def build_context(cells: list[Cell], **kw) -> Context:
    ctx = Context(**kw)
    col_slot_subs: dict[str, dict[int, set[str]]] = {}
    for c in cells:
        col = _col(c.id)
        if (bool(c.codes & _GAP_SEG_CODES) or c.seg_kind in _GAP_SEG_KINDS
                or (c.evidence or {}).get("seg_kind") in _GAP_SEG_KINDS):
            ctx.col_seg_bad.add(col)
        ss = _jiazhu_slot_sub(c)
        if ss is not None:
            col_slot_subs.setdefault(col, {}).setdefault(ss[0], set()).add(ss[1])
        if _high_conf_cand(c):
            r = _row(c.id)
            if r >= 0:
                ctx.col_high_conf.setdefault(col, set()).add(r)
    ctx.col_paired_jiazhu = {
        col for col, slots in col_slot_subs.items()
        if col not in ctx.col_seg_bad and any(subs >= {"a", "b"} for subs in slots.values())
    }
    for c in cells:
        if c.has_ref and c.char != c.ref:
            ctx.col_diff.setdefault(_col(c.id), set()).add(_row(c.id))
        if _is_paired_jiazhu_sub(c, ctx):
            continue
        if not c.has_ref and not c.ref_by_design and not c.gap_fill and not (c.recheck and not c.char and not c.cands and not c.doubts) and not _ref_hint_ocr_agree(c) and not _no_ref_high_ocr(c):
            if c.ref is None or not ref_missing(c.ref):
                ctx.page_noref[_page(c.id)] += 1
                ctx.col_noref[_col(c.id)] += 1
        elif c.char != c.ref and not c.group and "occluded" not in c.codes \
                and (c.col_agree is None or c.col_agree < COL_AGREE_MAX):
            ctx.page_weak[_page(c.id)] += 1
    return ctx


# ── 判法（搬自 manager review/reasons.py）──────────────────────────────

def _denied(c: Cell) -> bool:
    if not c.ref:
        return False
    return any(x and x != c.ref and frozenset((c.ref, x)) in NOT_VARIANT_PAIRS for x in (c.top, c.char))


def _variant_with_ref(c: Cell, ctx: Context) -> bool:
    if _denied(c):
        return False
    if c.codes & _VARIANT:
        return True
    if not (ctx.are_variants and c.has_ref and c.top and c.top != c.ref):
        return False
    for x in {c.top, c.char}:
        if not x or x == c.ref or not ctx.are_variants(c.ref, x):
            continue
        if ctx.edge_tier is None or ctx.edge_tier(c.ref, x) in VARIANT_TIERS:
            return True
    return False


def lib_own_n(c: Cell, ctx: Context) -> int | None:
    if not c.has_ref:
        return None
    return ctx.lib_own(c.ref) if ctx.lib_own is not None else None


def _sparse(c: Cell, ctx: Context) -> bool:
    n = lib_own_n(c, ctx)
    return n is not None and n <= LIB_SPARSE


def _fold_fn(x: Context | None):
    return (x.same_writing or x.are_variants) if x else None


def _distinct(sol: set, x: Context | None) -> list[str]:
    fold = _fold_fn(x)
    out: list[str] = []
    for ch in sorted(sol):
        if not any(ch == o or (fold and fold(o, ch)) for o in out):
            out.append(ch)
    return out


def _group_kind(c: Cell, x: Context | None = None) -> str | None:
    g = c.group
    if not g or "form_open" in c.codes:
        return None
    why, dec = g.get("why"), g.get("decision")
    if dec in GROUP_SETTLED:
        return None
    chars = _distinct({s.get("char") for s in g.get("solvers") or [] if s.get("char")}, x)
    if why in ("ref_dissent", "coord_dissent"):
        return None if ref_missing(c.ref) else "group_ref_dissent"
    if why in ("ref_missing", "solo_weak"):
        return None
    if not chars:
        return "group_abstain"
    if len(chars) >= 2:
        return "group_conflict"
    if dec == "demote":
        return "group_ref_dissent" if "group_flow_ref_dissent" in c.codes else "group_demoted"
    if why in ("weak", "joint"):
        return "group_unconfirmed"
    return "group_abstain"


def is_symbol_cell(c: Cell) -> bool:
    if c.ref:
        return False
    return bool(c.char) and c.char in SYMBOL_CELL_CHARS or SYMBOL_CIRCLE in [cd[0] for cd in c.cands[:3] if cd] or c.dt_reason == "hold:symbol_review"


OCR_HIGH_MIN = 0.95
OCR_HINT_MIN = 0.80
BLANK_OPEN_NOTE_MARK = "书文现为 □、这格没有开着的卡"


def _ocr_tier(prob: float | None) -> str:
    if prob is None:
        return ""
    if prob >= OCR_HIGH_MIN:
        return "ocr_high"
    return "ocr_mid" if prob >= OCR_HINT_MIN else "ocr_low"


def _plane_kind(ch: str | None) -> str:
    if not ch:
        return ""
    return "ext_b" if ord(ch[0]) >= 0x20000 else "bmp"


def _ref_hint_ocr_agree(c: Cell) -> bool:
    return (
        not c.has_ref
        and bool(c.ref_hint)
        and not ref_missing(c.ref_hint)
        and bool(c.ocr_top)
        and c.ocr_prob is not None
        and c.ocr_prob >= OCR_HINT_MIN
        and c.ocr_top == c.ref_hint
    )


def _ref_hint_ocr_diff(c: Cell) -> bool:
    return (
        not c.has_ref
        and bool(c.ref_hint)
        and not ref_missing(c.ref_hint)
        and not _ref_hint_ocr_agree(c)
    )


def _no_ref_high_ocr(c: Cell) -> bool:
    return (
        not c.has_ref
        and not (c.ref_hint and not ref_missing(c.ref_hint))
        and not c.ref_by_design
        and bool(c.ocr_top)
        and c.ocr_prob is not None
        and c.ocr_prob >= OCR_HIGH_MIN
    )


def _is_recheck_blank_open(c: Cell) -> bool:
    return (
        c.recheck_origin == "first_blank"
        or c.src == "script:blank-open"
        or BLANK_OPEN_NOTE_MARK in c.note
    )


def _occluded(c: Cell) -> bool:
    return "occluded" in c.codes or bool(c.evidence.get("occluded"))


def _occluded_hard_ref(c: Cell) -> bool:
    return _occluded(c) and c.has_ref and c.ref in HARD_CHARS and (not c.char or c.char in HARD_CHARS)


def _hard_pair(c: Cell, x: Context) -> bool:
    if _occluded_hard_ref(c):
        return True
    s = {v for v in (c.ref, c.char, c.top) if v}
    if not s or not s <= HARD_CHARS:
        return False
    if len(s) >= 2:
        return True
    gid = (c.group or {}).get("id")
    top2 = [cd[0] for cd in c.cands[:2] if cd]
    return gid in HARD_GROUPS or (len(top2) == 2 and set(top2) <= HARD_CHARS)


def _near_form(c: Cell, x: Context) -> bool:
    if {"iron_near_pair", "near_agree_conflict", "pair_clf_opposite", "ctx_oppose", "pair_clf_oppose", "no_exemplar"} & set(getattr(c, "codes", None) or ()):
        return True          # 铁证近形对近平手闸、3b 近字组结论冲突闸（CV4 12-22）、3b 反向闸（B14）：不新增原因码，落近形护栏
    if c.dt_reason == "hold:near_form_risk":
        return True
    g = c.evidence.get("guard")
    if g in ("conflict", "never_match", "open_set"):
        return True
    if g and g != "timeout":        # 未知 guard（如 open_set）：兜底落形近护栏，不留空原因
        return True
    if not c.has_ref:
        return False
    others = {c.char, *(cd[0] for cd in c.cands[:3] if cd)}
    return any(o and o != c.ref and tuple(sorted((c.ref, o))) in x.near_pairs for o in others)


RULES: dict[str, Callable[[Cell, Context], bool]] = {
    "stage_missing": lambda c, x: bool(c.stage_gap),
    "ruling_conflict": lambda c, x: bool(c.codes & {"src_code_conflict", "seed_wenyi_conflict"}),
    "vision_flagged": lambda c, x: "vision_flag" in c.codes,
    # 复审类（machine_changed）只在待审单上有字段（recheck／note），收尾产物里没有：永不中
    "machine_changed": lambda c, x: False,
    "manual_cells_remapped": lambda c, x: PIN_REMAPPED_DOUBT in c.codes,
    "seg_defect": lambda c, x: c.src == SELFCHECK_SRC or (bool(c.codes & {"seg_defect"}) and not c.strong_agree)
        or JIAZHU_UNEVEN in c.codes or (c.wide and not c.strong_agree and not c.top_clear)
        or (c.frag and not c.ref and not is_symbol_cell(c)),
    # X06 evict_recheck（12-11 从 seg_defect 拆出，owner CV3，cv 不写，留 None 由 manager 补；这里要判出来才不会被后面的原因抢走）
    "evict_recheck": lambda c, x: EVICT_REVIEW in c.codes,
    # X08 excl_page_changed（owner CV0，manager 补；同上，判出来才不会被后面的原因抢走）：排除名单里人裁过的格、页原图换过
    "excl_page_changed": lambda c, x: "excl_page_changed" in c.codes,
    "symbol_cell": lambda c, x: is_symbol_cell(c),
    "occluded_with_ref": lambda c, x: _occluded(c) and c.has_ref and not _occluded_hard_ref(c),
    "occluded_no_ref": lambda c, x: _occluded(c) and not _occluded_hard_ref(c),
    "hold_seal_guard": lambda c, x: c.dt_reason == "hold:seal_channel_guard",
    "seg_page_unaligned": lambda c, x: c.page_kind is None and not c.ref_by_design and not c.gap_fill
        and not (c.recheck and not c.char and not c.cands and not c.doubts)
        and not _ref_hint_ocr_agree(c) and not _no_ref_high_ocr(c)
        and not _is_paired_jiazhu_sub(c, x) and not _is_coherent_high_conf(c, x) and (
        (not c.has_ref and not ref_missing(c.ref) and x.page_noref[_page(c.id)] >= PAGE_MIN)
        or (c.has_ref and c.char != c.ref and not c.group and (c.col_agree is None or c.col_agree < COL_AGREE_MAX)
            and x.page_weak[_page(c.id)] >= PAGE_MIN)),
    "seg_col_unaligned": lambda c, x: not c.ref and not c.ref_by_design and not c.gap_fill
        and not (c.recheck and not c.char and not c.cands and not c.doubts)
        and not _ref_hint_ocr_agree(c) and not _no_ref_high_ocr(c)
        and not _is_paired_jiazhu_sub(c, x) and not _is_coherent_high_conf(c, x)
        and x.col_noref[_col(c.id)] >= COL_MIN,
    "hard_pair": _hard_pair,
    "group_abstain": lambda c, x: _group_kind(c, x) == "group_abstain",
    "group_conflict": lambda c, x: _group_kind(c, x) == "group_conflict",
    "group_demoted": lambda c, x: _group_kind(c, x) == "group_demoted",
    "group_ref_dissent": lambda c, x: _group_kind(c, x) == "group_ref_dissent",
    "group_unconfirmed": lambda c, x: _group_kind(c, x) == "group_unconfirmed",
    "group_weak": lambda c, x: False,
    "variant_form_open": lambda c, x: "form_open" in c.codes,
    "glyph_pending": lambda c, x: bool(c.pua_code) and c.pua_code in x.glyph_pending,
    "ref_lacuna": lambda c, x: ref_missing(c.ref),
    "lib_missing": lambda c, x: c.lib_miss,
    "garble_gate": lambda c, x: bool(c.codes & _GARBLE) and c.has_ref,
    "ref_hint_ocr_agree": lambda c, x: _ref_hint_ocr_agree(c),
    "ref_hint_ocr_diff": lambda c, x: _ref_hint_ocr_diff(c),
    "no_ref_high_ocr": lambda c, x: _no_ref_high_ocr(c),
    "hold_tall_box": lambda c, x: c.dt_reason == "hold:tall_box",
    "ref_gap": lambda c, x: not c.ref and not c.ref_by_design and not (c.recheck and not c.char and not c.cands and not c.doubts),
    "ref_simplified": lambda c, x: "ref_simplified" in c.codes,    # R05 12-17：seed_admit.ref_simplified_veto 写的疑问码（priority 58）
    "ref_none_solo": lambda c, x: c.ref_by_design and not c.has_ref and lib_unrecognized_kind(c, x) != "human_unbound",
    "variant_pair": _variant_with_ref,
    "near_form_guard": _near_form,
    "lib_sparse_agree": lambda c, x: False,
    "lib_sparse_dissent": lambda c, x: _sparse(c, x),
    "ref_ocr_diff": lambda c, x: (
        (c.ref_op == "replace" or "replace_align" in c.codes)
        and not (_all_placeholder_cands(c) and (not c.char or c.char in PLACEHOLDERS))
    ),
    "lib_unrecognized": lambda c, x: (
        (c.has_ref and c.char == c.ref)
        or (c.ref_by_design and not c.has_ref)
        or (c.has_ref and _all_placeholder_cands(c) and (not c.char or c.char in PLACEHOLDERS))
    ) and c.dt_reason != "hold:context_vs_ref",
    "ref_final_diff": lambda c, x: (c.has_ref and c.char != c.ref) or c.dt_reason == "hold:context_vs_ref",
    "hold_no_support": lambda c, x: c.dt_reason == "hold:no_support",
    "recheck_blank_open": lambda c, x: _is_recheck_blank_open(c),
    "recheck_audit": lambda c, x: c.recheck,
}


def lib_missing_kind(c: Cell, ctx: Context | None) -> str:
    if not c.has_ref:
        return "ref_blank" if not c.ref else ""
    if ctx is None or ctx.lib_split is None:
        return ""
    own, borrowed = ctx.lib_split(c.ref)
    return "own_has" if own else ("own_zero_borrow_has" if borrowed else "all_zero")


def lib_unrecognized_kind(c: Cell, ctx: Context | None = None) -> str:
    if c.lib_miss:
        return "lib_diff"
    if c.ref_by_design and not c.has_ref:
        h = (c.evidence or {}).get("human_unbound") or {}
        return "human_unbound" if "human_unbound" in c.codes and h.get("char") and h.get("char") != c.char else "no_ref"
    hit = _top_real_pair(c.cands)
    if hit is None or hit[1] != c.ref:
        return "lib_other"
    idx, _top_ch, top_score = hit
    h = (c.evidence or {}).get("human_unbound") or {}
    if "human_unbound" in c.codes and h.get("char") and h.get("char") != c.char:
        return "human_unbound"
    if c.codes - REF_LIB_COORD_OK_CODES:
        return "doubt_blocked"
    top = float(top_score) if top_score is not None else 0.0
    if top < LIB_UNREC_COV:
        return "low_cov"
    same = (ctx.are_variants if ctx is not None and ctx.are_variants else (lambda a, b: False))
    rivals = [cd for cd in c.cands[idx + 1:] if cd and cd[0] not in PLACEHOLDERS][:5]
    if any(x and x != c.ref and not same(c.ref, x) and top - float(v) < LIB_UNREC_GAP for x, v, *_ in rivals):
        return "near_rival"
    return "clear"


def kind_of(reason: str, c: Cell, ctx: Context | None = None) -> str:
    """细分型（写 `pending_reason_kind`，逐句同 manager `kind_of`）：P01／R02／R01 及 v2 R06/R07/R08/L01/L07/P02/X09/X10。"""
    if reason == "ref_ocr_diff":
        return ref_ocr_kind(c, ctx)
    if reason == "ref_gap":
        near = c.ref_left[-3:] + c.ref_right[:3]
        return "" if not near else ("ref_unaligned" if near.count("□") >= 3 else "ref_absent")
    if reason == "ref_lacuna":
        r = c.ref or ""
        if any(ch in "□■▢◻◼⬤▲" for ch in r):
            return "box"
        if any(ch in "〓▣" for ch in r):
            return "dropped"
        return "pua" if r else ""
    if reason == "ref_hint_ocr_agree":
        return "ocr_high" if (c.ocr_prob or 0) >= OCR_HIGH_MIN else "ocr_mid"
    if reason == "ref_hint_ocr_diff":
        if not c.ocr_top:
            return "no_ocr"
        if c.ocr_top == c.ref_hint:
            return "ocr_low"
        return "diff"
    if reason == "no_ref_high_ocr":
        return _plane_kind(c.ocr_top)
    if reason == "hold_tall_box":
        return _plane_kind(c.ocr_top or c.char)
    if reason == "lib_missing":
        return _ocr_tier(c.ocr_prob)
    if reason == "ref_final_diff" and c.dt_reason == "hold:context_vs_ref":
        return "ctx_vs_ref"
    if reason == "recheck_blank_open":
        return c.recheck_origin or (c.src if c.src else "first_blank")
    if reason == "recheck_audit":
        return c.recheck_origin or (str(c.src).split(":", 1)[0] if c.src else "recheck")
    return ""


def detail_of(reason: str, c: Cell, ctx: Context | None = None) -> str:
    """给人看的一点细节（字对、组 id），不是判定依据；格式同 manager `detail_of`（只含第四步名下的原因）。
    读者要的依据（命中哪条通道／护栏、原标注、事件 id）在格的 `evidence`／`doubts` 里，这里只写这一格落在哪。"""
    if reason == "stage_missing":
        return c.stage_gap or f"glyph_db:{c.ref or ''}"
    if reason == "lib_missing":
        k = lib_missing_kind(c, ctx)
        return f"{k}:{c.ref or ''}" if k else (c.ref or "")
    if reason == "ref_hint_ocr_agree":
        return f"{c.ref_hint or ''}:{c.ocr_prob:.2f}" if c.ocr_prob is not None else (c.ref_hint or "")
    if reason == "ref_hint_ocr_diff":
        return f"{c.ref_hint or ''}>{c.ocr_top or c.char or ''}"
    if reason == "no_ref_high_ocr":
        return f"{c.ocr_top or ''}:{c.ocr_prob:.2f}" if c.ocr_prob is not None else (c.ocr_top or "")
    if reason == "hold_tall_box":
        return c.ocr_top or c.char or ""
    if reason.startswith("group_") and c.group:
        mode = c.group.get("mode")
        return f"{c.group.get('id') or ''}:{mode}" if mode in GROUP_SCENES else str(c.group.get("id") or "")
    if reason in ("hard_pair", "near_form_guard", "variant_pair"):
        return "/".join(sorted({v for v in (c.ref, c.char, c.top) if v}))
    if reason in ("ref_ocr_diff", "ref_final_diff"):
        return f"{c.ref or ''}>{c.char or ''}"
    if reason == "glyph_pending":
        return c.pua_code or ""
    if reason == "lib_unrecognized":
        return f"{lib_unrecognized_kind(c, ctx)}:{c.ref or ''}"
    if reason == "ref_none_solo":
        return c.char or ""
    if reason == "ref_simplified":
        ev = (c.evidence or {}).get("ref_simplified") or {}
        return f"{ev.get('char') or c.ref or c.char or ''}/{ev.get('lib_top') or c.top or ''}"
    if reason == "ref_lacuna" and c.ref and any(0xE000 <= ord(x) <= 0xF8FF or ord(x) >= 0xF0000 for x in c.ref):
        return "/".join(f"U+{ord(x):04X}" for x in c.ref)
    if reason == "ruling_conflict" and "human_unbound" in c.codes:
        h = (c.evidence or {}).get("human_unbound") or {}
        return f"human_unbound:{h.get('char') or ''}>{c.char or ''}"
    if reason in ("recheck_blank_open", "recheck_audit"):
        return str(c.src or "")
    return ""


def _equiv_in_lib(c: Cell, ctx) -> str | None:
    """逐句同 manager `_equiv_in_lib`（GM2 12-11）：参校字本书 0 例时找同字异码位（T1／T2 异体）本书刻例 ≥3 的字；有就不归 L01。"""
    if not c.has_ref or ctx.are_variants is None or ctx.lib_own is None:
        return None
    try:
        from ..variants import variants_of
        known = [v for v, _src in variants_of(c.ref)]
    except Exception:  # noqa: BLE001
        known = []
    for x in dict.fromkeys([c.char, *(cd[0] for cd in c.cands[:6] if cd), *known]):
        if (x and x != c.ref and ctx.are_variants(c.ref, x) and (ctx.lib_own(x) or 0) > LIB_SPARSE
                and (ctx.edge_tier is None or ctx.edge_tier(c.ref, x) in ("T1", "T2"))):
            return x
    return None


def classify(c: Cell, ctx: Context) -> str:
    """一格 → 原因名（按 priority 第一个命中的）；都不中 `unknown`。逐句同 manager `classify`。"""
    for r in _ordered():
        rule = RULES.get(r)
        if not (rule and rule(c, ctx)):
            continue
        if r == "lib_sparse_dissent" and lib_own_n(c, ctx) == 0:
            if _equiv_in_lib(c, ctx):
                continue
            return "lib_missing"
        if r == "lib_missing":
            if not c.has_ref:
                continue
            n = lib_own_n(c, ctx)
            if n == 0 and _equiv_in_lib(c, ctx):
                continue
            if n is None:
                # 字形库刻例数读不到（库缺／空／读错）：不知道「库里有没有这个字」，不能说库缺字。
                # 2026-12-10 全量 100 格 lib_missing 里 99 格整理本字在本书库 ≥3 例（QTW 随机看图）；
                # lib_miss 码＝5a 判 diff（图不像任何刻例），不是库缺字 → 落库认不出（细分 lib_diff）
                # 12-11 起落 C01 stage_missing（管线缺件，detail glyph_db），同 manager
                return "stage_missing"
            elif n >= 1:
                if n <= LIB_SPARSE:
                    return "lib_sparse_dissent"
                if c.codes & _GARBLE:
                    return "garble_gate"
                if (
                    c.char != c.ref
                    and (c.ref_op == "replace" or "replace_align" in c.codes)
                    and not (_all_placeholder_cands(c) and (not c.char or c.char in PLACEHOLDERS))
                ):
                    return "ref_ocr_diff"          # 读坏格：机器读成别的字，归 P01 不归库（12-11，同 manager）
                r = "lib_unrecognized"
        if r == "lib_unrecognized" and lib_unrecognized_kind(c, ctx) == "human_unbound":
            return "ruling_conflict"
        if r == "lib_unrecognized" and c.bleed and lib_unrecognized_kind(c, ctx) == "lib_diff":
            return "seg_defect"
        return r
    dt = (c.evidence or {}).get("decision_trace")
    if (
        isinstance(dt, dict)
        and dt.get("mode") == "engine"
        and dt.get("compat") is True
        and dt.get("shadow") is False
        and str(dt.get("reason") or "").startswith("hold:")
    ):
        return "variant_pair" if c.has_ref and "variant" in str(dt.get("reason")) else "near_form_guard"
    return "unknown"


# ── 读本页的层 ────────────────────────────────────────────────────────

def _dump(ctx, kind: str, page: int) -> dict | None:
    from .decide import _opt
    pr = _opt(ctx, kind, page)
    if pr is None:
        return None
    return pr.model_dump(mode="json") if hasattr(pr, "model_dump") else pr


def _align_for_seed(alt_cols, align: dict | None) -> dict | None:
    """史記 `alt_cut`：改用备选切法的列，格号与现役对位不对应，这些列改读 align_ref `alt_draft`（同 manager `align_for_seed`）。"""
    if not align:
        return align
    from ..products.alt_id import alt_cols_map
    amap = alt_cols_map(alt_cols or align.get("alt_cols"))     # 旧形状 [列]＝都用 a1；新形状 {列: alt_id}
    cols = set(amap)

    def _draft_of(aid):
        return (align.get("alt_draft") if aid == "a1" else ((align.get("alt_more") or {}).get(aid) or {}).get("draft")) or {}
    drafts = {aid: _draft_of(aid) for aid in set(amap.values())}
    if not cols or not any(drafts.values()):
        return align
    col_of = lambda cid: int(cid.split(":")[2])  # noqa: E731
    out = dict(align)
    out["chars"] = [c for c in align.get("chars", []) if col_of(c["id"]) not in cols]
    out["coord"] = [c for c in align.get("coord") or [] if col_of(c["id"]) not in cols] + \
                   [c for aid, d in sorted(drafts.items()) for c in d.get("coord") or []
                    if col_of(c["id"]) in cols and amap[col_of(c["id"])] == aid]
    if align.get("cell_ref_kind"):       # 格级参校成因按主切法的格号写，备选列的格不适用（`gap_fill` 不认备选列）
        out["cell_ref_kind"] = {k: v for k, v in align["cell_ref_kind"].items() if col_of(k) not in cols}
    return out


def _gm_for_seed(alt_cols, gm: dict | None) -> dict | None:
    """改用备选切法的列，格号对的是 glyph_match `alt_columns` 里选定那一份；这些列换成那份再读，别拿主切法同号格的比对结果当证据。

    没有 `alt_columns`（旧产物）或没换列就原样返回；换了列而那份缺这一列的，这列去掉（宁缺不拿错的）。"""
    from ..products.alt_id import DEFAULT_ALT_ID, alt_cols_map
    amap = alt_cols_map(alt_cols)
    if not gm or not amap or not gm.get("alt_columns"):
        return gm
    alt = {(int(c["col"]), c.get("alt_id") or DEFAULT_ALT_ID): c for c in gm["alt_columns"]}
    cols = [c if int(c["col"]) not in amap else alt.get((int(c["col"]), amap[int(c["col"])])) for c in gm.get("columns") or []]
    return {**gm, "columns": [c for c in cols if c is not None]}


def _page_kind(ctx, page: int) -> str | None:
    bg = _dump(ctx, "border_detect_gate_manifest", page) or {}
    if bg.get("page_type") and bg["page_type"] != "body":
        return str(bg["page_type"])
    rs = _dump(ctx, "cells", page) or {}
    if any("roster" in (c.get("flags") or []) for c in rs.get("columns") or []):
        return "roster"
    return None


def _ref_by_design(align: dict | None) -> bool:
    ar = align or {}
    if ar.get("ref_kind") == "none":
        return True
    return any(n in str(ar.get("note") or "") for n in NOREF_NOTES)


def _shrink_sets(shr: dict | None) -> tuple[set[str], set[str], set[str]]:
    """(碎片格 id, boundary_ink 旗的格 id, 并格嫌疑格 id)。"""
    shr = shr or {}
    bleed = {ch["id"] for key in ("columns", "alt_columns") for col in shr.get(key) or []
             for ch in col.get("chars") or [] if "boundary_ink" in (ch.get("flags") or [])}
    boxes: dict[str, tuple[float, float, bool]] = {}
    for key in ("columns", "alt_columns"):
        for col in shr.get(key) or []:
            for ch in col.get("chars") or []:
                w, h = ch.get("width"), ch.get("height")
                if w and h and ch.get("id") not in boxes:
                    boxes[ch["id"]] = (float(w), float(h), ch.get("step3_kind") == "jiazhu")
    med: dict[bool, float] = {}
    for jz in (False, True):
        v = sorted((w * h) ** .5 for w, h, j in boxes.values() if j == jz)
        if len(v) >= 5:
            med[jz] = v[len(v) // 2]
    hmed: dict[bool, float] = {}
    for jz in (False, True):
        hv = sorted(h for w, h, j in boxes.values() if j == jz)
        if len(hv) >= 5:
            hmed[jz] = hv[len(hv) // 2]
    wide = {cid for cid, (w, h, jz) in boxes.items()
            if h and WIDE_ASPECT < w / h <= WIDE_ASPECT_MAX and (jz not in hmed or h >= WIDE_MIN_H * hmed[jz])}
    frag = set()
    for cid, (w, h, jz) in boxes.items():
        if jz in med and ((w * h) ** .5 < FRAG_REL * med[jz] or min(w, h) / max(w, h) < FRAG_ASPECT):
            frag.add(cid)
    return frag, bleed, wide


#: 本列有这些切分疑问信号就不认 `gap_fill`（整列仍按 S01／S02 报）：切歪、夹注不匀、切分类细分。
_GAP_SEG_CODES = frozenset({"seg_defect", "jiazhu_uneven"})
_GAP_SEG_KINDS = ("jiazhu_uneven", "merged", "clipped", "bleed", "frame_residue")


def _is_sub(ch: dict) -> bool:
    return bool(ch.get("sub")) or ch["id"].rsplit(":", 1)[-1][-1:].isalpha()


def _gap_ok_ids(col: dict, gap_ids, frags, bleeds, wides) -> set[str]:
    """`gap_fill` 认的格（本列里 `cell_ref_kind=gap` 的格中）：①本列没有切分疑问信号（含已放行的格：seg_defect／jiazhu_uneven 码、seg_kind 细分）；
    ②本格不是夹注半格、列内前后各一格也不是夹注（夹注段不认）；③本格和前后各一格没有半截格／宽扁格／溢墨旗。同 manager `_gap_ok_ids`。"""
    chars = col.get("chars", [])
    for ch in chars:
        if _GAP_SEG_CODES & set(doubt_codes(ch.get("doubts") or [])) or ((ch.get("evidence") or {}).get("seg_kind")) in _GAP_SEG_KINDS:
            return set()
    order = sorted(range(len(chars)), key=lambda i: (chars[i].get("slot") or 0, chars[i].get("sub") or ""))
    ok: set[str] = set()
    for k, i in enumerate(order):
        ch = chars[i]
        if ch["id"] not in gap_ids:
            continue
        near = [chars[j] for j in order[max(0, k - 1):k + 2]]
        if any(_is_sub(c) or c["id"] in frags or c["id"] in bleeds or c["id"] in wides for c in near):
            continue
        ok.add(ch["id"])
    return ok


def _jiazhu_ids(shr: dict | None) -> set[str]:
    """`char_index` 里 `step3_kind == 'jiazhu'` 的格 id。"""
    shr = shr or {}
    return {ch["id"] for key in ("columns", "alt_columns") for col in shr.get(key) or []
            for ch in col.get("chars") or [] if ch.get("step3_kind") == "jiazhu" and ch.get("id")}


def _col_jiazhu_ok(col: dict, active: list[dict]) -> bool:
    """整列（含已放行格）无切分疑问信号，且至少存在一个同槽成对的 `a`/`b` 夹注位。"""
    for ch in col.get("chars", []):
        if (_GAP_SEG_CODES & set(doubt_codes(ch.get("doubts") or []))
                or ((ch.get("evidence") or {}).get("seg_kind")) in _GAP_SEG_KINDS):
            return False
    slot_subs: dict[int, set[str]] = {}
    for ch in active:
        ss = _jiazhu_slot_sub_raw(ch["id"], ch.get("sub"))
        if ss is not None:
            slot_subs.setdefault(ss[0], set()).add(ss[1])
    return any(subs >= {"a", "b"} for subs in slot_subs.values())


def page_cells(ctx, page: int, page_admit) -> dict[str, Cell]:
    """本页没放行的格（排除名单除外）→ `Cell`。读法同 manager `book_cells`，只是 `seed` 取刚算出的 `page_admit`。"""
    seed = page_admit.model_dump(mode="json") if hasattr(page_admit, "model_dump") else page_admit
    align = _align_for_seed(seed.get("alt_cols"), _dump(ctx, "align_ref", page)) or {}
    gm = _gm_for_seed(seed.get("alt_cols"), _dump(ctx, "glyph_match", page)) or {}
    go = _dump(ctx, "glyph_ocr", page) or {}
    ocr_map: dict[str, tuple[str, float]] = {}
    for col in go.get("columns") or []:
        for ch in col.get("chars") or []:
            cs = ch.get("cands") or []
            if cs and cs[0] and len(cs[0]) >= 2:
                ocr_map[ch["id"]] = (str(cs[0][0]), float(cs[0][1]))
    hints = align.get("ref_hint") or {}
    ref = {c["id"]: (c.get("align_char"), c.get("align_op")) for c in align.get("chars", [])}
    for c in align.get("coord") or []:
        if c.get("ref_char") and c["id"] not in ref:
            ref[c["id"]] = (c["ref_char"], "coord")
    cands = {c["id"]: c.get("candidates") or [] for col in gm.get("columns", []) for c in col.get("chars", [])}
    kind = _page_kind(ctx, page)
    by_design = _ref_by_design(align)
    shr = _dump(ctx, "char_index", page)
    frags, bleeds, wides = _shrink_sets(shr)
    jz_ids = _jiazhu_ids(shr)
    none_cols = {int(c) for c in align.get("none_cols") or []}
    rs = _dump(ctx, "cells", page) or {}
    remap_cols = {int(c["col"]) for c in rs.get("columns") or [] if PIN_REMAPPED_DOUBT in (c.get("flags") or [])}
    unreadable = bool((_dump(ctx, "align_ref", page) or {}).get("ref_unreadable")) and (_dump(ctx, "align_ref", page) or {}).get("ref_kind") != "none"
    seq = [(ch["id"], (ref.get(ch["id"], (None, None))[0] or "□")) for col in seed.get("columns", [])
           for ch in col.get("chars", []) if "excluded" not in (ch.get("doubts") or [])]
    at = {cid: i for i, (cid, _) in enumerate(seq)}
    gap_ids = {k for k, v in (align.get("cell_ref_kind") or {}).items() if v == "gap"}
    out: dict[str, Cell] = {}
    for col in seed.get("columns", []):
        gap_ok = _gap_ok_ids(col, gap_ids, frags, bleeds, wides) if gap_ids else set()
        active = [ch for ch in col.get("chars", []) if "excluded" not in (ch.get("doubts") or [])]
        col_jz_ok = _col_jiazhu_ok(col, active)
        col_hc_rows = {
            _row(ch["id"]) for ch in active
            if _high_conf_cand_raw(ch.get("char"), cands.get(ch["id"], [])) and _row(ch["id"]) >= 0
        }
        hit = [ch.get("char") == ref[ch["id"]][0] for ch in active
               if ref.get(ch["id"], (None,))[0]
               and not ref_missing(ref[ch["id"]][0])]
        agree = sum(hit) / len(hit) if hit else None
        remap = int(col.get("col", -1)) in remap_cols
        for ch in col.get("chars", []):
            if (ch.get("admit") and not remap) or "excluded" in (ch.get("doubts") or []):
                continue
            cid = ch["id"]
            r, op = ref.get(cid, (None, None))
            r_num = _row(cid)
            o_top, o_prob = ocr_map.get(cid, (None, None))
            out[cid] = Cell(id=cid, char=ch.get("char"), ref=r, ref_op=op, cands=cands.get(cid, []),
                            doubts=list(ch.get("doubts") or []) + ([PIN_REMAPPED_DOUBT] if remap else []),
                            evidence=dict(ch.get("evidence") or {}),
                            pua_code=(ch.get("evidence") or {}).get("pua_code") or ch.get("pua_code"),
                            col_agree=agree, page_kind=kind,
                            ref_by_design=by_design or int(col.get("col", -1)) in none_cols or is_table_col(int(col.get("col", -1))),
                            frag=cid in frags, bleed=cid in bleeds, wide=cid in wides,
                            gap_fill=cid in gap_ok and not r,
                            stage_gap="ref_corpus" if unreadable and not r else "",
                            sub=ch.get("sub"),
                            is_jiazhu=cid in jz_ids or _jiazhu_slot_sub_raw(cid, ch.get("sub")) is not None,
                            col_jiazhu_ok=col_jz_ok,
                            adj_high_conf=r_num >= 0 and ((r_num - 1 in col_hc_rows) or (r_num + 1 in col_hc_rows)),
                            ref_hint=hints.get(cid) or None, ocr_top=o_top, ocr_prob=o_prob)
            if cid in at:
                i = at[cid]
                out[cid].ref_left = "".join(c for _, c in seq[max(0, i - 20):i])
                out[cid].ref_right = "".join(c for _, c in seq[i + 1:i + 21])
    return out


# ── 书级查表（字形库刻例数、异体表、形近表、待收字）──────────────────────

def _db_ro(p: Path):
    if not p.exists() or p.stat().st_size == 0:
        return None
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


@lru_cache(maxsize=4)
def lib_own_counts(glyph_db: str) -> Callable[[str], int] | None:
    """字形库 → 每字**本书版本**刻例数（`glyphs.n_confirmed`，`edition_tag`＝`meta.book_edition`；老库求和）。同 manager `lib_own_counts`。"""
    con = _db_ro(Path(glyph_db))
    if con is None:
        return None
    n: Counter = Counter()
    try:
        row = None
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone():
            row = con.execute("SELECT value FROM meta WHERE key='book_edition'").fetchone()
        if row and row[0]:
            q = con.execute("select char, sum(n_confirmed) from glyphs where edition_tag=? group by char", (row[0],))
        else:
            q = con.execute("select char, sum(n_confirmed) from glyphs group by char")
        for ch, k in q:
            n[ch] += k or 0
    except sqlite3.Error:
        return None
    finally:
        con.close()
    return lambda ch: n.get(ch, 0)


@lru_cache(maxsize=4)
def lib_split_counts(glyph_db: str) -> Callable[[str], tuple[int, int]] | None:
    """字形库 → 字 → (本书刻例数, 借来刻例数)，按 exemplars 数。同 manager `lib_split_counts`。"""
    con = _db_ro(Path(glyph_db))
    if con is None:
        return None
    own: Counter = Counter()
    bor: Counter = Counter()
    try:
        has_b = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='borrowed'").fetchone()
        flag = ("e.instance_id IN (SELECT instance_id FROM borrowed)" if has_b else "0")
        for ch, b, k in con.execute(
                f"""SELECT g.char, {flag} AS b, count(*) FROM exemplars e JOIN glyphs g USING(glyph_id)
                    JOIN instances i USING(instance_id) JOIN sources s USING(source_id)
                    WHERE s.kind != 'font' GROUP BY g.char, b"""):
            (bor if b else own)[ch] += k
    except sqlite3.Error:
        return None
    finally:
        con.close()
    return lambda ch: (own.get(ch, 0), bor.get(ch, 0))


@lru_cache(maxsize=1)
def _same_writing() -> Callable[[str, str], bool] | None:
    try:
        from ..groups import registry as groups_registry
        sets = [frozenset(p.forms) for p in groups_registry.PROVISIONAL.values()] + list(_EXTRA_SAME_WRITING)
    except Exception:  # noqa: BLE001
        return None
    return lambda a, b: a == b or any(a in f and b in f for f in sets)


@lru_cache(maxsize=1)
def _near_pairs() -> frozenset:
    try:
        from ..clustering.confusable import registry_pairs
        # 12-15 Sheldon：只要登记了的形近对（不限 hand）待审原因都归形近字
        pairs = registry_pairs("hand", "human", "shape", "near_groups", "font")
    except Exception:  # noqa: BLE001
        try:
            from ..clustering.match import NEVER_MATCH_FAMILIES
            pairs = NEVER_MATCH_FAMILIES
        except Exception:  # noqa: BLE001
            return frozenset()
    return frozenset(tuple(sorted(p)) for p in pairs if len(p) == 2)


@lru_cache(maxsize=1)
def _edge_tier():
    try:
        from ..variants import edge_tier
        return edge_tier
    except Exception:  # noqa: BLE001
        return None


@lru_cache(maxsize=1)
def _are_variants():
    try:
        from ..variants import variant_edge

        def _is_non_never_variant(a: str, b: str) -> bool:
            ve = variant_edge(a, b)
            return ve.has_edge and not ve.never_only

        return _is_non_never_variant
    except Exception:  # noqa: BLE001
        return None


def _glyph_pending() -> frozenset[str]:
    try:
        from ..core.workspace import data_root
        f = Path(data_root()).joinpath("config", "pua", "glyph_pending_codes.json")
        return frozenset(json.loads(f.read_text(encoding="utf-8")).get("codes") or [])
    except Exception:  # noqa: BLE001
        return frozenset()


# ── 对外 ──────────────────────────────────────────────────────────────

def form_src_of(rec) -> str | None:
    """选形来源：`human`（人裁）｜`code_table`（私用码表改字）｜`group`（字组流程）｜`ref`（整理本字）｜`lib`（字形库）；没放字的格 None。"""
    if not getattr(rec, "char", None) or rec.char == "□":
        return None
    ev = rec.evidence or {}
    ch = rec.channel or ""
    if rec.provenance == "human" or ch == "human":
        return "human"
    if rec.provenance == "seed" or ch == "seed":
        return "seed"       # 冷启动种子（不算人裁；CV4 12-14）
    if ch == "code_table" or "code_table" in ev:
        return "code_table"
    if rec.admit and ("group" in ev or "group" in ch or "fold" in ch):
        return "group"
    if rec.admit and (rec.provenance in ("align", "context") or "ref" in ch or "align" in ch):
        return "ref"
    return "lib"


def stamp_page(ctx, page: int, page_admit, *, glyph_db: str | None = None) -> Counter:
    """给本页每格写 `pending_reason`／`pending_reason_detail`／`form_src`（就地改 `page_admit`），返回计数。

    只写第四步名下的原因，别的 None（见模块头）。`glyph_db` 缺省取工作区现行字形库。"""
    n: Counter = Counter()
    if glyph_db is None:
        from ..core.workspace import glyph_db_path
        glyph_db = str(glyph_db_path())
    cells = page_cells(ctx, page, page_admit)
    own = final_reasons_set()
    gc = _glyph_pending()
    lib_own, lib_split = lib_own_counts(glyph_db), lib_split_counts(glyph_db)
    if (lib_own is None or lib_split is None) and hasattr(ctx, "log"):
        ctx.log(f"seed_admit p{page}: 字形库 {glyph_db} 读不到（缺／0 字节／读错），库刻例细分与 lib_sparse 标不出（待审原因不标库缺字）")
    x = build_context(list(cells.values()), are_variants=_are_variants(), edge_tier=_edge_tier(), same_writing=_same_writing(),
                      lib_split=lib_split, lib_own=lib_own,
                      near_pairs=_near_pairs(), glyph_pending=gc)
    for col in page_admit.columns:
        for rec in col.chars:
            rec.form_src = form_src_of(rec)
            c = cells.get(rec.id)
            if c is None:
                continue
            r = classify(c, x)
            n[r] += 1
            if r in own:
                rec.pending_reason = r
                rec.pending_reason_detail = detail_of(r, c, x) or None
                rec.pending_reason_kind = kind_of(r, c, x) or None
    # PATCH A（CV4 2026-12-22）：放行证据账，只记不判（见下面「放行证据账」一节）。挂在这里而不在 seed_admit.py／参数表里，
    # 是为了不动 cell_state／group_decision 也依赖的模块，免得它们的指纹跟着过期；没有开关——只往放行格的 evidence 加一个键，写不出不拦放行。
    try:
        stamp_ledger(ctx, page, page_admit, glyph_db=glyph_db)
    except Exception as e:      # noqa: BLE001
        if hasattr(ctx, "log"):
            ctx.log(f"seed_admit p{page}: evidence.ledger 没写出（{type(e).__name__}: {e}）")
    return n

# ── 放行证据账 evidence.ledger（PATCH A，CV4 2026-12-22）──────────────────────────
# 放行证据账（`evidence.ledger`，PATCH A，CV4 2026-12-22）：只记不判，不改任何放行、不改任何字。
#
# 给每个**已放行**格写一份「这个字靠什么放的」：库首位与分、对位字、两者是否与放行字相同（精确／同语义），
# 字对类别（放行字≠库首位／对位字时），以及缺哪一路证据的原因。后置闸收敛（`admit_gate.final_gate`）与第二证据闸都读这份账，
# 所以这里**只用现有产物里已有的字段推**（glyph_match 候选、align_ref 对位字），不重判、不读库、不读网。
#
# 形状（版本 v=2，字段只增不改；v=1 只在 dev 上存在过半天，不再产出）::
#
#     {"v": 2, "lib": ["雲", 0.98], "ref": ["雲", "equal"], "c": ["lib", "ref"], "s": ["lib", "ref"], "pair": {...}, "missing": [...]}
#
# - `lib`：库首位字与分（没有候选则无此键）；`ref`：对位字与对位操作（没有对位字则无此键）。放行字、通道、provenance 不重复写（rec 本身有）。
# - `c`：与放行字**精确相同**的证据类（只有 lib、ref 两类；文意／人裁走各自通道，不在此推）。
# - `s`：同语义（码位异体）也算的版本；**与 `c` 相同时不写**，读的人缺省取 `c`。
# - `pair`：放行字≠该路字时的字对类别（`{"lib"|"ref": {"registry","pairkind"}}`，登记表／字对关系表）。
# - `missing`：缺哪路的原因：no_cands／no_ref／ref_unreadable／no_char。无则不写。
#
# `lib` 第 3 项（CV3 2026-12-22，只增不改）：库匹配判 same（glyph_match 有 matched_id）时记命中刻例的来源 `human|ai|auto|voided|unknown`（voided＝写这条刻例的来源事件已作废；读本册钉住的字形库 admissions，整页一次只读查；
# 读不到＝unknown，不报错、不影响放行），命中的就是本格自己（自证）记 `self`；没有 matched_id（共识升档、无 same）不加第 3 项。
# 覆盖口径：放行格（非 `excluded`）都写；`missing` 非空也写。没有开关（挂在 `char_decide_reasons.stamp_page` 末尾，不动 seed_admit.py 与参数表，免得 cell_state／group_decision 的指纹跟着变）。

LEDGER_VERSION = 2


def build_ledger(rec: dict, cands: list | None, ref: str | None, ref_op: str | None,
                 *, ref_unreadable: bool = False, pair_fn=None, lib_origin: str | None = None) -> dict:
    """一个放行格的账。`rec` 是 AdmitRec 的 dict（只读 char）。纯函数。"""
    ch = rec.get("char")
    led: dict = {"v": LEDGER_VERSION}
    missing: list[str] = []
    classes: list[str] = []
    sem: list[str] = []
    pair: dict = {}
    if not ch:
        missing.append("no_char")
    lib_ind = lib_origin in (None, "human")
    if cands:
        top, cov = cands[0][0], cands[0][1]
        led["lib"] = [top, cov] if lib_origin is None else [top, cov, lib_origin]
        if ch and lib_ind and top == ch:
            classes.append("lib")
        if ch and lib_ind and _same_sem(ch, top):
            sem.append("lib")
        if ch and top != ch and pair_fn is not None:
            pair["lib"] = pair_fn(ch, top)
    else:
        missing.append("no_cands")
    if ref and not ref_missing(ref):
        led["ref"] = [ref, ref_op]
        if ch and ref == ch:
            classes.append("ref")
        if ch and _same_sem(ch, ref):
            sem.append("ref")
        if ch and ref != ch and pair_fn is not None:
            pair["ref"] = pair_fn(ch, ref)
    else:
        missing.append("ref_unreadable" if ref_unreadable else "no_ref")
    led["c"] = classes
    if sem != classes:
        led["s"] = sem
    if pair:
        led["pair"] = pair
    if missing:
        led["missing"] = missing
    return led


def _is_self(cell_id: str, matched_id: str, cell_u=None, meta=None) -> bool:
    """命中的刻例就是本格自己：与摘自证同一个判定函数 `match.same_physical_cell`（两边都有 u 只按 u；
    否则刻例 id 的格号或 `evidence.cell_now` 命中本格——格号口径同旧：两边精确格号差 0，有一边是 v1 idx 坐标留 ±2）。
    `cell_u`＝本格现行 u，`meta`＝{实例号: (u, cell_now)}（`match.row_meta_from_db`）；都不给＝只按格号，与旧行为逐位相同。"""
    try:
        from ..clustering.match import parse_u, same_physical_cell
        from ..core.volume_alias import alias_map
        am = alias_map(None)
    except Exception:       # noqa: BLE001
        return cell_id == matched_id
    m = (meta or {}).get(matched_id)
    return same_physical_cell(cell_id, parse_u(cell_u), matched_id, m[0] if m else None, m[1] if m else None, am)


def _revoked_events() -> frozenset:
    """已作废的来源事件 id（u_void＋钉已删），口径同 `seed_admit_prep`；没有工作区／读不到＝空。"""
    try:
        from ..core.workspace import feedback_root
        from ..feedback.bindings import removed_pin_events, voided_event_ids
        root = feedback_root()
        return frozenset(voided_event_ids(root) | removed_pin_events(root))
    except Exception:       # noqa: BLE001
        return frozenset()


def _origins_for(glyph_db: str | None, ids: set) -> dict:
    """本页命中的刻例 id → 来源；整页一次只读查本册字形库 admissions，读不到（没库、没表、坏库）返回空（调用方当 unknown）。"""
    if not glyph_db or not ids:
        return {}
    import sqlite3
    from pathlib import Path
    if not Path(glyph_db).exists():
        return {}
    try:
        from .glyph_signals import origin_of
        revoked = _revoked_events()
        out: dict = {}
        with sqlite3.connect(f"file:{glyph_db}?mode=ro", uri=True) as c:
            L = sorted(ids)
            for i in range(0, len(L), 500):
                ch = L[i:i + 500]
                q = ",".join("?" * len(ch))
                for iid, prov, ev in c.execute(f"SELECT instance_id, provenance, evidence FROM admissions WHERE instance_id IN ({q})", ch):
                    out[iid] = origin_of(prov, ev, revoked)
        return out
    except Exception:       # noqa: BLE001
        return {}


def _pair_fn():
    try:
        from .glyph_signals import pair_class
    except Exception:       # noqa: BLE001 —— 读不到字对表不拦账
        return None
    return pair_class


def stamp_from_dumps(page_admit, align: dict | None, gm: dict | None, glyph_db: str | None = None,
                     cell_u: dict | None = None, event_u: dict | None = None) -> Counter:
    """就地给 `page_admit` 里每个放行格写 `evidence["ledger"]`，返回计数（written／missing_*）。不改 admit、char、channel。"""
    n: Counter = Counter()
    align = align or {}
    gm = gm or {}
    ref = {c["id"]: (c.get("align_char"), c.get("align_op")) for c in align.get("chars", [])}
    for c in align.get("coord") or []:
        if c.get("ref_char") and c["id"] not in ref:
            ref[c["id"]] = (c["ref_char"], "coord")
    cand = {c["id"]: c.get("candidates") or [] for col in gm.get("columns", []) for c in col.get("chars", [])}
    unreadable = bool(align.get("ref_unreadable")) and align.get("ref_kind") != "none"
    pf = _pair_fn()
    from .admit_risks import _top_cand_id
    mid = {
        c["id"]: k
        for col in gm.get("columns", [])
        for c in col.get("chars", [])
        if (k := _top_cand_id(c) or c.get("matched_id"))
    }
    org = _origins_for(glyph_db, set(mid.values())) if mid else {}
    meta = {}
    if mid and (cell_u or event_u is not None):
        from ..clustering.match import row_meta_from_db
        meta = row_meta_from_db(glyph_db, event_u, ids=set(mid.values()))
    cell_u = cell_u or {}
    for col in page_admit.columns:
        for rec in col.chars:
            if not rec.admit or "excluded" in (rec.doubts or []):
                continue
            cs = cand.get(rec.id, [])
            r, op = ref.get(rec.id, (None, None))
            d = rec.model_dump(mode="json") if hasattr(rec, "model_dump") else dict(rec)
            lo = None
            if rec.id in mid:
                lo = "self" if _is_self(rec.id, mid[rec.id], cell_u.get(rec.id), meta) else org.get(mid[rec.id], "unknown")
            led = build_ledger(d, cs, r, op, ref_unreadable=unreadable and not r, pair_fn=pf, lib_origin=lo)
            rec.evidence = {**(rec.evidence or {}), "ledger": led}
            n["written"] += 1
            for m in led.get("missing", []):
                n["missing_" + m] += 1
    return n


def stamp_ledger(ctx, page: int, page_admit, *, glyph_db: str | None = None) -> Counter:
    """读本页 align_ref／glyph_match 产物，给放行格写账。"""
    align = _align_for_seed(getattr(page_admit, "alt_cols", None), _dump(ctx, "align_ref", page)) or {}
    from ..feedback.cell_identity import event_uids, page_cell_uids
    try:
        cell_u, event_u = page_cell_uids(ctx.book.id, page, ctx.store), event_uids()
    except AttributeError:          # 测试替身的 ctx 没有 book／store：不认 u，只按格号
        cell_u = event_u = None
    gm = _gm_for_seed(getattr(page_admit, "alt_cols", None), _dump(ctx, "glyph_match", page))
    return stamp_from_dumps(page_admit, align, gm, glyph_db, cell_u=cell_u, event_u=event_u)
