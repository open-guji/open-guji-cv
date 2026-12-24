"""4a 对位的「近形模糊配对」（`align_ref.fuzzy_replace`，2026-12-19，KX 康熙字典第 4 册 ref_gap）。

## 问题

`label_page` 用 difflib 对「载体串（每格取库／OCR 首位）」与参校文：`equal` 全收，等长 `replace`
段长 ≤3 且被 `equal` 夹住才收，**其余 replace 一律整段丢弃**（`align_label.label_page` 注释）。
刻本异体多、载体首位常错，于是出现大量「参校本这里有字，却没配给任何格」：

- 不等长 replace 块：载体 3 格、参校 1 字（左右结构被切成两格、圈内叠写数字、四库本缩略）；
- 等长但没被 equal 夹住／段长 >3 的 replace 块（`點妍䧢隅` 对 `㸃姸嘔喁`，每一对都是异体／近形）。

这些格进待审的原因是 `ref_gap`（无参校），其实参校字就在旁边，只是粒度太粗没配上。
第 4 册第 6 版：待审 835 格里 ref_gap 229，其中约 135 格参校有字却没配上。

## 做法

在 difflib 的**非 equal 区段**（相邻的 replace/insert/delete 合并成一个「缺口区」）里，按近形相似度
逐字再配一遍（加权最长公共子序列），不再要求等长：

- 缺口区要被 equal 夹住（同 `replace_len_gate`：一侧 equal ≥2 字，另一侧 ≥1 字），载体侧长度 ≤ `fuzzy_max_len`；
  页边缺口区（页末没有后续 equal、页首没有前序 equal）贴边一侧 equal ≥2 即可，参校窗口只取贴边的 len+2 字；
- 载体格 i 与参校字 r 的相似度 `sim(i, r)`（用格自己的候选，不只是首位）：
  - 1.0 参校字就是首位（本来是 equal）；
  - 0.9 参校字在该格的库／OCR 候选前 `fuzzy_topk` 名里（名次越靠后略降）；
  - 0.85 参校字与首位互为异体（`variants.are_variants`）；
  - 0.7 参校字与首位同属注册字组／形近字组或 `look_alike`；
  - 否则 0（不配）；
- 只收 `sim ≥ fuzzy_min_sim` 的配对；其余格照旧不给参校字；
- `sim ≥ fuzzy_chars_sim`（缺省 0.9，即只有参校字就在这格自己的候选里）的写进 `chars`（`align_op="replace"`，`ref_run`＝缺口区载体侧长度，`src="fuzzy"`），
  之后照常过库证据闸 `lib_gate`；更弱的只记 `ref_hint`＋`cell_ref_kind="diff"`（点校候选，不进放行链，
  守 12-10「机器字≠参校字不得盲读」）。

缺省关（`fuzzy_replace: false`），关时产物逐字节不变。只对 `witness_strategy="legacy"` 的整页 8-gram 对位页生效，
已有对位字／坐标对位字／补缺字的格一个不动。
"""
from __future__ import annotations

import functools
from dataclasses import dataclass


@dataclass
class Gap:
    """difflib 非 equal 区段合并后的缺口区：载体 `[q1,q2)`，参校窗口 `[r1,r2)`，两侧贴身 equal 长度。"""
    q1: int
    q2: int
    r1: int
    r2: int
    prev_run: int
    next_run: int


def gap_regions(ops: list[tuple]) -> list[Gap]:
    """把 `get_opcodes()` 里连续的非 equal 段合并成缺口区，并算两侧贴身 equal 的长度（页首／页末为 0）。"""
    out: list[Gap] = []
    n = len(ops)
    k = 0
    while k < n:
        if ops[k][0] == "equal":
            k += 1
            continue
        j = k
        while j + 1 < n and ops[j + 1][0] != "equal":
            j += 1
        q1, r1 = ops[k][1], ops[k][3]
        q2, r2 = ops[j][2], ops[j][4]
        prev_run = ops[k - 1][2] - ops[k - 1][1] if k > 0 else 0
        next_run = ops[j + 1][2] - ops[j + 1][1] if j + 1 < n else 0
        out.append(Gap(q1, q2, r1, r2, prev_run, next_run))
        k = j + 1
    return out


def sandwiched(g: Gap) -> bool:
    """同 `align_label.replace_len_gate` 的夹住门槛：一侧 equal ≥2，另一侧 ≥1。"""
    return max(g.prev_run, g.next_run) >= 2 and min(g.prev_run, g.next_run) >= 1


