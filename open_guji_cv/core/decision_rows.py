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
    payload.level 取专列，`level=reader` 且已确认（`confirmed=1`，编辑确认过）当 human，未确认的保持 reader（不算钉）；
    匿名号自己确认自己的票（不在白名单）不算确认，见 `_anon_self_confirmed`。"""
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
    if level == "reader" and _truthy(row.get("confirmed")) and not _anon_self_confirmed(row):
        level = "human"
    if not payload.get("shape") and payload["v"] == "seg_defect" and level == "human":
        # 网站「切坏」读者票把字写在 extra._vote.char、专列 value 为空（脉经 002 册 39 条已确认的 36 条）：带字的切坏也算定了字
        # （同 human_chars 对 seg_defect＋shape 的口径）。只认已确认／人裁级；v 仍是 seg_defect，「切坏」标记不丢、仍进重切清单（CV4 12-22）。
        # 字按 `voters.seg_vote_char` 取（与 manager land-web 同口径）：页面默认给的字不算、本人点选的照落、其余与现字不同的转待审（12-23）
        from .voters import seg_vote_char
        ch = seg_vote_char(extra.get("_vote"), row.get("submitted_by"))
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


def _anon_self_confirmed(row: dict) -> bool:
    """匿名读者票由**投票人自己**确认（`confirmed_by` 与 `submitted_by` 是同一个匿名号）、该号又不在白名单（用户本人号
    `events.is_owner_anon`、`events.U_BIND_ANON_ALLOW`）→ 不算编辑确认，仍按未确认读者票（reader，只当候选不放行）。
    CV0 2026-12-23：全唐文、脉经 59 条 12-19 自确认的匿名票，用户没定过其他匿名票算人裁；manager 读口同口径（GM2）。"""
    by = str(row.get("submitted_by") or "")
    if not by.startswith("anon:"):
        return False
    cb = str(row.get("confirmed_by") or "")
    if not cb:
        return False
    a, b = by[5:], cb[5:] if cb.startswith("anon:") else cb
    if not (a and b and (a.startswith(b) or b.startswith(a))):
        return False
    from .voters import anon_allowed
    return not anon_allowed(by, row.get("batch"))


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


class BadDecisionRow(ValueError):
    """写入前校验不过的决定表行（不放宽校验，坏数据改数据）。"""


def check_decision_row(row: dict) -> None:
    """写 `text_decision` 前的格式校验（CV0 2026-12-23，三史金标 sanshi-gold-1222：信封 `target.slot` 写成 "8a"／"19a"／"7"，
    读回过不了事件校验，后汉书重跑卡在「人裁自检」）。信封 `_ev.target` 的 page／col／slot 必须是整数或空（半格的 a／b 只在格键里）；
    不合格抛 `BadDecisionRow`，不写。"""
    extra = row.get("extra")
    if isinstance(extra, str):
        try:
            extra = json.loads(extra or "{}")
        except ValueError as ex:
            raise BadDecisionRow(f"{row.get('id')}: extra 不是 JSON") from ex
    t = ((extra or {}).get("_ev") or {}).get("target") if isinstance(extra, dict) else None
    if isinstance(t, dict):
        for k in ("page", "col", "slot"):
            v = t.get(k)
            if v is not None and (isinstance(v, bool) or not isinstance(v, int)):
                raise BadDecisionRow(f"{row.get('id')}: _ev.target.{k}={v!r} 必须是整数（半格写在格键里，如 05:21:8:8a → slot 8）")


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


#: 必须有异体对名单才许兜底认名的工作区（中心库 ws id）：殿本有异体对（隱/隠 等，人裁通行字、书文刻形）要靠名单点名不换字。
#: 名单文件不在却要认名＝报错停下，不悄悄放行（CV4 12-22）；别的书没有这类格，没名单照常认。报错只发生在**确有错位名人裁要认**时。
HOLD_REQUIRED_WS = frozenset({"96mid1ogzk"})


class FoldHoldMissing(RuntimeError):
    pass


def _fold_hold() -> dict[str, str] | None:
    """名单里点名的格号 → 截止时间（`before`，ISO；没写给空串＝这格的人裁一律挡）；名单文件不存在给 None（与「文件在、一行没有」的空 dict 区分）。

    名单只挡**点名时已经有的旧票**：`before` 及以前的人裁不读，之后的新票照常生效（名单点的是「那几条旧票不能换字」，不是封死这个格，
    如殿本 98:67:9:21 挂网站待审、用户点完要按结果走；CV4／CV0 12-22）。"""
    try:
        from .workspace import ws_config_dir
        d = ws_config_dir()
        p = d / FOLD_HOLD_FILE if d is not None else None
        if p is None or not p.is_file():
            return None
        out: dict[str, str] = {}
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("cell_key"):
                    out[str(r["cell_key"])] = str(r.get("before") or "")
        return out
    except Exception:  # noqa: BLE001
        return None


def _hold_blocks(hold, key: str, ts) -> bool:
    """这格在名单里、且这条人裁不晚于名单的 `before`（没写 `before` 一律挡）。"""
    if not hold or key not in hold:
        return False
    cut = hold[key]
    return not cut or str(ts or "")[:19] <= cut[:19]


def _hold_required() -> bool:
    try:
        from .workspace import central_marker
        return str((central_marker() or {}).get("ws") or "") in HOLD_REQUIRED_WS
    except Exception:  # noqa: BLE001
        return False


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


_UID_CUR_CACHE: dict[str, tuple[tuple[int, int], dict[int, set[str]]]] = {}


def _ledger_current(feedback_root: str, book: str) -> dict[int, set[str]] | None:
    """身份账**现行版**：每页取最后一条非空 `map`（追加写，后者为准），u → 它现在落的完整格号集合（正常恰一格；多于一格＝账有歧义）；
    没有账给 None。只读，按 (大小, mtime) 缓存。"""
    p = Path(feedback_root) / "uid" / f"{book}.jsonl"
    try:
        st = p.stat()
    except OSError:
        return None
    sig = (st.st_size, st.st_mtime_ns)
    hit = _UID_CUR_CACHE.get(str(p))
    if hit is not None and hit[0] == sig:
        return hit[1]
    last: dict[object, dict] = {}
    with open(p, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r.get("map"), dict) and r["map"]:
                last[r.get("page")] = r["map"]
    out: dict[int, set[str]] = {}
    for mp in last.values():
        for k, u in mp.items():
            if isinstance(u, int) and not isinstance(u, bool):
                out.setdefault(u, set()).add(str(k))
    _UID_CUR_CACHE[str(p)] = (sig, out)
    return out


def _stamp_web_rev(e: dict, stats: dict, root: str) -> None:
    """网站读者票的锚只有 `{u}`、没有页表 `source_rev`，册 yaml 写了 `source_rev`（殿本 4／5）的册里 RevGate 会把它们全丢（66:25:4:7、
    岀→出 四格等，CV0 12-22 实测 228 条：康熙 193、殿本 35）。票里没有投票时的页表 rev（`_vote.ver` 是条目版本，不是 rev），
    换成「身份账」证明页号没错位：按账**现行版**查这个 u 现在落在哪一格，票绑到那一格——
    ①账现行版里查不到这个 u（作废／已删，`rev_u_gone`）或一个 u 落在多格（`rev_u_multi`）→ 不补、不读，按册按原因计数；
    ②u 现行版恰在一格：就是票的格号 → 给锚补上该册当前 `source_rev`，RevGate 照常放行（`rev_stamped`）；
    ③u 已移到别的格 → 跟着 u 走，格号改成现行版那格再放行，不绑回旧格号（`rev_moved`）。没有账也不补（`rev_no_ledger`，照旧不读）。
    顺序：在折册名、名单判断之后（名单点名的旧票早已被挡，不会走到这里）；锚里只补 `source_rev`，不写书名。
    对象：人裁级（含 reader＋confirmed 记 human）、锚有 u 没有 `source_rev` 的决定，**不看有没有 `_vote`**——审页票 `evt_H-web-…` 与 `~u` 迁移行同等对待
    （CV0／CV4 12-22 定）；AI／machine 级、已有 `source_rev` 的、册没写 `source_rev` 的一律不动。`source_rev_compat_exclude_pages`（殿本 01 册 87–129 职名页，旧页表错位改过号）：
    排除页上补锚等于放行，所以只在身份账核过「u 现行版恰在票写的这一格」时才补（`rev_stamped_excluded`）；u 已移走的不跟（`rev_excluded_moved`，要人看）。
    网站票没带 u 的补不了锚，被页表闸丢，按册列格号（`rev_no_u`，不静默）；有 `_ev` 信封的旧事件按设计不采信，不在此列。"""
    pl = e.get("payload") or {}
    if pl.get("level") != "human":
        return
    t = e.get("target") or {}
    anc = t.get("anchor")
    if anc is not None and not isinstance(anc, dict):
        return
    anc = anc or {}
    if anc.get("source_rev") is not None:
        return
    u = anc.get("u")
    key = str(t.get("key") or "")
    if ":" not in key:
        return
    book = key.split(":", 1)[0]
    if not isinstance(u, int) or isinstance(u, bool):
        # 没有 u 的网站票补不了锚（无从证明页号没错位），RevGate 会丢它：不能悄悄丢，按册计数列格号。旧事件（有 `_ev` 信封，换图源前写的）
        # 量太大、本来就按设计不采信，不在此列。
        if str(e.get("id") or "").startswith("cr:") or str(e.get("batch") or "") in ("web-ballot", "web-decision"):
            from .event_files import _book_revs
            try:
                if _book_revs(book)[0] is not None:
                    c = stats.setdefault("rev_no_u", {}).setdefault((book, book), [0, 0, []])
                    c[0] += 1
                    c[1] += 1
                    if len(c[2]) < 20 and key not in c[2]:
                        c[2].append(key)
            except Exception:  # noqa: BLE001
                pass
        return
    from .event_files import _book_revs
    try:
        want, _compat, excl = _book_revs(book)
    except Exception:  # noqa: BLE001
        want, excl = None, frozenset()
    if want is None:
        return

    def count(st: str, extra_key: str | None = None) -> None:
        c = stats.setdefault(st, {}).setdefault((book, book), [0, 0, []])
        c[0] += 1
        c[1] += 1
        if extra_key and len(c[2]) < 20 and extra_key not in c[2]:
            c[2].append(extra_key)

    cur = _ledger_current(root, book)
    if cur is None:
        return count("rev_no_ledger", key)
    cells = cur.get(u)
    if not cells:
        return count("rev_u_gone", key)
    if len(cells) > 1:
        return count("rev_u_multi", key)
    newkey = next(iter(cells))
    excl_hit = False
    if excl:
        pg = {int(m.group(1)) for k in (key, newkey) if (m := re.match(r"^[^:]+:(\d+):", k))}
        excl_hit = bool(pg & excl)
        if excl_hit and newkey != key:
            # 排除页（殿本 01 册 87–129 职名页，旧页表错位改过号）：u 已不在票写的格号上，这里不跟着 u 走（页表错位正是排除的原因），不补、不读，报出来
            return count("rev_excluded_moved", f"{key}→{newkey}")
        # 排除页上 u 恰好还在票写的这一格（账现行版核过）：身份账证明没错位，照常补（ZM 12-22：01:88:6:6b 等 5 格）
    new_t = dict(t)
    new_t["anchor"] = {**anc, "source_rev": want}
    if newkey != key:
        new_t["key"] = newkey
        m = re.match(r"^[^:]+:(\d+):(\d+):(\d+)", newkey)
        if m:
            new_t.update(page=int(m.group(1)), col=int(m.group(2)), slot=int(m.group(3)))
        count("rev_moved", f"{key}→{newkey}")
    else:
        count("rev_stamped_excluded" if excl_hit else "rev_stamped", key)
    e["target"] = new_t


def _event_u(e: dict):
    pl = e.get("payload") or {}
    u = pl.get("u")
    if u is None:
        u = ((e.get("target") or {}).get("anchor") or {}).get("u")
    return int(u) if isinstance(u, int) and not isinstance(u, bool) else None


def _stamp_follows_u(canon: str, cells) -> bool:
    """u 现行版恰落在另一格、且本册 yaml 写了 `source_rev`（殿本）：补锚（`_stamp_web_rev`）会让这票跟着 u 走到现格，折叠不拦它、交给补锚；
    没写 `source_rev` 的册（脉经、康熙、汉书…）没有补锚，票会留在旧格号上，所以照旧不认名。（CV4 cv4-patch-anchor-1222 同款，CV0 摘回 dev）"""
    if not cells or len(cells) != 1:
        return False
    from .event_files import _book_revs
    try:
        return _book_revs(canon)[0] is not None
    except Exception:  # noqa: BLE001
        return False


def _fold_volume_names(e: dict, names, stats: dict, root: str, hold: dict | None = None,
                       twins: frozenset = frozenset(), hold_required: bool = False) -> None:
    """就地把事件 dict 里的册名（`target.book` 与 `target.key` 第一段）按数值认到本册规范名（`volume_alias.fold_volume`）。

    只在读 `text_decision` 的这条路上做，不动表、不进任何 Step 指纹；`target` 先复制再改（原对象是表行缓存里的）。
    **只对人裁认名**（`payload.level == "human"`，网站读者票 reader＋confirmed 已在还原时记 human）：AI／machine／未确认读者票照旧读不到，只计数。
    认名前再核两件事（都不认就原样、计数、列出格号）：①u 与 cell_key 指同一格（身份账里这个 u 从没落在这个格号上＝人裁疑投到邻格，
    汉书 01:37:8:2 例）；②格号不在 `config/volume_fold_hold.jsonl`（人裁字与书文刻形互为异体对，殿本 15 格，不自动换字；只挡 `before` 及以前的旧票，之后的新票照常认；殿本没有该文件就 `FoldHoldMissing` 停下）；③这条不是被 `migrated_from` 指到的旧名行（`migrated_twin`）。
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
        if st == "unknown" and spelling == book and spelling != first and first in names:
            continue    # book 写成书 ID 等（康熙 03 的 36 行用户人裁）：格号首段已是本册规范名，按格号读，不当「册名对不上」报
        ckey = canon + key[len(first):] if spelling == first else key
        if st == "folded":
            if e.get("id") in twins:
                st = "migrated_twin"
            elif not human:
                st = "nonhuman_unfolded"
            elif hold is None and hold_required:
                raise FoldHoldMissing(
                    f"本册要认错位册名的人裁（{spelling}→{canon}，{e.get('id')}），但这个工作区必须有 config/{FOLD_HOLD_FILE}（异体对不换字名单）"
                    "而它不在：先把名单推库／放进 config/ 再跑（不悄悄放行，以免异体对被换成通行字）")
            elif _hold_blocks(hold, ckey, e.get("ts")):
                st = "held"
            else:
                # 靠折叠才读进来的旧册名人裁，只有「带 u、且身份账**现行版**里这个 u 恰好还在这个格号上」才生效（CV0 12-22 定，
                # 脉经 2–6 册 11-18 冷启动 H-cold／H-cpq 的旧格号人裁 22 格指着别的字）；没有 u、u 已不在这个格号（挪到别格／账里没有）、
                # 一个 u 落多格一律不认名（挂待审、计数列格号，人裁记录本身不动）。没有身份账的册无从核对，按原样认名。
                u = _event_u(e)
                if u is None:
                    st = "no_u"
                else:
                    cur = _ledger_current(root, canon)
                    if cur is not None and cur.get(u) != {ckey} and not _stamp_follows_u(canon, cur.get(u)):
                        st = "u_key_mismatch"
        slot = stats.setdefault(st, {})
        k = (spelling, canon) if st in ("folded", "nonhuman_unfolded", "held", "u_key_mismatch", "no_u", "migrated_twin") else spelling
        c = slot.setdefault(k, [0, 0, []])
        c[0] += 1
        c[1] += 1 if lvl == "human" else 0
        if st in ("held", "u_key_mismatch", "no_u") and len(c[2]) < 20 and ckey not in c[2]:
            c[2].append(ckey)
        lg = (root, st, k)
        if lg not in _FOLD_LOGGED:
            _FOLD_LOGGED.add(lg)
            if st == "folded":
                _logger.warning("[册名按数值认] 决定表里册名 %s 按数值认作本册 %s（康熙 003/03 类写票拼写不一致；请写入端改用 books/<名>.yaml 的册名）", spelling, canon)
            elif st == "ambiguous":
                _logger.error("[册名按数值认] 册名 %s 与不止一个册的数值相等，拒认；这些决定读不到（同书两册数值相等要先改册名）", spelling)
            elif st == "migrated_twin":
                _logger.info("[册名按数值认] %s→%s 有旧名行已按 u 迁过（extra.migrated_from.id 指向它，格号是迁前的），不认名；以迁后的行为准", spelling, canon)
            elif st == "u_key_mismatch":
                _logger.warning("[册名按数值认] %s→%s 有人裁的 u 现在不在这个格号上（身份账现行版：挪到别格／账里没有／落多格），不认名、待审", spelling, canon)
            elif st == "no_u":
                _logger.warning("[册名按数值认] %s→%s 有没带 u 的人裁（旧格号，只靠册名认不了哪个字），不认名、待审", spelling, canon)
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
    if isinstance(v, dict) and v.get("choice") == "cut" and not v.get("char"):
        k = str((e.get("target") or {}).get("book") or row.get("book") or "")
        c = stats.setdefault("no_shape", {}).setdefault(k, [0, 0, []])
        c[0] += 1
        c[1] += 1
    if isinstance(v, dict) and v.get("char"):
        # 票上带了字、按 `seg_vote_char` 不算（机器字／与现字不同的默认候选）：这一格留待审，按册记下格号，收尾报告列出来（12-23）
        k = str((e.get("target") or {}).get("book") or row.get("book") or "")
        c = stats.setdefault("seg_char_held", {}).setdefault(k, [0, 0, []])
        c[0] += 1
        c[1] += 1
        key = str((e.get("target") or {}).get("key") or row.get("cell_key") or "")
        if key and key not in c[2]:
            c[2].append(key)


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


