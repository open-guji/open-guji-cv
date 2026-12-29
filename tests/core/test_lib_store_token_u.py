"""库字档指纹不随字格永久编号 u 变（12-29）：u 只是格的身份标识，加了 u 的实例文件与没加时指纹相同。"""

import json

from open_guji_cv.core.engine import _without_u


def _line(d, **kw):
    return json.dumps(d, ensure_ascii=False, sort_keys=True, **kw)


def test_without_u_is_identity_when_no_u():
    data = (_line({"instance_id": "v2:vol01:1:1:1", "label": "甲"}) + "\n").encode()
    assert _without_u(data) is data


def test_without_u_matches_unstamped_export():
    rows = [{"instance_id": "v2:vol01:1:1:1", "label": "甲", "unicode_cp": 30002},
            {"instance_id": "v2:vol01:1:1:2", "label": "乙", "unicode_cp": 20057}]
    plain = "".join(_line(r) + "\n" for r in rows).encode()
    stamped = "".join(_line({**r, "u": 7 + i}) + "\n" for i, r in enumerate(rows)).encode()
    compact = "".join(json.dumps({**r, "u": 7 + i}, ensure_ascii=False, separators=(",", ":")) + "\n"
                      for i, r in enumerate(rows)).encode()
    assert _without_u(stamped) == plain
    assert _without_u(compact) == plain
