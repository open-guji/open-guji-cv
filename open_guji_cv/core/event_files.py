"""人裁事件文件（`feedback/events/*.jsonl`）的底层读口，和换图源后的「页表 rev 判据」。

为什么放在 core（GUJI-748 殿本换图源，设计稿 `doc/design/殿本换图源-siku-qiefen-v2.md` §六）：
`groups`、`clustering` 在 L2，不能 import `feedback`（L3）。所以凡是要读人裁事件文件的地方，
`feedback.events.EventLog` 也好、L2 里直接扫文件的也好，都经这里，判据只写一处。

**判据**：册 yaml 写了 `source_rev`（这册已换图源）时，指向这册某一页的事件，锚里的
`anchor.source_rev` 必须等于它才采信。没有这个字段、或不相等的，一律不采信，不看 ts。
原因是换源后页号重编，旧页号的事件会落到新页的同号格上；还开着旧页面的控制台写出来的事件，
ts 是新的，页号却是旧的。迁移事件锚里写的是新 rev，照常采信。

**兼容 rev**（2026-12-02，CV0 定；殿本 rev3→4→5 页号、列、格恒等）：册 yaml 可另写 `source_rev_compat: [3, 4]`，
锚里 rev 落在 `{source_rev} ∪ source_rev_compat` 里的都采信。只给「换 rev 但页表编号没变」的册用（由书线查证后写）；
缺省没有这个字段＝行为不变。锚里没有 rev 的事件照旧不采信（旧页号真重编过的，只能靠 `rekey-cells`／`source_rebase` 迁移）。
另可写 `source_rev_compat_exclude_pages: ["87-129", 140]`（页号或「起-止」闭区间）：这些页上只认 `source_rev` 本身、不认兼容 rev
（殿本 01 册 87–129 页旧人裁曾错位改号，CV0 12-02 定排除）。

不受判据管的：
- 没切的册（yaml 没有 `source_rev`）：行为不变；
- 不指向页的事件（`unit=book` 之类，key 里没有页号）；
- `glyph_audit`：按字形库实例 id 寻址，换源时由 `guji rekey-cells` 改键，不看页表。
"""
from __future__ import annotations

import fnmatch
import json
import os
from collections.abc import Iterator
from pathlib import Path


def revgate_allow_u_enabled() -> bool:
    """`RevGate` 读口是否启用「无 `source_rev` + 唯一 `u` 同格」档（缺省开；设 `GUJI_REVGATE_ALLOW_U=0` 可关）。

    SA17（2026-12-25）实测：康熙 04 +638、康熙 03 +493、殿本全书 99 册 +2,004，错 `source_rev` 0 误放。
    写口 `EventLog.append` 仍显式固定 `allow_u=False`。
    """
    raw = os.environ.get("GUJI_REVGATE_ALLOW_U")
    if raw is None or not raw.strip():
        return True
    return raw.strip().lower() not in ("0", "false", "no", "off")


def _ledger_sig(feedback_dir: Path | None, book: str) -> tuple[int, int] | None:
    """身份账 `<feedback_dir>/uid/<book>.jsonl` 的 `(st_size, st_mtime_ns)`；不存在或不可读 → None。"""
    if feedback_dir is None:
        return None
    try:
        st = (Path(feedback_dir) / "uid" / f"{book}.jsonl").stat()
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


#: 不按页寻址、不受页表 rev 判据管的事件种类。
GATE_EXEMPT_KINDS = frozenset({"glyph_audit", "ctx_ruling",   # 裁定按窗口内容键，不按页号锚，换图源不影响它（2026-10-31）
                               "vis_glyph",                    # 第三步看图缓存按字块图 sha 寻址（2026-11-28，GM4；manager source_rebase 同表）
                               "wenyi_glyph"})                 # 文意缓存按册＋u 寻址（2026-11-30，CV3；manager source_rebase 同表，#1434）


_REV_CACHE: dict[str, tuple[tuple[int, int], int | None, tuple[int, ...], frozenset[int]]] = {}


def _pages_set(v) -> frozenset[int]:
    """`[87, "90-95", 100]` → 页号集合；写坏的项整份作废（返回空集），不猜。"""
    out: set[int] = set()
    for x in (v if isinstance(v, (list, tuple)) else [v] if v is not None else []):
        if isinstance(x, str) and "-" in x:
            a, b = (int(t) for t in x.split("-", 1))
            out.update(range(a, b + 1))
        else:
            out.add(int(x))
    return frozenset(out)


