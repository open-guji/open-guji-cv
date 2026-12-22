"""单字决定（中心库 `text_decision` 表）的本地落盘格式，与人裁事件（`Event` 信封）之间的互转。

## 为什么（2026-12-12，Sheldon 定；CV0 改法见 ai-team `domain/CV/CV0/text_decision切换-cv侧清点与改法-1212.md`）

`events` 里 `kind=confirm` 的单字决定搬到中心库新表 `text_decision`，不双写、一次切。cv 所有读人裁的地方
（`feedback.events.EventLog`、`core.event_files`）都按 `Event` 信封读，口径函数（`event_level`、`is_user_ruling`、
`bindings` 按框／按 u 绑、换图源 `RevGate`）要用信封里的 actor、seq、target.anchor 等字段。所以：

- `guji db pull` 把表行原样落成 `<feedback>/decisions/<book>.jsonl`（一行一条表行）；
- 读的时候在这里把表行还原成事件 dict，并进原来的事件流——读者一个字不用改；
- 本地新写的 confirm 不再进 `events/`，写成表行放 `<feedback>/decisions/pending/<batch>.jsonl`，
  由 `guji db push` 交 `/v1/decision/submit`，成功后搬进 `decisions/`。

**无损的前提**：表行 `extra._ev` 存原事件信封 `{actor, seq, reviewer, source_format, target, p}`，`p` 是被搬进
专列的 payload 键（`v shape level by channel note item item_ver`）的**原值**（只放原来就有的）。有 `_ev` 的行还原后
与原事件逐字段相同；没有 `_ev` 的（网站新写的）按专列推一个信封，见 `row_to_event_dict`。

在 core（L1）而不是 feedback（L3）：`core.event_files` 也要并读，L2 的 `groups`、`clustering` 经它读事件。
"""
from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Iterator
from pathlib import Path

#: 本地落盘目录（相对 `<feedback>`）：`decisions/<book>.jsonl` 是从中心库拉下来的；`decisions/pending/<batch>.jsonl` 是本地新写、还没推的。
DECISIONS_DIRNAME = "decisions"
PENDING_DIRNAME = "pending"

#: 进 `text_decision` 的事件：`kind=confirm`（所有单位；存量全是 cell）。其余种类照旧在 `events/`。
DECISION_EVENT_KIND = "confirm"

#: 被搬进专列的 payload 键：表列名 ← payload 键。
_MOVED = {"kind": "v", "value": "shape", "level": "level", "submitted_by": "by", "source": "channel",
          "note": "note", "item": "item", "item_ver": "item_ver"}
_MOVED_KEYS = tuple(_MOVED.values())

_SEQ_RE = re.compile(r"_(\d+)(?:~[^_]*)?$")


def decisions_dir(feedback_root: Path) -> Path:
    return Path(feedback_root) / DECISIONS_DIRNAME


def pending_dir(feedback_root: Path) -> Path:
    return decisions_dir(feedback_root) / PENDING_DIRNAME


_BAD_IN_NAME = ':*?"<>|/\\\x00'


def safe_batch_name(batch: str) -> str:
    """批次名 → 文件名（同 `feedback.events.EventLog.safe_batch_name`，那边调这里）。"""
    out = "".join("-" if c in _BAD_IN_NAME else c for c in batch)
    return out.strip(". ") or "batch"


def is_decision_event(e) -> bool:
    """事件（`Event` 或 dict）该不该进 `text_decision`。"""
    k = e.get("kind") if isinstance(e, dict) else getattr(e, "kind", None)
    return k == DECISION_EVENT_KIND


def _seq_from_id(eid: str) -> int:
    m = _SEQ_RE.search(eid or "")
    return int(m.group(1)) if m else 0


def _extra(row: dict) -> dict:
    x = row.get("extra")
    if isinstance(x, str):
        try:
            x = json.loads(x or "{}")
        except ValueError:
            x = {}
    return dict(x or {})


