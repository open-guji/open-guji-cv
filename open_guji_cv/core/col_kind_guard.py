"""`col_kind_pages` 点名版心列的推库前保险（CV0 令，2026-12-22；ai-team domain/CV/A22/整列漏切与文本丢失守恒监控方案-2026-12-22/）。

背景：版心点名（`border_detect.col_kind_pages {页: {列号: banxin}}`／`page_kinds.banxin_cols`）会让那一列整列不切。
点错列（我先前给三国志左缘页写「版心列 1」，那 15 页整页根本没有版心）会把整列真字清掉，而且不报错。

本模块是**纯函数、只读**：拿「点名」和「现包」（点名之前切出来的产物）＋人裁事件，逐列判能不能点。拒点条件任一：
  1. ``admitted``：点名那列在现包 char_decide 里已放行（``admit``）≥ ``ADMIT_MIN`` 个字；
  2. ``human``：那一列有人裁事件（事件 ``level`` 不是 ``ai``；AI 文意放行不算，三国志 14:111 的「書」是 AI 放行，不拦）；
  3. ``no_cells``：那一列在现包里一个字格都没有（多半「弹性 DP 无解」）——没有字可核对，无法证明它是版心，按「无证据」拦。
逐页写明理由才放行（``reasons`` 里 ``"页:列"`` 或 ``"页"`` 对应一句非空的话）；放行记录仍列出，不静默。

阈值依据（12-22 三国志 ★main 包实测，fixture 见 tests/core/fixtures/col_kind_guard_pages.json）：
  - 已核对的 17 页点名列：现包已放行字 0–4（最大 4：08:63、14:84），格数 9–22，人裁 0（14:111 有 1 个 AI 级放行，provenance=human 但事件 level=ai）→ 全过；
  - 15 页无版心页（原图整页没有版心）上误点第 1 列：6 页有 21–42 个已放行字，9 页是 0 格（弹性 DP 无解）→ 全拦。
  ``ADMIT_MIN=5`` 贴着 17 页最大值 4，余量只有 1；后续有版心页放行字数到 5 的，用 ``reasons`` 逐页放行并回报阈值。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

ADMIT_MIN = 5          # 点名列现包已放行字 ≥ 此数 → 拦
MIN_REASON_CHARS = 4   # 放行理由至少这么多字（挡空话「ok」）


def parse_declared(obj) -> dict[int, list[int]]:
    """把各种点名写法统一成 ``{页: [列号…]}``。接受：
    ``{页: {列号: "banxin"}}``（border_detect.col_kind_pages）、``{页: [列号…]}``（page_kinds.banxin_cols）、
    页级开关表的行（list[dict]，取 ``set.col_kind_pages``／``set.page_kinds.banxin_cols``／``set.banxin_cols``）。非 banxin 的值忽略。"""
    out: dict[int, set[int]] = {}

    def add(page, cols):
        if isinstance(cols, dict):
            cols = [c for c, k in cols.items() if str(k) == "banxin"]
        elif isinstance(cols, (int, str)):
            cols = [cols]
        for c in cols or []:
            out.setdefault(int(page), set()).add(int(c))

    def from_map(m):
        for page, cols in (m or {}).items():
            for p in _expand_pages(page):
                add(p, cols)

    if isinstance(obj, dict):
        from_map(obj)
    else:
        for row in obj or []:
            st = row.get("set") or {}
            pages = _expand_pages(row.get("pages", []))
            for key in ("col_kind_pages",):
                for p in pages:      # 行级：set.col_kind_pages 的键是页，值是 {列: 种类}
                    v = (st.get(key) or {})
                    if str(p) in {str(k) for k in v}:
                        add(p, v.get(p) or v.get(str(p)))
            from_map((st.get("page_kinds") or {}).get("banxin_cols"))
            from_map(st.get("banxin_cols"))
    return {p: sorted(c) for p, c in out.items()}


def _expand_pages(pages) -> list[int]:
    out: list[int] = []
    for p in pages if isinstance(pages, (list, tuple, set)) else [pages]:
        s = str(p).strip()
        if "-" in s:
            a, b = s.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(s))
    return out


def column_evidence(decide_cols: Iterable[dict] | None, col: int) -> dict:
    """现包 char_decide 某页的某列证据：``{"n_cells", "admitted": [{id, char, provenance}], "error"}``。列不在包里按 0 格。"""
    for c in decide_cols or []:
        if int(c.get("col", -1)) == int(col):
            chars = c.get("chars") or []
            adm = [{"id": x.get("id"), "char": x.get("char"), "provenance": x.get("provenance") or ""} for x in chars if x.get("admit")]
            return {"n_cells": len(chars), "admitted": adm, "error": c.get("error")}
    return {"n_cells": 0, "admitted": [], "error": "列不在包里"}


def human_events(decision_rows: Iterable[dict] | None, page: int, col: int) -> list[dict]:
    """这一列上的人裁事件：``cell_key`` 形如 ``册:页:列:格``，``level`` 不是 ``ai``、``kind`` 不是 ``void`` 的。"""
    out = []
    for r in decision_rows or []:
        parts = str(r.get("cell_key") or "").split(":")
        if len(parts) < 4 or parts[1] != str(page) or parts[2] != str(col):
            continue
        if (r.get("level") or "") == "ai" or r.get("kind") == "void":
            continue
        out.append({"cell_key": r.get("cell_key"), "level": r.get("level"), "kind": r.get("kind"), "value": r.get("value")})
    return out


def load_decisions(feedback_dir: Path | str, book: str) -> list[dict]:
    """读 ``<feedback>/decisions/<册>.jsonl``（没有就空表）。"""
    p = Path(feedback_dir) / "decisions" / f"{book}.jsonl"
    rows = []
    if p.is_file():
        for ln in p.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if ln:
                try:
                    rows.append(json.loads(ln))
                except ValueError:
                    continue
    return rows


@dataclass
class Finding:
    page: int
    col: int
    why: list[str] = field(default_factory=list)      # admitted / human / no_cells
    n_cells: int = 0
    admitted: list[dict] = field(default_factory=list)
    human: list[dict] = field(default_factory=list)
    allowed_by: str | None = None                      # 逐页理由放行时的那句话

    @property
    def blocked(self) -> bool:
        return bool(self.why) and not self.allowed_by

    def line(self) -> str:
        chars = "".join(str(x.get("char") or "?") for x in self.admitted)
        s = f"{self.page}:{self.col} 点名版心列：{'/'.join(self.why) or '通过'}（现包 {self.n_cells} 格，已放行 {len(self.admitted)} 字"
        if chars:
            s += f"「{chars}」"
        if self.human:
            s += f"，人裁 {len(self.human)} 条 " + ",".join(str(h['cell_key']) for h in self.human[:6])
        s += "）"
        if self.allowed_by:
            s += f"；已放行，理由：{self.allowed_by}"
        return s


def check(declared: dict[int, list[int]], decide_pages: Callable[[int], list[dict] | None],
          decisions: Iterable[dict] | None = None, reasons: dict[str, str] | None = None,
          admit_min: int = ADMIT_MIN) -> list[Finding]:
    """逐页逐列检查。``decide_pages(页)`` 返回现包 char_decide 该页的 ``columns``（没有包返回 None，按 0 格 → 拦）。"""
    decisions = list(decisions or [])
    reasons = {str(k): v for k, v in (reasons or {}).items()}
    out: list[Finding] = []
    for page in sorted(declared):
        cols = decide_pages(page)
        for col in declared[page]:
            ev = column_evidence(cols, col)
            hum = human_events(decisions, page, col)
            f = Finding(page=page, col=col, n_cells=ev["n_cells"], admitted=ev["admitted"], human=hum)
            if len(ev["admitted"]) >= admit_min:
                f.why.append("admitted")
            if hum:
                f.why.append("human")
            if ev["n_cells"] == 0:
                f.why.append("no_cells")
            if f.why:
                why = reasons.get(f"{page}:{col}") or reasons.get(str(page))
                if why and len(str(why).strip()) >= MIN_REASON_CHARS:
                    f.allowed_by = str(why).strip()
            out.append(f)
    return out
