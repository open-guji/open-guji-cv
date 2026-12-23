"""代码等价登记的校验与出登记行（见 `open_guji_cv/core/code_equiv.py`）。

    # 某模块在某个 commit／工作区的「只认代码」哈希
    python scripts/code_equiv.py hash open_guji_cv.clustering.match [--rev origin/main]

    # 旧版本（--base）与工作区现版本在同一批页上各跑一遍这一步，产物逐页 sha256 全同才打印登记行
    python scripts/code_equiv.py check --base origin/main --step glyph_match --book vol04 \\
        --pages 5,10,15 -w $WS --products <已有上游产物的产物根> --cache <缓存根> --jobs 4

    # 合算的代码哈希（glyph_match 开 stages 时的 stages_sha 代码段）：基线与工作区不同就打印登记行
    python scripts/code_equiv.py composite --base origin/dev [--note "…"]

`check` 的做法：
1. 列出这一步的模块（Step 模块 + `code_deps`）里，`--base` 与工作区「只认代码」哈希不同的；
2. `git worktree add` 一份 `--base` 的检出；
3. 把 `--products`／`--cache` 各拷两份（旧、新），删掉这一步自己的旧产物（免得格级复用搬旧记录），
   分别用旧代码（`PYTHONPATH=<检出>` 加在原有 PYTHONPATH 之前）与现代码跑 `guji step <step>`；
4. 逐页比这一步产物的 sha256（`scripts/parallel_equivalence.py`）。全同才打印登记行（一行 JSON），
   追加到 `open_guji_cv/core/code_equiv_entries.jsonl` 末尾。任何一页不同就报出来、退出码 1。

只证明「这一批页上逐字节相同」，页要挑得够杂，见 `core/code_equiv.py` 的纪律。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _module_path(mod: str) -> str:
    """模块的源文件（相对仓根）：包（目录里有 `__init__.py`，如 2026-11-28 起的 `groups/near_methods/`）取 `__init__.py`。"""
    base = mod.replace(".", "/")
    return f"{base}/__init__.py" if (ROOT / base / "__init__.py").is_file() else base + ".py"


def code_hash_at(mod: str, rev: str | None) -> str | None:
    """模块在 `rev`（None = 工作区）的「只认代码」哈希，未经等价登记换算；`rev` 里没有这个文件给 None。"""
    from open_guji_cv.core.engine import code_only_text
    rel = _module_path(mod)
    if rev is None:
        src = (ROOT / rel).read_text(encoding="utf-8")
    else:
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{rel}"], capture_output=True)
        if r.returncode:
            return None                    # 基线里还没有这个模块（新加的 code_dep，走 SPLITS 登记）
        src = r.stdout.decode("utf-8")
    return hashlib.sha256(code_only_text(src).encode("utf-8")).hexdigest()


def step_modules(step_id: str) -> list[str]:
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.step import STEPS
    st = STEPS[step_id]
    return [type(st).__module__, *st.spec.code_deps]


def _pythonpath(code_root: Path, base: str | None) -> str:
    """子进程的 PYTHONPATH：被比的检出放最前（保证跑的是这份 cv），原有的 PYTHONPATH 追加在后——
    guji_manager 等靠 PYTHONPATH 指向源码检出装的包才找得到（史記跑批线程 11-12 反馈，原先整个覆盖）。"""
    return os.pathsep.join([str(code_root), *([base] if base else [])])


def _run_step(code_root: Path, step: str, book: str, pages: str, ws: str, products: Path,
              cache: Path, jobs: int, log: Path) -> int:
    env = dict(os.environ, PYTHONPATH=_pythonpath(code_root, os.environ.get("PYTHONPATH")),
               GUJI_PRODUCTS_DIR=str(products),
               GUJI_CACHE_DIR=str(cache), GUJI_WORKSPACE=ws, PYTHONIOENCODING="utf-8")
    argv = ["guji", "step", step, book, "-w", ws, "--pages", pages, "--jobs", str(jobs),
            "--allow-cv-mismatch", "--why", "code_equiv：私有产物目录里比两版代码"]
    code = f"import sys; sys.argv = {argv!r}; from open_guji_cv.cli_v2 import main; main()"
    with open(log, "w", encoding="utf-8") as fh:
        return subprocess.run([sys.executable, "-c", code], cwd=str(code_root), env=env,
                              stdout=fh, stderr=subprocess.STDOUT).returncode


def cmd_hash(args) -> int:
    print(code_hash_at(args.module, args.rev))
    return 0


def _evidence_env_problems() -> list[str]:
    """登记证据不许在会改产物或绕护栏的环境里出（CV0 优化清单 12-08 第 6 项：#2715 证据带了
    `GUJI_CORPUS_DRIFT=warn` 被打回；#2659 用升钉前旧 yaml 核等价，#2668 撤回）。"""
    out = []
    if os.environ.get("GUJI_CORPUS_DRIFT"):
        out.append(f"GUJI_CORPUS_DRIFT={os.environ['GUJI_CORPUS_DRIFT']}：语料与册钉不符时放行，产物不是该册真配置下的")
    return out


