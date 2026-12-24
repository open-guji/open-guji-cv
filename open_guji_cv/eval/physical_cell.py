"""评测用：金标格 → 字形库里「同一个物理格」的实例号集合（2026-12-22，CV4）。

**只供评测用，不碰产线匹配**（产线 `clustering/match.py::_same_cell_rows` 靠册 yaml 的 `aliases` 换册名；这里不依赖 aliases）。
识字（read-3a-e2e）与定字（decide-bench）两边的评测留出都调它，各写一份会又分叉。

起因：脉经 2–6 册字形库实例号是旧册名（`v2:02:28:8:14a`），册 yaml 没写 aliases，产线匹配摘自己时认不得 `02`＝`2`，
交付包里 2508 格匹配到的是自己；评测拿同一批人裁当金标，放对率就虚高（脉经1 约 4%）。

认三条（并集）：
1. **坐标**：`v2:`／`v1:`／裸号三种写法，册名里的数字按数值比（`01`＝`1`＝`vol01`，带字母的 `2a` 不合并），页、列、格号数值相等；
   格号尾的 a／b（夹注左右半）两边都去掉再比。`v1:` 是旧管线 idx 坐标（idx＋1 换算格号），没经形状确认，按 ±`v1_slack`（缺省 2）。
2. **u**：给了 `u_of`（格号→u，来自身份账 `feedback/uid/<册>.jsonl`）与 `inst_u`（实例号→u），两边 u 相同就是同一物理格——重切换了格号、
   库里还挂旧坐标的实例也摘得掉。
3. **同图 sha**：给了 `sha_of`／`inst_sha`（格号／实例号→切图内容 sha），相同就是同一图。

没给 u／sha 的映射就只按坐标。不读文件、不连库，纯函数，好测。
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Callable, Iterable

# 写法（殿本 g24 字形库实测 53479 条里 603 条旧写法认不出，2026-12-22 补）：
#   `v2:<册>:<页>:<列>:<格>`、`v1:…`、裸 `<册>:…`（冒号写法）
#   `v1~r2~vol01~77~7~10`、`v2~r2~…`、`bare~r2~…`（波浪线写法，`rN` 是切分版本，旧切分的坐标不一定是现在那一格）
#   `qiefen-lp-evicted:v2:vol02:150:3:20`（前面带「撤库原因」标签的已撤实例）
#   格号 -1 / -2（`v2:vol01:24:6:-1`）：非常规格位，照坐标比
_ID = re.compile(
    r"^(?:(?P<tag>[A-Za-z][\w-]*-evicted):)?"
    r"(?:(?P<pre>v[12]|bare)[:~])?(?:r(?P<rev>\d+)~)?"
    r"(?:vol)?0*(?P<vol>\d+)[:~](?P<page>\d+)[:~](?P<col>\d+)[:~](?P<slot>-?\d+)(?P<sub>[ab]*)$")

Coord = tuple[str, int, int, int]          # （册号数值, 页, 列, 格号）


def parse_instance_id(iid: str):
    """实例号／格号 → (坐标, 是否精确, 切分版本 rev 或 None, 撤库标签或 None)。认不出返回 None。
    `v1:` 的格号按 idx＋1 换算、不精确。"""
    m = _ID.match(str(iid))
    if not m:
        return None
    exact = m["pre"] != "v1"
    rev = int(m["rev"]) if m["rev"] is not None else None
    return (str(int(m["vol"])), int(m["page"]), int(m["col"]), int(m["slot"]) + (0 if exact else 1)), exact, rev, m["tag"]


def parse_cell_id(iid: str) -> tuple[Coord, bool] | None:
    """实例号／格号 → （坐标, 坐标是否精确）。认不出返回 None（版本 rev、撤库标签见 `parse_instance_id`）。"""
    p = parse_instance_id(iid)
    return None if p is None else (p[0], p[1])


def is_self_match(cell_id: str, matched_id: str | None) -> bool:
    """交付包 glyph_match 里这一格匹配到的实例 `matched_id` 是不是它自己（按物理坐标，册名数字按数值：`02`＝`2`）。

    decide-bench 打分用：金标格匹配到自己，放对率就虚高。夹注左右半（a／b）两边都去掉再比（同 `PhysicalCellIndex`）。
    只管坐标，同图不同键（要 sha）这里不管。"""
    if not matched_id:
        return False
    a, b = parse_cell_id(matched_id), parse_cell_id(cell_id[4:] if cell_id.startswith("alt!") else cell_id)
    return bool(a and b and a[0] == b[0])


class PhysicalCellIndex:
    """一份实例号表的反查索引：`same(cell_id)` 给出库里与这个格是同一物理格的全部实例号。"""

    def __init__(self, instance_ids: Iterable[str], *,
                 inst_u: Callable[[str], str | None] | None = None,
                 inst_sha: Callable[[str], str | None] | None = None,
                 v1_slack: int = 2):
        self.v1_slack = v1_slack
        self._by_col: dict[tuple[str, int, int], list[tuple[str, int, bool, int | None]]] = defaultdict(list)
        self.unparsed: list[str] = []          # 认不出的实例号：不能静默当成「不是自己」，调用方要报数
        self.n_total = self.n_rev_tagged = self.n_evicted_tag = 0
        self._by_u: dict[tuple[str, str], set[str]] = defaultdict(set)   # (册, u)：u 是每册各自发号，不比册会误摘别册的格
        self._by_sha: dict[str, set[str]] = defaultdict(set)
        for iid in instance_ids:
            self.n_total += 1
            p = parse_instance_id(iid)
            if p is None:
                self.unparsed.append(iid)
            else:
                (v, pg, col, sl), exact, rev, tag = p
                self._by_col[(v, pg, col)].append((iid, sl, exact, rev))
                self.n_rev_tagged += rev is not None
                self.n_evicted_tag += tag is not None
            if inst_u is not None and p is not None and (u := inst_u(iid)):
                self._by_u[(p[0][0], u)].add(iid)
            if inst_sha is not None and (h := inst_sha(iid)):
                self._by_sha[h].add(iid)

    def stats(self) -> dict:
        """认得出几条、带切分版本几条、带撤库标签几条、认不出几条（认不出的前 5 条列出来）。"""
        return {"total": self.n_total, "parsed": self.n_total - len(self.unparsed), "rev_tagged": self.n_rev_tagged,
                "evicted_tag": self.n_evicted_tag, "unparsed": len(self.unparsed), "unparsed_head": self.unparsed[:5]}

    def same(self, cell_id: str, *, u: str | None = None, sha: str | None = None,
             revs: set[int] | None = None) -> set[str]:
        """`revs`：带切分版本（`rN`）的实例只认这些版本（现行切分兼容的版本，如殿本 {3, 4}）；None＝不看版本、
        一律按坐标认（偏保守：多摘不漏摘，评测不会因此虚高）。"""
        out: set[str] = set()
        p = parse_instance_id(cell_id)
        if p is not None:
            (v, pg, col, sl), exact, _r, _t = p
            for iid, isl, iexact, irev in self._by_col.get((v, pg, col), ()):
                if irev is not None and revs is not None and irev not in revs:
                    continue
                if abs(isl - sl) <= (0 if (exact and iexact) else self.v1_slack):
                    out.add(iid)
        if u and p is not None:
            out |= self._by_u.get((p[0][0], u), set())
        if sha:
            out |= self._by_sha.get(sha, set())
        return out


def self_instances(cell_ids: Iterable[str], instance_ids: Iterable[str], *,
                   u_of: Callable[[str], str | None] | None = None,
                   sha_of: Callable[[str], str | None] | None = None,
                   inst_u: Callable[[str], str | None] | None = None,
                   inst_sha: Callable[[str], str | None] | None = None,
                   v1_slack: int = 2) -> dict[str, set[str]]:
    """金标格 → 库里同一物理格的实例号集合（空集的格也列出，方便统计「库里本来就没有自己」）。"""
    idx = PhysicalCellIndex(instance_ids, inst_u=inst_u, inst_sha=inst_sha, v1_slack=v1_slack)
    return {c: idx.same(c, u=u_of(c) if u_of else None, sha=sha_of(c) if sha_of else None) for c in cell_ids}


def leaked(cell_ids: Iterable[str], instance_ids: Iterable[str], **kw) -> list[str]:
    """金标格里库中有自己实例的格（评测要摘掉它们的实例，或把这些格单列）。"""
    return [c for c, s in self_instances(cell_ids, instance_ids, **kw).items() if s]


def widen_self_exclusion(matcher, *, u_of: Callable[[str], str | None] | None = None,
                         inst_u: Callable[[str], str | None] | None = None,
                         inst_sha: Callable[[str], str | None] | None = None,
                         sha_of: Callable[[str], str | None] | None = None) -> int:
    """评测用：把匹配器留一时摘掉的行，从产线的 `_same_cell_rows` 扩成 `PhysicalCellIndex` 认的
    （坐标 ∪ u ∪ 同图 sha；坐标认 `v2:`／`v1:`／裸号／波浪线写法，册名数字按数值）。**只改传进来的这个对象，不碰产线代码**；
    摘的行只会多不会少（原集合保留）。模型切法换了框、u 没变的格，给了 `u_of`／`inst_u` 照样摘得掉。
    `matcher` 可以是 `_FontTier`（带 `_full`／`_sub`）或单个匹配器；返回包了几个匹配器。"""
    ms = [getattr(matcher, "_full", matcher)]
    sub = getattr(matcher, "_sub", None)
    if sub is not None and sub is not ms[0]:
        ms.append(sub)
    for m in ms:
        ids = list(m._ids)
        idx = PhysicalCellIndex(ids, inst_u=inst_u, inst_sha=inst_sha)
        rows: dict[str, list[int]] = defaultdict(list)
        for j, iid in enumerate(ids):
            rows[iid].append(j)
        orig = m._same_cell_rows

        def wrapped(cell_id, _o=orig, _idx=idx, _rows=rows):
            out = set(_o(cell_id))
            for iid in _idx.same(cell_id, u=u_of(cell_id) if u_of else None,
                                 sha=sha_of(cell_id) if sha_of else None):
                out.update(_rows.get(iid, ()))
            return out
        m._same_cell_rows = wrapped
    return len(ms)


# ── 身份账（feedback/uid/<册>.jsonl）→ u 的只读取法 ────────────────────────────────────────
# 账只追加：同一页每次重切换新增一条 {ts, book, page, map:{格号:u}}，旧条目不删，所以旧坐标也能查到当时的 u。
# 实例的 u ＝ 该页「ts 不晚于实例入库时间」的最新一条里的 map[坐标]；入库时间早于账最早一条的，退到最早一条里有这个坐标的
# （可能不是入库时的切分，`UidLedger.stats()` 报这类实例数，调用方用同图 sha 补）。格的现行 u ＝ 账里最新一条有这个坐标的。

class UidLedger:
    def __init__(self, rows: Iterable[dict]):
        self._pages: dict[tuple[str, int], list[tuple[str, dict[Coord, object]]]] = defaultdict(list)
        for r in rows:
            m = r.get("map") or {}
            if not m or r.get("page") is None:
                continue
            coords = {}
            for k, u in m.items():
                p = parse_instance_id(k)
                if p is not None:
                    coords[p[0]] = u
            if coords:
                vol = str(int(re.search(r"\d+", str(r.get("book", ""))).group())) if re.search(r"\d+", str(r.get("book", ""))) else ""
                self._pages[(vol, int(r["page"]))].append((str(r.get("ts", "")), coords))
        for v in self._pages.values():
            v.sort(key=lambda t: t[0])
        self.n_early = self.n_missing = 0          # 入库早于账最早条目、账里查不到：用后 stats() 报数

    def u_current(self, cell_id: str) -> str | None:
        """格的现行 u（账里最新一条有这个坐标的）；没有返回 None。"""
        p = parse_instance_id(cell_id)
        if p is None:
            return None
        for _ts, coords in reversed(self._pages.get((p[0][0], p[0][1]), ())):
            if p[0] in coords:
                return f"u{coords[p[0]]}"
        return None

    def u_at(self, instance_id: str, admitted_at: str | None) -> str | None:
        """实例入库时的 u（见上）。`admitted_at` 是 ISO 时间串（字形库 admissions.jsonl 的 admitted_at）；None 取最早条目。"""
        p = parse_instance_id(instance_id)
        if p is None:
            return None
        ents = [(ts, c) for ts, c in self._pages.get((p[0][0], p[0][1]), ()) if p[0] in c]
        if not ents:
            self.n_missing += 1
            return None
        pick = None
        for ts, c in ents:
            if admitted_at is None or ts <= admitted_at:
                pick = c
        if pick is None:
            pick = ents[0][1]
            self.n_early += 1
        return f"u{pick[p[0]]}"

    def stats(self) -> dict:
        return {"early_fallback": self.n_early, "missing": self.n_missing}


def load_uid_ledger(paths: Iterable) -> UidLedger:
    """读 feedback/uid/*.jsonl（只读）。"""
    import json
    from pathlib import Path
    rows = []
    for p in paths:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return UidLedger(rows)


def build_u_hooks(db_path) -> dict:
    """评测按 u 摘自己用的钩子：`{"u_of": 格号→现行 u, "inst_u": 实例号→入库时的 u, "ledger": UidLedger}`；缺身份账返回 {}。
    身份账 `<数据目录>/feedback/uid/*.jsonl`，入库时间取 `<数据目录>/output/glyph_store/admissions.jsonl`（db_path 在 `<数据目录>/output/` 下）。
    u 每册各自发号：`PhysicalCellIndex` 的 u 匹配已按（册，u）。只读，不改库。"""
    import json
    from pathlib import Path
    import os
    out_dir = Path(db_path).parent
    ledger_files = sorted((out_dir.parent / "feedback" / "uid").glob("*.jsonl"))
    if not ledger_files and os.environ.get("GUJI_DATA_HOME"):
        # 库在工作区（`<工作区>/output/glyph-gN.db`）、身份账和字形库在数据目录 `$GUJI_DATA_HOME/<分支>/<工作区 id>/`
        for br in ("main", "dev"):
            cand = Path(os.environ["GUJI_DATA_HOME"]) / br / out_dir.parent.name
            fs = sorted((cand / "feedback" / "uid").glob("*.jsonl"))
            if fs:
                ledger_files, out_dir = fs, cand / "output"
                break
    if not ledger_files:
        return {}
    ledger = load_uid_ledger(ledger_files)
    adm_at: dict[str, str] = {}
    adm = out_dir / "glyph_store" / "admissions.jsonl"
    if adm.exists():
        for line in adm.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                adm_at[r["instance_id"]] = r.get("admitted_at")
    return {"u_of": ledger.u_current, "inst_u": lambda iid: ledger.u_at(iid, adm_at.get(iid)), "ledger": ledger}
