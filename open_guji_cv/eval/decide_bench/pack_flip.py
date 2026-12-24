"""定字翻转回放（人口层，CV4 2026-12-17，复盘 P0-2）：同一批书，旧、新两份收尾产物逐格对比，只报**翻转**。

为什么：金标集偏难格，量不到「全库有多少格被这次修复碰了」。12-17 简体闸那次的做法（52 册 178 万放行格，回放一遍只看翻转）
原本放在一个不在任何仓里的脚本（`replay_simp.py`），这里固定成命令。判据同 `doc/4-定字/放行标准.md`：版本间错误率变化只出在翻转格，
翻转格（不含人裁）全部要看，零新增错才放。

两边各给一个「产物根」（里面是 `<册>/char_decide/pNNNN.json`，旧名 `seed_admit/` 也认；`guji products pack fetch`
取回的包、或 `guji step`／任务库重跑出的产物都行）。逐册、逐格比：

- `review→admit`（新放行）：旧版送审、新版放行；
- `admit→review`（丢放行）：只是多送审，不算错，单列；
- `admit→admit 字变`（放行字变）：最该看，错放就藏在这里；
- 人裁格（channel=human／provenance=human）的变化单列、不进上面三类（人裁在两边应相同，不同说明裁定落地不一致）；
- 旧新只在一边有的页、格（`only_old`／`only_new`）：不算翻转，但报数，量大说明两边不是同一份切分。

用法：
  python -m open_guji_cv.eval.decide_bench.pack_flip --old <旧产物根> --new <新产物根> [--book 册名 …] \\
      [--sample 30 --seed 1] [--out flips.jsonl] [--summary summary.md] [--max-changed N] [--max-new-admit N]

输出：逐翻转格一行 jsonl（book、id、kind、old/new 的 admit／char／channel）、汇总表（按种类×新通道、字变的字对频次）、
抽样清单（确定性，`--seed`）。退出码：超过 `--max-changed`（放行字变，缺省不限）或 `--max-new-admit`（新放行，缺省不限）→ 1。
"""
from __future__ import annotations

import argparse
import collections
import json
import random
import sys
from pathlib import Path

from ...core.decide_names import final_dir, final_page_dict


def _is_human(r: dict) -> bool:
    return r.get("channel") == "human" or r.get("provenance") == "human" or (r.get("evidence") or {}).get("human") is True


def load_book(root: str | Path, book: str) -> dict[tuple[int, str], dict]:
    """一册的收尾产物 → `{(页, 格号): 精简记录}`。没有收尾目录 → 空。"""
    d = final_dir(root, book)
    out: dict[tuple[int, str], dict] = {}
    if d is None:
        return out
    for f in sorted(d.glob("p*.json")):
        try:
            page = final_page_dict(json.loads(f.read_text(encoding="utf-8")), strict=False)
        except (OSError, ValueError, KeyError):
            continue
        pno = page.get("page")
        if pno is None:
            try:
                pno = int(f.stem[1:])
            except ValueError:
                continue
        for col in page.get("columns") or []:
            for r in col.get("chars") or []:
                out[(int(pno), r["id"])] = {
                    "admit": bool(r.get("admit")), "char": r.get("char"), "channel": r.get("channel"),
                    "human": _is_human(r), "doubts": r.get("doubts") or [], "pending_reason": r.get("pending_reason")}
    return out


def books_in(root: str | Path) -> list[str]:
    p = Path(root)
    return sorted(d.name for d in p.iterdir() if d.is_dir() and final_dir(p, d.name) is not None) if p.is_dir() else []


def diff_book(old: dict, new: dict) -> tuple[list[dict], dict]:
    """逐格比一册。返回 (翻转行, 计数)。"""
    flips: list[dict] = []
    cnt = collections.Counter()
    for key in sorted(old.keys() & new.keys()):
        o, n = old[key], new[key]
        cnt["cells"] += 1
        if o["human"] or n["human"]:
            cnt["human_cells"] += 1
            if o["human"] != n["human"] or (o["human"] and o["char"] != n["char"]):
                kind = "human_changed"
            else:
                continue
        elif not o["admit"] and n["admit"]:
            kind = "review_to_admit"
        elif o["admit"] and not n["admit"]:
            kind = "admit_to_review"
        elif o["admit"] and n["admit"] and o["char"] != n["char"]:
            kind = "admit_char_changed"
        else:
            continue
        flips.append({"page": key[0], "id": key[1], "kind": kind,
                      "old": {k: o[k] for k in ("admit", "char", "channel")},
                      "new": {k: n[k] for k in ("admit", "char", "channel")},
                      "new_doubts": n["doubts"], "new_pending_reason": n["pending_reason"]})
        cnt[kind] += 1
    cnt["only_old"] = len(old.keys() - new.keys())
    cnt["only_new"] = len(new.keys() - old.keys())
    return flips, dict(cnt)


