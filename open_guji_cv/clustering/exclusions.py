# -*- coding: utf-8 -*-
"""图块排除名单：被判为「切分有残留/被切坏」而不参与匹配与进库的实例。

## 为什么是名单而不是删除

2026-08-25 用户定的口径：**现在的扫描件质量低，后面会有更高质量的图；
所以现阶段有问题的图块一律保守处理，尽量移出测试集、移出库。**

「移出」做成名单而不是物理删，正是因为**后面会重扫**：重扫之后要能一条条
拿回来重判。删掉就再也不知道当初排除了谁、为什么排除，也没法对着新图
验证「这一条现在干净了没有」。名单是可逆的，删除不是。

## 名单只收「不是字」与「原刻残」（2026-09-20 用户定）

切坏 / 带残留（`seg_defect`：truncated / contaminated）**不再进名单**。这类格是真字，图块
能不能进库交给 Step7 准入闸判：bxgb 实测名单里 131 条 seg_defect 全是真字，复核放出 127 条
后准入闸自动放行 95 条且与整理本全一致、挡下 32 条送人审——闸分得开，名单只是把真字从
文本里藏掉（9.1 曾把它们当非字跳过，对勘报成 129 条「整理本有刻本无」）。
`feedback/consumers.crop_exclude` 已改；存量用 `scripts/apply_exclusion_recheck.py` 复核后撤，
撤下的条目在 `crop_exclusions_retired.jsonl`。

## 谁来查这份名单

- 数据集构建（`build_match_pairs_dataset.py` 等）：建集时跳过；
- 评测脚本：对**已冻结**的集在评测时跳过（不必重建集就能生效，
  而且能同时报「排除前 / 排除后」两个数）；
- 进库准入与 `glyph.db` 撤库（`scripts/apply_crop_exclusions.py`）。

## 页图摘要（2026-12-26）

行可带 ``page_sha256``（排除时看的那张页原图的 sha256，hex）。名单按格号绑，换页图后同一格号会落到
新图的别处（三国志 06:164:1 的版心列地址套到新正文上）。带摘要的行按 `page_gate` 判：
相符照旧生效；不符——规则行本页不生效，人裁行（``origin=human``）也不再按它隐掉格子，
但那一格退待审、名单行原样保留；本页原图摘要取不到——照旧排除，格上记「摘要未知」。没带摘要的行不变。

## 每条记什么

`instance_id` / `reason` / `evidence`（触发的旗标）/ `origin`（human 还是
gate）/ `round` / `date`。**origin 必须留着**：human 那批是人眼实锤，
gate 那批按出库裁决标定只有约 27% 是真有问题——两批的证据强度差着量级，
将来重扫复核时先复核 gate 那批。
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Callable

def default_path() -> Path:
    """`GUJI_EXCLUSIONS` > `GUJI_WORKSPACE`/config/crop_exclusions.jsonl > 仓内。
    运行时解析，不在导入时定死——`GUJI_WORKSPACE` 可能在模块导入之后才设。"""
    from ..core.workspace import exclusions_path
    return exclusions_path()


@lru_cache(maxsize=4)
def load_exclusions(path: str | Path | None = None) -> dict[str, dict]:
    """→ {instance_id: 记录}。名单不存在时返回空字典（不是错误）。"""
    p = Path(path) if path else default_path()
    if not p.exists():
        return {}
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["instance_id"]] = r
    return out


def _page_of(iid: str) -> int | None:
    parts = str(iid).split(":")
    try:
        return int(parts[1]) if len(parts) >= 3 else None
    except ValueError:
        return None


def _is_human_row(rec: dict) -> bool:
    """人裁写的行（口径同 guji-manager `exclusion_page.is_human_row`）。"""
    return str(rec.get("origin") or "") == "human"


def changed_rows(records: dict[str, dict], sha_of: Callable[[str, int], str | None]) -> tuple[list[str], list[str]]:
    """带 ``page_sha256`` 的行对现行页图核一遍 → (页图换过的 id, 查不到现行摘要的 id)。
    `sha_of(册, 页)` 给现行原图的 sha256。撤库用：换过图的只列清单不撤；查不到的照旧生效（同 manager）。"""
    changed, unknown = [], []
    for iid, rec in records.items():
        if not rec.get("page_sha256"):
            continue
        parts = str(iid).removeprefix("v2:").split(":")
        try:
            vol, page = parts[0], int(parts[1])
        except (IndexError, ValueError):
            unknown.append(iid)
            continue
        cur = sha_of(vol, page)
        if not cur:
            unknown.append(iid)
        elif str(rec["page_sha256"]).strip().lower() != str(cur).lower():
            changed.append(iid)
    return changed, unknown


def page_gate(records: dict[str, dict], page: int,
              page_sha: Callable[[], str | None]) -> tuple[dict[str, dict], dict[str, dict], frozenset[str]]:
    """本页带 ``page_sha256`` 的行对现行原图核一遍 → (规则行里失效的, 人裁行里失效的, 摘要取不到的 id)。

    本页没有带摘要的行时不调 `page_sha`。前两项是 {id: {reason, row_sha, page_sha}}。"""
    stamped = {k: v for k, v in records.items() if v.get("page_sha256") and _page_of(k) == page}
    if not stamped:
        return {}, {}, frozenset()
    cur = page_sha()
    if not cur:
        return {}, {}, frozenset(stamped)
    rule, human = {}, {}
    for k, v in stamped.items():
        if str(v["page_sha256"]).strip().lower() == cur.lower():
            continue
        info = {"reason": v.get("reason"), "row_sha": str(v["page_sha256"])[:12], "page_sha": cur[:12]}
        (human if _is_human_row(v) else rule)[k] = info
    return rule, human, frozenset()


def excluded_ids(path: str | Path | None = None,
                 origins: tuple[str, ...] | None = None) -> frozenset[str]:
    """排除名单的实例 id 集合；`origins` 可只取某几个来源（如只取 human）。"""
    ex = load_exclusions(path)
    if origins is None:
        return frozenset(ex)
    return frozenset(k for k, v in ex.items() if v.get("origin") in origins)
