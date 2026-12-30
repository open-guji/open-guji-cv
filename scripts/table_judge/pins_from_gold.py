"""把表格金标（open-guji-dataset `table/<书号>/`）写成表格格的人裁钉事件（`feedback/table_pins.py`）。

用法：
  python scripts/table_judge/pins_from_gold.py <金标目录> --vol 11 [--vol 12 ...] --feedback <反馈目录> [--book-id 11] [--by 名] [--checks ref,read,eye,empty] [--dry]

- 金标里的格框、字框是左上原点 [x, y, w, h]，钉里是原图右上原点 [x0, y0, x1, y1]；宽取金标 `input.width`。
- 只钉核对过的格：`check` 在 `--checks` 里（缺省 ref 对上参校本、read 看图认定、eye 目测、empty 空格）；`skip`、没写 `check` 的不钉。
- 批次 `TP-<书号>-<册>`，事件序号按页、格排定：同一份金标重复跑，内容相同的事件跳过，不灌重。
- `--book-id` 缺省把金标 `anchor.book` 去掉 `sj` 前缀（sj11 → 11），要与工作区里 `books/<id>.yaml` 的册号一致。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from open_guji_cv.feedback.events import EventLog
from open_guji_cv.feedback.table_pins import pin_event

SRC = "金标（与维基文库参校对上的存金标，用户 2026-12-28 定）"


def _lines(cell: dict, W: int) -> list[dict]:
    out = []
    for ln in cell.get("lines", []):
        row = {"kind": ln["kind"], "chars": [[c[0], [W - (c[1][0] + c[1][2]), c[1][1], W - c[1][0], c[1][1] + c[1][3]], *c[2:]]
                                             for c in ln["chars"]]}
        row.update({k: ln[k] for k in ("dir", "rot") if k in ln})
        out.append(row)
    return out


def events_of(gold: Path, vol: str, book_id: str | None, by: str, checks: set[str], src: str = SRC) -> list:
    files = [gold / "items.jsonl", gold / "pool" / f"{vol}.jsonl"]
    rows = {}
    for f in files:
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["anchor"]["book"].endswith(vol) or f.parent.name == "pool":
                rows[r["anchor"]["page"]] = r              # 同页 items 与 pool 重复的，后者（pool）为准
    out, seq = [], 0
    for page in sorted(rows):
        r = rows[page]
        W = r["input"]["width"]
        book = book_id or r["anchor"]["book"].removeprefix("sj")
        for c in sorted(r["expected"]["cells"], key=lambda c: (c["tab"], *c["at"])):
            if "skip" in c or c.get("check") not in checks:
                continue
            x, y, w, h = c["box"]
            seq += 1
            out.append(pin_event(f"TP-{gold.name}-{vol}", seq, book, page, c["tab"], *c["at"], (W - (x + w), y, W - x, y + h),
                                 _lines(c, W), by, src, ts="2026-12-28T23:51:00Z"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gold", type=Path)
    ap.add_argument("--vol", action="append", required=True)
    ap.add_argument("--feedback", type=Path, required=True)
    ap.add_argument("--book-id")
    ap.add_argument("--by", default="table-gold-1228")
    ap.add_argument("--checks", default="ref,read,eye,empty")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    log = EventLog(a.feedback)
    for vol in a.vol:
        evs = events_of(a.gold, vol, a.book_id, a.by, set(a.checks.split(",")))
        n = 0 if a.dry else log.append(evs)
        print(f"册 {vol}：{len(evs)} 格{'（演练，没写）' if a.dry else f'，写入 {n} 条'}")


if __name__ == "__main__":
    main()
