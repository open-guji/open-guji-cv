#!/usr/bin/env python3
"""ab_isolated.py — 两臂隔离的开关 A/B：从机制上杜绝「关」那臂沿用「开」的上游产物。

做法：两臂各用独立的 GUJI_PRODUCTS_DIR，各自 `--force --from <被测步>` 重跑，
跑完先校验「两臂 --params/--override 只差被测键」，再逐文件比产物 sha，列出哪些页、哪些文件不同。
（教训：全上古文 grid_text_fit 验收时「关」沿用了开的上游产物，p110 关开都 char 324；见
guji-agent 经验收件箱 2026-12-09-版面线两周复盘。）

用法示例：
  python3 scripts/ab_isolated.py guji_default 001 -w <书仓> --pages 8,110 \
      --from border_detect --to row_segment --no-prep --no-pack \
      --override '{"period_prior":188,"column_grid":true,"col_pitch":236}' \
      --params-a '{"border_detect":{"grid_text_fit":false}}' \
      --params-b '{"border_detect":{"grid_text_fit":true}}' --why "grid_text_fit AB"

  --dry-run 只打印两臂命令与差异键，不跑。
  --keep 保留两臂产物目录（缺省放 mkdtemp，结束打印路径）。
退出码：0＝两臂产物有差异；3＝两臂产物完全一致（多半没生效或上游沿用，先查参数）；2＝参数检查不过。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def flat(d, prefix=""):
    out = {}
    for k, v in (d or {}).items():
        key = f"{prefix}{k}"
        if isinstance(v, dict) and v:
            out.update(flat(v, key + "."))
        else:
            out[key] = v
    return out


def diff_keys(a: dict, b: dict) -> list[str]:
    fa, fb = flat(a), flat(b)
    return sorted(k for k in set(fa) | set(fb) if fa.get(k, "<无>") != fb.get(k, "<无>"))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def diff_dirs(da: Path, db: Path) -> dict:
    # manifest／lock 带时间戳与参数，天然不同，不算产物差异
    skip = lambda p: "manifest" in p.name or p.name.endswith(".lock")  # noqa: E731
    fa = {str(p.relative_to(da)): p for p in da.rglob("*") if p.is_file() and not skip(p)}
    fb = {str(p.relative_to(db)): p for p in db.rglob("*") if p.is_file() and not skip(p)}
    only_a = sorted(set(fa) - set(fb))
    only_b = sorted(set(fb) - set(fa))
    changed = sorted(k for k in set(fa) & set(fb) if sha(fa[k]) != sha(fb[k]))
    same = len(set(fa) & set(fb)) - len(changed)
    return {"only_a": only_a, "only_b": only_b, "changed": changed, "same": same}


def build_cmd(args, products: Path, params: dict) -> tuple[list[str], dict]:
    cmd = ["guji", "pipeline", args.pipeline, args.book, "-w", args.workspace,
           "--pages", args.pages, "--from", args.from_step, "--force", "--why", args.why]
    if args.to_step:
        cmd += ["--to", args.to_step]
    for flag in ("no_prep", "no_pack", "allow_cv_mismatch"):
        if getattr(args, flag):
            cmd.append("--" + flag.replace("_", "-"))
    if args.override:
        cmd += ["--override", args.override]
    if params:
        cmd += ["--params", json.dumps(params, ensure_ascii=False)]
    env = dict(os.environ, GUJI_PRODUCTS_DIR=str(products))
    return cmd, env


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pipeline")
    ap.add_argument("book")
    ap.add_argument("-w", "--workspace", required=True)
    ap.add_argument("--pages", required=True)
    ap.add_argument("--from", dest="from_step", required=True, help="被测步（两臂都从这步强制重跑）")
    ap.add_argument("--to", dest="to_step", default=None)
    ap.add_argument("--override", default=None, help="两臂共用的运行覆盖 JSON")
    ap.add_argument("--override-file", default=None,
                    help="读文件作 --override（如 guji book-effective 产出的 <册>.override.json）")
    ap.add_argument("--params-a", default="{}", help="A 臂（如关）的 --params JSON")
    ap.add_argument("--params-b", default="{}", help="B 臂（如开）的 --params JSON")
    ap.add_argument("--why", default="ab_isolated")
    ap.add_argument("--no-prep", action="store_true")
    ap.add_argument("--no-pack", action="store_true")
    ap.add_argument("--allow-cv-mismatch", action="store_true")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    if args.override_file:
        args.override = Path(args.override_file).read_text(encoding="utf-8")
    pa, pb = json.loads(args.params_a), json.loads(args.params_b)
    keys = diff_keys(pa, pb)
    if not keys:
        print("✗ 两臂 --params 完全相同，不是 A/B。", file=sys.stderr)
        return 2
    print("两臂差异键：", ", ".join(keys))

    root = Path(tempfile.mkdtemp(prefix="ab_iso_"))
    da, db = root / "A", root / "B"
    da.mkdir(); db.mkdir()
    for name, d, p in (("A", da, pa), ("B", db, pb)):
        cmd, env = build_cmd(args, d, p)
        print(f"[{name}] GUJI_PRODUCTS_DIR={d}\n    " + " ".join(cmd))
        if args.dry_run:
            continue
        r = subprocess.run(cmd, env=env)
        if r.returncode != 0:
            print(f"✗ {name} 臂退出码 {r.returncode}", file=sys.stderr)
            return r.returncode
    if args.dry_run:
        print("（dry-run，未跑）")
        return 0
    res = diff_dirs(da, db)
    print(f"产物比对：相同 {res['same']} 个，不同 {len(res['changed'])} 个，仅A {len(res['only_a'])}，仅B {len(res['only_b'])}")
    for k in res["changed"][:50]:
        print("  Δ", k)
    print(f"两臂目录：{root}" + ("" if args.keep else "（用完请自行删除）"))
    if not (res["changed"] or res["only_a"] or res["only_b"]):
        print("⚠ 两臂产物逐字节一致：开关没生效，或缺真实册参数（column_grid／period_prior 等），先查再下结论。")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
