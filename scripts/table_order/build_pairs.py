"""建「认出字以后再定读序」用的连写计数（`impl/table/read_order.py`）→ `pairs.npz`。

两份料：同两部书里不含表格的各冊全文（book-text），和表格金标的备选页（dataset `table/<书>/pool/`，一格一段，居中大字另算一段，
次数加重）。调参页、验收页在 `items.jsonl`，不进来。

    python scripts/table_order/build_pairs.py --gold <dataset> --book-text <book-text 仓> --rev <提交> --out models/table_read_order_vN/pairs.npz
"""
from __future__ import annotations

import argparse
import collections
import json
import subprocess
from pathlib import Path

import numpy as np

from open_guji_cv.impl.table.read_order import BOS, EOS, norm

WEIGHT = 5          # 表格里出现一次，当正文里出现五次
MIN = 2             # 字对至少出现这么多次才记


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--book-text", type=Path, required=True)
    ap.add_argument("--rev", default="origin/dev")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    uni, bi, tri = collections.Counter(), collections.Counter(), collections.Counter()

    def add(s: list[str], w: int) -> None:
        for c in s:
            uni[c] += w
        for q in zip(s, s[1:]):
            bi[q] += w
        for q in zip(s, s[1:], s[2:]):
            tri[q] += w
    for d in sorted((a.gold / "table").glob("*/pool")):
        ws, has_table = d.parent.name, {f.stem for f in d.glob("*.jsonl")}
        for f in sorted(d.glob("*.jsonl")):
            for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
                for c in r["expected"]["cells"]:
                    for big in (False, True):
                        s = [norm(x[0]) for ln in c["lines"] if (ln.get("seg") == 2) == big for x in ln["chars"]]
                        if s and "skip" not in c:
                            add([BOS, *s, EOS], WEIGHT)
        root = f"Book/{'/'.join(ws[-3:])}/{ws}/default"
        for path in _git(a.book_text, "ls-tree", "-r", "--name-only", a.rev, root).decode().split():
            if path.endswith(".char.json") and Path(path).name.split(".")[0] not in has_table:
                doc = json.loads(_git(a.book_text, "show", f"{a.rev}:{path}"))
                add([norm(z["c"]) for p in doc["pages"] for c in p.get("columns", []) for z in c.get("cells", []) if z.get("c")], 1)
        print(ws, sum(uni.values()), len(bi), len(tri), flush=True)
    chars = sorted(uni)
    ix, n = {c: i for i, c in enumerate(chars)}, len(chars)
    if any(len(c) != 1 for c in chars):
        raise SystemExit("有不是单个字的项")

    def pack(table):
        rows = sorted((sum(ix[c] * n ** k for k, c in enumerate(reversed(q))), v) for q, v in table.items() if v >= MIN)
        return np.array([k for k, _ in rows], np.int64), np.minimum([v for _, v in rows], 65535).astype(np.uint16)
    (bk, bn), (tk, tn) = pack(bi), pack(tri)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out, chars=np.array("".join(chars)), uni=np.array([uni[c] for c in chars], np.int64), bi_key=bk, bi_n=bn, tri_key=tk, tri_n=tn)
    print(n, len(bk), len(tk), a.out.stat().st_size)


if __name__ == "__main__":
    main()
