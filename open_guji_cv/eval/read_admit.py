"""放行通道体检（CV3，2026-12-22）：每册 `char_decide` 的放行格，按通道统计「放的字和库首位不同」的占比。

纯函数，读 `<vol>/char_decide/pNNNN.json` 和同册 `<vol>/glyph_match/pNNNN.json`（char_decide 不带候选，库首位要读 glyph_match
的 `candidates[0]`，两个产物按格 id 成对取）。**不读金标、不重跑任何步、不写库**；返回每通道一行 `ChannelRow`。

口径：
- **库首位读哪份**：`char_decide.alt_cols` 里的列（定字步换用了备选切法），读 `glyph_match.alt_columns` 同列（按 `alt_id`，缺省 a1）；其余列读主切法 `columns`。两份的格编号、首位和分差都可能不同，不能混读。
- 只数 `admit` 为真且有放行字的格；人裁格（`channel=="human"`）与印章（`seal`）单列，不进「放行字≠库首位」。
  `channel=="human"` 里混有 level=ai 的 AI 钉，要分开须传 `ai_cells`（册内 `feedback/decisions/<册>.jsonl` 里 level=ai 的格 id 集合），
  这些格也单列为 `ai_pin`。
- witness3 的库首位取 `evidence.lane.lib`（放行字＝`lane.ref` 时），其余通道取 glyph_match 候选首位。
- `norm`：书级码位归一表 `{另一码位: 本书写的字}`（如三国志 `别→別`，用户 11-10 定「真归一」）；库首位和放行字都先过它再比，归一后相同的不算「不同」。不给就不归一。
- 异体对用 `seed_admit_pick.is_variant_pair`，形近对用 `near_registry.groups_of(types="near")`，不另抄判法。
- **tie_gap 不是通道**（产物里没有标记）：按 `推算 tie_gap` 列反推——放行字在候选里、cov 差 ≤ gap、放行字≠库首位、两字同属 near 组或 variant 组；
  标「推算」，不是产物事实。开关开没开看 `char_decide/_manifest.jsonl` 的 `param_parts`（没有 `match_ref_tie_gap` 键＝关）。
- **同一列两个产物的格 id 序列必须一致才取库首位**；不一致的列（如脉经 4 的 glyph_match 从 slot 3 起、char_decide 从 slot 1 起）这些放行格计 `mismatch_cells`，不进 `with_top`，免得拿到别格的候选报出假差异。
- 没有 glyph_match 产物的册只出通道放行数，`diff_top` 记 None（不写 0）。
"""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

TIE_GAP = 0.003


def _alt_map(raw) -> dict:
    from ..products.alt_id import alt_cols_map
    return alt_cols_map(raw)


@dataclass
class ChannelRow:
    channel: str
    admitted: int = 0
    with_top: int = 0            # 能取到库首位的放行格数（diff_top 的分母）
    diff_top: int = 0            # 放行字≠库首位
    variant: int = 0             # 其中异体对
    near: int = 0                # 其中形近对
    other: int = 0               # 其中既非异体也非形近（不同字）
    tie_inferred: int = 0        # 推算：tie_gap 路径（见模块头）
    out_of_top5: int = 0         # 放行字不在候选里
    mismatch_cells: int = 0      # 所在列两个产物的格 id 序列不一致，不取库首位（不进 with_top）
    ids_sample: list = field(default_factory=list)   # 前 20 个 diff 格 id（供抽样）


def _pairs(a: str, b: str) -> tuple[bool, bool]:
    from ..groups import near_registry as nr
    from ..steps.seed_admit_pick import is_variant_pair
    reg = nr.load()
    near = bool({g.id for g in reg.groups_of(a, types="near")} & {g.id for g in reg.groups_of(b, types="near")})
    return is_variant_pair(a, b), near


def admit_stats(vol_dir: str | Path, ai_cells: set | None = None,
                tie_gap: float = TIE_GAP, norm: dict | None = None) -> dict[str, ChannelRow]:
    vol = Path(vol_dir)
    rows: dict[str, ChannelRow] = defaultdict(lambda: ChannelRow(""))
    ai_cells = ai_cells or set()
    nm = norm or {}                    # 书级码位归一表（`<数据目录>/<ws>/config/codepoints.yaml` 的 `codepoints:`）：库形先归一再比，不当信号
    gm_dir = vol / "glyph_match"
    for f in sorted((vol / "char_decide").glob("p[0-9][0-9][0-9][0-9].json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        d = d.get("char_decide", d)
        cand: dict[str, list] = {}
        gm_ids: dict = {}
        g = gm_dir / f.name
        have_gm = g.is_file()
        if have_gm:
            dg = json.loads(g.read_text(encoding="utf-8"))
            dg = dg.get("glyph_match", dg)
            cols_main = {col.get("col"): col for col in dg.get("columns", [])}
            cols_alt = {(col.get("col"), col.get("alt_id") or "a1"): col for col in dg.get("alt_columns", [])}
            alt_use = _alt_map(d.get("alt_cols"))      # char_decide 换用备选切法的列 {列: alt_id}
            for cn, col in cols_main.items():
                if cn in alt_use:
                    col = cols_alt.get((cn, alt_use[cn]), col)   # 换列：库首位读 alt_columns 同列（按 alt_id）
                gm_ids[cn] = [c["id"] for c in col.get("chars", [])]
                for c in col.get("chars", []):
                    cand[c["id"]] = c.get("candidates") or []
        for col in d.get("columns", []):
            col_ok = gm_ids.get(col.get("col")) == [c["id"] for c in col.get("chars", [])]
            for c in col.get("chars", []):
                if not c.get("admit") or not c.get("char"):
                    continue
                ch = c.get("channel") or "?"
                if ch == "human" and c["id"] in ai_cells:
                    ch = "ai_pin"
                r = rows[ch]
                r.channel = ch
                r.admitted += 1
                if ch in ("human", "ai_pin", "seal"):
                    continue
                cs = cand.get(c["id"])
                if not have_gm or not cs:
                    continue
                if not col_ok:               # 同一列两产物格编号不同（实测脉经 4 有 35/984 列）：按 id 取会拿到别格的候选
                    r.mismatch_cells += 1
                    continue
                top, out = cs[0][0], c["char"]
                if ch == "witness3":
                    ln = (c.get("evidence") or {}).get("lane") or {}
                    if ln.get("lib") and ln.get("ref") == out:
                        top = ln["lib"]
                top, out = nm.get(top, top), nm.get(out, out)
                r.with_top += 1
                if top == out:
                    continue
                r.diff_top += 1
                if len(r.ids_sample) < 20:
                    r.ids_sample.append(c["id"])
                v, n = _pairs(top, out)
                if v:
                    r.variant += 1
                elif n:
                    r.near += 1
                else:
                    r.other += 1
                cm = {a: float(b) for a, b in cs}
                if out not in cm:
                    r.out_of_top5 += 1
                elif top in cm and (v or n) and cm[top] - cm[out] <= tie_gap:
                    r.tie_inferred += 1
    return dict(rows)


def to_rows(stats: dict[str, ChannelRow]) -> list[dict]:
    out = []
    for ch, r in sorted(stats.items()):
        out.append({"channel": ch, "admitted": r.admitted, "with_top": r.with_top, "diff_top": r.diff_top,
                    "diff_rate": (r.diff_top / r.with_top) if r.with_top else None,
                    "variant": r.variant, "near": r.near, "other": r.other,
                    "tie_inferred": r.tie_inferred, "out_of_top5": r.out_of_top5,
                    "mismatch_cells": r.mismatch_cells})
    return out
