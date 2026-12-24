"""守卫：代码里不许再读已退役的参数键（core/retired_params.py 的 RETIRED）。

起因（2026-12-23）：开关清理退役了 `glyph_analyzer.cand_src/topk/oog_norm/carve`，隔壁在审分支的 `glyph_final` 还在读它们，
按需 3c 的书一跑就 AttributeError。字段退役后参数对象上没有这个属性，读它的路径只有真跑到才炸。

两条静态规则（AST，不跑步骤）：
1. **数据流**：函数里 `x = <…>.params_for(STEPS["S"] 或 S 步的类)` 取到 S 步参数后，不许再读 `x.<S 的退役键>`（含 `getattr(x, "键")`）。
   这条能抓「别的步读 S 步的参数」，也不怕键名与别处同名（如 `topk`）。
2. **名字**：退役键名**不是任何类的字段、也不是任何步骤的现行参数**时，名叫 p／prm／params 的对象不许读它。
报错时：删掉读法（要常量就在该模块里写常量，见 glyph_analyzer 的 TOPK），或确认是误报后在 `ALLOW` 里写 (文件, 行号附近的键) 并写理由。
"""
from __future__ import annotations

import ast
from pathlib import Path

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.core.retired_params import RETIRED
from open_guji_cv.core.step import STEPS

ROOT = Path(__file__).resolve().parents[2] / "open_guji_cv"
#: 误报白名单：{(相对路径, 键名)}，每条写理由。
ALLOW: set[tuple[str, str]] = set()
_PARAM_NAMES = {"p", "prm", "params", "pp", "param"}


def _retired_by_step() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for key in RETIRED:
        sid, _, field = key.partition(".")
        st = STEPS.get(sid)
        if st is not None and field not in st.spec.params.model_fields:
            out.setdefault(sid, set()).add(field)
    return out


def _trees():
    for p in sorted(ROOT.rglob("*.py")):
        if p.name == "retired_params.py":
            continue
        try:
            yield p, ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError:
            continue


def _declared_names(trees) -> set[str]:
    """所有类里声明过的名字（类体里的带注解赋值、self.x 赋值）：键名撞上它说明不能只按名字判。"""
    names: set[str] = set()
    for _, t in trees:
        for n in ast.walk(t):
            if isinstance(n, ast.ClassDef):
                for b in n.body:
                    if isinstance(b, ast.AnnAssign) and isinstance(b.target, ast.Name):
                        names.add(b.target.id)
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id == "self":
                names.add(n.attr)
    return names


def _step_ids_in(call: ast.Call, sids: set[str]) -> set[str]:
    """`params_for(...)` 的实参里指向了哪些步：STEPS["glyph_analyzer"]、字符串常量、类名 GlyphAnalyzerStep。"""
    hit: set[str] = set()
    for a in ast.walk(ast.Tuple(elts=list(call.args), ctx=ast.Load())):
        if isinstance(a, ast.Constant) and a.value in sids:
            hit.add(a.value)
        if isinstance(a, ast.Name):
            for sid in sids:
                if a.id.replace("_", "").lower() == (sid.replace("_", "") + "step").lower():
                    hit.add(sid)
    return hit


def _reads(fn: ast.AST, var: str, fields: set[str]):
    for n in ast.walk(fn):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == var and n.attr in fields:
            yield n.lineno, n.attr
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("getattr", "hasattr") and len(n.args) >= 2
                and isinstance(n.args[0], ast.Name) and n.args[0].id == var
                and isinstance(n.args[1], ast.Constant) and n.args[1].value in fields):
            yield n.lineno, n.args[1].value


def test_no_code_reads_retired_params():
    retired = _retired_by_step()
    trees = list(_trees())
    declared = _declared_names(trees)
    live = {f for st in STEPS.values() for f in st.spec.params.model_fields}
    unambiguous = {f for fs in retired.values() for f in fs} - declared - live
    sids = set(retired)
    bad: list[str] = []
    for path, t in trees:
        rel = str(path.relative_to(ROOT.parent)).replace("\\", "/")
        for fn in ast.walk(t):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            # 规则 1：x = ….params_for(<S 步>) 之后读 x 上 S 步的退役键
            for n in ast.walk(fn):
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute) \
                        and n.value.func.attr in ("params_for", "_params") and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    for sid in _step_ids_in(n.value, sids):
                        for ln, f in _reads(fn, n.targets[0].id, retired[sid]):
                            if (rel, f) not in ALLOW:
                                bad.append(f"{rel}:{ln} 读了 {sid} 已退役的键 {f}")
            # 规则 2：名叫 p／prm 的对象读「全库没有别的含义」的退役键名
            for v in _PARAM_NAMES:
                for ln, f in _reads(fn, v, unambiguous):
                    if (rel, f) not in ALLOW:
                        bad.append(f"{rel}:{ln} {v}.{f}（退役键，参数对象上已没有这个属性）")
    assert not bad, "代码还在读已退役的参数键（core/retired_params.py）：\n  " + "\n  ".join(sorted(set(bad)))


def test_guard_catches_a_synthetic_read():
    """守卫自己得会红：在内存里造一段读 glyph_analyzer.cand_src 的代码，规则 1 要抓得到。"""
    retired = _retired_by_step()
    assert "cand_src" in retired.get("glyph_analyzer", set()), "glyph_analyzer.cand_src 应在退役表里"
    src = "def f(ctx):\n    p = ctx.params_for(STEPS['glyph_analyzer'])\n    return p.cand_src\n"
    fn = ast.parse(src).body[0]
    call = next(n.value for n in ast.walk(fn) if isinstance(n, ast.Assign))
    assert _step_ids_in(call, set(retired)) == {"glyph_analyzer"}
    assert list(_reads(fn, "p", retired["glyph_analyzer"])) == [(3, "cand_src")]
