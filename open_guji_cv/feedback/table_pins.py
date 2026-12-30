"""表格格的人裁钉：一格一条事件，钉住这格的切分（每个字的框、短行、读序、小注）和字。

**为什么**：表格切字（`impl/table`）和认字都是算法，改一次算法，已经核对好的格可能变；人（用户）核对过、定下来的格
必须重跑一遍还是同样的正确结果。与正文的做法一致——人裁按格钉住，下游先认钉、没钉的才用算法（`human_chars` 同一条口径：
人裁永远优先）。表格格的号是合成列（`core.table_cols`），切分不走 `row_segment`／`cell_shrink`，通用的绑定表（`bindings`）
够不着，所以本模块自己按**格框**绑：同一张表同一格，原图不变，格框几乎没动（IoU ≥ `IOU_SAME`）就是同一格。

**事件**：`kind="note"`（无出口的批注类，不进路由、不进字形库、不进 `text_decision` 表，老版本照读不报错），
`payload.v="table_cell"`，`target.unit="cell"`，`key="tcell:<册>:<页>:<块>:<表格行>:<表格列>"`。批次名以 `TP-` 起头，
一册一批或几批，存 `<feedback>/events/TP-*.jsonl`。读口只认这类批次，不扫别的事件。

```
payload = {
  "v": "table_cell", "level": "human", "by": <谁定的>, "channel": "script",
  "box": [x0, y0, x1, y1],                 # 格框，原图右上原点像素（同 table_grid quad 的外接框）
  "lines": [                               # 短行，右→左，**空行也占一项**（kind=blank，chars 为空）
     {"kind": "main|note|mixed|blank", "dir": "h"?, "rot": 180?,
      "chars": [[字, [x0, y0, x1, y1], "note"?], ...]},   # 读序；框是原图右上原点；第三项 "note" 标这个字是注
  ],
  "src": <出处，如金标版本>
}
```
同一格多条按 `replay_key`（ts、批次、序）取最新，`payload.void=true` 撤钉。**只认 level=human**（用户本人裁定或经用户批准的金标）。
"""
from __future__ import annotations

from pathlib import Path

from ..impl.table.pinned import Box, CellPin, same_cell  # noqa: F401  （同格判法放 impl，落钉与读钉共用）
from .events import Event, EventLog, EventTarget, make_event, replay_key

PIN_V = "table_cell"
BATCH_PREFIX = "TP-"


def cell_key(book: str, page: int, tab: int, row: int, tier: int) -> str:
    return f"tcell:{book}:{page}:{tab}:{row}:{tier}"


def pin_event(batch: str, seq: int, book: str, page: int, tab: int, row: int, tier: int, box: Box, lines: list[dict],
              by: str, src: str = "", ts: str | None = None) -> Event:
    """一格一条钉事件（还没写盘）。`by` 是定这格的人（账号名，不得带 claude／-ai 之类 AI 特征）。"""
    if not batch.startswith(BATCH_PREFIX):
        raise ValueError(f"表格钉的批次名要以 {BATCH_PREFIX} 起头：{batch}")
    key = cell_key(book, page, tab, row, tier)
    anchor = {"space": "raw_page_px@top-right", "bbox": [round(float(v), 1) for v in box]}
    payload = {"v": PIN_V, "level": "human", "by": by, "channel": "script",
               "box": [round(float(v), 1) for v in box], "lines": lines, **({"src": src} if src else {})}
    return make_event(batch, seq, "note", EventTarget(step="table_chars", unit="cell", key=key, book=book, page=page, anchor=anchor),
                      payload, actor="user", ts=ts)


def _is_pin(e: Event) -> bool:
    from .events import event_level
    p = e.payload
    return e.kind == "note" and p.get("v") == PIN_V and e.target.unit == "cell" and event_level(e) == "human"


_INDEX: dict[str, tuple[tuple, dict[tuple[str, int], dict[tuple[int, int, int], CellPin]]]] = {}


def _index(log: EventLog) -> dict[tuple[str, int], dict[tuple[int, int, int], CellPin]]:
    """整个反馈目录里的表格钉：`{(册, 页): {(块, 行, 列): 钉}}`。按各批文件的（大小、mtime）缓存。"""
    names = [b for b in log.batches() if b.startswith(BATCH_PREFIX)]
    sig = tuple((b, *(lambda s: (s.st_size, s.st_mtime_ns))(log.batch_path(b).stat())) for b in names if log.batch_path(b).exists())
    key = str(log.events_dir)
    hit = _INDEX.get(key)
    if hit and hit[0] == sig:
        return hit[1]
    evs = [e for b in names for e in log.read_cached(b)]
    out: dict[tuple[str, int], dict[tuple[int, int, int], CellPin]] = {}
    for e in sorted(evs, key=replay_key):
        if not _is_pin(e):
            continue
        t, p = e.target, e.payload
        try:
            _, book, page, tab, row, tier = t.key.split(":")
            at = (int(tab), int(row), int(tier))
            book, page = book, int(page)
        except ValueError:
            continue
        slot = out.setdefault((book, page), {})
        if p.get("void"):
            slot.pop(at, None)
            continue
        slot[at] = CellPin(page, *at, tuple(float(v) for v in p["box"]), tuple(p["lines"]), e.id, e.ts)  # type: ignore[arg-type]
    _INDEX[key] = (sig, out)
    return out


def load_pins(book: str, page: int, root: Path | None = None) -> dict[tuple[int, int, int], CellPin]:
    """本册本页的钉：`{(块, 表格行, 表格列): 钉}`。没有钉、没有事件目录都是空表。"""
    log = EventLog(root)
    if not log.events_dir.exists():
        return {}
    return dict(_index(log).get((book, page), {}))
