# -*- coding: utf-8 -*-
"""代码等价登记（`core/code_equiv.py`）的守卫。"""

from __future__ import annotations

import open_guji_cv.steps  # noqa: F401  —— 注册全部 Step
from open_guji_cv.core import code_equiv
from open_guji_cv.core.code_equiv import Equiv, canonical
from open_guji_cv.core.engine import _module_source_hash
from open_guji_cv.core.step import STEPS


def test_registry_is_not_a_code_dep():
    """登记表进了谁的 code_deps，改登记就让那一步整体过期——正是它要躲开的。"""
    for sid, st in STEPS.items():
        assert "open_guji_cv.core.code_equiv" not in {type(st).__module__, *st.spec.code_deps}, sid


def test_entries_are_well_formed():
    mods = {m for st in STEPS.values() for m in (type(st).__module__, *st.spec.code_deps)}
    mods |= {o for o, _ in code_equiv.MOVED.values()}   # 搬走了的旧名：搬家前的登记留着当历史
    mods |= {o for o, _ in code_equiv.FORKED.values()}
    # 搬去书仓 code/ 的模块（2026-11-09：史記、全唐文）：cv 里的旧登记留作历史，书仓 equiv.yaml 接着链
    mods |= {e.module for e in code_equiv.ENTRIES if e.module.startswith("open_guji_cv.books.")}
    mods |= set(code_equiv.FORKED)
    mods |= set(code_equiv.SPLITS)   # 拆没了的旧模块：登记留着当历史（只增不删），指纹靠 SPLITS 里的旧哈希
    # 套书覆盖的模块（core/seg_set.OVERRIDES，如全唐文 books/quantangwen 的分叉）：不写在 code_deps 里，
    # 算这套书的册的指纹时由 replace_deps 换进去（engine.code_hash），所以也在指纹里
    from open_guji_cv.core.seg_set import OVERRIDES
    mods |= {mine for ov in OVERRIDES.values() for default, mine in ov.items() if default in mods}
    # 共用实现（core/seg_set.IMPL_OVERLAYS，如写本 impl/wenben）：同上，开了 seg_impl 的册由 replace_deps 换进去
    from open_guji_cv.core.seg_set import IMPL_OVERLAYS
    mods |= {f"{pkg}.{m}" for base, pkg, ms in IMPL_OVERLAYS.values() for m in ms if f"{base}.{m}" in mods}
    # 合算的代码哈希（glyph_match 开 stages 时的 stages_sha，结构拆分 A4）：进参数指纹
    from open_guji_cv.steps.glyph_stages import PAIR_CODE_MODS, STAGES_CODE_MODS, composite_key
    mods |= {composite_key(STAGES_CODE_MODS), composite_key(PAIR_CODE_MODS)}
    # 2026-12-06 前的旧合算键（STAGES_CODE_MODS 当时不含 ids_whole／ids_parts／ids_segment）：登记留作历史
    # 旧键＝现键的前缀（只追加模块）：每个前缀键下的登记都留作历史，不删孤儿
    mods |= {composite_key(STAGES_CODE_MODS[:n]) for n in range(1, len(STAGES_CODE_MODS))}
    seen = set()
    for e in code_equiv.ENTRIES:
        assert e.module in mods, f"{e.module} 不在任何 Step 的指纹里，登记它没用"
        assert len(e.new) == 64 and len(e.old) == 64 and e.new != e.old
        assert e.evidence.strip(), "每条登记都要写证据"
        assert (e.module, e.new) not in seen, "同一个新哈希登记了两次"
        seen.add((e.module, e.new))


def test_current_code_maps_to_registered_old_hash():
    """登记过的模块：现在的代码要么正是登记的新代码（指纹换回旧哈希），要么之后又真改了
    （不在表里，照常判过期）。这里只核前一种确实生效。"""
    for e in code_equiv.ENTRIES:
        if canonical(e.module, e.new) == _module_source_hash(e.module):
            return
    assert not code_equiv.ENTRIES, "登记表里没有一条对得上现在的代码"


def test_canonical_follows_chain_and_survives_cycles(monkeypatch):
    a, b, c = "a" * 64, "b" * 64, "c" * 64
    monkeypatch.setattr(code_equiv, "_TABLE", {"m": {a: b, b: c}})
    assert canonical("m", a) == c
    assert canonical("m", "x" * 64) == "x" * 64
    assert canonical("other", a) == a
    monkeypatch.setattr(code_equiv, "_TABLE", {"m": {a: b, b: a}})
    assert canonical("m", a) in (a, b)          # 登记成环也不死循环
    assert isinstance(Equiv("m", a, b, "x"), Equiv)


def test_entries_live_in_data_file_only():
    """登记行只在 `code_equiv_entries.jsonl`（清理 S1，2026-12-04）：模块里再写 `Equiv(...)` 字面量不会被读到，
    等于没登记——各册照样判过期，还看不出来。数据文件要在包里（随 pip 包装走），每行四个字段。"""
    import ast
    import json
    from pathlib import Path
    src = Path(code_equiv.__file__).read_text(encoding="utf-8")
    calls = [n.lineno for n in ast.walk(ast.parse(src))
             if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "Equiv" and any(k.arg for k in n.keywords)]
    assert not calls, f"core/code_equiv.py 第 {calls} 行写了 Equiv(...)：登记行追加到 code_equiv_entries.jsonl"
    f = code_equiv.ENTRIES_FILE
    assert f.parent == Path(code_equiv.__file__).parent
    lines = [x for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(lines) == len(code_equiv.ENTRIES)
    for x in lines:
        assert set(json.loads(x)) == {"module", "new", "old", "evidence"}