def row_to_event_dict(row: dict) -> dict:
    """一行 `text_decision` → 事件 dict（`Event.model_validate` 能直接吃）。

    有 `extra._ev` 的：信封原样还原，payload＝extra 去掉 `_ev` ∪ `_ev.p`。
    没有的（网站经 `/v1/decision/submit` 新写的）：actor=user（会员／匿名）或 model／script 按 `submitted_by` 推不出时记 user；
    payload.level 取专列，`level=reader` 且已确认（`confirmed=1`，编辑确认过）当 human，未确认的保持 reader（不算钉）。"""
    extra = _extra(row)
    ev = extra.pop("_ev", None)
    eid = str(row["id"])
    if isinstance(ev, dict):
        # p 原样还原（D1 回填 12-13 起 _ev 全取 events.raw：原来就是 null 的键才是 null，原来没有的键不出现）
        payload = {**extra, **(ev.get("p") or {})}
        target = ev.get("target") or {}
        if extra.get("migrated_from") and row.get("cell_key"):
            # 按 u 迁册名／迁格的行（`~mv`，MJ 12-16）：只改了表的 book／cell_key 专列，信封 `_ev.target` 还是旧册名旧格号，
            # 读口照信封还原就会被 `human_chars` 的册前缀（`key.startswith("2:")`）筛掉——脉经 2:72:11:19 人裁穀 因此一直没生效
            # （CV4 12-17，64 行中 48 条人裁）。迁过的行以专列为准；没迁的行信封原样。
            target = {**target, "key": str(row["cell_key"])}
            if row.get("book"):
                target["book"] = str(row["book"])
            m = re.match(r"^[^:]+:(\d+):(\d+):(\d+)$", target["key"])
            if m:
                target.update(page=int(m.group(1)), col=int(m.group(2)), slot=int(m.group(3)))
        out = {"id": eid, "ts": row.get("ts") or "", "batch": row.get("batch") or "",
               "seq": int(ev["seq"]) if ev.get("seq") is not None else _seq_from_id(eid),
               "kind": DECISION_EVENT_KIND, "target": target, "payload": payload}
        for k in ("actor", "reviewer", "source_format"):
            if k in ev:
                out[k] = ev[k]
        return out
    payload = dict(extra)
    payload["v"] = row.get("kind") or "confirm"
    if row.get("value"):
        payload["shape"] = row["value"]
    level = row.get("level")
    if level == "reader" and _truthy(row.get("confirmed")):
        level = "human"
    if not payload.get("shape") and payload["v"] == "seg_defect" and level == "human":
        # 网站「切坏」读者票把字写在 extra._vote.char、专列 value 为空（脉经 002 册 39 条已确认的 36 条）：带字的切坏也算定了字
        # （同 human_chars 对 seg_defect＋shape 的口径）。只认已确认／人裁级；v 仍是 seg_defect，「切坏」标记不丢、仍进重切清单（CV4 12-22）。
        ch = str(((extra.get("_vote") or {}) if isinstance(extra.get("_vote"), dict) else {}).get("char") or "")
        if ch:
            payload["shape"] = ch
    if level:
        payload["level"] = level
    if row.get("submitted_by"):
        payload["by"] = row["submitted_by"]
    if row.get("source"):
        payload["channel"] = row["source"]
    if row.get("note"):
        payload["note"] = row["note"]
    if row.get("item") is not None:
        payload["item"] = row["item"]
        if row.get("item_ver") is not None:
            payload["item_ver"] = row["item_ver"]
    if row.get("u") is not None:
        payload.setdefault("u", int(row["u"]))
    anchor = {"u": int(row["u"])} if row.get("u") is not None else None
    target = {"step": "web", "unit": row.get("unit") or "cell", "key": row.get("cell_key") or "",
              "book": row.get("book") or None, "anchor": anchor}
    by = str(row.get("submitted_by") or "")
    actor = "model" if level == "ai" and not by.startswith(("member:", "anon:")) else "user"
    return {"id": eid, "ts": row.get("ts") or "", "batch": row.get("batch") or "web-decision",
            "seq": _seq_from_id(eid), "actor": actor, "kind": DECISION_EVENT_KIND, "target": target,
            "payload": payload}