def cmd_check(args) -> int:
    from open_guji_cv.core.code_equiv import canonical
    bad = _evidence_env_problems()
    if bad:
        print("拒出登记证据：\n  " + "\n  ".join(bad) + "\n去掉这些环境变量、先 `guji db pull` 拿册当前 yaml 再核。")
        return 2
    print("提醒：证据按工作区里的册 yaml 跑，先 `guji db pull` 确认是册当前钉的配置（#2659 用了升钉前旧 yaml）。")
    gate = getattr(args, 'gate', None)
    mods = step_modules(gate or args.step)
    changed = []
    for m in mods:
        old, new = code_hash_at(m, args.base), code_hash_at(m, None)
        if old is None:
            print(f"新加的模块 {m}（{args.base} 里没有）：不进 ENTRIES，在 SPLITS 里登记 {new}")
            continue
        if old != new:
            changed.append((m, new, canonical(m, old)))
    if not changed and not args.always:
        print(f"{args.step} 的模块（{len(mods)} 个）在 {args.base} 与工作区之间代码没变，不用登记"
              "（改的是指纹外的代码、也要比产物时加 --always）")
        return 0
    print("代码变了的模块：" + ("、".join(m for m, _, _ in changed) or "（无，--always 照样比产物）"))

    work = Path(args.workdir or tempfile.mkdtemp(prefix="code_equiv_"))
    work.mkdir(parents=True, exist_ok=True)
    base_tree = work / "base_tree"
    if base_tree.exists():
        subprocess.run(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(base_tree)],
                       check=False)
    subprocess.run(["git", "-C", str(ROOT), "worktree", "add", "--detach", str(base_tree), args.base],
                   check=True, capture_output=True)
    # models/ 不进 git：基线检出里链接本机的权重（全唐文 glyph_match 参数校验要读 glyph_sim_qtw，缺了基线跑不起来）
    for d in (ROOT / "models").iterdir() if (ROOT / "models").is_dir() else ():
        dst = base_tree / "models" / d.name
        if d.is_dir() and not dst.exists():
            dst.parent.mkdir(exist_ok=True)
            dst.symlink_to(d)
    # 同理：fonts/ 下 R2 取回的自由字体文件、corpus/external/ 也不进 git。基线检出里缺它们，向量包规格（含字体指纹）对不上，
    # glyph_candidate 的 `model` 字段会是 `+nopack` 而不是 `+emb-…`，产物就「不等价」（CV3 12-23 开关清理时遇到）。
    for rel in ("corpus/external",):
        src, dst = ROOT / rel, base_tree / rel
        if src.is_dir() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.symlink_to(src)
    for f in (ROOT / "fonts").rglob("*") if (ROOT / "fonts").is_dir() else ():
        dst = base_tree / f.relative_to(ROOT)
        if f.is_file() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.symlink_to(f)
    try:
        rcs = {}
        for name, code_root in (("old", base_tree), ("new", ROOT)):
            prod, cache = work / name / "products", work / name / "cache"
            for src, dst in ((args.products, prod), (args.cache, cache)):
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)
            shutil.rmtree(prod / args.book / args.step, ignore_errors=True)
            if gate:
                shutil.rmtree(prod / args.book / gate, ignore_errors=True)
            print(f"跑 {name}（{code_root}）…", flush=True)
            rcs[name] = _run_step(code_root, args.step, args.book, args.pages, args.workspace,
                                  prod, cache, args.jobs, work / f"{name}.log")
        if any(rcs.values()):
            print(f"✗ 跑批失败：{rcs}，日志在 {work}/old.log、new.log")
            return 1
        from scripts.parallel_equivalence import compare
        _cmp = compare(work / "old" / "products", work / "new" / "products", args.book, [gate or args.step])
        rep = _cmp[gate or args.step]
        if rep["diff"] or rep["only_a"] or rep["only_b"] or rep["same"] == 0:
            print(f"✗ 不等价：相同 {rep['same']} 页，不同 {rep['diff']}，只在旧 {rep['only_a']}，只在新 {rep['only_b']}")
            return 1
        print(f"✓ {args.step} {args.book} {rep['same']} 页产物逐字节相同。" + ("登记行：\n" if changed else "（指纹没变，不用登记）"))
        ev = (f"{args.step} 在 {args.book} {rep['same']} 页（--pages {args.pages}）上与 "
              f"{args.base} 产物逐字节相同；{args.note}".rstrip("；"))
        for m, new, old in changed:
            print(_entry_line(m, new, old, ev))
        return 0
    finally:
        if not args.keep:
            subprocess.run(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(base_tree)],
                           check=False)


