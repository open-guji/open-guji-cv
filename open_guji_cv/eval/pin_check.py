"""钉账自检（CV0 2026-12-03 要求）：A/B 与 bench 重切时，册在中心库有 manual-cells 钉子、产物里人钉格却是 0，就报错退出。

脉经册号 `02`／钉键 `2` 不一致曾让重跑悄悄没读到钉，量出的是没带钉的结果。只查脚本（评测），不动管线与产物指纹。
"""
from __future__ import annotations

import json
from pathlib import Path


def ledger_pins(seg_dir: Path, vol: str, pages: set[int] | None = None) -> tuple[int, set[str]]:
    """（落在 `vol`（及其整数同形，如 02／2）、`pages` 上的有效钉子数，账里出现过的、不等于 vol 的同数值册键）。"""
    f = Path(seg_dir) / "manual-cells" / "items.jsonl"
    n, alias = 0, set()
    if not f.exists():
        return 0, alias
    for line in f.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        if d.get("status", "active") != "active":
            continue
        an = d.get("anchor", {})
        key = str(an.get("book"))
        if key == str(vol):
            if pages is None or int(an.get("page", -1)) in pages:
                n += 1
        elif key.lstrip("0") == str(vol).lstrip("0") and key:
            alias.add(key)
    return n, alias


def product_pinned_cols(products: Path, vol: str, pages: set[int] | None = None) -> int:
    """row_segment 产物里带 manual_cells 旗的页数（只数字面，不解析）。"""
    d = Path(products) / vol / "row_segment"
    n = 0
    if not d.is_dir():
        return 0
    for f in d.glob("p*.json"):
        if pages is not None and int(f.stem[1:]) not in pages:
            continue
        if '"manual_cells"' in f.read_text(encoding="utf-8"):
            n += 1
    return n


def check(seg_dir: Path, products: Path, vol: str, pages: set[int] | None = None) -> str:
    """账里有钉而产物人钉格为 0 → SystemExit；返回一行说明（通过时）。"""
    n, alias = ledger_pins(seg_dir, vol, pages)
    if not n:
        hint = f"；账里有同数值册键 {sorted(alias)}，册号与钉键不一致，钉子没生效" if alias else ""
        if alias:
            raise SystemExit(f"钉账自检失败：册 {vol} 在账里读不到钉{hint}")
        return f"钉账自检：册 {vol} 在这些页上无钉，跳过"
    got = product_pinned_cols(products, vol, pages)
    if not got:
        raise SystemExit(f"钉账自检失败：册 {vol} 账里有 {n} 条 manual-cells 钉子，产物里人钉格为 0（册号与钉键不一致？没读到钉）")
    return f"钉账自检通过：册 {vol} 账 {n} 条钉，产物 {got} 页带钉"
