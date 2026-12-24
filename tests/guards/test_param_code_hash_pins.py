"""进**参数指纹**的模块代码哈希钉死（CV0 12-08）。

`clustering/sim_cnn.py` 不在 glyph_match 的 `code_deps` 里，它的「只认代码」哈希由 `sim_fingerprint` 直接写进
`glyph_match.sim_model_sha`：改它一个字，所有开了 `sim_model` 的书（全唐文 glyph_sim_qtw_v2 等）从 glyph_match 起整书过期，
而 `scripts/check_fp_change.py`、`scripts/code_equiv.py check` 都只看 code_deps，查不出来（#2764 嵌入盘缓存险些因此合入）。

这里把哈希钉死：真要改 sim_cnn 的算法，就改下面的值并在 PR 里写「指纹变更：开 sim_model 的书 glyph_match 起过期」；
纯提速、缓存类改动请放在 sim_cnn 之外的新模块（由 code_deps 里的调用方接入，走正常 code_equiv 登记）。"""
from __future__ import annotations

import hashlib
from pathlib import Path

PINS = {
    "open_guji_cv/clustering/sim_cnn.py": "d0a78728b76de805",
}


def test_param_fingerprint_module_hashes_pinned():
    from open_guji_cv.core.engine import code_only_text
    root = Path(__file__).resolve().parents[2]
    for rel, want in PINS.items():
        h = hashlib.sha256(code_only_text((root / rel).read_text(encoding="utf-8")).encode("utf-8")).hexdigest()
        assert h.startswith(want), (
            f"{rel} 的代码哈希变了（{h[:16]} ≠ {want}）：它直接进参数指纹，开了对应开关的书会整书过期，"
            "code_equiv 登记救不回来。见本文件模块头。")
