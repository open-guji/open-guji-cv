"""版面开关拆因：在 layout 金标页上，缺省 vs 每个开关单关 vs 全关，比 layout_bench 指标（CV1 2026-12-21）。

用法（云端／本机，需要这些册的原图；`guji db pull --vol N`＋`guji source pull N -w <书仓>` 先拉好）：
  python scripts/layout_switch_bisect.py --ws <书仓> --map hs01=01,hs02=02 \
      [--gold <dataset>/layout/items.jsonl] [--switches a,b,c] [--extra-override '{"params":{...}}']
--map 左边是金标里的册名（anchor.book），右边是书仓里的册号。每个变体对金标页跑 border_detect（--force，
不动别的步骤）后立刻评测；变体之间会覆盖 products，所以跑完要重跑别的东西。
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, tempfile
from pathlib import Path

DEFAULT_SWITCHES = [
    "border_detect.edge_half_col", "border_detect.bottom_bar_reslope", "border_detect.head_raise_notch",
    "border_detect.bottom_lock_reslope", "border_detect.top_edge_reslope", "border_detect.edge_half_first",
    "border_detect.top_snap_bar", "border_detect.head_raise_clip", "border_detect.vline_override_robust_slope",
    "border_detect.snap_revert_straight", "border_detect.bottom_open_edge", "border_detect.grid_lattice_fallback",
    "border_detect.grid_text_fit", "column_geometry.col_kind_relax",
]


def run_variant(ws: str, vmap: dict[str, str], pages: dict[str, list[int]], off: list[str], tag: str) -> None:
    ov: dict = {"params": {}}
    for k in off:
        step, key = k.split(".")
        ov["params"].setdefault(step, {})[key] = False
    for book, vol in vmap.items():
        if not pages.get(book):
            continue
        ps = ",".join(str(p) for p in sorted(pages[book]))
        cmd = ["guji-cv", "pipeline", "guji_default", vol, "-w", ws, "--to", "border_detect", "--pages", ps,
               "--force", "--allow-cv-mismatch", "--why", f"layout_switch_bisect {tag}", "--no-prep", "--no-pack",
               "--allow-missing-deps"]
        if off:
            cmd += ["--override", json.dumps(ov)]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def evaluate(ws: str, vmap: dict[str, str], gold: list[dict]) -> dict:
    from open_guji_cv.eval.layout_bench import summarize_recs, pred_doc
    from open_guji_cv.eval import layout_metrics as lm
    tmp = Path(tempfile.mkdtemp())
    for b, v in vmap.items():
        os.symlink(Path(ws) / "products" / v, tmp / b)
    per = []
    for it in gold:
        a = it["anchor"]
        if a["book"] not in vmap or it.get("status") != "active":
            continue
        d = pred_doc(tmp, a["book"], int(a["page"]))
        if d is None:
            continue
        g = dict(it["expected"], book=a["book"], stratum=it.get("stratum"))
        per.append((f"{a['book']}:{a['page']}", lm.page_metrics(g, d)))
    return summarize_recs(per), {k: r for k, r in per}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ws", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--gold", default="/home/user/open-guji/open-guji-dataset/layout/items.jsonl")
    ap.add_argument("--switches")
    ap.add_argument("--out")
    a = ap.parse_args()
    vmap = dict(x.split("=") for x in a.map.split(","))
    gold = [json.loads(l) for l in Path(a.gold).read_text(encoding="utf-8").splitlines() if l.strip()]
    pages: dict[str, list[int]] = {}
    for it in gold:
        b = it["anchor"]["book"]
        if b in vmap and it.get("status") == "active":
            pages.setdefault(b, []).append(int(it["anchor"]["page"]))
    sw = a.switches.split(",") if a.switches else DEFAULT_SWITCHES
    variants = [("默认", [])] + [(f"关 {s}", [s]) for s in sw] + [("全关", sw)]
    rows = []
    for name, off in variants:
        run_variant(a.ws, vmap, pages, off, name)
        s, per = evaluate(a.ws, vmap, gold)
        rows.append((name, s, per))
        fk = s.get("frame_kind_acc"); nc = s.get("n_cols_acc")
        print(f"{name:55s} pages={s['pages']} recall@.05={s.get('recall@0.05')} extra={s['lines_pred']-s['lines_matched']} "
              f"n_cols_acc={nc} frame_kind_acc={fk} >5/10/20={s['line_gt_px']}", flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps([(n, s, per) for n, s, per in rows], ensure_ascii=False, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
