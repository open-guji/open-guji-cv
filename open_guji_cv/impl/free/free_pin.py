"""自由版式：人（或两路一致的 AI 盲标）按列钉的字界 → 这一列的字框（`FreeCellRec` 的原料）。

钉子写在裁决分片 `char-segmentation/manual-cells`（同 row_segment 的整列钉，id `book:页:列`），自由版式的那种带
`expected.layout == "free"`，`expected.cells` 每格 `{slot, sub, kind, y0, y1}`：
- y0／y1 是**页面 y**（free 版式 cell_cut 产物 box 的 y 系，左上原点，和盲标 `marks.json` 的 bounds 同一系），相邻格首尾相接不必留白；
- `kind` ∈ char／jiazhu_a（右行）／jiazhu_b（左行）／jiazhu_solo；`sub` 是 a／b／空；`slot` 从 1 顺排，雙行小注段里 a、b 同号的两格配成一个格位；
- x 不用（`x0: 0, x1: 1` 占位，只为过 manual-cells 通用格式检查）：横向用这一列的左右缝（雙行小注 a 取右半、b 取左半，列中缝取中点），之后 cell_shrink 照常收到墨边。
整列替换：钉了的列 cell_cut 不再切，别的钉外格不保留（和 row_segment 的 manual-cells 一样，要写全）。
"""

from __future__ import annotations

FREE_KINDS = ("char", "jiazhu_a", "jiazhu_b", "jiazhu_solo")


def check_free_cells(cells) -> list[str]:
    """钉子格表的格式问题（空表示没问题）。"""
    if not isinstance(cells, list) or not cells:
        return ["cells 为空"]
    out, seen = [], set()
    for j, c in enumerate(cells):
        if not isinstance(c, dict):
            out.append(f"cells[{j}] 不是对象")
            continue
        miss = [k for k in ("slot", "kind", "y0", "y1") if c.get(k) is None]
        if miss:
            out.append(f"cells[{j}] 缺 {'、'.join(miss)}")
            continue
        if c["kind"] not in FREE_KINDS:
            out.append(f"cells[{j}] kind={c['kind']!r} 不认识（free 版式只认 {'／'.join(FREE_KINDS)}）")
        if not c["y0"] < c["y1"]:
            out.append(f"cells[{j}] 框不对（要 y0<y1）")
        want = {"jiazhu_a": "a", "jiazhu_b": "b"}.get(c["kind"])
        if (c.get("sub") or None) != want:
            out.append(f"cells[{j}] kind={c['kind']} 的 sub 应为 {want!r}，写的是 {c.get('sub')!r}")
        key = (c["slot"], c.get("sub") or "")
        if key in seen:
            out.append(f"cells[{j}] 格号 {c['slot']}{c.get('sub') or ''} 重复")
        seen.add(key)
    return out


def _overlap_pairs(a: list[dict], b: list[dict]) -> list[list[dict]]:
    """a、b 两线（各自按 y 排好）按行重叠配成格位；不重叠的各自成一格位。钉子是人（或两路盲标）定的字界，两线字数可以不等、
    相位可以错开，按序号配会把错开的格塞进别格位的行范围、被 cell_shrink 收没，所以这里按行配。"""
    out: list[list[dict]] = []
    i = j = 0
    while i < len(a) or j < len(b):
        if i >= len(a):
            out.append([b[j]]); j += 1; continue
        if j >= len(b):
            out.append([a[i]]); i += 1; continue
        ov = min(a[i]["y1"], b[j]["y1"]) - max(a[i]["y0"], b[j]["y0"])
        if ov >= 0.3 * min(a[i]["y1"] - a[i]["y0"], b[j]["y1"] - b[j]["y0"]):
            out.append([a[i], b[j]]); i += 1; j += 1
        elif a[i]["y1"] <= b[j]["y0"] + 0.3 * (b[j]["y1"] - b[j]["y0"]) or a[i]["y0"] < b[j]["y0"]:
            out.append([a[i]]); i += 1
        else:
            out.append([b[j]]); j += 1
    return out


def build(cells: list[dict], lr) -> list[dict]:
    """钉子格表 → 按读序排好的格 `[{kind, zone, y0, y1, x0, x1}]`：y 是页面 y（y1 不含），x 是页面左上原点的 [x0, x1)。

    `lr(y0, y1) → (xl, xr)`：这个 y 区间的左右缝 x（左上原点）。zone：每个格位（雙行小注 a、b 按行重叠配成一对；单边的、大字、
    单行小注各一个）一个区号——free_to_cells 在同区内按序号配 a/b，一区一对就等于按行配，不用改它。
    读序：按格位号，同段内右行（a）整行先、左行（b）后——同 cell_cut 自己切出来的顺序。"""
    items = sorted(cells, key=lambda c: (int(c["slot"]), c.get("sub") or ""))
    segs: list[list[dict]] = []
    prev_note = False
    for c in items:
        note = c["kind"] in ("jiazhu_a", "jiazhu_b")
        if note and prev_note:
            segs[-1].append(c)
        else:
            segs.append([c])
        prev_note = note
    out, zone = [], 0
    for seg in segs:
        a = sorted((c for c in seg if c["kind"] == "jiazhu_a"), key=lambda c: c["y0"])
        b = sorted((c for c in seg if c["kind"] == "jiazhu_b"), key=lambda c: c["y0"])
        other = [c for c in seg if c["kind"] not in ("jiazhu_a", "jiazhu_b")]
        zones: dict[int, int] = {}
        for g in _overlap_pairs(a, b) + [[c] for c in other]:
            zone += 1
            for c in g:
                zones[id(c)] = zone
        for c in other + a + b:
            y0, y1 = int(round(c["y0"])), int(round(c["y1"]))
            xl, xr = lr(y0, y1)
            mid = (xl + xr) // 2
            if c["kind"] == "jiazhu_a":
                x0, x1 = mid, xr
            elif c["kind"] == "jiazhu_b":
                x0, x1 = xl, mid
            else:
                x0, x1 = xl, xr
            out.append(dict(kind=c["kind"], zone=zones[id(c)], y0=y0, y1=y1, x0=int(x0), x1=int(x1)))
    return out
