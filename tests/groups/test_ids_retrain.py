"""本书重训 IDS 模板（`groups/ids_retrain`）：模板库文件里的 `spec` 覆盖 `SPECS`；清标签只去被别的类高把握推翻的非人裁格。"""

import numpy as np

from open_guji_cv.groups import ids_online as O, ids_retrain as R


def _bank(tmp_path, spec=None):
    d = O.dump_bank("men", {"門": [np.zeros((48, 48), np.float32)], "問": [np.ones((48, 48), np.float32)]}, {}, size=48)
    if spec is not None:
        d["spec"] = spec
    p = tmp_path / "men.json"
    O.write_bank(d, p)
    return p


def test_bank_spec_overrides_specs(tmp_path):
    assert O._spec_for("men", _bank(tmp_path)) is None
    sp = O._spec_for("men", _bank(tmp_path, {"min_margin": 1.23}))
    assert sp.min_margin == 1.23 and sp.whole == O.SPECS["men"].whole


def test_bank_spec_changes_bank_hash(tmp_path):
    a = _bank(tmp_path).read_bytes()
    assert a != _bank(tmp_path, {"min_margin": 1.23}).read_bytes()      # 门槛进文件 → 进指纹


def test_clean_drops_confident_overturn_but_keeps_human(monkeypatch):
    cells = [dict(id="a", form="門", ch="match_ref"), dict(id="b", form="門", ch="human"), dict(id="c", form="門", ch="match_ref")]
    calls = []

    def fake(g, cs, sp, bank=None):
        calls.append(len(cs))
        allr = [dict(form="門", pick="問", m=0.9, id="a", ch="match_ref"), dict(form="門", pick="問", m=0.9, id="b", ch="human"),
                dict(form="門", pick="門", m=0.9, id="c", ch="match_ref")]
        return [r for r in allr if r["id"] in {c["id"] for c in cs}]
    monkeypatch.setattr(R, "lovo", fake)
    kept, dropped, human = R.clean("men", cells, O.SPECS["men"], {"門", "問"})
    assert [c["id"] for c in kept] == ["b", "c"] and [d["id"] for d in dropped] == ["a"] and [d["id"] for d in human] == ["b"]


# ── 整套重训（清理 B4b，2026-12-04）：自造三册「王／玉」字块，跑 gather → clean → 按册留出 → 审计 → 写模板库 ──

def _glyph(ch, rng):
    import cv2
    g = np.full((48, 48), 255, np.uint8)
    dx, dy = rng.integers(-2, 3, 2)
    for y in (10, 24, 38):
        cv2.line(g, (8 + dx, y + dy), (40 + dx, y + dy), 0, 3)
    cv2.line(g, (24 + dx, 10 + dy), (24 + dx, 38 + dy), 0, 3)
    if ch == "玉":
        cv2.circle(g, (33 + dx, 31 + dy), 3, 0, -1)
    return g


