"""逐列字数表（row_segment `col_slots`）：拿上一遍产物的识字候选与参校本对位，反推每列实际字数（CV2，2026-11-30，脉经 Q2）。

起因：脉经每列实际 19–22 字，管线按册的 `chars_per_line`（20）硬切。21 字列后半列每格错半字、有一格并两字；19 字列有一个
字被劈成两格。参校本（Kanripo 元本）不是逐列本，行款对不上，给不了现成的逐列格位表；但上一遍切出来的格大多数认得对，
把这一页的识字候选按读序与参校本对位，一列落了几个参校字就数得出来。

做法（一页一次）：
1. 读上一遍产物包的 row_segment（主切法的格，读序）与 glyph_match（每格前 K 个候选字）；
2. 用每格首选字的三连字在参校本里投票找这一页的大致位置，再做半全局对位（格全用、参校本两头免费；参校字落在这格的
   候选里算对上）。为了数清本页末列，把下一页首列的格接在后面一起对；
3. 逐列看对位：`=` 对上、`x` 读不上、`+` 多出一格（参校本没有这个字）、`-` 参校本多一个字（没有格）。
4. 只收**证据够硬**的列，其余不写表（照 20 格切）：
   - 上一遍这一列全是正文格（没有小注、不是职名列、不是人钉列），而且切满（格数＝上一遍的正文格数）；
   - 本列首格、下一列首格都对上（列的两头钉住了，中间差的字数才可信）；
   - 整列只有一处 `+` 或 `-`，而且紧挨着一格 `x`。切错的列是这个样子：并了两字的那格读不上、旁边参校本多出一个字；
     劈开的字两半都读不上。参校本异文（本书多一字或少一字）则是孤零零一处 `+`／`-`、两边都对上，不收；
     一列里两处以上增减的（小注「一作某」「一本云」落在正文列里、职名列）也不收。
5. 表行 `{vol, page, col, n, at}`：`n`＝上一遍格数 ± 1，`at`＝读不上的那格是第几格（row_segment 图像复核用）。

    python scripts/ref_col_slots.py --pack <产物包>/<册> --ref <参校本.txt> --vol 2 --out corpus/<书>_col_slots_2.jsonl [--report r.tsv]

表只是提议：row_segment 套表时还要过图像复核（表说多一格的列，`at` 那格附近要真有叠着两个字的高格，见 `col_slots`）——
列末并排两个小字的小注（「千金」），参校本数成两个字，对位上和并格一个样，只有看图分得开。
换了上游切法（列带、列端）后表里的列号、页号不变，可以沿用；参校本或册的版式行数变了要重出。
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import re
from pathlib import Path

import numpy as np

NGRAM = 3
WINDOW_BIN = 40
MIN_VOTES = 5
#: 对位打分：对上、读不上、多出一格、参校本多一字
S_EQ, S_SUB, S_EXTRA, S_MISS = 2.0, -1.0, -2.0, -2.0


def load_ref(path: Path) -> str:
    return "".join(ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if not ln.startswith("#"))


def page_cells(pack: Path, page: int, topk: int = 5):
    """主切法的格（读序）与列信息。返回 (cells, cols)：cells＝[(列, 格号＋半格, 候选集合, 首选)]，
    cols＝{列: {flags, n_body, pure, n_cells}}；这一页没有识字产物返回 None。"""
    fr, fg = pack / "row_segment" / f"p{page:04d}.json", pack / "glyph_match" / f"p{page:04d}.json"
    if not fr.exists() or not fg.exists():
        return None
    rs = json.loads(fr.read_text())["cells"]
    cand: dict[tuple[int, str], list[str]] = {}
    for c in json.loads(fg.read_text())["glyph_match"]["columns"]:
        for ch in c["chars"]:
            p = ch["id"].split(":")
            cand[(int(p[2]), p[3])] = [x[0] for x in (ch.get("candidates") or [])[:topk]]
    cells, cols = [], {}
    for c in rs["columns"]:
        cs = sorted((x for x in c["cells"] if x["kind"] not in ("blank", None)), key=lambda x: x.get("order", 0))
        cols[c["col"]] = {"flags": c.get("flags") or [], "n_body": c.get("n_body_slots") or 0,
                          "pure": bool(cs) and all(x["kind"] == "char" for x in cs), "n_cells": len(cs)}
        for x in cs:
            v = cand.get((c["col"], f"{x['slot']}{x['sub'] or ''}"), [])
            cells.append((c["col"], f"{x['slot']}{x['sub'] or ''}", set(v), v[0] if v else ""))
    return cells, cols


def ngram_index(ref: str) -> dict[str, list[int]]:
    pos = collections.defaultdict(list)
    for i in range(len(ref) - NGRAM + 1):
        pos[ref[i:i + NGRAM]].append(i)
    return pos


def find_window(top1: list[str], pos: dict[str, list[int]]) -> int | None:
    votes: collections.Counter = collections.Counter()
    for i in range(len(top1) - NGRAM + 1):
        g = "".join(top1[i:i + NGRAM])
        if len(g) == NGRAM:
            for p in pos.get(g, ()):
                votes[(p - i) // WINDOW_BIN] += 1
    if not votes:
        return None
    b, v = votes.most_common(1)[0]
    if v + votes.get(b - 1, 0) + votes.get(b + 1, 0) < MIN_VOTES:
        return None
    return b * WINDOW_BIN


def align(cells, ref: str, lo: int, hi: int) -> list[tuple[int | None, int | None]]:
    """半全局对位（格全用，ref[lo:hi] 两头免费）。返回路径 [(格下标|None, 参校下标|None)]。"""
    r = ref[lo:hi]
    n, m = len(cells), len(r)
    s = np.full((n + 1, m + 1), -1e9)
    b = np.zeros((n + 1, m + 1), np.int8)
    s[0, :] = 0
    for i in range(1, n + 1):
        s[i, 0] = s[i - 1, 0] + S_EXTRA
        b[i, 0] = 1
        cs = cells[i - 1][2]
        for j in range(1, m + 1):
            d = s[i - 1, j - 1] + (S_EQ if r[j - 1] in cs else S_SUB)
            u = s[i - 1, j] + S_EXTRA
            l_ = s[i, j - 1] + S_MISS
            if d >= u and d >= l_:
                s[i, j], b[i, j] = d, 0
            elif l_ >= u:
                s[i, j], b[i, j] = l_, 2
            else:
                s[i, j], b[i, j] = u, 1
    j, i, path = int(np.argmax(s[n])), n, []
    while i > 0:
        if b[i, j] == 0:
            path.append((i - 1, lo + j - 1))
            i, j = i - 1, j - 1
        elif b[i, j] == 1:
            path.append((i - 1, None))
            i -= 1
        else:
            path.append((None, lo + j - 1))
            j -= 1
    path.reverse()
    return path


def column_ops(cells, path, ref: str) -> dict[int, list[tuple[str, str, str]]]:
    """逐列的对位记号 [(记号, 参校字, 首选字)]。列界上的 `-`（参校本多的字）归上一列：下一列首格对上时，
    它前面多出来的字不可能是下一列的（列首贴着上版框，起点是钉死的）。页首第一格之前的不算。"""
    ops: dict[int, list] = collections.defaultdict(list)
    pending: list[int] = []
    prev = None
    for ci, ri in path:
        if ci is None:
            pending.append(ri)
            continue
        col = cells[ci][0]
        if pending and prev is not None:
            ops[prev if prev != col else col] += [("-", ref[x], "") for x in pending]
        pending = []
        if ri is None:
            ops[col].append(("+", "", cells[ci][3]))
        else:
            ops[col].append(("=" if ref[ri] in cells[ci][2] else "x", ref[ri], cells[ci][3]))
        prev = col
    return ops


def decide(ops: list, col: dict, next_ops: list | None) -> tuple[int | None, str]:
    """一列的结论：(表的格数或 None, 原因)。"""
    marks = [o[0] for o in ops]
    cell_marks = [m for m in marks if m != "-"]
    n_cells = len(cell_marks)
    gaps = [i for i, m in enumerate(marks) if m in "+-"]
    d = marks.count("-") - marks.count("+")
    if not gaps:
        return None, "格数与参校字数相同"
    if any(k in f for f in col["flags"] for k in ("roster", "manual", "jiazhu")) or not col["pure"]:
        return None, "有小注／职名／人钉"
    if not cell_marks or cell_marks[0] != "=" or not next_ops or next((o[0] for o in next_ops if o[0] != "-"), "") != "=":
        return None, "列两头没钉住"
    if len(gaps) != 1:
        return None, f"{len(gaps)} 处增减（小注落在正文列或对位不稳）"
    g = gaps[0]
    if not any(0 <= k < len(marks) and marks[k] == "x" for k in (g - 1, g + 1)):
        return None, "增减处两边都读得上（参校本异文）"
    if n_cells != col["n_body"]:
        return None, "没切满的短列（格数改不动它）"
    return n_cells + d, "并格" if d > 0 else "劈字"


def at_cell(ops: list) -> int:
    """增减处挨着的那格读不上的格是第几格（1 起）。"""
    marks = [o[0] for o in ops]
    g = next(i for i, m in enumerate(marks) if m in "+-")
    x = next(k for k in (g + 1, g - 1) if 0 <= k < len(marks) and marks[k] == "x")
    return sum(1 for m in marks[:x] if m != "-") + 1


def build(pack: Path, ref: str, vol: str, pages: list[int] | None = None):
    pos = ngram_index(ref)
    all_pages = sorted(int(re.search(r"p(\d+)", f).group(1)) for f in glob.glob(str(pack / "row_segment" / "p*.json")))
    rows, report = [], []
    for k, pg in enumerate(all_pages):
        if pages and pg not in pages:
            continue
        pc = page_cells(pack, pg)
        if pc is None or len(pc[0]) < 8:
            continue
        cells, cols = pc
        # 下一页首列接在后面（列号记 0），本页末列才有「下一列首格」可看
        nxt = page_cells(pack, all_pages[k + 1]) if k + 1 < len(all_pages) else None
        tail = []
        if nxt and nxt[0]:
            c0 = nxt[0][0][0]
            tail = [(0, s, cs, t) for (c, s, cs, t) in nxt[0] if c == c0]
        w = find_window([c[3] for c in cells], pos)
        if w is None:
            report.append((pg, 0, "", "", "本页在参校本里找不到位置"))
            continue
        ext = cells + tail
        path = align(ext, ref, max(0, w - 80), min(len(ref), w + len(ext) + 160))
        ops = column_ops(ext, path, ref)
        order = [c for c in dict.fromkeys(c[0] for c in ext)]
        for i, c in enumerate(order):
            if c == 0:
                continue
            n, why = decide(ops[c], cols[c], ops[order[i + 1]] if i + 1 < len(order) else None)
            txt = " ".join(f"{m}{r}" + (f"/{t}" if m in "x+" else "") for m, r, t in ops[c])
            if n is not None:
                rows.append({"vol": vol, "page": pg, "col": c, "n": n, "at": at_cell(ops[c]), "why": why,
                             "n_prev": cols[c]["n_cells"]})
            if any(m in "+-" for m, _, _ in ops[c]):
                report.append((pg, c, n or "", why, txt))
    return rows, report


def header(pack: Path, ref_path: Path, vol: str, version: str, pack_label: str | None = None) -> dict:
    """表头（表的首行）：版本号＋来源。row_segment 开 `col_slots` 时查这一行，缺了拒跑。"""
    import hashlib
    from datetime import date

    from open_guji_cv.core.cv_version import describe
    __version__ = describe()[0] or "unknown"
    label = pack_label
    if not label:
        meta = pack / ".pack.json"
        label = json.loads(meta.read_text(encoding="utf-8")).get("label") if meta.exists() else None
    if not label:
        raise SystemExit("产物包没有 .pack.json 的 label，用 --pack-label 写明这张表是从哪个包出的")
    if not str(version).strip():
        raise SystemExit("--table-version 不能为空")
    return {"_table": "col_slots", "version": str(version).strip(), "for_vol": vol,
            "source": {"pack_label": label, "cv_version": __version__,
                       "ref_sha256": hashlib.sha256(ref_path.read_bytes()).hexdigest(), "ref_name": ref_path.name},
            "generated": date.today().isoformat()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pack", required=True, help="上一遍的产物包册目录（含 row_segment/、glyph_match/）")
    ap.add_argument("--ref", required=True, help="参校本纯文本（# 开头的行是注释）")
    ap.add_argument("--vol", required=True, help="册名（表行的 vol）")
    ap.add_argument("--out", required=True, help="表（jsonl）")
    ap.add_argument("--table-version", required=True,
                    help="表的版本号（写进表头；换了产物包、cv 版本或参校本就要出新版本号）")
    ap.add_argument("--pack-label", help="产物包 label（缺省读 <pack>/.pack.json 的 label）")
    ap.add_argument("--report", help="逐列对位明细（tsv，只列格数与参校字数不等的列）")
    a = ap.parse_args()
    rows, report = build(Path(a.pack), load_ref(Path(a.ref)), a.vol)
    head = header(Path(a.pack), Path(a.ref), a.vol, a.table_version, a.pack_label)
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in [head, *rows]), encoding="utf-8")
    if a.report:
        Path(a.report).write_text("page\tcol\tn\twhy\tops\n" + "".join("\t".join(map(str, r)) + "\n" for r in report),
                                  encoding="utf-8")
    by = collections.Counter(r["n"] for r in rows)
    print(f"{a.vol}：{len(rows)} 列进表（{dict(sorted(by.items()))}），格数与参校字数不等的列共 {len(report)} → {a.out}")


if __name__ == "__main__":
    main()
