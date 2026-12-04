"""规范 IDS 表 v1 的**一次性导入**脚本（Sheldon 2026-12-04 定口径，CV3）。

v1 起 `config/std_ids/ids_v1.tsv` 与 `config/std_ids/components_v1.tsv` 本身就是权威数据，
以后直接改表（改动记 src 列）；本脚本只留作出处说明与重导，不进守卫。

输入（都不进仓）：
- `--babelstone`：BabelStone IDS.TXT（作者放弃版权，https://babelstone.co.uk/CJK/IDS.TXT）；
- `--unihan`：Unihan_IRGSources.txt（取 kTotalStrokes）；
- `--std-lists`：IRG N2878R 附件里的部件表目录，文件名 gf3001.txt、gf0014.txt、hk.txt、ort.txt
  （ort 第 2 列 ≤517 的是 CNS 11643-2），每行「序号<TAB>U+XXXX」，`*U+` 表示待编码。

口径见 doc/formats/std_ids.md（调研在 ai-team domain/CV/CV3/IDS基本部件标准-2026-12-04/）：
1. 部首及附形不拆；2. 标准共识（GF 3001、GF 0014、CNS 11643-2、香港表已编码者）不拆；
3. 交重：小字任一层有 ⿻、大字根上是 ⿻ 不拆，㇯ ⿾ ⿿ 一律不拆；
4. 不拆出单笔画（Sheldon 12-04 定）；大字（≥BIG 画）许一个单笔画叶子（Sheldon 12-04 指出 薄 約 儵 乳 不该当部件）；
5. 拆出 ？ 不拆。几种地区写法挑能拆的，再先挑不含无码部件、单笔画少的，最后按 K > T > J > G > H > V > P。
"""
from __future__ import annotations

import argparse
import collections
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from open_guji_cv.hanzi import std_ids as S

REGION_PREF = "KTJGHVP"
BIG = 8  # 「大字」画数线：到这儿才放宽交重与单笔画两条（免得大字整个当部件）
# 无码部件 → 同位成字部件（各地区字形对齐得来，取刻本旧字形那一侧；CV3 12-04 逐条看过）
UNENC_EQUIV = {
    "{88}": "亼",   # 合今令會之頭（說文从亼）
    "{7}": "叀",    # 專惠之頭
    "{25}": "𧘇",   # 喪之下
    "{18}": "皀",   # 即（卽）之左
    "{82}": "聿",   # 書之頭
    "{70}": "业",   # 虛之內
    "{17}": "良",   # 剆之左
    "{71}": "𰀄",   # 𦥑之左
}
OVERLAY_OPS = {"⿻", "㇯", "⿾", "⿿"}
TRANSFORM_OPS = {"㇯", "⿾", "⿿"}  # 减笔、翻转：哪一层都不许
POS_NAME = [("inside top", "內上"), ("top left", "左上"), ("top right", "右上"), ("bottom left", "左下"),
            ("bottom-right", "右下"), ("bottom right", "右下"), ("top", "上"), ("bottom", "下"),
            ("left", "左"), ("right", "右"), ("inside", "內"), ("outside", "外"), ("middle", "中"),
            ("core", "芯")]


def unenc_name(desc: str) -> str:
    """BabelStone 描述 → 好记的名字：「top of 合」→ 合上。认不出就空。"""
    m = re.match(r"(.*?)\s*(?:\([^)]*\)\s*)?of\s+(\S)", desc)
    if not m:
        return ""
    pos = next((v for k, v in POS_NAME if m.group(1).strip().startswith(k)), "")
    return m.group(2) + pos if pos else ""
# 部首补充区里常当部件用、有对应统一码的
RADICAL_ALIAS = {
    "⺮": "𥫗", "⻌": "辶", "⻍": "辶", "⺡": "氵", "⺅": "亻", "⺘": "扌", "⺖": "忄",
    "⻊": "𧾷", "⺨": "犭", "⻖": "阝", "⻏": "阝", "⺾": "艹", "⺿": "艹", "⻀": "艹",
    "⻂": "衤", "⺫": "罒", "⺲": "罒", "⺙": "攵", "⺏": "尣", "⻗": "雨", "⺍": "⺌", "⺗": "㣺",
}


def norm_comp(c: str) -> str:
    if len(c) == 1:
        o = ord(c)
        if 0xF900 <= o <= 0xFAFF or 0x2F800 <= o <= 0x2FA1F:
            c = unicodedata.normalize("NFC", c)
        elif 0x2F00 <= o <= 0x2FDF:
            c = unicodedata.normalize("NFKC", c)
    return RADICAL_ALIAS.get(c, c)


