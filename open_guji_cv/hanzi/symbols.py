# -*- coding: utf-8 -*-
"""特殊符号表：刻本上的圈、方框、三角这类图形字符（`config/charset/symbols.tsv`，唯一登记处）。

设计见 `doc/design/特殊符号进字符候选集-设计.md`。它们不是汉字，各路只认汉字的过滤（`is_han`、
`charset_spec._cjk`）都会把它们挡掉；要让某一路收符号，从这里读，不在各处手写。
"""
from __future__ import annotations

from open_guji_cv.cv_root import cv_root
from functools import lru_cache

TSV = cv_root() / "config" / "charset" / "symbols.tsv"

#: 字块图与符号模板的 CNN 余弦门槛：最像的符号 ≥ 它、且高过同格最像的汉字，才当这格可能是符号。
#: 10-21 殿本 vol04–10 待审 1255 格实测：真符号 0.94–0.97，其余最高 0.84；曰、日 对 □ 也能过 0.93，
#: 但比不过 曰、日 本身，所以第二条不能省。相似字（`review.alt_cands`）与 5-b（`clustering.rare_panel`）共用。
SYM_MIN = 0.93


@lru_cache(maxsize=1)
def symbols() -> dict[str, str]:
    """`{符号: 名称}`，按表里的顺序。"""
    out: dict[str, str] = {}
    for line in TSV.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        c, name, *_ = line.split("\t") + [""]
        if len(c) == 1:
            out[c] = name
    return out


def is_symbol(c: str) -> bool:
    return c in symbols()


ADMIT_TSV = cv_root() / "config" / "symbol_admit.tsv"


def _rows() -> list[list[str]]:
    """`config/symbol_admit.tsv`：符号｜ref_blank 易混字｜shape 易混字。"""
    rows = []
    for line in ADMIT_TSV.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t") + [""] * 3
        if len(cols[0]) == 1:
            rows.append(cols)
    return rows


@lru_cache(maxsize=1)
def auto_admit_symbols() -> str:
    """`config/symbol_admit.tsv` 登记的、字块判形成立时可自动放行的符号（按表序连成串），目前只有 ○；其余符号一律送审。
    seed_admit 的 `symbol_ref_blank`／`symbol_shape` 缺省由它派生（2026-12-10，GUJI-784）。"""
    return "".join(r[0] for r in _rows())


def _confusables(col: int) -> str:
    seen: dict[str, None] = {}
    for r in _rows():
        for c in r[col].strip():
            seen.setdefault(c)
    return "".join(seen)


@lru_cache(maxsize=1)
def ref_blank_confusables() -> str:
    """自动放行符号的 ref_blank 易混字（第 2 列并集，保序）：`symbol_ref_blank_from` 缺省。"""
    return _confusables(1)


@lru_cache(maxsize=1)
def shape_confusables() -> str:
    """自动放行符号的判形易混字（第 3 列并集，保序）：`symbol_shape_from` 缺省。"""
    return _confusables(2)
