"""4a 页级补位（`AlignRefParams.page_fill` / `title_whole_match`，2026-12-10，CV4，全唐文 044–120 无参校格）。

背景：全唐文 044–120 册 1,224 格「无参校、单证据」里 54% 参校本其实有字——坐标对位整列退回（格数少于整理本字数、
与现役对位冲突、错位），现役 8-gram 对位又被采信闸挡掉，字没接上；另一批是册配置声明「无参照」的目录／篇题页，
参校本卷内篇题处原样有这些字。

做法（只补「参校字」这一路文本证据，不新开放行口子）：
- `page_fill`：本页已有定位（页钉位，或常规 8-gram 锚到的偏移）时，取该半叶前后几行逐列本，对「文本对位与坐标对位都没给字」的格
  所在的列，在这几行里按整列 difflib 相似度挑最像的一行（命中率 ≥ `fill_min_ratio`、领先第二名 ≥ `fill_margin`；
  按列序的预期行加一点先验），沿 opcode 补字。采信闸同 `label_page`：equal 全收；等长 replace 段长 ≤ `replace_max_len` 且被 equal 夹住才收；
  参校本在这一位是 〓／□ 记 `blank`、载体多出的字（参校脱字）记 `missing`，都不补字。
- `title_whole_match`：只对册配置声明 `none` 的目录／篇题页：整列载体串 4-gram 在整个语料里找行，命中率 ≥ `title_min_ratio` 且唯一才收，
  同一套采信闸。补回后本页 `anchored=True`、`anchor_via="title_whole"`，`ref_kind` 仍是 `none`（册配置说的话不改）。
补回的字写进 `chars`（`AlignRec.src` 标来源），下游照旧当文本对位读：**不单独构成放行**，要走原来的放行链与护栏；
`cell_ref_kind` 另出一张格级成因表 `{格: blank|missing|diff|none}`（页级 `ref_kind` 早已是「本页参照形态」，不能复用）。
已有文本对位／坐标对位给过字的格一个不动。
- `page_fill: 2` 整半叶文字流（2026-12-17，GUJI-794，CV2 原型 `ai-team domain/CV/A22/全唐文重对位-2026-12-16/`）：
  全唐文对位类待审里，坐标整列退回的列多半是整理本分行与书影不一致（列里 22 格、整理本那行 23 字，或一列跨两行），
  按列挑行配不上。改为不看分行：本页全部格按阅读顺序（列序；夹注一段先 a 后 b）连成机器串，半叶（前后各 `fill_line_pad` 行）
  逐列本连成参校串，做半全局对齐（参校串两头多出的字不罚；等字 +2、参校为 〓／□ +0.3、不等 −1、缺位 −1）。
  整半叶严格相同的格数不到半叶参校字数（不含 〓／□）一半，整页不认（多半没定对半叶）；
  只给缺参校字的格出结果，且要求前后各 `flow_window` 格里机器字＝参校字至少 `flow_min_same` 格（对位本身可信）：
  等字 → `chars`（`src=page_flow`）；不等 → `ref_hint`＋`diff`（调用方按 replace 处理）；参校 〓／□ → `blank`；机器格对到缺位 → `missing`。
"""
from __future__ import annotations

import bisect
import difflib
from collections import Counter
from functools import lru_cache

from ..core.table_cols import is_table_col
from ..core.workspace import corpus_path  # noqa: F401  (同族模块的路径约定)
from ..products.kinds.recog import AlignRec
from ..utils.cjk_compat import fold_compat

PLACEHOLDERS = frozenset("〓□▣■◎○")
#: `cell_ref_kind` 取值。
KINDS = ("blank", "missing", "diff", "none", "gap")


