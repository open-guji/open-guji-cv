"""按步冻结包（eval/frozen_pack.py）：包里装什么、目录指纹、缺页与页图不符直接报错。"""
import io
import json
import tarfile

import pytest

zstandard = pytest.importorskip("zstandard")

from open_guji_cv.eval import frozen_pack as fp
from open_guji_cv.eval.testset import check_frozen


def _pack(root, vol, pages, steps, self_hash=lambda s: f"h-{s}", skip=()):
    vd = root / vol
    raw = {}
    for s in steps:
        (vd / s).mkdir(parents=True, exist_ok=True)
        lines = []
        for p in pages:
            if (s, p) in skip:
                continue
            (vd / s / f"p{p:04d}.json").write_text(json.dumps({"step": s, "page": p}))
            e = {"key": f"p{p:04d}", "fingerprint": f"f-{s}-{p}", "sha256": f"sha-{s}-{p}", "self_hash": self_hash(s),
                 "params_hash": "ph", "cv_version": "0.0.1", "code_rev": "abc", "status": "ok",
                 "param_parts": {"k": f"h-{s}"}}
            if s == "row_segment":
                e["upstream"] = {"column_image": f"colimg-{p}"}
            lines.append(json.dumps(e))
        (vd / s / "_manifest.jsonl").write_text("\n".join(lines) + "\n")
    for p in pages:
        raw[f"{p}.png"] = {"sha256": f"img-{vol}-{p}"}
    (vd / "_raw_index.json").write_text(json.dumps(raw))
    (vd / "_source.json").write_text(json.dumps({"book_id": "b", "vol": vol, "rev": 1}))
    return root


def _yaml(tmp_path, rows):
    import yaml
    f = tmp_path / "pages.yaml"
    f.write_text(yaml.safe_dump({"book": "bk", "version": "1.0.0", "pages": rows}, allow_unicode=True))
    return f


def _rows(vol, pages, **kw):
    return [{"vol": vol, "page": p, "tier": "hard", "split": "test", "page_image_sha256": f"img-{vol}-{p}", **kw} for p in pages]


def test_build_layout_and_cut(tmp_path):
    steps = fp.stage_steps("cut")
    assert steps.index("border_detect") < steps.index("row_segment") and "cut_gate" in steps
    pack = _pack(tmp_path / "pack", "7", [3, 4], [s for s in steps if s not in ("column_gate", "row_segment_gate")])
    rows = _rows("7", [3]) + _rows("7", [4], cut_split="none")       # 只冻结不计分的页也进包
    res = fp.build("bk", "cut", _yaml(tmp_path, rows), {"7": pack}, tmp_path / "out")
    (fpr, info), = res.items()
    d = tmp_path / "out" / "after-cut"
    man = json.loads((d / f"{fpr}.json").read_text())
    blob = (d / f"{fpr}.tar.zst").read_bytes()
    assert man["pack"] == {"sha256": __import__("hashlib").sha256(blob).hexdigest(), "bytes": len(blob), "ext": "txt", "format": "tar.zst"}
    assert info["pages"] == 2 and man["fingerprint"] == fpr == fp.dir_fingerprint({s: v["self_hash"] for s, v in man["steps"].items()})
    assert [(p["vol"], p["page"]) for p in man["pages"]] == [("7", 3), ("7", 4)]
    assert man["pages"][1]["cut_split"] == "none" and man["pages"][0]["col_img_sha"] == "colimg-3"
    assert man["sources"]["7"]["param_parts"]["border_detect"] == {"k": ["h-border_detect"]}   # bench 判书层换参数用
    assert check_frozen(rows, d) is None
    raw = zstandard.ZstdDecompressor().decompress(blob)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        names = tf.getnames()
        assert all(m.mtime == 0 and m.uid == 0 and m.gid == 0 for m in tf.getmembers()) and names == sorted(names)
    assert "products/7/row_segment/p0003.json" in names and "products/7/row_segment/_manifest.p0004.json" in names
    assert "products/7/border_detect/p0003.json" in names
    # 解包：sha 不符不解；解出来是 products/<册>/<step>/…
    got = fp.unpack(man, blob, tmp_path / "x")
    assert json.loads((got / "products/7/row_segment/p0003.json").read_text()) == {"step": "row_segment", "page": 3}
    with pytest.raises(ValueError, match="sha256 与索引不符"):
        fp.unpack(man, blob + b"x", tmp_path / "y")
    assert fp.has_step(man, "7", 3, "row_segment") and not fp.has_step(man, "7", 9, "row_segment")
    # 同样内容再打一次，字节相同（内容寻址靠它）
    res2 = fp.build("bk", "cut", _yaml(tmp_path, rows), {"7": pack}, tmp_path / "out2")
    assert (tmp_path / "out2" / "after-cut" / f"{fpr}.tar.zst").read_bytes() == blob and res2.keys() == res.keys()
    # after-layout 只装第一大步
    res3 = fp.build("bk", "layout", _yaml(tmp_path, rows), {"7": pack}, tmp_path / "out")
    (f3, _), = res3.items()
    m3 = json.loads((tmp_path / "out" / "after-layout" / f"{f3}.json").read_text())
    assert "row_segment" not in m3["steps"] and "border_detect_gate" in m3["steps"] and "col_img_sha" not in m3["pages"][0]