def _truthy(v) -> bool:
    return v is True or v == 1 or v == "1"


_log = logging.getLogger(__name__)


def _row_book(tbook, key: str, eid=None) -> str:
    """表行 `book` 列：格键带冒号时取键首段（册），与 `cell_key` 一致（Worker 校验 book＝cellKey 首段，Web PR guji-workspace-data#261）。
    事件里的 `target.book` 不一样（控制台／脚本有时填成书 ID，康熙 988mhdsvsz 36 条）就打一行提示，不悄悄换；`_ev.target` 照旧存原值，读回不变。
    键不带冒号（卡片 id 等）才用 `target.book`。"""
    head = key.split(":", 1)[0] if ":" in key else ""
    if head:
        if tbook and str(tbook) != head:
            _log.warning("decision_rows: %s 的 target.book=%r 与格键首段 %r 不一致，表行 book 取键首段", eid, tbook, head)
        return head
    return str(tbook or "")


def event_dict_to_row(e: dict, ws: str) -> dict:
    """事件 dict → `text_decision` 表行（本地 pending 与 `/v1/decision/submit` 都用这一份）。信封原样进 `extra._ev`。"""
    p = dict(e.get("payload") or {})
    t = dict(e.get("target") or {})
    moved = {k: p.pop(k) for k in _MOVED_KEYS if k in p}
    anchor = t.get("anchor") or {}
    u = anchor.get("u") if isinstance(anchor.get("u"), int) and not isinstance(anchor.get("u"), bool) else None
    if u is None and isinstance(p.get("u"), int) and not isinstance(p.get("u"), bool):
        u = p["u"]
    key = t.get("key") or ""
    book = _row_book(t.get("book"), key, e.get("id"))
    env = {k: e[k] for k in ("actor", "seq", "reviewer", "source_format") if k in e}   # 原来没有的键不补（读者按 .get 读，补 None 也会让 dict 比对不同）
    env.update(target=t, p=moved)
    return {
        "ws": ws, "id": e["id"], "book": str(book), "unit": t.get("unit") or "cell", "u": u, "u2": None,
        "cell_key": key or None, "sub": None, "kind": moved.get("v") or "unknown",
        "value": moved.get("shape") or "", "item": moved.get("item"), "item_ver": moved.get("item_ver"),
        "level": moved.get("level") or "", "submitted_by": moved.get("by") or e.get("reviewer") or e.get("actor") or "",
        "source": moved.get("channel") or "", "batch": e.get("batch") or "", "ts": e.get("ts") or "",
        "note": moved.get("note") or "", "extra": {**p, "_ev": env},
    }


# ── 本地文件读 ───────────────────────────────────────────────────────

_FILE_CACHE: dict[str, tuple[tuple[int, int], list[dict]]] = {}


def _read_rows(path: Path) -> list[dict]:
    """读一个 decisions jsonl（表行），按 (大小, mtime_ns) 缓存。坏行跳过。"""
    try:
        st = path.stat()
    except FileNotFoundError:
        return []
    sig = (st.st_size, st.st_mtime_ns)
    hit = _FILE_CACHE.get(str(path))
    if hit is not None and hit[0] == sig:
        return hit[1]
    rows: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    _FILE_CACHE[str(path)] = (sig, rows)
    return rows


def _sorted_jsonl(d: Path) -> list[Path]:
    """目录下的 *.jsonl，按 pathlib 的比较顺序排（同一目录里就是按规范化后的文件名比：POSIX 原样、Windows 小写）。

    2026-12-17 提速（GM2 报殿本收单慢）：原先 `sorted(d.glob(...))` 按 Path 对象比，每次比较都要在 Python 层拆路径，
    99 个文件每调一次约 1300 次 `__lt__`，一次收单调上万次。改成按字符串键排，顺序与原先相同。"""
    return sorted(d.glob("*.jsonl"), key=lambda p: os.path.normcase(p.name))


