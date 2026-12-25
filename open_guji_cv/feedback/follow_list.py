"""跟随格名单读口（CV0 2026-12-25）：人裁当时这一格没在页上展示、用户跟着同簇点的格。
裁定不降级，只是不当字形库新刻例、借库样本、考题。真源只有一份：guji-manager 仓 `tools/dianjiao/ai_hold/跟随格.tsv`
（tab 分隔：ws、册、u、批名、备注，# 开头是注释；按 ws＋册＋u 认，册号 4／04 都行）。中心库不加标记，所以只认 follow 字段拦不到。

名单来源（按序）：环境变量 ``GUJI_FOLLOW_LIST`` 指的文件；``guji_manager.follow_mark`` 的读口（装了 manager 时）。
都读不到时 ``load_follow_list`` **抛 FollowListUnavailable**（不当成没有跟随格）；调用方想继续就显式 ``on_missing="warn"``。
不进任何 Step 的 code_deps。
"""
from __future__ import annotations

import os
import warnings
from pathlib import Path


class FollowListUnavailable(RuntimeError):
    pass


def _norm_vol(v: str) -> str:
    v = str(v).strip()
    return str(int(v)) if v.isdigit() else v.lower().removeprefix("vol").lstrip("0") or v


def parse_follow_tsv(text: str) -> set[tuple[str, str, int]]:
    out = set()
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        p = line.split("\t")
        if len(p) < 3 or not p[2].strip().isdigit():
            continue
        out.add((p[0].strip(), _norm_vol(p[1]), int(p[2])))
    return out


def load_follow_list(on_missing: str = "raise") -> set[tuple[str, str, int]]:
    """{(ws, 册, u)}。读不到：``raise``（缺省）抛 FollowListUnavailable；``warn`` 告警并返回空集。"""
    p = os.environ.get("GUJI_FOLLOW_LIST")
    if p and Path(p).is_file():
        return parse_follow_tsv(Path(p).read_text(encoding="utf-8"))
    try:                                           # manager 的读口（真源在 manager 仓）
        from guji_manager import follow_mark as fm   # type: ignore
        rows = getattr(fm, "load_follow_rows", None) or getattr(fm, "follow_rows", None)
        if rows:
            return {(r[0], _norm_vol(r[1]), int(r[2])) for r in rows()}
    except Exception:
        pass
    msg = "读不到跟随格名单（设 GUJI_FOLLOW_LIST 指向 manager 仓 tools/dianjiao/ai_hold/跟随格.tsv，或装带读口的 guji-manager）"
    if on_missing == "warn":
        warnings.warn(msg)
        return set()
    raise FollowListUnavailable(msg)


def is_follow_cell(follow: set, ws: str, book: str, u) -> bool:
    try:
        return (ws, _norm_vol(book), int(u)) in follow
    except (TypeError, ValueError):
        return False


def follow_cells_for_ws(ws: str, on_missing: str = "raise") -> frozenset:
    """名单里属于本工作区的 {(册, u)}（册号归一）；给 `gold_filter.event_follow(follow_cells=)`、`human_truth.is_human_truth(follow_cells=)` 用。"""
    return frozenset((b, u) for w, b, u in load_follow_list(on_missing) if w == ws)