def test_side_step_changes_fingerprint_and_stale(tmp_path):
    steps = [s for s in fp.stage_steps("layout")]
    a = _pack(tmp_path / "a", "1", [1], steps)
    b = _pack(tmp_path / "b", "1", [1], steps, self_hash=lambda s: "new" if s == "seal_detect" else f"h-{s}")   # 旁支步变了
    y = _yaml(tmp_path, _rows("1", [1]))
    fa, = fp.build("bk", "layout", y, {"1": a}, tmp_path / "oa")
    fb, = fp.build("bk", "layout", y, {"1": b}, tmp_path / "ob")
    assert fa != fb
    man = json.loads((tmp_path / "oa" / "after-layout" / f"{fa}.json").read_text())
    cur = {s: f"h-{s}" for s in steps}
    assert fp.stale_steps(man, cur) == []
    assert fp.stale_steps(man, {**cur, "seal_detect": "new", "page_survey": "x"}) == ["page_survey", "seal_detect"]


def test_missing_page_or_wrong_image_fails(tmp_path):
    steps = fp.stage_steps("layout")
    pack = _pack(tmp_path / "p", "1", [1, 2], steps, skip={("border_detect", 2)})
    with pytest.raises(SystemExit, match="1:2 缺 border_detect"):
        fp.build("bk", "layout", _yaml(tmp_path, _rows("1", [1, 2])), {"1": pack}, tmp_path / "o")
    rows = _rows("1", [1]); rows[0]["page_image_sha256"] = "other"
    with pytest.raises(SystemExit, match="页图与页表不符"):
        fp.build("bk", "layout", _yaml(tmp_path, rows), {"1": pack}, tmp_path / "o")
    # 主干步以外的步缺页不报错，记在 partial_steps
    part = _pack(tmp_path / "q", "1", [1, 2], steps, skip={("seal_detect", 2)})
    fq, = fp.build("bk", "layout", _yaml(tmp_path, _rows("1", [1, 2])), {"1": part}, tmp_path / "oq")
    mq = json.loads((tmp_path / "oq" / "after-layout" / f"{fq}.json").read_text())
    assert mq["partial_steps"] == {"1": {"seal_detect": 1}} and "seal_detect" not in mq["pages"][1]["steps"]
    assert fp.has_step(mq, "1", 1, "seal_detect") and not fp.has_step(mq, "1", 2, "seal_detect")     # 没有的页 bench 记 skipped
    with pytest.raises(SystemExit, match="没给产物包"):
        fp.build("bk", "layout", _yaml(tmp_path, _rows("9", [1])), {"1": pack}, tmp_path / "o")
    assert not (tmp_path / "o").exists()          # 有错一个包都不写
