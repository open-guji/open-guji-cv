"""Step5-d 按坐标对位（`align: coord`，2026-09-28，D 道 overview#195）。

## 为什么要有这一路

`align_ref` 的现役对位是「整页定字串 8-gram 锚定 + `difflib`」：拿**认出来的字**去
对整理本。整页认字烂掉的地方——用户点名的 vol03 p3，一枚大印章压住半页，背景满是
噪点——锚定串全是错字，整页锚不上，那一块的格就一个整理本字都拿不到，人裁只能对着
噪点一格一格猜。

四庫總目的整理本（光盘版 `zongmu_wenyuange_wikisource.txt`，以及 P 道正在导的
daizhige 逐列本）是**逐行分开**的：一行 = 刻本一列，版式 21 格/列。所以只要
①知道这一列对的是整理本哪一行、②Step3 切出来的格与这一行的字数对得上，就可以
**按位置**把整理本的字一格一格配上去，不依赖这一格认得出认不出。

## 算法

1. **行表**：整理本逐行解析成「单元」序列——正文一字一单元；`<…>` 双行小注按
   阅读顺序切成右行 a（前一半，向上取整）/左行 b（后一半），每一行（a,b）是一个
   单元，与 Step3 的夹注格 `slot a/b` 同构。标点、空白丢掉。
2. **定窗**：先用现役 8-gram 投票（`_raw_vote_clusters`，不设票数下限）找页在语料
   里的大致位置；一票都没有就退到 4-gram 直接在语料里 `find`（只在锚不上的少数
   页走，4-gram 在全文里 `find` 几十次，毫秒级）。偏移换算成行号，前后各留十几行。
3. **页内列→行**：窗内每一行与每一列的锚定载体（`slots_from_evidence` 同一口径）
   算字对（bigram）重合数，按「第 i 个非空列 ↔ 第 d+i 行」对整页投 d。最高票要
   ≥ `COORD_MIN_PAGE_VOTES`、且压过次高票 1.5 倍，才认这一页的列行对应。
4. **列内按坐标配字**：这一列的格按阅读顺序排成单元（正文格一单元、同一 slot 的
   夹注 a/b 合一单元），**几何行号** `g = 格中心 y / period + 0.5`（1 起）。在格序列
   里找一段**长度正好等于该行单元数、类型逐个对得上**（正文↔正文、夹注↔夹注）的连续
   格，要求这段格的几何行号逐格递增 1（残差 ≤ `COORD_MAX_RESID` 行），段外多出来的
   格（印章/污点切出来的假格）几何上必须落在这段文字的**范围之外**——它们对的是
   整理本的空格位，记 `ref_char=""`。满足的段不止一个时（假格与字格混在一起），
   用载体字与整理本字的吻合数挑，最高者要比次高者多 ≥1，否则判「有歧义」退回。
5. **格数对不上的列退回现有锚定**（`coord_fallback` 记原因），本路不给任何字。

几何上逐格配位只用格的位置；载体字只用来 (a) 定页在语料里的位置 (b) 在几个几何上
都成立的配法里挑一个。所以印章把字压得认不出时，只要这一列有两三个字认得出、
或者这一列根本没有假格，就能配上。

## 换源：daizhige 逐列本（同日，P 道 `siku_daizhige.txt`）

逐列本带 `#@` 半叶头、全角空格格位、`<右|左>` 小注、空列留行，于是：列→行按列号（不按
非空列序号）、页首只能落在半叶头；列内按**格位**配（run 之间的空格位也算，假格可以落在
空格位上）；几何上多解时用同页唯一解列量出的「格位→行号」偏移来分。`〓`（没码表的 PUA）
照记，下游当「有字、不知道是哪个」。

vol03 104 页实测（`cloud-20260927-4e2e0b7-iron` 快照）：

| 源 | 坐标对位列 | 退回列 | 与现役对位不一致 |
|---|---|---|---|
| 光盘版 | 856 / 891 | 35（其中「分行错一位」14） | 0 |
| daizhige | **876 / 900** | 24（分行错一位 1） | 0 |

两条同日加的闸：**斜率**——只拟偏移时 21 格长列会因 Step3 period 差 2~3% 在末端漂出半行
（daizhige 源 21 列正文因此退回），改成字位 ≥5 就拟 `g = a·格位 + b`、a∈[0.9, 1.1]；
**错位闸**——挪一格后载体吻合 ≥2 且高于原配法就退回（vol01 p102 列6 职名页：Step3 把
「文」切成两格、「官」又刚好漏切，格数对上、整列错一位，页锚不上没有现役对位可比）。
vol01（卷首，职名/目录多）daizhige 源 1,752 列里坐标对位 1,286、退回 466，退回的绝大多数是
职名/目录的分散排版（行 5~16 字对不上几何），P 道提醒的「卷首二职名页退回锚定」由几何闸
自然兑现；对位独有的 200 格（去 `〓`）抽 30 看图 29 对，1 格是版本异文（刻「各」、daizhige「名」）。

## 与现役对位的关系

**不改现役 `chars`**（8-gram + difflib 的结果逐字节不变），坐标对位另记在
`PageAlignRef.coord`。下游只有三处读它：
- `seed_admit` 的 `occluded`（印章污损）格：默认字取坐标对位的字（没有才退到
  现役对位字）；
- 人审卡 `ref`：现役对位没给字的格，用坐标对位的字补上显示；
- 本模块的对照报告（坐标对位 vs 现役对位 一致/不一致格数）。

**不进任何准入通道**——`admission_decision` 读的仍然只是现役 `chars`。所以打开这一路
不会让任何一格从「待审」变成「放行」（验收口径：其余册 admit 只许减少）。
"""

from __future__ import annotations

import bisect
import math
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

#: 与 `align_ref._NON_HAN_RE` 同一口径：8-gram 索引/`_corpus_text` 只留这一段汉字，
#: 偏移 → 行号的换算必须按同一把尺子数。
from ..core.table_cols import is_table_col  # noqa: E402
from ..utils.han_ranges import HAN_RE as _HAN_RE  # noqa: E402  （2026-11-06 起含扩展区）
_NOTE_OPEN, _NOTE_CLOSE = "<", ">"

COORD_MIN_PAGE_VOTES = 6       # 页级列→行投票的最低票数（字对重合总数）
COORD_PAGE_DOMINANCE = 1.5     # 最高票 / 次高票
COORD_MAX_RESID = 0.45         # 列内几何行号的最大残差（单位：行）
COORD_OUTSIDE_MARGIN = 0.5     # 段外假格离文字范围至少多远（行）
COORD_WINDOW_LINES = 14        # 定窗时锚点前后各留几行
COORD_MAX_CANDIDATE_RUNS = 64  # 一列里几何上都成立的配法上限（防病态列）
COORD_MERGE_MIN_AGREE = 3      # 少一格（并格）救援：最高配法的载体吻合下限
COORD_MERGE_MIN_CELLS = 4      # 少一格救援：共识后至少要给出这么多格的字，否则整列不认


@lru_cache(maxsize=1 << 16)
def is_text_char(ch: str) -> bool:
    """整理本里算「一个字位」的字符：CJK/字母类、数字类（〇）、私用区、`□`（阙字）。"""
    if ch in "□〓▣■":          # 〓：daizhige 逐列本里没有码表的 PUA 生僻字占位；▣：以图代字占位（utils/gap.py）
        return True
    cat = unicodedata.category(ch)
    return cat[0] in ("L", "N") or cat == "Co"


@dataclass(frozen=True)
class Unit:
    """整理本一行里的一个字位单元。`kind="c"` 正文一字；`kind="n"` 夹注一行（a 右、b 左）；
    `kind="b"` 空格位（逐列本的列首缩进/run 之间的空格，全角空格记）。"""
    kind: str
    a: str
    b: str = ""


@dataclass
class RefLine:
    idx: int                 # 在非空行表里的序号
    units: list[Unit]
    han_start: int           # 本行在 `_corpus_text`（只留 `utils/han_ranges` 的汉字）里的起始偏移
    text: str = ""           # 本行全部字（正文 + 夹注 a + 夹注 b，阅读顺序），算重合用
    leaf_start: bool = False # 逐列本（带 `#@` 半叶头）里半叶的第一列
    head: str = ""           # 逐列本半叶头 `#@` 之后的文字（`leaf_start` 行才有），页钉位按它找半叶

    @property
    def n(self) -> int:
        """字位单元数（不含空格位）。"""
        return sum(1 for u in self.units if u.kind != "b")

    def text_units(self) -> list[tuple[int, "Unit"]]:
        """[(格位, 单元)]：格位是在本行里的序号（含空格位），逐列本即 daizhige 的格位。"""
        return [(i, u) for i, u in enumerate(self.units) if u.kind != "b"]


