"""读口／数据契约切换登记表（config/data_cutovers.yaml）的只读入口。

给交单预检、看板用：问「某个 cv 版本在某个时刻跑某些步，有没有踩到已发生的切换」。
本模块不进任何 Step 的指纹（只读配置、不影响产物）。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import yaml

_PATH = Path(__file__).resolve().parents[2] / "config" / "data_cutovers.yaml"
FIELDS = ("id", "at", "kind", "what", "min_cv", "min_manager", "steps", "books", "symptom", "guard", "evidence")
KINDS = ("reader", "format", "config_key")


@dataclass(frozen=True)
class Cutover:
    id: str
    at: datetime
    kind: str
    what: str
    min_cv: str
    min_manager: str | None
    steps: tuple[str, ...] | str
    books: tuple[str, ...] | str
    symptom: str
    guard: str | None
    evidence: str


def _ver(v: str) -> tuple[int, ...]:
    core = str(v).lstrip("v").split("+")[0].split(".dev")[0]
    return tuple(int(x) for x in core.split(".")[:3])


def _when(s: str) -> datetime:
    return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(timezone.utc)


def load(path: Path | None = None) -> list[Cutover]:
    raw = yaml.safe_load((path or _PATH).read_text(encoding="utf-8")) or {}
    out = []
    for r in raw.get("cutovers") or []:
        steps = r["steps"] if r["steps"] == "all" else tuple(r["steps"])
        books = r["books"] if r["books"] == "all" else tuple(r["books"])
        out.append(Cutover(r["id"], _when(r["at"]), r["kind"], r["what"], str(r["min_cv"]),
                           None if r.get("min_manager") is None else str(r["min_manager"]),
                           steps, books, r["symptom"], r.get("guard"), r["evidence"]))
    return out


def violations(cv_version: str, *, at: datetime | str, steps: Iterable[str] | None = None,
               book: str | None = None, path: Path | None = None) -> list[Cutover]:
    """返回 cv_version 在 at 时刻跑 steps（None＝整条）、book 时踩到的切换（at 已过且版本低于 min_cv）。"""
    when = _when(at) if isinstance(at, str) else at
    want = None if steps is None else set(steps)
    hit = []
    for c in load(path):
        if when < c.at or _ver(cv_version) >= _ver(c.min_cv):
            continue
        if c.books != "all" and book is not None and book not in c.books:
            continue
        if c.steps != "all" and want is not None and not (want & set(c.steps)):
            continue
        hit.append(c)
    return hit
