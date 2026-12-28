"""管线**回流**读裁决表：给 Step 用的只读查询，数据源是 workspace 的
`feedback/verdicts/`（`consumers.verdict_store()`），**不是** open-guji-dataset。

三仓边界（2026-09-13）：生产管线运行时只读写 workspace。第一版人裁回流从测试集
仓取金标（cv `78319605cf`，已撤），这里是改到裁决表之后的版本。
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import NamedTuple

from ..utils.ji_yi_si import FAMILY as _JYS
from ..impl.keben.row_boundaries import RESOLVED_CHOSEN, ResolvedCut
from .mojibake import is_legal_shape


def _lenient() -> bool:
    """GUJI_LOOKUP_LENIENT=1：读不到人工指定／绑定表时退回空表继续（旧行为）。缺省报错——
    静默退回会让人的指定悄悄失效、重跑后又冒出来（11-13 覆盖逻辑清查：人工指定分片、绑定表、作废表都出过）。"""
    import os
    return os.environ.get("GUJI_LOOKUP_LENIENT", "").strip().lower() in ("1", "true", "yes", "on")


def _shard_items(shard: str, what: str) -> list:
    """读一个人工指定分片（verdict_store）；读不到就报错，不再悄悄当没有。"""
    from ..gold.store import verdict_store
    try:
        return verdict_store().list(shard, legacy=False)
    except FileNotFoundError:
        return []                 # 分片还没建过 = 没有人工指定，正常，不是读失败
    except Exception as e:  # noqa: BLE001
        if _lenient():
            _logger.warning("读 %s（分片 %s）失败，按空表继续（GUJI_LOOKUP_LENIENT）：%r", what, shard, e)
            return []
        raise RuntimeError(f"读 {what}（分片 {shard}）失败：{e!r}。人工指定读不到会悄悄退回自动结果；"
                           "查清原因，或确知可忽略时设 GUJI_LOOKUP_LENIENT=1") from e

# 不叫 `log`：`human_chars(book, log=None, …)` 的形参 `log` 是 EventLog 实例，
# 同名会在函数体内把这个 logger 遮住（`log.warning(...)` 变成调 EventLog 不存在的方法）。
_logger = logging.getLogger(__name__)

#: 已经警告过的 (book, key, 值)。`human_chars` 每页调用一次（vol01 206 页），不去重的话
#: 同一条老乱码会重复打印 206 遍（2026-10-08 vol01：56 条 × 206 = 11536 行，淹没真问题）。
_WARNED_BAD_SHAPE: set[tuple[str, str, str]] = set()

TOUCHING_CUTS_SHARD = "char-segmentation/touching-cuts"
CUT_KINDS = ("straight", "seam_narrow", "seam_wide", "unet_seam", "period_up", "period_dn")   # 后三种 = L3 扩池（2026-09-15）


def _resolve(expected: dict) -> ResolvedCut | None:
    """一条 touching-cuts 裁决 → 能收敛成什么；收不了返回 None。

    | 裁决 | 收敛到 | 护栏 |
    |---|---|---|
    | `cand` ∈ CUT_KINDS（Step7 裁决台 `confirmed`、切线卡 `cand`）| 那个 kind | 有 `y_old` 就按它 |
    | `ok`（现役直线切点就对）| `straight` | `y_old`（= 当时的直线 y）|
    | `seam_ok`（现役折线缝就对）| 池里与人看到的折线一致的那条（`RESOLVED_CHOSEN` + `seam_ref`=polyline）| `y_old`，没有则 `y`；折线偏差 ≤ RESOLVED_SEAM_TOL |
    | `moved` 无 cand（人拖到别处）| — | 候选池里没有「人挪到的位置」|
    | `overlap` / `idk` | — | 真难例，留给人 |

    护栏的意思：裁决是对着**当时**的切点做的，现役直线 y 与 `y_old` 差超过
    `RESOLVED_Y_TOL` 就不是同一条格线，不套（`_apply_resolved_cut` 里比）。
    """
    verdict = expected.get("verdict")
    cand = expected.get("cand")
    y_old = expected.get("y_old")
    if verdict in ("overlap", "idk"):
        return None
    if cand in CUT_KINDS:
        return ResolvedCut(cand, None if y_old is None else float(y_old))
    if verdict == "ok" and y_old is not None:
        return ResolvedCut("straight", float(y_old))
    if verdict == "seam_ok":
        y_ref = y_old if y_old is not None else expected.get("y")
        poly = expected.get("polyline")
        return ResolvedCut(RESOLVED_CHOSEN, None if y_ref is None else float(y_ref),
                           seam_ref=poly if poly and len(poly) >= 2 else None)
    return None


SLOT_COUNT_SHARD = "char-segmentation/column-slots"


class ResolvedColumn(NamedTuple):
    """人裁给的列级版式覆盖。

    `uniform=False` 表示这一列**字距不均匀**（刻工前疏后密之类），DP 的等距
    先验要放宽——见 `row_boundaries.NONUNIFORM_LAM` 的标定记录。缺省 True：
    2026-09-20 之前写的裁决没有这个键，等距是版式常识，不该因为加了新键就
    把历史裁决的含义改掉。
    """
    n_slots: int
    uniform: bool = True


def resolved_slots(book: str) -> dict[tuple[int, int], ResolvedColumn]:
    """已裁决的逐列版式覆盖：`(page, col) → ResolvedColumn(n_slots, uniform)`。

    数据源、生效时机跟 `resolved_cuts` 完全同一套路（见该函数 docstring）——
    `row_segment` 在该页重跑时按这张表覆盖 `effective_body_slots` 算出的
    `n_body_col`；裁决不进指纹，靠 `product_invalidate` 显式失效驱动重跑。

    卡片 id 是 `book:page:col`（三段，`review/slot_count_cards.py`），
    `parse_card_id` 走的是既有 `bxgb:3:1` 模式（Step2 列清理同一条正则，
    2026-09-17 加），anchor 里没有 `slot` 字段——这里不需要它。
    """
    out: dict[tuple[int, int], int] = {}
    items = _shard_items(SLOT_COUNT_SHARD, "页首抬头/列数指定")
    for it in items:
        if it.status != "active" or str(it.anchor.book) != book:
            continue
        page, col = it.anchor.page, it.anchor.col
        if page is None or col is None:
            continue
        n = it.expected.get("n_slots")
        if isinstance(n, int) and n > 0:
            uni = it.expected.get("uniform")
            out[(page, col)] = ResolvedColumn(n, True if uni is None else bool(uni))
    return out


HEAD_RAISE_SHARD = "char-segmentation/head-raise-columns"


def resolved_head_raise(book: str) -> dict[tuple[int, int], int]:
    """人裁逐列抬头：`(page, col) → n_raised`（0 = 不抬头）。

    Step1 漏认抬头框的列，列窗上沿落在抬头字下面，抬头字整个不在列图里，manual-cells 也框不到
    （殿本换图源 vol23 p117 c8、vol46 p89 c2）。人在这张表上指认后，`border_detect` 给这一列补抬头框、
    列窗往上开，`row_segment` 按这里的级数切（不再让表／闸改）。判 `no` 的列反过来去掉 Step1 认的抬头框。
    卡片 id `book:page:col`，`expected` 是 `{raised: yes|no, n_raised}`（`raised: yes` 没写级数按 1）；
    `idk` 和非 active（换图源作废的旧页号裁决是 stale）不生效。裁决不进指纹，靠该页显式重跑
    （`--from border_detect --pages …`）生效，同 `resolved_manual_cells`。
    """
    out: dict[tuple[int, int], int] = {}
    items = _shard_items(HEAD_RAISE_SHARD, "抬头抬高指定")
    for it in items:
        if it.status != "active" or str(it.anchor.book) != book:
            continue
        page, col = it.anchor.page, it.anchor.col
        raised = it.expected.get("raised")
        if page is None or col is None or raised not in ("yes", "no"):
            continue
        n = it.expected.get("n_raised", 1) if raised == "yes" else 0
        if isinstance(n, int) and n >= 0:
            out[(page, col)] = n
    return out


MANUAL_CELLS_SHARD = "char-segmentation/manual-cells"
_FREE_PINS_SAID: set[tuple[str, int]] = set()      # 同一进程里同一册同样条数只报一次（本函数一页读好几遍）


def resolved_manual_cells(book: str) -> dict[tuple[int, int], list[dict]]:
    """人工指定整列的格：`(page, col) → [{slot, sub, kind, y0, y1, x0, x1}, …]`（列图坐标）。

    切分算法在这一列上怎么也切不对（职名页雙行相位不齐、压扁密排、正文页挤成半高的卷题）时，
    人对着原图把每个字框定下来，格号（`slot` + `sub`）按定本。`row_segment` 在该页重跑时直接
    采用，不再跑切分；裁决不进指纹，靠该页显式重跑生效（同 `resolved_slots`）。
    卡片 id `book:page:col`，`expected.cells` 是上面那张表，`kind` 取 char / jiazhu_a / jiazhu_b / jiazhu_solo（單行小注，sub 空）/ blank。
    """
    from ..gold.store import verdict_store
    out: dict[tuple[int, int], list[dict]] = {}
    store = verdict_store()
    try:
        items = store.list(MANUAL_CELLS_SHARD, legacy=False)
    except Exception:  # noqa: BLE001
        # 以前这里静默返回空表：一行格式不对（如 history 少了 ts/change），整个分片作废、所有人工指定的列
        # 悄悄退回自动切分（册2、3 收尾清单 §三，M10·D5）。现在逐行读、跳过坏行并报出来。
        items = _manual_items_lenient(store.items_path(MANUAL_CELLS_SHARD))
    free: list[str] = []
    for it in items:
        if it.status != "active" or str(it.anchor.book) != book:
            continue
        if it.expected.get("layout") == "free":
            # free 版式的钉（`feedback/free_pins`）：y 是页面坐标、x 只是占位 0/1，当列图整列钉用会切出反框或窄条（字貫 vol01，ZG 12-23）
            free.append(str(it.id))
            continue
        page, col = it.anchor.page, it.anchor.col
        cells = it.expected.get("cells")
        if page is None or col is None or not isinstance(cells, list) or not cells:
            print(f"⚠️ manual-cells {it.id}：没有页／列或 cells 为空，这一列不生效", file=sys.stderr)
            continue
        out[(page, col)] = cells
    if free and (book, len(free)) not in _FREE_PINS_SAID:
        _FREE_PINS_SAID.add((book, len(free)))
        print(f"⚠️ manual-cells {book}：跳过 {len(free)} 条 layout=free 的钉（页面坐标，只有 free 链读；"
              f"本册按格网链切时它们不生效，要保住请按列图坐标重钉）：{', '.join(free[:8])}{' …' if len(free) > 8 else ''}",
              file=sys.stderr)
    return out


def resolved_inverted(book: str) -> dict[int, dict]:
    """反色带人审：`page → {"verdict", "rules"}`。实现在 `utils.preclean`（Step 引擎在 L1 要读，不能往上 import）。"""
    from ..utils.preclean import resolved_inverted as _r
    return _r(book)


MANUAL_CELL_KINDS = frozenset({"char", "jiazhu_a", "jiazhu_b", "jiazhu_solo", "blank"})   # blank：空位钉（manager #1671，12-03 加）；jiazhu_solo：單行小注（MJ 12-04，此前只能借 jiazhu_a 的壳）
MANUAL_CELL_KEYS = ("slot", "kind", "y0", "y1", "x0", "x1")


def _manual_items_lenient(path):
    """逐行读 manual-cells 分片，坏行跳过并在 stderr 报出（不再让一行坏掉整个分片）。"""
    from ..gold.item import GoldItem
    out = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            out.append(GoldItem.model_validate_json(line))
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ manual-cells {path} 第 {n} 行格式不对，这一列不生效：{str(e).splitlines()[0]}", file=sys.stderr)
    return out


def check_manual_cells(path) -> list[str]:
    """逐行检查 manual-cells 分片（`feedback/verdicts/char-segmentation/manual-cells/items.jsonl`），返回问题清单；空＝没问题。

    查：能否解析成金标条目；anchor 有 book／page／col；`expected.cells` 非空，每格有 slot、kind、y0、y1、x0、x1，
    kind 在 char／jiazhu_a／jiazhu_b／jiazhu_solo／blank 里，y0<y1、x0<x1；同一列 slot＋sub 不重复；history 每条有 ts、change、why。

    子列（2026-12-11，doc/design/夹注嵌套小注坐标.md）：`sub` 只许 0–2 个 a／b 字母（`ba`＝外层左行里嵌套小注的右行）；
    旧的临时字段 `nested` 报错（改写成两字母 sub）；有两字母 sub 的列另查：两字母格的 kind 要与最后一个字母一致，
    格表顺序要与读序（`utils/jiazhu_order.order_keys`）一致（人钉列的 order 就是格表顺序）。"""
    from ..utils import cellkey
    from ..utils.jiazhu_order import order_keys
    import json as _json
    from ..gold.item import GoldItem
    problems: list[str] = []
    seen: dict[tuple, int] = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        where = f"第 {n} 行"
        try:
            raw = _json.loads(line)
        except ValueError as e:
            problems.append(f"{where}：不是 JSON（{e}）")
            continue
        for i, h in enumerate(raw.get("history") or []):
            miss = [k for k in ("ts", "change", "why") if not (isinstance(h, dict) and h.get(k))]
            if miss:
                problems.append(f"{where}：history[{i}] 缺 {'、'.join(miss)}")
        try:
            it = GoldItem.model_validate(raw)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{where}：金标信封不合法（{str(e).splitlines()[0]}）")
            continue
        where = f"第 {n} 行（{it.id}）"
        a = it.anchor
        if not a.book or a.page is None or a.col is None:
            problems.append(f"{where}：anchor 缺 book／page／col")
        else:
            key = (a.book, a.page, a.col)
            if key in seen and it.status == "active":
                problems.append(f"{where}：与第 {seen[key]} 行是同一列（后到的覆盖先到的）")
            seen[key] = n
        cells = it.expected.get("cells")
        if not isinstance(cells, list) or not cells:
            problems.append(f"{where}：expected.cells 为空")
            continue
        slots = set()
        for j, c in enumerate(cells):
            if not isinstance(c, dict):
                problems.append(f"{where}：cells[{j}] 不是对象")
                continue
            miss = [k for k in MANUAL_CELL_KEYS if c.get(k) is None]
            if miss:
                problems.append(f"{where}：cells[{j}] 缺 {'、'.join(miss)}")
                continue
            if c["kind"] not in MANUAL_CELL_KINDS:
                problems.append(f"{where}：cells[{j}] kind={c['kind']!r} 不认识")
            if not (c["y0"] < c["y1"] and c["x0"] < c["x1"]):
                problems.append(f"{where}：cells[{j}] 框不对（y0<y1、x0<x1）")
            sk = (c["slot"], c.get("sub") or "")
            if sk in slots:
                problems.append(f"{where}：cells[{j}] 格号 {c['slot']}{c.get('sub') or ''} 重复")
            slots.add(sk)
            if "nested" in c:
                problems.append(f"{where}：cells[{j}] 带临时字段 nested，改写成两字母 sub（如 6ba／6bb，见 cv doc/design/夹注嵌套小注坐标.md 第五节）")
            if not cellkey.valid_sub(c.get("sub")):
                problems.append(f"{where}：cells[{j}] sub={c.get('sub')!r} 不对（只许 0–2 个 a／b 字母）")
            elif cellkey.depth(c.get("sub")) == 2 and c["kind"] != cellkey.jiazhu_kind(c.get("sub")):
                problems.append(f"{where}：cells[{j}] sub={c['sub']} 要配 kind={cellkey.jiazhu_kind(c['sub'])}（按最里一层）")
        good = [c for c in cells if isinstance(c, dict) and isinstance(c.get("slot"), int) and cellkey.valid_sub(c.get("sub"))]
        if len(good) == len(cells) and any(cellkey.depth(c.get("sub")) == 2 for c in good):
            keys = order_keys((c["slot"], c.get("sub")) for c in good)
            seq = [keys[(c["slot"], c.get("sub") or "")] for c in good]
            if seq != sorted(seq):
                want = " ".join(f"{s}{b}" for (s, b), _ in sorted(keys.items(), key=lambda kv: kv[1]))
                problems.append(f"{where}：有嵌套小注的列，格表要按读序排：{want}")
    return problems


SOLO_NOTE_SHARD = "char-segmentation/solo-notes"


def resolved_solo_notes(book: str) -> dict[tuple[int, int], set[int]]:
    """人裁「这一格是單行小注」：`(page, col) → {slot, …}`。

    `jiazhu_split.solo_notes` 纯几何量到头的那一型——干扰墨恰好落在左半，与「左半
    空着」这个核心信号正面冲突（bxgb `p3c4s5`「覿」，见 overview Step3-12 预案）。
    判据不会为它举手，只能人指出来。卡片 id `book:page:col:slot`，`expected.kind`
    只认 `jiazhu_solo`；生效时机同 `resolved_cuts`（裁决不进指纹，该页重跑才生效）。
    """
    out: dict[tuple[int, int], set[int]] = {}
    items = _shard_items(SOLO_NOTE_SHARD, "夹注单列指定")
    for it in items:
        if it.status != "active" or str(it.anchor.book) != book:
            continue
        a = it.anchor
        if a.page is None or a.col is None or a.slot is None:
            continue
        if it.expected.get("kind") == "jiazhu_solo":
            out.setdefault((a.page, a.col), set()).add(a.slot)
    return out


_FORCED_JZ_CACHE: dict = {}

#: 定字台「小注当正文」：这格是 Step3 没拆的雙行小注 → 从中间拆（overview#265）。
JIAZHU_AS_MAIN = "jiazhu_as_main"
#: 反向：「正文当小注」——这格是整宽正文，Step3 把它劈成了 a/b（并进了小注段）→ 别拆（overview#415/#436）。
MAIN_AS_JIAZHU = "main_as_jiazhu"


def resolved_forced_jiazhu(book: str, log=None) -> dict[tuple[int, int], set[int]]:
    """人裁「这一格是雙行小注、从中间拆」：`(page, col) → {slot, …}`（2026-09-30）。

    数据源是事件日志里定字裁决的 `seg_defect` + `reason=jiazhu_as_main`（定字台「小注当正文」，
    overview#265）——人点那个按钮就是在说「这是小注、Step3 没拆」，不用再标一遍。**每格取最新一条
    定字类裁决**：之后又对同一格改判（定了字、判非字、跳过……）就不再强制。只认整格 key
    （`book:页:列:格`）；拆开后的 `…a`/`…b` 子格不是强制对象。

    生效时机同 `resolved_cuts`：裁决不进产物指纹，该页 `row_segment` 重跑才生效；事件消费时
    `routes.py` 那条 `reason=jiazhu_as_main` 规则会把该页 Step3 显式失效。按事件目录的
    (名, mtime, 大小) 缓存，逐页调用不会反复解析全部日志。
    """
    return _resolved_forced(book, JIAZHU_AS_MAIN, False, log)


def resolved_forced_main(book: str, log=None) -> dict[tuple[int, int], set[int]]:
    """人裁「这一格是整宽正文、别拆」：`(page, col) → {slot, …}`（2026-10-06，overview#415/#436）。

    `resolved_forced_jiazhu` 的反向：事件是 `seg_defect` + `reason=main_as_jiazhu`（「正文当小注」）。
    人看到的是**已经劈开的半格**（vol02 p100c4 的 `17a`「匕」、`17b`），所以 key 收 `…a`/`…b`
    子格（也收整格），一律归到整格 slot；同一格两半任一半当前是这条裁决就算。取最新一条的规矩同上：
    之后对**同一个 key** 改判就不再强制；重切成整格后对整格 key 定字（「此」）不撤销它——那正是
    这条裁决要的结果。生效时机、失效路由与 `resolved_forced_jiazhu` 对称（`routes.py`）。
    """
    return _resolved_forced(book, MAIN_AS_JIAZHU, True, log)


def _resolved_forced(book: str, reason: str, allow_sub: bool, log=None) -> dict[tuple[int, int], set[int]]:
    from .events import EventLog
    el = log or EventLog()
    try:
        sig = (str(el.events_dir), tuple(sorted(
            (p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in el.events_dir.glob("*.jsonl"))),
            _decisions_sig(el))
    except OSError:
        return {}
    from .bindings import _log_root, removed_pin_events
    gone = removed_pin_events(_log_root(el))
    if gone:
        sig = (*sig, gone)
    hit = _FORCED_JZ_CACHE.get((book, sig[0], reason))
    if hit and hit[0] == sig:
        return hit[1]
    pre = f"{book}:"
    last: dict[str, tuple[tuple, bool]] = {}
    try:
        evs = list(el.iter_all())
    except FileNotFoundError:
        return {}
    from .events import counts_as_pin
    for e in evs:
        if e.target.unit != "cell" or not e.target.key.startswith(pre) or not counts_as_pin(e) or e.id in gone:
            continue
        p = e.payload or {}
        v = p.get("v") or e.kind
        if e.kind not in ("confirm", "not_a_char", "skip", "relabel") \
                or v not in ("confirm", "not_a_char", "skip", "damaged", "seg_defect", "relabel"):
            continue
        order = (e.ts, e.batch, e.seq)
        k = e.target.key
        if k not in last or order >= last[k][0]:
            last[k] = (order, v == "seg_defect" and p.get("reason") == reason)
    out: dict[tuple[int, int], set[int]] = {}
    for k, (_o, forced) in last.items():
        if not forced:
            continue
        parts = k.split(":")
        if len(parts) != 4:
            continue
        if allow_sub:
            parts[3] = parts[3].rstrip("ab")       # 嵌套小注两字母子列（18aa／18ab）一并归到整格；此前只削一个字母，余下 "18a" 过不了 isdigit 被静默丢弃
        if not all(x.lstrip("-").isdigit() for x in parts[1:]):
            continue
        out.setdefault((int(parts[1]), int(parts[2])), set()).add(int(parts[3]))
    _FORCED_JZ_CACHE[(book, sig[0], reason)] = (sig, out)
    return out


def resolved_cuts(book: str) -> dict[tuple[int, int, int], ResolvedCut]:
    """已裁决、可收敛的切点：`(page, col, slot_above) → ResolvedCut`。判据见 `_resolve`。

    生效时机：`segment_column` 在**该页重跑**时按这张表收敛候选。裁决不进产物指纹
    （指纹是步骤级参数，塞进去会让全书 Step3 及下游一起过期）；改为 cutline 事件
    消费时把该页 `row_segment` 显式失效（`consumers.product_invalidate`），下次跑批
    只重算裁过的页。Step7 顺序闸另按事件日志即时放行（`review/cards.py`）。
    """
    out: dict[tuple[int, int, int], ResolvedCut] = {}
    items = _shard_items(TOUCHING_CUTS_SHARD, "粘连列切线指定")
    for it in items:
        if it.status != "active" or str(it.anchor.book) != book:
            continue
        page, col, slot = it.anchor.page, it.anchor.col, it.anchor.slot
        if page is None or col is None or slot is None:
            continue
        r = _resolve(it.expected)
        if r is not None:
            out[(page, col, slot)] = r
    return out


def resolved_pins(book: str, store=None) -> dict[tuple[int, int, int], float]:
    """人**拖过或认可过**的切线：`(page, col, slot_above) → 当前列图里的 y`（2026-09-26）。

    `resolved_cuts` 只认「选某条候选」「现役就对」两类——人把线拖到别处（`moved`、没选候选）
    的裁决只进金标，Step3 重跑照旧切在原处，人白拖（vol02 179:1:18「百」首横、140:9:8「舊」
    下半，用户：「这两个会影响识字」）。这里把它们变成**钉住的格线**：`segment_column` 用人给的
    位置替换 DP 那一条（`pinned_cuts`），缝照常在新位置附近找。

    只收带页面坐标的裁决（`page_x/page_y`，09-26 起写入时自动记，见 eval/colgeom.py），
    按**当前**列窗几何换算成行号——老裁决的 `y` 是对哪版列图拖的已无从知道（vol02 一批
    漂了 20–50px 而 col_h 不变），套上去可能把线钉到字身上，不收。
    """
    from ..eval.colgeom import current_geom
    from ..products.store import ProductStore
    st = store or ProductStore()
    out: dict[tuple[int, int, int], float] = {}
    items = _shard_items(TOUCHING_CUTS_SHARD, "粘连列切线指定")
    for it in items:
        ex = it.expected
        # `ok` 也收（2026-09-26）：人对着**钉住后的线**又按了回车，后到的 `ok` 覆盖了先前的 `moved`，
        # 若只认 `moved`，钉子就此丢了、重跑又退回 DP 那条（vol02 179:1:19 等 6 条实测退回 25–41px）。
        # `ok` 的 y 就是人当时看到并认可的位置，钉上去与现状一致时什么都不变。
        if it.status != "active" or str(it.anchor.book) != book or ex.get("verdict") not in ("moved", "ok"):
            continue
        if ex.get("cand") or ex.get("page_y") is None:
            continue
        a = it.anchor
        if a.page is None or a.col is None or a.slot is None:
            continue
        g = current_geom(st, book, a.page, a.col)
        if g is None:
            continue
        out[(a.page, a.col, a.slot)] = g.page_to_row(float(ex["page_x"]), float(ex["page_y"]))[0]
    return out


def stale_human_marks(book: str, follow_rename: bool = False) -> dict[str, str]:
    """字形库里已撤下的人裁：`{裸 id: 撤下时刻 YYYYMMDD 或 YYYYMMDDTHHMM（UTC）}`（`admissions.provenance='human_stale_<日期>'`）。

    撤法见 `scripts/check_stale_human.py`（重字签名）与 2026-09-25 的漂移检查
    （`research/verdict_drift_check.py`：人裁时入库的图块 vs 同一编号现在的图块）。
    库读不到就当没有——事件侧的人裁照旧生效，不因为这张表缺席就全部作废。
    同一位有几条标记时取最晚的；要分清每条只作废哪个字，用 `stale_human_rules`。
    """
    out: dict[str, str] = {}
    for key, rules in stale_human_rules(book, follow_rename).items():
        out[key] = max(c for c, _ in rules)
    return out


def stale_human_rules(book: str, follow_rename: bool = False) -> dict[str, list[tuple[str, dict | None]]]:
    """撤下标记逐条：`{裸 id: [(撤下时刻, 范围 或 None), …]}`。None＝该时刻及以前该位的人裁事件全部作废。

    **库内审阅撤库／改标留的标记不再连现行人裁一起作废**（2026-11-18，ZM 殿本 vol01 21 格）：
    `glyph_audit evict／relabel` 判的是库里那个刻例标错了；manager 往作废表记一行 `glyph_audit <裁决> <事件>`，
    以前这里把该位此刻以前的人裁事件**全部**作废。库里刻例标的常是旧字（旧切分、或更早一次裁决留下的），
    而这一格现行人裁早已是别的字（vol01 85:9:11 库里「曰」、人裁「淵」），现行人裁也跟着掉了，
    第 7 步机器放行顶上，违反「机器结果不覆盖人审」。现在范围是：

    - `relabel`：`{"event": 事件 id}`——由 `human_chars` 从事件日志取改标的新字，只作废字形不是新字的事件
      （图就是新字，说成别的字的人裁才被推翻）；
    - `evict`：`{"evicted": 撤掉的字}`——按字形库撤例审计（`evictions`，`clustering.audit.evict_instance`
      记的 `char`）取撤下时刻前两分钟内撤掉的字，只作废字形是这些字的事件；
    - 取不到（没有撤例审计、事件日志里没有那条改标）：退回全部作废，与以前一样。

    别的来路的标记（人手写的作废、`human_stale_*`）照旧全部作废。
    """
    import sqlite3
    from datetime import datetime, timedelta

    from ..core.workspace import glyph_db_path
    rules: dict[str, list[tuple[str, dict | None]]] = {}
    evicted: dict[str, list[tuple[str, str]]] = {}
    try:
        con = sqlite3.connect(str(glyph_db_path()))
        rows = con.execute("SELECT instance_id, provenance FROM admissions "
                           "WHERE provenance LIKE 'human_stale_%'").fetchall()
        try:
            ev_rows = con.execute("SELECT instance_id, char, at FROM evictions "
                                  "WHERE char IS NOT NULL").fetchall()
        except sqlite3.Error:        # 老库没有撤例审计表
            ev_rows = []
        con.close()
    except Exception:
        # 库读不到（云端任务机上字形库没建好等）只是缺了库里的标记，下面的作废表 tsv 照读；
        # 以前这里直接 return，tsv 里的作废被整张忽略（vol01 182:9 临时人裁 2026-11-13）
        rows, ev_rows = [], []
    # 册改过名（册 yaml `aliases`）：库实例号、作废表里的格号还是旧册名（`vol01:…`），事件键读时已换成新名（`01:…`），
    # 按新册名筛一条都对不上，旧名写的撤下标记不生效（殿本 2026-12-01）。`follow_rename`（书层 seed_admit
    # `stale_follow_rename`，缺省关）开了才把这些键换成新名再比；关着 amap 空、键原样，与以前逐项相同。
    # 缺省关的原因：殿本旧标记里有 11-18 前的写法会误作废真人裁（manager #676），要逐格核过才能开（CV0 12-01）。
    from ..core.volume_alias import rename_key
    amap: dict[str, str] = {}
    if follow_rename:
        from ..core.volume_alias import alias_map
        amap = alias_map(None)
    for iid, prov in rows:
        key = rename_key(iid[3:] if iid.startswith("v2:") else iid, amap)
        if key.startswith(book + ":"):
            rules.setdefault(key, []).append((prov.rsplit("_", 1)[-1], None))
    for iid, ch, at in ev_rows:
        key = rename_key(iid[3:] if iid.startswith("v2:") else iid, amap)
        if key.startswith(book + ":") and at:
            evicted.setdefault(key, []).append((_minute(str(at)), str(ch)))

    def _evicted_near(key: str, cut: str) -> set[str]:
        try:
            hi = datetime.strptime(cut[:13], "%Y%m%dT%H%M")
        except ValueError:
            return set()
        lo = (hi - timedelta(minutes=2)).strftime("%Y%m%dT%H%M")
        return {ch for at, ch in evicted.get(key, []) if lo <= at <= cut[:13]}

    # 没进字形库的人裁（勾了不入库、或 v1 编号）改不了 provenance，另记一张作废表：
    # `<feedback>/lists/stale_verdicts.tsv`，每行 `字位id<TAB>撤下时刻<TAB>原因`（2026-09-25 加）。
    from ..core.workspace import feedback_root
    try:
        path = feedback_root() / "lists" / "stale_verdicts.tsv"
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            key, cut = rename_key(parts[0], amap), parts[1].strip()
            why = (parts[2] if len(parts) > 2 else "").split()
            if not key.startswith(book + ":"):
                continue
            scope = None
            if why[:1] == ["glyph_audit"] and len(why) >= 3:
                if why[1] == "relabel":
                    scope = {"event": why[2]}
                elif why[1] == "evict":
                    got = _evicted_near(key, cut)
                    scope = {"evicted": got} if got else None
            rules.setdefault(key, []).append((cut, scope))
    except (FileNotFoundError, OSError, ValueError, IndexError):
        pass
    return rules


def _minute(ts: str) -> str:
    """ISO 时刻 → `YYYYMMDDTHHMM`（与作废表的撤下时刻同一口径）。"""
    return "".join(c for c in ts[:16] if c not in "-:")


def _voided(rules, ts: str, shapes: tuple[str, ...], relabel_to: dict[str, str], machine_relabel=frozenset()) -> bool:
    return _void_rule(rules, ts, shapes, relabel_to, machine_relabel) is not None


def _void_rule(rules, ts: str, shapes: tuple[str, ...], relabel_to: dict[str, str], machine_relabel=frozenset()):
    """作废这个事件的那条标记：`(cut, scope)`；没作废返回 None。`_voided` 是它的布尔形式。"""
    """事件（时刻 `ts`、字形 `shapes`）是否被撤下标记作废，见 `stale_human_rules`。"""
    if not rules:
        return None
    t = ts.replace("-", "").replace(":", "")
    for cut, scope in rules:
        if t[:len(cut)] > cut:
            continue
        if scope is None:
            return (cut, scope)
        if "evicted" in scope:
            if scope["evicted"] & set(shapes):
                return (cut, scope)
            continue
        if (scope.get("event") or "") in machine_relabel:
            continue                     # 机器规则改标（auto_rule 批，事后回填成 human）不作废用户的格人裁（CV0 12-22 16:55Z，史記 06:63:2:8「所」、02:61:1:8a「沌」）
        new = relabel_to.get(scope.get("event") or "")
        if not new or new not in shapes:
            return (cut, scope)          # 改标的新字取不到：照旧作废；人裁就是新字：不作废
    return None


def _shape_forms(shape) -> tuple[str, ...]:
    s = str(shape)
    try:
        from ..utils.cjk_compat import fold_compat
        return (s, fold_compat(s))
    except Exception:
        return (s,)


def _superseded_events(evs: list, bound: dict[str, dict], pre: str) -> set[str]:
    """R1（`bindings.strict_enabled`）：同一原始格上更晚的定字事件不可用（绑定为 None），
    更早的事件不再顶上——否则新裁被丢后旧裁静默生效（vol02 10-02 shiftfix 批）。
    另：rebound 到别格的事件，若目标格自己有更晚的原生定字事件，也让位。

    只看带 `shape` 的 confirm／seg_defect 事件（与 `human_chars` 取字口径一致）。"""
    from .bindings import usable
    mine = []
    for e in evs:
        p = e.payload or {}
        if (e.kind == "confirm" and e.target.unit == "cell" and e.target.key.startswith(pre)
                and p.get("v") in ("confirm", "seg_defect") and p.get("shape")):
            mine.append(e)
    latest: dict[str, object] = {}
    for e in mine:                       # evs 已按 ts 升序
        latest[e.target.key] = e
    out: set[str] = set()
    for e in mine:
        lt = latest[e.target.key]
        if lt is not e and usable(bound.get(lt.id)) is None:
            out.add(e.id)                # 同格更晚的事件不可用：更早的不顶上
            continue
        u = usable(bound.get(e.id))
        if u and u != e.target.key:
            own = latest.get(u)
            if own is not None and (own.ts, own.batch, own.seq) > (e.ts, e.batch, e.seq):
                out.add(e.id)            # rebound 的落点有更晚的原生事件：让位
    return out


#: 无字人裁：人判这格不是字（图形／非字）或原图破损认不出（damaged，12-25 补），`human_chars` 按 u 绑后记进 `nochar`（human_by_u 开时）。
#: `unrec`（无法识别字，12-06 从 figure＋unk 拆出）与图片格同口径：图上没有可认的已收字。
NOCHAR_VERDICTS = ("figure", "unrec", "not_a_char", "damaged")


_REVGATE_WARNED: set[str] = set()


def _log_root_of(log):
    from .bindings import _log_root
    return _log_root(log)


def _dangling_count(book: str, log) -> tuple[int, int, int, int] | None:
    """被闸丢的人裁里 `(裁定悬空, 裁定顶替字不同, 有顶替且字相同, 切分意见类悬空／字不同)` 条数；算不出返回 None（调用方按老口径全算丢）。
    裁定＝有字的 confirm 和格级「无字」类（figure／unrec／not_a_char／damaged），`core.dropped_rulings.is_ruling`；
    切分意见（cutline、seg_defect、skip、collate、页级 verdict 等）换图源后作废是正常的，只提示不拦（CV0 12-24）。
    顶替字不同＝同事件／同 u 的过闸人裁合起来都没有同字，且被丢的不比它们早（CV4 加时间比较）。"""
    if log is None:
        return None
    try:
        from ..core.dropped_rulings import dropped_rulings_split
        dang, conflict, same = dropped_rulings_split(book, _log_root_of(log))
        r = lambda xs: sum(1 for x in xs if x.get("ruling"))
        return r(dang), r(conflict), same, (len(dang) - r(dang)) + (len(conflict) - r(conflict))
    except Exception:  # noqa: BLE001
        return None


def _warn_revgate_loud(book: str, gone: int, log=None) -> None:
    """页表 rev 闸丢掉事件时醒目报一次（每进程每册一次，写 stderr；2026-12-22 CV0：康熙 03 丢 185 条人裁只在普通日志里）。
    给了 ``log`` 就分开报（GM2 12-24，EXE1 殿本跑单日志吓人）：**裁定真悬空**（人裁被丢、同事件／同 u 没有别的行顶着）和**顶替字不同**才报
    「人裁可能丢失」，这两类>0 时记进 ``REVGATE_LOST``（``check_revgate_strict`` 按它停单）；全有同字顶替、或只剩切分意见类的只提示一行。
    算不出悬空（没给 log／读不了）按老口径：全算丢。只报不改产物。"""
    split = _dangling_count(book, log)
    if split is not None and split[0] == 0 and split[1] == 0:
        if book not in _REVGATE_WARNED:
            _REVGATE_WARNED.add(book)
            print(f"ℹ {book} 有 {gone} 条事件因页表 rev 与册 yaml 的 source_rev 不符没被采信；其中裁定无真悬空（{split[2]} 条已有同字顶替；"
                  f"{split[3]} 条切分意见类悬空／字不同，换图源后作废属正常，不拦）", file=sys.stderr)
        return
    if split is not None:
        what = (f"真悬空裁定 {split[0]} 条、顶替字不同的 {split[1]} 条（另 {split[2]} 条已有同字顶替，"
                f"{split[3]} 条切分意见类不计）")
    else:
        what = f"{gone} 条事件"
    REVGATE_LOST[book] = what
    if book in _REVGATE_WARNED:
        return
    _REVGATE_WARNED.add(book)
    print(f"⚠⚠ 人裁可能丢失：{book} 有 {what}因页表 rev 与册 yaml 的 source_rev 不符没被采信"
          "（含人裁时这些格不会按人裁放行）；核对补锚／source_rev，正式出包单带参数 char_decide.revgate_strict=true 拦下", file=sys.stderr)


#: 本进程里页表 rev 闸丢了真悬空／顶替字不同人裁的册 → 一句话说明（`_warn_revgate_loud` 记，`check_revgate_strict` 读）。
REVGATE_LOST: dict[str, str] = {}


def check_revgate_strict(book: str, strict: bool) -> None:
    """``char_decide.revgate_strict`` 开着且本册丢了人裁 → 抛错让单失败。旧环境变量 ``GUJI_REVGATE_STRICT`` 设着也抛错，不让它悄悄失效。"""
    if os.environ.get("GUJI_REVGATE_STRICT", "").strip() in ("1", "true", "on"):
        raise RuntimeError("环境变量 GUJI_REVGATE_STRICT 已删除、设它不起作用：去掉它，改用步骤参数 char_decide.revgate_strict=true")
    if strict and book in REVGATE_LOST:
        raise RuntimeError(f"页表 rev 闸丢了 {book} 的 {REVGATE_LOST[book]}（锚里 rev 与册 yaml source_rev 不符）；"
                           "char_decide.revgate_strict 不许静默丢人裁，先补锚（guji decision reanchor）或核 source_rev")


#: 页表 rev 闸丢掉的本册**人裁级**事件 id（`human_chars` 读时记；char_decide 写进 `char_decide/_revgate_dropped.json`，只进内部产物）。
REVGATE_DROPPED_IDS: dict[str, list[str]] = {}


def revgate_dropped_ids(events_dir, book: str) -> list[str]:
    """页表 rev 闸（`RevGate`）不采信的本册 level=human 事件 id（排序去重）。读不到或闸不设判据 → []。"""
    from ..core.event_files import RevGate, iter_event_records, sibling_books_dir
    try:
        g = RevGate(sibling_books_dir(Path(events_dir)))
        if g.rev(book) is None:
            return []
        out = set()
        for _f, r in iter_event_records(events_dir, gate=False):
            tg = r.get("target") or {}
            if str(tg.get("book", book)) != str(book) or g.admits_dict(r):
                continue
            if (r.get("payload") or {}).get("level") == "human" and r.get("id"):
                out.add(str(r["id"]))
        return sorted(out)
    except Exception as e:  # noqa: BLE001 —— 只为留痕，读不到不影响定字
        _logger.warning("revgate_dropped_ids(%s)：%r", book, e)
        return []


def write_revgate_dropped(step_dir, book: str) -> Path:
    """把 `REVGATE_DROPPED_IDS[book]` 写到 `<step_dir>/_revgate_dropped.json`。只是留痕，不进指纹。
    丢 0 条也写（``n: 0``、空 ``event_ids``）：v0.12.17（切分合并版）起，KX／manager 判「丢票 0」看「文件在且 n=0」
    （协调者 12-23 01:44Z 定；v0.12.16 及以前丢 0 条不写文件）。"""
    import json as _json
    f = Path(step_dir) / "_revgate_dropped.json"
    ids = REVGATE_DROPPED_IDS.get(book) or []
    f.parent.mkdir(parents=True, exist_ok=True)
    body = _json.dumps({"book": book, "n": len(ids), "event_ids": ids,
                        "why": ("页表 rev 与册 yaml source_rev 不符，这些人裁没被采信（CV0 12-23）" if ids
                                else "页表 rev 闸没有丢人裁事件")}, ensure_ascii=False, indent=1)
    if not f.exists() or f.read_text(encoding="utf-8") != body:
        f.write_text(body, encoding="utf-8")
    return f


#: 裁定位置核对统计（PATCH E）：`human_chars` 末尾按 `event_id` 去重汇总写入；`char_decide` 写出 `<step_dir>/_ruling_pos.json`（只读留痕，不进指纹）。
RULING_POS_STATS: dict[str, dict] = {}


def _summarize_pos_stats(book: str, bound: dict[str, dict]) -> dict:
    """按 `event_id` 去重汇总绑定行里的 `pos_status`（供 `write_ruling_pos_stats` 与 `decide_stats` 消费）。"""
    n_mismatch = 0
    n_split = 0
    n_drift = 0
    n_none = 0
    n_mismatch_cells = 0
    n_total = 0
    seen: set[str] = set()
    for eid, row in bound.items():
        if eid in seen or not isinstance(row, dict):
            continue
        ps = row.get("pos_status")
        if not ps:
            continue
        seen.add(eid)
        n_total += 1
        if ps == "none":
            n_none += 1
        elif ps == "mismatch":
            n_mismatch += 1
            n_mismatch_cells += 1
        elif ps == "split_merge":
            n_split += 1
            n_mismatch_cells += 1
        elif ps == "drift":
            n_drift += 1
            if row.get("why") == "pos_drift":
                n_mismatch_cells += 1
    return {
        "book": book,
        "mismatch_cells": n_mismatch_cells,
        "none_cells": n_none,
        "detail": {
            "mismatch": n_mismatch,
            "split_merge": n_split,
            "drift": n_drift,
            "total_checked": n_total,
        },
    }


def write_ruling_pos_stats(step_dir, book: str) -> Path:
    """把 `RULING_POS_STATS[book]` 写到 `<step_dir>/_ruling_pos.json`。只是留痕，不进指纹。"""
    import json as _json
    f = Path(step_dir) / "_ruling_pos.json"
    data = RULING_POS_STATS.get(book) or {
        "book": book,
        "mismatch_cells": 0,
        "none_cells": 0,
        "detail": {"mismatch": 0, "split_merge": 0, "drift": 0, "total_checked": 0},
    }
    f.parent.mkdir(parents=True, exist_ok=True)
    body = _json.dumps(data, ensure_ascii=False, indent=1)
    if not f.exists() or f.read_text(encoding="utf-8") != body:
        f.write_text(body, encoding="utf-8")
    return f

class PinTexts(dict):
    """`human_chars` 的返回值：`{格号: 字}` 本身不变，另带 `levels`（`{格号: "human"|"ai"|"seed"}`，该格现役钉的级别）。
    级别由 `human_chars` 写入（始终开启）；`dict(x)` 复制会丢掉 `levels`，读用 `getattr(x, "levels", {})`。
    给 char_decide 的 `evidence.pin_level` 用——AI 钉与人裁在 `channel`／`provenance` 上都记 human，靠它分开（CV4 12-22，康熙03 12 格实为 AI 钉）。"""
    levels: dict


#: 用户定过／复核过的归一批次（事件是 level=ai，但改字出自用户的决定）：照旧可以改用户点过的字。
#: 只收有出处的批次；新的归一请直接写 level=human，不要往这里加。
#: `SJ-歸一-1127`：用户 11-26 定「异体暂归一到最常用繁体」。
USER_CONFIRMED_AI_BATCHES = ("SJ-歸一-1127",)


def _codepoint_canon(book: str):
    """本册码位表的归一函数（`Book.canonical_char`）；册配置读不出或没配码位表 → 原样返回。"""
    try:
        from ..core.book import load_book
        b = load_book(book)
        if b.codepoints:
            return b.canonical_char
    except Exception as e:  # noqa: BLE001 —— 读不出按没配码位表算（更保守：AI 不盖用户点的字）
        _logger.debug("human_chars(%s)：码位表读不出：%r", book, e)
    return lambda c: c


def _variant_over_click(clicked: str | None, ai: str, canon) -> bool:
    """AI 字 `ai` 是不是用户点的字 `clicked` 的同义异体另一形（且本书码位表没把 `clicked` 归到 `ai`）。

    异体＝登记字组（`seed_admit_pick.is_variant_pair`）或异体边表的纯异体边（T1）；文意组（己已巳、日曰）与形近组不算。
    用户确认过的归一批次写的是 level=human，不走这里。"""
    if not clicked or clicked == ai or len(clicked) != 1 or len(ai) != 1 or canon(clicked) == ai:
        return False
    from ..groups import near_registry as _nr
    from ..groups import wenyi as _wy
    from ..steps.seed_admit_pick import is_variant_pair
    from ..variants import variant_edge
    if is_variant_pair(clicked, ai):
        return True
    if any(clicked in cs and ai in cs for cs in _wy.groups().values()):
        return False
    reg = _nr.load()
    if {g.id for g in reg.groups_of(clicked, types="near")} & {g.id for g in reg.groups_of(ai, types="near")}:
        return False
    return variant_edge(clicked, ai).tier == "T1"


def human_chars(book: str, log=None, stale: dict[str, str] | None = None,
                bind: bool | None = None, lost: dict[str, dict] | None = None,
                pages: list[int] | None = None, by_u: bool | str = False,
                stale_follow_rename: bool = False, skipped: dict[str, dict] | None = None,
                nochar: dict[str, dict] | None = None, seeds: dict[str, dict] | None = None,
                ai_veto: dict[str, dict] | None = None, voided: dict[str, dict] | None = None,
                human_at: dict[str, dict] | None = None, restored: dict[str, dict] | None = None,
                stale_cut: dict[str, dict] | None = None,
                u_unverified: dict[str, str] | None = None) -> dict[str, str]:
    """人在定字台上定过的字 → `{裸 id: 字}`，同一位**后到覆盖**。

    只有字形（2026-09-26 取消读法）。唯一的例外是**老事件**里的 己/已/巳：当时允许「看着像 X、
    读作 Y」两栏分填，Y 才是人按上下文定的字——本族字形本就不分（`utils/ji_yi_si.py`），取 Y。

    2026-09-20 补的缺口：Step7 此前只从字形库拿人裁（`seed_admit._human_shapes`，
    `provenance='human'`），而人勾了「字形不入库」的裁决根本不进库——bxgb 11 个「已裁未放行」
    里 5 个（一/吏/邢/太/伋）就是这样：人明明定了字，Step7 一直当没裁过，文本层照旧出阙文，
    定字台又因 `skip_decided` 不再出卡，成了两边都不管的死角。

    「不入库」说的是**这块图不当范本**（切坏/残/不典型），不是"这个字没定"。文本采信要走
    事件日志，进库才看字形库——两件事两条路。只认 `kind=confirm ∧ payload.v=confirm` 且带
    `shape` 的事件；`not_a_char` / `damaged` / `seg_defect` 各有各的去处（排除名单、打回台账）。

    与 `_human_shapes` 同一条警告：切分改了，旧裁决就钉在了错的格上——这里同样不查几何。
    **但要认字形库里的撤下标记**（2026-09-25 补）：某一位在库里被撤成 `human_stale_<日期>`，
    那天及以前的事件就作废（否则撤了库里那份，事件这条路又把旧裁决原样送回来）；
    撤下之后再裁的事件照常生效。`stale` 缺省从字形库读（`stale_human_marks`），测试可直接传。

    **重绑定**（2026-09-25，总览/15）：`bind` 为真时每条裁决先过绑定表（`feedback/bindings.py`）——
    按锚在现行切分里找回它现在对应的格：原格仍是那个字照用，整列顺移了改绑到新编号，
    切开/合并/找不到的不采信（回待审）。缺省 `bind=None` = 读工作区事件日志时开、传入测试日志时关。

    ``stale_follow_rename``（CV3 12-01，书级 seed_admit 同名参数，缺省关）：撤下标记里旧册名的键按册换名表换成新名再比，见 `stale_human_rules`。

    ``pages``（GM4 11-24）：只算这几页裁决事件的绑定（其余页的事件按原格号用、不重绑）。收单 draft 只关心有票的几页，
    全书重绑定在 QTW 004 上跑了 30 多分钟没完；默认 None＝全书，口径不变。

    **绑丢了的人裁不能悄悄消失**（2026-10-20，GUJI-697）：传 `lost`（一个空 dict）时，绑定后
    不采信的裁决按**原编号**记进去：`{原编号: {"char", "status", "event", "ts"}}`；同一编号之后
    又有可采信的裁决（出现在返回值里）的不记。`seed_admit` 拿它做「人裁绑丢」闸：机器在这一格
    放行的字与人当年裁的不一样，就退回待审并报 warning——人裁永远是最高优先级，绑丢了也不许
    让机器的新放行顶掉（册2 重跑实测 22:6:7 戕→成、64:9:21 止→什）。

    **人跳过盖过旧条**（CV4 2026-12-02，脉经 2:26:12:18；随 `by_u` 一起生效，`by_u` 关时行为不变）：同一格（绑定后的现格）
    更晚一条**人裁**（`events.is_user_ruling`）是 `payload.v="skip"`（人看过、判旧字不对又给不出字）→ 这格之前的钉（人裁或 AI 钉）
    一律作废、不再采信，该格回待定；之后再有人裁定字照常采信，之后的 AI 钉照「AI 不压人裁」规则不采信。
    传 `skipped`（空 dict）时把这些格按**现格号**记进去：`{格号: {"event", "ts", "prev"}}`（`prev`＝被盖掉的字），
    `seed_admit` 据此把这格机器放行的字也退回待审（`human_skip`）。同格多条人裁照旧按时间取最新。

    **无字人裁也按 u 绑**（CV4 2026-12-02，史記 22:83:7:9a、38:51:3:21a；同样只在 `by_u` 开时）：人裁 `payload.v` 是
    `figure`（图形）或 `not_a_char`（非字）时，与 skip 一样先过绑定表找现格，之前的钉作废、之后的 AI 钉压不过它。
    传 `nochar`（空 dict）时按现格号记 `{格号: {"event", "ts", "v", "prev", "orig"}}`（`orig`＝事件原编号），
    `seed_admit` 把这些格按人判的图形／非字处理（同排除名单）。人跳过与无字人裁盖过的格，同格（原编号或现格号）
    更早的绑丢人裁也不再记进 `lost`。`by_u` 关时 figure 照旧按 `target.key` 作废旧字。

    **冷启动种子**（CV4 2026-12-14，GM3 口径 A、用户 12-10 定；`events.is_seed_event`）：种子级别低于 AI 钉与真人裁——
    同格已有人裁或 AI 钉，后到的种子不覆盖；之后到的 AI 钉照常盖过种子（种子不压 AI）；之后的人裁盖过种子。
    **例外（12-24，GUJI-869）**：后到的 AI 钉只是把种子字换成同义异体另一形（`_variant_over_click`）→ 不覆盖；
    本书码位表把种子字归到 AI 字的、以及 `USER_CONFIRMED_AI_BATCHES` 除外。
    返回值照旧含种子字（默认仍给种子字）；传 `seeds`（空 dict）时把**现役字就是种子字**的格记进去：`{格号: {"event", "ts", "char"}}`，
    `seed_admit` 据此把这些格标 `provenance="seed"`、不当人裁。

    **被撤下标记作废的人裁**（CV4 2026-12-22，人裁与库刻例冲突量数）：传 `voided`（空 dict）时把因字形库撤下／改标标记而作废的格人裁按现格号记进去
    `{格号: {"char", "ts", "event"}}`（同格取最晚一条）；传 `human_at`（空 dict）时把现役人裁字的时刻记进去 `{格号: {"ts", "event"}}`。
    `seed_admit` 据此在「格人裁 ≠ 字形库里同一刻例的人裁字」时退待审（库刻例比格人裁晚到、或格人裁已被撤下标记作废）。不改返回值。

    **AI 判「不对」否决**（CV4 2026-12-21，字貫册3 单横错放 63 格；GUJI-792）：`kind=confirm`、`payload.v=not_a_char`、`event_level=="ai"`
    （模型看图判这格不是字／放行字不对，`actor=model`、`level=ai`、`shape`＝被否的字，可带 `why`）。**不当人裁、不当排除名单、不当钉**：
    不进返回值，只是让这格之前的 AI 钉／种子作废，并记进 `ai_veto`（传空 dict 时按现格号记 `{格号: {"event", "ts", "shape", "why", "prev", "orig"}}`），
    `seed_admit` 的 `_ai_veto_pass` 据此把这格机器放行的字退回待审（doubt `vision_flag`＝X02「看图觉得不对」＋`ai_not_a_char`）。
    同格（绑定后现格）之后的人裁／AI 钉照常盖过它；之前已有人裁钉（level=human）的格不理它（人裁永远优先，任何 AI 批次都不例外）；
    同格已被人跳过／人判无字的也不记。`human_by_u` 开不开都读（按绑定表找现格，绑不上的不采信）。
    """
    if stale is None:
        rules = stale_human_rules(book, stale_follow_rename)
    else:
        rules = {k: [(c, None)] for k, c in stale.items()}
    if bind is None:
        bind = log is None
    bound: dict[str, dict] = {}
    if bind:
        try:
            from .bindings import book_bindings
            bound = (book_bindings(book, log, pages=pages, by_u=by_u) if by_u and pages is not None
                     else book_bindings(book, log, by_u=by_u) if by_u
                     else book_bindings(book, log, pages=pages) if pages is not None else book_bindings(book, log))
        except Exception as e:
            if not _lenient():
                raise RuntimeError(f"human_chars({book})：绑定表算不出来：{e!r}。退回按格号会把换了切分的人裁落错格、"
                                   "或悄悄丢掉；先查原因（原图／glyph.db／字块缓存），确知可忽略时设 GUJI_LOOKUP_LENIENT=1") from e
            _logger.warning("human_chars(%s)：绑定表算不出来，退回按格号（GUJI_LOOKUP_LENIENT）：%r", book, e)
            bound = {}
    from .events import (EventLog, counts_as_pin, event_level, is_seed_event, is_user_ruling, iter_events_readonly,
                         u_shadowed_ids)
    seed_at: dict[str, dict] = {}           # 现役字是冷启动种子的格（`seeds` 参数）
    canon = _codepoint_canon(book)
    n_bound = [0, 0]                        # 过绑定表的定字事件数、其中没绑上的数（产物缺失告警用）
    out: dict[str, tuple[str, str | None]] = {}
    skip_at: dict[str, dict] = {}
    nochar_at: dict[str, dict] = {}         # 现格号 → 最新一条无字人裁（图形／非字，human_by_u 开时）
    ai_veto_at: dict[str, dict] = {}        # 现格号 → 最新一条 AI 判「不对」（level=ai 的 not_a_char，`ai_veto` 参数）
    cleared: dict[str, str] = {}            # 格号（原编号与现格号）→ 最晚一条人跳过／无字人裁的时间，清绑丢用
    # 级别优先（GM4 11-26，用户定：人裁>AI>pipeline，同级新覆盖旧）：同一格已有人裁字，之后写的 AI 钉不覆盖它。
    lv_of: dict[str, str] = {}
    pre = f"{book}:"
    if log is None:
        _require_events_dir(EventLog())
    try:
        # 按**时间**后到覆盖，不按批次名：Step8 复核（`<book>-collate`）改的字要压过更早的
        # Step7 定字，而批次名排序下 `bxgb-list-…-decide` 排在 `bxgb-collate` 后面，
        # 会把复核改好的字盖回去（2026-09-24）。同一秒内再按批次/seq 定序。
        _log = log or EventLog()
        evs = sorted(iter_events_readonly(_log), key=lambda e: (e.ts, e.batch, e.seq))
    except FileNotFoundError:
        return out
    shadowed = u_shadowed_ids(evs)      # 补过 ~u 的无框 AI 钉原件：只按 ~u 生效
    evs = [e for e in evs if e.id not in shadowed]
    gone = sum(n for d in (getattr(_log, "dropped", None) or {}).values() for b, n in d.items() if b == book)
    if gone:                  # 换图源：旧页号的事件不采信，要看得见（GUJI-748 §六）
        _logger.warning("human_chars(%s)：%d 条事件锚里页表 rev 与册 yaml 的 source_rev 不符，不采信", book, gone)
        _warn_revgate_loud(book, gone, _log)
        if book not in REVGATE_DROPPED_IDS:
            REVGATE_DROPPED_IDS[book] = revgate_dropped_ids(Path(_log_root_of(_log)) / "events", book)
    else:
        REVGATE_DROPPED_IDS.pop(book, None)
    from .bindings import _log_root, removed_pin_events, voided_event_ids
    pins_gone = removed_pin_events(_log_root(_log))
    # 作废记档（u 收口）：原事件不删，这里跳过
    voided_ids = voided_event_ids(_log_root(_log))
    # 切分类旧票带的字：投票后同一 u 另有字不同的记录、或重切过的不认（`stale_cut`，CV0 12-28）
    from .stale_cut import StaleCutVotes
    stale_votes = StaleCutVotes(book, evs, counts_as_pin, event_level, skip=pins_gone | voided_ids, feedback_root=_log_root(_log))
    stale_at: dict[str, dict] = {}
    u_conflict: dict[str, dict] = {}        # 现格号 → 票上 u 与格 u 不同的那条裁定
    superseded: set[str] = set()
    no_patch: list[str] = []
    # 库内审阅改标的新字（`stale_human_rules` 的 relabel 范围用）
    relabel_to = {e.id: str((e.payload or {}).get("char") or "") for e in evs
                  if e.kind == "glyph_audit" and (e.payload or {}).get("v") == "relabel"}
    machine_relabel = frozenset(e.id for e in evs if e.kind == "glyph_audit" and (e.payload or {}).get("v") == "relabel"
                                and (str((e.payload or {}).get("source") or "").endswith("auto_rule")
                                     or str(getattr(e, "batch", "") or "").startswith(("selfcheck-", "H-auto-"))))
    if bind:
        from .bindings import strict_enabled
        if strict_enabled():
            superseded = _superseded_events(evs, bound, pre)
    for e in evs:
        if e.id in superseded:
            continue
        if e.kind != "confirm" or e.target.unit != "cell" or not e.target.key.startswith(pre):
            continue
        # 看图结论不算人裁定字（overview#428，口径见 `events.counts_as_pin`）：混进来的话
        # seed_admit 会当人裁一票定案。
        if not counts_as_pin(e) or e.id in pins_gone or e.id in voided_ids:     # 删了的钉（pin_state removed）、u 收口作废的也不认
            continue
        p = e.payload or {}
        if by_u and p.get("v") in NOCHAR_VERDICTS and is_user_ruling(e):
            # 无字人裁（图形／非字）也按 u 绑（CV4 12-02，史記 22:83:7:9a、38:51:3:21a：用户点「认不出」的 figure 只带 u，
            # 格号变了以后按 target.key 弹旧字挂不上，旧 SJ-wiki 字照旧绑丢、格挂 human_unbound）。同 skip：之前的钉
            # （人裁或 AI 钉）作废，之后的 AI 钉压不过它；`nochar` 记下现格号，`seed_admit` 按人判的图形／非字处理。
            sk = e.target.key
            if bind:
                from .bindings import usable
                sk = usable(bound.get(e.id)) if e.id in bound else sk
            cleared.setdefault(e.target.key, e.ts)
            cleared[e.target.key] = max(cleared[e.target.key], e.ts)
            if sk is not None:
                prev = out.pop(sk, None)
                lv_of[sk] = "human"
                skip_at.pop(sk, None)
                cleared[sk] = max(cleared.get(sk, ""), e.ts)
                nochar_at[sk] = {"event": e.id, "ts": e.ts, "v": p["v"], "prev": prev, "orig": e.target.key}
                if p.get("guess"):
                    nochar_at[sk]["guess"] = p["guess"]
            continue
        if p.get("v") == "not_a_char" and event_level(e) == "ai":
            # AI 判「不对」否决（CV4 12-21）：不是人裁、不是排除名单，只让这格之前的 AI 钉／种子作废并记下来，放行闸据此退回待审。
            # 之前已有人裁钉、或同格已被人跳过／人判无字的，不理它（人裁永远优先）；之后的钉／人裁在下面主路径里照常盖掉它（pop）。
            vk = e.target.key
            if bind:
                from .bindings import usable
                vk = usable(bound.get(e.id)) if e.id in bound else vk
            if vk is None or vk in skip_at or vk in nochar_at:
                continue
            if lv_of.get(vk) == "human":
                continue
            prev = out.pop(vk, None)
            lv_of.pop(vk, None)
            seed_at.pop(vk, None)
            ai_veto_at[vk] = {"event": e.id, "ts": e.ts, "shape": p.get("shape"),
                              "why": p.get("why") or p.get("note"), "prev": prev, "orig": e.target.key}
            continue
        if p.get("v") in ("figure", "unrec"):
            # 图片格（GUJI-740）／无法识别字（unrec，12-06 拆出）：后来判成图形，先前定的字作废（图上没有这个字）
            out.pop(e.target.key, None)
            lv_of.pop(e.target.key, None)
            continue
        # `seg_defect` 带着字也算定了字（2026-09-20 用户定）：「有噪声 / 字形不完整」说的是
        # **这块图**的毛病，人同时看得出是哪个字时，那个字不该被丢——文本照样出字，
        # 缺陷照样反馈给 Step3（`gold_add` 那边本来就留着 shape，见 consumers.py）。
        # 没填字的 seg_defect 仍然只是缺陷，不在这里出现。
        if by_u and p.get("v") == "skip" and is_user_ruling(e):
            sk = e.target.key
            if bind:
                from .bindings import usable
                sk = usable(bound.get(e.id)) if e.id in bound else sk
            cleared[e.target.key] = max(cleared.get(e.target.key, ""), e.ts)
            if sk is not None:
                prev = out.pop(sk, None)
                lv_of[sk] = "human"           # 之后的 AI 钉压不过这次跳过
                nochar_at.pop(sk, None)
                cleared[sk] = max(cleared.get(sk, ""), e.ts)
                skip_at[sk] = {"event": e.id, "ts": e.ts, "prev": prev}
            continue
        if p.get("v") not in ("confirm", "seg_defect") or not p.get("shape"):
            continue
        # 撤下标记可以只到日（human_stale_20260917）或到分钟（human_stale_20260925T0712，同一天撤了又重裁时要用）；
        # 库内审阅撤库／改标留的只作废被撤刻例原来那个字（2026-11-18，`stale_human_rules`）
        _rr = rules.get(e.target.key)
        _was_void = bool(machine_relabel) and restored is not None and _voided(_rr, e.ts, _shape_forms(p["shape"]), relabel_to)
        _vr = _void_rule(_rr, e.ts, _shape_forms(p["shape"]), relabel_to, machine_relabel)
        if _vr is not None:
            if voided is not None:
                vk = e.target.key
                if bind:
                    from .bindings import usable
                    vk = usable(bound.get(e.id)) if e.id in bound else vk
                if vk is not None and (vk not in voided or e.ts >= voided[vk]["ts"]):
                    _sc = _vr[1] or {}
                    voided[vk] = {"char": str(p["shape"]), "ts": e.ts, "event": e.id,
                                  "via": ("relabel" if "event" in _sc else "evict" if "evicted" in _sc else "other"),
                                  "new": relabel_to.get(_sc.get("event") or "", "") if "event" in _sc else ""}
            continue
        # 字形字段合法性校验（2026-09-27，H 道乱码普查）：老事件里可能混进乱码
        # （UTF-8 被按 cp1252 误解码再存盘，「内」存成「å†…」，P cross 1717）——
        # 不是单字、也不是合法多码位（IDS/PUA+选择符）就跳过，只记 warning，不
        # 让它原样当"人裁字形"混进文本层，冲乱下游 `report/collate.py` 的逐位
        # 对齐（那正是 vol01 7 页崩溃的根因）。跳过不等于丢数据：机械可还原的
        # 那批走的是追加更正事件（`scripts/mojibake_census.py`），这里只挡
        # 未来/未覆盖到的意外坏数据。
        if isinstance(p.get("shape"), str):      # 老事件里的兼容汉字读出时折掉
            from ..utils.cjk_compat import fold_compat
            p = {**p, "shape": fold_compat(p["shape"])}
        if not is_legal_shape(p["shape"]):
            tag = (book, e.target.key, str(p["shape"]))
            if tag not in _WARNED_BAD_SHAPE:
                _WARNED_BAD_SHAPE.add(tag)
                _logger.warning("human_chars(%s): %s 字形字段不合法，跳过：%r",
                                book, e.target.key, p["shape"])
            continue
        key = e.target.key
        ch = str(p["shape"])
        rd = p.get("reading")
        if ch in _JYS and rd in _JYS:
            ch = rd
        if bind:
            from .bindings import usable
            key = usable(bound.get(e.id)) if e.id in bound else key
            if key is None and (bound.get(e.id) or {}).get("why") == "no_patch":
                no_patch.append(e.target.key)
            n_bound[0] += 1
            row = bound.get(e.id) or {}
            if row.get("why") in ("u_conflict", "u_unverifiable"):      # 票上的 u 不是这格的 u：这条不认，这格转待审（`bindings._u_check`）
                u_conflict[row["bound"]] = {"why": row["why"], "event": e.id, "ts": e.ts, "shape": ch,
                                            "ticket_u": row.get("ticket_u"), "cell_u": row.get("cell_u")}
            elif key is not None and row.get("u_check") == "unverified" and u_unverified is not None:
                u_unverified[key] = e.id
            if key is None:
                n_bound[1] += 1
                # 挂错格 / 切开合并 / 格没了：不采信，回待审（`lost` 记下，见 docstring）
                if lost is not None:
                    row = bound.get(e.id) or {}
                    lost[e.target.key] = {"char": ch, "status": row.get("status"),
                                          "event": e.id, "ts": e.ts}
                continue
        stale_why = stale_votes.why(e)
        if stale_why is not None:       # 切分类旧票的字过期（`stale_cut`）：不认字；没有别的钉时调用方转待审
            stale_at[key] = {"event": e.id, "ts": e.ts, "shape": ch, **stale_why}
            continue
        seed = is_seed_event(e)
        if seed and (lv_of.get(key) == "human" or key in skip_at or key in nochar_at
                     or (key in out and (lv_of.get(key) == "ai" or key not in seed_at))):
            continue                # 种子级别最低：晚到的种子不覆盖已有人裁／AI 钉（也不覆盖别的现役字）
        lv = event_level(e)
        if lv == "ai" and lv_of.get(key) == "human":
            continue            # 后写的 AI 不压人裁（`override_human`／放行批次也不压，12-23；用户批准的 AI 改字要写成 level=human）
        if (lv == "ai" and lv_of.get(key) == "seed" and str(e.batch or "").split("~", 1)[0] not in USER_CONFIRMED_AI_BATCHES
                and _variant_over_click(out.get(key), ch, canon)):
            continue            # 用户点过的字（含字卡种子）不被后来的 AI 钉改成同义异体另一形（用户 12-23：异体只按字形）
        lv_of[key] = "seed" if seed else (lv or "ai")
        if seed:
            seed_at[key] = {"event": e.id, "ts": e.ts, "char": ch}
        else:
            seed_at.pop(key, None)
        out[key] = ch
        skip_at.pop(key, None)
        nochar_at.pop(key, None)
        ai_veto_at.pop(key, None)        # 更晚的钉／人裁盖过 AI 否决
        if human_at is not None and not seed and lv_of.get(key) == "human":
            human_at[key] = {"ts": e.ts, "event": e.id}
        if restored is not None:             # 本来要被机器改标作废、现在放回的格人裁（`seed_admit_prep.restore_unsupported` 再核一道）；更晚的事件盖过就不算
            if _was_void:
                restored[key] = {"char": ch, "ts": e.ts, "event": e.id, "orig": e.target.key}
            else:
                restored.pop(key, None)
    if bind and n_bound[0] >= 20 and n_bound[1] * 2 > n_bound[0]:
        # 产物缺失（本机没有 row_segment 等、绑定表算不出现役格）会让整册人裁全判绑丢、静默返回近空：人裁保护悄悄失效（SJ 12-14 05–14 册）
        _logger.warning("human_chars(%s)：%d 条定字事件里 %d 条没绑上现格（超过一半）——多半是本机缺这册的切分产物（row_segment／cells），"
                        "不是人裁真的丢了；整册重跑前先补齐产物，别在此状态下放行", book, n_bound[0], n_bound[1])
    if lost is not None:
        # 绑丢的人裁：这格已有字、或同格（原编号／现格号）更晚有人跳过／无字人裁的，不再记丢
        for k in [k for k in lost if k in out or k in skip_at or k in nochar_at
                  or (k in cleared and str(lost[k].get("ts") or "") <= cleared[k])]:
            del lost[k]
    if skipped is not None:
        skipped.update(skip_at)
    if seeds is not None:
        seeds.update({k: v for k, v in seed_at.items() if k in out})
    if nochar is not None:
        nochar.update(nochar_at)
    if ai_veto is not None:
        ai_veto.update(ai_veto_at)
    for k, v in stale_at.items():       # 只凭后写的 AI 记录判过期的：AI 字也不出，整格待审
        if v.get("hold") and lv_of.get(k) != "human":
            out.pop(k, None)
    for k, v in u_conflict.items():
        stale_at.setdefault(k, v)
    stale_at = {k: v for k, v in stale_at.items() if k not in out and k not in skip_at and k not in nochar_at}
    if stale_cut is not None:
        stale_cut.update(stale_at)
    if stale_at:
        _logger.warning("human_chars(%s)：%d 格的切分类旧票已过期（投票后另有不同字的记录或重切过），不认票上的字：%s",
                        book, len(stale_at), ", ".join(list(stale_at)[:8]))
    miss = sorted({k for k in no_patch if k not in out})
    # 2026-11-10 用户定：默认放行，只设上限——每册 ≤ LOST_HUMAN_DEFAULT_MAX 条落空直接丢（事件不删，只是这轮没采信），
    # 记 warning；超过上限报错拦下，确认要丢再设 GUJI_ALLOW_LOST_HUMAN=1。
    if miss and not _env_on("GUJI_ALLOW_LOST_HUMAN"):
        if len(miss) > LOST_HUMAN_DEFAULT_MAX:
            raise RuntimeError(
                f"human_chars({book})：{len(miss)} 条人裁因为现格字块图拿不到（cache/ 里没有、原图也切不出）"
                f"没法认格，会被当成绑丢（超过默认放行上限 {LOST_HUMAN_DEFAULT_MAX} 条），例：{', '.join(miss[:5])}。"
                f"先 `guji source pull {book}`（或 `guji cache warm --book {book}`）再跑；确认要丢再设 GUJI_ALLOW_LOST_HUMAN=1。")
        _logger.warning("human_chars(%s)：%d 条人裁因现格字块图拿不到没法认格，按上限内默认放行，这轮不采信（事件不删）：%s",
                        book, len(miss), ", ".join(miss))
    if bind:
        RULING_POS_STATS[book] = _summarize_pos_stats(book, bound)
    res = PinTexts(out)
    res.levels = {k: v for k, v in lv_of.items() if k in out}
    return res


def evict_review_cells(book: str, log=None, follow_rename: bool = False) -> dict[str, dict]:
    """人撤库、要求这一格重新人审的格 → `{裸 id: {"char", "event", "ts"}}`（Sheldon 2026-11-09）。

    库内刻例审阅卡上点「撤库」，多半是这块图切坏了、看不出是哪个字：除了出库（`glyph_audit` 消费器）、
    作废旧人裁（`stale_verdicts.tsv`），这一格的**文本也要撤下来、重新人审**——否则下一轮 5a 还会拿库里
    别的刻例把它自动放过去。只认带 `payload.review` 的撤库事件（审阅页出的；体检卡的旧撤库不追溯）。
    同一格之后再有人裁定字的，由 `human_chars` 那条路采信，seed_admit 的闸看见 `channel=human` 就不拦。"""
    from .events import EventLog, iter_events_readonly
    _log = log or EventLog()
    try:
        evs = list(iter_events_readonly(_log))
    except FileNotFoundError:
        return {}
    pre = f"{book}:"
    from ..core.volume_alias import rename_key
    amap: dict[str, str] = {}
    if follow_rename:                       # 见 `stale_human_rules`：书层显式开才换名
        from ..core.volume_alias import alias_map
        amap = alias_map(None)
    out: dict[str, dict] = {}
    for e in sorted(evs, key=lambda e: (e.ts, e.batch, e.seq)):
        p = e.payload or {}
        if e.kind != "glyph_audit" or p.get("v") != "evict" or not p.get("review"):
            continue
        iid = str(p.get("target") or p.get("instance_id") or e.target.key)
        key = rename_key(iid[3:] if iid.startswith("v2:") else iid, amap)      # 实例号是旧册名，换成新名再比
        if key.startswith(pre):
            out[key] = {"char": p.get("char_self"), "event": e.id, "ts": e.ts}
    return out


LOST_HUMAN_DEFAULT_MAX = 20   # 每册落空人裁默认放行的上限（开书全流程 S11 口径）


def _env_on(name: str) -> bool:
    import os
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _decisions_sig(el) -> tuple:
    """单字决定落盘（`decisions/`，2026-12-12 起）的文件签名，并进缓存键：决定变了缓存就失效。"""
    from ..core.decision_rows import decision_files
    root = getattr(el, "root", None)
    if root is None:
        return ()
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in decision_files(root))


def _require_events_dir(log) -> None:
    """工作区事件日志目录不存在 → 报错，不静默当「没人裁过」（2026-10-25，殿本 vol06/10）。

    没设 `GUJI_WORKSPACE`（或 `GUJI_FEEDBACK_DIR`）时 `feedback_root()` 退回仓内 `feedback/`，
    那里没有 `events/`，`iter_all()` 照样返回空——seed_admit 于是把全部人裁当没有，整册结果作废。
    真的是一本没人裁过的新书，设 `GUJI_ALLOW_NO_EVENTS=1`。"""
    dec = getattr(log, "decisions_dir", None)
    if log.events_dir.is_dir() or (dec is not None and dec.is_dir()) or _env_on("GUJI_ALLOW_NO_EVENTS"):
        return
    raise FileNotFoundError(
        f"人裁事件目录不存在：{log.events_dir}。多半是没设 GUJI_WORKSPACE（读事件看它，不看 GUJI_DATA_HOME），"
        f"或没 `guji db pull`；新书确实没有人裁就设 GUJI_ALLOW_NO_EVENTS=1。")