@lru_cache(maxsize=2)
def _table(corpus: str):
    """语料行表与按 `fold_compat` 后汉字数累计的行起点（与 `_corpus_text` 同一把尺子）。"""
    from .align_ref_coord import GRID_HEADER, ref_lines
    from ..utils.han_ranges import NON_HAN_RE
    from pathlib import Path
    lines, _ = ref_lines(corpus)
    starts: list[int] = []
    n = 0
    for raw in Path(corpus).read_text(encoding="utf-8").splitlines():
        if raw.startswith(GRID_HEADER) or raw.startswith("#"):
            continue
        starts.append(n)
        n += len(NON_HAN_RE.sub("", fold_compat(raw)))
    # 行表（RefLine）与非头行一一对应；对不上就不用偏移定位（只剩页钉位）
    return lines, (starts if len(starts) == len(lines) else None)


@lru_cache(maxsize=2)
def _short_lines(corpus: str) -> dict[str, tuple[int, ...]]:
    """≤3 字的整行（折兼容后）→ 行下标。"""
    lines, _ = _table(corpus)
    out: dict[str, list[int]] = {}
    for ln in lines:
        t = _fold(ln.text)
        if 2 <= len(t) <= 3:
            out.setdefault(t, []).append(ln.idx)
    return {k: tuple(v) for k, v in out.items()}


def _leaf_bounds(lines, i: int) -> tuple[int, int]:
    """第 i 行所在半叶的 [起, 止)。"""
    a = i
    while a > 0 and not lines[a].leaf_start:
        a -= 1
    b = i + 1
    while b < len(lines) and not lines[b].leaf_start:
        b += 1
    return a, b


def _by_col(slots) -> dict[int, list[tuple[int, str, str, str]]]:
    out: dict[int, list] = {}
    for col, slot, sub, ch in slots:
        if is_table_col(col):
            continue
        out.setdefault(col, []).append((col, slot, sub, ch))
    return out


def _rid(book: str, page: int, col: int, slot: int, sub: str) -> str:
    return f"{book}:{page}:{col}:{slot}{sub or ''}"


def _fold(s: str) -> str:
    return fold_compat(s)


def _walk(M: str, ids: list[str], line_text: str, want: set[str], max_run: int):
    """载体串 M 对一行 → ([AlignRec 草稿(id, 参校字, op, run)], {id: kind})。只出 `want` 里的格。"""
    ref = line_text
    refc = _fold(ref)
    if len(refc) != len(ref):
        ref = refc
    sm = difflib.SequenceMatcher(None, _fold(M), refc, autojunk=False)
    ops = sm.get_opcodes()
    recs: list[tuple[str, str, str, int]] = []
    kinds: dict[str, str] = {}
    for k, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag == "equal":
            for d in range(i2 - i1):
                if ids[i1 + d] in want:
                    recs.append((ids[i1 + d], ref[j1 + d], "equal", i2 - i1))
            continue
        before = k == 0 or ops[k - 1][0] == "equal"
        after = k + 1 == len(ops) or ops[k + 1][0] == "equal"
        edge = k == 0 or k + 1 == len(ops)
        if not ((before and after) or (edge and (before or after))):
            continue
        if tag == "replace" and (i2 - i1) == (j2 - j1) and (i2 - i1) <= max_run:
            for d in range(i2 - i1):
                cid, rc = ids[i1 + d], ref[j1 + d]
                if cid not in want:
                    continue
                if rc in PLACEHOLDERS:
                    kinds[cid] = "blank"
                else:
                    recs.append((cid, rc, "replace", i2 - i1))
                    kinds[cid] = "diff"
        elif tag == "delete" and (i2 - i1) <= max_run:
            for d in range(i2 - i1):
                if ids[i1 + d] in want:
                    kinds[ids[i1 + d]] = "missing"
    return recs, kinds


