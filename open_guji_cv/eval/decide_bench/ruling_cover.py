"""被裁定覆盖档（CV4 2026-12-01，CV0 定）：金标格若在裁定库里有裁定（人判或 model 判）覆盖，评测里它不再算「算法独立判对」——主分只算没被覆盖的格，覆盖档单报。

不做静态排除清单（会随裁定库过期）：每次 run 起跑前按**本次读到的裁定库**拍一份快照（`<工作目录>/ruling-cover-<工作区id>.json`），score 按它判每格 `covered`。
覆盖口径（同 GM2 T1 对账，加窗口键）：同格号（册内 页:列:格，册号按数值）、同 u（金标带 u 才有）、产物里待审格的看图判窗口键（`evidence.vis_ctx` 算 ctx_hash）命中。
一格有多条按「有人判就算人判」归类：covered ∈ {None, "model", "human"}。人判＝`rulings.skip_in_eval`（人裁＝`events.is_user_ruling`，以及不是人裁又没明写 level=ai／machine 的来源不明一律按人判，CV0 12-01／12-02；只有明写 level=ai／machine 的非人裁算 model）。

  python -m open_guji_cv.eval.decide_bench.ruling_cover --out ruling-cover-xxx.json        # 读 GUJI_WORKSPACE 的裁定库
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

_DIG = re.compile(r"\d+")


def norm_key(cid: str | None) -> str | None:
    """格号 `vol01:12:3:4a` → `1:12:3:4a`（册号按数值）；`ctx:…` 之类没有格号的返回 None。"""
    if not cid or cid.startswith("ctx:") or ":" not in cid:
        return None
    v, _, rest = cid.partition(":")
    m = _DIG.search(v)
    return f"{int(m.group())}:{rest}" if m else None


def _put(d: dict, k, cls: str) -> None:
    if k is not None and d.get(k) != "human":
        d[k] = cls


def snapshot(root: str | Path | None = None) -> dict:
    from ...feedback.rulings import KIND, RulingStore, skip_in_eval
    st = RulingStore(root, persist=False)
    keys: dict = {}
    us: dict = {}
    hashes: dict = {}
    n = 0
    if st.log.events_dir.exists():
        for e in st.log.iter_all(raw=True):
            if e.kind != KIND:
                continue
            n += 1
            cls = "human" if skip_in_eval(e) else "model"      # 来源不明（无 level／unknown）按人判算，同评测口径
            p = e.payload or {}
            _put(keys, norm_key(getattr(e.target, "key", None)), cls)
            u = p.get("u")
            if isinstance(u, int) and not isinstance(u, bool) and u > 0:
                bk = norm_key((getattr(e.target, "key", None) or "")) or ""
                _put(us, f"{bk.split(':')[0]}|{u}", cls)
            _put(hashes, (p.get("ctx") or {}).get("hash"), cls)
    return {"events": n, "keys": keys, "us": us, "hashes": hashes}


class Cover:
    """快照 → 判一格被谁覆盖。`snaps`：{工作区 id: 快照 dict}；缺某工作区的快照＝不知道（返回 None 且 `unknown` 计数）。"""

    def __init__(self, snaps: dict[str, dict]):
        self.snaps = snaps

    def of(self, ws: str | None, keys=(), book: str | None = None, u=None, win_hash: str | None = None) -> str | None:
        s = self.snaps.get(ws or "")
        if s is None:
            return None
        hit = [s["keys"].get(norm_key(k)) for k in keys if k]
        if u is not None and book is not None:
            bm = _DIG.search(str(book))
            hit.append(s["us"].get(f"{int(bm.group()) if bm else book}|{int(u)}"))
        if win_hash:
            hit.append(s["hashes"].get(win_hash))
        hit = [h for h in hit if h]
        return "human" if "human" in hit else ("model" if hit else None)


def split_rows(rows: list[dict]) -> tuple[list[dict], dict]:
    """逐格结果 → (主分格, 覆盖档摘要)。主分＝covered 为 None／"unknown"（缺快照＝不知道，不剔）的格；旧结果没有 covered 键＝全部是主分。
    摘要写法同 cut-gate 的 by_pinned：分档格数＋覆盖档自己的 outcome 分布与放错字数，不进主分与翻转护栏。"""
    import collections
    main = [r for r in rows if r.get("covered") in (None, "unknown")]
    cov = [r for r in rows if r.get("covered") in ("human", "model")]
    c = collections.Counter(r["covered"] for r in rows if "covered" in r)
    return main, {"main_n": len(main), "covered_n": len(cov), "covered_human": c["human"], "covered_model": c["model"],
                  "covered_unknown": c["unknown"],
                  "covered_outcomes": dict(collections.Counter(r["outcome"] for r in cov)),
                  "covered_wrong_admit": sum(1 for r in cov if r["outcome"] == "放错字"),
                  "covered_cells": [{"id": r["id"], "by": r["covered"], "outcome": r["outcome"]} for r in cov][:100]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--root", help="裁定库根（缺省读 GUJI_WORKSPACE／GUJI_FEEDBACK_DIR）")
    a = ap.parse_args()
    s = snapshot(a.root)
    Path(a.out).write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    print(f"裁定快照：{s['events']} 条，格号 {len(s['keys'])}、u {len(s['us'])}、窗口键 {len(s['hashes'])} → {a.out}")


if __name__ == "__main__":
    main()
