"""char_decide（seed_admit）被判「新鲜」跳过时的裁定警告（登记进 `core/stale_hooks.register_warn`，导入本模块时登记）。

裁决数据不进 seed_admit 指纹（见 `SeedAdmitStep.code_deps` 里 lookup／bindings 那段注释），新写一条定字裁定后，
`--from char_decide` 重放这一页仍判「新鲜」跳过、产物与旧包逐字节相同（康熙 03 p12，任务 #29125）。这里在跳过处补一道**只警告**：
本页有晚于产物写入时间、而产物里还没吃进的定字裁定，就报出来，提示要 `--force`。不动指纹、不改产物、不判过期；
不进 `code_deps`（改它不动指纹）。

**警告行文案是接口**：manager 按日志行解析（行首「[stale_rulings] <步> p<页>:」、「晚于这页产物」、「另有 N 条…未判」、「读裁定失败，本册警告不可用」，
文案在 `core/engine._warn_skipped` 与本模块 `_rulings_by_page`），改前先通知 GM2；测试锁了原文。由 engine 经 `core.stale_hooks` 回调，core 不 import 本模块。

判「真没吃进」不只比时间：事件晚于产物时间之后，再看产物里该格的现状——
定字（confirm／seg_defect 带字）：产物该格已放行且字相同＝吃进了；图形／非字／破损／无法识别：产物该格未放行（带 excluded 等）＝吃进了。
产物里找不到这个格号（格号变过、按 u 绑的）判不了，不报。只看本机已有的裁定：没 `guji db pull` 的看不到。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..core import stale_hooks
from ..core.spec import page_key

#: 事件 ts 与产物 ts 的时钟余量（秒）：产物可能是别的机器算的（任务单铺的底包），事件 ts 是网站／脚本写的 UTC。
#: 余量取「偏向多报」（事件比产物晚过这个差之内也算候选），再靠内容比对筛掉已吃进的。
SKEW_S = 120.0

_log = logging.getLogger(__name__)

_NEG = ("figure", "unrec", "not_a_char", "damaged")
_POS = ("confirm", "seg_defect")


def _epoch(ts) -> float | None:
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def _same_char(a, b, book=None) -> bool:
    """产物字与裁定字算不算同一个字，只认三种：①字相同；②兼容字折叠后相同（`human_chars` 同口径 `fold_compat`）；
    ③本书码位表（`Book.codepoint_equal`）统一到同一码位（没配 codepoints 时恒等）。
    **不用 `variants.are_variants`**：它任一来源收录就算，约一半是异义对（滎熒、氾汜、弟第），
    「裁定嵗、产物是歲」恰是没吃进的情形，不能当吃进。宁可多报。"""
    if not a or not b:
        return False
    a, b = str(a), str(b)
    if a == b:
        return True
    try:
        from ..utils.cjk_compat import fold_compat
        if fold_compat(a) == fold_compat(b):
            return True
    except Exception:  # noqa: BLE001
        pass
    eq = getattr(book, "codepoint_equal", None)
    try:
        return bool(eq(a, b)) if eq is not None else False
    except Exception:  # noqa: BLE001
        return False


def _rulings_by_page(engine) -> dict[int, list[dict]]:
    """本册全部定字类裁定（人裁或已放行的 AI 钉），按页分。一次跑批内按引擎缓存（读 events/ 与 decisions/ 两路：`EventLog` 的缓存读口）。"""
    cache = getattr(engine, "_ruling_warn_cache", None)
    if cache is not None:
        return cache
    out: dict[int, list[dict]] = {}
    try:
        from ..feedback.events import EventLog, counts_as_pin, iter_events_readonly
        log = EventLog()
        dec = getattr(log, "decisions_dir", None)
        if not log.events_dir.is_dir() and not (dec is not None and dec.is_dir()):
            engine._ruling_warn_cache = out
            return out                               # 没有事件目录：不报错（那是 human_chars 的事），只是没得警告
        pre = f"{engine.book.id}:"
        for e in iter_events_readonly(log):
            if e.kind != "confirm" or e.target.unit != "cell" or not str(e.target.key).startswith(pre):
                continue
            p = e.payload or {}
            v = p.get("v")
            if v not in _NEG and not (v in _POS and p.get("shape")):
                continue
            if not counts_as_pin(e):
                continue
            parts = str(e.target.key).split(":")
            try:
                pg = int(parts[1])
            except (IndexError, ValueError):
                continue
            t = _epoch(e.ts)
            if t is None:
                continue
            out.setdefault(pg, []).append({"key": e.target.key, "ts": e.ts, "epoch": t, "v": v,
                                           "shape": p.get("shape") if v in _POS else None, "event": e.id})
    except Exception as ex:  # noqa: BLE001 —— 读不了事件只是少一道警告，但要留痕（一册只打一次）
        out = {}
        _log.warning("[stale_rulings] 读裁定失败，本册警告不可用：%s", type(ex).__name__)
    engine._ruling_warn_cache = out
    return out


def _recs(raw: dict) -> dict[str, dict]:
    """产物页里的格记录 {格号: rec}（`{<kind>: {columns: [{chars: [rec…]}]}}`）。"""
    out: dict[str, dict] = {}
    for body in (raw or {}).values():
        if not isinstance(body, dict):
            continue
        for col in body.get("columns") or []:
            for r in col.get("chars") or []:
                if isinstance(r, dict) and r.get("id"):
                    out[str(r["id"])] = r
    return out


def newer_rulings(engine, step, page: int, entry_ts: float) -> list[dict]:
    """本页「晚于产物、产物里还没吃进」的定字类裁定（同格只留最新一条）。

    返回里带 `unjudged: True` 的项＝格号对不上产物的（重切、按 u 绑）、判不了是否吃进的裁定：engine 分开计数，
    警告行写「另有 N 条…未判」；只有未判、没有可判的，也报一行。"""
    byp = _rulings_by_page(engine)
    cand = [r for r in byp.get(page, ()) if r["epoch"] > float(entry_ts) - SKEW_S]
    if not cand:
        return []
    raw = engine.store.read_raw(engine.book.id, step.spec.id, page_key(page))
    recs = _recs(raw)
    latest: dict[str, dict] = {}
    for r in sorted(cand, key=lambda r: (r["epoch"], r["event"])):
        latest[r["key"]] = r
    out = []
    unjudged: list[dict] = []
    for key, r in latest.items():
        rec = recs.get(key)
        if rec is None:
            unjudged.append({"key": key, "ts": r["ts"], "unjudged": True})   # 格号对不上（重切、按 u 绑）：判不了，只计数
            continue
        if r["v"] in _POS:
            taken = bool(rec.get("admit")) and _same_char(rec.get("char"), r["shape"], getattr(engine, "book", None))
        else:
            taken = not rec.get("admit")
        if not taken:
            out.append(r)
    return out + unjudged


stale_hooks.register_warn("char_decide", newer_rulings)
stale_hooks.register_warn("seed_admit", newer_rulings)      # 旧步名


def _in_registered_variant_group(ch: str) -> bool:
    """字属于已登记的异体组（near_registry `variant` 组，或注册字组 kind=variant）。决定表读口兜底认名用它做默认守卫
    （`core.decision_rows.register_variant_guard`）：人裁字是异体组成员就不自动认名（可能是读者按通行字投、书文是刻形）。"""
    from ..groups import near_registry as _nr
    from ..groups.registry import groups_of as _groups_of
    return bool(_nr.load().groups_of(ch, types="variant")) or any(g.kind == "variant" for g in _groups_of(ch))


from ..core import decision_rows as _dr  # noqa: E402

_dr.register_variant_guard(_in_registered_variant_group)