def fill_columns(ar, book: str, page: int, slots, p, *, lo_hi: tuple[int, int] | None) -> tuple[list[AlignRec], dict[str, str]]:
    """`page_fill`：在 `lo_hi`（半叶行区间）里给缺参校字的列挑行补字。返回 (新 AlignRec, {格: kind})。"""
    lines, _ = _table(p.corpus)
    if not lines or lo_hi is None:
        return [], {}
    have = {c.id for c in ar.chars} | {c.id for c in ar.coord}
    lo, hi = lo_hi
    lo, hi = max(0, lo - p.fill_line_pad), min(len(lines), hi + p.fill_line_pad)
    out: list[AlignRec] = []
    kinds: dict[str, str] = {}
    taken: dict[int, tuple[float, int]] = {}      # 行 → (相似度, 列)：一行只给一列
    pend: list[tuple[int, float, list[AlignRec], dict[str, str]]] = []
    base = lo_hi[0]
    for col, cs in sorted(_by_col(slots).items()):
        ids = [_rid(book, page, c, s, sb) for c, s, sb, _ in cs]
        want = {i for i in ids if i not in have}
        if len(want) < p.fill_min_gap:
            continue
        M = "".join(ch for *_, ch in cs)
        if len(M) < 4:
            continue
        mf = _fold(M)
        scored = []
        for li in range(lo, hi):
            t = lines[li].text
            if not t:
                continue
            r = difflib.SequenceMatcher(None, mf, _fold(t), autojunk=False).ratio()
            if li == base + col - 1:
                r += p.fill_prior
            scored.append((r, li))
        if not scored:
            continue
        scored = _dedupe(scored, lines)
        r0, li0 = scored[0]
        r1 = scored[1][0] if len(scored) > 1 else 0.0
        if r0 < p.fill_min_ratio or r0 - r1 < p.fill_margin:
            continue
        recs, kd = _walk(M, ids, lines[li0].text, want, p.replace_max_len)
        pend.append((li0, r0, [AlignRec(id=i, col=int(i.split(":")[2]), slot=_slot(i), sub=_sub(i), align_char=c, align_op=o,
                                         ref_run=r, src="page_fill") for i, c, o, r in recs], kd))
    for li0, r0, recs, kd in sorted(pend, key=lambda x: -x[1]):
        if li0 in taken:
            continue
        taken[li0] = (r0, 0)
        out += recs
        kinds.update(kd)
    return out, kinds


def _dedupe(scored, lines):
    """按相似度降序，同一行文字（折兼容后）只留第一个：重复出现的篇题、套语整行相同，补出来的字也相同，不算「有歧义」。"""
    seen, out = set(), []
    for r, li in sorted(scored, reverse=True):
        t = _fold(lines[li].text)
        if t in seen:
            continue
        seen.add(t)
        out.append((r, li))
    return out


def _slot(i: str) -> int:
    from .align_ref_coord import cell_slot_sub
    return cell_slot_sub(i)[0]


def _sub(i: str) -> str | None:
    from .align_ref_coord import cell_slot_sub
    return cell_slot_sub(i)[1] or None


def _pin_row_offset(p, book: str, page: int) -> int:
    from .align_ref import page_pin_row_offset
    return page_pin_row_offset(p, book, page)


def locate_leaf(p, book: str, page: int, pin, query: str, index) -> tuple[int, int] | None:
    """页钉位优先，否则常规 8-gram 偏移 → 半叶行区间。"""
    lines, starts = _table(p.corpus)
    if not lines:
        return None
    if pin:
        a, b = _leaf_bounds(lines, pin[1])
        k = _pin_row_offset(p, book, page)          # 钉位 row_offset：半叶行区间整体挪 k 行
        return (max(0, a + k), max(0, b + k)) if k else (a, b)
    if starts is None:
        return None
    from ..clustering.align_eval import anchor_page
    off = anchor_page(query, index)
    if off is None:
        return None
    i = max(0, bisect.bisect_right(starts, off) - 1)
    return _leaf_bounds(lines, i)


