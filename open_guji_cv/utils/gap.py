"""整理本缺字占位符（A23 2026-11-16 设计，Sheldon 审定）。

殆知阁逐列整理本里有两类「有字、读不出」的占位，原来都写 `〓`，下游分不开：

- `〓`（U+3013）私用码：源里一个私用区码位，一码一字形，同码同字。码表（config/pua/pua_table.jsonl）定了字的换成码表字，
  没定的（一码多字、待收）仍写 `〓`，原码位记在侧表。
- `▣`（U+25A3）以图代字：源里缅甸字母 U+1001… 占位，本叶 `glyphs` 登记字图，一处一图，没有码位。

两者对对位／放行／组判定的语义**一样**：知道这儿有字、不知道是哪个字，不当证人。要区分时用 `gap_kind`。
设计：ai-team 外的 /mnt/project-files/A23/整理本占位符区分设计-2026-11-16.md；代码侧所有「== 〓」都改走这里。
"""
from __future__ import annotations

GAP_PUA = "〓"      # 〓 私用码（未定字）
GAP_IMAGE = "▣"    # ▣ 以图代字
GAP_LACUNA = "□"    # □ 阙字方框（Kanripo 等 CBETA/Kanseki 系参校本的缺字占位；2026-12-12 起与〓▣同列，此前被当成真参校字）
GAP_CHARS = (GAP_PUA, GAP_IMAGE, GAP_LACUNA)
GAP_SET = frozenset(GAP_CHARS)
#: 其余「方块类」缺字占位（Kanripo／殿本整理本偶见），只在 `is_ref_missing` 里认；不进 GAP_CHARS（它们没有语义分类）
GAP_OTHER_BOX = frozenset("■▢◻◼⬤▲")   # 12-12 Kanripo 全库普查：■ 1461、⬤ 852、▲ 714 处都是缺字标记（○ 是句读，不算）


def is_gap(ch) -> bool:
    """是不是缺字占位（两种都算）。None／空串／多字串都不是。"""
    return ch in GAP_SET


def gap_kind(ch) -> str | None:
    """`pua`（〓）｜`image`（▣）｜None。"""
    if ch == GAP_PUA:
        return "pua"
    if ch == GAP_IMAGE:
        return "image"
    return None


def is_ref_missing(ch) -> bool:
    """参校本（整理本）这位是不是「缺字」：不能当证人、不能当「参校字」参与比对／放行／待审原因。

    唯一判据（全框架共用，2026-12-12）：①`is_gap`（〓▣□）；②方块类占位（■ 等）；③缅甸文占位 U+1000–109F；
    ④私用区码（U+E000–F8FF、15／16 平面，没码位的生僻字）。None／空串→False（那是「无对位」，另一回事）。
    多字串（如拆字碎片）按其中任一字符判。Kanripo 的 `:zi[IDS]` 描述、〓□ 之外的符号，先在导入层转成占位再进来。
    参照本原数据不改：这里只是判定，不回写。"""
    if not ch or not isinstance(ch, str):
        return False
    return any(c in GAP_SET or c in GAP_OTHER_BOX or 0x1000 <= ord(c) <= 0x109F
               or 0xE000 <= ord(c) <= 0xF8FF or ord(c) >= 0xF0000 for c in ch)


#: Candidate-list placeholder characters (U5) that should not be treated as real OCR/library
#: characters when selecting top-ranked candidates. Kept distinct from GAP_SET / is_ref_missing
#: because ○ is valid punctuation in reference texts.
PLACEHOLDERS: frozenset[str] = frozenset({GAP_PUA, GAP_LACUNA, "○"})


def top_real_cand(cands) -> str | None:
    """Return the first non-placeholder candidate character from `cands`, or None if empty/all placeholders.

    Accepts candidate entries shaped as `(char, score, ...)` / `[char, score, ...]` or bare character strings.
    """
    if not cands:
        return None
    for item in cands:
        if not item:
            continue
        ch = item[0] if isinstance(item, (list, tuple)) else item
        if isinstance(ch, str) and ch and ch not in PLACEHOLDERS:
            return ch
    return None