def cell_sim(cands: list[str], ref: str, topk: int = 5) -> float:
    """载体格的候选（首位在前）与参校字 `ref` 的相似度，见模块头。"""
    if not cands or not ref:
        return 0.0
    if cands[0] == ref:
        return 1.0
    for rank, c in enumerate(cands[1:topk], start=1):
        if c == ref:
            return max(0.8, 0.9 - 0.02 * (rank - 1))
    from ..variants import are_variants, look_alike
    top = cands[0]
    if are_variants(top, ref):
        return 0.85
    if _same_group(top, ref) or look_alike(top, ref):
        return 0.7
    return 0.0


def _same_group(a: str, b: str) -> bool:
    """同属注册字组（异体或形近字组登记表）；与 `align_ref._same_group_near` 同口径，这里不反向 import。"""
    from ..groups import near_registry as _nr
    from ..groups.registry import groups_of
    if {g.id for g in groups_of(a)} & {g.id for g in groups_of(b)}:
        return True
    reg = _nr.load()
    return bool({g.id for g in reg.groups_of(a)} & {g.id for g in reg.groups_of(b)})


def align_gap(qcands: list[list[str]], refs: str, topk: int = 5, min_sim: float = 0.7
              ) -> list[tuple[int, int, float]]:
    """缺口区内逐字再配（加权最长公共子序列）。返回 `[(载体下标, 参校下标, sim)]`（下标相对区段起点）。

    `qcands[i]`：第 i 格候选（首位在前）；`refs`：参校字串。相似度低于 `min_sim` 的配对不允许。
    同分时偏向较少跳格（先比总分，再比配对数）。"""
    m, n = len(qcands), len(refs)
    S = [[cell_sim(qcands[i], refs[j], topk) for j in range(n)] for i in range(m)]
    dp = [[(0.0, 0)] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            best = max(dp[i - 1][j], dp[i][j - 1])
            s = S[i - 1][j - 1]
            if s >= min_sim:
                cand = (dp[i - 1][j - 1][0] + s, dp[i - 1][j - 1][1] + 1)
                if cand > best:
                    best = cand
            dp[i][j] = best
    pairs: list[tuple[int, int, float]] = []
    i, j = m, n
    while i > 0 and j > 0:
        s = S[i - 1][j - 1]
        if s >= min_sim and dp[i][j] == (dp[i - 1][j - 1][0] + s, dp[i - 1][j - 1][1] + 1):
            pairs.append((i - 1, j - 1, s))
            i, j = i - 1, j - 1
        elif dp[i][j] == dp[i - 1][j]:
            i -= 1
        else:
            j -= 1
    pairs.reverse()
    return pairs


def fuzzy_labels(norm: list[tuple], window: str, ops: list[tuple], cands: dict[str, list[str]],
                 book: str, page: str, have: set[str], *, max_len: int = 8, topk: int = 5,
                 min_sim: float = 0.7) -> list[tuple[str, str, str, float, int]]:
    """逐缺口区近形配对。返回 `[(格 id, 参校字, 载体首位字, sim, 缺口区载体侧长度)]`。

    `norm`：`(col, slot, sub, hyp)`，与 `align_label.align_ops` 同；`cands`：格 id → 候选字（首位在前）；
    `have`：已有对位字的格 id（不动）。"""
    out: list[tuple[str, str, str, float, int]] = []
    for g in gap_regions(ops):
        if g.q2 <= g.q1 or g.r2 <= g.r1:       # 纯 insert／delete：没有可配的一边
            continue
        r1, r2 = g.r1, g.r2
        if not sandwiched(g):
            # 页边缺口区：页末（后面没有 equal）只看参校窗口开头 len+2 字，页首只看末尾 len+2 字；贴边一侧 equal ≥2；
            # 参校窗口两头多留了页外的字，不截会把页外字拖进来。配对本身仍要相似度把关。
            if g.prev_run >= 2 and g.next_run == 0:
                r2 = min(g.r2, g.r1 + (g.q2 - g.q1) + 2)
            elif g.next_run >= 2 and g.prev_run == 0:
                r1 = max(g.r1, g.r2 - (g.q2 - g.q1) - 2)
            else:
                continue
        if (g.q2 - g.q1) > max_len or (r2 - r1) > max_len + 4:
            continue
        ids = []
        qc: list[list[str]] = []
        for k in range(g.q1, g.q2):
            col, idx, sub, hyp = norm[k]
            cid = f"{book}:{page}:{col}:{idx}{sub}"
            ids.append(cid)
            c = cands.get(cid) or []
            qc.append([hyp] + [x for x in c if x != hyp])
        refs = window[r1:r2]
        for qi, ri, s in align_gap(qc, refs, topk, min_sim):
            if ids[qi] in have:
                continue
            out.append((ids[qi], refs[ri], qc[qi][0], s, g.q2 - g.q1))
    return out


#: 参校本里的缺字占位（〓□ 等）：不当字给。连着两个以上的「口」同理（语料常用口占位缺字）。
_GAP_PLACEHOLDERS = frozenset("〓□▣■◎○")


def broken_jiazhu_cols(norm: list[tuple]) -> set[int]:
    """夹注连段被一个整格（非夹注格）从中间打断的列。读序按「夹注段内先 a 后 b」排，打断后前后两段的 a／b 交错，读序就和书影不一致
    （全上古文 001:120:6，第 16 位一格夹注被切成整格：参校的 a 半列文字被填到 b 半列的格上，整段错位）。这样的列里按位置给的字不可信。"""
    cells: dict[int, list[tuple[int, bool]]] = {}
    for col, idx, sub, _h in norm:
        cells.setdefault(col, []).append((idx, bool(sub)))
    bad: set[int] = set()
    for col, cs in cells.items():
        cs.sort()
        subs = [i for i, (_, is_sub) in enumerate(cs) if is_sub]
        if subs and any(not is_sub and subs[0] < i < subs[-1] for i, (_, is_sub) in enumerate(cs)):
            bad.add(col)
    return bad


EDGE_CONF_MAX = 0.94     # 页首尾缺口：机器字库首位分达到它且≠参校字，不按位置给提示


def gap_hints(norm: list[tuple], window: str, ops: list[tuple], book: str, page: str, have: set[str], *,
              anchor_min: int = 4, max_len: int = 80, block_ends: tuple[int, ...] = (),
              conf: dict[str, float] | None = None, edge_conf_max: float = EDGE_CONF_MAX) -> list[tuple[str, str, str]]:
    """等长缺口区按位置给参校字（`align_ref.gap_hint`，2026-12-22，CV4，全上古文 001 S01）。返回 `[(格 id, 参校字, 载体字)]`。

    锚＝difflib 里长度 ≥ `anchor_min` 的 equal 段；相邻两个锚之间（中间夹的零星 equal／replace／insert／delete 都算缺口区）载体格数 ＝ 参校窗口字数，
    这一段的格与参校字一一按位置对应（读字太差、整段 replace 超 `replace_max_len` 没进对位，但两侧锚清楚、长度对得上，多半是切对了没读对）。
    缺口区碰到夹注连段被整格打断的列（`broken_jiazhu_cols`）整段不给。只给点校候选（调用方写 `ref_hint`，不进放行链）：这是位置推断，不是读字证据。已有对位字／参校提示的格不动。

    页首尾（12-24 起，CV4，朱楓林集册 2 整列读成乱字、整列对不上）：只有一侧有锚时，**页首**缺口（第一个锚之前）载体格数＝窗口里第一个锚之前的字数才给；
    **页尾**缺口（最后一个锚之后）载体格数＝窗口里最后一个锚之后、到下一个行末（参校块末）的字数才给——`block_ends` 是窗口（已去换行）里各行末的位置，
    缺省空＝没有块边界信息，页尾不给（窗口尾部带的余量是下一页的字，不能按位置往里填）。
    页首尾的位置只有一侧锚，不如两锚之间稳：`conf`（格 id → 库首位分）给了，页首尾缺口里机器字≠参校字、且库首位分 ≥ `edge_conf_max` 的格不给提示
    （机器有高把握时信机器：汉书 38:7:8:20 罕／三国志 01:14:8:7b 董／康熙 03:11:1:3 熙 原放行对、提示错位；册 2 真错放的 6 格库首位分都 ≤0.93）。"""
    anchors = [o for o in ops if o[0] == "equal" and o[2] - o[1] >= anchor_min]
    broken = broken_jiazhu_cols(norm)
    out: list[tuple[str, str, str]] = []
    spans: list[tuple[int, int, int, int, bool]] = [(a[2], b[1], a[4], b[3], False) for a, b in zip(anchors, anchors[1:])]
    if anchors:
        first, last = anchors[0], anchors[-1]
        if first[1] > 0:                                                     # 页首：第一个锚之前
            spans.append((0, first[1], 0, first[3], True))
        r_end = next((e for e in sorted(block_ends) if e > last[4]), None)     # 锚正好收在行末：尾部是下一行（版面把末列单列成一行的页）
        if r_end is not None and last[2] < len(norm):                        # 页尾：最后一个锚之后到块末
            spans.append((last[2], len(norm), last[4], r_end, True))
    for q1, q2, r1, r2, edge in spans:
        n = q2 - q1
        if n <= 0 or n > max_len or n != r2 - r1:
            continue
        if broken and any(norm[q][0] in broken for q in range(q1, q2)):      # 缺口区碰到读序被打断的夹注列：整段不给
            continue
        refs = window[r1:r2]
        for k in range(n):
            col, idx, sub, hyp = norm[q1 + k]
            cid = f"{book}:{page}:{col}:{idx}{sub}"
            rc = refs[k]
            if cid in have or rc in _GAP_PLACEHOLDERS or (rc == "口" and (refs[k - 1:k] == "口" or refs[k + 1:k + 2] == "口")):
                continue
            if edge and conf and hyp != rc and conf.get(cid, 0.0) >= edge_conf_max:
                continue
            out.append((cid, rc, hyp))
    return out


def noref_cols(norm: list[tuple], window: str, ops: list[tuple], *, anchor_min: int = 4, ratio: int = 3, min_cells: int = 4,
               col_frac: float = 0.75) -> list[int]:
    """参校本这里没有这段文字的整列（`align_ref.gap_noref`，2026-12-22，CV4，全上古文 001 署名行「烏程嚴可均校輯」）。返回列号。

    缺口区（相邻两个 ≥`anchor_min` 字的 equal 锚之间）载体格数 ≥ `min_cells`、参校窗口字数 ≤ 格数／`ratio`，说明参校本在这一段基本没有对应文字
    （署名、校者、附注等），不是读字差。一列的格有 ≥ `col_frac`（缺省 3/4，余下的多半是缺口里零星对上的字）落在这样的缺口区里，才算这一列无参照（页首尾只有单侧有锚的不算）。"""
    anchors = [o for o in ops if o[0] == "equal" and o[2] - o[1] >= anchor_min]
    inside: set[int] = set()
    for a, b in zip(anchors, anchors[1:]):
        q1, q2 = a[2], b[1]
        n, m = q2 - q1, b[3] - a[4]
        if n >= min_cells and m * ratio <= n:
            inside.update(range(q1, q2))
    by_col: dict[int, list[int]] = {}
    for i, (col, *_rest) in enumerate(norm):
        by_col.setdefault(col, []).append(i)
    return sorted(c for c, ix in by_col.items() if sum(i in inside for i in ix) >= col_frac * len(ix))


# ── 固定署名行（fixed_lines，CV4 2026-12-22）─────────────────────────────────────────────────────────────
@functools.lru_cache(maxsize=1)
def fixed_lines_table() -> tuple[str, ...]:
    """`config/dicts/fixed_lines.txt`：卷首固定文字（如全上古文每卷首的「烏程嚴可均校輯」），一行一句，`#` 注释。"""
    from ..cv_root import cv_root
    p = cv_root() / "config" / "dicts" / "fixed_lines.txt"
    if not p.exists():
        return ()
    return tuple(ln.split("\t")[0].strip() for ln in p.read_text(encoding="utf-8").splitlines()
                 if ln.strip() and not ln.startswith("#"))


def fixed_line_cells(slots, have: set, book: str, page: int, lines, *, min_same: int = 4):
    """列首读字与某句固定文字对得上 ≥`min_same` 个、且对上的格一个对位字都没有 → [(格号, 固定文字该位的字, 读字)]。

    `slots`＝`slots_from_evidence` 的 (列, slot, sub, 读字)；只看正文整格（sub 空），按 slot 序取列首 len(句)+2 格，
    与固定文字做 difflib 序列对齐（不是按位置硬对）：equal 段的格、以及两侧各只有 1 字的 replace 段（读错一字，如烏读鳥）写对位字；
    少一格（读不出／漏切）后面的格不错位、多一格（多切）多出的格不写、句中长度不等的 replace 段整段弃权（句尾一段例外：句尾几个字读错、后面又跟着本句之外的正文格时，前几格按位置对上）。纯函数。"""
    import difflib
    cols: dict[int, list] = {}
    for col, slot, sub, ch in slots:
        if not sub:
            cols.setdefault(col, []).append((slot, ch))
    out = []
    for col, cells in cols.items():
        cells.sort()
        for ph in lines:
            n = len(ph)
            if min_same <= 0 or min_same > n or len(cells) < min_same:
                continue
            head = cells[: n + 2]
            sm = difflib.SequenceMatcher(None, "".join(ch for _, ch in head), ph, autojunk=False)
            pairs = []
            same = 0
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag == "equal":
                    same += i2 - i1
                    pairs += [(i1 + k, j1 + k) for k in range(i2 - i1)]
                elif tag == "replace" and i2 - i1 == 1 and j2 - j1 == 1:
                    pairs.append((i1, j1))
                elif tag == "replace" and j2 == n and i2 - i1 > j2 - j1 and i1 + (j2 - j1) <= n:
                    # 句尾那段：句子最后几个字读错、后面又跟着正文格（多取的 2 格）→ 前 j2-j1 格按位置对上，后面的格不属于这句
                    pairs += [(i1 + k, j1 + k) for k in range(j2 - j1)]
            if same < min_same:
                continue
            got = [(f"{book}:{page}:{col}:{head[i][0]}", ph[j], head[i][1]) for i, j in pairs]
            if any(g[0] in have for g in got):
                continue
            out += got
            break
    return out
