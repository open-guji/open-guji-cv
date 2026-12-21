#!/usr/bin/env python3
"""生成 config/dicts/ref_s2t.tsv：整理本「简体→繁体」逐字映射（CV4 2026-12-21）。

候选：OpenCC STCharacters 的 1:1（U+4E00–9FFF，每个简体字取第一个繁体）。
剔除（保持原样不转）：
  1. 手定 KEEP：一简多繁、且简体形本身是合法繁体字（于后干余征里台采凶辟…）；刻本俗写（况强决种）。
  2. 数据定：在「繁体整理本」里简体形占比 r=f(简)/(f(简)+f(繁)) ≥ 0.2 的字（丑咸占叶尸…：它们在繁体古籍里本来就出现，
     转了反而错）。真简体字（国进穷优…）在繁体语料里近乎 0，r≈0，保留转换。
用法：python3 scripts/gen_ref_s2t.py <繁体语料.txt>…  （语料 ≥ 数百万字，如殿本参校本、全唐文 kanripo、文渊阁 daizhige）
"""
import collections
import os
import sys

KEEP = set('于后干余征里台采凶辟冲郁范斗表卷只谷松云复向别系据折志须准几术吁获涂历价制发面况强决种')
R_MAX = 0.2


def main(corpora: list[str], out: str) -> None:
    import opencc
    d = os.path.join(os.path.dirname(opencc.__file__), "dictionary", "STCharacters.txt")
    cand = {}
    for line in open(d, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line or line.startswith("#"):
            continue
        k, v = line.split("\t")
        first = v.split()[0]
        if len(k) == 1 and len(first) == 1 and k != first and "\u4e00" <= k <= "\u9fff" and k not in KEEP:
            cand[k] = first
    cnt = collections.Counter()
    for f in corpora:
        cnt.update(ch for ch in open(f, encoding="utf-8").read() if "\u4e00" <= ch <= "\u9fff")
    vals = set(cand.values())
    rows, dropped = {}, []
    for k, v in cand.items():
        if k in vals:                       # 本身又是别字的繁体
            dropped.append((k, "也是别字繁体")); continue
        fs, ft = cnt[k], cnt[v]
        r = fs / (fs + ft) if fs + ft else 0.0
        if fs >= 20 and r >= R_MAX:
            dropped.append((k, f"繁体语料里 {fs} 次、占比 {r:.2f}")); continue
        rows[k] = v
    with open(out, "w", encoding="utf-8") as f:
        f.write("# 整理本（参校本）简体→繁体逐字映射（CV4 2026-12-21，随 utils/ref_script.py；scripts/gen_ref_s2t.py 生成）。\n"
                "# 来源：OpenCC STCharacters（Apache-2.0）每个简体字取第一个繁体，只收 U+4E00–9FFF 的 1:1；\n"
                "# 剔除：手定一简多繁与刻本俗写（KEEP）、在繁体古籍里本来就常见的字（丑咸占叶尸…，r≥0.2）。\n"
                "# 格式：简<TAB>繁。改这份会让走转繁的册整理本内容变、指纹跟着变，不要随手改。\n")
        for k, v in sorted(rows.items()):
            f.write(f"{k}\t{v}\n")
    print(len(cand), "候选 →", len(rows), "收录；剔除", len(dropped))
    print("剔除里数据定的：", "".join(k for k, why in dropped if "繁体语料" in why))


if __name__ == "__main__":
    main(sys.argv[1:], os.path.join(os.path.dirname(__file__), "..", "config", "dicts", "ref_s2t.tsv"))