def ref_line_len(line: RefLine, grid: bool) -> dict:
    """整理本一行的字数（`PageAlignRef.col_ref_len` 的 n）：正文一字算一个，夹注右行 a／左行 b 各一个字算一个，
    缺字占位（□〓▣■）算字（刻本这一位有格），空格位不算（刻本没有字）。

    n = n_c + n_a + n_b。光盘版小注没有 `|`，a/b 是按「前一半右行」猜的切法，右行／左行各几个不可信，
    n_a、n_b 写 None（总数 n 仍可信）；逐列本 a/b 是整理本原样，照给。"""
    n_c = sum(1 for u in line.units if u.kind == "c")
    n_a = sum(1 for u in line.units if u.kind == "n" and u.a)
    n_b = sum(1 for u in line.units if u.kind == "n" and u.b)
    guess = (not grid) and (n_a + n_b) > 0
    return {"n": n_c + n_a + n_b, "n_c": n_c, "n_a": None if guess else n_a, "n_b": None if guess else n_b}


#: 坐标对位退回原因的前缀：列的格数比整理本一行的字数少（列尾被削、漏切）。`col_ref_len` 认这句，别改字。
COORD_COL_SHORT = "格数少于整理本字数"

GRID_HEADER = "#@"
_BLANK = "\u3000"
_UNKNOWN = "\uff1f"   # 全角「？」：逐列本里录不出的字，按 〓 占位

#: `Unit` 不可变，同样内容的单元共用一个对象（2026-10-20，提速）：整部整理本两百多万个字位，
#: 逐个新建 frozen dataclass 是 `parse_lines` 的大头；加上 `is_text_char` 按字记忆，
#: 总目 8.6 s → 3.1 s、逐列本 11.4 s → 1.5 s，行表逐项相等。
_UNITS: dict[tuple[str, str, str], Unit] = {}


def _unit(kind: str, a: str, b: str = "") -> Unit:
    k = (kind, a, b)
    u = _UNITS.get(k)
    if u is None:
        u = _UNITS[k] = Unit(kind, a, b)
    return u


def parse_lines(raw: str) -> list[RefLine]:
    """整理本原文 → 行表。

    两种格式：
    - **光盘版**（整段按列断行、没有格位）：丢掉空行，标点/空白一律不算字位；
      `<…>` 小注按一半一半切 a/b（右行取前一半，向上取整），跨行的小注按行各自切。
    - **逐列本**（P 道 `siku_daizhige.txt`，2026-09-28）：每半叶前一行 `#@ …` 头，其后
      一行一列（**空列也留一行**，列号靠它对齐）；全角空格＝空格位（列首 `start`、run
      之间的空格），`<右行|左行>` 按 `|` 分右行/左行。"""
    grid = any(ln.startswith(GRID_HEADER) for ln in raw.splitlines()[:50])
    out: list[RefLine] = []
    han = 0
    in_note = False
    leaf_start = False
    head = ""
    for line in raw.splitlines():
        if grid and line.startswith("#"):
            leaf_start = True
            head = line[len(GRID_HEADER):].strip() if line.startswith(GRID_HEADER) else ""
            continue
        units: list[Unit] = []
        note: list[str] = []
        text: list[str] = []

        def flush_note():
            if "|" in note:
                k = note.index("|")
                a, b = note[:k], note[k + 1:]
            else:
                k = math.ceil(len(note) / 2)
                a, b = note[:k], note[k:]
            for i in range(max(len(a), len(b))):
                ca = a[i] if i < len(a) and a[i] != _BLANK else ""
                cb = b[i] if i < len(b) and b[i] != _BLANK else ""
                units.append(_unit("n", ca, cb) if ca or cb else _unit("b", ""))
            text.extend(ch for ch in note if ch not in ("|", _BLANK))
            note.clear()

        for ch in line:
            if ch == _UNKNOWN:
                # 全角问号＝整理本这一位有字、录不出（daizhige 殿本 36 处、史記 29 处，2026-11-06 S02 深挖）：
                # 原先当标点丢掉，这一行少一个字位，其后整列错一格（vol20 p133 列 5 因此整列退回）。照 〓 记。
                ch = "〓"
            if ch == _NOTE_OPEN:
                in_note = True
                continue
            if ch == _NOTE_CLOSE:
                flush_note()
                in_note = False
                continue
            if in_note and ch == "|":
                note.append(ch)
                continue
            if grid and in_note and ch == _BLANK:
                # 逐列本小注里的全角空格＝这一行空一个字位（两条小注并成一段时中间空一格，
                # 如「<無卷數　江西|廵撫採進本>」：右行第 4 位空，「江西」在第 5、6 位）
                note.append(ch)
                continue
            if grid and ch == _BLANK and not in_note:
                units.append(_unit("b", ""))
                continue
            if not is_text_char(ch):
                continue
            if in_note:
                note.append(ch)
            else:
                units.append(_unit("c", ch))
                text.append(ch)
        if note:
            flush_note()
        while units and units[-1].kind == "b":
            units.pop()
        n_han = len(_HAN_RE.findall(line))
        if units or grid:
            out.append(RefLine(idx=len(out), units=units, han_start=han, text="".join(text),
                               leaf_start=grid and leaf_start, head=head if leaf_start else ""))
            leaf_start = False
        han += n_han
    return out


@lru_cache(maxsize=4)
def ref_lines(path: str) -> tuple[list[RefLine], list[int]]:
    p = Path(path)
    if not p.exists():
        return [], []
    lines = parse_lines(p.read_text(encoding="utf-8"))
    return lines, [ln.han_start for ln in lines]


def line_at(starts: list[int], offset: int) -> int:
    return max(0, bisect.bisect_right(starts, offset) - 1)


# ── 定窗 ────────────────────────────────────────────────────────────────
def scan_offset(query: str, text: str, gram: int = 4, step: int = 2,
                max_hits: int = 40, pool: int = 8) -> tuple[int | None, int]:
    """n-gram 直接在语料里 `find` 投票（锚不上的页才走）。返回 (偏移, 峰簇票数)。

    常见 n-gram（命中超过 `max_hits` 处）不投票——套语到处都是，只会把票摊平。"""
    from collections import Counter
    votes: Counter[int] = Counter()
    for i in range(0, max(0, len(query) - gram + 1), step):
        g = query[i:i + gram]
        hits: list[int] = []
        pos = text.find(g)
        while pos >= 0 and len(hits) <= max_hits:
            hits.append(pos)
            pos = text.find(g, pos + 1)
        if not hits or len(hits) > max_hits:
            continue
        for h in hits:
            votes[h - i] += 1
    if not votes:
        return None, 0
    best, best_v = None, 0
    for o in votes:
        v = sum(votes[o2] for o2 in range(o - pool, o + pool + 1) if o2 in votes)
        if v > best_v or (v == best_v and best is not None and o < best):
            best, best_v = o, v
    return best, best_v


# ── 页内列 → 行 ─────────────────────────────────────────────────────────
def _bigrams(s: str) -> set[str]:
    return {s[i:i + 2] for i in range(len(s) - 1)}


def line_sim(carrier: str, line: RefLine) -> int:
    """列载体串与整理本一行的字对（bigram）重合数。"""
    if len(carrier) < 2 or line.n == 0:
        return 0
    return len(_bigrams(carrier) & _bigrams(line.text))


@dataclass
class PageMap:
    base: int | None                          # 第 0 个非空列对应的行号（`lines` 下标）
    votes: int = 0
    runner_up: int = 0
    col_line: dict[int, int] = field(default_factory=dict)
    note: str = ""
    past_leaf: list[int] = field(default_factory=list)  # 按半叶头定位时，整理本这半叶已经没有行的列
    col_shift: int = 0                        # 逐列本整页错列：各列要对第 c−1+col_shift 行才对得上（`leaf_col_shift`）


#: 坐标对位退回原因：按半叶头（邻页定位／页钉位）定位，这一列已过了整理本这半叶的最后一行——
#: 整理本说这一列没有字（卷末页「…皆附存目」之后、印「乾隆御覽之寶」压着的空栏）。seed_admit 认这句。
COORD_PAST_LEAF = "整理本这半叶没有这一列"

