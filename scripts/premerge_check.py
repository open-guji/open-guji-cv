"""合 cv PR 前的检查打成一条命令（CV0 12-08 优化清单：#2614 #2627 都是合前漏跑守卫，dev 才红）。

    python scripts/premerge_check.py                 # 目标 dev、基线 origin/dev，跑全套
    python scripts/premerge_check.py --quick         # 只跑 tests/guards（改文档、脚本时用）
    python scripts/premerge_check.py --target rc/v0.10.40 --base origin/rc/v0.10.40

依次：本机依赖（check_test_env）→ 目标分支（check_rc_target）→ 指纹变化（check_fp_change，变了要在 PR 正文写放行或登记 code_equiv）
→ 守卫测试（config 登记、步骤文档、架构、参数指纹钉）→ 全套（装 torch，-n auto）。任一步失败即停，退出码非 0。
输出末尾一段可直接贴进 PR「验证」节。"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(title: str, cmd: list[str]) -> tuple[bool, str]:
    print(f"\n== {title}：{' '.join(cmd)}", flush=True)
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    tail = "\n".join(out.splitlines()[-3:])
    print(tail, flush=True)
    return r.returncode == 0, tail.splitlines()[-1] if tail else ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--target", default="dev")
    ap.add_argument("--base", default="origin/dev")
    ap.add_argument("--quick", action="store_true", help="只跑守卫，不跑全套")
    a = ap.parse_args()
    py = sys.executable
    steps = [
        ("本机依赖", [py, "scripts/check_test_env.py"]),
        ("目标分支", [py, "scripts/check_rc_target.py", a.target]),
        ("指纹变化", [py, "scripts/check_fp_change.py", "--base", a.base, "--head", "HEAD"]),
        ("守卫测试", [py, "-m", "pytest", "tests/guards", "-q", "-p", "no:cacheprovider"]),
    ]
    if not a.quick:
        steps.append(("全套", [py, "-m", "pytest", "tests/", "-s", "-q", "-p", "no:cacheprovider", "-n", "auto"]))
    summary = []
    for title, cmd in steps:
        ok, last = run(title, cmd)
        summary.append(f"- [{'x' if ok else ' '}] {title}：{last}")
        if not ok:
            print("\n".join(["\n== 停在这一步，贴给 PR 的验证：", *summary]))
            return 1
    print("\n".join(["\n== 全部通过，贴给 PR 的验证：", *summary]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