def _count_twin(row: dict, names, stats: dict) -> None:
    from .volume_alias import fold_volume
    b = str(row.get("book") or "")
    canon, _st = fold_volume(b, names) if names else (b, "exact")
    c = stats.setdefault("migrated_twin", {}).setdefault((b, canon), [0, 0, []])
    c[0] += 1
    c[1] += 1 if row.get("level") == "human" else 0


def _is_web_ballot(row: dict) -> bool:
    return isinstance(_extra(row).get("_vote"), dict)


def _count_held_ballot(e: dict, stats: dict) -> None:
    t = e.get("target") or {}
    k = str(t.get("key") or "")
    b = str(t.get("book") or k.split(":", 1)[0])
    c = stats.setdefault("held", {}).setdefault((b, b), [0, 0, []])
    c[0] += 1
    c[1] += 1
    if len(c[2]) < 20 and k not in c[2]:
        c[2].append(k)


def stamped_target(ev_target: dict | None, dec_target: dict | None) -> dict | None:
    """同一 id 既在 `events/` 又在 `decisions/`（补收等写过本地事件文件）时，读口以 `events/` 那份为准，但那份没走
    `_stamp_web_rev`：锚里没有 `source_rev`，钉了 `source_rev` 的册会被 RevGate 全丢（康熙 03 #30900：补收批
    H-sheldon-1218-npmiss03 的 7 条人裁，CV0 12-23）。决定那份补过锚（身份账核过 u）就把补的锚、跟 u 改的格号带过去，
    返回新的 target dict；不用补（events/ 那份已有 `source_rev`，或决定那份也没补上）返回 None。只给两个合并读口用。"""
    t = ev_target or {}
    if not isinstance(t, dict) or ((t.get("anchor") or {}).get("source_rev") is not None):
        return None
    dt = dec_target or {}
    rev = (dt.get("anchor") or {}).get("source_rev") if isinstance(dt.get("anchor"), dict) else None
    if rev is None:
        return None
    nt = dict(t)
    nt["anchor"] = {**(t.get("anchor") or {}), "source_rev": rev}
    for k in ("key", "page", "col", "slot"):
        if k in dt:
            nt[k] = dt[k]
    return nt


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
    hold = _fold_hold() if names else {}
    hold_req = bool(names) and _hold_required()
    seen: set[str] = set()
    out: dict[str, list[tuple[Path, dict]]] = {}
    file_rows = [(f, _read_rows(f)) for f in (decision_files(feedback_root) if files is None else files)]
    # 脉经 12-16 按 u 迁名：新行（~mv）的 extra.migrated_from.id 指向旧名行，旧行格号是迁前的（认名会写错格，实测 3:33:12:14 器被盖成抵）：
    # 被指的旧行不认名（migrated_twin，只计数）。
    twins = frozenset(str((_extra(r).get("migrated_from") or {}).get("id") or "") for _, rows in file_rows for r in rows
                      if isinstance(_extra(r).get("migrated_from"), dict)) - {""}
    for f, rows in file_rows:
        for row in rows:
            rid = row.get("id")
            if not rid or rid in seen:
                continue
            seen.add(rid)
            if rid in twins:
                # 已按 u 迁过的旧名行：不读（迁前格号会写错格）。改名前它因册名对不上本来就读不到；若历史行日后被改成规范册名，
                # 不在这里挡就会变成「正常人裁」写到旧格号（Web 12-22 改名方案的风险 1）。
                _count_twin(row, names, stats)
                continue
            e = row_to_event_dict(row)
            _check_target_or_raise(e, f)
            if hold and _is_web_ballot(row) and _hold_blocks(hold, str((e.get("target") or {}).get("key") or ""), e.get("ts")) and (e.get("payload") or {}).get("level") == "human":
                # 名单点名的格：网站读者票即使册名已是规范名（历史行改名后）也不读，保刻形（名单只在认名时查会在改名后失效）
                _count_held_ballot(e, stats)
                continue
            _count_no_shape(e, row, stats)
            if names:
                _fold_volume_names(e, names, stats, root, hold, twins, hold_req)
            _stamp_web_rev(e, stats, root)
            out.setdefault(e["batch"], []).append((f, e))
    for v in out.values():
        v.sort(key=lambda fe: (fe[1].get("seq") or 0, fe[1]["id"]))
    return out


