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

_ID = re.compile(r"^(?:(v[12])[:~])?(?:vol)?0*(\d+)[:~](\d+)[:~](\d+)[:~](\d+)([ab]*)$")

Coord = tuple[str, int, int, int]          # （册号数值, 页, 列, 格号）


def parse_cell_id(iid: str) -> tuple[Coord, bool] | None:
    """实例号／格号 → （坐标, 坐标是否精确）。认不出返回 None。`v1:` 的格号按 idx＋1 换算、不精确。"""
    m = _ID.match(str(iid))
    if not m:
        return None
    pre, vol, page, col, slot, _sub = m.groups()
    exact = pre != "v1"
    return (str(int(vol)), int(page), int(col), int(slot) + (0 if exact else 1)), exact


class PhysicalCellIndex:
    """一份实例号表的反查索引：`same(cell_id)` 给出库里与这个格是同一物理格的全部实例号。"""

    def __init__(self, instance_ids: Iterable[str], *,
                 inst_u: Callable[[str], str | None] | None = None,
                 inst_sha: Callable[[str], str | None] | None = None,
                 v1_slack: int = 2):
        self.v1_slack = v1_slack
        self._by_col: dict[tuple[str, int, int], list[tuple[str, int, bool]]] = defaultdict(list)
        self._by_u: dict[str, set[str]] = defaultdict(set)
        self._by_sha: dict[str, set[str]] = defaultdict(set)
        for iid in instance_ids:
            p = parse_cell_id(iid)
            if p is not None:
                (v, pg, col, sl), exact = p
                self._by_col[(v, pg, col)].append((iid, sl, exact))
            if inst_u is not None and (u := inst_u(iid)):
                self._by_u[u].add(iid)
            if inst_sha is not None and (h := inst_sha(iid)):
                self._by_sha[h].add(iid)

    def same(self, cell_id: str, *, u: str | None = None, sha: str | None = None) -> set[str]:
        out: set[str] = set()
        p = parse_cell_id(cell_id)
        if p is not None:
            (v, pg, col, sl), exact = p
            for iid, isl, iexact in self._by_col.get((v, pg, col), ()):
                if abs(isl - sl) <= (0 if (exact and iexact) else self.v1_slack):
                    out.add(iid)
        if u:
            out |= self._by_u.get(u, set())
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
