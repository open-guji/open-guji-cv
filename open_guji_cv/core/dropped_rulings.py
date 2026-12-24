"""页表闸（`event_files.RevGate`）丢掉、且没有别的行顶着的**人裁**（CV0 2026-12-23）。

闸按事件锚里的 `source_rev` 丢旧坐标的票。多数丢掉的行另有换算过的衍生行（`<id>~q~r…`、`~u`）在用，那不算丢；
一条行都没过闸的，才是「点了没生效」。收尾报告列出来，出口质检看得见。只读、只报，不改过闸结果，不进指纹。"""
from __future__ import annotations

from pathlib import Path

from .event_files import RevGate, _book_page, iter_event_dicts, sibling_books_dir


def _base(eid: str) -> str:
    return eid.split("~", 1)[0]


def _u(e: dict):
    u = (e.get("payload") or {}).get("u")
    if u is None:
        u = ((e.get("target") or {}).get("anchor") or {}).get("u")
    return u if isinstance(u, int) and not isinstance(u, bool) else None


def _scan(book: str, feedback_dir: Path):
    """→ (gate, dropped{base: 行}, live_by_id{base: [(shape, v)]}, live_by_u{u: [(shape, v)]})；册 yaml 没写 source_rev → None。"""
    events = Path(feedback_dir) / "events"
    gate = RevGate(sibling_books_dir(events))
    if gate.rev(book) is None:
        return None
    live_ids: dict[str, list] = {}
    live_u: dict[int, list] = {}
    dropped: dict[str, dict] = {}
    for e in iter_event_dicts(events, gate=False):
        p = e.get("payload") or {}
        if p.get("level") != "human":
            continue
        t = e.get("target") or {}
        key = str(t.get("key") or "")
        if (_book_page(t)[0] or "") != book and key.split(":", 1)[0] != book:
            continue
        base, u = _base(str(e.get("id") or "")), _u(e)
        if gate.admits_dict(e):
            live_ids.setdefault(base, []).append((p.get("shape"), p.get("v"), e.get("ts")))
            if u is not None:
                live_u.setdefault(u, []).append((p.get("shape"), p.get("v"), e.get("ts")))
        else:
            dropped[base] = {"id": base, "key": key, "kind": p.get("v"), "shape": p.get("shape"), "u": u, "ts": e.get("ts")}
    return gate, dropped, live_ids, live_u


def dropped_rulings(book: str, feedback_dir: Path) -> tuple[list[dict], int]:
    """本册被闸丢掉的人裁分两类 → `(悬空清单, 有顶替的条数)`。

    有顶替：同一事件（去 `~` 后缀）或同一 u 另有过闸人裁，只记数。悬空：一条都没有，逐条列 `{id, key, kind, shape, u}`
    （按格号排；`kind` 取 `payload.v`，切坏、非字标记没有字）。册 yaml 没写 `source_rev`（不设闸）→ `([], 0)`。
    「顶替行的字与被丢人裁不同」仍算有顶替（老口径）；要单列见 `dropped_rulings_split`。"""
    sc = _scan(book, feedback_dir)
    if sc is None:
        return [], 0
    _, dropped, live_ids, live_u = sc
    dangling = sorted((d for b, d in dropped.items() if b not in live_ids and d["u"] not in live_u),
                      key=lambda d: d["key"])
    return dangling, len(dropped) - len(dangling)


def _older_than_all_known(ts, live_ts) -> bool:
    """被丢人裁的 ts 严格早于顶替行里最晚的一条才算「被后票正常改掉」；任一时间缺失／同时／更晚＝不能证明是后票改的，按冲突算。
    事件 ts 是 ISO `YYYY-MM-DDTHH:MM:SSZ`，同格式字符串可直接比大小。"""
    known = [t for t in live_ts if isinstance(t, str) and t]
    return bool(isinstance(ts, str) and ts and known and ts < max(known))