def _entry_line(module: str, new: str, old: str, evidence: str) -> str:
    """登记行：`open_guji_cv/core/code_equiv_entries.jsonl` 的一行（追加到文件末尾）。"""
    import json
    return json.dumps({"module": module, "new": new, "old": old, "evidence": evidence}, ensure_ascii=False)


def _src_at(mod: str, rev: str | None) -> str:
    rel = _module_path(mod)
    if rev is None:
        return (ROOT / rel).read_text(encoding="utf-8")
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{rel}"], capture_output=True, check=True).stdout.decode("utf-8")


def cmd_composite(args) -> int:
    """`glyph_stages` 的合算代码哈希（`STAGES_CODE_MODS`、`PAIR_CODE_MODS`）基线 vs 工作区，变了就打印登记行。
    只出登记行，不证产物：证据要另用 `check --step glyph_match --always` 在开 stages 的册上跑，或说明为何按构造成立。"""
    from open_guji_cv.core.code_equiv import canonical
    from open_guji_cv.steps.glyph_stages import PAIR_CODE_MODS, STAGES_CODE_MODS, composite_hash, composite_key
    n = 0
    for mods in (STAGES_CODE_MODS, PAIR_CODE_MODS):
        key = composite_key(mods)
        old = composite_hash(mods, lambda m: _src_at(m, args.base))
        new = composite_hash(mods, lambda m: _src_at(m, None))
        if old == new:
            print(f"{key}：没变")
            continue
        n += 1
        print(_entry_line(key, new, canonical(key, old), args.note))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("hash")
    h.add_argument("module")
    h.add_argument("--rev", default=None)
    c = sub.add_parser("check")
    c.add_argument("--base", required=True, help="改动之前的 commit／分支")
    c.add_argument("--step", required=True)
    c.add_argument("--book", required=True)
    c.add_argument("--pages", required=True)
    c.add_argument("-w", "--workspace", required=True)
    c.add_argument("--products", type=Path, required=True, help="已有这一步上游产物的产物根")
    c.add_argument("--cache", type=Path, required=True, help="缓存根（会整份拷两次）")
    c.add_argument("--jobs", type=int, default=1)
    c.add_argument("--workdir", default=None)
    c.add_argument("--note", default="", help="附进 evidence 的说明（比如页的来历）")
    c.add_argument("--keep", action="store_true", help="留着基线检出")
    c.add_argument("--gate", default=None, help="要证等价的是挂在 --step 出口的闸（如 column_gate 挂 column_warp）：模块取闸的，比的也是闸的产物")
    c.add_argument("--always", action="store_true",
                   help="这一步的指纹模块没变也照样跑两遍比产物（改的是 feedback/ 之类指纹外的代码时用）")
    k = sub.add_parser("composite")
    k.add_argument("--base", required=True)
    k.add_argument("--note", default="", help="evidence：证据（哪册哪些页逐字节相同，或为何按构造成立）")
    args = ap.parse_args(argv)
    return {"hash": cmd_hash, "check": cmd_check, "composite": cmd_composite}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
