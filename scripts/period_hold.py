"""从一册现成的 `column_geometry` 产物出页级 period 记账表（`column_geometry.period_hold`，CV2 Q8 2026-12-01）。

用在：这册要重跑（第一步换了版本、线位会有小变动），又不想让页级 period 跟着跳、带得 2d 格线成片变。
先拿上一遍的产物出表，贴进册配置 `params.column_geometry.period_hold`，再重跑。说明见 `steps/column_geometry.py` 该参数。

用法：python scripts/period_hold.py <产物根>/<册> [--json]
缺省打印可贴进册 yaml 的一段；`--json` 打印 `--params` 能用的 JSON。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from open_guji_cv.eval.benches.cut_perturb import hold_table  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("vol_products", help="<产物根>/<册>（里面有 column_geometry/p*.json）")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    d = Path(a.vol_products)
    tab = hold_table(d.parent, d.name)
    if not tab:
        print(f"{d}/column_geometry 下没有带 period 的产物", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps({"column_geometry": {"period_hold": tab}}, ensure_ascii=False))
    else:
        print("params:\n  column_geometry:\n    period_hold: {" + ", ".join(f"{k}: {v:g}" for k, v in sorted(tab.items())) + "}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