#: 坐标对位退回原因：逐列本整页错一列——各列整体对整理本半叶的上一行／下一行才对得上，多半是半叶拆页偏了
#: 一列（一侧裁掉了整理本的一整列、另一侧多出空白列），不是逐格切错，要重拆这一页（后汉书册 30 p53／p114，2026-12-14）。
COORD_COL_SHIFT = "页图与整理本半叶错一列（疑拆页偏移）"
COORD_SHIFT_MIN_SIM = 3       # 一列「投票」给某个错位：该错位下字对重合数至少这么多
COORD_SHIFT_MIN_COLS = 3      # 整页错列至少要这么多列投同一个错位
COORD_SHIFT_ADOPT_COLS = 5    # 这么多列投同一个错位才照着挪（`coord_col_shift`），不到的整页退回等人看
COORD_OVER_LEAF_SIM = 6       # 出了本半叶的列，与顺延那一行至少这么多字对重合才认（一行 21 字全对是 20）
COORD_SHIFT_FRAC = 0.8        # 且占投票列的这么多（不错位的列基本不投票）


def leaf_col_shift(carriers: list[tuple[int, str]], lines: list[RefLine], base: int) -> tuple[int, int]:
    """逐列本按半叶头 `base` 定位后，查整页是否错一列：每列在错位 −1／0／+1 三行里挑明显最像的一行投票
    （同 `map_columns` 的保险口径：≥ 其余两行 +3 且 ≥ 两倍），投 ±1 的列够多、几乎没有列投 0 → (错位, 票数)；否则 (0, 0)。"""
    from collections import Counter
    votes: Counter[int] = Counter()
    for col, c in carriers:
        if len(c) < 2 or is_table_col(col):
            continue
        sims = {d: line_sim(c, lines[base + col - 1 + d]) for d in (-1, 0, 1)
                if 0 <= base + col - 1 + d < len(lines)}
        if not sims:
            continue
        d, v = max(sims.items(), key=lambda kv: kv[1])
        rest = max((x for k, x in sims.items() if k != d), default=0)
        if v >= COORD_SHIFT_MIN_SIM and v >= rest + 3 and v >= 2 * max(rest, 1):
            votes[d] += 1
    n = sum(votes.values())
    for d in (-1, 1):
        if votes[d] >= COORD_SHIFT_MIN_COLS and votes[d] >= COORD_SHIFT_FRAC * n:
            return d, votes[d]
    return 0, 0


def map_columns(carriers: list[tuple[int, str]], lines: list[RefLine],
                lo: int, hi: int, grid: bool = False) -> PageMap:
    """`carriers`：[(列号, 该列载体串)]，只含非空列、按列号升序（= 阅读顺序）。

    光盘版：第 i 个**非空列**对第 d+i 行（空列在光盘版里没有行）。
    逐列本（`grid`）：第 c 列对第 d+c−1 行（空列也有行），d 只取半叶的第一列。"""
    carriers = [x for x in carriers if not is_table_col(x[0])]     # 表格列（≥1000000）不对整理本行
    if not carriers:
        return PageMap(None, note="没有非空列")
    lo, hi = max(0, lo), min(len(lines), hi)
    offs = [(col - 1) if grid else ci for ci, (col, _c) in enumerate(carriers)]
    sims = {(ci, li): line_sim(c, lines[li])
            for ci, (_col, c) in enumerate(carriers) for li in range(lo, hi + offs[-1] + 1)
            if li < len(lines)}
    scores: list[tuple[int, int]] = []
    for d in range(lo, hi):
        if grid and not lines[d].leaf_start:
            continue
        s = sum(sims.get((ci, d + offs[ci]), 0) for ci in range(len(carriers)))
        scores.append((s, d))
    if not scores:
        return PageMap(None, note="窗口内没有整理本行")
    scores.sort(key=lambda t: (-t[0], t[1]))
    best_s, best_d = scores[0]
    second = next((s for s, d in scores[1:] if d != best_d), 0)
    pm = PageMap(best_d, best_s, second)
    if best_s < COORD_MIN_PAGE_VOTES:
        pm.base, pm.note = None, f"列行投票太少（{best_s}）"
        return pm
    if second and best_s < COORD_PAGE_DOMINANCE * second:
        pm.base, pm.note = None, f"列行投票无优势（{best_s} vs {second}）"
        return pm
    for ci, (col, _c) in enumerate(carriers):
        li = best_d + offs[ci]
        if li >= len(lines):
            continue
        # 这一列自己明显更像别的行 → 不认（光盘版与刻本分行不一致时的保险）
        own = sims.get((ci, li), 0)
        other = max((v for (cj, l2), v in sims.items() if cj == ci and l2 != li), default=0)
        if other >= own + 3 and other >= 2 * max(own, 1):
            continue
        pm.col_line[col] = li
    return pm


#: 圈号格（`coord_relaxed`）：字形库首位是这几个、且相似度过这条线
CIRCLE_CHARS = "○◯〇"
CIRCLE_MIN_COV = 0.9


#: `circle_ext` 的圈号认定：○ 在前 `CIRCLE_EXT_TOPK` 名、cov 过线，且不比首位低过 `CIRCLE_EXT_MARGIN`
CIRCLE_EXT_TOPK = 3
CIRCLE_EXT_MARGIN = 0.03


def _is_circle(r, ext: bool = False) -> bool:
    cands = r.candidates or []
    c = cands[0] if cands else None
    if bool(c) and c[0] in CIRCLE_CHARS and float(c[1]) >= CIRCLE_MIN_COV:
        return True
    if not ext or not c:
        return False
    # 圈号压在印纹/墨点旁，首位被别的字抢走：○ 排前几名、cov 够高且与首位相差不大也认
    top = float(c[1])
    return any(x[0] in CIRCLE_CHARS and float(x[1]) >= CIRCLE_MIN_COV and float(x[1]) >= top - CIRCLE_EXT_MARGIN
               for x in cands[:CIRCLE_EXT_TOPK])


# ── 列内按坐标配字 ──────────────────────────────────────────────────────
_SLOT_TAIL = re.compile(r"(-?\d+)([ab]{0,2})")


def cell_slot_sub(instance_id: str) -> tuple[int, str]:
    """整格号 → (数字, 子列)：`18`→(18,"")、`18b`→(18,"b")、`18aa`→(18,"aa")（嵌套小注，子列 0–2 个字母）。
    口径同 `utils.cellkey.split_slot`；这里自带一份是为了不给 align_ref 新增 code_deps（那会让各书 align_ref 过期）。认不出抛 ValueError。"""
    tail = instance_id.split(":")[3]
    m = _SLOT_TAIL.fullmatch(tail)
    if m is None:
        raise ValueError(f"格号末段认不出：{instance_id!r}")
    return int(m.group(1)), m.group(2)


@dataclass
class CellUnit:
    """列内一个格单元：正文格一个；同一 slot 的夹注 a/b 合成一个。"""
    kind: str                 # "c" | "n"
    slot: int
    g: float                  # 几何行号（1 起）
    ids: dict[str, str]       # {"": id} 或 {"a": id, "b": id}
    carrier: dict[str, str]   # 同上，载体字
    sym: bool = False         # 圈号「○」格（`coord_relaxed`）：刻本有、整理本不录，占格位不占字位
    circ: frozenset = frozenset()   # 夹注 a/b 两行里只有一行是圈号时，圈号在哪一行（{"a"}／{"b"}；两行都是圈走 `sym`）


@dataclass
class ColumnCoord:
    ok: bool
    note: str = ""
    recs: list[tuple[str, int, str | None, str, float]] = field(default_factory=list)
    """[(id, slot, sub, ref_char, g)]；`ref_char=""` = 整理本这一位是空格（假格）。"""
    agree: int = 0
    b: float | None = None       # 「格位 → 几何行号」偏移
    unique: bool = False         # 几何上只有这一种配法（拿来估页级偏移）
    merged: bool = False         # 走了「少一格（并格）共识」救援，只给了共识格的字


_LEFT_SOLO_RE = re.compile(r"jiazhu_left_solo:(\d+)-(\d+)")


def left_solo_spans(flags) -> list[tuple[int, int]]:
    """列旗 `jiazhu_left_solo:<首格>-<末格>`（cells.columns[i].flags，row_segment 出，CV2 2026-12-22）→ [(首 slot, 末 slot)]，闭区间。
    左行单行小注段：段内只有左行 b 格、不再发假 a 格。没有这面旗（缺省）就是空表，下面的压平什么都不做。"""
    out: list[tuple[int, int]] = []
    for fl in flags or []:
        m = _LEFT_SOLO_RE.fullmatch(str(fl))
        if m:
            out.append((int(m.group(1)), int(m.group(2))))
    return out


