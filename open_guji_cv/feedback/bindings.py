# -*- coding: utf-8 -*-
"""人裁 → 现在哪一格：绑定表。切分一变按页自动重算，下游一律经它读人裁。

设计见 overview `进度/总览/15-人裁锚定与重切后重绑定.md`；锚的格式见 `anchor.py`。

## 状态

| 状态 | 条件 | 下游 |
|---|---|---|
| `valid` | 锚框与**同编号**的现格是同一块：框几乎没动（IoU ≥ `IOU_SAME`），或重合/包含且图块像 | 照常采信 |
| `rebound` | 同上，但落在**另一个编号**上——列内多切/少切一格后整列顺移的那种 | 改绑到新编号采信 |
| `review` | 切开（锚框里落着两个以上的现格）、合并、只部分重合，或重合但图块不像 | **不采信**，回待审 |

「框几乎没动就不看图块」：原图不变，同一块像素就是同一个字；而字块图会因 Step4 去噪、收紧、
掩膜改动而变——bxgb 实测 6 条框完全没动（IoU=1.0）、图块相似度却只有 0.61~0.87，看图块会误判成待审。
「包含」：夹注判法改了之后格只剩右半（bxgb `3:4:5`「覿」，IoU 0.50），新格整个落在锚框里、且锚框里只有它一格 → 看图块。
| `void` | 锚框处已经没有格 | 不采信 |
| `unanchored` | 老裁决、既补不出框也没有当时的图：裁于现行切分之后 → 视同 valid；之前 → 不采信 | 同左 |

**补锚档**（`feedback/anchors/<book>.jsonl`，`anchor_backfill.py`，2026-09-28）：没有 `target.anchor` 的老事件先查这里。
锚里是 `ink_bbox`（当时字块图在原图上找回的墨框）的，按「墨框 ≥80% 落在某一现格、第二格 <20%」绑
（`anchor_backfill.bind_ink`）：落在同编号 → `valid`，别的编号 → `rebound`，跨两格 → `review`，落空 → `void`。

**迁移补锚闸**（2026-11-17，ZM 第一册线报）：补锚档里 `source=backfill:migrated` 的行（cellvotes rebase 迁移事件无框，
取 r9c 包同编号格的框补的）可能错一格。事件 `target.anchor.migrated_from.id` 指的上一版事件在补锚档里有框的，
两个框各自落到 IoU 最高的现格；不是同一格 → `review`（`why=migrated_prev_differs`，行里多 `prev_bound`/`prev_iou`）。
上一版没框的照旧。见 `_migrated_prev_anchor`。

**图像指纹优先**（2026-10-01，D2/#323）：事件锚里带 `evidence.fp`（`anchor.evidence_for`，口径 =
`gold/drift.fingerprint`）的，先拿它与候选现格的字块图比：相同/近似（差 ≤ `drift.FP_TOL`）才认
（`valid`/`rebound` 照几何定），不像一律 `review`——**包括框几乎没动（IoU ≥ `IOU_SAME`）的**：
X2 实测切分重算后同一块像素上的格已经改成完整字，裁决却还挂着。行里多一列 `fp_diff`。现格没有字块图
（缓存没了）→ 退回下面的老规则。没有指纹的旧事件完全照老规则。

没有框、但字形库里有当时的图（老裁决常见）：同编号现格的图像 → `valid`，不像 → `review`。

## 老裁决补锚（事件里 `target.anchor` 为空、补锚档里也没有）

几何：按裁决时间找**当时那一版** Step3 产物——现行版（manifest 时间之后的裁决）、`_prev/` 上一版、
`<step>.bak-YYYYMMDD/` 手工备份——取那一版里这个编号的 `quad_page`。原图不变，所以当时的框与现在的框可比。
`_prev/` 的起点取 manifest 历史里**头一次写出这份内容**的时间；查不到就不用它（2026-09-28 修：
原来起点写死 −∞，vol02 09-27 快照导入后 `_prev` 是 09-27 的上一版，4441 条 09-06 起的老裁决
全被当成「按 `_prev` 裁的」、与现行版一比全是 valid——假有效）。
图块：字形库里入库的人裁存了当时的图块（`instances.patch_png`），拿来与现格比。

## 缓存与及时性

每页一份 `feedback/bindings/<book>/pNNNN.json`，记算它时的 Step3 产物 sha、字块那一步（`cell_shrink`）的产物 sha
与本页裁决事件的签名；任一变了（重切了 / 字块重算了 / 有新裁决）就在下一次读的时候重算。所以**不用记得去跑**，谁读谁触发。

## `status` 与 `return_status`：两列，答的是两件不同的事（2026-09-27）

总览/13（打回台账）并入本篇（总览/15）之后，绑定行上会同时出现两组状态字段，
**别混进同一列**——对照见 overview `进度/总览/17-13并入15-字段对照.md`：

| 字段 | 答的问题 | 取值 | 谁定 |
|---|---|---|---|
| `status`（上面那张表） | 这条裁决现在还对不对得上格（认不认锚） | valid/rebound/review/void/unanchored | 重切前后的几何/图块比对，见本文件 |
| `return_to`／`return_reason`／`return_status` | 这一格的上游处理有没有问题、该退给谁、退回工单办完了没 | to_step 字符串／reason 枚举／open-fixed-wontfix | `feedback/returns.py`，从 `confirm(seg_defect)`／`cutline`／`n_body_slots` 等事件现算 |

一条裁决完全可能同时是 `status=valid`（这一格锚定还对得上）**且** `return_status=open`
（但人另外标过这一格切分有问题，该退回 Step3 重切）——两件事互不遮挡。三个 `return_*`
字段都可空：空 = 这一格没有被打回过。
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path

from ..core.ruling_pos import IOU_SAME, POS_CONTAIN, POS_IOU_MIN, pos_check  # noqa: F401
from ..core.voids import _PIN_STATE_MEMO, _VOID_MEMO, removed_pin_events, voided_event_ids
from ..gold.drift import FP_TOL
from .anchor import parse_cell_key, patch_key, patch_path, quad_bbox
from .events import counts_as_pin, u_shadowed_ids

IOU_OK = 0.6          # 重合到这个程度、且图块也像，才算「还是那一格」
IOU_GONE = 0.15       # 低于这个算「那一格没了」
SIM_OK = 0.90         # 图块相似度（elastic cov）；vol02 漂移检查：未动的 1,122 条 ≥0.9，漂移的 30 条 <0.9
USE_STATUSES = ("valid", "rebound")
COL_SHIFT_MIN = 3     # R3 整列同量偏移：同页同列 rebound ≥ 这么多条、偏移一致
COL_SHIFT_EQUAL_OK = 2  # …且其中 ctx=equal 的旁证少于这么多条 → 整列回待审
#: 补锚档里「cellvotes rebase 迁移事件无框、取迁移目标版同编号格的框」补的锚（2026-11-13 殿本写入）。
#: 那一版的格号可能与事件迁移时的格号差一格，框就是邻格的——见 `_migrated_prev_anchor`。
#: 换页图后按平移表补的锚（新图坐标；manager `guji uid anchor-shift` 写进补锚档，原事件不改，2026-12-23）。
#: 锚里带 `source_rev`＝补锚时对应的新页表版本：**只在现行产物的页表 rev 与它相同时**才用，且与事件自带框冲突时**以它为准**
#: （自带框是旧图坐标：三国志 14 实测不补有 9/29 静默绑错，补了 26/26 绑对）。
SHIFT_SOURCE = "shift:revs"
MIGRATED_SOURCE = "backfill:migrated"


def strict_enabled() -> bool:
    """R1/R3 严格绑定开关（缺省关，环境变量 `GUJI_BINDINGS_STRICT=1` 开；GUJI-555，Milo 10-17）。

    关时 `compute_page`／`human_chars` 行为与改前逐字节一致。开时：
    R3-1 补锚 ink 路径 rebound 且上下文核对 `differ` → `review`；
    R3-2 同页同列 ≥`COL_SHIFT_MIN` 条 rebound 偏移一致、ctx=equal 旁证 < `COL_SHIFT_EQUAL_OK` → 整列 `review`；
    R1  `lookup.human_chars`：同一格有更晚的事件且它不可用（unanchored／review／void）→ 更早的事件不再顶上。
    """
    import os
    return os.environ.get("GUJI_BINDINGS_STRICT", "").strip().lower() in ("1", "true", "yes", "on")


def pos_gate_enabled() -> bool:
    """读口位置核对分级处置开关（缺省开；设 `GUJI_RULING_POS_GATE=0` 可关；PATCH E）。

    SA17（2026-12-25）实测 5 册 0 误退 `human`，且 `2bf4f30` 已补齐 `actor="model", level=None` 旧回填事件识别。
    关时只计算并写 `pos_status` / `pos_iou`（统计留痕用），不改现有 `status` / `bound` 判定。
    开时按级别分级处置：
    - `ai` 级：`pos_status in ("mismatch", "drift", "split_merge")` → `status="review"`, `why=f"pos_{pos_status}"`；
    - `human` 级：`pos_status == "mismatch"` → `status="review"`, `why="pos_mismatch"`；
      `drift` / `split_merge` → 保留 `warn=f"pos_{pos_status}"`（不改不删原裁定）。
    """
    import os
    raw = os.environ.get("GUJI_RULING_POS_GATE")
    if raw is None or not raw.strip():
        return True
    return raw.strip().lower() not in ("0", "false", "no", "off")
_MEMO: dict = {}
_PAGE_MEMO: dict = {}    # (书, 产物库根, 页) → (cells_sha, 本页事件签名, rows)；提交一条裁决只让它那一页失效（GUJI-525）
_VERSION = 9          # 判定规则/行格式改了就加 1，缓存自动作废（9：无框旧人裁的库图须早于当时那版切分被换掉；4：加 return_to/reason/status 三字段；5：补锚档、_prev 起点；6：图像指纹优先、行加 fp_diff；7：缓存键加字块那一步的 sha、字块图验戳；8：缓存缺字块图现切、行加 why=no_patch）


def _algo_hash() -> str:
    """绑定算法的代码哈希（本模块＋anchor＋anchor_backfill 源码）：进缓存键（2026-11-26，GM2／CV0）。
    `feedback/bindings/` 随中心库同步，别的机器、别的 cv 版本算的缓存只看 cells_sha＋事件签名＋_VERSION 就会被沿用；
    加上它，算法一改缓存自动作废，不用记得手动加 _VERSION。"""
    global _ALGO
    if _ALGO is None:
        import hashlib
        h = hashlib.sha256()
        here = Path(__file__).parent
        for n in ("bindings.py", "anchor.py", "anchor_backfill.py", "uid_carry.py"):
            try:
                h.update((here / n).read_bytes())
            except OSError:
                h.update(n.encode())
        _ALGO = h.hexdigest()[:16]
    return _ALGO


_ALGO: str | None = None

#: 字块图（`char_patch`）是哪一步切的：它的产物 sha 就是缓存图上记的戳（`engine._stamp_cache`）。
PATCH_STEP = "cell_shrink"


def _ts(iso: str) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def _bindings_dir(book: str) -> Path:
    from ..core.workspace import feedback_root
    return feedback_root() / "bindings" / book


def page_state(book: str, page: int, store, cells_from: str | None = None) -> tuple[str | None, str | None]:
    """这一页绑定依赖的两份产物 sha：Step3 切分（`cells`）、字块那一步（`char_patch` 的戳）。

    `cells_from`：`report.slots.cells_step(book)` 的值，逐页调用时由调用方算一次传进来（2026-11-04）——
    它每次都 `load_book` 读一遍册 yaml＋基础配置，`book_bindings` 一次要对全书有人裁的每一页调它，
    seed_admit 每页又调两次，殿本 vol04 每页约 0.4 s 花在这里。不传就照旧现算。

    2026-10-19 加第二个（D 在云端重跑 vol01 踩到）：缓存键原来只认 Step3 的 sha，可指纹比对
    （`_fp_diff`）、图块比对（`_similar`）读的是字块图——Step3 没变、字块重切了，缓存照样采信，
    行里的 fp/iou 却是对着旧字块算的，10-16 的人裁 100 多格判成 review、全册丢成 □。"""
    from ..core.spec import page_key
    from ..report.slots import cells_step
    key = page_key(page)
    cells = store.sha(book, cells_from or cells_step(book), key)
    # row_segment `alt_cut`：换没换备选切法不改 Step3 产物的 sha，但现行格网（`_cells_versions`）跟着变——
    # 换列记进第一份键里，换了／换回都让缓存失效（2026-11-03 史记 03:144:2 换回主切法后人裁仍按备选格号挂错一格）
    from ..products.alt_view import alt_cols_of
    alt = alt_cols_of(book, page, store)
    if alt and cells:
        cells = f"{cells}@alt{','.join(map(str, sorted(alt)))}"
    return cells, store.sha(book, PATCH_STEP, key)


_NO_TS_WARNED: set[tuple[str, int]] = set()


def _cells_versions(book: str, page: int, store) -> list[tuple[str, float, float, object]]:
    """[(标签, 起, 止, PageCells)]，按「止」升序。现行版 起=manifest 时间、止=∞；上一版、备份版 起=-∞。"""
    from ..core.spec import page_key
    from ..products.kinds.cells import PageCells
    from ..report.slots import CELLS_KIND, cells_step
    step, key = cells_step(book), page_key(page)
    out = []
    cur = store.read(book, step, key, CELLS_KIND)
    ent = store.manifest(book, step).get(key)
    # manifest 里查不到这一页（底包只带产物、manifest 缺行或被截）：不知道现行切分何时生成。
    # 以前当 0（「一直就是这版」）——无框旧人裁就被当成裁于现行切分之后，原格号照用、
    # 补锚也取现行格（史記 03 册 #17918 落错 16 格，CV0 2026-11-27）。改为当作「刚切」：
    # 现行版不给旧裁决补锚，无框旧人裁回待审（宁可重看不可错用）。
    if ent is not None:
        cur_ts = float(ent.ts)
    else:
        cur_ts = float("inf")
        if cur is not None and (book, page) not in _NO_TS_WARNED:
            _NO_TS_WARNED.add((book, page))
            logging.getLogger(__name__).warning(
                "bindings(%s:%d)：%s manifest 没有这一页，现行切分起始时间未知，无框旧人裁按待审处理",
                book, page, step)
    prev = store.read_prev(book, step, key, CELLS_KIND)
    if prev is not None:
        born = _first_written(store.manifest(book, step).path, key, store.prev_sha(book, step, key))
        if born is not None and born < cur_ts:
            out.append(("prev", born, cur_ts, prev))
            # 笔画归属在同一次跑批里把这页又写了一遍（`ProductStore.keep_prev`）：上上代才是人裁时的切分，一并认
            kept = store.read_prev(book, step, key, CELLS_KIND, kept=True)
            kborn = _first_written(store.manifest(book, step).path, key, store.prev_sha(book, step, key, kept=True)) if kept is not None else None
            if kborn is not None and kborn < born:
                out.append(("prev", kborn, born, kept))
    for d in sorted(store.step_dir(book, step).parent.glob(f"{step}.bak-*")):
        f = d / f"{key}.json"
        if not f.exists():
            continue
        try:
            day = datetime.strptime(d.name.rsplit("-", 1)[-1], "%Y%m%d")
            raw = json.loads(f.read_text(encoding="utf-8"))
            out.append((f"bak:{d.name.rsplit('-', 1)[-1]}", float("-inf"),
                        day.timestamp() + 86400, PageCells.model_validate(raw[CELLS_KIND])))
        except Exception:
            continue
    out.sort(key=lambda t: t[2])
    if cur is not None:
        from ..products.alt_view import alt_cols_of
        if hasattr(cur, "with_alt"):
            cur = cur.with_alt(alt_cols_of(book, page, store))   # alt_cut 换列：现行格网读备选那份
        out.append(("current", cur_ts, float("inf"), cur))
    return out


def _first_written(manifest_path: Path, key: str, sha: str | None) -> float | None:
    """manifest 历史（追加写）里这一页头一次写出内容 `sha` 的时间；查不到 → None。

    `_prev/` 只留一代、自己不记时间，要从 manifest 反查它是什么时候生成的。
    manifest 被 `compact()` 过、或快照只带了最后一条，就查不到——那就不知道这份 `_prev`
    覆盖哪段时间，宁可不用。"""
    if not sha or not manifest_path.exists():
        return None
    best = None
    try:
        with open(manifest_path, encoding="utf-8") as f:
            for line in f:
                if f'"{key}"' not in line:
                    continue
                d = json.loads(line)
                if d.get("key") == key and d.get("sha256") == sha and d.get("ts") is not None:
                    t = float(d["ts"])
                    best = t if best is None else min(best, t)
    except (OSError, ValueError):
        return None
    return best


def _cell_index(cells) -> dict[str, tuple[list[float], str]]:
    book_pages = {}
    for cc in cells.columns:
        for c in cc.cells:
            if c.quad_page:
                book_pages[(cc.col, c.slot, c.sub or "")] = (quad_bbox(c.quad_page), c.kind)
    return book_pages


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    if inter <= 0:
        return 0.0
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def _inside(inner, outer) -> float:
    """inner 框有多大比例落在 outer 里。"""
    ix = max(0.0, min(inner[2], outer[2]) - max(inner[0], outer[0]))
    iy = max(0.0, min(inner[3], outer[3]) - max(inner[1], outer[1]))
    area = (inner[2] - inner[0]) * (inner[3] - inner[1])
    return ix * iy / area if area > 0 else 0.0


_HIST_MEMO: dict = {}


def _cut_history(manifest_path: Path | None, key: str) -> list[tuple[float, str]]:
    """manifest 历史里这一页的 [(ts, sha)]，按时间升序；读不到 → []。"""
    if manifest_path is None:
        return []
    try:
        st = manifest_path.stat()
    except OSError:
        return []
    mk = (str(manifest_path), key)
    hit = _HIST_MEMO.get(mk)
    if hit and hit[0] == (st.st_mtime_ns, st.st_size):
        return hit[1]
    out = []
    try:
        with open(manifest_path, encoding="utf-8") as f:
            for line in f:
                if f'"{key}"' not in line:
                    continue
                d = json.loads(line)
                if d.get("key") == key and d.get("ts") is not None and d.get("sha256"):
                    out.append((float(d["ts"]), str(d["sha256"])))
    except (OSError, ValueError):
        out = []
    out.sort()
    _HIST_MEMO[mk] = ((st.st_mtime_ns, st.st_size), out)
    return out


def _cut_ends_after(hist: list[tuple[float, str]], t: float) -> float:
    """裁决时刻 `t` 那一版切分（manifest 里 t 之前最后一次写出的 sha）被换掉的时刻；
    t 之前没有记录（不知道当时是哪版）→ 头一条记录的时刻；一直没换 → ∞；没有历史 → -∞（一律不认）。"""
    if not hist:
        return float("-inf")
    cur = None
    for ts, sha in hist:
        if ts <= t:
            cur = sha
            continue
        if cur is None or sha != cur:
            return ts
    return float("inf")


def _ts_iso(s) -> float | None:
    try:
        return _ts(str(s))
    except Exception:
        return None


def _legacy_anchor(ev, book, page, col, slot, sub, versions, glyph_db, hist=None) -> dict | None:
    t = _ts(ev.ts)
    pick = None
    for label, start, end, cells in versions:
        if end > t and start <= t:
            pick = (label, cells)
            break
    a: dict = {"source": "backfill"}
    if pick is not None:
        hit = _cell_index(pick[1]).get((col, slot, sub))
        if hit:
            a["bbox"] = hit[0]
            a["source"] = f"backfill:{pick[0]}"
    if glyph_db is not None:
        row = glyph_db.execute(
            "SELECT patch_png, updated_at FROM instances WHERE instance_id IN (?, ?) AND label_status='human'",
            (f"v2:{ev.target.key}", ev.target.key)).fetchone()
        # 库图只有是「裁决当时那版切分」切出来的才是独立旁证：库里这份图若是之后换了切分才写进去的
        # （回库、补放人裁、重切刷新图块），它就是按原格号从后来的切分切的，拿来跟现格比等于自己比自己，
        # 必然像——史記 03 册 11-26 回库的 ~u 实例让 10-29 的无框旧人裁照原格号全判 valid
        # （#17918 16 格、#17967 360 格，CV0 2026-11-27）。图写入时刻须早于当时那版切分被换掉的时刻。
        if row and row[0] is not None:
            up = _ts_iso(row[1]) if len(row) > 1 else None
            if up is not None and up < _cut_ends_after(hist or [], t):
                a["content_png"] = row[0]        # 只在内存里用，不落盘
    return a if ("bbox" in a or "content_png" in a) else None


def _similar(anchor: dict, book: str, cur_patch: Path | None) -> float | None:
    """锚里的图块 vs 现格字块：elastic cov。任一侧没图 → None。"""
    if cur_patch is None:
        return None
    import cv2
    import numpy as np
    from ..clustering.normalize import normalize_patch
    from ..clustering.verify import verify_pair_elastic
    from ..utils.image_io import imread
    if anchor.get("content_png"):
        old = cv2.imdecode(np.frombuffer(anchor["content_png"], np.uint8), cv2.IMREAD_GRAYSCALE)
    elif anchor.get("content_sha") and patch_path(book, anchor["content_sha"]).exists():
        old = imread(str(patch_path(book, anchor["content_sha"])), cv2.IMREAD_GRAYSCALE)
    else:
        return None
    cur = imread(str(cur_patch), cv2.IMREAD_GRAYSCALE)
    if old is None or cur is None:
        return None
    return float(verify_pair_elastic(normalize_patch(cur), normalize_patch(old)).f1)


def _fp_diff(evidence: dict | None, cur_patch: Path | None) -> float | None:
    """锚里凭证的指纹 vs 现格字块图 → 平均绝对差；任一侧没有 → None（调用方退回老规则）。"""
    if not evidence or not evidence.get("fp") or cur_patch is None:
        return None
    if evidence.get("fp_of", "char_patch") != "char_patch":
        return None
    try:
        import cv2
        from ..gold.drift import FP_SIZE, fp_diff
        from ..utils.image_io import imread
        img = imread(str(cur_patch), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return None
        return fp_diff(evidence["fp"], img, tuple(evidence.get("fp_size") or FP_SIZE))
    except Exception:
        return None


def _sorted_events(log) -> list:
    """全部事件（过页表 rev 闸）按 (ts, 批, seq) 排好。"""
    from .events import iter_events_readonly
    return sorted(iter_events_readonly(log), key=lambda e: (e.ts, e.batch, e.seq))


# 删钉与作废记档的读口在 `core/voids.py`（识字侧 `clustering` 层也要用，低层不能 import feedback）
def _log_root(log):
    r = getattr(log, "root", None)
    if r is None:
        from ..core.workspace import feedback_root
        return feedback_root()
    return r


def _verdict_events(book: str, log, evs: list | None = None) -> dict[int, list]:
    """本书逐格裁决事件（confirm 类），按页分组、按时间排序。`evs`：已排好的 `_sorted_events(log)`。"""
    out: dict[int, list] = {}
    gone = removed_pin_events(_log_root(log))
    evs = evs if evs is not None else _sorted_events(log)
    gone = gone | u_shadowed_ids(evs)
    for e in evs:
        if e.kind != "confirm" or e.target.unit != "cell" or not counts_as_pin(e) or e.id in gone:
            continue                  # 看图结论不进绑定表（overview#428）：绑定表只给人裁找回格；删了的钉也不进
        pk = parse_cell_key(e.target.key)
        if pk is None or pk[0] != book:
            continue
        out.setdefault(pk[1], []).append(e)
    return out


def _return_trigger_events(book: str, log, evs: list | None = None) -> dict[int, list]:
    """本书 `cutline`／`n_body_slots`／`return_resolve` 事件，按页分组、按时间排序——
    `_verdict_events` 只收 `confirm`+`unit=cell`，收不到这几种列级/结案事件（见
    `feedback/returns.py`、`compute_page` 的 `return_events` 参数）。`evs` 同 `_verdict_events`。"""
    out: dict[int, list] = {}
    for e in (evs if evs is not None else _sorted_events(log)):
        if e.kind not in ("cutline", "n_body_slots", "return_resolve"):
            continue
        if e.target.book != book or e.target.page is None:
            continue
        out.setdefault(e.target.page, []).append(e)
    return out


_EVENTS_MEMO: dict = {}


def _book_events(book: str, log) -> tuple[dict[int, list], dict[int, list]]:
    """`(_verdict_events, _return_trigger_events)`，同一批事件文件、同一份删钉记档时直接用上一份（CV0 2027-01-01）。

    `book_bindings` 每页要调约 1.6 次（`rebind_library_shapes`、`lookup.human_chars`…），以前每次都把全部事件
    重排一遍、逐条判 `counts_as_pin`，汉书 1.5 万条事件每次约 0.1–0.2 s，执行机上 char_decide 里
    `rebind_library_shapes` 12-30 起计 8.8 计算小时。两组结果只由事件内容（逐条纯函数）、删钉记档与 `~u` 抄件决定：
    `EventLog.cached_parts()` 在文件与各册 rev 都没变时给回同一批列表对象，拿它们的身份和删钉集合当键，
    键一样结果必然一样。测试替身没有 `cached_parts` 的照旧现算。返回的是共享对象，只读。"""
    parts_fn = getattr(log, "cached_parts", None)
    if parts_fn is None:
        evs_all = _sorted_events(log)
        return _verdict_events(book, log, evs_all), _return_trigger_events(book, log, evs_all)
    parts = parts_fn()
    gone = removed_pin_events(_log_root(log))
    key = (book, str(getattr(log, "events_dir", "")))
    sig = (tuple(id(p) for p in parts), gone)
    hit = _EVENTS_MEMO.get(key)
    if hit is not None and hit[0] == sig:
        return hit[2], hit[3]
    evs_all = sorted((e for p in parts for e in p), key=lambda e: (e.ts, e.batch, e.seq))   # 同 `_sorted_events`
    by_page = _verdict_events(book, log, evs_all)
    by_ret = _return_trigger_events(book, log, evs_all)
    _EVENTS_MEMO[key] = (sig, parts, by_page, by_ret)   # 存 parts 本身：列表活着，它们的 id 就不会被别的对象复用
    return by_page, by_ret


def _patch_renderer(book: str, store, cache):
    """缓存里没有的字块图现切一张（经 `RunContext.materialize`，与跑批同一条路、同一个戳）。

    2026-10-25 补（殿本 vol06–10 只重落 seed_admit 的沙箱）：基线包只带 products、不带 `cache/`，
    老人裁（没有框、只有字形库里当时的图）要拿「当时的图 vs 现格字块图」比像不像才认格；
    现格字块图不在就比不了，68/146 条（vol10）被判 `unanchored` 静默丢掉。现切要原图
    （`guji source pull`）；切不出来返回 None，行里记 `why=no_patch`，`human_chars` 据此报错。
    `GUJI_BINDINGS_NO_RENDER=1` 关掉（只读缓存，与改前一致）。"""
    import os
    if os.environ.get("GUJI_BINDINGS_NO_RENDER", "").strip().lower() in ("1", "true", "yes", "on"):
        return None
    state: dict = {}

    def render(key: str):
        if "ctx" not in state:
            try:
                from .. import steps as _s  # noqa: F401  注册各步（producer 要用）
                from ..core.book import load_book
                from ..core.pipeline import default_pipeline_id, load_pipeline
                from ..core.step import RunContext
                b = load_book(book)
                state["ctx"] = RunContext(b, store, cache, log=lambda _: None,
                                          pipeline=load_pipeline(default_pipeline_id(b)))
            except Exception as e:           # 册配置/管线读不出：不现切，退回只读缓存
                state["ctx"] = None
                state["err"] = repr(e)
        ctx = state["ctx"]
        if ctx is None:
            return None
        try:
            return ctx.materialize(PATCH_STEP_KIND, key)
        except Exception:
            return None
    return render


#: 公开名（manager 经 manager_api 取；GM2 12-23：缓存没有的字块现切，供 glyphdb_admit 退路）
patch_renderer = _patch_renderer


def _migrated_prev_anchor(ev, backfill: dict) -> dict | None:
    """`backfill:migrated` 补锚的「上一版锚」：事件 `target.anchor.migrated_from.id` 那条事件在补锚档里的框。

    2026-11-17（ZM 第一册线报，殿本 vol01/02）：cellvotes rebase 迁移过来的事件（`E~q~r~r`）本身无框，
    补锚时取的是 r9c 包里**同编号格**的框；r9c 的格号与事件迁移时的格号差一格，取到的是邻格。旧格网对不上
    判 unanchored 没暴露，新包格网回到 r9c 那样，IoU 1.0 判 valid，人裁静默落进邻格。上一版事件
    （`E~q~r`）的框是格级对照表映出来的、同一张页图，可以拿来核：两个框落到的现格不同 → 不认。
    只看一跳；上一版没有带框的补锚行（或它自己也是 `backfill:migrated`）→ None（核不了，照旧）。"""
    mf = (getattr(ev.target, "anchor", None) or {}).get("migrated_from") or {}
    pid = mf.get("id") if isinstance(mf, dict) else None
    if not pid:
        return None
    a = backfill.get(pid)
    if not a or not a.get("bbox") or a.get("source") == MIGRATED_SOURCE:
        return None
    return a


def _best_cell(bbox, cur_idx: dict):
    """框与现格 IoU 最高的那格及 IoU；低于 `IOU_GONE` → (None, iou)。"""
    best, best_iou = None, 0.0
    for c, (bb, _kind) in cur_idx.items():
        v = _iou(bbox, bb)
        if v > best_iou:
            best, best_iou = c, v
    return (best if best_iou >= IOU_GONE else None), best_iou


def _u_inverse(umap: dict | None) -> dict[int, tuple]:
    """{完整格号: u} → {u: (列, 格, 子格)}。格号不合规的跳过。"""
    out: dict[int, tuple] = {}
    for cell, u in (umap or {}).items():
        k = parse_cell_key(cell)
        if k is not None and isinstance(u, int):
            out[int(u)] = k[2:]
    return out


def _u_cell(ev, u_inv: dict, cur_idx: dict):
    """事件带 `anchor.u` 且账里有这个 u、现行切分里也有这格 → (列, 格, 子格)，否则 None。"""
    u = (ev.target.anchor or {}).get("u")
    if isinstance(u, bool) or not isinstance(u, int):
        return None
    c = u_inv.get(u)
    return c if c is not None and c in cur_idx else None


#: 账里旧框有这么大比例落在某个现格里，才算那格是它（账里框可能是字框，比现格小，故用包含率不用 IoU）
U_BOX_INSIDE = 0.6
def _old_u_by_cell(old_boxes: list, cur_idx: dict) -> dict[tuple, set]:
    """账里旧一版切分的 `[(u, 框)]` → 现格 `{(列, 格, 子格): {落进来的 u}}`。旧框大多对不上现行格网
    （换过页图，坐标不同）→ 整页不反查。"""
    from .rulings import FRAME_IOU, FRAME_SHARE
    out: dict[tuple, set] = {}
    hit = sum(1 for _u, box in old_boxes if any(_iou(box, bb) >= FRAME_IOU for bb, _k in cur_idx.values()))
    if not old_boxes or hit < FRAME_SHARE * len(old_boxes):
        return out                      # 坐标对不上（换过页图），一格都不反查
    for u, box in old_boxes:
        best, share = None, 0.0
        for c, (bb, _kind) in cur_idx.items():
            v = _inside(box, bb)
            if v > share:
                best, share = c, v
        if best is not None and share >= U_BOX_INSIDE:
            out.setdefault(best, set()).add(u)
    return out


def _u_check(rows: list, events: list, umap: dict, cur_idx: dict, old_boxes: list, page_in_ledger: bool,
             carried: bool = False) -> None:
    """按框（或格号）绑上的裁定，票上的 u 与那一格的 u 不同 → 不采信、转待审（CV0 12-28，脉经 1:11 u969）。

    格的 u 先取现行账 `umap`；这格账里没有，再用旧一版切分的框反查（`old_boxes`，须同一张图）。两条都查不出时：
    现行切分不在账里而这页以前进过账（`page_in_ledger`，且 `umap` 空或是按位置认来的 `carried`）→ 也转待审（`why="u_unverifiable"`，补账后自己恢复）；
    其余照旧绑，行上记 `u_check="unverified"`，由 `seed_admit` 写进产物。只核人裁（AI 钉照旧只报 `rebound_u_mismatch`），
    只在 `u_prefer`（按 u 认）的读口跑。"""
    from .events import is_user_ruling
    now: dict[tuple, set] = {}
    for key, u in umap.items():
        k = parse_cell_key(key)
        if k is not None:
            now.setdefault(k[2:], set()).add(int(u))
    old = None
    ev_by_id = {e.id: e for e in events}
    for r in rows:
        e_ = ev_by_id.get(r["event"])
        if e_ is None or r.get("anchor") == "u" or not r.get("bound") or r.get("status") not in USE_STATUSES:
            continue
        anchor = e_.target.anchor or {}
        u = anchor.get("u")
        if isinstance(u, bool) or not isinstance(u, int):
            continue
        if not is_user_ruling(e_):
            continue
        cell = parse_cell_key(r["bound"])[2:]
        have = now.get(cell)
        if not have:
            if old is None:
                old = _old_u_by_cell(old_boxes, cur_idx)
            have = old.get(cell)
        if have and u not in have:
            r.update(status="review", why="u_conflict", warn="rebound_u_mismatch", ticket_u=u, cell_u=sorted(have))
        elif not have and (carried or not umap) and page_in_ledger:
            r.update(status="review", why="u_unverifiable", ticket_u=u)
        elif not have or len(have) > 1:
            r["u_check"] = "unverified"


def _ledger_old(book: str, page: int, store) -> tuple[bool, list]:
    """(这页以前进过账没有, 这页账里最后一版带框记录)。读不出按没账算。框换成产物的页坐标（账里是左上原点，
    产物是右上原点；2027-01-01 之前直接比，左右是反的）；取不到页宽就不给框。"""
    try:
        from ..core.workspace import feedback_root
        from .rulings import UidLedger
        from .uid_carry import page_width, to_page_frame
        led = UidLedger(feedback_root())
        old = led.last_boxes(book, page)
        w = page_width(book, page, store) if old else None
        return led.has_page(book, page), to_page_frame(old, w) if w else []
    except Exception:
        return False, []


class CarriedUmap(dict):
    """按位置从旧账认来的 `{格号: u}`（`uid_carry`）：现行切分还没入账，只含认得准的格。"""


def page_umap(book: str, page: int, events: list, cells_sha: str | None, store=None) -> dict[str, int]:
    """本页现行切分的 {格号: u}（字格身份账 `<feedback>/uid/<册>.jsonl`，按 (页, cells_sha) 查）。
    账里没有这次切分、又给了 `store` → 按位置从这页最后一版账认（`CarriedUmap`，格子只挪了一点的 u 不变）。
    本页没有带 `anchor.u` 的事件、没账、认不出 → {}（行为与不认 u 时完全一样）。"""
    if not cells_sha or not any(isinstance((e.target.anchor or {}).get("u"), int) for e in events):
        return {}
    try:
        from ..core.workspace import feedback_root
        from .rulings import UidLedger
        from .uid_carry import carried_umap
        led = UidLedger(feedback_root())
        got = led.lookup(book, page, cells_sha)
        return dict(got) if got or store is None else CarriedUmap(carried_umap(book, page, store, led))
    except Exception:
        return {}


#: 字块图的产物种类 id（`cell_shrink` 产出、`char_patch` 缓存）。
PATCH_STEP_KIND = "char_patch"


def compute_page(book: str, page: int, events: list, store=None, cache=None, glyph_db=None,
                 return_events: list | None = None, backfill: dict | None = None,
                 patch_stamp: str | None = None, render=None, umap: dict | None = None,
                 u_prefer: bool = False) -> list[dict]:
    """一页裁决的绑定（不读不写缓存）。

    `umap`：本页现行切分的字格身份账 `{格号: u}`（`page_umap`，缺省 None＝不按 u 认，行为与以前逐字节相同；`by_u` 开才算）。只带 `anchor.u`、没有框也没有补锚档的人裁（冷启动字卡、
    `~u` 抄件）几何上无从绑，改按 u 认现在的格（`anchor="u"`）；账里没有这个 u（格被并掉／删掉）照旧走下面的老路径。

    `u_prefer`（缺省关，需 `umap`；脉经 1:11:12:4 例，2026-11-30）：带 `anchor.u` 且账里查得到现格的人裁**无论有没有框**一律按 u 绑（`anchor="u"`），
    框只作旁证：记 `box_bound`／`box_iou`，框落的格与 u 格不同另记 `warn="rebound_u_mismatch"`。账里查不到 u（格被并掉／删掉）回退按框。
    不开时，按框绑定的行若 u 所指格号不同，只加 `warn="rebound_u_mismatch"`、`u_bound`（先只报不改）；没 `umap`（by_u 关）完全不变。

    `return_events`：这一页的 `cutline`／`n_body_slots`／`return_resolve` 事件（列级/结案，
    `_verdict_events` 收不到——它只收 `confirm`+`unit=cell`）。给了就顺带把打回字段
    （`return_to`／`return_reason`／`return_status`，见 `feedback/returns.py`）折进已有的行——
    **只折进已经因为 confirm 事件存在的行**，不为「只有列级触发、没有单独定字事件」的格
    另造新行：那类格会让 `book_bindings()` 的按事件 id 建表、`rebind_library_shapes()`
    的按 key 取最新两处逻辑多一种它们没设计过的行形状，宁可这轮先不接，留到下一轮
    专门给它们设计不冲突的落点（见 overview 总览/17 对照页 §三）。
    """
    from ..products.cache import ImageCache
    from ..products.store import ProductStore
    from .anchor_backfill import bind_ink, ink_hits, load_backfill, load_backfill_ctx
    store = store or ProductStore()
    cache = cache or ImageCache()
    if backfill is None:
        backfill = load_backfill(book)
    versions = _cells_versions(book, page, store)
    # 字块图要验戳（`patch_stamp` = 现在这版字块产物的 sha，`page_bindings` 传进来）：缓存里记的
    # 不是这一版 → 当作没有图（退回几何规则），不拿旧字块比指纹。不传 = 不验（与 v7 之前一致）。
    from ..products.alt_view import alt_cols_of, alt_patch_key
    alt_cols = alt_cols_of(book, page, store)

    def _patch(c, s_, sb):
        k = alt_patch_key(patch_key(page, c, s_, sb), alt_cols)   # alt_cut 换列：现行字块是备选那份
        p = cache.get(book, "char_patch", k, stamp=patch_stamp)
        if p is None and render is not None:
            p = render(k)                     # 缓存没有就现切（见 `_patch_renderer`）
        return p

    # 只在比得了的时候才取现格字块图（2026-12-28）：`_fp_diff` 要锚里有字块指纹、`_similar` 要锚里有当时的图，
    # 另一侧没有时两者都回 None、不看现格图。以前不管有没有都先 `_patch`，冷机（执行机不带 cache/）上缓存没有就现切，
    # 一张要整页列图重画（脉经 05 首页 142 张 1,541 秒），结果却用不上。判定不变，只少切图。
    def _fp_wants(evid_):
        return bool(evid_ and evid_.get("fp") and evid_.get("fp_of", "char_patch") == "char_patch")

    def _old_img(anchor_):
        return bool(anchor_ and (anchor_.get("content_png")
                                 or (anchor_.get("content_sha") and patch_path(book, anchor_["content_sha"]).exists())))
    _hist_box: list = []

    def _hist():
        if not _hist_box:
            try:
                from ..core.spec import page_key
                from ..report.slots import cells_step
                st_ = cells_step(book)
                _hist_box.append(_cut_history(store.manifest(book, st_).path, page_key(page)))
            except Exception:
                _hist_box.append([])
        return _hist_box[0]
    current = versions[-1] if versions and versions[-1][0] == "current" else None
    cur_idx = _cell_index(current[3]) if current else {}
    cur_start = current[1] if current else 0.0
    strict = strict_enabled()
    pos_gate = pos_gate_enabled()
    ctx_of = load_backfill_ctx(book) if strict else {}
    u_inv = _u_inverse(umap)
    from .events import event_level, is_user_ruling
    rows = []
    shifted: dict = {}           # 用了换图补锚的事件 id → 事件（末尾与按 u 找到的格互核）
    rev_of = getattr(store, "source_rev", None)
    cur_rev = rev_of(book) if rev_of else None      # 现行产物所依页表的 rev（旧包没带来历 → None）
    for ev in events:
        _, _, col, slot, sub = parse_cell_key(ev.target.key)
        anchor = ev.target.anchor if (ev.target.anchor and ev.target.anchor.get("bbox")) else None
        evid = (ev.target.anchor or {}).get("evidence")
        sp = backfill.get(ev.id)
        if sp and sp.get("source") == SHIFT_SOURCE:
            # 页表 rev 对不上（补锚写的是另一版图）→ 当没有这行；对得上 → 覆盖旧图上的框和图指纹
            if sp.get("bbox") and cur_rev is not None and sp.get("source_rev") == cur_rev:
                anchor, evid = sp, None
                shifted[ev.id] = ev
        elif anchor is None:
            anchor = sp
        # 只有人裁（`events.is_user_ruling`：actor=user、level 为 human 或缺失、非 anon）才按 u 绑格（CV4 2026-12-02，
        # 脉经 2:26:12:18：MJ-ai-1201-look 只带 u 的 level=ai「鼠」被 u 绑上、走了 human 通道）。AI 钉等其余事件
        # 照 human_by_u 关时的老路径（框／补锚／格号）；只带 u 的 AI 钉见下（12-16 起按 u 找格）。
        uc_all = _u_cell(ev, u_inv, cur_idx) if (u_inv and is_user_ruling(ev)) else None
        # AI 钉（`events.event_level`＝ai）只带 u、没有框也没有补锚档（CV0 2026-12-16，WYG v0.11.15 整册重切掉绑 33 格）：u 只说「在哪一格」，
        # 与谁裁的无关；按 u 找现格（`anchor="u"`、`u_who="pin"`），不再走时间戳老路径（裁于现行切分之前 → 不采信）。
        # 谁说了算照旧由 `lookup.human_chars` 按级别管（AI 不压人裁、同格更晚的人跳过盖过 AI 钉，脉经 2:26:12:18 仍不放「鼠」）；
        # 带框的 AI 钉仍按框绑、不受 `u_prefer` 影响；不在白名单的 anon 等其余非人裁照旧不按 u 绑（12-02 口径不变）。
        # 网站票（`decision_rows.row_to_event_dict` 无信封行，`target.step="web"`：只带 u、没有框）同理（CV0 2026-12-23，脉经 2:10:7:15b 等
        # 编辑已确认的匿名读者票判 unanchored、一直没生效）：能当钉的（`counts_as_pin`，级别照读口给的，不改）一律按 u 找格，记 `u_who="web"`；
        # 未确认读者票（level=reader）不是钉，照旧不进来。账里没有这个 u 照旧走老路径、报没绑上，不强配。
        _lv = event_level(ev)
        _web = getattr(ev.target, "step", None) == "web" and _lv is not None
        uc_pin = (_u_cell(ev, u_inv, cur_idx)
                  if (u_inv and uc_all is None and (_lv == "ai" or _web)) else None)
        if u_prefer and uc_all is not None and anchor is not None and anchor.get("bbox"):
            bkey = f"{book}:{page}:{uc_all[0]}:{uc_all[1]}{uc_all[2]}"
            row = {"event": ev.id, "key": ev.target.key, "ts": ev.ts, "bound": bkey,
                   "shape": (ev.payload or {}).get("shape") or None,
                   "status": "valid" if uc_all == (col, slot, sub) else "rebound", "iou": 0.0, "sim": None,
                   "anchor": "u"}
            bc, biou = _best_cell(anchor["bbox"], cur_idx)
            row["box_iou"] = round(biou, 3)
            p_st, _p_key, p_iou = pos_check(anchor["bbox"], cur_idx)
            if bc is not None:
                row["box_bound"] = f"{book}:{page}:{bc[0]}:{bc[1]}{bc[2]}"
                if bc != uc_all:
                    row["warn"] = "rebound_u_mismatch"
                    p_st = "mismatch"
                elif p_st == "mismatch":
                    p_st = "drift"            # 编号和框指同一格，只是挪得多（不到一半重合）：不算对不上
            row["pos_status"] = p_st
            row["pos_iou"] = p_iou
            rows.append(row)
            continue
        if anchor is None and (uc_all is not None or uc_pin is not None):
            uc = uc_all if uc_all is not None else uc_pin
            if uc is not None:
                bkey = f"{book}:{page}:{uc[0]}:{uc[1]}{uc[2]}"
                rows.append({"event": ev.id, "key": ev.target.key, "ts": ev.ts, "bound": bkey,
                             "shape": (ev.payload or {}).get("shape") or None,
                             "status": "valid" if uc == (col, slot, sub) else "rebound", "iou": 0.0, "sim": None,
                             "anchor": "u", "pos_status": "none", "pos_iou": 0.0,
                             **({"u_who": "web" if _web else "pin"} if uc_all is None else {})})
                continue
        if anchor is None:
            anchor = _legacy_anchor(ev, book, page, col, slot, sub, versions, glyph_db, hist=_hist())
        row = {"event": ev.id, "key": ev.target.key, "ts": ev.ts, "bound": None,
               "shape": (ev.payload or {}).get("shape") or None,
               "status": "void", "iou": 0.0, "sim": None,
               "anchor": None if anchor is None else anchor.get("source", "live")}
        if strict and ev.id in ctx_of:
            row["ctx"] = ctx_of[ev.id]
        if anchor is not None and anchor.get("ink_bbox"):
            # 补锚档的墨框：当时那块墨落在现在哪一格（anchor_backfill.bind_ink）
            cell, ins, _ = bind_ink(anchor["ink_bbox"], cur_idx)
            row["iou"] = round(ins, 3)
            p_st, _p_key, p_iou = pos_check(anchor["ink_bbox"], cur_idx)
            row["pos_status"] = p_st
            row["pos_iou"] = p_iou
            if cell is not None:
                row["bound"] = f"{book}:{page}:{cell[0]}:{cell[1]}{cell[2]}"
                row["status"] = "valid" if row["bound"] == ev.target.key else "rebound"
            elif ink_hits(anchor["ink_bbox"], cur_idx) and ins >= IOU_GONE:
                row["status"] = "review"          # 墨跨两格（切开/合并）
            if strict and row["status"] == "rebound":
                if row.get("ctx") == "differ":        # R3-1：整理本在目标格是另一个字 → 不认这次顺移
                    row["status"] = "review"
                    row["why"] = "rebound_ctx_differ"
            rows.append(row)                      # 其余 void：那块墨处已经没有格
            continue
        if anchor is None or not anchor.get("bbox"):
            # 补不出几何：裁于现行切分之后 → 同编号照用；之前 → 回待审（宁可重看不可错用）
            same = (col, slot, sub) in cur_idx
            # 无框的 AI 钉不拿图兜底（CV0 2026-12-23，全上古文 001–003 认错格）：它没 u（或账里查不到这个 u）也没框，
            # 只剩旧格号，同号现格多半是邻字，「图像还像」会误判通过。比不了就回待审；裁于现行切分之后的照旧按号用。
            # `~u` 抄件也只按 u 认（它的格号照抄原件；账里查不到、本页没账同样回待审；没开按 u 认 `umap=None` 时照旧）。
            # 本来就带 u 写的 AI 钉格号与 u 同源，照旧。人裁（含会员票）不走这条。
            no_img = _lv == "ai" and ((ev.target.anchor or {}).get("u") is None
                                      or (ev.id.endswith("~u") and umap is not None))
            d0 = _fp_diff(evid, _patch(col, slot, sub)) if same and not no_img and _fp_wants(evid) else None
            if d0 is not None:
                row["fp_diff"] = round(d0, 1)
                row["bound"] = ev.target.key
                row["status"] = "valid" if d0 <= FP_TOL else "review"
                row["pos_status"] = "same" if d0 <= FP_TOL else "mismatch"
                row["pos_iou"] = 0.0
                rows.append(row)
                continue
            sim = (_similar(anchor, book, _patch(col, slot, sub))
                   if anchor is not None and same and not no_img and _old_img(anchor) else None)
            row["sim"] = None if sim is None else round(sim, 4)
            if sim is not None:
                # 没有框、但有当时的图：同编号现格的图还像 → 仍有效；不像 → 回待审
                row["status"] = "valid" if sim >= SIM_OK else "review"
                row["bound"] = ev.target.key
                row["pos_status"] = "same" if sim >= SIM_OK else "mismatch"
                row["pos_iou"] = 0.0
            else:
                row["status"] = "unanchored"
                row["bound"] = ev.target.key if (same and _ts(ev.ts) >= cur_start) else None
                row["pos_status"] = "none"
                row["pos_iou"] = 0.0
                if row["bound"] is None and same and no_img:
                    row["why"] = "ai_no_image"   # 不记 no_patch：不是缺产物，别触发 human_chars 的缺图上限
                elif (row["bound"] is None and same and anchor is not None
                        and (anchor.get("content_png") or anchor.get("content_sha"))):
                    row["why"] = "no_patch"   # 有当时的图、现格字块图拿不到：比不了，不是「对不上」
            rows.append(row)
            continue
        best, best_iou, inside = None, 0.0, 0
        ab = anchor["bbox"]
        p_st, _p_key, p_iou = pos_check(ab, cur_idx)
        row["pos_status"] = p_st
        row["pos_iou"] = p_iou
        for (c, s, sb), (bb, kind) in cur_idx.items():
            v = _iou(ab, bb)
            if v > best_iou:
                best, best_iou = (c, s, sb), v
            if _inside(bb, ab) >= 0.5:            # 这个现格大半落在锚框里
                inside += 1
        row["iou"] = round(best_iou, 3)
        if best is None or best_iou < IOU_GONE:
            rows.append(row)                     # void
            continue
        bkey = f"{book}:{page}:{best[0]}:{best[1]}{best[2]}"
        row["bound"] = bkey
        same = "valid" if bkey == ev.target.key else "rebound"
        if anchor.get("source") == MIGRATED_SOURCE and anchor is not ev.target.anchor:
            # 迁移补锚闸（2026-11-17）：上一版锚落到的现格与补锚框落到的不同 → 补锚取错了格，不认
            prev = _migrated_prev_anchor(ev, backfill)
            if prev is not None:
                pcell, piou = _best_cell(prev["bbox"], cur_idx)
                if pcell != best:
                    row["status"] = "review"
                    row["why"] = "migrated_prev_differs"
                    row["prev_bound"] = (None if pcell is None
                                         else f"{book}:{page}:{pcell[0]}:{pcell[1]}{pcell[2]}")
                    row["prev_iou"] = round(piou, 3)
                    rows.append(row)
                    continue
        d1 = _fp_diff(evid, _patch(*best)) if _fp_wants(evid) else None
        if d1 is not None:
            # 有当时的图指纹：相同/近似才认，其余回待审（几何只负责找候选格）。AI 钉的编号与框指同一格的，切线挪了几个像素
            # 指纹就变，不因此重审（人裁上面已按编号绑；用户 2027-01-01）
            row["fp_diff"] = round(d1, 1)
            row["status"] = same if inside <= 1 and (d1 <= FP_TOL or (_lv == "ai" and p_st in ("same", "drift")
                                                                     and _u_cell(ev, u_inv, cur_idx) == best)) else "review"
            rows.append(row)
            continue
        if best_iou >= IOU_SAME:
            row["status"] = same
            rows.append(row)
            continue
        sim = _similar(anchor, book, _patch(*best)) if _old_img(anchor) else None
        row["sim"] = None if sim is None else round(sim, 4)
        contained = _inside(cur_idx[best][0], ab) >= 0.9 and inside == 1   # 格缩了（夹注只剩半边等）
        if (best_iou >= IOU_OK or contained) and inside <= 1 and (sim is None or sim >= SIM_OK):
            row["status"] = same
        else:
            row["status"] = "review"
        rows.append(row)

    if u_inv:
        # 按框绑到的格与 u 所指格不同 → 只报不改（`u_prefer` 开时已在上面按 u 绑，不进这里）
        ev_by_id = {e.id: e for e in events}
        for r in rows:
            if r.get("anchor") == "u" or not r.get("bound"):
                continue
            e_ = ev_by_id.get(r["event"])
            # 带框的 AI 钉也核（换页图后框指到邻位会静默绑错，2026-12-23 协调者定），同样只报不改
            boxed_pin = e_ is not None and event_level(e_) == "ai" and bool((e_.target.anchor or {}).get("bbox"))
            uc = _u_cell(e_, u_inv, cur_idx) if (e_ is not None and (is_user_ruling(e_) or boxed_pin)) else None
            if uc is None:
                continue
            ukey = f"{book}:{page}:{uc[0]}:{uc[1]}{uc[2]}"
            if ukey != r["bound"]:
                r["warn"] = "rebound_u_mismatch"
                r["u_bound"] = ukey

    if u_inv and shifted:
        # 换图补锚：按新框落到的格与按 u 找到的格对不上 → 不采信、退待审并报出来（不分级别）
        for r in rows:
            e_ = shifted.get(r["event"])
            uc = _u_cell(e_, u_inv, cur_idx) if e_ is not None else None
            if uc is None:
                continue
            ukey = f"{book}:{page}:{uc[0]}:{uc[1]}{uc[2]}"
            boxed = r.get("box_bound") if r.get("anchor") == "u" else r.get("bound")
            if boxed and boxed != ukey:
                r["status"], r["why"], r["warn"], r["u_bound"] = "review", "shift_u_mismatch", "rebound_u_mismatch", ukey

    if u_prefer and umap is not None and any(isinstance((e.target.anchor or {}).get("u"), int) for e in events):
        in_ledger, old_boxes = _ledger_old(book, page, store)
        _u_check(rows, events, umap, cur_idx, old_boxes, in_ledger, carried=isinstance(umap, CarriedUmap))

    if strict:
        _col_shift_gate(rows)

    if pos_gate:
        from ..core.ruling_class import ruling_class_of_event
        ev_by_id = {e.id: e for e in events}
        for r in rows:
            ps = r.get("pos_status")
            if ps not in ("mismatch", "drift", "split_merge"):
                continue
            if r.get("status") not in USE_STATUSES:
                continue
            e_ = ev_by_id.get(r["event"])
            lv_ = event_level(e_) if e_ is not None else None
            rc_ = ruling_class_of_event(e_) if e_ is not None else None
            if (lv_ == "ai" or rc_ == "ai") and ps == "drift" and r.get("bound") and r.get("anchor") != "u":
                uc = _u_cell(e_, u_inv, cur_idx)
                if uc is not None and r["bound"] == f"{book}:{page}:{uc[0]}:{uc[1]}{uc[2]}":
                    r.setdefault("warn", "pos_drift")      # 编号与框指同一格，格子只挪了一点：不重审（用户 2027-01-01）
                    continue
            if lv_ == "ai" or rc_ == "ai":
                r["status"] = "review"
                r["why"] = f"pos_{ps}"
            elif lv_ == "human" or (e_ is not None and is_user_ruling(e_)):
                if ps == "mismatch":
                    r["status"] = "review"
                    r["why"] = "pos_mismatch"
                else:
                    r.setdefault("warn", f"pos_{ps}")

    # ── 打回：折进已有行（2026-09-27，总览/13 并入总览/15）───────────────────
    from .returns import affected_slots, classify_return, resolve_status
    by_key: dict[str, list] = {}          # 格键 → 这一格全部「打回相关」事件（触发 + 结案）
    for ev in events:
        if classify_return(ev) is not None or ev.kind == "return_resolve":
            by_key.setdefault(ev.target.key, []).append(ev)
    for ev in (return_events or []):
        if ev.kind == "return_resolve":
            by_key.setdefault(ev.target.key, []).append(ev)
            continue
        if classify_return(ev) is None:
            continue
        for (c, s, sub) in affected_slots(ev, cur_idx):
            by_key.setdefault(f"{book}:{page}:{c}:{s}{sub}", []).append(ev)
    if by_key:
        rows_by_key: dict[str, dict] = {}
        for r in rows:                     # 同一 key 可能有多条历史行，后到覆盖取最新
            rows_by_key[r["key"]] = r
        for key, hist in by_key.items():
            row = rows_by_key.get(key)
            if row is None:
                continue                   # 只有列级触发、这一格没有单独的 confirm 行：本轮不接，见函数头注释
            hist_sorted = sorted(hist, key=lambda e: (e.ts, e.batch, e.seq))
            trigger = next((e for e in reversed(hist_sorted) if classify_return(e) is not None), None)
            if trigger is None:
                continue
            to_step, reason = classify_return(trigger)
            row["return_to"] = to_step
            row["return_reason"] = reason
            row["return_status"] = resolve_status(hist_sorted)
    return rows


def _col_shift_gate(rows: list[dict]) -> None:
    """R3-2：同页同列 ≥COL_SHIFT_MIN 条 rebound 偏移一致，而 ctx=equal 的旁证 < COL_SHIFT_EQUAL_OK → 整列回待审。"""
    by_col: dict[tuple, list[dict]] = {}
    for r in rows:
        if r["status"] != "rebound" or not r.get("bound") or "ctx" not in r:
            continue                      # 没有上下文核对记录的（现场锚）不参与
        a, b = parse_cell_key(r["key"]), parse_cell_key(r["bound"])
        if a is None or b is None or a[2] != b[2]:
            continue
        by_col.setdefault((a[1], a[2], b[3] - a[3]), []).append(r)
    for (_pg, _col, _off), rs in by_col.items():
        keys = {r["key"] for r in rs}
        eq = {r["key"] for r in rs if r.get("ctx") == "equal"}
        if len(keys) >= COL_SHIFT_MIN and len(eq) < COL_SHIFT_EQUAL_OK:
            for r in rs:
                r["status"] = "review"
                r["why"] = "col_shift_no_ctx"


def _sig(events, return_events: list | None = None, backfill: dict | None = None) -> str:
    base = f"{len(events)}:{events[-1].id if events else ''}"
    if strict_enabled():
        base += "|strict"
    if pos_gate_enabled():
        base += "|posgate"
    if backfill:
        from .anchor_backfill import page_signature
        base = f"{base}|bf:{page_signature(backfill, [e.id for e in events])}"
        # 迁移补锚闸要读上一版事件的补锚行：它们改了也要重算；本页没有 `backfill:migrated` 行时签名不变
        mig = [e for e in events if (backfill.get(e.id) or {}).get("source") == MIGRATED_SOURCE]
        if mig:
            prev_ids = [((e.target.anchor or {}).get("migrated_from") or {}).get("id") or "" for e in mig]
            base = f"{base}|mig1:{page_signature(backfill, [p for p in prev_ids if p])}"
    if not return_events:
        return base
    return f"{base}|{len(return_events)}:{return_events[-1].id}"


def _flag_ledger_sha_mismatch(book: str, page: int, events: list, rows: list, cells_sha: str | None) -> None:
    """`by_u` 开着、本页有带 `anchor.u` 的事件，却查不到账（`page_umap` 返回 {}）时，若账里有这页「只差 `@alt` 后缀」的另一份状态，
    就给这页带 u 的事件的绑定行记 `why="ledger_sha_mismatch"`（行里已有 why 的不动），别让它们静默退回按框绑（2026-12-03，脉经 2 的 37:1:3：
    步内 cells_sha 无后缀、账是定字后 `@alt10` 入的）。**只报不改**：status／bound 与不记时完全一样。"""
    try:
        from ..core.workspace import feedback_root
        from .rulings import UidLedger
        sib = UidLedger(feedback_root()).alt_sibling(book, page, cells_sha)
    except Exception:
        return
    if not sib:
        return
    u_ids = {e.id for e in events if isinstance((e.target.anchor or {}).get("u"), int)
             and not isinstance((e.target.anchor or {}).get("u"), bool)}
    for r in rows:
        if r.get("event") in u_ids and not r.get("why") and r.get("anchor") != "u":
            r["why"] = "ledger_sha_mismatch"
            r["ledger_sha_sibling"] = sib


def page_bindings(book: str, page: int, events: list, store=None, cache=None, glyph_db=None,
                  refresh: bool = False, return_events: list | None = None,
                  backfill: dict | None = None, cells_sha: str | None = None, render=None,
                  by_u: bool | str = False) -> list[dict]:
    """读缓存；Step3 产物、本页裁决或打回相关事件变了就重算并写回。
    `cells_sha` 调用方（`book_bindings`）已按页算好就传进来（Step3 与字块两份 sha，见 `page_state`）。"""
    from ..products.store import ProductStore
    store = store or ProductStore()
    if cells_sha is None:
        cells_sha = "+".join(x or "" for x in page_state(book, page, store))
    patch_stamp = cells_sha.split("+", 1)[1] if "+" in cells_sha else None
    f = _bindings_dir(book) / f"p{page:04d}.json"
    if backfill is None:
        from .anchor_backfill import load_backfill
        backfill = load_backfill(book)
    umap = page_umap(book, page, events, cells_sha, store) if by_u else None   # None＝没开按 u 认；{}＝开了、本页没账
    sig = _sig(events, return_events, backfill)
    u_prefer = by_u == "prefer"
    if umap:
        sig += ("|up" if u_prefer else "") + f"|u:{len(umap)}:{hash(tuple(sorted(umap.items()))) & 0xffffffff:x}"
    if by_u:                  # 旧框反查用的账行变了也要重算
        old = _ledger_old(book, page, store)[1]
        if old:
            sig += f"|old:{len(old)}:{hash(tuple(sorted(old))) & 0xffffffff:x}"
    if not refresh and f.exists():
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if (d.get("v") == _VERSION and d.get("algo") == _algo_hash() and d.get("cells_sha") == cells_sha and d.get("sig") == sig
                    and not any(r.get("why") == "no_patch" for r in d["rows"])):
                return d["rows"]              # 带 no_patch 的行不信缓存：字块图可能已经有了
        except Exception:
            pass
    rows = compute_page(book, page, events, store=store, cache=cache, glyph_db=glyph_db,
                       return_events=return_events, backfill=backfill, patch_stamp=patch_stamp or None,
                       render=render, umap=umap, u_prefer=u_prefer)
    if by_u and not umap:
        _flag_ledger_sha_mismatch(book, page, events, rows, cells_sha)
    f.parent.mkdir(parents=True, exist_ok=True)
    # 先写带进程号的临时文件再换上去（2026-10-20）：Step7 并行时几个 worker 可能同时重算同一页的
    # 绑定，直接 write_text 会让别的进程读到半个文件（读坏会被上面吞掉重算，但写本身会互相截断）。
    import os
    tmp = f.with_name(f"{f.stem}.tmp{os.getpid()}.json")
    tmp.write_text(json.dumps({"v": _VERSION, "algo": _algo_hash(), "cells_sha": cells_sha, "sig": sig,
                               "computed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "rows": rows}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, f)
    return rows


def book_bindings(book: str, log=None, store=None, refresh: bool = False,
                  pages: list[int] | None = None, by_u: bool | str = False) -> dict[str, dict]:
    """全书（或指定页）裁决事件 → 绑定行，`{event_id: row}`。

    `by_u`（缺省关）：只带 `anchor.u`、无框的人裁按字格身份账绑现格，见 `compute_page`。"""
    import sqlite3

    from ..core.workspace import glyph_db_path
    from ..products.cache import ImageCache
    from ..products.store import ProductStore
    from .events import EventLog
    store = store or ProductStore()
    log = log or EventLog()
    from .anchor_backfill import load_backfill
    by_page, by_page_returns = _book_events(book, log)
    backfill = load_backfill(book)
    # 同一次跑批里 Step7 每页都要读一遍全书绑定：事件与 Step3、字块产物都没变时直接用上一份（2 分钟内）
    all_pages = sorted(set(by_page) | set(by_page_returns))
    want = [pg for pg in all_pages if pages is None or pg in pages]
    from ..report.slots import cells_step
    step3 = cells_step(book)            # 全书一样，算一次（逐页现算占了这里的大头，见 page_state）
    page_sig = {pg: (_sig(by_page.get(pg, []), by_page_returns.get(pg), backfill),
                     "+".join(x or "" for x in page_state(book, pg, store, step3))) for pg in want}
    sig = (book, str(store.root), tuple((pg, *page_sig[pg]) for pg in want),
           tuple(pages) if pages is not None else None) + ((("by_u", by_u)) if by_u else ())
    hit = _MEMO.get(sig)
    if hit and not refresh and time.time() - hit[0] < 120:
        return hit[1]
    cache = ImageCache()
    render = _patch_renderer(book, store, cache)
    try:
        gdb = sqlite3.connect(str(glyph_db_path()))
    except Exception:
        gdb = None
    out: dict[str, dict] = {}
    for page in want:
        evs = by_page.get(page, [])
        psig, cells_sha = page_sig[page]
        pkey = (book, str(store.root), page)
        pm = _PAGE_MEMO.get(pkey)
        if pm and not refresh and pm[0] == cells_sha and pm[1] == psig + ("|byu" + ("p" if by_u == "prefer" else "") if by_u else ""):
            rows = pm[2]                     # 这一页没动：不用再读盘上的缓存
        else:
            rows = page_bindings(book, page, evs, store=store, cache=cache, glyph_db=gdb, refresh=refresh,
                                 return_events=by_page_returns.get(page), backfill=backfill,
                                 cells_sha=cells_sha, render=render, by_u=by_u)
            _PAGE_MEMO[pkey] = (cells_sha, psig + ("|byu" + ("p" if by_u == "prefer" else "") if by_u else ""), rows)
        for r in rows:
            out[r["event"]] = r
    _MEMO.clear()
    _MEMO[sig] = (time.time(), out)
    return out


def usable(row: dict | None, event_ts: str | None = None) -> str | None:
    """绑定行 → 该裁决现在应落到的编号；不该采信 → None。"""
    if row is None:
        return None
    if row["status"] in USE_STATUSES:
        return row["bound"]
    if row["status"] == "unanchored":
        return row["bound"]          # 只有「裁于现行切分之后且同编号还在」才非空
    return None


def rebind_library_shapes(book: str, shapes: dict[str, str], log=None,
                          lost: dict[str, dict] | None = None,
                          relabeled_at: dict[str, str] | None = None, by_u: bool | str = False,
                          origin: dict[str, str] | None = None, lib_ts: dict[str, str] | None = None,
                          machine: frozenset | set | None = None) -> dict[str, str]:
    """字形库人裁（`seed_admit._human_shapes`，按入库时的编号）→ 现在该落的编号。

    以该编号**最后一条**裁决事件的绑定状态为准：仍有效照旧、顺移了改绑、其余丢掉。
    最后一条裁决的字与库里不同（人后来改判了，库因「同一实例只准入一次」没跟上）→ 库里这份丢掉，
    由事件那条路给新字（vol02 `151:9:20` 库里「一」、09-25 改判「二」）。
    `lib_ts`／`machine`（CV4 12-22，史記01:32:2:9）：`{入库编号: 人裁时刻}`、机器规则改标的入库编号集合。「最后一条裁决的字与库里不同」时，若库里那份是**真人**（不在 `machine`）且
    时刻**晚于**那条事件，库里这份才是后到的人裁（11-03 点「告」、11-30 用户看图改「竣」），保留，不当「旧裁决」丢掉；比先后交给 `seed_admit_prep.lib_event_conflicts`。
    传 `origin`（空 dict）时，落到每个现格号的刻例按入库时的编号记进去（`{现格号: 入库编号}`，供取库里那张图核对是不是同一格）。
    库里有而事件日志里没有的（很老的数据）原样保留——没有依据就不动，与 09-25 之前一致。
    传 `lost`（空 dict）时，因绑定不可用而丢掉的那些按原编号记进去（同 `lookup.human_chars` 的 `lost`）；
    「人后来改判」那种不算丢。

    `relabeled_at`（2026-11-18）：`{编号: 入库时刻}`，只含库内审阅改标（`glyph_audit relabel`）重进的人裁刻例。
    改标时旧人裁事件被作废（`stale_verdicts.tsv`），而改标本身不是 confirm 事件：以前这里见「作废之后没有再裁」
    就把库里**新改的字**也丢了，又因「最后一条裁决的字与库里不同」再丢一次——改标永远进不了文本，机器照旧放行旧字
    （全唐文 b3 整轮重算后仍有 10 格：侯 被放成 𠋫、𡽪 被放成 徽）。作废时刻当时或之后改标重进的，库里这份就是最新的人裁：
    不算作废、不因旧事件的字不同而丢；落在哪一格仍照绑定表。
    """
    relabeled_at = relabeled_at or {}
    try:
        b = book_bindings(book, log, by_u=by_u) if by_u else book_bindings(book, log)
    except Exception as e:
        # 以前这里静默 `return shapes`：绑定表算不出来时字形库人裁按入库时的旧格号原样落格——重编号／整页顺移过的页，
        # 人裁就落到别的字上（全唐文 040:93 臯 落在 1:20 便、2:10 婢，12-22）。同 `lookup.human_chars`：缺省报错，GUJI_LOOKUP_LENIENT=1 才退回。
        from .lookup import _lenient
        if not _lenient():
            raise RuntimeError(f"rebind_library_shapes({book})：绑定表算不出来：{e!r}。退回旧格号会把字形库人裁落到别的格上；"
                               "先查原因（原图／glyph.db／字块缓存／事件日志），确知可忽略时设 GUJI_LOOKUP_LENIENT=1") from e
        import logging
        logging.getLogger(__name__).warning("rebind_library_shapes(%s)：绑定表算不出来，字形库人裁按旧格号原样用（GUJI_LOOKUP_LENIENT）：%r", book, e)
        return shapes
    latest: dict[str, dict] = {}
    for r in sorted(b.values(), key=lambda r: r["ts"]):
        latest[r["key"]] = r
    out: dict[str, str] = {}
    try:
        from .lookup import stale_human_marks
        stale = stale_human_marks(book)
    except Exception:
        stale = {}
    for k, ch in shapes.items():
        r = latest.get(k) if k.startswith(book + ":") else None
        at = "".join(c for c in (relabeled_at.get(k) or "")[:16] if c not in "-:")     # 20261118T0637
        fresh = bool(at) and k in stale and at[:len(stale[k])] >= stale[k]
        if k in stale and not fresh:
            # 作废标记（字形库 human_stale_* 或 stale_verdicts.tsv）：撤下时刻之后没有再裁的，库里这份不再算人裁。
            # 否则重绑只看「该格号最新事件的锚」，误锚的人裁会在重绑后落到别的格（vol01 182:9:15a 变「宅」，11-13）。
            st = stale[k]
            ev_ts = ((r or {}).get("ts") or "").replace("-", "").replace(":", "")   # 20261013T231500Z
            cut = st if "T" in st else st + "T235959"                               # 只有日期的撤下时刻：按当天末算
            if r is None or ev_ts[:len(cut)] <= cut:
                continue
        if r is None:
            out[k] = ch
            if origin is not None:
                origin[k] = k
            continue
        if r.get("shape") and r["shape"] != ch and not fresh:
            lt = str((lib_ts or {}).get(k) or "")[:19]
            et = str(r.get("ts") or "")[:19]
            if not (lt and et and lt > et and k not in (machine or ())):
                continue       # 库里是旧裁决，之后人改判了：让事件那条路（human_chars）给新字，库里这份作废
        nk = usable(r)
        if nk:
            out[nk] = ch
            if origin is not None:
                origin[nk] = k
        elif lost is not None:
            lost[k] = {"char": ch, "status": r.get("status"), "event": r.get("event"),
                       "ts": r.get("ts"), "src": "glyph_db"}
    if lost is not None:
        for k in [k for k in lost if k in out]:
            del lost[k]
    return out
