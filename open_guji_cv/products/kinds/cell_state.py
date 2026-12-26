"""第四步 4c「格况」`cell_state` 的产物（2026-11-28，CV4 P3b；设计见 ai-team domain/CV/A24「第四步定字-子步重构设计」4c 一节与 P3b 依赖清单）。

只装**不看放行状态**的格况证据：印章／遮挡、盖章空栏候选、字框几何、墨点／印的格旗、雙行小注分法不均的列旗、题列套语。
这些原来散在 `seed_admit_cell_state`，每个 pass 边判边改格；现在先算成本产物，收尾 `seed_admit` 读它、再按放行状态决定升降。
单独放一个文件，不牵连 `recog.py`。numeric，一页一份。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ...core.spec import COLUMN_PX, ProductKindSpec
from ...core.step import register_kind

#: 格况取值。`blank`（整理本空格位、图上也没墨）本期不出：它要读库判决和放行状态，仍在收尾 `_blank_ink_pass` 里。
CELL_STATES = ("char", "blank", "occluded", "seal", "seg_bad", "non_char")


class CellStateRec(BaseModel):
    #: 字位 id，格式 `book:page:col:slot[a|b]`（夹注半格带 a／b）。
    id: str
    #: 列号。
    col: int
    #: 列内字格序号。
    slot: int
    #: 夹注（雙行小注）半格标记 `a`／`b`；`None`＝正文整格。
    sub: str | None = None
    state: str = "char"
    """`CELL_STATES` 之一。优先级 seal > occluded > seg_bad > non_char > char。"""
    evidence: dict = Field(default_factory=dict)
    """证据，只记看到的：`occluded`{density,default,src}、`seal_blank`{seal_score,overlap}、`seg_box`[判据]、`geom_flags`[纯几何旗]、`ink`[ink_seal|ink_speck]、`speck_half`、`ref_blank`。"""


class PageCellState(BaseModel):
    #: 页号。
    page: int
    #: 每格一条格况。
    cells: list[CellStateRec] = Field(default_factory=list)
    ran: list[str] = Field(default_factory=list)
    """本页真算了的探测器：occluded／seal_blank／seg_box／ink／jiazhu_uneven／header_formula。不在表里＝参数没开，收尾自己现算（或本来就不跑）。"""
    # 以下是收尾各 pass 直接读的探测原值（无损），键类型按 JSON 落盘后读回为准
    occluded: dict[str, list] = Field(default_factory=dict)
    """{字位 id: [密度, 默认字|None, 默认字来源]}——`cell_detectors.marks._occluded` 的结果。"""
    seal_blank: list[dict] = Field(default_factory=list)
    """`occlusion.page_seal_blank` 的候选格：{col, slot, sub, seal_score, overlap}。"""
    #: {格 id: [字框几何判据]}，字框几何异常的格。
    seg_box: dict[str, list[str]] = Field(default_factory=dict)
    geom_flags: dict[str, list[str]] = Field(default_factory=dict)
    """{格 id: [纯几何旗标]}：无条件探测的 flat_bar／vbar／scratch_suspect／tall_box／small_box／foreign_hold（不看 r.admit）。空时不落盘。"""
    ink_flags: dict[str, list[str]] = Field(default_factory=dict)
    """{格 id: 格旗}；只存带 ink_seal／ink_speck 的格（其余格旗收尾不读）。"""
    #: 墨点半格的格 id。
    speck_half: list[str] = Field(default_factory=list)
    ink_kept: list[str] = Field(default_factory=list)
    """不许按 `coord_blank` 判非字的格 id（`_ink_kept` 的结果）。收尾 `_seal_blank_flip` 优先复用；空时不落盘。"""
    jiazhu_uneven: dict[str, list[list[int]]] = Field(default_factory=dict)
    """{列号: [[首格, 末格]…]}。"""
    header_lines: dict[str, str] = Field(default_factory=dict)
    """{列号: 整理本行}。"""
    alt: "PageCellState | None" = None
    """备选切法（row_segment `alt_cut`）的列的格况（步参数 `alt_columns` 开着才有；2026-11-29，CV4）：按备选字块图、字框算，**只含备选列**的条目，
    格 id 与主切法同号同 id。不和主切法的条目混放；读备选先 `with_alt`。没开的书不落盘，产物逐字节不变。"""
    alt_more: dict[str, "PageCellState"] = Field(default_factory=dict)
    """a2 及以后的备选切法格况（`alt_id -> PageCellState`）。仅存在 a2+ 时落盘，单份备选（只有 a1）时不落盘。"""
    alt_ran: bool = False
    """步开了 `alt_columns` 且这页真跑了备选那遍（备选可能因没有探测命中而为空）。`alt_view.view` 靠它认「备选列有自己的产物」，
    没有记录也要把主切法同号 id 的条目丢掉。没跑为 False、不落盘。"""

    @model_serializer(mode="wrap")
    def _drop_alt_off(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            for k in ("alt", "alt_more", "alt_ran", "ink_kept", "geom_flags"):
                if not d.get(k):
                    d.pop(k, None)
        return d

    def pick_cols(self, cols, keep: bool = True) -> "PageCellState":
        """只留（`keep`）或去掉 `cols` 这几列的条目。id 键取 `book:page:col:…` 的列号，列键本身就是列号。"""
        cols = set(cols)

        def cid(k):
            try:
                return int(str(k).split(":")[2])
            except (IndexError, ValueError):
                return None
        ok = (lambda c: c in cols) if keep else (lambda c: c not in cols)
        return self.model_copy(update={
            "cells": [r for r in self.cells if ok(r.col)],
            "occluded": {k: v for k, v in self.occluded.items() if ok(cid(k))},
            "seal_blank": [d for d in self.seal_blank if ok(d["col"])],
            "seg_box": {k: v for k, v in self.seg_box.items() if ok(cid(k))},
            "geom_flags": {k: v for k, v in self.geom_flags.items() if ok(cid(k))},
            "ink_flags": {k: v for k, v in self.ink_flags.items() if ok(cid(k))},
            "speck_half": [k for k in self.speck_half if ok(cid(k))],
            "ink_kept": [k for k in self.ink_kept if ok(cid(k))],
            "jiazhu_uneven": {k: v for k, v in self.jiazhu_uneven.items() if ok(int(k))},
            "header_lines": {k: v for k, v in self.header_lines.items() if ok(int(k))},
            "alt": None, "alt_more": {}, "alt_ran": False})

    def with_alt(self, cols, alt_id=None) -> "PageCellState":
        """`cols` 里的列换成备选那份；没有备选条目的列也丢掉主切法的（不留主切法记录）。`cols` 空原样返回。"""
        cols = set(cols or ())
        if not cols:
            return self
        base = self.pick_cols(cols, keep=False)
        from ..alt_id import DEFAULT_ALT_ID, want_alt_id
        by_aid: dict[str, set[int]] = {}
        for c in cols:
            by_aid.setdefault(want_alt_id(alt_id, c), set()).add(c)
        parts: list[PageCellState] = []
        for aid, acols in sorted(by_aid.items()):
            src = self.alt if aid == DEFAULT_ALT_ID else self.alt_more.get(aid)
            if src is not None:
                parts.append(src.pick_cols(acols, keep=True))
        if not parts:
            return base
        cells = list(base.cells)
        occluded = dict(base.occluded)
        seal_blank = list(base.seal_blank)
        seg_box = dict(base.seg_box)
        geom_flags = dict(base.geom_flags)
        ink_flags = dict(base.ink_flags)
        speck_half = set(base.speck_half)
        ink_kept = set(base.ink_kept)
        jiazhu_uneven = dict(base.jiazhu_uneven)
        header_lines = dict(base.header_lines)
        for a in parts:
            cells.extend(a.cells)
            occluded.update(a.occluded)
            seal_blank.extend(a.seal_blank)
            seg_box.update(a.seg_box)
            geom_flags.update(a.geom_flags)
            ink_flags.update(a.ink_flags)
            speck_half.update(a.speck_half)
            ink_kept.update(a.ink_kept)
            jiazhu_uneven.update(a.jiazhu_uneven)
            header_lines.update(a.header_lines)
        return base.model_copy(update={
            "cells": sorted(cells, key=lambda r: (r.col, r.slot, r.sub or "")),
            "occluded": occluded,
            "seal_blank": seal_blank,
            "seg_box": seg_box,
            "geom_flags": geom_flags,
            "ink_flags": ink_flags,
            "speck_half": sorted(speck_half),
            "ink_kept": sorted(ink_kept),
            "jiazhu_uneven": jiazhu_uneven,
            "header_lines": header_lines})

    def by_id(self) -> dict[str, CellStateRec]:
        return {r.id: r for r in self.cells}

    # ── 还原成收尾各 pass 要的原形 ────────────────────────────────
    def occluded_map(self) -> dict[str, tuple[float, str | None, str]]:
        return {k: (float(v[0]), v[1], v[2]) for k, v in self.occluded.items()}

    def seal_blank_map(self) -> dict[tuple[int, int, str], dict]:
        return {(d["col"], d["slot"], d["sub"]): {"seal_score": d["seal_score"], "overlap": d["overlap"]} for d in self.seal_blank}

    def ink_facts(self) -> tuple[dict[str, set[str]], set[str]]:
        return {k: set(v) for k, v in self.ink_flags.items()}, set(self.speck_half)

    def uneven_spans(self) -> dict[int, list[tuple[int, int]]]:
        return {int(k): [(int(a), int(b)) for a, b in v] for k, v in self.jiazhu_uneven.items()}

    def header_line_map(self) -> dict[int, str]:
        return {int(k): v for k, v in self.header_lines.items()}


CELL_STATE = register_kind(ProductKindSpec(
    id="cell_state", title="第四步 4c 格况", storage="numeric", unit="cell",
    schema=PageCellState, coord_space=COLUMN_PX))
