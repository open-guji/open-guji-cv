#!/usr/bin/env python3
"""推 `col_kind_pages`／`page_kinds.banxin_cols` 点名版心列之前的预检（逻辑在 `open_guji_cv/core/col_kind_guard.py`）。

点名的那一列在**现包**（点名之前切出来的产物）里有 ≥5 个已放行字、或有人裁事件、或一个字格都没有（无证据）→ 拒推（退出码 3），
并列出那些字。要放行必须逐页写理由（``--reasons`` JSON：{"13:38": "原图版心窗只有版心…"}，一句话至少 4 个字）。

    python scripts/check_col_kind_pages.py --vol 13 --pack-root /tmp/pk13 --feedback <工作区>/feedback --switch-jsonl rows.jsonl
    python scripts/check_col_kind_pages.py --vol 13 --pack-root /tmp/pk13 --pages 38:1,49:8 --reasons reasons.json

``--pack-root`` 下要有 ``<册>/char_decide/pNNNN.json``（`guji products pack fetch <册> --root <目录>` 取回，取点名**之前**的包）。
退出码：0＝都能点；3＝有被拒的；2＝用法错或读不到包。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from open_guji_cv.core import col_kind_guard as G  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vol", required=True, help="册号（产物目录名）")
    ap.add_argument("--pack-root", required=True, help="包产物根（下面有 <册>/char_decide/）")
    ap.add_argument("--feedback", help="工作区 feedback 目录（读 decisions/<册>.jsonl 的人裁）；缺省不查人裁，只提示")
    ap.add_argument("--switch-jsonl", help="页级开关表行（set.col_kind_pages／set.page_kinds.banxin_cols）")
    ap.add_argument("--pages", help="直接点名：页:列,页:列")
    ap.add_argument("--reasons", help='逐页放行理由 JSON：{"页:列" 或 "页": "理由"}')
    ap.add_argument("--admit-min", type=int, default=G.ADMIT_MIN)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    declared: dict[int, list[int]] = {}
    if a.switch_jsonl:
        rows = [json.loads(x) for x in Path(a.switch_jsonl).read_text(encoding="utf-8").splitlines() if x.strip()]
        for p, cs in G.parse_declared(rows).items():
            declared.setdefault(p, []).extend(cs)
    if a.pages:
        for tok in a.pages.split(","):
            p, c = tok.split(":")
            declared.setdefault(int(p), []).append(int(c))
    if not declared:
        print("没有点名（--switch-jsonl 或 --pages）", file=sys.stderr)
        return 2
    base = Path(a.pack_root) / a.vol / "char_decide"
    if not base.is_dir():
        print(f"读不到包：{base}", file=sys.stderr)
        return 2

    def decide_pages(p: int):
        f = base / f"p{p:04d}.json"
        if not f.is_file():
            return None
        return (json.loads(f.read_text(encoding="utf-8")).get("char_decide") or {}).get("columns")

    dec = G.load_decisions(a.feedback, a.vol) if a.feedback else []
    if not a.feedback:
        print("提示：没给 --feedback，人裁事件没查", file=sys.stderr)
    reasons = json.loads(Path(a.reasons).read_text(encoding="utf-8")) if a.reasons else {}
    res = G.check({p: sorted(set(c)) for p, c in declared.items()}, decide_pages, dec, reasons, a.admit_min)
    if a.json:
        print(json.dumps([{**f.__dict__, "blocked": f.blocked} for f in res], ensure_ascii=False, indent=1))
    else:
        for f in res:
            print(("拒 " if f.blocked else ("放行 " if f.why else "过 ")) + f.line())
    return 3 if any(f.blocked for f in res) else 0


if __name__ == "__main__":
    raise SystemExit(main())