def left_solo_lens(units: list[CellUnit], spans: list[tuple[int, int]]) -> list[int]:
    """每段左行单行小注里有几个格单元（只数夹注单元：该 slot 只有 b）。"""
    return [sum(1 for u in units if u.kind == "n" and set(u.ids) == {"b"} and a <= u.slot <= b) for a, b in spans]


def _jz_runs(units) -> list[tuple[int, int]]:
    """连续夹注单元段 [(起, 止))。"""
    runs: list[tuple[int, int]] = []
    i = 0
    while i < len(units):
        if units[i].kind == "n":
            j = i
            while j < len(units) and units[j].kind == "n":
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    return runs


def _row_keep_gaps(row: list[str]) -> list[str]:
    """夹注一行的整理本字位：只去掉尾部的空位（两行不等长补的），**中间的空位原样保留**（该位对应一个空格，不能把后面的字往前挪）。"""
    row = list(row)
    while row and not row[-1]:
        row.pop()
    return row


def circle_sub_line(line: RefLine, units: list[CellUnit]) -> RefLine:
    """夹注一行是圈号「○」、另一行是字的格（`CellUnit.circ`）：整理本不录圈号，这一行的字位对不上，圈号格拿走了本该
    属于后一格的字（汉书 41:10:6：20a 是圈、21a 是楊，整理本 a 行只有「楊」，坐标把楊给了 20a、21a 记空）。
    在整理本对应夹注段的该行字里，圈号格的位置插一个空位（同 `symbol_ref_blank` 认的「整理本这一位是空」），其后字位后移一格。

    只在把握足够时动：格这边的夹注段数与整理本的夹注段数相等；该段该行的整理本字位数（去掉尾部补位、中间空位算一位）＝ 该行格数 − 圈号格数。
    不符的段原样不动（行为与加这个函数之前逐位相同）。没有 `circ` 格时返回同一对象。逐段各行单独处理，不碰另一行。"""
    cell_runs = _jz_runs(units)
    if not any(units[k].circ for a, b in cell_runs for k in range(a, b)):
        return line
    ref_runs = _jz_runs(line.units)
    if len(cell_runs) != len(ref_runs):
        return line
    new_units: list[Unit] = []
    prev = 0
    changed = False
    for (ca, cb), (ra, rb) in zip(cell_runs, ref_runs):
        new_units.extend(line.units[prev:ra])
        prev = rb
        seg = units[ca:cb]
        a_cells = [u for u in seg if "a" in u.ids]
        b_cells = [u for u in seg if "b" in u.ids]
        a_ref = _row_keep_gaps([u.a for u in line.units[ra:rb]])
        b_ref = _row_keep_gaps([u.b for u in line.units[ra:rb]])
        ok = True
        for cells, ref, sub in ((a_cells, a_ref, "a"), (b_cells, b_ref, "b")):
            circ_idx = [i for i, u in enumerate(cells) if sub in u.circ]
            if circ_idx and len(ref) != len(cells) - len(circ_idx):
                ok = False
        if not (ok and any(u.circ for u in seg)):
            new_units.extend(line.units[ra:rb])
            continue
        for cells, ref, sub in ((a_cells, a_ref, "a"), (b_cells, b_ref, "b")):
            for i in [i for i, u in enumerate(cells) if sub in u.circ]:
                ref.insert(i, "")
        a_ref_new, b_ref_new = a_ref, b_ref
        for k in range(max(len(a_ref_new), len(b_ref_new))):
            new_units.append(_unit("n", a_ref_new[k] if k < len(a_ref_new) else "", b_ref_new[k] if k < len(b_ref_new) else ""))
        changed = True
    new_units.extend(line.units[prev:])
    if not changed:
        return line
    return RefLine(idx=line.idx, units=new_units, han_start=line.han_start, text=line.text, leaf_start=line.leaf_start, head=line.head)


def left_solo_line(line: RefLine, span_lens: list[int]) -> RefLine:
    """整理本一行里与左行单行小注段对应的夹注，按读序压平成「a 空、b 为字」的单元（同 `<|字…>` 的解析结果）。

    起因：光盘版整理本没有 `|` 的小注一律切成「前一半右行、后一半左行」，左行单行小注于是被劈成 (a_i, b_i) 两半，
    而格这边只有 b 一侧、N 个单元对 N/2 个整理本单元，几何配位和 `coord_dp` 都配不上。读序里「先全部 a 再全部 b」
    恰好还原整段小注，所以压平后每个字一个单元、与 N 个 b 格逐个对应。

    只压平字数与某段旗的格数接近（差 ≤ max(2, 20%)）的夹注段，每个旗段只用一次；`span_lens` 空（没有旗）原样返回同一对象。
    逐列本 `<|…>`（a 全空）的夹注压平后与原来逐位相同。"""
    if not span_lens:
        return line
    runs: list[tuple[int, int]] = []          # [(起, 止)) 连续夹注单元
    i, units = 0, line.units
    while i < len(units):
        if units[i].kind == "n":
            j = i
            while j < len(units) and units[j].kind == "n":
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    todo = list(span_lens)
    flat_runs: dict[int, list[Unit]] = {}
    for a, b in runs:
        chars = [u.a for u in units[a:b] if u.a] + [u.b for u in units[a:b] if u.b]
        hit = next((k for k, L in enumerate(todo) if L and abs(len(chars) - L) <= max(2, round(0.2 * L))), None)
        if hit is None:
            continue
        todo[hit] = 0
        flat_runs[a] = [_unit("n", "", ch) for ch in chars]
    if not flat_runs:
        return line
    new: list[Unit] = []
    i = 0
    while i < len(units):
        if i in flat_runs:
            new.extend(flat_runs[i])
            while i < len(units) and units[i].kind == "n":
                i += 1
        else:
            new.append(units[i])
            i += 1
    return RefLine(idx=line.idx, units=new, han_start=line.han_start, text=line.text, leaf_start=line.leaf_start, head=line.head)


def _agree(u: CellUnit, ref: Unit) -> int:
    if u.kind == "c":
        return int(u.carrier.get("", "") == ref.a)
    # 整理本右行空（`<|左行…>` 左行单行小注，2026-12-22 起 guji-markdown 的写法）时不给 a 侧白送一分：
    # 没有 a 的格单元 carrier["a"]="" 与 ref.a="" 相等不算吻合，免得左行单行小注的整列靠空等空凑够 COORD_DP_MIN_AGREE
    return int(bool(ref.a) and u.carrier.get("a", "") == ref.a) + int(bool(ref.b) and u.carrier.get("b", "") == ref.b)


def _recs(units: list[CellUnit], pairs: dict[int, Unit]) -> list[tuple[str, int, str | None, str, float]]:
    """格单元 + {单元下标: 整理本单元} → `ColumnCoord.recs`（没配上的格记空格位）。"""
    recs: list[tuple[str, int, str | None, str, float]] = []
    for i, u in enumerate(units):
        ref = pairs.get(i)
        if u.kind == "c":
            recs.append((u.ids[""], u.slot, None, ref.a if ref else "", u.g))
        else:
            for sub in ("a", "b"):
                if sub in u.ids:
                    ch = (ref.a if sub == "a" else ref.b) if ref else ""
                    recs.append((u.ids[sub], u.slot, sub, ch, u.g))
    return recs


def sym_recs(syms: list[CellUnit]) -> list[tuple[str, int, str | None, str, float]]:
    """圈号格 → 空格位记录（`ref_char=""`），供 `coord_dp*` 配完后补回。"""
    return _recs(syms, {})


def _kind_ok(u: CellUnit, ref: Unit) -> bool:
    """`coord_relaxed` 按次序配时的类型对应：同类，或整理本只有右行的夹注（`[臣|]`）配正文格。"""
    return u.kind == ref.kind or (u.kind == "c" and ref.kind == "n" and not ref.b)


