"""放行通道金标覆盖表（CV4，2026-12-15，清理第二步）：各通道在各书各金标集里有多少金标格、对错几个，哪些通道够「≥30 格且 0 错」。

用法：
  python -m open_guji_cv.eval.decide_bench.channel_table --res small-史記03=/path/new2-A.jsonl --res small-全唐文004=… [--out table.md] [--min 30]

输入是 `score.py --out` 出的逐格结果 jsonl（字段 rule／outcome／book）；`--res 名=路径` 可多次，名字只是列标。
通道取 `rule` 里 `admit:` 后面的名字；`review:` 开头的不是放行，按「拦住」合并成一行（首选对／错分列）。
口径：放行 N＝放对＋放成异体＋放错字；错＝放错字；放成异体单列（不算错字，但不是 0）。
「够格」＝N≥min 且放错字＝0；错 0 但 N 不够＝「证据不足」；有错字＝「有错」。
"""
import argparse, collections, json
from pathlib import Path

OUTC = ("放对", "放成异体", "放错字")


def load(paths: list[tuple[str, str]], by_book: bool = False):
    """by_book：列标按「名-书」拆（一个结果文件里有几册书时分列报）。"""
    rows = []
    for name, p in paths:
        for ln in Path(p).read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                r["_set"] = f"{name}-{r.get('book')}" if by_book else name
                rows.append(r)
    return rows


def wrong_list(rows) -> str:
    """放错字的格清单（格号、金标字、算法字、通道、错因位置），给人看要不要改金标或修算法。"""
    L = ["| 集 | 格 | 金标 | 算法 | 通道 | 错因位置 |", "|---|---|---|---|---|---|"]
    for r in rows:
        if r["outcome"] == "放错字":
            L.append(f"| {r['_set']} | {r['id']} | {r.get('truth')} | {r.get('algo')} | {channel_of(r.get('rule') or '')} | {r.get('errloc') or '—'} |")
    return "\n".join(L) + "\n"


def channel_of(rule: str) -> str:
    if rule.startswith("admit:"):
        return rule[6:]
    if rule.startswith("review:"):
        return "（拦住）"
    return rule or "（无规则）"


def build(rows, min_n: int = 30):
    per = collections.defaultdict(lambda: collections.Counter())      # (通道) -> Counter(outcome) 合计
    by_book = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))   # 通道 -> 集 -> Counter
    sets = sorted({r["_set"] for r in rows})
    for r in rows:
        ch = channel_of(r.get("rule") or "")
        per[ch][r["outcome"]] += 1
        by_book[ch][r["_set"]][r["outcome"]] += 1
    out = []
    for ch, c in per.items():
        n = sum(c[o] for o in OUTC)
        if ch == "（拦住）":
            out.append((ch, n, c, "—"))
            continue
        err = c["放错字"]
        verdict = "有错" if err else ("够格" if n >= min_n else "证据不足")
        out.append((ch, n, c, verdict))
    out.sort(key=lambda x: (-x[1], x[0]))
    return out, by_book, sets


def render(rows, min_n=30) -> str:
    out, by_book, sets = build(rows, min_n)
    L = [f"# 放行通道金标覆盖表（够格＝放行 ≥{min_n} 格且放错字 0）", "",
         "| 通道 | 放行格 | 放对 | 放成异体 | 放错字 | 判定 | " + " | ".join(f"{s}（放行/错）" for s in sets) + " |",
         "|---|---|---|---|---|---|" + "---|" * len(sets)]
    for ch, n, c, v in out:
        if ch == "（拦住）":
            continue
        cells = []
        for s in sets:
            cc = by_book[ch][s]
            m = sum(cc[o] for o in OUTC)
            cells.append(f"{m}/{cc['放错字']}" if m else "·")
        L.append(f"| {ch} | {n} | {c['放对']} | {c['放成异体']} | {c['放错字']} | {v} | " + " | ".join(cells) + " |")
    tot = collections.Counter()
    for ch, n, c, v in out:
        if ch != "（拦住）":
            for o in OUTC:
                tot[o] += c[o]
    blocked = [x for x in out if x[0] == "（拦住）"]
    L += ["", f"放行合计 {sum(tot.values())}（放对 {tot['放对']}、放成异体 {tot['放成异体']}、放错字 {tot['放错字']}）。"]
    if blocked:
        c = blocked[0][2]
        L.append(f"拦住：首选对 {c['拦住·首选对']}、首选错 {c['拦住·首选错']}（其余 {sum(c.values()) - c['拦住·首选对'] - c['拦住·首选错']} 为缺格等）。")
    ok = [x[0] for x in out if x[3] == "够格"]
    thin = [x[0] for x in out if x[3] == "证据不足"]
    bad = [x[0] for x in out if x[3] == "有错"]
    L += ["", f"- 够格 {len(ok)} 条：{', '.join(ok) or '无'}", f"- 证据不足（0 错但不到 {min_n} 格）{len(thin)} 条：{', '.join(thin) or '无'}", f"- 有错 {len(bad)} 条：{', '.join(bad) or '无'}"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", action="append", required=True, help="名=score 结果 jsonl")
    ap.add_argument("--out")
    ap.add_argument("--min", type=int, default=30)
    ap.add_argument("--by-book", action="store_true", help="列标按「名-书」拆")
    ap.add_argument("--wrong", action="store_true", help="末尾附放错字格清单")
    a = ap.parse_args()
    paths = [tuple(x.split("=", 1)) for x in a.res]
    rows = load(paths, a.by_book)
    txt = render(rows, a.min)
    if a.wrong:
        txt += "\n## 放错字格清单\n\n" + wrong_list(rows)
    if a.out:
        Path(a.out).write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
