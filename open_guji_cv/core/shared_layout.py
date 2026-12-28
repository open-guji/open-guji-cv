"""Shared layout Pydantic base for `column_geometry` and `cut_gate`.

Deduplicates the 4 shared field declarations (`expected_cols`,
`expected_cols_pages`, `count_mode`, `table_cols`) listed in
`core.seg_properties.SHARED_LAYOUT_FIELDS` without adding `pydantic` to the
pure-stdlib `core.seg_properties` module or changing JSON schema / `params_hash`.
"""
from __future__ import annotations

from pydantic import BaseModel


class SharedLayoutParams(BaseModel):
    expected_cols: int | None = None    # None = Book.expected_cols
    expected_cols_pages: dict[int, int] = {}
    """按页列数（2026-11-12，殿本 vol01 p100：图上 10 列、版框只探出 9 列，参校本质检）：`{页: 本页列数}`，覆盖册级 `expected_cols`。
    职名页、个别页列数与册级不同时用；一般同 `vline_overrides` 配用（给出本页全部竖线）。border_detect、border_detect_gate、
    column_gate 三处都要写同一张表。缺省空，空时不进参数 dump，产物与加字段前逐字节相同。"""
    count_mode: str = "exact"           # exact：列数必须等于版式列数 | detected：列数由 Step1 探出，只要求 ≥1（现代链）
    #: **半文半表页按列标表**（GUJI-772，2026-11-16，史記年表卷首／卷末页一半表一半正文）：`{页: [列号…]}`，列号同
    #: 产物 col（图上右起第几列，从 1 起；产物 quad／box 是右上原点，x 小的列在图右边），写法同页号（`["1-5"]`、`[6, 7]`）。点名的列按版式事实拒收（拒因前缀
    #: `table_column`，同 L0c 版心一路：不参与页级周期与列宽中位，Step3 出 ok=False 不切，对位、定字跳过），
    #: 页型仍是正文，其余列照常切。页级周期门槛扣掉表格列数、下限 1 列（正文只剩一列也照估；估不出来走书级 `period_prior` 兜底，要可靠就点名 `period_prior_pages`）。
    #: 产物口径：`column_widths` 仍记全部列，`median_width` 只按正文列算。册配置里写 `page_kinds: {table_cols: …}`
    #: （`core/page_kinds.py` 翻成本参数）。缺省空，空时不进参数 dump，产物与加字段前逐字节相同。
    table_cols: dict[int, list[int | str]] = {}
