"""整理本对齐 → 逐实例金标字（`label_origin: "align"` 的产出口）。

`align_eval.py` 量的是**页级准确率**（这一页转写对了几个字），本模块要的是
**逐实例的字标签**：`vol01:42:3:7 → "曰"`。两者共用同一套锚定与局部对齐，
差别在于这里必须把对齐结果**还原到实例编号**上，因此多两层约束：

1. **载体不是金标**：转写（`ranked.json` 的 `best`）只用来把这一页挂到语料
   的正确位置上，字标签一律取**语料**里的字。`equal` 段两者相同，
   `replace` 段取语料字——后者恰恰是转写错了的位置，是这批标注里最有价值的
   部分（聚类脏簇就藏在那里），丢掉它等于只收管线已经做对的样本。
   `insert`/`delete` 段（切分多切/漏切）整段丢弃：那里的实例与语料字
   **对不上号**，硬配会把错标灌进金标。

2. **编号会漂**：`page:col:idx` 是**当前切分产物**的编号，上游一改就指向
   别的格子（making-datasets.md 第一步）。所以每页都做结构一致性校验——
   `ranked.json` 与当前 `index.jsonl` 的「每列多少格」必须逐列相同，
   不同就整页丢弃。这不是洁癖：实测 vol01 201 页里有 139 页结构已经变了
   （转写产自更早一次 phase4），不校验就会把标签系统性地错位一格。

对齐载体有两种来源：

- `phase6_labels/ranked.json` 的转写（原设计）——但它只有在 label 步骤
  与切分同版重跑过时才可用；881d777 之后的转写全是 `<unk>`（重跑没带
  OCR 源），载体作废。
- **OCR 载体**（`scripts/build_ocr_carrier.py`，2026-08-23 起首选）：
  逐图块 RapidOCR top1 + s2t，与切分永远同版。G5 在 book9 金标上的实测
  top1 88.75%，比旧转写载体（86.4%）还高。用 `slots_by_page` 参数传入。

用法见 `scripts/build_clustering_dataset.py`。
"""

from __future__ import annotations

import difflib
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .align_eval import (GRAM, MIN_DOMINANCE, MIN_VOTE_FRAC, MIN_VOTES,
                         POOL_RADIUS, WINDOW_PAD, _fold_text, anchor_page,
                         anchor_page_fallback_diag, build_ngram_index)


BLANK_INK = 0.05                   # 近空格位判据（见 clean_labels）


def is_han(ch: str) -> bool:
    """金标字必须是汉字。语料自带换行，对齐窗口会把 `\\n` 当成一个字发出来。"""
    # 2026-11-06：原先只到扩展 B（2A6DF），C–J 的字（𮅕 等）即便进了对位也被当非汉字删掉；口径改同 `utils/han_ranges`
    from ..utils.han_ranges import is_han_cp
    return len(ch) == 1 and is_han_cp(ord(ch))


def clean_labels(labels, index: dict) -> tuple[list, dict]:
    """两条清洗规则。线索都取自对齐之外（extractor 的量），不是「看着不像就删」。

    1. **非汉字**：语料带换行，对齐窗口会把 `\\n` 当成一个字发出来。
    2. **`replace` + 格位可疑**：`replace` 位的标签**只靠位置**站着——图像证据
       恰恰是反对它的（转写认成了别的字）。所以只要切分自检对这一格有独立
       怀疑，就否掉：
       - `ink_ratio < 0.05`：近空格位。实测 vol01 命中 8 个，**全在页 150 每列
         最后一格**，目视 100% 是空格；
       - `frame_bars`（版框横线）：实测 vol02 命中 8 个，目视 8/8 是纯横线。

    `equal` 位不套第 2 条：转写与语料两边都指向同一个字，证据强得多。
    实测低墨的 `equal` 12 个全是「一」（一横本来就淡），带 `frame_bars` 的
    `equal` 在 vol01 有 11 个、目视 11/11 是真字（横线只是压在字块边上）。
    代价是漏掉极少数「两边都错到一块去」的（vol02 有 1 个：纯横线格位被
    转写认成「一」，语料那位置恰好也是「一」）——写进 known_limitation。
    """
    kept, dropped = [], {"non_han": 0, "blank_replace": 0, "frame_bars_replace": 0}
    for x in labels:
        if not is_han(x.char):
            dropped["non_han"] += 1
            continue
        rec = index.get(x.instance_id, {})
        if x.op == "replace":
            if rec.get("ink_ratio", 1.0) < BLANK_INK:
                dropped["blank_replace"] += 1
                continue
            if "frame_bars" in rec.get("flags", ()):
                dropped["frame_bars_replace"] += 1
                continue
        kept.append(x)
    return kept, dropped


