"""decide-bench 的评测口径层（CV4 2026-12-01，CV0 定）：去掉「被评产物吃人裁」的全部已知入口，所有 decide-bench 跑法共用，不靠各 bench.yaml 各写各的。

- `use_human_verdicts=false`：seed_admit 不抄人裁（原有）。
- `seed_admit.vis_ruling_skip_human=true`：看图判裁定库里人判（actor=user／level=human）和来源不明（level 缺失／unknown）的裁定一律不读，只读 level=ai／machine（窗口键、按 u、文意缓存读口都经同一个索引）。
yaml 里写了别的值也被盖成这两个：评测口径不许放开。
"""
from __future__ import annotations

import copy


def eval_block(base: dict | None) -> dict:
    d = copy.deepcopy(base or {})
    d["use_human_verdicts"] = False
    params = d.setdefault("params", {})
    params.setdefault("seed_admit", {})["vis_ruling_skip_human"] = True
    return d