def fill_titles(ar, book: str, page: int, slots, p) -> tuple[list[AlignRec], dict[str, str]]:
    """`title_whole_match`：声明 none 的目录／篇题页，整列载体串在整个语料里找行。"""
    lines, starts = _table(p.corpus)
    if not lines or starts is None:
        return [], {}
    from .align_ref import _corpus_text
    text = _corpus_text(p.corpus)
    have = {c.id for c in ar.chars}
    out: list[AlignRec] = []
    kinds: dict[str, str] = {}
    for col, cs in sorted(_by_col(slots).items()):
        M = "".join(ch for *_, ch in cs)
        if len(M) < 2:
            continue
        ids = [_rid(book, page, c, s, sb) for c, s, sb, _ in cs]
        want = {i for i in ids if i not in have}
        if not want:
            continue
        mf = _fold(M)
        if len(M) < p.title_min_len:
            # 人名、短题：4-gram 投不了票，只收整行与载体串逐字相同的（语料里这样的行不多于 title_max_hits 行）
            hit = _short_lines(p.corpus).get(mf, ())
            if hit and len(hit) <= p.title_max_hits:
                recs, kd = _walk(M, ids, lines[hit[0]].text, want, p.replace_max_len)
                out += [AlignRec(id=i, col=int(i.split(":")[2]), slot=_slot(i), sub=_sub(i), align_char=c, align_op=o,
                                 ref_run=r, src="title_whole") for i, c, o, r in recs]
                kinds.update(kd)
            continue
        votes: Counter[int] = Counter()
        for k in range(0, len(mf) - 3, 2):
            g, pos, hits = mf[k:k + 4], text.find(mf[k:k + 4]), []
            while pos >= 0 and len(hits) <= p.title_max_hits:
                hits.append(pos)
                pos = text.find(g, pos + 1)
            if hits and len(hits) <= p.title_max_hits:
                for h in hits:
                    votes[max(0, bisect.bisect_right(starts, h) - 1)] += 1
        if not votes:
            continue
        cand = [li for li, _ in votes.most_common(6)]
        scored = _dedupe([(difflib.SequenceMatcher(None, mf, _fold(lines[li].text), autojunk=False).ratio(), li) for li in cand], lines)
        r0, li0 = scored[0]
        if r0 < p.title_min_ratio or (len(scored) > 1 and r0 - scored[1][0] < p.fill_margin):
            continue
        recs, kd = _walk(M, ids, lines[li0].text, want, p.replace_max_len)
        out += [AlignRec(id=i, col=int(i.split(":")[2]), slot=_slot(i), sub=_sub(i), align_char=c, align_op=o,
                         ref_run=r, src="title_whole") for i, c, o, r in recs]
        kinds.update(kd)
    return out, kinds


FLOW_MATCH, FLOW_HOLE, FLOW_MISS, FLOW_GAP = 2.0, 0.3, -1.0, -1.0


def _reading_order(slots) -> list[tuple[int, int, str, str]]:
    """slots → 阅读顺序：列号升序，列内格位升序，连着的夹注半格先 a 后 b（同 `RefLine.text` 的小注次序）。"""
    out: list = []
    for _col, cs in sorted(_by_col(slots).items()):
        cs = sorted(cs, key=lambda t: (t[1], t[2] or ""))
        i = 0
        while i < len(cs):
            if cs[i][2]:
                j = i
                while j < len(cs) and cs[j][2]:
                    j += 1
                run = cs[i:j]
                out += [t for t in run if t[2] == "a"] + [t for t in run if t[2] != "a"]
                i = j
            else:
                out.append(cs[i])
                i += 1
    return out