@dataclass
class AlignedLabel:
    """一个实例的对齐金标。"""

    instance_id: str
    page: str
    char: str        # 金标字：来自参考语料
    hyp: str         # 转写字：只是对齐载体，不是金标
    op: str          # "equal"（转写与语料一致）| "replace"（转写错，金标以语料为准）
    op_run: int      # 该实例所在对齐段的长度：replace 段越长越可疑，供清洗分层用
    conv: bool = False  # 这一位的整理本字是简体转繁转出来的（`utils.ref_script`，只在册配置开了转繁时有；转出的字不能单独决定字形，见 `seed_admit.ref_conv_hold`）
    edge: bool = False  # 页边段放宽收的（`edge_replace_ok`）：位置只靠一侧 equal，调用方须再要库证据佐证


@dataclass
class PageLabelStat:
    page: str
    n_slots: int
    anchored: bool
    structure_ok: bool
    n_equal: int
    n_replace: int

    @property
    def n_labeled(self) -> int:
        return self.n_equal + self.n_replace


def slot_key(col: str | int, idx: str | int) -> tuple[int, int, str]:
    """(列, 格) → 可排序的键，能吃下**夹注子字**的 a/b 后缀。

    双行夹注（main 的「a/b 子列拆分」）把一格里的左右两个小字写成
    `…:9:2a` / `…:9:2b`——id 尾段带后缀，而 index 的 `idx` 字段仍是 2。
    直接 `int(idx)` 会炸（vol01 有 248 条这样的记录）。这里把尾段拆成
    数字 + 后缀：排序上 2a < 2b < 3，与 index 里的行序、与页面上的
    阅读顺序都一致。
    """
    m = re.match(r"^(-?\d+)([a-z]*)$", str(idx).strip())
    if not m:
        raise ValueError(f"格序号解析不了: {idx!r}")
    return (int(col), int(m.group(1)), m.group(2))


def page_slots(ranked: list[dict]) -> dict[str, list[tuple[int, int, str]]]:
    """ranked.json 的 results → {页: [(col, idx, 转写字), ...]}，页内按 (col, idx)。

    顺序必须与 `labeling.rank_book` 写 `text/{page}.txt` 时完全一致
    （列升序、列内 idx 升序、拼接后去掉换行），否则位置对不上。
    """
    by_page: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    for r in ranked:
        _, page, col, idx = r["id"].split(":")
        by_page[page].append((*slot_key(col, idx), r["best"]))
    # 排序用带后缀的四元组（2a < 2b < 3），对外仍是 (col, idx, 字) 三元组
    return {p: [(c, i, t) for c, i, _, t in sorted(v)]
            for p, v in by_page.items()}


def _structure(slots: list[tuple[int, int, str]]) -> list[tuple[int, int]]:
    """页结构指纹：全部 (列号, 格序号)。

    只比「每列几格」不够：同样是 20 格，`idx` 从 0 起还是从 1 起是两回事，
    编号对不上就会把标签挂到不存在的实例上（实测 vol02 页 80 就是这样）。
    """
    return sorted((col, idx) for col, idx, _ in slots)


