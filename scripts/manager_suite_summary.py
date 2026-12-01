#!/usr/bin/env python3
"""manager-suite 作业的结果摘要：读 pytest junit，把红的测试分成几类写进 GitHub 作业摘要，并给出修法。

用法：python scripts/manager_suite_summary.py <junit.xml> [--cv SHA] [--manager SHA] [--mode core|full]
退出码：有失败/报错 1，否则 0。
"""
from __future__ import annotations

import argparse
import os
import sys
import xml.etree.ElementTree as ET

# (测试名片段, 类别, 修法)；按顺序匹配，第一个命中的算
_KINDS = [
    ("test_code_deps_coverage", "code_deps 登记缺项",
     "Step 新 import 的模块没进 code_deps：在 cv 该步 code_deps 补上（逐字节不变时登 code_equiv）；"
     "缺省关的新模块在 manager tests/from_cv/test_code_deps_coverage.py 登 NOT_IN_FP＋PENDING_CV（找 GM2）。"),
    ("test_cv_surface", "门面缺名",
     "cv open_guji_cv/manager_api.py 登记该名字，manager guji_manager/_cv.py 的 _FALLBACK 补一行（找 GM2）。"),
    ("test_perf_hooks", "性能钩子函数名变了",
     "改名的函数在 manager 性能钩子表里同步改（找 GM2）。"),
]
_OTHER = ("其他回归", "manager 读 cv 的接口／产物被改到。先看下面的报错；PR 落后 cv dev 时先并 dev 再跑。"
          "确认是 manager 该跟着改的，找 GM2 开 manager PR。")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("junit")
    ap.add_argument("--cv", default="")
    ap.add_argument("--manager", default="")
    ap.add_argument("--mode", default="core")
    a = ap.parse_args()

    if not os.path.exists(a.junit):
        print(f"::error title=manager 测试没出结果::{a.junit} 不存在，pytest 多半在收集阶段就崩了，看「测试」步日志")
        return 1
    root = ET.parse(a.junit).getroot()
    passed = skipped = 0
    bad: dict[str, list[tuple[str, str]]] = {}
    for tc in root.iter("testcase"):
        node = f"{tc.get('classname')}::{tc.get('name')}"
        fail = tc.find("failure")
        if fail is None:
            fail = tc.find("error")
        if fail is not None:
            kind = next((k for frag, k, _ in _KINDS if frag in node), _OTHER[0])
            msg = (fail.get("message") or fail.text or "").strip().splitlines()
            bad.setdefault(kind, []).append((node, msg[0][:300] if msg else ""))
        elif tc.find("skipped") is not None:
            skipped += 1
        else:
            passed += 1
    nbad = sum(len(v) for v in bad.values())

    out = [f"## manager 测试（{'cv 核心 --cv-core' if a.mode == 'core' else '全套'}）",
           f"cv {a.cv[:8]} · manager {a.manager[:8]} · 过 {passed} · 红 {nbad} · 跳 {skipped}", ""]
    if not nbad:
        out.append("全绿。")
    else:
        fixes = {k: f for _, k, f in _KINDS} | {_OTHER[0]: _OTHER[1]}
        for kind, items in bad.items():
            out += [f"### {kind}（{len(items)} 条）", f"修法：{fixes[kind]}", ""]
            out += [f"- `{n}`：{m}" for n, m in items[:30]]
            if len(items) > 30:
                out.append(f"- ……另 {len(items) - 30} 条见日志")
            out.append("")
        out.append("按规矩（CV0 12-01）：这项红了发版线不代合，除非 PR 里写明原因并经发版线核过。")
    text = "\n".join(out) + "\n"
    print(text)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text)
    for kind, items in bad.items():
        for n, m in items:
            print(f"::error title=manager 测试红（{kind}）::{n} {m}")
    return 1 if nbad else 0


if __name__ == "__main__":
    sys.exit(main())
