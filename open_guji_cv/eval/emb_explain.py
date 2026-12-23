"""向量包规格对不上时的说明（GM2 起草，CV3 12-23 审；只用于报错信息）。

放在 eval/ 而不是 clustering/emb_pack.py：emb_pack 是 3c glyph_candidate 的 code_deps，往里加函数会让各册 3c 产物指纹变、判过期。
"""
from __future__ import annotations

import json
from pathlib import Path

from ..clustering.emb_pack import EMB_DIR, SPEC_KEYS, current_spec, manifests

#: 发布版用的 8 个字体档（`font_candidates.FONT_ORDER` 四套）；前 7 个 `guji font fetch` 从 R2 取，康熙体是商业字体、不进 R2，随 git 仓走（fonts/kangxi/）
EXPECTED_FONT_FILES = ("I.Ming-8.10.ttf", "Jigmo.ttf", "Jigmo2.ttf", "Jigmo3.ttf", "TypeLand-KhangXiDict.otf",
                       "GenRyuMin2TC-R.otf", "GenWanMin2TC-R.otf", "GenYoMin2TC-R.otf")


def explain_mismatch(spec: dict | None = None, emb_dir: Path = EMB_DIR) -> str:
    """本机规格找不到同规格向量包时，说清楚哪一项对不上、怎么补（SGW 12-23：只报 font_fp 不同，不知道缺哪个字体）。"""
    spec = spec or current_spec()
    ms = manifests(emb_dir)
    if not ms:
        return "仓里没有任何已发布向量包清单（config/hanzi/emb/）"
    near = max(ms, key=lambda m: sum(m.get("spec", m).get(k) == spec.get(k) for k in SPEC_KEYS))
    diff = [k for k in SPEC_KEYS if near.get("spec", near).get(k) != spec.get(k)]
    out = [f"与最接近的已发布版 {near['version']} 对比，不同项：{'、'.join(diff) or '无'}"]
    if "font_fp" in diff:
        from ..clustering.font_candidates import _font_files, _REPO_ROOT
        have = {Path(f).name for f in _font_files(str(_REPO_ROOT / "fonts"))}
        miss = [n for n in EXPECTED_FONT_FILES if n not in have]
        extra = sorted(have - set(EXPECTED_FONT_FILES))
        if miss:
            out.append(f"本机 fonts/ 缺 {len(miss)} 个字体档：{'、'.join(miss)}。"
                       + ("TypeLand-KhangXiDict.otf 是商业字体，不在 R2，在 git 仓 fonts/kangxi/ 里：`git checkout -- fonts/kangxi`（或整仓更新到发布该向量包的 cv 版本）；"
                          if "TypeLand-KhangXiDict.otf" in miss else "")
                       + "其余用 `guji font fetch` 取")
        elif extra:
            out.append(f"本机 fonts/ 多出字体档：{'、'.join(extra)}（指纹把它们也算进去了），移走再试")
        else:
            out.append("字体档名字齐全但内容不同：核对 sha（config/font-registry.json 记了每个档的 sha256）；`guji font fetch` 不会覆盖已有的错版本，删掉那个档再取")
    if "ckpt_fp" in diff:
        out.append("模型 checkpoint 不同：`guji model fetch`")
    if "code_fp" in diff:
        out.append("渲染／前向代码不同：本机 cv 版本和发布向量包时的不是同一版，换到发布过该包的 cv 版本")
    return "；".join(out)