def parse_bs(seq: str):
    toks = re.findall(r"\{\d+\}|.", seq)
    pos = 0

    def rec():
        nonlocal pos
        t = toks[pos]; pos += 1
        if t in S.ARITY:
            return (t, *[rec() for _ in range(S.ARITY[t])])
        return t if t.startswith("{") else norm_comp(t)
    tree = rec()
    if pos != len(toks):
        raise ValueError(seq)
    return tree


def load_babelstone(p: Path):
    table, unenc = {}, {}
    for ln in p.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"#\t\{(\d+)\}\t(.*?)\t(.*)$", ln)
        if m:
            unenc["{" + m.group(1) + "}"] = (m.group(2).strip(), m.group(3).strip())
            continue
        if ln.startswith("#") or not ln.strip():
            continue
        f = ln.split("\t")
        if len(f) < 3:
            continue
        cands = []
        for s in f[2:]:
            m = re.match(r"\^(.*)\$\(([^)]*)\)", s)
            if m:
                regs = re.sub(r"\[[A-Z]\]", "", m.group(2))
                cands.append((m.group(1).lstrip("〾"), regs))
        if not cands:
            continue
        order = sorted(range(len(cands)), key=lambda i: min(
            [REGION_PREF.index(r) for r in cands[i][1] if r in REGION_PREF] or [99]))
        trees = []
        for i in order:
            try:
                trees.append(parse_bs(cands[i][0]))
            except (ValueError, IndexError):
                continue
        if trees:
            table[f[1]] = trees
    return table, unenc


def leaves(t):
    return [t] if isinstance(t, str) else [x for k in t[1:] for x in leaves(k)]


def ops(t):
    return [] if isinstance(t, str) else [t[0]] + [o for k in t[1:] for o in ops(k)]