def _book_revs(book: str, books_dir: Path | None = None) -> tuple[int | None, tuple[int, ...], frozenset[int]]:
    """册 yaml 的 `(source_rev, source_rev_compat, source_rev_compat_exclude_pages)`；读不了一律 `(None, (), ∅)`。
    按 yaml 的 (mtime_ns, 大小) 缓存。"""
    try:
        from .book import _book_yaml_path
        p = _book_yaml_path(book, books_dir)
        st = p.stat()
    except OSError:                     # 没设工作区（FileNotFoundError）、没有这册
        return None, (), frozenset()
    sig, key = (st.st_mtime_ns, st.st_size), str(p)
    hit = _REV_CACHE.get(key)
    if hit is not None and hit[0] == sig:
        return hit[1], hit[2], hit[3]
    import yaml
    try:
        with open(p, encoding="utf-8") as f:
            d = yaml.safe_load(f)
        v = d.get("source_rev") if isinstance(d, dict) else None
        rev = None if v is None else int(v)
    except (OSError, ValueError, TypeError, yaml.YAMLError):
        rev, d = None, None
    compat: tuple[int, ...] = ()
    excl: frozenset[int] = frozenset()
    if rev is not None and isinstance(d, dict):
        c = d.get("source_rev_compat")
        try:
            compat = tuple(sorted({int(x) for x in (c if isinstance(c, (list, tuple)) else [c] if c is not None else [])}))
        except (ValueError, TypeError):
            compat = ()
        try:
            excl = _pages_set(d.get("source_rev_compat_exclude_pages")) if compat else frozenset()
        except (ValueError, TypeError):
            compat, excl = (), frozenset()       # 排除页写坏了：兼容整份不开，免得错位页被放进来
    _REV_CACHE[key] = (sig, rev, compat, excl)
    return rev, compat, excl


def book_source_rev(book: str, books_dir: Path | None = None) -> int | None:
    """册 yaml 的 `source_rev`；没写、找不到册、读不了一律 None（= 不设判据）。

    事件读口每读一批都要问一遍，所以按 yaml 文件的 (mtime_ns, 大小) 记住结果，只 stat 不重解析。"""
    return _book_revs(book, books_dir)[0]


def book_source_rev_compat(book: str, books_dir: Path | None = None) -> tuple[int, ...]:
    """册 yaml 的 `source_rev_compat`（兼容 rev，见模块头）；没写或没有 `source_rev` 时是空。"""
    return _book_revs(book, books_dir)[1]


def book_source_rev_compat_exclude_pages(book: str, books_dir: Path | None = None) -> frozenset[int]:
    """册 yaml 的 `source_rev_compat_exclude_pages`：这些页不认兼容 rev（见模块头）；没有兼容 rev 时是空。"""
    return _book_revs(book, books_dir)[2]


def _book_page(target: dict) -> tuple[str | None, int | None]:
    book, page = target.get("book"), target.get("page")
    if book and page is not None:
        return book, page
    key = str(target.get("key") or "").removeprefix("v2:")
    parts = key.split(":")
    if len(parts) >= 2 and parts[1].isdigit():
        return book or parts[0], int(parts[1])
    return book, page


class RevGate:
    """一次读取用一个：按册记住 yaml 的 `source_rev`，并数下不采信的条数（按册）。"""

    def __init__(self, books_dir: Path | None = None, *, feedback_dir: Path | None = None, allow_u: bool = False):
        self.books_dir = books_dir
        self.feedback_dir = Path(feedback_dir) if feedback_dir is not None else None
        self.allow_u = bool(allow_u)
        self._rev: dict[str, int | None] = {}
        self._compat: dict[str, tuple[int, ...]] = {}
        self._excl: dict[str, frozenset[int]] = {}
        self.dropped: dict[str, int] = {}
        self.admitted_by_u: dict[str, int] = {}

    def rev(self, book: str) -> int | None:
        if book not in self._rev:
            self._rev[book], self._compat[book], self._excl[book] = _book_revs(book, self.books_dir)
        return self._rev[book]

    def sig(self, book: str) -> tuple:
        """这册的判据：`(source_rev, 兼容 rev, 不认兼容的页)`（`allow_u=True` 时另附 `(True, ledger_sig)`）。
        过闸结果缓存（`EventLog._gate_cached`）按它判是否要重判。"""
        rev = self.rev(book)
        base = (rev, self._compat.get(book, ()), self._excl.get(book, frozenset()))
        if self.allow_u:
            return (*base, True, _ledger_sig(self.feedback_dir, book))
        return base

    def _admits_by_u(self, book: str, target: dict) -> bool:
        """仅当 `allow_u=True`、`anchor.source_rev is None`、`anchor.u` 为正整数、且现行身份账里该 `u` 唯一指向同格号时放行。"""
        if not (self.allow_u and self.feedback_dir is not None):
            return False
        anchor = (target or {}).get("anchor") or {}
        if anchor.get("source_rev") is not None:
            return False
        u = anchor.get("u")
        if isinstance(u, bool) or not isinstance(u, int) or u <= 0:
            return False
        key = str((target or {}).get("key") or "")
        if not key:
            return False
        try:
            from .decision_rows import _ledger_current
            cur = _ledger_current(str(self.feedback_dir), book)
        except Exception:  # noqa: BLE001
            return False
        if not cur:
            return False
        cells = cur.get(u)
        if not cells or len(cells) != 1:
            return False
        cell = str(next(iter(cells)))
        bare_cell = cell[3:] if cell.startswith("v2:") else cell
        bare_key = key[3:] if key.startswith("v2:") else key
        return bare_cell == bare_key

    def admits(self, kind: str | None, target: dict) -> bool:
        if kind in GATE_EXEMPT_KINDS:
            return True
        book, page = _book_page(target or {})
        if not book or page is None:
            return True
        want = self.rev(book)
        if want is None:
            return True
        got = ((target or {}).get("anchor") or {}).get("source_rev")
        try:
            ok = got is not None and (int(got) == want or (int(got) in self._compat.get(book, ())
                                                            and int(page) not in self._excl.get(book, ())))
        except (TypeError, ValueError):
            ok = False
        if not ok and got is None and self._admits_by_u(book, target or {}):
            self.admitted_by_u[book] = self.admitted_by_u.get(book, 0) + 1
            return True
        if not ok:
            self.dropped[book] = self.dropped.get(book, 0) + 1
        return ok

    def admits_dict(self, e: dict) -> bool:
        return self.admits(e.get("kind"), e.get("target") or {})

    def note(self) -> str:
        """「N 条因页表 rev 不符不采信」的提示；没丢就是空串。"""
        if not self.dropped:
            return ""
        return "；".join(f"{b} {n} 条" for b, n in sorted(self.dropped.items())) + \
            "：事件锚里的页表 rev 与册 yaml 的 source_rev 不符（换图源前的旧页号），不采信"


