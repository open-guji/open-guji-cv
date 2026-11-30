"""合成页逐字节对照：同一批输入（备选列在、alt_columns 关）在旧／新代码下跑 3b／3c／3d／收尾，打印各产物 JSON 的 sha256。"""
import sys, json, hashlib, tempfile, pathlib
root = sys.argv[1]
sys.path.insert(0, root); sys.path.insert(0, root + "/tests")
import numpy as np
from helpers import make_book, make_ctx, page_chars, page_match, run_steps, write_product
from test_glyph_near_rr_shape import _write_model
from test_rr_shape import ba, ren, ru
from open_guji_cv.products.kinds.chars import ColumnChars, PageChars, CharRec
from open_guji_cv.products.kinds.recog import ColumnMatch, MatchRec
from open_guji_cv.steps import glyph_candidate as GC

class FakeCnn:
    available = True
    def embed(self, imgs):
        return np.stack([np.array([1.0, 0.0] if float(im.astype(float).sum()) < 1000 else [0.0, 1.0], np.float32) for im in imgs])
GC._PACK.update(cnn=FakeCnn(), mat=np.array([[1.0, 0.0], [0.0, 1.0]], np.float32), chars=["甲", "乙"], index={"甲": 0, "乙": 1}, family=lambda c: [])

tmp = pathlib.Path(tempfile.mkdtemp())
mf = _write_model(tmp / "rr_shape.json")
out_all = {}
for tag, with_alt in (("noalt", False), ("alt_present_off", True)):
    groups = {"rr": {"ref": "rr", "trigger": "cands", "methods": {"rr_shape": str(mf)}}}
    book = make_book("tbook", params={"glyph_near": {"groups": groups}, "cell_traits": {"enabled": True},
                                      "glyph_candidate": {"enabled": True, "model": "fake"}, "glyph_analyzer": {"enabled": True}})
    d = tmp / tag; d.mkdir()
    ctx = make_ctx(d, book, raw={1: np.full((400, 300), 255, np.uint8)})
    main = page_chars(recs=[{"slot": s, "bbox_page": (30.0, 10.0 + 50 * s, 70.0, 50.0 + 50 * s), "patch_key": f"p0001c01s{s}"} for s in (1, 2, 3)])
    alt_cols = []
    if with_alt:
        alt_cols = [ColumnChars(col=1, ok=True, chars=[CharRec(id=f"tbook:1:1:{s}", slot=s, pos=s, idx=s - 1, cell_type="char", bbox_col=(0.0, 0.0, 0.0, 0.0),
                    bbox_page=(30.0, 20.0 + 50 * s, 70.0, 60.0 + 50 * s), patch_key=f"p0001c01s{s}alt") for s in (1, 2, 3)])]
    chars = PageChars(page=1, columns=main.columns, alt_columns=alt_cols)
    match = page_match(recs=[{"slot": s, "verdict": "unsure", "candidates": [("人", 0.9), ("八", 0.89)]} for s in (1, 2, 3)])
    if with_alt:
        match = match.model_copy(update={"alt_columns": [ColumnMatch(col=1, ok=True, chars=[MatchRec(id=f"tbook:1:1:{s}", slot=s, verdict="unsure", candidates=[("八", 0.9)]) for s in (1, 2, 3)])]})
    write_product(ctx, "glyph_match", 1, glyph_match=match)
    write_product(ctx, "cell_shrink", 1, char_index=chars)
    for s, im in {1: ba(), 2: ren(), 3: ru()}.items():
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}", im)
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}alt", ru())
    out = run_steps(ctx, 1, ["glyph_near", "cell_traits", "glyph_candidate", "glyph_analyzer"])
    for k, v in sorted(out.items()):
        out_all[f"{tag}/{k}"] = hashlib.sha256(v.model_dump_json().encode()).hexdigest()[:16]
        if k == "glyph_candidate":
            pass
print(json.dumps(out_all, indent=1, sort_keys=True))