def load_std_lists(d: Path):
    out = {}
    names = {"gf3001.txt": "GF3001", "gf0014.txt": "GF0014", "hk.txt": "HK"}
    for fn, name in names.items():
        s = set()
        for ln in (d / fn).read_text(encoding="utf-8").splitlines():
            f = ln.split("\t")
            if len(f) >= 2 and f[1].startswith("U+"):
                s.add(norm_comp(chr(int(f[1].removeprefix("U+"), 16))))
        out[name] = s
    s = set()
    for ln in (d / "ort.txt").read_text(encoding="utf-8").splitlines():
        f = ln.split("\t")
        if len(f) >= 3 and f[1].isdigit() and int(f[1]) <= 517 and f[2].startswith("U+"):
            s.add(norm_comp(chr(int(f[2].removeprefix("U+"), 16))))
    out["CNS11643-2"] = s
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--babelstone", required=True, type=Path)
    ap.add_argument("--unihan", required=True, type=Path)
    ap.add_argument("--std-lists", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "config" / "std_ids")
    a = ap.parse_args()

    bs, unenc = load_babelstone(a.babelstone)
    strokes = {}
    for ln in a.unihan.read_text(encoding="utf-8").splitlines():
        if "\tkTotalStrokes\t" in ln:
            cp, _, v = ln.split("\t")
            strokes[chr(int(cp.removeprefix("U+"), 16))] = int(v.split()[0])
    stds = load_std_lists(a.std_lists)
    kangxi = {norm_comp(chr(o)) for o in range(0x2F00, 0x2FD6)}
    white = set(kangxi) | set(S.MAIN_FORM)
    for s in stds.values():
        white |= {c for c in s if not S.is_stroke(c)}

    def is_ua(c):
        o = ord(c) if len(c) == 1 else 0
        return 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF

    def single(c):
        return S.is_stroke(c) or strokes.get(c) == 1

    # 同形子树 → 成字名（中间层尽量留成字部件名；也把 ⿹勹丶 这类带笔画的子树并回 勺）
    def ser0(t):
        return t if isinstance(t, str) else t[0] + "".join(ser0(k) for k in t[1:])

    named: dict[str, str] = {}
    for c in sorted(bs, key=lambda x: (not is_ua(x), ord(x[0]))):
        for t in bs[c]:
            if not isinstance(t, str):
                named.setdefault(ser0(t), c)

    def merge(t, top=True, owner=""):
        if isinstance(t, str):
            return t
        t = (t[0], *[merge(k, False, owner) for k in t[1:]])
        if not top:
            n = named.get(ser0(t))
            if n and n != owner:
                return n
        return t

    # 无码部件 {n}：BabelStone 给的近似写法若全是成字非笔画部件，就地换成它（或同形成字）
    approx: dict[str, object] = dict(UNENC_EQUIV)
    for u, (_desc, ap) in unenc.items():
        if u in approx or not ap or ap == "？":
            continue
        try:
            t = merge(parse_bs(ap), top=False)
        except (ValueError, IndexError):
            continue
        if isinstance(t, str) or (not any(o in OVERLAY_OPS for o in ops(t)) and all(
                not (l.startswith("{") or l == "？" or single(l)) for l in leaves(t))):
            approx[u] = t

    def sub_unenc(t):
        if isinstance(t, str):
            return approx.get(t, t)
        return (t[0], *[sub_unenc(k) for k in t[1:]])

    def valid(c, t):
        """一种拆法能不能用。小字（<BIG 画）：不许交重、不许拆出单笔画。
        大字（≥BIG 画，如 薄 乳 儵 嗇）：根上不许交重，里层可以；单笔画叶子最多一个。"""
        if isinstance(t, str) or t[0] in OVERLAY_OPS:
            return False
        if any(o in TRANSFORM_OPS for o in ops(t)):
            return False
        if any(l == "？" or l == c for l in leaves(t)):
            return False
        n_single = sum(1 for l in leaves(t) if single(l))
        inner_overlay = any(o in OVERLAY_OPS for o in ops(t))
        if strokes.get(c, 0) < BIG:
            return not inner_overlay and n_single == 0
        return n_single <= 1

    chosen = {}
    for c, trees in bs.items():
        if c in white:
            continue
        cands = [sub_unenc(merge(t, owner=c)) for t in trees]
        ok = [(i, t) for i, t in enumerate(cands) if valid(c, t)]
        if ok:
            # 先挑不含无码部件的、单笔画叶子少的，再按地区序（刻本旧字形）
            ok.sort(key=lambda it: (any(l.startswith("{") for l in leaves(it[1])),
                                    sum(1 for l in leaves(it[1]) if single(l)), it[0]))
            chosen[c] = ok[0][1]
    split = {c: c in chosen for c in bs}

    # 自上而下走一遍，收集被当部件用到的原子；计数口径 URO+扩A（与报告一致）
    count = collections.Counter()
    used_any = set()
    memo: dict[str, set] = {}

    def nodes(c, stack=()):
        if c in memo:
            return memo[c]
        if not split.get(c) or c in stack:
            memo[c] = {c}
            return memo[c]
        acc = {c}
        for l in leaves(chosen[c]):
            acc |= nodes(l, stack + (c,))
        memo[c] = acc
        return acc

    for c in bs:
        ns = nodes(c) - {c}
        atoms = {x for x in ns if not split.get(x)}
        used_any |= atoms
        if is_ua(c):
            count.update(atoms)
    comps = sorted(used_any, key=lambda x: (-count[x], -len(x), x))

    pid = {c: f"P{i + 1:04d}" for i, c in enumerate(comps)}

    def tok(x):
        return "{" + pid[x] + "}" if x.startswith("{") else x

    def ser(t):
        return tok(t) if isinstance(t, str) else t[0] + "".join(ser(k) for k in t[1:])

    def tier(c):
        n = count[c]
        return "核心" if n >= 20 else "一般" if n >= 5 else "罕用" if n >= 1 else "扩展"

    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "components_v1.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("# 规范 IDS 基础部件表 v1（CV3，2026-12-04；口径见 doc/formats/std_ids.md）\n")
        f.write("# 列：pid\tchar\tcp\ttier\tn_uro_a\tstrokes\tmain\tkangxi\tstds\tname\tnote\n")
        for c in comps:
            enc = not c.startswith("{")
            note = name = ""
            if not enc:
                desc, ap = unenc.get(c, ("", ""))
                name = unenc_name(desc)
                note = f"BabelStone {c} {desc}" + (f"；近似 {ap}" if ap and ap != "？" else "")
            row = [pid[c], c if enc else "", f"U+{ord(c):04X}" if enc else "", tier(c), str(count[c]),
                   str(strokes.get(c, "")) if enc else "", S.MAIN_FORM.get(c, ""),
                   "1" if c in kangxi else "", ",".join(k for k, s in stds.items() if c in s), name, note]
            f.write("\t".join(row) + "\n")
    base = set(comps)
    n_kind = collections.Counter()
    with open(a.out / "ids_v1.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("# 规范 IDS 表 v1（CV3，2026-12-04；口径见 doc/formats/std_ids.md）\n")
        f.write("# 列：char\tids\tkind\tsrc   kind: base=基础部件 comp=合成（一层拆法） atom=不拆的整字\n")
        for c in sorted(bs, key=lambda x: ord(x[0])):
            if c in base:
                kind, ids = "base", c
            elif split.get(c):
                kind, ids = "comp", ser(chosen[c])
            else:
                kind, ids = "atom", c
            n_kind[kind] += 1
            f.write(f"{c}\t{ids}\t{kind}\tbabelstone:2025-06-27\n")
    print(dict(n_kind), "components", len(comps), collections.Counter(tier(c) for c in comps))


if __name__ == "__main__":
    main()