def _coord_relaxed(units: list[CellUnit], text: list[tuple[int, Unit]],
                   b_hint: float | None, order_ok: bool, ext: bool = False) -> ColumnCoord | None:
    """`coord_relaxed`（2026-10-31，史記文淵閣本）：几何配法之外的三条补路，返回 None＝照走原配法。

    1. **圈号格**：考證、注文里的「○」刻本占一格，daizhige 不录（03:220 列 1「簡公○事在」），
       其后字位整体错一格。圈号格（`CellUnit.sym`）不配字，其后的字位格位各加一，再按几何配；
    2. **按格号配**：几何行号拟不上（目录页、卷端题列字距不匀，period 估偏）而 Step3 的格号
       正好等于整理本格位（差一个常数，含 0）时，按格号配——格号本来就是网格量化后的行号；
    3. **按次序配**（只限职名分支切的列，`order_ok`）：职名页按整理本字数重切，格数与整理本字数
       相等、类型逐个对得上，就按次序配；字距是排版疏密，不是格位。
    配上的列照旧过 `_coord_conflict` 与错位闸。

    `ext`（`coord_circle_ext`，2026-11-12，GUJI-767）：有圈号格而几何拟不上时，不再直接放弃，按格号配
    （圈号格占格位，其后字位的格号差要把前面的圈号格数算进去）。"""
    syms = [u for u in units if u.sym]
    body = [u for u in units if not u.sym]
    L = len(text)
    if syms and len(body) >= L:
        pos = [p for p, _u in text]
        kinds = [u.kind for _p, u in text]
        cands = []
        for j in range(0, len(body) - L + 1):
            run = body[j:j + L]
            if [u.kind for u in run] != kinds:
                continue
            shp = [p + sum(1 for s in syms if s.g < u.g) for p, u in zip(pos, run)]
            a, b = _fit(shp, [u.g for u in run])
            if a is None or max(abs(u.g - (a * p + b)) for u, p in zip(run, shp)) > COORD_MAX_RESID:
                continue
            extras = body[:j] + body[j + L:]
            if any(min(abs(u.g - (a * p + b)) for p in shp) <= COORD_OUTSIDE_MARGIN * a for u in extras):
                continue
            cands.append((sum(_agree(u, r) for u, (_p, r) in zip(run, text)), j, b))
        if len(cands) == 1 or (len(cands) > 1 and sorted(c[0] for c in cands)[-1] > sorted(c[0] for c in cands)[-2]):
            agree, j, b = max(cands, key=lambda c: c[0])
            idx = {id(u): k for k, u in enumerate(units)}
            pairs = {idx[id(body[j + k])]: r for k, (_p, r) in enumerate(text)}
            return ColumnCoord(True, recs=_recs(units, pairs), agree=agree, b=b, unique=len(cands) == 1)
    if syms and not ext:
        return None
    # 按格号配：整理本格位 + 常数 ＝ Step3 格号，逐个类型对得上（`ext` 且有圈号格：只在非圈号格里配，
    # 其后字位的格号加上前面圈号格数）
    base = body if syms else units
    if len(base) >= L:
        pos = [p for p, _u in text]
        kinds = [u.kind for _p, u in text]
        hits = []

        def _shift(u: CellUnit) -> int:
            return sum(1 for s in syms if s.slot < u.slot)
        for j in range(0, len(base) - L + 1):
            run = base[j:j + L]
            if [u.kind for u in run] != kinds:
                continue
            d = {u.slot - _shift(u) - p for u, p in zip(run, pos)}
            if len(d) != 1:
                continue
            k = d.pop()
            span = {p + k + _shift(u) for p, u in zip(pos, run)}
            extras = base[:j] + base[j + L:]
            if any(min(abs(u.slot - s) for s in span) < 1 for u in extras):
                continue
            hits.append((sum(_agree(u, r) for u, (_p, r) in zip(run, text)), j, k))
        if len(hits) == 1:
            agree, j, _k = hits[0]
            idx = {id(u): n for n, u in enumerate(units)}
            return ColumnCoord(True, recs=_recs(units, {idx[id(base[j + i])]: r for i, (_p, r) in enumerate(text)}),
                               agree=agree, unique=True)
    if syms:
        return None
    if order_ok and len(units) == L and all(_kind_ok(u, r) for u, (_p, r) in zip(units, text)):
        agree = sum(_agree(u, r) for u, (_p, r) in zip(units, text))
        return ColumnCoord(True, recs=_recs(units, {i: r for i, (_p, r) in enumerate(text)}), agree=agree)
    return None


COORD_SLOPE = (0.9, 1.1)      # 列内几何行距 / period 的允许范围
COORD_SLOPE_MIN_N = 5         # 字位少于这个数只拟偏移（斜率固定 1）