def flow_align(a: str, b: str) -> list[int | None]:
    """机器串 a 对参校串 b 的半全局对齐（b 两头的多余字不罚）→ 每个 a[i] 配到的 b 下标，配到缺位为 None。"""
    n, m = len(a), len(b)
    if not n:
        return []
    prev = [0.0] * (m + 1)                     # 第 0 行：b 前缀免罚
    back = [bytearray(m + 1) for _ in range(n + 1)]   # 0 对角，1 a 对缺位（上），2 b 跳过（左）
    for j in range(1, m + 1):
        back[0][j] = 2
    for i in range(1, n + 1):
        ca = a[i - 1]
        cur = [0.0] * (m + 1)
        cur[0] = prev[0] + FLOW_GAP
        bi = back[i]
        bi[0] = 1
        for j in range(1, m + 1):
            cb = b[j - 1]
            s = FLOW_MATCH if ca == cb else (FLOW_HOLE if cb in PLACEHOLDERS else FLOW_MISS)
            best, t = prev[j - 1] + s, 0
            up = prev[j] + FLOW_GAP
            if up > best:
                best, t = up, 1
            left = cur[j - 1] + (0.0 if i == n else FLOW_GAP)    # 末行：b 后缀免罚
            if left > best:
                best, t = left, 2
            cur[j], bi[j] = best, t
        prev = cur
    res: list[int | None] = [None] * n
    i, j = n, m
    while i > 0:
        t = back[i][j] if j > 0 else 1
        if t == 0:
            res[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif t == 1:
            i -= 1
        else:
            j -= 1
    return res


def fill_flow(ar, book: str, page: int, slots, p, *, lo_hi: tuple[int, int] | None) -> tuple[list[AlignRec], dict[str, str]]:
    """`page_fill: 2`：整半叶文字流对位补缺参校字的格。返回 (新 AlignRec, {格: kind})；不等的字以 replace 出（调用方转 ref_hint）。"""
    lines, _ = _table(p.corpus)
    if not lines or lo_hi is None:
        return [], {}
    have = {c.id for c in ar.chars} | {c.id for c in ar.coord}
    seq = _reading_order(slots)
    ids = [_rid(book, page, c, s, sb) for c, s, sb, _ in seq]
    want = [k for k, i in enumerate(ids) if i not in have]
    if len(want) < p.fill_min_gap:
        return [], {}
    lo, hi = lo_hi
    lo, hi = max(0, lo - p.fill_line_pad), min(len(lines), hi + p.fill_line_pad)
    # 逐列本里偶有半角拉丁字母（089:39:9:22 的 z，CV2 A/B 12-16），不是字位，不进参校串
    ref = "".join(ch for li in range(lo, hi) for ch in _fold(lines[li].text) if not ch.isascii())
    mach = _fold("".join(ch for *_, ch in seq))
    if not ref or len(mach) != len(seq):
        return [], {}
    al = flow_align(mach, ref)
    same = [j is not None and mach[k] == ref[j] for k, j in enumerate(al)]
    n_leaf = sum(1 for li in range(*lo_hi) for ch in _fold(lines[li].text) if ch not in PLACEHOLDERS and not ch.isascii())
    if sum(same) * 2 < n_leaf:
        return [], {}
    w = max(1, p.flow_window)
    out: list[AlignRec] = []
    kinds: dict[str, str] = {}
    for k in want:
        if sum(same[q] for q in range(max(0, k - w), min(len(seq), k + w + 1)) if q != k) < p.flow_min_same:
            continue
        cid, j = ids[k], al[k]
        if j is None:
            kinds[cid] = "missing"
            continue
        rc = ref[j]
        if rc in PLACEHOLDERS:
            kinds[cid] = "blank"
            continue
        op = "equal" if rc == mach[k] else "replace"
        if op == "replace":
            kinds[cid] = "diff"
        out.append(AlignRec(id=cid, col=int(cid.split(":")[2]), slot=_slot(cid), sub=_sub(cid),
                            align_char=rc, align_op=op, ref_run=1, src="page_flow"))
    return out, kinds


def _is_pua(ch: str) -> bool:
    o = ord(ch)
    return 0xE000 <= o <= 0xF8FF or 0xF0000 <= o <= 0x10FFFF


@lru_cache(maxsize=8)
def _wit_index_ex(wit_text: str, gram: int, fold_variants: bool):
    from ..clustering.align_eval import build_ngram_index
    from .align_ref import _variant_fold_map
    vmap = _variant_fold_map() if fold_variants else None
    return build_ngram_index(wit_text, gram, variant_map=vmap)


def _wit_anchor_args(p, wit):
    """把 `AlignRefParams` 的锚定放宽/异体/退级参数透传给补缺证人；全默认时走原有 `wit.index`。"""
    pr = getattr(p, "anchor_pool_radius", 0) or None
    fv = bool(getattr(p, "anchor_fold_variants", False))
    fg = int(getattr(p, "anchor_fallback_gram", 0) or 0)
    mvf = getattr(p, "anchor_min_vote_frac", 0.0) or None
    md = getattr(p, "anchor_min_dominance", 0.0) or None
    if not (pr or fv or fg or mvf or md):
        return wit.index, {}
    from ..clustering.align_eval import GRAM
    from .align_ref import _variant_fold_map
    idx = _wit_index_ex(wit.text, GRAM, fv) if fv else wit.index
    kw: dict = {
        "pool_radius": pr,
        "min_vote_frac": mvf,
        "min_dominance": md,
        "variant_map": _variant_fold_map() if fv else None,
    }
    if fg > 0 and fg != GRAM:
        kw["fallback_grams"] = (fg,)
        kw["fallback_indexes"] = {fg: _wit_index_ex(wit.text, fg, fv)}
    return idx, kw


def fill_witness(ar, book: str, page: int, slots, p, witnesses) -> tuple[list[AlignRec], dict[str, str]]:
    """`page_fill: 3`：补缺本（`use: fill`，形态 text）按页读法补「主参校本没给字」的格（KX 第 3 册 ref_gap，2026-12-17）。

    背景：康熙字典第 3 册 ref_gap 107 格里夹注殿本异体字形占 58 格——主参校本（四库本，抄本）把异体字形写成通行字或省略，
    对位里这一位是 delete／被采信闸挡掉；同文书局光盘版保留了这些字形，抽看 38 格和图相符。做法：
    本页格按阅读顺序（夹注先 a 后 b）连成串，在补缺本上 8-gram 锚定后 difflib（归一层，同 `clustering.witness_cells`），
    只对 `ar.chars`／`ar.coord` 里没有字的格取补缺本读法；邻格（前后各 `flow_window`）里机器字＝补缺本字至少 `flow_min_same` 格才认
    （对位本身可信），读法与机器字不等的还要左右紧邻两格都相同（孤立的不一致才像异体字形，成串的多半是错位）；补缺本读到私用码或缺字占位（〓□▣…）的位不补。多份补缺本按配置顺序，第一份给出实字的为准（前一份只是占位/私用码时不阻挡后一份补齐）。
    输出口径同 `fill_flow`：等字 → `AlignRec`（`src=page_fill:<label>`），不等 → `replace`（调用方转 `ref_hint`），不进放行。"""
    from ..clustering.variants import VariantMap
    from ..clustering.witness_cells import witness_readings
    seq = _reading_order(slots)
    ids = [_rid(book, page, c, s, sb) for c, s, sb, _ in seq]
    have = {c.id for c in ar.chars} | {c.id for c in ar.coord}
    want = [k for k, i in enumerate(ids) if i not in have]
    if len(want) < p.fill_min_gap:
        return [], {}
    mach = [ch for *_, ch in seq]
    w = max(1, p.flow_window)
    vm = VariantMap.load()
    out: list[AlignRec] = []
    kinds: dict[str, str] = {}
    done: set[int] = set()
    for wit in witnesses:
        widx, wkw = _wit_anchor_args(p, wit)
        rd = witness_readings(list(zip(ids, mach)), wit.text, widx, normalize=vm.normalize_text, **wkw)
        if not rd:
            continue
        same = [rd.get(i) == mach[k] for k, i in enumerate(ids)]
        for k in want:
            if k in done:
                continue
            cid = ids[k]
            rc = rd.get(cid)
            if rc is None:
                continue
            if sum(same[q] for q in range(max(0, k - w), min(len(seq), k + w + 1)) if q != k) < p.flow_min_same:
                continue
            if rc != mach[k] and not ((k == 0 or same[k - 1]) and (k == len(seq) - 1 or same[k + 1])):
                continue        # 不等的读法要被相同格贴身夹住（同采信闸对 replace 的口径）；字头、圈内字这类孤立格补缺本读法多半是错位
            if rc in PLACEHOLDERS or _is_pua(rc):
                kinds.setdefault(cid, "blank")
                continue        # 前一份证人只是占位/私用码时不标 done，让下一份证人有机会补出实字
            done.add(k)
            op = "equal" if rc == mach[k] else "replace"
            if op == "replace":
                kinds[cid] = "diff"
            else:
                kinds.pop(cid, None)
            out.append(AlignRec(id=cid, col=int(cid.split(":")[2]), slot=_slot(cid), sub=_sub(cid),
                                align_char=rc, align_op=op, ref_run=1, src=f"page_fill:{getattr(wit, 'label', '') or wit.name}"))
    return out, kinds


def second_opinion(ar, book: str, page: int, slots, p, witnesses) -> dict[str, tuple[str, str, int, int]]:
    """`page_fill: 3` + `fill_second_opinion`（GUJI-797，KX 第 3 册，2026-12-20）：主参校本**有字**的格，补缺本读法与它不同时给第二意见。

    背景：第 3 册人裁过的 1420 格里主参校本字≠人裁字的 217 格，维基文库补缺本读法＝人裁字 106 格（49%）、光盘版 78 格（36%），
    这类格主参校本有字（`replace`），不归 `fill_witness`（只管「没给字」的格）管。
    做法：同 `fill_witness`——本页格按阅读顺序连成串、补缺本上 8-gram 锚定后 difflib；邻格（前后各 `flow_window`）里机器字＝补缺本字至少
    `flow_min_same` 格才认；补缺本字≠机器字的还要左右紧邻两格相同（孤立不一致才像异体字形）；读到私用码／缺字占位的位不给。
    只对 `ar.chars`／`ar.coord` 里已有主参校本字（且不是缺字占位、不是本补缺本自己补的 `page_fill:*`）、补缺本读法**字面不同**的格出
    `{格 id: (补缺本字, label, 邻格相同数, 邻格数)}`。**只作候选（调用方写 `ar.ref_fill`）**：不动 `chars`／`coord`／`ref_hint`／`cell_ref_kind`，
    准入不读 `ref_fill`，所以放行集合不变。多份补缺本按配置顺序，第一份给出实字的为准。"""
    from ..clustering.variants import VariantMap
    from ..clustering.witness_cells import witness_readings
    seq = _reading_order(slots)
    ids = [_rid(book, page, c, s, sb) for c, s, sb, _ in seq]
    main: dict[str, str] = {}
    for c in ar.chars:
        if c.align_char and not str(c.src or "").startswith("page_fill"):
            main[c.id] = c.align_char
    for c in ar.coord:
        if c.ref_char and c.id not in main:
            main[c.id] = c.ref_char
    want = [k for k, i in enumerate(ids) if i in main and main[i] not in PLACEHOLDERS and not _is_pua(main[i])]
    if not want:
        return {}
    mach = [ch for *_, ch in seq]
    w = max(1, p.flow_window)
    vm = VariantMap.load()
    out: dict[str, tuple[str, str, int, int]] = {}
    for wit in witnesses:
        widx, wkw = _wit_anchor_args(p, wit)
        rd = witness_readings(list(zip(ids, mach)), wit.text, widx, normalize=vm.normalize_text, **wkw)
        if not rd:
            continue
        same = [rd.get(i) == mach[k] for k, i in enumerate(ids)]
        label = getattr(wit, "label", "") or wit.name
        for k in want:
            cid = ids[k]
            if cid in out:
                continue
            rc = rd.get(cid)
            if rc is None:
                continue
            near = [q for q in range(max(0, k - w), min(len(seq), k + w + 1)) if q != k]
            n_same = sum(same[q] for q in near)
            if n_same < p.flow_min_same:
                continue
            if rc != mach[k] and not ((k == 0 or same[k - 1]) and (k == len(seq) - 1 or same[k + 1])):
                continue
            if rc in PLACEHOLDERS or _is_pua(rc):
                continue        # 前一份证人是占位/私用码时不占用，让后一份证人继续给第二意见
            if rc == main[cid]:
                out[cid] = ("", label, 0, 0)       # 与主参校本一致：没有第二意见，也不让后面的补缺本越位
                continue
            out[cid] = (rc, label, n_same, len(near))
    return {k: v for k, v in out.items() if v[0]}
