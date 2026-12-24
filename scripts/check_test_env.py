"""跑 cv 全套前查本机依赖（Book 反馈 B9，2026-12-05）。

缺件时 cv 多数地方**不报错、只悄悄降级**（没 torch 时 U-Net 切点裁判返回 None、按旧规则切），
于是全套会冒出一批与代码无关的「假红」，或该跑的用例被跳过却看不出来。发版前、代合前先跑：

    .venv/bin/python scripts/check_test_env.py

必需件缺了退出码 1，并打印要装的 extra；可选件（缺了只是相应几条用例跳过）只提示。
`tests/conftest.py` 在 pytest 表头也会打一行同样的检查结果。
"""
from __future__ import annotations

import importlib.util
import sys

# (import 名, 所属 extra, 说明)。必需：缺了全套结果不可信（假红或静默改道）。
REQUIRED: tuple[tuple[str, str, str], ...] = (
    ("torch", "torch", "U-Net 切点裁判、字形特征；缺了切分静默走旧规则，真页用例结果不同"),
    ("scipy", "（基本依赖）", "列几何、聚类"),
    ("cv2", "（基本依赖）", "图像处理"),
    ("joblib", "shadow", "影子模型；缺了约 26 条红"),
    ("sklearn", "shadow", "影子模型；缺了约 26 条红"),
    ("guji_manager", "（装 manager）", "scripts／eval 类用例要 import 它；缺了约 1–2 条红（ModuleNotFoundError）；pip install -e ../guji-manager"),
)
# 可选：缺了只是对应用例跳过，不是失败。
OPTIONAL: tuple[tuple[str, str, str], ...] = (
    ("onnxruntime", "onnx", "3f glyph_ocr（缺省关）"),
    ("rapidocr_onnxruntime", "onnx", "外部单字 OCR，约 3 条用例"),
)


def _missing(items: tuple[tuple[str, str, str], ...]) -> list[tuple[str, str, str]]:
    return [it for it in items if importlib.util.find_spec(it[0]) is None]


def summary_line() -> str:
    """给 pytest 表头用的一行；全齐时也打一行，免得看不出查过。"""
    req, opt = _missing(REQUIRED), _missing(OPTIONAL)
    if not req and not opt:
        return "cv 测试依赖：齐全"
    parts = []
    if req:
        parts.append("⚠️ 缺必需件 " + "、".join(m[0] for m in req) + "（全套结果不可信，见 scripts/check_test_env.py）")
    if opt:
        parts.append("缺可选件 " + "、".join(m[0] for m in opt) + "（相应用例跳过）")
    return "cv 测试依赖：" + "；".join(parts)


def main() -> int:
    req, opt = _missing(REQUIRED), _missing(OPTIONAL)
    print(f"python: {sys.executable}")
    for name, extra, why in REQUIRED:
        ok = all(name != m[0] for m in req)
        print(f"  {'✓' if ok else '✗'} {name:<22} [{extra}] {why}")
    for name, extra, why in OPTIONAL:
        ok = all(name != m[0] for m in opt)
        print(f"  {'✓' if ok else '·'} {name:<22} [{extra}，可选] {why}")
    if req:
        extras = sorted({m[1] for m in req if not m[1].startswith("（")})
        hint = f'uv pip install -e ".[{",".join(["dev", *extras])}]"' if extras else "uv pip install -e ."
        print(f"\n✗ 缺必需件，全套会出假红或静默改道，先装：{hint}")
        if any(m[0] == "guji_manager" for m in req):
            print("  缺 guji_manager：uv pip install -e ../guji-manager")
        return 1
    print("\n✓ 必需件齐全，可以跑全套")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