def _fit(pos: list[int], g: list[float]) -> tuple[float | None, float]:
    """几何行号 `g ≈ a·格位 + b`。

    只拟偏移（a=1）在长列上不够：Step3 的 period 估得差 2~3%，21 格一列末端就漂出
    半行（vol03 daizhige 源实测 21 列 19 字的正文列全因此退回，格数其实一格不差）。
    所以字位 ≥ `COORD_SLOPE_MIN_N` 时最小二乘拟斜率，斜率超出 `COORD_SLOPE` 判不成立。"""
    n = len(pos)
    if n < COORD_SLOPE_MIN_N or max(pos) == min(pos):
        r = sorted(gi - p for gi, p in zip(g, pos))
        return 1.0, r[n // 2]
    mp, mg = sum(pos) / n, sum(g) / n
    a = sum((p - mp) * (gi - mg) for p, gi in zip(pos, g)) / sum((p - mp) ** 2 for p in pos)
    if not COORD_SLOPE[0] <= a <= COORD_SLOPE[1]:
        return None, 0.0
    return a, mg - a * mp


def _merge_rescue(units: list[CellUnit], text: list[tuple[int, Unit]]) -> ColumnCoord | None:
    """「少一格」救援（2026-09-30，L1 道 overview#318）：整列比整理本**恰好少一格**时的共识配位。

    起因：四庫 vol02 p3 卷首标题列「欽定四庫全書總目卷」9 字，Step3 在印章下只切出 8 格
    （+5 格印章假格）——某相邻两字被并进一格。1:1 配法要么几何过不了（斜率＞1.1，配上去
    从并格处起整列错一位），要么只剩把标题配到印章格上的两种假配法（载体吻合 0 vs 0），
    整列因此空着。

    做法：枚举「哪一对相邻正文字并进同一格 m」×「从哪一格起 j」，仍要求几何成立（格中心
    ≈ a·格位 + b，并格取两字格位的中点；段外假格离文字 > 半行）；按载体吻合数（并格命中
    两字之一也算）排，最高者 ≥ `COORD_MERGE_MIN_AGREE`，且**起点不同的配法吻合数都得比它
    至少少 2**（否则起点有歧义，整列不认）。并格位置分不出来（几何上靠载体挑不开，p3 上
    m∈{全書,庫全,四庫} 三者并列）时**只给共识格**——所有并列配法一致的格才给字，不一致的
    格（含并格本身）**不出记录**，让下游当「没有坐标对位」而不是「整理本这一位是空格」。
    给不出 `COORD_MERGE_MIN_CELLS` 格就不认。"""
    L = len(text)
    kinds = [u.kind for _p, u in text]
    pos = [p for p, _u in text]
    n = len(units)
    if L < 4 or n < L - 1 or any(u.kind != "c" for u in units):
        return None                                     # 夹注列不走这条（a/b 合一格，并格语义不同）
    cands: list[tuple[int, int, int, float]] = []       # (吻合, j, m, 残差)
    for m in range(L - 1):
        if kinds[m] != "c" or kinds[m + 1] != "c" or pos[m + 1] != pos[m] + 1:
            continue
        tp = [float(p) for i, p in enumerate(pos) if i != m + 1]
        tp[m] = pos[m] + 0.5
        tk = [k for i, k in enumerate(kinds) if i != m + 1]
        ref_i = [i for i in range(L) if i != m + 1]
        for j in range(0, n - (L - 1) + 1):
            run = units[j:j + L - 1]
            if [u.kind for u in run] != tk:
                continue
            a, b = _fit_f(tp, [u.g for u in run])
            if a is None:
                continue
            resid = max(abs(u.g - (a * p + b)) for u, p in zip(run, tp))
            if resid > COORD_MAX_RESID:
                continue
            extras = units[:j] + units[j + L - 1:]
            if any(min(abs(u.g - (a * p + b)) for p in tp) <= COORD_OUTSIDE_MARGIN * a
                   for u in extras):
                continue
            ag = 0
            for t, (u, ri) in enumerate(zip(run, ref_i)):
                if t == m:
                    if u.carrier.get("", "") in (text[m][1].a, text[m + 1][1].a):
                        ag += 1
                else:
                    ag += _agree(u, text[ri][1])
            cands.append((ag, j, m, resid))
            if len(cands) > COORD_MAX_CANDIDATE_RUNS * 4:
                return None
    if not cands:
        return None
    best = max(c[0] for c in cands)
    if best < COORD_MERGE_MIN_AGREE:
        return None
    top = [c for c in cands if c[0] == best]
    j0 = top[0][1]
    if any(c[1] != j0 and c[0] >= best - 1 for c in cands):
        return None                                     # 起点有歧义
    # 共识：每个格，所有并列配法给的字都一致才给
    verdict: dict[int, set[str]] = {}
    for _ag, j, m, _r in top:
        ref_i = [i for i in range(L) if i != m + 1]
        for t in range(L - 1):
            ch = None if t == m else text[ref_i[t]][1].a
            verdict.setdefault(j + t, set()).add(ch if ch is not None else "\0merged")
    recs: list[tuple[str, int, str | None, str, float]] = []
    n_ref = 0
    for i, u in enumerate(units):
        vs = verdict.get(i)
        if vs is None:                                  # 段外假格：整理本这一位是空格
            ch = ""
        elif len(vs) == 1 and "\0merged" not in vs:
            ch = next(iter(vs))
            n_ref += 1
        else:
            continue                                    # 分不开 / 并格：不出记录
        recs.append((u.ids[""], u.slot, None, ch, u.g))
    if n_ref < COORD_MERGE_MIN_CELLS:
        return None
    return ColumnCoord(True, note=f"少一格共识（{len(top)} 种并格位置并列，吻合 {best}）",
                       recs=recs, agree=best, b=None, unique=False, merged=True)


def _fit_f(pos: list[float], g: list[float]) -> tuple[float | None, float]:
    """`_fit` 的浮点格位版（并格取中点）。字位 ＜ `COORD_SLOPE_MIN_N` 只拟偏移。"""
    n = len(pos)
    if n < COORD_SLOPE_MIN_N or max(pos) == min(pos):
        r = sorted(gi - p for gi, p in zip(g, pos))
        return 1.0, r[n // 2]
    mp, mg = sum(pos) / n, sum(g) / n
    a = sum((p - mp) * (gi - mg) for p, gi in zip(pos, g)) / sum((p - mp) ** 2 for p in pos)
    if not COORD_SLOPE[0] <= a <= COORD_SLOPE[1]:
        return None, 0.0
    return a, mg - a * mp


COORD_GAP_MIN_AGREE = 3       # `coord_blank_ink` 夹空配法：载体吻合下限


def _gap_column(units: list[CellUnit], line: RefLine, b_hint: float | None) -> ColumnCoord | None:
    """`coord_blank_ink`（2026-11-06，S02 深挖，Sheldon 定）：整理本这一行**中间**有空格位、图上那几格却有墨时的配法。

    起因：vol19 p155–158《御製律呂正義》提要夹满文（國書十二字頭），daizhige 只录汉字，满文那几位记成空格位
    （「之　<安|>　<恩|>二字…」）。原配法要求字位对的格**连续**、多出来的格只能在文字范围之外，满文格夹在字中间，
    整列「格与整理本 N 字对不上」退回，同列汉字与小注也拿不到整理本字（S02 11 格＋S01 31 格）。

    做法：不要求连续，按格位直接配——枚举偏移 b（某格几何行号 − 某字位格位），每个字位在 `COORD_MAX_RESID` 内
    恰有一个同类的格；拿配上的格拟 `g = a·格位 + b`（同 `_fit`）；没配上的格要么在文字范围之外（同原配法），
    要么落在文字范围之内的**空格位**上（离最近的整数格位 ≤ `COORD_MAX_RESID`、那一位是 `kind="b"`），
    且离每个字位都超过半行。必须至少有一格夹在中间（否则原配法就该配上）。载体吻合 ≥ `COORD_GAP_MIN_AGREE`；
    几种偏移都成立时比吻合数，再比 `b_hint`，分不出就不认；挪一格吻合更高（错位闸，同原配法）也不认。
    夹在中间的格记 `ref_char=""`（整理本这一位是空），交 seed_admit 的空位有墨一支判非字。"""
    text = line.text_units()
    L = len(text)
    if L < 2 or len(units) <= L:
        return None
    pos = [p for p, _u in text]
    lo_p, hi_p = min(pos), max(pos)
    bs: list[float] = []
    for u in units:
        for p, r in text:
            if u.kind == r.kind:
                bs.append(u.g - p)
    bs.sort()
    seeds: list[float] = []
    for b0 in bs:
        if not seeds or b0 - seeds[-1] > 0.2:
            seeds.append(b0)
    found: dict[tuple[int, ...], tuple[int, float]] = {}
    for b0 in seeds:
        pick: list[int] = []
        for p, r in text:
            ks = [k for k, u in enumerate(units) if u.kind == r.kind and abs(u.g - (p + b0)) <= COORD_MAX_RESID]
            if len(ks) != 1:
                break
            pick.append(ks[0])
        else:
            if len(set(pick)) != L or pick != sorted(pick):
                continue
            key = tuple(pick)
            if key in found:
                continue
            a, b = _fit(pos, [units[k].g for k in pick])
            if a is None or max(abs(units[k].g - (a * p + b)) for k, p in zip(pick, pos)) > COORD_MAX_RESID:
                continue
            used = set(pick)
            inside = 0
            ok = True
            for k, u in enumerate(units):
                if k in used:
                    continue
                q = (u.g - b) / a
                if min(abs(q - p) for p in pos) <= COORD_OUTSIDE_MARGIN:
                    ok = False
                    break
                if lo_p < q < hi_p:
                    r_ = round(q)
                    if abs(q - r_) > COORD_MAX_RESID or not (0 <= r_ < len(line.units)) or line.units[r_].kind != "b":
                        ok = False
                        break
                    inside += 1
            if not ok or not inside:
                continue
            agree = sum(_agree(units[k], r) for k, (_p, r) in zip(pick, text))
            found[key] = (agree, b)
    if not found:
        return None
    cands = sorted(((ag, key, b) for key, (ag, b) in found.items()), key=lambda t: -t[0])
    top = [c for c in cands if c[0] == cands[0][0]]
    if len(top) > 1 and b_hint is not None:
        top.sort(key=lambda t: abs(t[2] - b_hint))
        if abs(top[1][2] - b_hint) - abs(top[0][2] - b_hint) >= 0.5:
            top = top[:1]
    if len(top) > 1:
        return None
    agree, key, b = top[0]
    if agree < COORD_GAP_MIN_AGREE:
        return None
    for dj in (-1, 1):                     # 错位闸：字位整体挪一个（配上的格序里挪一格）吻合更高
        sh = sum(_agree(units[key[t + dj]], text[t][1]) for t in range(L)
                 if 0 <= t + dj < L and units[key[t + dj]].kind == text[t][1].kind)
        if sh >= 2 and sh > agree:
            return None
    pairs = {k: r for k, (_p, r) in zip(key, text)}
    return ColumnCoord(True, note="空格位夹字", recs=_recs(units, pairs), agree=agree, b=b, unique=False)


def coord_column(units: list[CellUnit], line: RefLine,
                 b_hint: float | None = None, relaxed: bool = False,
                 order_ok: bool = False, gap: bool = False, circle_ext: bool = False) -> ColumnCoord:
    """列内按坐标配字。整理本字位的**相对格位**（光盘版＝连续序号；逐列本＝daizhige
    格位，run 之间的空格位也算）决定每个字该落在哪一行；格按几何行号 `g` 排好，取一段
    与整理本字位数相同、类型逐个对得上的连续格，要求 `g − 格位` 近似常数（残差 ≤
    `COORD_MAX_RESID`）；段外的格（印章/污点假格）必须离每个字位都超过半行——它们对的
    是整理本的空格位，记 `ref_char=""`。

    几何上成立的配法不止一个时先比载体吻合数；还分不出且给了 `b_hint`（同页别的列量出来
    的「格位 → 行号」偏移，只在逐列本这种格位是绝对值的源上有意义）就取偏移最接近的。
    `gap`（`coord_blank_ink`）：连续配法一个都不成立时，再试空格位夹字的配法（`_gap_column`）。"""
    text = line.text_units()
    L = len(text)
    if L == 0:
        return ColumnCoord(False, "整理本行为空")
    if relaxed:
        r = _coord_relaxed(units, text, b_hint, order_ok, circle_ext)
        if r is not None:
            return r
    if len(units) < L:
        return ColumnCoord(False, f"{COORD_COL_SHORT}（{len(units)} < {L}）")
    kinds = [u.kind for _p, u in text]
    pos = [p for p, _u in text]
    cands: list[tuple[int, int, float]] = []   # (吻合数, j, b)
    for j in range(0, len(units) - L + 1):
        run = units[j:j + L]
        if [u.kind for u in run] != kinds:
            continue
        a, b = _fit(pos, [u.g for u in run])
        if a is None or max(abs(u.g - (a * p + b)) for u, p in zip(run, pos)) > COORD_MAX_RESID:
            continue
        extras = units[:j] + units[j + L:]
        if any(min(abs(u.g - (a * p + b)) for p in pos) <= COORD_OUTSIDE_MARGIN * a
               for u in extras):
            continue
        cands.append((sum(_agree(u, r) for u, (_p, r) in zip(run, text)), j, b))
        if len(cands) > COORD_MAX_CANDIDATE_RUNS:
            return ColumnCoord(False, "几何上成立的配法太多")
    if not cands:
        return (gap and _gap_column(units, line, b_hint)) or _merge_rescue(units, text) or ColumnCoord(
            False, f"格与整理本 {L} 字对不上（格数/类型/几何）")
    cands.sort(key=lambda t: (-t[0], t[1]))
    top = [c for c in cands if c[0] == cands[0][0]]
    if len(top) > 1 and b_hint is not None:
        top.sort(key=lambda t: abs(t[2] - b_hint))
        if abs(top[1][2] - b_hint) - abs(top[0][2] - b_hint) >= 0.5:
            top = top[:1]
    if len(top) > 1:
        return _merge_rescue(units, text) or ColumnCoord(
            False, f"有歧义（{len(cands)} 种配法，载体吻合 {top[0][0]} vs {top[1][0]}）", b=None)
    agree, j, b = top[0]
    # 错位闸：整列挪一格后载体吻合明显更高 → 这一列配错了位（vol01 p102 列6 职名页：
    # 「天文算法纂修官」整列往上错一格，载体「算法纂修」在下一格；页锚不上，没有现役
    # 对位可比，只能靠这条挡）。
    for dj in (-1, 1):
        sh = sum(_agree(units[i], text[i - j - dj][1]) for i in range(len(units))
                 if 0 <= i - j - dj < L and units[i].kind == text[i - j - dj][1].kind)
        if sh >= 2 and sh > agree:
            return ColumnCoord(False, f"错位（挪一格载体吻合 {sh} > {agree}）")
    recs: list[tuple[str, int, str | None, str, float]] = []
    for i, u in enumerate(units):
        ref = text[i - j][1] if j <= i < j + L else None
        if u.kind == "c":
            recs.append((u.ids[""], u.slot, None, ref.a if ref else "", u.g))
        else:
            for sub in ("a", "b"):
                if sub in u.ids:
                    ch = (ref.a if sub == "a" else ref.b) if ref else ""
                    recs.append((u.ids[sub], u.slot, sub, ch, u.g))
    return ColumnCoord(True, recs=recs, agree=agree, b=b, unique=len(cands) == 1)


COORD_DP_MIN_AGREE = 6        # `coord_dp`：载体字与整理本字吻合的最低数
COORD_DP_MIN_FRAC = 0.5       # `coord_dp`：吻合数 / 整理本字数 的下限
COORD_DP_TOPK = 5             # `coord_dp`：整理本字要在这一格库匹配前几名候选里（或载体字相同）才给
COORD_DP_MAX_SKIP = 2         # `coord_dp`：格或整理本单元最多各跳过几个（合计）
COORD_DP_TOPK_CREDIT = 0.5    # `coord_dp` 扣跳过分时：整理本字只在前几名候选里（载体字不同）的一对记几分


def _dp_score(u: CellUnit, ref: Unit, topk: dict | None) -> float:
    """`coord_dp` 扣跳过分时一对的得分：载体字吻合记 1；不吻合但整理本字在这一格库匹配前几名里记
    `COORD_DP_TOPK_CREDIT`（与收格口径同一份证据，免得为一处载体字吻合把别处有候选支持的格错开）。"""
    if u.kind == "c":
        subs = (("", ref.a),)
    else:
        subs = ((("a", ref.a),) if ref.a else ()) + ((("b", ref.b),) if ref.b else ())
    sc = 0.0
    for sub, ch in subs:
        if u.carrier.get(sub, "") == ch:
            sc += 1
        elif topk and ch and ch in topk.get(u.ids.get(sub, ""), ()):
            sc += COORD_DP_TOPK_CREDIT
    return sc


def coord_dp(units: list[CellUnit], text: list[tuple[int, Unit]],
             skip_cost: float = 0.0, topk: dict | None = None) -> ColumnCoord | None:
    """`coord_dp`（2026-11-02，史記文淵閣本 B 类「对位缺格」）：几何配法不成立时的**载体字**保底配法。

    起因：史記 01–10 册待审里 886 格没有整理本字，归因后 55% 是整列配不上——格数比整理本字数少一
    （并格/漏切）、多出几格（印章假格）、夹注右/左行分法与整理本差一个单元、或被「与现役对位冲突」整列
    退回（载体字其实与坐标字大面积吻合，是现役 difflib 在个别格上错）。这一列的格序列与整理本单元序列
    做**单调对齐**（格对单元要同类，可跳过至多 `COORD_DP_MAX_SKIP` 个格或单元），分数＝载体字与整理本字
    的吻合数；吻合 ≥ `COORD_DP_MIN_AGREE` 且 ≥ 整理本字数的 `COORD_DP_MIN_FRAC` 才认。
    只给配上的格字，没配上的格不进 `recs`（不记空格位：它们的字在邻列，不是刻本空格）。
    载体字是独立证据，所以不再过「与现役对位冲突」闸（冲突格仍由调用方记进 `coord_conflict_ids`）。

    `skip_cost`（书级 `coord_dp_skip_cost`，2026-11-13）：每次跳过扣的分，分数＝吻合数 − 跳过数×skip_cost；
    打平时仍先配后跳。门槛照旧按吻合数算。0＝不扣（原行为）。"""
    n, m = len(units), len(text)
    if not n or not m:
        return None
    K = COORD_DP_MAX_SKIP
    NEG = -10 ** 6
    # f[i][j][k]：units[i:]、text[j:] 已用 k 次跳过时的最大吻合数；(分数, 动作) 回溯
    f = [[[NEG] * (K + 1) for _ in range(m + 1)] for _ in range(n + 1)]
    act: dict[tuple[int, int, int], str] = {}
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            for k in range(K, -1, -1):
                if i == n or j == m:
                    rem = (n - i) + (m - j)
                    if k + rem <= K:
                        f[i][j][k] = -rem * skip_cost if skip_cost else 0
                        act[(i, j, k)] = "end"
                    continue
                best, a = NEG, ""
                if _kind_ok(units[i], text[j][1]):
                    v = f[i + 1][j + 1][k]
                    if v > NEG:
                        v += _dp_score(units[i], text[j][1], topk) if skip_cost else _agree(units[i], text[j][1])
                        if v > best:
                            best, a = v, "pair"
                if k < K:
                    for da, db, nm in ((1, 0, "skip_u"), (0, 1, "skip_t")):
                        v = f[i + da][j + db][k + 1]
                        if v > NEG and skip_cost:
                            v -= skip_cost
                        if v > best + (1e-9 if skip_cost else 0):
                            best, a = v, nm
                f[i][j][k] = best
                if a:
                    act[(i, j, k)] = a
    agree = f[0][0][0]
    nref = sum(2 if u.b else 1 for _p, u in text)
    if not skip_cost and (agree < COORD_DP_MIN_AGREE or agree < COORD_DP_MIN_FRAC * nref):
        return None
    if skip_cost and agree <= NEG:
        return None
    pairs: dict[int, Unit] = {}
    hits = 0
    i = j = k = 0
    while (i, j, k) in act and act[(i, j, k)] != "end":
        a = act[(i, j, k)]
        if a == "pair":
            pairs[i] = text[j][1]
            if skip_cost:
                hits += _agree(units[i], text[j][1])
            i, j = i + 1, j + 1
        elif a == "skip_u":
            i, k = i + 1, k + 1
        else:
            j, k = j + 1, k + 1
    if skip_cost:
        agree = hits
        if agree < COORD_DP_MIN_AGREE or agree < COORD_DP_MIN_FRAC * nref:
            return None
    recs: list[tuple[str, int, str | None, str, float]] = []
    for idx, u in enumerate(units):
        ref = pairs.get(idx)
        if ref is None:
            continue
        if u.kind == "c":
            recs.append((u.ids[""], u.slot, None, ref.a, u.g))
        else:
            for sub in ("a", "b"):
                if sub in u.ids:
                    recs.append((u.ids[sub], u.slot, sub, ref.a if sub == "a" else ref.b, u.g))
    if not recs:
        return None
    return ColumnCoord(True, note="dp", recs=recs, agree=agree)


#: `coord_dp_flat`（2026-11-03，史記文淵閣本）：按字序单调对齐的下限与跳过上限
COORD_FLAT_MIN_AGREE = 4      # 载体字与整理本字相同的最少格数
COORD_FLAT_MIN_FRAC = 0.5     # 载体字相同格数 / 整理本字数 的下限
COORD_FLAT_SKIP_FRAC = 0.4    # 格或整理本字跳过的合计上限：两边字数较大者的这个比例（至少 2）
COORD_FLAT_GAP = 0.05         # 每跳过一个格或字的代价（只为在打平时少跳）


def _flat_cells(units: list[CellUnit]) -> list[tuple[str, int, str | None, str]]:
    """格单元 → 阅读顺序的逐字格 [(id, slot, sub, 载体字)]：连着的夹注段先右行（a）自上而下、再左行（b）。"""
    out: list[tuple[str, int, str | None, str]] = []
    seg: list[CellUnit] = []

    def flush():
        for sub in ("a", "b"):
            out.extend((u.ids[sub], u.slot, sub, u.carrier.get(sub, "")) for u in seg if sub in u.ids)
        seg.clear()
    for u in units:
        if u.kind == "c":
            flush()
            out.append((u.ids[""], u.slot, None, u.carrier.get("", "")))
        else:
            seg.append(u)
    flush()
    return out


def _flat_text(text: list[tuple[int, Unit]]) -> list[str]:
    """整理本单元 → 阅读顺序的逐字表：连着的夹注段先右行全部、再左行全部（与 `_flat_cells` 同序）。"""
    out: list[str] = []
    seg: list[Unit] = []

    def flush():
        out.extend(u.a for u in seg if u.a)
        out.extend(u.b for u in seg if u.b)
        seg.clear()
    for _p, u in text:
        if u.kind == "c":
            flush()
            out.append(u.a)
        elif u.kind == "n":
            seg.append(u)
    flush()
    return out


def coord_dp_flat(units: list[CellUnit], text: list[tuple[int, Unit]],
                  cand_top: dict[str, tuple[str, ...]] | None = None) -> ColumnCoord | None:
    """`coord_dp_flat`（2026-11-03，史記文淵閣本）：`coord_dp` 也配不上的列，按**逐字字序**单调对齐。

    起因（第 4 轮待审 S／D 类）：①卷首叶题署行字距拉开、大印压在空格位上，印泥切出的假格多过 `coord_dp`
    的两次跳过（02:2:3 十六格对八字）；②写本夹注右行比整理本「|」多写或少写一两字，按「一行一单元」配
    a/b 整段错开（05:30:3）。这里把一列拆成逐字序列（夹注段先右行、再左行，两边同序），格与字同序对齐，
    可跳过两边字数较大者 `COORD_FLAT_SKIP_FRAC` 以内的格或字；分＝载体字相同记 1、整理本字在这一格库匹配前几名
    （`cand_top`）记 0.5，每跳一步扣 `COORD_FLAT_GAP`。载体字相同的格 ≥ `COORD_FLAT_MIN_AGREE` 且 ≥ 整理本字数的
    `COORD_FLAT_MIN_FRAC` 才认；只给有字形证据的格（载体字相同或在前几名），其余格不进 `recs`。"""
    cells = _flat_cells(units)
    chars = _flat_text(text)
    n, m = len(cells), len(chars)
    if not n or not m:
        return None
    top = cand_top or {}
    K = max(2, int(COORD_FLAT_SKIP_FRAC * max(n, m)))
    if abs(n - m) > K:
        return None

    def score(i: int, j: int) -> float:
        cid, _sl, _sub, car = cells[i]
        if car and car == chars[j]:
            return 1.0
        return 0.5 if chars[j] in top.get(cid, ()) else 0.0
    NEG = -1e9
    # f[i][j]：cells[i:]、chars[j:] 的最大分；跳过数另记（g），超过 K 的路不走
    f = [[NEG] * (m + 1) for _ in range(n + 1)]
    g = [[0] * (m + 1) for _ in range(n + 1)]
    act: dict[tuple[int, int], str] = {}
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n or j == m:
                rem = (n - i) + (m - j)
                if rem <= K:
                    f[i][j], g[i][j] = -COORD_FLAT_GAP * rem, rem
                    act[(i, j)] = "end"
                continue
            best, bg, a = NEG, 0, ""
            if f[i + 1][j + 1] > NEG:
                best, bg, a = f[i + 1][j + 1] + score(i, j), g[i + 1][j + 1], "pair"
            for di, dj, nm in ((1, 0, "skip_u"), (0, 1, "skip_t")):
                v, k = f[i + di][j + dj], g[i + di][j + dj] + 1
                if v > NEG and k <= K and v - COORD_FLAT_GAP > best:
                    best, bg, a = v - COORD_FLAT_GAP, k, nm
            f[i][j], g[i][j] = best, bg
            if a:
                act[(i, j)] = a
    if f[0][0] <= NEG / 2:
        return None
    pairs: list[tuple[int, int]] = []
    i = j = 0
    while (i, j) in act and act[(i, j)] != "end":
        a = act[(i, j)]
        if a == "pair":
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif a == "skip_u":
            i += 1
        else:
            j += 1
    strict = sum(1 for i, j in pairs if cells[i][3] and cells[i][3] == chars[j])
    if strict < COORD_FLAT_MIN_AGREE or strict < COORD_FLAT_MIN_FRAC * m:
        return None
    # 给几何行号：取 units 里同 id 的 g
    gmap = {iid: u.g for u in units for iid in u.ids.values()}
    recs = [(cells[i][0], cells[i][1], cells[i][2], chars[j], gmap.get(cells[i][0], 0.0))
            for i, j in pairs if score(i, j) > 0]
    if not recs:
        return None
    return ColumnCoord(True, note="dp_flat", recs=recs, agree=strict)


def column_units(book: str, page: int, col: int, match_col, cells_col,
                 carrier_of, symbols: bool = False, circle_ext: bool = False) -> list[CellUnit]:
    """`glyph_match` 的一列（字格）+ `cells` 的一列（几何）→ 阅读顺序的格单元。

    只收 `glyph_match` 里有的格（Step3 判 blank 的格不在里面）；几何取 `cells`
    同 (slot, sub) 的 y 中心。查不到几何的格让整列放弃（返回空）。
    `circle_ext`（GUJI-767）：圈号认定放宽到前几名（`_is_circle`），夹注格 a/b 都是圈号的整格也算圈号格。"""
    if cells_col is None or not cells_col.period:
        return []
    per = float(cells_col.period)
    top = float(cells_col.border_top or 0.0)
    geo = {(c.slot, c.sub or ""): ((c.y0 + c.y1) / 2.0 - top) / per + 0.5
           for c in cells_col.cells}
    by_slot: dict[int, CellUnit] = {}
    order: list[int] = []
    circ: dict[int, dict[str, bool]] = {}
    for r in match_col.chars:
        sub = r.sub or ""
        if len(sub) > 1:
            return []                  # 嵌套小注（两字母子列 `18aa`）：坐标对位只认 a/b 两行，整列放弃、走文字对位（2026-12-22）
        g = geo.get((r.slot, sub))
        if g is None:
            return []
        if sub:
            u = by_slot.get(r.slot)
            if u is None:
                u = CellUnit("n", r.slot, g, {}, {})
                by_slot[r.slot] = u
                order.append(r.slot)
            u.ids[sub] = r.id
            u.carrier[sub] = carrier_of(r.id) or ""
            if circle_ext and symbols:
                circ.setdefault(r.slot, {})[sub] = _is_circle(r, True)
        else:
            by_slot[r.slot] = CellUnit("c", r.slot, g, {"": r.id}, {"": carrier_of(r.id) or ""},
                                       sym=symbols and _is_circle(r, circle_ext))
            order.append(r.slot)
    for s, flags in circ.items():
        if flags and all(flags.values()):
            by_slot[s].sym = True
        elif any(flags.values()):                 # 一行圈号一行字：圈号行在整理本里没有对应字位（`circle_sub_line` 补空）
            by_slot[s].circ = frozenset(k for k, v in flags.items() if v)
    units = [by_slot[s] for s in order]
    units.sort(key=lambda u: u.g)
    return units
