"""字组流程里「只看图」的解法搬 3b（`near_methods.flow_solver`）的约定：指纹与缺省名单（CV4 2026-11-28，4d 只看图解法改读 3b）。

3b 方法 `flow_solver`（CV3 写）：书配置 `{path: config/groups, group: 组, solver: 解法名}`，内部原样调该组 `FlowSpec.methods` 里
这个名字的方法，evidence ＝ flow trail 那一行去掉 `solver` 键（`char／why／via／extra…`）；3b 方法全名 `flow_solver.<解法>:<组>`，
`methods_sha` 段 `<组>:flow_solver.<解法>=<solver_fingerprint(组, 解法)>`。第四步读口 `flow._solve_3b` 先读它，没有的格本地现算并计数。
"""
from __future__ import annotations

import hashlib
from functools import lru_cache

#: 读口认的解法名（＝`flow.IMG_SOLVERS`；`hog_or_crop` 的 HogRidge／Crop／Composite 在 trail 里叫 ids／各自的名字，已在其中）。
SOLVERS = ("bars", "ids", "rr_img", "ry_shape", "ss_bars", "yr_bars", "zy_strokes")


@lru_cache(maxsize=None)
def solver_fingerprint(group: str, solver: str) -> str:
    """组名＋解法名＋IDS 模板库等（`ids_online.fingerprint([组])`：判法参数、模板库、覆盖表、IDS 总表）的短哈希。
    3b 写进 `methods_sha`、4d 读口拿同一个函数比对；不一致时警告、该解法本页退回本地现算。"""
    from . import ids_online
    h = hashlib.sha256()
    h.update(f"group:{group}|solver:{solver}|".encode())
    h.update(ids_online.fingerprint([group]).encode())
    return h.hexdigest()[:16]