#: 「必须看图」的翻转种类：新放行与放行字变。丢放行、人裁变化另看。
MUST_LOOK = ("review_to_admit", "admit_char_changed")


def run(old_root, new_root, books: list[str] | None = None) -> tuple[list[dict], dict]:
    books = books or sorted(set(books_in(old_root)) & set(books_in(new_root)))
    rows: list[dict] = []
    per_book: dict[str, dict] = {}
    for b in books:
        fl, cnt = diff_book(load_book(old_root, b), load_book(new_root, b))
        for f in fl:
            f["book"] = b
        rows += fl
        per_book[b] = cnt
    return rows, per_book


def summarize(rows: list[dict], per_book: dict) -> str:
    tot: collections.Counter = collections.Counter()
    for c in per_book.values():
        tot.update(c)                                  # Counter 缺键读出 0
    L = [f"# 定字翻转回放（{len(per_book)} 册，{tot['cells']} 个两边都有的格）", "",
         "| 种类 | 格数 | 说明 |", "|---|---|---|",
         f"| review→admit | {tot['review_to_admit']} | 新放行，必须看 |",
         f"| admit 字变 | {tot['admit_char_changed']} | 放行字变，必须看 |",
         f"| admit→review | {tot['admit_to_review']} | 丢放行，只是多送审 |",
         f"| 人裁变化 | {tot['human_changed']} | 应为 0；不为 0 说明裁定落地不一致 |",
         f"| 只在旧／只在新 | {tot['only_old']}／{tot['only_new']} | 两边切分或页集不同，不算翻转 |", ""]
    by = collections.Counter((r["kind"], r["new"]["channel"] or "—") for r in rows if r["kind"] in MUST_LOOK)
    if by:
        L += ["## 必须看的翻转，按新通道", "", "| 种类 | 新通道 | 格数 |", "|---|---|---|"]
        L += [f"| {k} | {c} | {n} |" for (k, c), n in sorted(by.items(), key=lambda x: -x[1])]
        L.append("")
    pairs = collections.Counter((r["old"]["char"], r["new"]["char"]) for r in rows if r["kind"] == "admit_char_changed")
    if pairs:
        L += ["## 放行字变的字对（旧→新）", "", "| 旧 | 新 | 格数 |", "|---|---|---|"]
        L += [f"| {a} | {b} | {n} |" for (a, b), n in pairs.most_common(30)]
        L.append("")
    bb = sorted(((b, c.get("review_to_admit", 0) + c.get("admit_char_changed", 0)) for b, c in per_book.items()), key=lambda x: -x[1])
    L += ["## 按册（必须看的翻转格数，前 15）", "", "| 册 | 格数 |", "|---|---|"] + [f"| {b} | {n} |" for b, n in bb[:15] if n]
    return "\n".join(L) + "\n"


def sample(rows: list[dict], n: int, seed: int = 1) -> list[dict]:
    """从必须看的翻转格里确定性抽 n 格（按通道分层轮抽，稀有通道不被淹没）。"""
    pool = [r for r in rows if r["kind"] in MUST_LOOK]
    strata: dict[str, list[dict]] = collections.defaultdict(list)
    for r in pool:
        strata[f"{r['kind']}|{r['new']['channel']}"].append(r)
    rng = random.Random(seed)
    for v in strata.values():
        v.sort(key=lambda r: (r["book"], r["page"], r["id"]))
        rng.shuffle(v)
    out: list[dict] = []
    keys = sorted(strata)
    while len(out) < n and any(strata.values()):
        for k in keys:
            if strata[k] and len(out) < n:
                out.append(strata[k].pop())
    return out


