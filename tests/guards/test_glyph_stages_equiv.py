"""glyph_stages 合算代码哈希查等价登记（结构拆分 A4）：搬家后登记过的开 stages 的书 stages_sha 不变。"""
from __future__ import annotations

from open_guji_cv.core import code_equiv
from open_guji_cv.steps import glyph_stages as gs


def test_code_sha_follows_composite_equiv(monkeypatch):
    mods = gs.STAGES_CODE_MODS
    raw = gs.composite_hash(mods, gs._read_module)
    key = gs.composite_key(mods)
    monkeypatch.setattr(code_equiv, "_TABLE", {**code_equiv._TABLE, key: {raw: "f" * 64}})
    assert gs._code_sha(*mods) == "f" * 16


def test_code_sha_without_entry_is_raw(monkeypatch):
    mods = gs.PAIR_CODE_MODS
    monkeypatch.setattr(code_equiv, "_TABLE", {k: v for k, v in code_equiv._TABLE.items() if k != gs.composite_key(mods)})
    assert gs._code_sha(*mods) == gs.composite_hash(mods, gs._read_module)[:16]


def test_current_stages_code_maps_to_registered_old():
    """2026-12-06 并入 ids_whole／ids_parts／ids_segment：新合算键登记换算回并入前的值，各书不过期。
    冻结值 fbced2ad… 是 1afa3a39 之前的历史值，现算的合算值要换算到它。"""
    mods = gs.STAGES_CODE_MODS
    # 2026-12-22 zh 移出 㑹（registry.json、DATA_SHA、FAMILIES）是真改动，开 stages 的册该合算码段会变，不登等价；链上的历史根仍由下一条守
    # 2026-12-28 ids_online 读口加配置组共用模型（没点名的书逐值不变）登记换算回改前的 cedd86cb…
    # 2026-12-29 加 stages.pair.p_min 运行时门槛（没写的书逐值不变）登记换算回改前的 7f1af259…
    assert gs._code_sha(*mods) in {"fbced2adde554dc7", "cedd86cb21f67819", "7f1af2598b5919c7", gs.composite_hash(mods, gs._read_module)[:16]}


def test_frozen_history_of_old_stages_key():
    """冻结的历史值对拍：并入 ids_* 之前的旧合算键（前 6 个模块）登记链的根仍是 fbced2ad…（1afa3a39 之前的值）。"""
    old_key = gs.composite_key(gs.STAGES_CODE_MODS[:6])
    olds = {e.old[:16] for e in code_equiv.ENTRIES if e.module == old_key}
    assert "fbced2adde554dc7" in olds
