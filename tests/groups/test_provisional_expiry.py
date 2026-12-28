"""暂归一兜底表每组都要登记到期日（形近字线 12-28）：``config/provisional_expiry.json`` 与 ``registry.PROVISIONAL`` 一一对应。"""
import json
from datetime import date
from pathlib import Path

from open_guji_cv.core.corpus_pin import ITEMS
from open_guji_cv.groups.registry import PROVISIONAL

ROOT = Path(__file__).resolve().parents[2]
F = ROOT / "config" / "provisional_expiry.json"
DOC = json.loads(F.read_text(encoding="utf-8"))
G = DOC["groups"]
#: 補𥙷 用户 12-24 定为一般形近字，要从兜底表拿掉，所以不登记到期日；拿掉以后这一项一起删
LEAVING: set = set()


def test_every_group_registered_and_nothing_extra():
    assert DOC["format"] == "provisional_expiry/1"
    assert not set(PROVISIONAL) - set(G) - LEAVING, "PROVISIONAL 加了组没登记到期日：在 config/provisional_expiry.json 补一行"
    assert not set(G) - set(PROVISIONAL), "登记里有兜底表已经没有的组：删掉那一行"
    assert not LEAVING & set(G)


def test_fields_match_table():
    for g, x in G.items():
        p = PROVISIONAL[g]
        assert x["to"] == p.to and set(x["forms"]) == set(p.forms), f"{g}：归到的字或写法与兜底表对不上，改表要同时改登记"
        assert all(str(x[k]).strip() for k in ("by", "basis", "source", "exit")), g
        assert isinstance(x["traced"], bool), g


def test_dates_valid():
    for g, x in G.items():
        assert date.fromisoformat(x["decided"]) < date.fromisoformat(x["expires"]), g
    assert len({x["expires"] for x in G.values()}) >= 3, "到期日要分批，不要挤在同一天"


def test_not_in_corpus_manifest():
    """到期日会改；进了底库清单就得为它出新底库、钉旧底库的册会拒跑。"""
    for _group, root, pat in ITEMS:
        if root == "repo":
            assert F not in set(ROOT.glob(pat)), pat