def lib_problems(old: str, new: str, books=None) -> list[str]:
    """两臂产物根下各册的 `_deps.json`（`preflight.write_deps` 写）里记的字形库现状：一臂库是空壳（数据目录有刻例而 glyph.db 0 个），
    或两臂刻例数不同 → 报错停下（CV4 2026-12-22：「通道没触发却报 0 翻转」同日两次）。旧包没有 `_deps.json` 的册不查（只当没有信息）。"""
    out: list[str] = []
    for book in sorted(set(books or []) or {p.name for p in Path(old).iterdir() if p.is_dir()} & {p.name for p in Path(new).iterdir() if p.is_dir()}):
        st = {}
        for tag, root in (("old", old), ("new", new)):
            f = Path(root) / book / "_deps.json"
            try:
                st[tag] = (json.loads(f.read_text(encoding="utf-8")) or {}).get("glyph_db")
            except (OSError, ValueError):
                st[tag] = None
        for tag, g in st.items():
            if g and g.get("store_has_exemplars") and not g.get("exemplars"):
                out.append(f"{book}：{tag} 臂字形库索引缺或为空（{g.get('path')}）")
        o, n = st.get("old"), st.get("new")
        if o and n and o.get("exemplars") and n.get("exemplars") and o["exemplars"] != n["exemplars"]:
            out.append(f"{book}：两臂字形库刻例数不同（old {o['exemplars']} / new {n['exemplars']}）")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--book", action="append", help="只比这几册（可多给）；缺省＝两边都有的全部册")
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out")
    ap.add_argument("--summary")
    ap.add_argument("--max-changed", type=int)
    ap.add_argument("--max-new-admit", type=int)
    ap.add_argument("--allow-lib-diff", action="store_true", help="两臂字形库刻例数不同也照比（只提醒）")
    ap.add_argument("--expect-lib", choices=("same", "differ", "any"), default="same",
                    help="两臂字形库本意：same（缺省，指纹不同报错）／differ（换库对照，指纹相同报错）／any 不比（A/B 自检，ab_guard）")
    ap.add_argument("--switch", action="append", default=[], metavar="参数名",
                    help="声明本次对照要换的开关（可重复）：两臂参数哈希须不同、且产物里至少一臂有格触发，否则报错（无信息）")
    ap.add_argument("--env-out", help="把两臂 env 记录（bench可比字段）写到这个 json")
    a = ap.parse_args(argv)
    from . import ab_guard
    books = a.book or sorted({p.name for p in Path(a.old).iterdir() if p.is_dir()} & {p.name for p in Path(a.new).iterdir() if p.is_dir()})
    if a.expect_lib != "any" or a.switch:
        errs, warns = ab_guard.check_arms(a.old, a.new, books, a.expect_lib, tuple(a.switch))
        if a.expect_lib == "differ":
            a.allow_lib_diff = True                 # 本意就是换库，刻例数不同不是错
        for m in warns:
            print(f"⚠ {m}", file=sys.stderr)
        if errs:
            for m in errs:
                print(f"✗ {m}", file=sys.stderr)
            print("A/B 自检不过：无法证明两臂确实不同／可比，翻转数不可信（不出『0 翻转』）", file=sys.stderr)
            return 2
    if a.env_out:
        Path(a.env_out).write_text(json.dumps({t: {b: ab_guard.env_record(r, b, tuple(a.switch)) for b in books}
                                               for t, r in (("old", a.old), ("new", a.new))}, ensure_ascii=False, indent=1), encoding="utf-8")
    bad_lib = lib_problems(a.old, a.new, a.book)
    if bad_lib and not a.allow_lib_diff:
        for m in bad_lib:
            print(f"✗ {m}", file=sys.stderr)
        print("两臂字形库不可比（或有一臂是空库），翻转数不可信：先让两边库一致、非空；确要照比加 --allow-lib-diff", file=sys.stderr)
        return 2
    rows, per_book = run(a.old, a.new, a.book)
    text = summarize(rows, per_book)
    print(text)
    if a.out:
        Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    if a.summary:
        Path(a.summary).write_text(text, encoding="utf-8")
    if a.sample:
        for r in sample(rows, a.sample, a.seed):
            print(f"抽样\t{r['book']}\t{r['id']}\t{r['kind']}\t{r['old']['char']}→{r['new']['char']}\t{r['new']['channel']}")
    n_changed = sum(1 for r in rows if r["kind"] == "admit_char_changed")
    n_new = sum(1 for r in rows if r["kind"] == "review_to_admit")
    bad = (a.max_changed is not None and n_changed > a.max_changed) or (a.max_new_admit is not None and n_new > a.max_new_admit)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
