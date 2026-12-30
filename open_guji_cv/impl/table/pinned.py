"""表格格的人裁钉落到切字结果上：钉住的格，切分（字框、短行、读序、小注）照钉，不记算法切出来的。

钉的来历、事件格式、绑格规矩见 `feedback/table_pins.py`。本模块只做「切完以后，把有钉的格换成钉的内容」一件事，
放在 `cut_table` 之后、写字块之前；没钉的格一个字不动。同一张图、同一份钉，结果与算法版本无关（重跑一遍一样）。
"""
from __future__ import annotations

from dataclasses import dataclass

from ...core.table_cols import table_col_id

from .table_cut import TableChar, TableCut

Box = tuple[float, float, float, float]

IOU_SAME = 0.6
"""钉的格框与现格外接框的交并比到这么高才算同一格（线补不补、借不借邻页会让格框动几个像素，格换了位置就差得远）。"""


@dataclass(frozen=True)
class CellPin:
    """一格的钉。框都是原图右上原点像素。事件格式与读写见 `feedback/table_pins`。"""
    page: int
    tab: int
    row: int
    tier: int
    box: Box
    lines: tuple[dict, ...]
    event: str
    ts: str

    @property
    def at(self) -> tuple[int, int, int]:
        return self.tab, self.row, self.tier

    @property
    def n_chars(self) -> int:
        return sum(len(ln["chars"]) for ln in self.lines)


def _iou(a: Box, b: Box) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    i = w * h
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def same_cell(pin: CellPin, box: Box) -> bool:
    """钉的格框与现格的外接框是不是同一格。"""
    return _iou(pin.box, box) >= IOU_SAME




def _quad_box(quad: list) -> Box:
    xs, ys = [q[0] for q in quad], [q[1] for q in quad]
    return min(xs), min(ys), max(xs), max(ys)


def lines_of(pin: CellPin, tab: int, row: int, tier: int, W: int, H: int) -> tuple[list[TableChar], list[dict]]:
    """钉 → 这格的字（读序）和短行表。空行占短行号。"""
    chars: list[TableChar] = []
    lines: list[dict] = []
    for i, ln in enumerate(pin.lines, 1):
        got = ln.get("chars") or []
        kind = ln.get("kind") or ("main" if got else "blank")
        notes = [len(c) > 2 and c[2] == "note" for c in got]
        if kind == "mixed":
            nf = next((j + 1 for j, n in enumerate(notes) if n), len(got) + 1)
        info = {"line": i, "n": len(got), "kind": kind}
        if kind == "mixed":
            info["note_from"] = nf
        if ln.get("dir") and ln["dir"] != "v":
            info["dir"] = ln["dir"]
        lines.append(info)
        for si, c in enumerate(got, 1):
            x0, y0, x1, y1 = (float(v) for v in c[1])
            ch = TableChar(box=(x0, y0, x1, y1), order=len(chars) + 1, col=i, seq=si,
                           key=f"t{tab}.{row}.{tier}-{i}.{si}", col_id=table_col_id(tab, row, tier, i), slot_id=si,
                           note=kind == "note" or notes[si - 1])
            ch.fp = (round(((x0 + x1) / 2) / W, 4), round(((y0 + y1) / 2) / H, 4))
            chars.append(ch)
    return chars, lines


def apply_pins(cut: TableCut, pins: dict[tuple[int, int, int], CellPin], W: int, H: int) -> None:
    """有钉的格换成钉的内容（原地改）。钉和现格对不上的记进 `cut.unbound`，那格照算法结果。"""
    seen: set[tuple[int, int, int]] = set()
    for cell in cut.cells:
        at = (cell.tab, cell.row, cell.tier)
        pin = pins.get(at)
        if pin is None:
            continue
        seen.add(at)
        if not same_cell(pin, _quad_box(cell.quad)):
            cut.unbound.append({"event": pin.event, "at": list(at), "why": "box_moved"})
            continue
        cell.chars, cell.lines = lines_of(pin, *at, W, H)
        cell.pin, cell.gap_solo = pin.event, 0
    for at, pin in pins.items():
        if at not in seen:
            cut.unbound.append({"event": pin.event, "at": list(at), "why": "no_cell"})
