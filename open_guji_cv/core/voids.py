"""已撤的事件：删钉（`pins/*.state.jsonl`）与作废记档（`lists/u_void/*.jsonl`）。原在 `feedback/bindings.py`。"""
from __future__ import annotations

import json
import re
from pathlib import Path

# ── 删钉垫片 `pin_removed`（GM4 方案第九节，2026-11-26 定 A）───────────────────────────
# manager 删钉只写钉状态流 `pin_state`（本机 `<feedback>/pins/<册>.state.jsonl`，只追加，一行一条）：
# 每个 `pin_id` 取最后一条，`payload.v == "removed"` 的，它 `payload.events` 列的答案事件 cv 不再当钉用
# （不进 human_chars、不进绑定表）；`expired`（仍照套）／`reactivated` 不删。没有这些文件时行为与原来逐字节同。
# 钉状态和事件一样是数据、不进指纹：写了 removed 要从 seed_admit 起 force 重放。cv 改读编好的钉表后去掉。
_PIN_STATE_MEMO: dict = {}


def removed_pin_events(root) -> frozenset[str]:
    """`<root>/pins/*.state.jsonl` 里最后状态为 removed 的钉所列答案事件 id。"""
    d = Path(root) / "pins"
    try:
        files = sorted(d.glob("*.state.jsonl"))
    except OSError:
        return frozenset()
    if not files:
        return frozenset()
    sig = tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files)
    hit = _PIN_STATE_MEMO.get(str(d))
    if hit and hit[0] == sig:
        return hit[1]
    last: dict[str, tuple[tuple, dict]] = {}
    n = 0
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            p = row.get("payload") if isinstance(row.get("payload"), dict) else row
            pid = p.get("pin_id")
            if not pid:
                continue
            n += 1
            key = (str(p.get("at") or row.get("ts") or ""), n)      # 同一钉后到覆盖先到；同刻按文件顺序
            if pid not in last or key >= last[pid][0]:
                last[pid] = (key, p)
    out = frozenset(str(x) for _, p in last.values() if p.get("v") == "removed" for x in (p.get("events") or ()))
    _PIN_STATE_MEMO[str(d)] = (sig, out)
    return out


_VOID_MEMO: dict[tuple, tuple[tuple, frozenset]] = {}

#: 作废原因里这些是「换了切分／页表、旧事件对不上现格」，不是裁定本身被否定：字形库里由它入库的图和字仍对。
#: 与 manager `ops/void_retire.STALE_RE` 同一条（改一处要改两处）。
STALE_RE = re.compile(r"页表\s*rev|格号不在现行账|没字可比|重切|抄件|窗口对不上|u\s*迁移|换图源")


def is_stale_void(row: dict) -> bool:
    return str(row.get("by") or "") == "u-migrate" or bool(STALE_RE.search(str(row.get("reason") or "")))


def voided_event_ids(root, real_only: bool = False) -> frozenset[str]:
    """`<root>/lists/u_void/*.jsonl`（manager `guji uid migrate-plan --close` 的作废记档）里**现在有效**的作废事件 id：
    `kind=u_void` 且 `stream=events` 的 `id`，被后面同 id 的 `kind=u_unvoid` 撤销的不算（按文件名、行序后到覆盖）。
    `real_only=True` 只算真撤（`is_stale_void` 为假的）。`kind=u_review`（转待审）不算作废。作废不删原事件，读口按这张表跳过（清理审计 3.3，2026-11-29）；
    绝大多数是「页表 rev 不符」（`RevGate` 本来就不采信），其余是格号不在账、没字可比且重切过的，原事件不能再当钉用。"""
    d = Path(root) / "lists" / "u_void"
    try:
        files = sorted(d.glob("*.jsonl"))
    except OSError:
        return frozenset()
    if not files:
        return frozenset()
    sig = tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files)
    hit = _VOID_MEMO.get((str(d), real_only))
    if hit and hit[0] == sig:
        return hit[1]
    live: set[str] = set()
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            eid = row.get("id")
            if not eid or row.get("stream", "events") != "events":
                continue
            if row.get("kind") == "u_void":
                if real_only and is_stale_void(row):
                    live.discard(str(eid))
                else:
                    live.add(str(eid))
            elif row.get("kind") == "u_unvoid":
                live.discard(str(eid))
    out = frozenset(live)
    _VOID_MEMO[(str(d), real_only)] = (sig, out)
    return out