def _check_target_or_raise(e: dict, path: Path) -> None:
    """读回的决定行格位（target.page／col／slot）不是整数（"8a" 之类）→ 先报**事件号、文件名、行号**再抛，不等 `Event` 校验只报字段错
    （CV0 2026-12-23，后汉书 sanshi-gold-1222）。校验口径与 `EventTarget`（int 或空，纯数字字符串照旧放过）一致，不放宽也不收紧。"""
    t = e.get("target") or {}
    bad = [k for k in ("page", "col", "slot") if t.get(k) is not None and not isinstance(t.get(k), int)
           and not (isinstance(t.get(k), str) and t[k].strip().lstrip("+-").isdigit())]
    if not bad:
        return
    eid = e.get("id")
    line = None
    try:
        with open(path, encoding="utf-8") as fh:
            for i, ln in enumerate(fh, 1):
                if eid and f'"{eid}"' in ln:
                    line = i
                    break
    except OSError:
        pass
    raise ValueError(f"决定行格位不是整数：事件 {eid}，文件 {path}" + (f" 第 {line} 行" if line else "")
                     + "：" + "、".join(f"target.{k}={t[k]!r}" for k in bad) + "（半格写在格键里，slot 只写整数）")


def decision_events_by_file_name(feedback_root: Path, files: list[Path] | None = None) -> dict[str, list[tuple[Path, dict]]]:
    """同 `decision_events_by_batch`，但键是这批在 `events/` 里本该有的文件名（`<safe_batch>.jsonl`），
    给按文件名顺序逐批并读用（`core.event_files.iter_event_records`、`EventLog.batches`）。"""
    out: dict[str, list[tuple[Path, dict]]] = {}
    for b, evs in decision_events_by_batch(feedback_root, files).items():
        out.setdefault(safe_batch_name(b) + ".jsonl", []).extend(evs)
    return out
