"""free 版式按列钉子的页摘要（进 `cell_cut` 的按页指纹，`core/engine._page_tokens`）。

钉子是裁决表 `char-segmentation/manual-cells` 里 `expected.layout == "free"` 的条目（读口与格式检查在 `feedback/free_pins`、`impl/free/free_pin`，
都在 core 之上，这里只直接读 jsonl、不依赖它们）。本页有钉子才给摘要（页上所有钉了的列的格表排序后的哈希）；没有钉子给 None，指纹逐位不变。
钉子增、改、删，涉及页的 cell_cut 判过期重切，别的页不动。读裁决表按文件 (mtime, size) 缓存，逐页问不重读。"""
from __future__ import annotations

import hashlib
import json

SHARD = "char-segmentation/manual-cells"      # 同 feedback.lookup.MANUAL_CELLS_SHARD（core 不能 import feedback，守卫 test_free_pins_token_shard_matches 对着）
_CACHE: dict = {}


def page_pins_token(book: str, page: int) -> str | None:
    from .workspace import verdicts_root
    path = verdicts_root() / SHARD / "items.jsonl"
    try:
        st = path.stat()
    except OSError:
        return None
    key = (str(path), st.st_mtime_ns, st.st_size, book)
    if _CACHE.get("key") != key:
        by_page: dict[int, dict[int, list]] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            a, e = d.get("anchor") or {}, d.get("expected") or {}
            if d.get("status", "active") != "active" or str(a.get("book")) != str(book) or e.get("layout") != "free":
                continue
            if a.get("page") is None or a.get("col") is None:
                continue
            by_page.setdefault(int(a["page"]), {})[int(a["col"])] = e.get("cells")
        _CACHE.clear()
        _CACHE.update(key=key, pages={pg: hashlib.sha256(json.dumps(sorted(v.items()), sort_keys=True, ensure_ascii=False)
                                                         .encode()).hexdigest()[:16] for pg, v in by_page.items()})
    return _CACHE["pages"].get(page)