def _books(tmp_path, n_per=6, vols=("v1", "v2", "v3")):
    import json
    from open_guji_cv.utils.image_io import imwrite
    rng = np.random.default_rng(0)
    prod, imgs = tmp_path / "prod", tmp_path / "imgs"
    for vol in vols:
        cells, boxes, n = [], [], 2 * n_per + 2
        W = 48 * n
        page = np.full((48, W), 255, np.uint8)
        forms = ["王"] * n_per + ["玉"] * n_per + ["王", "玉"]
        chans = ["match_ref"] * (2 * n_per - 1) + ["human", "context", "context"]   # 末两格走审计通道
        for i, (ch, chan) in enumerate(zip(forms, chans)):
            page[:, 48 * i:48 * (i + 1)] = _glyph(ch, rng)
            cid = f"{vol}:1:1:{i + 1}"
            cells.append({"id": cid, "char": ch, "admit": True, "channel": chan})
            boxes.append({"id": cid, "bbox_page": [W - 48 * (i + 1), 0, W - 48 * i, 48]})
        for sub, body in (("char_decide", {"char_decide": {"page": 1, "columns": [{"col": 1, "chars": cells}]}}),
                          ("cell_shrink", {"char_index": {"page": 1, "columns": [{"col": 1, "chars": boxes}]}})):
            (prod / vol / sub).mkdir(parents=True, exist_ok=True)
            (prod / vol / sub / "p0001.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
        (imgs / vol).mkdir(parents=True)
        imwrite(str(imgs / vol / "1.png"), page)
    return prod, imgs


def test_gather_and_audit_cells(tmp_path):
    prod, imgs = _books(tmp_path)
    cells = R.gather(prod, imgs, "wyu", per_vol=10, cap=100)
    assert len(cells) == 3 * 12 and {c["form"] for c in cells} == {"王", "玉"}
    assert all(c["gray"].shape[0] == 48 for c in cells) and {c["book"] for c in cells} == {"v1", "v2", "v3"}
    assert len(R.gather(prod, imgs, "wyu", per_vol=2, cap=100)) == 3 * 2 * 2
    aud = R.audit_cells(prod, imgs, "wyu")
    assert len(aud) == 6 and {c["ch"] for c in aud} == {"context"}
    assert R._imread_gray(imgs / "nope.png") is None


def test_retrain_end_to_end_writes_bank_and_report(tmp_path, capsys):
    import json
    prod, imgs = _books(tmp_path)
    out, rep = tmp_path / "out", tmp_path / "rep"
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps({"v1:1:1:13": "整理本标错"}), encoding="utf-8")
    assert R.main(["wyu", "--prod", str(prod), "--imgs", str(imgs), "--out", str(out), "--report", str(rep),
                   "--audit-ok", str(ok), "--audit", "10"]) == 0
    card = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert card["group"] == "wyu" and card["cells_before"] == 36 and card["audit_cells"] == 6
    assert card["threshold"] >= 0.5 and card["cells_after"] + card["dropped"] == 36
    bank = json.loads((out / "wyu.json").read_text(encoding="utf-8"))
    assert bank["spec"] == {"min_margin": card["threshold"]} and set(bank["templates"]) >= {"王", "玉"}
    assert bank["source"]["retrain"]["cells_before"] == 36
    r = json.loads((rep / "wyu.json").read_text(encoding="utf-8"))
    assert {"dropped_cells", "human_cells_to_review", "audit_diff_cells", "classes"} <= set(r)
    assert O._spec_for("wyu", out / "wyu.json").min_margin == card["threshold"]


def test_main_needs_inputs(tmp_path):
    import pytest
    with pytest.raises(SystemExit):
        R.main(["wyu", "--prod", str(tmp_path)])


def test_gather_gold_injects_human_cells_with_alias(tmp_path):
    """`--gold`：金标格不看放行通道直接按 bbox 裁；alias 把码位不同的字并进模板类；组外字不收；金标后写覆盖放行通道。"""
    import json
    prod, imgs = _books(tmp_path)
    gold = {"v1:1:1:1": "王", "v1:1:1:7": "玉", "v2:1:1:2": "𨽾", "v3:1:1:3": "无关", "v9:1:1:1": "王"}
    got = R.gather_gold(prod, imgs, gold, {"王", "玉"}, {"𨽾": "玉"})
    assert {(c["id"], c["form"], c["ch"]) for c in got} == {("v1:1:1:1", "王", "human"), ("v1:1:1:7", "玉", "human"), ("v2:1:1:2", "玉", "human")}
    g = tmp_path / "gold.json"
    g.write_text(json.dumps({"a#1": {"key0": "v1:1:1:1", "char": "王"}, "v1:1:1:7": "玉"}), encoding="utf-8")
    assert R._load_gold(g) == {"v1:1:1:1": "王", "v1:1:1:7": "玉"} and R._load_gold(None) is None
    out, rep = tmp_path / "out", tmp_path / "rep"
    assert R.main(["wyu", "--prod", str(prod), "--imgs", str(imgs), "--out", str(out), "--report", str(rep), "--audit", "0",
                   "--gold", str(g)]) == 0