def sibling_books_dir(feedback_dir: Path) -> Path | None:
    """事件和册 yaml 同在一个数据目录里（`<数据>/feedback/events`、`<数据>/books`）：
    给定 `feedback/` 或 `feedback/events/`，找同一数据目录的 `books/`；找不到返回 None（= 用工作区的）。"""
    d = Path(feedback_dir)
    for up in (d.parent, d.parent.parent):
        if (up / "books").is_dir():
            return up / "books"
    return None


def iter_event_dicts(events_dir: Path, *, gate: RevGate | bool = True,
                     pattern: str = "*.jsonl") -> Iterator[dict]:
    """按文件名顺序逐行读事件（dict）；坏行跳过。`gate=False` 只给维护工具（普查、迁移）用。"""
    for _f, e in iter_event_records(events_dir, gate=gate, pattern=pattern):
        yield e


def iter_event_records(events_dir: Path, *, gate: RevGate | bool = True,
                       pattern: str = "*.jsonl") -> Iterator[tuple[Path, dict]]:
    """同 `iter_event_dicts`，另给出事件所在的文件。"""
    d = Path(events_dir)
    if isinstance(gate, RevGate):
        g = gate
    elif gate:
        use_u = revgate_allow_u_enabled()
        g = RevGate(
            sibling_books_dir(d),
            feedback_dir=(d.parent if use_u and d.name == "events" else None),
            allow_u=use_u,
        )
    else:
        g = None
    if not d.is_dir() and not (d.name == "events" and (d.parent / "decisions").is_dir()):
        return
    # 单字决定（confirm）2026-12-12 起在 `<feedback>/decisions/`（中心库 text_decision 表，见 `core.decision_rows`）：
    # 按它在 events/ 里本该有的文件名并进同一顺序（`pattern` 同样过滤），读者看到的事件流与搬表前相同。
    from .decision_rows import decision_events_by_file_name
    dec = ({n: v for n, v in decision_events_by_file_name(d.parent).items() if fnmatch.fnmatchcase(n, pattern)}
           if d.name == "events" else {})
    files = {f.name: f for f in d.glob(pattern)}
    for name in sorted(set(files) | set(dec)):
        for f, e in _file_records(files.get(name), dec.get(name, ())):
            if g is not None and not g.admits_dict(e):
                continue
            yield f, e


def _file_records(f: Path | None, extra) -> Iterator[tuple[Path, dict]]:
    """一个事件文件的各行（坏行跳过），按 seq 归并进同批在 decisions/ 里的决定（`extra` 已按 seq 升序），
    与搬表前同一批文件里按写入顺序（＝seq 升序）排的位置相同。同 id 已在文件里的决定不再给（events/ 优先，
    同 `EventLog.read`）。决定各给一份拷贝，下游可改。"""
    lines: list[dict] = []
    if f is not None:
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                lines.append(rec)
    have = {e.get("id") for e in lines}
    pend = [(df, e) for df, e in extra if e.get("id") not in have]
    if have and extra:
        # 同 id 两边都有：以 events/ 为准，但带上决定读口补的页表锚（`decision_rows.stamped_target`）
        from .decision_rows import stamped_target
        dup = {e.get("id"): e for _df, e in extra if e.get("id") in have}
        for j, e in enumerate(lines):
            d = dup.get(e.get("id"))
            if d is not None and (nt := stamped_target(e.get("target"), d.get("target"))) is not None:
                lines[j] = {**e, "target": nt}
    i = 0

    def _seq(e) -> int:
        try:
            return int(e.get("seq") or 0)
        except (TypeError, ValueError):
            return 0
    for e in lines:
        while i < len(pend) and _seq(pend[i][1]) < _seq(e):
            yield pend[i][0], json.loads(json.dumps(pend[i][1]))
            i += 1
        yield f, e
    for df, e in pend[i:]:
        yield df, json.loads(json.dumps(e))
