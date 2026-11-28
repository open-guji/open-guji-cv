"""## flow_solver.<解法>（第四步 group_flow 只看图的解法逐个搬进 3b，2026-11-28，CV4 提议、Sheldon 催「形近字组流程清理」）

一个解法一个方法名：`flow_solver.ids`、`flow_solver.bars`、`flow_solver.yr_bars`、`flow_solver.ss_bars`、`flow_solver.rr_img`……
（解法名就是 4d `flow.decide` 留痕 trail 里的 `solver`；`hog_or_crop`／`Composite(Crop, HogRidge)` 在 trail 里也叫 `ids`，
所以都归 `flow_solver.ids`）。包的是注册表 `FLOW_GROUPS[组].flow.methods`（主数组，不含 `form_methods`、`review_methods`）里
叫这个名字的方法，原样调 `Method.run(MethodInput)`，吃 `char_patch` 字块图（4d 各判官读的同一种图）。书配置：

    yr: {ref: yr, trigger: cands, methods: {flow_solver.ids: {path: config/groups, group: yr}}}

`path` 只是占位（要存在，仓根 `config/groups` 即可），IDS 模板库等照 `ids_online.bank_path` 找（工作区优先、其次仓里），同 4d。
`MethodInput` 与 4d `flow._solve` 主数组调用逐项相同：`members`＝组成员，`cands`＝3a 候选（`cells[].candidates`），`ref`、`left`、
`right`、`cur`、`coord` 为空，`cfg`＝缺省 `FlowConfig`（各组判法参数与模板库都按组登记，不吃书级覆盖）。
要整理本对位字 `ref` 的解法（`zy_strokes`：ref 不在组里就弃权）与按 Sheldon 定不做字形区分的组（日曰 `ry_shape`）不搬，留第四步。

- `evidence`：4d trail 那一行去掉 `solver` 键，**不增不删**——`{char, why, via（仅与解法名不同时）, GroupVerdict.extra 全部键}`
  （ids 的 `scores`、`margin`，bars 的 `ratio`，rr_img 的 `probs`……原样）。弃权也给（`char: None`＋`why`，如
  `abstain:low_margin`、`abstain:no_bank`）；只有缺图（`abstain:no_patch`）不给（sims、evidence 都空）。
- `sims`：给了字 → `{该字: 1, 组内其余: 0}`；弃权 → `{}`。
- 指纹：`groups.flow_solver.solver_fingerprint(组, 解法)`（组名＋解法名＋`ids_online.fingerprint([组])`，CV4 定、4d 读口同一个函数），
  `methods_sha` 写 `<组>:flow_solver.<解法>=<指纹>`；3b 方法全名 `flow_solver.<解法>:<组>`。不含 `path`。
- 校准：没有（`calibrate` 一律 None），只当证据；定不定字、放不放归第四步。
- 登记表：注册组主数组里有这个解法的组，缺省 `handling.methods` 含 `flow_solver.<解法>`（`build_near_groups_v2.default_handling`）。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

#: 搬进 3b 的解法（trail 里的名字）。`zy_strokes` 要整理本对位字、`ry_shape` 日曰不做字形区分（Sheldon 11-27），都留第四步。
SOLVERS = ("ids", "bars", "yr_bars", "ss_bars", "rr_img")


def _main_method(gid: str, solver: str):
    """注册组主数组里叫 `solver` 的那个方法（Chain 展开）；没有 → None。"""
    from ..registry import FLOW_GROUPS
    from ..shape_stage import _flat
    g = FLOW_GROUPS.get(gid)
    if g is None or g.flow is None:
        return None
    hit = [m for m in _flat(g.flow.methods) if m.name == solver]
    return hit[0] if hit else None


def _jsonable(x):
    """GroupVerdict.extra 里可能有 numpy 数、元组：转成 JSON 认的（与 4d 产物落盘后读回来同值）。"""
    return json.loads(json.dumps(x, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else
                                 o.tolist() if hasattr(o, "tolist") else str(o)))


class FlowSolver:
    """4d group_flow 一个只看图的解法包成 3b 方法，见模块头「flow_solver」。子类只定 `solver`。"""

    patch = "char_patch"
    solver = ""

    def __init__(self, path: Path, group=None):
        from ..flow import FlowConfig
        from ..registry import FLOW_GROUPS
        if group is None or str(group) not in FLOW_GROUPS:
            raise ValueError(f"flow_solver.{self.solver}：要写 {{path: config/groups, group: 注册组 id}}，{group!r} 不是注册组")
        self.src, self.group = Path(path), str(group)
        self.method = _main_method(self.group, self.solver)
        if self.method is None or not self.method.needs_patch:
            raise ValueError(f"flow_solver.{self.solver}：注册组 {self.group} 的主数组里没有只吃字块图的解法 {self.solver!r}")
        self.members = tuple(sorted(FLOW_GROUPS[self.group].members))
        self._cfg = FlowConfig(groups=tuple(FLOW_GROUPS))

    def score(self, patches: list[np.ndarray], book_id: str, ctx=None, cells: list | None = None) -> list[dict]:
        from ..methods import MethodInput
        cells = cells or [{} for _ in patches]
        out = []
        for g, c in zip(patches, cells):
            inp = MethodInput(group=self.group, members=frozenset(self.members), cell_id=str(c.get("id") or ""),
                              cands=list(c.get("candidates") or []), ref=None, cfg=self._cfg,
                              patch_fn=(lambda _c, g=g: g) if g is not None else None)
            v = self.method.run(inp)
            if v.why == "abstain:no_patch":
                out.append({"sims": {}, "evidence": {}})
                continue
            ev = _jsonable({"char": v.char, "why": v.why, **({"via": v.via} if v.via != self.solver else {}), **v.extra})
            sims = {m: (1.0 if m == v.char else 0.0) for m in self.members} if v.char is not None else {}
            out.append({"sims": sims, "evidence": ev})
        return out

    def calibrate(self, sims: dict[str, float]) -> dict[str, float] | None:
        return None

    @classmethod
    def spec_fingerprint(cls, d: Path, kw: dict) -> str:
        """＝`groups.flow_solver.solver_fingerprint(组, 解法)`（CV4 4d 读口拿同一个函数比对）；`path` 不进。"""
        from ..flow_solver import solver_fingerprint
        return solver_fingerprint(str(kw.get("group")), cls.solver)

    def fingerprint(self) -> str:
        return self.spec_fingerprint(self.src, {"group": self.group})

    @property
    def model_sha(self) -> str:
        return self.fingerprint()


#: 方法名 → 类（`near_methods.METHODS` 并进去）
FLOW_SOLVER_METHODS = {f"flow_solver.{s}": type(f"FlowSolver_{s}", (FlowSolver,), {"solver": s}) for s in SOLVERS}
