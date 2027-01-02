"""page_layout 第 3 步验收：把一册的旧写法改写成 page_layout，比各步指纹逐位相同（不读产物，上游 sha 记成常量）。

    python scripts/page_layout_fp_check.py <书仓>/books/<册>.yaml [--pages 1-200]

改写后的 yaml 写在临时目录（config/ 链回原书仓），原书仓不动。报：步数×页数、指纹不同的格。
"""
from __future__ import annotations

import argparse
import copy
import os
import sys
import tempfile
from pathlib import Path

import yaml

from open_guji_cv.core.book import load_book
from open_guji_cv.core.engine import Engine
from open_guji_cv.core.page_kinds import KIND_PARAM, fold_layer
from open_guji_cv.core.page_layout import expand
from open_guji_cv.core.page_layout_compat import from_book_fields, from_layout_hints, from_params
from open_guji_cv.core.pipeline import load_pipeline


def rewrite(raw: dict) -> dict:
    """旧写法 → page_layout（能翻的都翻）。"""
    folded = fold_layer("册", raw)
    layout, rest, _ = from_params(folded.get("params") or {})
    out = {k: v for k, v in raw.items() if k not in ("page_kinds", "params", "layout_hints", "chars_per_line_pages")}
    pk_back = {}
    for kind, (sid, fld) in KIND_PARAM.items():       # 没翻的页型（no_ref）照旧写回 page_kinds
        if fld in (rest.get(sid) or {}):
            pk_back[kind] = rest[sid].pop(fld)
            if not rest[sid]:
                rest.pop(sid)
    if pk_back:
        out["page_kinds"] = pk_back
    if rest:
        out["params"] = rest
    pages = dict(layout.get("pages") or {})
    extra = {}
    if raw.get("layout_hints"):
        extra = from_layout_hints(raw["layout_hints"])
    for p, e in from_book_fields(raw).items():
        extra.setdefault(p, {}).update(e)
    for p, e in extra.items():
        hit = [k for k in pages if p in expand(k)]
        if hit:                                      # 和 page_kinds 翻出的条目撞页：单页条目叠上去（窄的盖宽的）
            pages[str(p)] = {**(pages.get(str(p)) or {}), **e}
        else:
            pages[str(p)] = e
    if pages:
        out["page_layout"] = {"pages": pages}
    return out


def _no_central_pins():
    """本机没有中心库数据（云端）时：钉子校验两边一样地跳过，只比改写本身的影响。"""
    from open_guji_cv.core import corpus_pin
    corpus_pin._check_pin_once = lambda *a, **k: None
    corpus_pin.corpus_token = lambda *a, **k: "pin"


def _rest(params: dict) -> str:
    """去掉 page_layout 会编译出的字段后的 params（json），两边应完全相同。"""
    import json
    from open_guji_cv.core.page_layout_compat import COL_FIELDS, COLS_FIELD, COLS_STEPS, FIELDS
    drop = set(FIELDS) | set(COL_FIELDS) | {(s, COLS_FIELD) for s in COLS_STEPS}
    out = {sid: {k: v for k, v in kv.items() if (sid, k) not in drop} for sid, kv in (params or {}).items() if isinstance(kv, dict)}
    return json.dumps({k: v for k, v in out.items() if v}, sort_keys=True, ensure_ascii=False, default=str)


def fps(yaml_path: Path, pages: list[int]) -> dict:
    book = load_book(yaml_path.stem, yaml_path.parent)
    pl = load_pipeline("guji_default", book=book)
    eng = Engine(book, pl, log=lambda s: None)
    eng.upstream_shas = lambda step, page: {"up": "0"}
    from open_guji_cv.core.page_params import PAGE_PARAMS
    from open_guji_cv.core.step import CPL_PAGES_STEPS, STEPS
    touch = set(PAGE_PARAMS) | set(CPL_PAGES_STEPS) | {"block_detect"}
    out = {"__params_rest__": _rest(book.params)}
    for sid in eng._default_steps(None)[0]:
        if sid not in touch:        # 其余步的参数不受 page_layout 影响：整表比（__params_rest__），不逐页算指纹（有的步建参数很慢）
            continue
        st = STEPS[sid]
        for p in pages:
            out[(st.spec.id, p)] = eng.fingerprint(st, p)[0]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("yaml")
    ap.add_argument("--pages", default="1-200")
    ap.add_argument("--strip", default="", help="两边都去掉的顶层键（逗号分隔），如本机没有中心库数据时去掉 corpus,glyph_pin")
    a = ap.parse_args(argv)
    src = Path(a.yaml).resolve()
    raw = yaml.safe_load(src.read_text(encoding="utf-8"))
    strip = [k for k in a.strip.split(",") if k]
    if strip:
        _no_central_pins()
    raw = {k: v for k, v in raw.items() if k not in strip}
    new = rewrite(raw)
    pages = expand(a.pages)
    named = set()
    for k in (new.get("page_layout") or {}).get("pages", {}):
        named |= set(expand(k))
    pages = sorted(set(pages) | named)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "books").mkdir()
        if (src.parent.parent / "config").exists():
            os.symlink(src.parent.parent / "config", root / "config")
        for f in ("workspace.yaml",):
            if (src.parent.parent / f).exists():
                os.symlink(src.parent.parent / f, root / f)
        (root / "old").mkdir()
        for sub in ("config", "workspace.yaml"):
            if (root / sub).exists():
                os.symlink(root / sub, root / "old" / sub) if False else None
        old = root / "books" / ("old_" + src.name)
        old.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
        dst = root / "books" / src.name
        dst.write_text(yaml.safe_dump(new, allow_unicode=True, sort_keys=False), encoding="utf-8")
        a_fp = fps(old if strip else src, pages)
        b_fp = fps(dst, pages)
    diff = [k for k in a_fp if a_fp[k] != b_fp.get(k)]
    if "__params_rest__" in diff:
        print("  其余参数不同")
    print(f"{src.parent.parent.name}/{src.name}：page_layout 条目 {len((new.get('page_layout') or {}).get('pages', {}))}，"
          f"步×页 {len(a_fp)}，指纹不同 {len(diff)}")
    import collections
    print("  按步：", dict(collections.Counter(k[0] if isinstance(k, tuple) else k for k in diff)))
    for k in diff[:3]:
        print("  ", k)
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main())
