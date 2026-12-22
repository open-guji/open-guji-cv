"""`scripts/shiji_dzg_layout.py` 记钉位指纹（`layout_slots.meta.json`）：钉位改了指纹就变，别的册的钉位改了不影响本册。"""
import importlib.util
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(_ROOT))
_SPEC = importlib.util.spec_from_file_location("shiji_dzg_layout", _ROOT / "shiji_dzg_layout.py")
sl = importlib.util.module_from_spec(_SPEC)
sys.modules["shiji_dzg_layout"] = sl
_SPEC.loader.exec_module(sl)


def _setup(tmp_path, pins):
    dz = tmp_path / "dz"
    dz.mkdir()
    rec = {"id": "0001-0001", "cols": [{"no": 0, "runs": [{"t": "text", "start": 0, "s": "天地"}]},
                                      {"no": 1, "runs": [{"t": "text", "start": 0, "s": "玄"}]}]}
    (dz / "0001.jsonl").write_text(json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
    pp = tmp_path / "page_pins.jsonl"
    pp.write_text("\n".join(json.dumps(p) for p in pins) + "\n", encoding="utf-8")
    return dz, pp


def test_meta_written_and_follows_own_vol_pins(tmp_path):
    pins = [{"book": "01", "page": 2, "head": "0001-0001 1-1a h0"}, {"book": "02", "page": 2, "head": "0001-0001 1-1a h0"}]
    dz, pp = _setup(tmp_path, pins)
    assert sl.main(["--dz", str(dz), "--pins", str(pp)]) == 0
    meta = json.loads((dz / sl.META_NAME).read_text(encoding="utf-8"))
    assert set(meta["pins_sha"]) == {"01", "02"}
    a, b = meta["pins_sha"]["01"], meta["pins_sha"]["02"]
    pins[1]["row_offset"] = 1                              # 改 02 册的钉位：02 的指纹变，01 不变
    pp.write_text("\n".join(json.dumps(p) for p in pins) + "\n", encoding="utf-8")
    assert sl.pins_sha("01", pp) == a and sl.pins_sha("02", pp) != b


def test_pins_sha_ignores_key_order_and_blank_lines(tmp_path):
    p1 = tmp_path / "a.jsonl"
    p2 = tmp_path / "b.jsonl"
    p1.write_text('{"book":"01","page":2,"head":"x"}\n\n{"book":"01","page":3,"head":"y"}\n', encoding="utf-8")
    p2.write_text('{"page":3,"head":"y","book":"01"}\n{"head":"x","page":2,"book":"01"}\n', encoding="utf-8")
    assert sl.pins_sha("01", p1) == sl.pins_sha("01", p2)
