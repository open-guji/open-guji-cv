"""3c 按需触发的规则（2026-12-21，CV3；Sheldon 12-21 定「候选只在 3a／3b 没放行、需要它的时候才跑」，CV0 同意触发集合）。

纯函数，不读产物、不碰模型：输入定字 `char_decide` 的逐格裁决（`AdmitRec`），输出要算 3c 的格 id 集合。
按需 3c 的步（定字之后跑）用它；规则名写进产物页头（`PageCand.trigger`），读口据此区分「没触发」与「缺格」。

## 规则
- `post_decide_unreleased_v1`（旧称 unreleased）：定字没放行（`admit` 假）的格，也就是进待审的格。史記 17 0.1%、殿本 17 0.0%、朱楓林集 1 2.0%。
- `post_decide_v1`（旧称 unreleased_weak，推荐）：未放行再加走「弱通道」放行的格——放行靠的是上下文、字组、整理本改字、生僻参校等，
  不是「3a 首位＝整理本字」这种强一致；这些格最可能被撤库复核转待审。史記 17 2.5%、殿本 17 2.7%、朱楓林集 1 9.5%
  （含人裁：人裁过的格本来是待审）。

## 数据（2026-12-21，各册 main 包）
漏触发＝0（进待审的格就是没放行的格）。耗时按 16.5 ms／格、体积按 973 B／格，史記 17 全格 562 秒、33 MB，按需 2.5% 约 14 秒、0.8 MB。
"""
from __future__ import annotations

from collections.abc import Iterable

#: 走这些通道放行的格算「弱通道」：放行不靠 3a 首位与整理本字一致。
WEAK_CHANNELS: frozenset[str] = frozenset({
    "context", "group_flow", "ref_ctx", "rare_ref", "match_replace", "match_solo", "human",
})

#: 强通道（反向名单，`post_decide_v2`，CV4 12-22 审：新通道缺省落在触发一侧更稳）：放行靠「3a／库首位与整理本字一致」，最不会被撤库复核。
#: 依据 12-22 三册 main 包通道分布：match_ref 占放行格的 90–96%，其余通道逐个都在 1.5% 以下；ref_lib 等其余整理本一致类通道都不到 0.1%，CV4 12-22 复核后只留 match_ref（seal 金标九成来自殿本、witness3 有错、p_ref 没数据，都不列）。
#: 要往里加通道，须有该通道放行准确率的数据（decide-bench）并改规则版本号。
STRONG_CHANNELS: frozenset[str] = frozenset({"match_ref"})

#: 规则名带版本，写进 `PageCand.trigger.rule`（ai-team 3c规则.md 第十节）。`post_decide_v1`＝未放行＋弱通道（正名单）；`post_decide_v2`＝未放行＋放行通道不在强通道名单里（反向名单，缺省）；
#: `post_decide_unreleased_v1`＝只要未放行。改规则内容必须换版本号。
RULES = ("post_decide_unreleased_v1", "post_decide_v1", "post_decide_v2")
DEFAULT_RULE = "post_decide_v2"


def triggered(rows: Iterable, rule: str = DEFAULT_RULE) -> set[str]:
    """`rows`：有 `id`／`admit`／`channel` 属性的逐格裁决（`AdmitRec`）。返回该算 3c 的格 id 集合。"""
    if rule not in RULES:
        raise ValueError(f"未知的 3c 触发规则 {rule!r}，可选 {RULES}")
    out: set[str] = set()
    for r in rows:
        ch = r.channel or ""
        if (not r.admit
                or (rule == "post_decide_v1" and ch in WEAK_CHANNELS)
                or (rule == "post_decide_v2" and ch not in STRONG_CHANNELS)):
            out.add(r.id)
    return out


def build_trigger(rows: Iterable, page_cells: int, rule: str = DEFAULT_RULE, alt_rows: Iterable | None = None):
    """页头 `PageCand.trigger`：`ids`／`alt_ids` 升序去重；`page_cells` 是本页主切法总格数（算触发率）。"""
    from ..products.kinds.read import CandTrigger
    ids = sorted(triggered(rows, rule))
    alt_ids = sorted(triggered(alt_rows, rule)) if alt_rows is not None else []
    return CandTrigger(rule=rule, ids=ids, alt_ids=alt_ids, n_cells=page_cells)
