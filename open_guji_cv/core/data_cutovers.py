"""cv 版本契约表（config/data_cutovers.yaml）的只读入口：读口切换＋cv→最低 manager。

给交单预检（manager）、看板用。本模块不进任何 Step 的指纹（只读配置、不影响产物）。
- `violations(cv, at=…)`：某个 cv 版本在某个时刻跑某些步，踩到了哪些已生效的读口切换。
- `min_manager(cv)`：这个 cv 版本要配的最低 manager（表里 cv ≤ 它的各行取最高）。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import yaml

_PATH = Path(__file__).resolve().parents[2] / "config" / "data_cutovers.yaml"
FIELDS = ("id", "cv", "min_manager", "code", "at", "kind", "what", "steps", "books", "symptom", "guard", "evidence")
KINDS = ("reader", "format", "config_key")


@dataclass(frozen=True)
class Cutover:
    id: str
    cv: str
    min_manager: str | None
    code: str
    at: datetime | None
    kind: str
    what: str
    steps: tuple[str, ...] | str
    books: tuple[str, ...] | str
    symptom: str
    guard: str | None
    evidence: str


def ver(v: str) -> tuple[int, ...]:
    core = str(v).strip().lstrip("v").split("+")[0].split(".dev")[0].split("rc")[0]
    return tuple(int(x) for x in core.split(".")[:3])


def _when(s) -> datetime | None:
    if s is None:
        return None
    if isinstance(s, datetime):
        return s.astimezone(timezone.utc)
    return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(timezone.utc)


def load(path: Path | None = None) -> list[Cutover]:
    raw = yaml.safe_load((path or _PATH).read_text(encoding="utf-8")) or {}
    out = []
    for r in raw.get("cutovers") or []:
        steps = r["steps"] if r["steps"] == "all" else tuple(r["steps"])
        books = r["books"] if r["books"] == "all" else tuple(r["books"])
        out.append(Cutover(r["id"], str(r["cv"]), None if r.get("min_manager") is None else str(r["min_manager"]),
                           r["code"], _when(r.get("at")), r["kind"], r["what"], steps, books,
                           r["symptom"], r.get("guard"), r["evidence"]))
    return out


def _hits(c: Cutover, steps, book) -> bool:
    if c.books != "all" and book is not None and book not in c.books:
        return False
    if c.steps != "all" and steps is not None and not (set(steps) & set(c.steps)):
        return False
    return True


def violations(cv_version: str, *, at: datetime | str, steps: Iterable[str] | None = None,
               book: str | None = None, path: Path | None = None) -> list[Cutover]:
    """读口切换：at 时刻已生效、而 cv_version 低于该行 cv、且跑到受影响步（steps=None＝整条）的各行。"""
    when = _when(at)
    want = None if steps is None else set(steps)
    return [c for c in load(path)
            if c.at is not None and when >= c.at and ver(cv_version) < ver(c.cv) and _hits(c, want, book)]


def min_manager(cv_version: str, *, path: Path | None = None) -> str | None:
    """cv_version 要配的最低 manager：表里 cv ≤ cv_version 且写了 min_manager 的各行取最高；没有要求返回 None。"""
    need = [c.min_manager for c in load(path) if c.min_manager and ver(c.cv) <= ver(cv_version)]
    return max(need, key=ver) if need else None
