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
"""
from __future__ import annotations

import bisect
import difflib
from collections import Counter
from functools import lru_cache

from ..core.workspace import corpus_path  # noqa: F401  (同族模块的路径约定)
from ..products.kinds.recog import AlignRec
from ..utils.cjk_compat import fold_compat

PLACEHOLDERS = frozenset("〓□▣■◎○")
#: `cell_ref_kind` 取值。
KINDS = ("blank", "missing", "diff", "none")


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
    s = i.split(":")[3]
    return int(s[:-1] if s[-1:] in ("a", "b") else s)


def _sub(i: str) -> str | None:
    s = i.split(":")[3]
    return s[-1] if s[-1:] in ("a", "b") else None


def locate_leaf(p, book: str, page: int, pin, query: str, index) -> tuple[int, int] | None:
    """页钉位优先，否则常规 8-gram 偏移 → 半叶行区间。"""
    lines, starts = _table(p.corpus)
    if not lines:
        return None
    if pin:
        return _leaf_bounds(lines, pin[1])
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
