"""vline_track 互换对照（CV1，2026-12-04；CV0 12-02 批的「互换对照」）：用 on／off 两臂的 border_detect 产物拼杂交产物。

背景：vline_track 开关打开后界行更准（layout bench on 全胜），切字 bench 却多 split（汉书、殿本、脉经、史記）。
CV2 归因（脉经 1 top_snap_bar）：列图几何一变、切点候选就重抽（off／on 候选分布几乎相同）。要分清是**竖线**变了还是
**列图上下端**（上下版框、抬头框）变了，把两臂的 borders 拼起来再跑下游切字：

  A  on 竖线＋off 其余（上下框、抬头框、外框偏移等）   —— 列图宽度/形状随 on，列图高度随 off
  B  off 竖线＋on 其余                                  —— 反过来
  C  off 竖线形状＋on 的 x_at_top（C2 反过来）—— 只量各列左右边界位置的贡献，不动斜率/折点
  D  on 臂的 verticals 换成 verticals_straight（追线后、折线拟合前的直线）—— 量折线形状的贡献
  --report 只出两臂 borders 逐页差异（竖线 x 最大差、上下框 y 差、head_raise 是否同），不写产物。

结果读法：杂交臂 split 数落在 off 臂附近＝多 split 的因在被换掉的那一半；落在 on 臂附近＝因在保留的那一半。
A、B 各一臂＋C 一臂，三个 bench（cut-2d col_exact／split）对比 on、off 两臂。

用法：
    python scripts/vline_swap_borders.py --on <on 产物根> --off <off 产物根> --out <杂交产物根> --mode A --book hs26 [--pages 1-50]
    python scripts/vline_swap_borders.py --on ... --off ... --report --book hs26
杂交产物根＝复制 off 根里该册的 border_detect 目录后改 borders 字段；其余目录（border_detect_gate 等）不动，
下游从 border_detect 之后接着跑要按 cv 的指纹规矩处理（杂交 borders 的指纹和册配置对不上时，下游用 `--from` 指到下一步并跳过校验，
或登记成 frozen 产物；怎么接由跑单的人按 manager 现行做法定）。
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
from pathlib import Path

#: 随「竖线」走的字段（mode A 取 on、B 取 off）
VLINE_KEYS = ("verticals", "verticals_straight", "vline_filled", "vline_segments", "bend_w80_med", "bend_w80_max",
              "vlines_snapped")


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def pages_of(root: Path, book: str) -> list[int]:
    return sorted(int(p.stem[1:]) for p in (root / book / "border_detect").glob("p*.json"))


def parse_pages(expr: str | None) -> set[int] | None:
    if not expr:
        return None
    s: set[int] = set()
    for part in expr.split(","):
        if "-" in part:
            a, b = part.split("-")
            s.update(range(int(a), int(b) + 1))
        elif part:
            s.add(int(part))
    return s


def hybrid(on: dict, off: dict, mode: str) -> dict:
    """on／off 是 `{"borders": {...}}` 整个 JSON；返回杂交后的整个 JSON（以 off 为底）。"""
    out = copy.deepcopy(off)
    ob, fb = on["borders"], out["borders"]
    if mode == "A":                      # on 竖线 + off 其余
        for k in VLINE_KEYS:
            if k in ob:
                fb[k] = copy.deepcopy(ob[k])
            else:
                fb.pop(k, None)
    elif mode == "B":                    # off 竖线 + on 其余：以 on 为底
        out = copy.deepcopy(on)
        fb = out["borders"]
        for k in VLINE_KEYS:
            if k in off["borders"]:
                fb[k] = copy.deepcopy(off["borders"][k])
            else:
                fb.pop(k, None)
    elif mode == "C":                    # 以 off 竖线为底，x_at_top 取 on（斜率／折点沿用 off）；条数不等的页不动
        a, b = ob["verticals"], fb["verticals"]
        if len(a) == len(b):
            fb["verticals"] = [{**y, "x_at_top": x["x_at_top"]} for x, y in zip(a, b)]
    elif mode == "C2":                   # 以 on 竖线为底，x_at_top 取 off
        a, b = ob["verticals"], fb["verticals"]
        if len(a) == len(b):
            fb["verticals"] = [{**x, "x_at_top": y["x_at_top"]} for x, y in zip(a, b)]
    elif mode == "D":                    # on 臂的竖线换成它折线拟合前的直线（verticals_straight），其余用 on：只量「折线形状」
        out = copy.deepcopy(on)
        fb = out["borders"]
        st = fb.get("verticals_straight") or []
        if len(st) == len(fb["verticals"]):
            fb["verticals"] = copy.deepcopy(st)
            fb["vline_segments"] = 1
    else:
        raise SystemExit(f"未知 mode {mode}")
    return out


def _vx_diff(a: dict, b: dict) -> float | None:
    va, vb = a["verticals"], b["verticals"]
    if len(va) != len(vb):
        return None
    d = 0.0
    for x, y in zip(va, vb):
        d = max(d, abs(x["x_at_top"] - y["x_at_top"]), abs(x["slope"] - y["slope"]) * a.get("height", 0) * 0.5)
    return d


def report(on_root: Path, off_root: Path, book: str, pages: set[int] | None) -> list[dict]:
    rows = []
    for p in pages_of(off_root, book):
        if pages and p not in pages:
            continue
        fa, fb = on_root / book / "border_detect" / f"p{p:04d}.json", off_root / book / "border_detect" / f"p{p:04d}.json"
        if not fa.exists():
            continue
        a, b = _read(fa)["borders"], _read(fb)["borders"]
        rows.append({
            "page": p, "n_v_on": len(a["verticals"]), "n_v_off": len(b["verticals"]),
            "v_max_dx": _vx_diff(a, b),
            "top_dy": abs(a["top"]["y_at_right"] - b["top"]["y_at_right"]),
            "bottom_dy": abs(a["bottom"]["y_at_right"] - b["bottom"]["y_at_right"]),
            "top_slope_d": abs(a["top"]["slope"] - b["top"]["slope"]),
            "bottom_slope_d": abs(a["bottom"]["slope"] - b["bottom"]["slope"]),
            "head_raise_same": a.get("head_raise") == b.get("head_raise"),
            "segments_on": a.get("vline_segments", 1), "segments_off": b.get("vline_segments", 1),
        })
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--on", required=True, type=Path)
    ap.add_argument("--off", required=True, type=Path)
    ap.add_argument("--book", required=True, help="册目录名，如 hs26")
    ap.add_argument("--pages")
    ap.add_argument("--mode", choices=["A", "B", "C", "C2", "D"])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    pages = parse_pages(a.pages)
    if a.report:
        rows = report(a.on, a.off, a.book, pages)
        print("page\tn_v_on\tn_v_off\tv_max_dx\ttop_dy\tbottom_dy\ttop_slope_d\tbottom_slope_d\thead_raise_same\tseg_on\tseg_off")
        for r in rows:
            print("\t".join("" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v)) for v in r.values()))
        n = len(rows)
        if n:
            print(f"# {n} 页；竖线有差 {sum(1 for r in rows if r['v_max_dx'] and r['v_max_dx'] > 0.5)}；上框有差 "
                  f"{sum(1 for r in rows if r['top_dy'] > 0.5)}；下框有差 {sum(1 for r in rows if r['bottom_dy'] > 0.5)}；"
                  f"抬头框不同 {sum(1 for r in rows if not r['head_raise_same'])}；条数不等 "
                  f"{sum(1 for r in rows if r['n_v_on'] != r['n_v_off'])}")
        return 0
    if not (a.mode and a.out):
        ap.error("要 --mode 和 --out（或 --report）")
    dst = a.out / a.book / "border_detect"
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in pages_of(a.off, a.book):
        if pages and p not in pages:
            continue
        fa = a.on / a.book / "border_detect" / f"p{p:04d}.json"
        fb = a.off / a.book / "border_detect" / f"p{p:04d}.json"
        if not fa.exists():
            shutil.copy2(fb, dst / fb.name)
            continue
        h = hybrid(_read(fa), _read(fb), a.mode)
        (dst / fb.name).write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
        n += 1
    print(f"杂交 {n} 页 → {dst}（mode {a.mode}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