def decision_files(feedback_root: Path) -> list[Path]:
    """拉下来的在前、本地 pending 在后（同 id 后者不覆盖前者：已推的以中心库为准）。"""
    d = decisions_dir(feedback_root)
    if not d.is_dir():
        return []
    out = _sorted_jsonl(d)
    pd = d / PENDING_DIRNAME
    if pd.is_dir():
        out += _sorted_jsonl(pd)
    return out


def _sig_dir(d: str) -> list[tuple[str, int, int]]:
    try:
        it = os.scandir(d)
    except (FileNotFoundError, NotADirectoryError):
        return []
    with it:
        ents = [e for e in it if e.name.endswith(".jsonl") and e.is_file()]
    ents.sort(key=lambda e: os.path.normcase(e.name))
    out = []
    for e in ents:
        st = e.stat()
        out.append((e.path, st.st_size, st.st_mtime_ns))
    return out


def decision_files_sig(feedback_root: Path) -> tuple[tuple[str, int, int], ...]:
    """`decision_files` 各文件的 (路径, 大小, mtime_ns)，同序。读口每批都要核一次决定文件变没变（殿本一次收单上万次），
    用 os.scandir 直接拿文件名，不为每个文件建 Path 对象（2026-12-17）。"""
    d = os.fspath(decisions_dir(feedback_root))
    if not os.path.isdir(d):
        return ()
    return tuple(_sig_dir(d) + _sig_dir(os.path.join(d, PENDING_DIRNAME)))


#: 册名按数值认的统计（2026-12-22，康熙 003/03、殿本 001/01 网站读者票写错位册名，cv 按册前缀读不到）。
#: {feedback 根: {状态: {键: [总条数, 人裁条数, [前几个格号]]}}}；状态：folded（旧拼写→规范名，键 (旧拼写, 规范名)）、
#: nonhuman_unfolded（非人裁级：AI／machine／未确认读者票，不认名，只计数）、ambiguous（数值重名拒认）、unknown（没有对应册）、
#: held（`config/volume_fold_hold.jsonl` 里点名的格：异体对等，不自动换字）、u_key_mismatch（u 与 cell_key 指向不同格：不认名、挂待审）。
_FOLD_STATS: dict[str, dict[str, dict]] = {}
_FOLD_LOGGED: set[tuple] = set()
_logger = logging.getLogger(__name__)

#: 不认名的格（规范格号，一行一格 `{"cell_key": "13:97:7:14a", "reason": "..."}`）：人裁字与书文刻形互为异体对时兜底不自动换字（CV4 12-22）。
FOLD_HOLD_FILE = "volume_fold_hold.jsonl"
_UID_CACHE: dict[str, tuple[tuple[int, int], dict[int, set[str]]]] = {}


#: 异体对守卫（由 steps 层登记，core 不 import groups）：`fn(字) -> bool`，字属于已登记异体组（registry `variant` 组）就返回 True。
#: 兜底认名遇到人裁字属登记异体组时，**即使 `volume_fold_hold.jsonl` 没推到／漏拷也默认不换**，只计数列出待核（CV4 12-22；
#: 名单只作补充）。没登记（纯 core 用法、测试）时不守卫。宁可多拦：被拦的格维持现状（没读到），不会悄悄换成通行字。
_VARIANT_GUARD = None


def register_variant_guard(fn) -> None:
    global _VARIANT_GUARD
    _VARIANT_GUARD = fn


def _fold_hold() -> frozenset[str]:
    try:
        from .workspace import ws_config_dir
        d = ws_config_dir()
        p = d / FOLD_HOLD_FILE if d is not None else None
        if p is None or not p.is_file():
            return frozenset()
        out = set()
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    k = json.loads(line).get("cell_key")
                except ValueError:
                    continue
                if k:
                    out.add(str(k))
        return frozenset(out)
    except Exception:  # noqa: BLE001
        return frozenset()