def index_structure(index_path: str | Path,
                    cell_types: tuple[str, ...] | None = ("char",),
                    ) -> dict[str, list[tuple[int, int]]]:
    """当前 phase4 index.jsonl → {页: 结构指纹}。

    **只算 `cell_type == "char"` 的格**（2026-08-25 修）。指纹是拿来跟
    `carrier_slots(..., valid_ids=…)` 的输出比的，而调用方传的 valid_ids
    向来只含 char 实例——这边却把 `empty` 空格位也数进来，两边口径差几格，
    整页就被判 structure drift 丢掉。vol01 新切分实锤：第 21 页载体 179
    vs 指纹 181、第 24 页 179 vs 180，两页的过闸对齐因此**全灭**（各自
    120+ 个字位白白进了人工队列），而 20/22/23 页恰好没有空格位所以没事。
    `cell_types=None` 可以要回旧的全量口径。
    """
    per_page: dict[str, list[tuple[int, int]]] = defaultdict(list)
    with open(index_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            # 缺 cell_type 的精简行（旧产物、测试 fixture）当作 char——
            # 老口径本来就是全量，不能因为字段缺失把整页滤空
            if cell_types is not None \
                    and r.get("cell_type", "char") not in cell_types:
                continue
            # 夹注子字的后缀只在 id 里（idx 字段是 int），所以优先按 id 拆；
            # 没有 id 的精简行（测试 fixture、外部导出）退回 col/idx 字段
            if r.get("id") and r["id"].count(":") == 3:
                _, _, col, idx = r["id"].split(":")
            else:
                col, idx = r["col"], r["idx"]
            per_page[r["page"]].append(slot_key(col, idx))
    return {p: [(c, i) for c, i, _ in sorted(v)]
            for p, v in per_page.items()}


def label_page(page: str, slots: list[tuple], book: str,
               corpus: str, corpus_index: dict[str, list[int]],
               window_pad: int = WINDOW_PAD, offset: int | None = None,
               max_replace_len: int = 3, edge_relax: str = "",
               conv_mask: str | None = None, *,
               gram: int = GRAM,
               pool_radius: int | None = None,
               min_votes: int | None = None,
               min_vote_frac: float | None = None,
               min_dominance: float | None = None,
               wildcard: str | None = None,
               variant_map: dict[str, str] | None = None,
               fallback_grams: tuple[int, ...] = (),
               fallback_indexes: dict[int, dict[str, list[int]]] | None = None,
               ) -> tuple[list[AlignedLabel], bool]:
    """单页对齐 → 该页可标注的实例。返回 (标签, 是否锚定成功)。

    `slots` 是 `(col, slot, char)` 或 `(col, slot, sub, char)`（2026-09-06 加
    `sub`，夹注半格用）。**顺序即锚定串的顺序**，调用方负责按阅读顺序给——
    夹注两个子列若按 (slot, sub) 交错送进来，锚定串会是「兩採淮進鹽本政」，
    连累整页对齐。`sub` 非空时 `instance_id` 带后缀（`book:page:col:slot` + `a`/`b`），
    与 `cell_shrink` / `seed_admit` 的字位 id 一致。
    """
    anchor_kw = dict(
        gram=gram, pool_radius=pool_radius, min_votes=min_votes,
        min_vote_frac=min_vote_frac, min_dominance=min_dominance,
        wildcard=wildcard, variant_map=variant_map,
        fallback_grams=fallback_grams, fallback_indexes=fallback_indexes,
    )
    aligned = align_ops(slots, corpus, corpus_index, window_pad, offset, **anchor_kw)
    if aligned is None:
        return [], False
    norm, window, ops = aligned
    wmask = ""
    if conv_mask:        # 与 `window` 同样去掉语料里的换行，逐位对上（转繁是 1:1，长度不变）
        wmask = _window_mask(slots, corpus, corpus_index, conv_mask, window_pad, offset, len(window), **anchor_kw)

    use_wc = bool(wildcard and len(wildcard) == 1)
    out: list[AlignedLabel] = []
    last = len(ops) - 1
    for n, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag == "equal":
            pass
        elif tag == "replace" and (i2 - i1) == (j2 - j1) \
                and replace_len_gate(ops, n, max_replace_len):
            pass
        elif edge_relax and edge_replace_ok(ops, n, max_replace_len, edge_relax):
            # 页边 replace（2026-12-04）：只取贴着 equal 那一侧的等长语料字——
            # 页末段取语料段开头几字，页首段取语料段末尾几字（见 `edge_replace_ok`）
            jj0 = j1 if n == last else j2 - (i2 - i1)
            for k in range(i2 - i1):
                gold = window[jj0 + k]
                if use_wc and gold == wildcard:
                    continue
                col, idx, sub, hyp = norm[i1 + k]
                out.append(AlignedLabel(f"{book}:{page}:{col}:{idx}{sub}", page,
                                        gold, hyp, tag, i2 - i1, edge=True,
                                        conv=bool(wmask) and wmask[jj0 + k] == "1"))
            continue
        else:
            # insert/delete/不等长 replace/没过闸的等长 replace：实例与语料字对不上号，整段丢弃
            continue
        for k in range(i2 - i1):
            gold = window[j1 + k]
            if use_wc and gold == wildcard:
                continue
            col, idx, sub, hyp = norm[i1 + k]
            # 异体归一命中的 equal 段里若原字不同（如 爲 vs 為），仍记 replace，
            # 保持「align_op=='equal' 必有 gold==hyp」的不变量，让下游 lib_gate 正常把关。
            op = "equal" if (tag == "equal" and gold == hyp) else "replace"
            out.append(AlignedLabel(f"{book}:{page}:{col}:{idx}{sub}", page,
                                    gold, hyp, op, i2 - i1, conv=bool(wmask) and wmask[j1 + k] == "1"))
    return out, True


def _resolve_offset(text: str, corpus: str, corpus_index: dict[str, list[int]],
                    offset: int | None, *,
                    gram: int = GRAM,
                    pool_radius: int | None = None,
                    min_votes: int | None = None,
                    min_vote_frac: float | None = None,
                    min_dominance: float | None = None,
                    wildcard: str | None = None,
                    variant_map: dict[str, str] | None = None,
                    fallback_grams: tuple[int, ...] = (),
                    fallback_indexes: dict[int, dict[str, list[int]]] | None = None) -> int | None:
    if offset is not None:
        return offset
    if fallback_grams:
        diag, _ = anchor_page_fallback_diag(
            text, corpus, corpus_index, gram=gram,
            fallback_grams=fallback_grams, fallback_indexes=fallback_indexes,
            pool_radius=pool_radius, min_votes=min_votes,
            min_vote_frac=min_vote_frac, min_dominance=min_dominance,
            wildcard=wildcard, variant_map=variant_map,
        )
        return diag.offset
    return anchor_page(
        text, corpus_index, gram,
        pool_radius=pool_radius, min_votes=min_votes,
        min_vote_frac=min_vote_frac, min_dominance=min_dominance,
        wildcard=wildcard, variant_map=variant_map,
    )


def _window_mask(slots, corpus, corpus_index, conv_mask, window_pad, offset, n_window, **anchor_kw) -> str:
    """`align_ops` 取的那段语料窗口对应的转繁标记（'1'＝这位被转繁转过），与 `window` 逐位对齐。"""
    text = "".join((t[-1]) for t in slots)
    offset = _resolve_offset(text, corpus, corpus_index, offset, **anchor_kw)
    if offset is None:
        return ""
    lo = max(0, offset)
    hi = min(len(corpus), offset + len(text) + window_pad)
    m = "".join(mk for c, mk in zip(corpus[lo:hi], conv_mask[lo:hi]) if c != "\n")
    return m if len(m) == n_window else ""


def align_ops(slots: list[tuple], corpus: str, corpus_index: dict[str, list[int]],
              window_pad: int = WINDOW_PAD, offset: int | None = None, *,
              gram: int = GRAM,
              pool_radius: int | None = None,
              min_votes: int | None = None,
              min_vote_frac: float | None = None,
              min_dominance: float | None = None,
              wildcard: str | None = None,
              variant_map: dict[str, str] | None = None,
              fallback_grams: tuple[int, ...] = (),
              fallback_indexes: dict[int, dict[str, list[int]]] | None = None):
    """锚定 + difflib，**不过闸**：返回 `(norm, window, ops)`，锚不上返回 None。

    2026-09-22 从 `label_page` 拆出来，给 `scripts/eval_align_replace_gate.py`
    量「replace 段采信闸」用——评测要看到闸**拦掉的**那些位（长段、没被 equal
    夹住的），走 `label_page` 看不到；而枚举逻辑必须与生产同一份，否则量出来
    的采信率对不上产物。`norm` 是规范化的 `(col, slot, sub, hyp)`，`window`
    是去掉换行的语料窗口（保留原字形，不被 `variant_map` 改写），`ops` 是
    `SequenceMatcher.get_opcodes()`。
    """
    norm = [(t[0], t[1], (t[2] or "") if len(t) > 3 else "", t[-1]) for t in slots]
    text = "".join(ch for _, _, _, ch in norm)
    offset = _resolve_offset(
        text, corpus, corpus_index, offset,
        gram=gram, pool_radius=pool_radius, min_votes=min_votes,
        min_vote_frac=min_vote_frac, min_dominance=min_dominance,
        wildcard=wildcard, variant_map=variant_map,
        fallback_grams=fallback_grams, fallback_indexes=fallback_indexes,
    )
    if offset is None:
        return None

    lo = max(0, offset)
    hi = min(len(corpus), offset + len(text) + window_pad)
    # ⚠️ 去掉语料自带的换行——刻本抬头礉制会把正文里的字单独顶格另起一行
    # （`\n蒙\n` 这种），而 `text` 是 slots 拼出来的纯字符流、从不含 \n。
    # 不清洗的话，equal 两边明明是同一个字（或该走 replace 的异体字），
    # 因为多出 1~2 个 \n 字符而被 difflib 判成"不等长"，整段跟着丢弃——
    # 2026-09-11 实测 vol01 p86「蒙」（语料异体字「𫎇」夹在 `\n𫎇\n` 里）
    # 就是这样被冲掉的。全书扫过，语料里单字被换行夹住的模式有 733 处，
    # 不是孤例。清洗后只是把 \n 从两边的比较对象中去掉，不影响取出来的
    # gold 字符本身（取的就是清洗后字符串里的字，天然是汉字）。
    window = corpus[lo:hi].replace("\n", "")
    # variant_map 为严格 1:1 映射时，比较串与原串等长，opcode 下标直接映射回原 window。
    cmp_text = _fold_text(text, variant_map)
    cmp_window = _fold_text(window, variant_map)
    sm = difflib.SequenceMatcher(None, cmp_text, cmp_window, autojunk=False)
    return norm, window, sm.get_opcodes()


def window_block_ends(line_starts: list[int], corpus_len: int, text_len: int, offset: int,
                      window_pad: int = WINDOW_PAD) -> tuple[int, ...]:
    """`align_ops` 窗口里各「语料行」的行末位置（窗口坐标）。

    语料一行＝参校本的一块（逐页整理本一行一页）；语料字流（`align_ref._corpus_text`）只留汉字、没有换行，行界靠 `line_starts`
    （各行首字在字流里的位置，`align_ref_coord.ref_lines` 的 `han_start`）。窗口尾部带的 `window_pad` 余量是下一页的字，
    页尾缺口按位置填字前要靠它知道本块到哪里止。`lo`／`hi` 与 `align_ops` 同一算式；行末＝下一行行首，窗口末尾不算。"""
    lo = max(0, offset)
    hi = min(corpus_len, offset + text_len + window_pad)
    return tuple(sorted({s - lo for s in line_starts if lo < s < hi}))


def flank_runs(ops: list[tuple], n: int) -> tuple[int, int]:
    """第 n 段左右贴身的 `equal` 段长度（不是 equal 就是 0）。"""
    prev_run = (ops[n - 1][2] - ops[n - 1][1]
                if n > 0 and ops[n - 1][0] == "equal" else 0)
    next_run = (ops[n + 1][2] - ops[n + 1][1]
                if n + 1 < len(ops) and ops[n + 1][0] == "equal" else 0)
    return prev_run, next_run


def replace_len_gate(ops: list[tuple], n: int, max_len: int = 3) -> bool:
    """等长 `replace` 段的**长度闸**（生产现役）：段长 ≤`max_len`（缺省 3）且被 equal 夹住。

    `max_len` 由 `align_ref.replace_max_len` 按册放宽（2026-10-30 北行 bxgb）：同书异版、
    整理本整段录入时，长段多是刻本侧字形认错（「食香狼復」↔「貪沓很愎」），两头 equal
    已把位置钉死。放宽只决定「给不给整理本字」，放不放行仍由 `lib_gate` 与 seed_admit 的
    库证据通道定。"""
    tag, i1, i2, j1, j2 = ops[n]
    # G5 的采信规则（2ec0a00，OCR 载体噪声更大后必须有）：
    # replace 段的标签只靠位置站着，段一长或没被 equal 夹住，
    # 位置本身就不可信——实测漏进来的错标（卷→曰、己→已）全是
    # 这种。要求段长 ≤3，且左右被 equal 夹住。
    #
    # ⚠️ 夹住的门槛：**一侧 ≥2 字，另一侧 ≥1 字**（2026-09-06 放宽，
    # 原来两侧都要 ≥2）。原规则丢掉了一整类真实模式：连续几个单字
    # replace 被 1 字 equal 隔开，而整段外面被大片 equal 锚得很牢。
    # 实例 vol02:32:7:6「目→曰 | 口 | 誤→訣 | 今詳考之實不盡然…」
    # ——后面 34 字全对，位置毫无疑问，却因为紧邻的 equal 只有「口」
    # 一个字被丢；vol02:31:1:7 的人名「伏曼容」同理。
    #
    # 放宽的代价实测为零：两册上有人裁真值的 replace 金标，
    # 严格闸 176/214 = 82.2%，放宽后 198/241 = **82.2%**，
    # 准确率一模一样而覆盖多 337 条（现有 1523 条的 22%）。
    # 那 18% 的「不一致」也不是错标，是「忠于刻本字形」方针下的正常
    # 分歧：刻本刻 櫽/祗/囘/𨽾，整理本印 檃/祇/回/隷。
    if (i2 - i1) > max_len:
        return False
    prev_run, next_run = flank_runs(ops, n)
    return max(prev_run, next_run) >= 2 and min(prev_run, next_run) >= 1


def edge_replace_ok(ops: list[tuple], n: int, max_len: int = 3, mode: str = "end") -> bool:
    """页边 `replace` 段放宽（`align_ref.replace_edge_relax`，缺省关；2026-12-04 全唐文 031–060）。

    页末（最后一段）或页首（``mode="both"`` 时第一段）的 replace 段，外侧没有 equal 可夹，
    `replace_len_gate` 永不采信；且锚定窗口两头多留了页外的字（页首取簇内最小偏移、页末多给
    `WINDOW_PAD`），difflib 常把页外字并进这一段，载体与语料两侧不等长。放宽条件：
    载体侧段长 ≤`max_len`、语料侧不短于载体侧、贴着段的那一侧 equal ≥2 字（页末看左、页首看右）。
    取字只取贴着 equal 的那几个（页末取语料段开头、页首取语料段末尾），标 `edge=True`；
    位置只靠一侧 equal，页末常有版心字、杂墨格被配上下一页开头（全唐文 033:70 末三格配成「欽定全」），
    所以调用方（`align_ref.edge_corroborate`）还要库证据佐证才收。整页只有这一段（两侧都没 equal）不放。"""
    tag, i1, i2, j1, j2 = ops[n]
    if tag != "replace" or (j2 - j1) < (i2 - i1) or (i2 - i1) > max_len:
        return False
    prev_run, next_run = flank_runs(ops, n)
    if n == len(ops) - 1 and n > 0:
        return prev_run >= 2
    if mode == "both" and n == 0 and len(ops) > 1:
        return next_run >= 2
    return False


def page_reference(page: str, slots: list[tuple[int, int, str]],
                   corpus: str, corpus_index: dict[str, list[int]],
                   window_pad: int = WINDOW_PAD,
                   ) -> dict[tuple[int, int], tuple[str | None, str]]:
    """免闸参考对齐：逐字位 best-effort 整理本字（**审查页面参考用，非金标**）。

    与 label_page 的区别：不设采信闸——equal 与等长 replace 段全部取
    对应语料字（replace 不限段长、不要求 equal 夹住），所以噪声比过闸
    标签大得多，只配当人眼参考；insert/delete/不等长段无对应（None）。
    非汉字参考（语料换行等）也置 None。返回 {(col, idx): (字|None, op)}。
    """
    text = "".join(ch for _, _, ch in slots)
    offset = anchor_page(text, corpus_index)
    if offset is None:
        return {}
    lo = max(0, offset)
    hi = min(len(corpus), offset + len(text) + window_pad)
    window = corpus[lo:hi].replace("\n", "")  # 见 label_page「2026-09-11」一节
    sm = difflib.SequenceMatcher(None, text, window, autojunk=False)
    out: dict[tuple[int, int], tuple[str | None, str]] = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        aligned = tag == "equal" or (tag == "replace" and (i2 - i1) == (j2 - j1))
        for k in range(i2 - i1):
            col, idx, _ = slots[i1 + k]
            ref = window[j1 + k] if aligned else None
            if ref is not None and not is_han(ref):
                ref = None
            out[(col, idx)] = (ref, tag)
    return out


def carrier_slots(carrier_path: str | Path,
                  valid_ids: set[str] | None = None,
                  ) -> dict[str, list[tuple[int, int, str]]]:
    """OCR 载体 jsonl（build_ocr_carrier.py 产出）→ slots_by_page。

    空识别用 '□' 占位：格位必须占住，否则页文本长度与实例数对不上，
    对齐窗口整体错位。

    ``valid_ids`` 给当前 index.jsonl 的实例 id 集合时，**丢掉载体里已经
    不存在的格位**。切分一重跑，载体就可能比索引多出/少掉格——多出的
    那一格会把整列文本后移一位，锚定照样"成功"但采信闸全灭：整页看着
    像"没锚定"，不报任何错。vol01 第 14 页实锤（切分 164→163 格，载体
    仍 164 条，过闸对齐从 162/180 掉到 0/163）。所以调用方**应当**把
    索引 id 传进来；载体缺格（索引有而载体无）无害（那一格没 OCR 而已），
    载体多格才致命。
    """
    by_page: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    dropped = 0
    with open(carrier_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if valid_ids is not None and r["id"] not in valid_ids:
                dropped += 1
                continue
            _, page, col, idx = r["id"].split(":")
            by_page[page].append((*slot_key(col, idx), r["char"] or "□"))
    if dropped:
        print(f"⚠ OCR 载体有 {dropped} 条已不在索引里（切分重跑过？）已丢弃；"
              f"建议重建载体：scripts/build_ocr_carrier.py")
    return {p: [(c, i, t) for c, i, _, t in sorted(v)]
            for p, v in by_page.items()}


def label_book(book: str, book_out_dir: str | Path, corpus_path: str | Path,
               pages: set[str] | None = None,
               corpus_index: dict[str, list[int]] | None = None,
               slots_by_page: dict[str, list[tuple[int, int, str]]] | None = None,
               ) -> tuple[list[AlignedLabel], list[PageLabelStat]]:
    """整册对齐标注。

    pages 给定时只处理这些页（正文页筛选交给调用方，见 page-type 金标）。
    slots_by_page 给定时用它当载体（OCR 载体），否则读 ranked.json。
    只有**结构一致且锚定成功**的页会产出标签。
    """
    book_out_dir = Path(book_out_dir)
    corpus = Path(corpus_path).read_text(encoding="utf-8")
    corpus_index = corpus_index if corpus_index is not None else build_ngram_index(corpus)

    if slots_by_page is None:
        with open(book_out_dir / "phase6_labels" / "ranked.json", encoding="utf-8") as f:
            ranked = json.load(f)["results"]
        slots_by_page = page_slots(ranked)
    current = index_structure(book_out_dir / "phase4_chars" / "index.jsonl")

    labels: list[AlignedLabel] = []
    stats: list[PageLabelStat] = []
    for page in sorted(slots_by_page, key=lambda p: (len(p), p)):
        if pages is not None and page not in pages:
            continue
        slots = slots_by_page[page]
        ok = _structure(slots) == current.get(page)
        if not ok:
            stats.append(PageLabelStat(page, len(slots), False, False, 0, 0))
            continue
        page_labels, anchored = label_page(page, slots, book, corpus, corpus_index)
        labels.extend(page_labels)
        stats.append(PageLabelStat(
            page, len(slots), anchored, True,
            sum(1 for x in page_labels if x.op == "equal"),
            sum(1 for x in page_labels if x.op == "replace")))
    return labels, stats


def summarize(stats: list[PageLabelStat]) -> dict:
    """页级汇总：分子分母都留着（比值单独看会骗人，见 making-datasets 第六步）。"""
    usable = [s for s in stats if s.structure_ok and s.anchored]
    return {
        "n_pages": len(stats),
        "n_structure_ok": sum(1 for s in stats if s.structure_ok),
        "n_anchored": len(usable),
        "n_slots_total": sum(s.n_slots for s in stats),
        "n_slots_usable_pages": sum(s.n_slots for s in usable),
        "n_labeled": sum(s.n_labeled for s in usable),
        "n_equal": sum(s.n_equal for s in usable),
        "n_replace": sum(s.n_replace for s in usable),
    }