#: 带「裁定」的种类：有字的 confirm，和用户在格上明确选的「无字」类（图片格 figure、无法识别 unrec、非字 not_a_char、破损 damaged）。
#: 这些被丢了没人顶＝点了没生效，STRICT 要拦；顶替行成了有字（或字不同）也要报。其余（切线 cutline、多切 seg_defect、skip、collate、
#: 页级 verdict 等）是切分意见，换图源后旧切线、旧字框作废是正常的，只提示不拦（CV0 12-24 ④；CV2）。
RULING_KINDS = frozenset({"confirm", "figure", "unrec", "not_a_char", "damaged"})


def is_ruling(d: dict) -> bool:
    """被丢事件是不是「裁定」（见 `RULING_KINDS`）：confirm 必须带字；无字类只认格级（格键 4 段）。页级事件（cutline 等）不是。"""
    k = d.get("kind")
    if k == "confirm":
        return bool(d.get("shape"))
    return k in RULING_KINDS and len(str(d.get("key") or "").removeprefix("v2:").split(":")) == 4


def _held_u(book: str, books_dir) -> frozenset:
    """册 yaml 的 `source_rev_held_u`：书线确认「有意挡住、不落人裁」的 u 名单（殿本變／𠮓 那 14 格），不算丢（CV0 12-24 ②；名单放册层配置，不另开开关）。"""
    try:
        import yaml
        from .book import _book_yaml_path
        d = yaml.safe_load(open(_book_yaml_path(book, books_dir), encoding="utf-8")) or {}
        v = d.get("source_rev_held_u") if isinstance(d, dict) else None
        return frozenset(int(x) for x in (v if isinstance(v, (list, tuple)) else [v] if v is not None else []))
    except Exception:  # noqa: BLE001 —— 读不了＝没有名单
        return frozenset()


def dropped_rulings_split(book: str, feedback_dir: Path) -> tuple[list[dict], list[dict], int]:
    """→ `(悬空, 顶替字不同, 顶替字相同条数)`（CV2 12-24，GM2 1735cc15 的补充；CV4 加时间比较，CV0 加册名单／裁定种类）。

    顶替行＝同事件（去 `~` 后缀）**或**同 u 的过闸人裁（两处的行合起来比，不是命中一处就不看另一处）。顶替字不同＝没有一行与被丢人裁同字
    （同 `payload.v`＋`shape`），且被丢的不比顶替行早（同时、更晚或时间缺失）——后点的票没生效、旧字还顶着，静默放过会丢人裁；
    被丢的若严格早于顶替行（含用户本人更晚的裁定），是后来改票，算正常更新，与引擎「按时间后到覆盖」一致。顶替只认人裁行（level=human）。
    册 yaml `source_rev_held_u` 里的 u 不算（有意挡住）。每条带 `ruling`＝`is_ruling`：STRICT 只拦裁定，非裁定（切分意见）只提示。
    逐条 `{id, key, kind, shape, u, ts, ruling[, live]}`。"""
    sc = _scan(book, feedback_dir)
    if sc is None:
        return [], [], 0
    gate, dropped, live_ids, live_u = sc
    held = _held_u(book, sibling_books_dir(Path(feedback_dir) / "events"))
    dangling, conflict, same = [], [], 0
    for b, d in dropped.items():
        if d["u"] is not None and d["u"] in held:
            continue
        d = {**d, "ruling": is_ruling(d)}
        sub = list(live_ids.get(b) or []) + list(live_u.get(d["u"]) or [])
        if not sub:
            dangling.append(d)
        elif any(s[:2] == (d["shape"], d["kind"]) for s in sub):
            same += 1
        elif _older_than_all_known(d.get("ts"), [s[2] for s in sub]):
            same += 1          # 被丢的是更早的票、后来有人改了字（含用户本人改票）：正常更新，不拦
        else:
            conflict.append({**d, "live": [{"shape": s[0], "kind": s[1], "ts": s[2]} for s in sub[:3]]})
    key = lambda d: d["key"]
    return sorted(dangling, key=key), sorted(conflict, key=key), same