def _ledger_keys(feedback_root: str, book: str) -> dict[int, set[str]] | None:
    """身份账 `<feedback>/uid/<册>.jsonl` 里每个 u 曾落在哪些完整格号上（所有历史切分状态的并集）；没有账给 None。只读，按 (大小, mtime) 缓存。"""
    p = Path(feedback_root) / "uid" / f"{book}.jsonl"
    try:
        st = p.stat()
    except OSError:
        return None
    sig = (st.st_size, st.st_mtime_ns)
    hit = _UID_CACHE.get(str(p))
    if hit is not None and hit[0] == sig:
        return hit[1]
    out: dict[int, set[str]] = {}
    with open(p, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                mp = json.loads(line).get("map")
            except ValueError:
                continue
            if isinstance(mp, dict):
                for k, u in mp.items():
                    if isinstance(u, int) and not isinstance(u, bool):
                        out.setdefault(u, set()).add(str(k))
    _UID_CACHE[str(p)] = (sig, out)
    return out


def _is_variant_shape(e: dict) -> bool:
    ch = str((e.get("payload") or {}).get("shape") or "")
    if len(ch) < 1 or _VARIANT_GUARD is None:
        return False
    try:
        return bool(_VARIANT_GUARD(ch))
    except Exception:  # noqa: BLE001
        return False


def _event_u(e: dict):
    pl = e.get("payload") or {}
    u = pl.get("u")
    if u is None:
        u = ((e.get("target") or {}).get("anchor") or {}).get("u")
    return int(u) if isinstance(u, int) and not isinstance(u, bool) else None


def _fold_volume_names(e: dict, names, stats: dict, root: str, hold: frozenset = frozenset()) -> None:
    """就地把事件 dict 里的册名（`target.book` 与 `target.key` 第一段）按数值认到本册规范名（`volume_alias.fold_volume`）。

    只在读 `text_decision` 的这条路上做，不动表、不进任何 Step 指纹；`target` 先复制再改（原对象是表行缓存里的）。
    **只对人裁认名**（`payload.level == "human"`，网站读者票 reader＋confirmed 已在还原时记 human）：AI／machine／未确认读者票照旧读不到，只计数。
    认名前再核两件事（都不认就原样、计数、列出格号）：①u 与 cell_key 指同一格（身份账里这个 u 从没落在这个格号上＝人裁疑投到邻格，
    汉书 01:37:8:2 例）；②格号不在 `config/volume_fold_hold.jsonl`（人裁字与书文刻形互为异体对，殿本 14 格，不自动换字）。
    认到旧拼写：一册一行日志＋计数（不静默）；同书数值相等的册不止一个（ambiguous）拒认并 error；没有对应册的（unknown）只计数。"""
    from .volume_alias import fold_volume
    t = e.get("target") or {}
    key = str(t.get("key") or "")
    first = key.split(":", 1)[0] if ":" in key else ""
    book = str(t.get("book") or "")
    lvl = (e.get("payload") or {}).get("level")
    human = lvl == "human"
    new = dict(t)
    changed = False
    for spelling in {book, first} - {""}:
        canon, st = fold_volume(spelling, names)
        if st == "exact":
            continue
        ckey = canon + key[len(first):] if spelling == first else key
        if st == "folded":
            if not human:
                st = "nonhuman_unfolded"
            elif ckey in hold:
                st = "held"
            elif _is_variant_shape(e):
                st = "held"
            else:
                u = _event_u(e)
                lk = _ledger_keys(root, canon) if u is not None else None
                if lk is not None and u in lk and ckey not in lk[u]:
                    st = "u_key_mismatch"
        slot = stats.setdefault(st, {})
        k = (spelling, canon) if st in ("folded", "nonhuman_unfolded", "held", "u_key_mismatch") else spelling
        c = slot.setdefault(k, [0, 0, []])
        c[0] += 1
        c[1] += 1 if lvl == "human" else 0
        if st in ("held", "u_key_mismatch") and len(c[2]) < 20 and ckey not in c[2]:
            c[2].append(ckey)
        lg = (root, st, k)
        if lg not in _FOLD_LOGGED:
            _FOLD_LOGGED.add(lg)
            if st == "folded":
                _logger.warning("[册名按数值认] 决定表里册名 %s 按数值认作本册 %s（康熙 003/03 类写票拼写不一致；请写入端改用 books/<名>.yaml 的册名）", spelling, canon)
            elif st == "ambiguous":
                _logger.error("[册名按数值认] 册名 %s 与不止一个册的数值相等，拒认；这些决定读不到（同书两册数值相等要先改册名）", spelling)
            elif st == "u_key_mismatch":
                _logger.warning("[册名按数值认] %s→%s 有人裁的 u 与 cell_key 不是同一格（身份账里这个 u 从没落在这个格号上），不认名、待审", spelling, canon)
        if st == "folded":
            if spelling == book:
                new["book"] = canon
                changed = True
            if spelling == first:
                new["key"] = ckey
                changed = True
    if changed:
        e["target"] = new


def _count_no_shape(e: dict, row: dict, stats: dict) -> None:
    """「读到了没能用」：已确认的「切坏」读者票（`_vote.choice == "cut"`）却取不到字（value 空、`_vote.char` 也空）→ 按册计数，不静默。"""
    pl = e.get("payload") or {}
    if pl.get("v") != "seg_defect" or pl.get("level") != "human" or pl.get("shape"):
        return
    v = _extra(row).get("_vote")
    if isinstance(v, dict) and v.get("choice") == "cut":
        k = str((e.get("target") or {}).get("book") or row.get("book") or "")
        c = stats.setdefault("no_shape", {}).setdefault(k, [0, 0, []])
        c[0] += 1
        c[1] += 1


def volume_fold_report(feedback_root: Path | None = None) -> dict:
    """本进程读决定表时按数值认册名／拒认／没对应册的统计（给收尾报告用）；`feedback_root` 缺省合并全部根。"""
    roots = [str(feedback_root)] if feedback_root is not None else list(_FOLD_STATS)
    out: dict[str, dict] = {}
    for r in roots:
        for st, d in (_FOLD_STATS.get(r) or {}).items():
            for k, c in d.items():
                o = out.setdefault(st, {}).setdefault(k, [0, 0, []])
                o[0] += c[0]
                o[1] += c[1]
                o[2] += [x for x in c[2] if x not in o[2]]
    return out


def decision_events_by_batch(feedback_root: Path, files: list[Path] | None = None) -> dict[str, list[tuple[Path, dict]]]:
    """本地全部决定还原成事件 dict，按批次分组（批内按 seq 升序）；同 id 只留第一条。
    `files`：调用方已取好的 `decision_files(feedback_root)`，省得再扫一遍目录。

    读时把纯数字册名按数值认到本册规范名（`_fold_volume_names`；没有册 yaml 目录时不动）。同 id 去重在认名之前，
    迁移改名后同一条票不会读两遍。"""
    from .volume_alias import volume_names
    try:
        names = volume_names()
    except Exception:  # noqa: BLE001 —— 读不到册名表就不认，不拦读决定
        names = ()
    root = str(feedback_root)
    stats = _FOLD_STATS[root] = {}
    hold = _fold_hold() if names else frozenset()
    seen: set[str] = set()
    out: dict[str, list[tuple[Path, dict]]] = {}
    for f in (decision_files(feedback_root) if files is None else files):
        for row in _read_rows(f):
            rid = row.get("id")
            if not rid or rid in seen:
                continue
            seen.add(rid)
            e = row_to_event_dict(row)
            _count_no_shape(e, row, stats)
            if names:
                _fold_volume_names(e, names, stats, root, hold)
            out.setdefault(e["batch"], []).append((f, e))
    for v in out.values():
        v.sort(key=lambda fe: (fe[1].get("seq") or 0, fe[1]["id"]))
    return out


def decision_events_by_file_name(feedback_root: Path, files: list[Path] | None = None) -> dict[str, list[tuple[Path, dict]]]:
    """同 `decision_events_by_batch`，但键是这批在 `events/` 里本该有的文件名（`<safe_batch>.jsonl`），
    给按文件名顺序逐批并读用（`core.event_files.iter_event_records`、`EventLog.batches`）。"""
    out: dict[str, list[tuple[Path, dict]]] = {}
    for b, evs in decision_events_by_batch(feedback_root, files).items():
        out.setdefault(safe_batch_name(b) + ".jsonl", []).extend(evs)
    return out
