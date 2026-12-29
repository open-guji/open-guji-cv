# -*- coding: utf-8 -*-
"""生成 config/dicts/variants.pairkind.tsv（字对关系表，见 open_guji_cv/pair_kind.py）。

2026-12-28 起真源是 hanzi 仓的同名文件，本表照抄；要加行、改判先改 hanzi，再抄过来。本脚本只剩核对用（表里已有的行一律压过脚本名单）。

来源优先级：已有「人定」行（原样保留）> never_group.json（C）> CV4判 > A31初判（下面两张名单，按字义自动定）。
用法：python scripts/build_pair_kind.py           （重生成；表里已有的行一行不丢：脚本名单里没有的行——人定、CV3／CV4 登记、字典＋用户口头等——原样保留）
      python scripts/build_pair_kind.py --check   （只读：只报脚本会新增或改写哪些行，不写文件；有出入退出码 1）
（2026-12-24：以前脚本不认 --check、照样重写，把表从 368 行写成 236 行，丢了整批 V 登记。）
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "config" / "dicts" / "variants.pairkind.tsv"
NEVER = ROOT / "config" / "variants" / "never_group.json"

# A31 初判（2026-11-21）：只有 twedu／汉语大字典单一来源的对，按字义定。每项两个字连写。
V="變𠮓 䜿豎 㕘參 鳧鳬 明眀 㣲微 凟瀆 㝠冥 瓉瓚 攜𢹂 彝𢑴 象𧰼 䘏卹 竄𥨥 祇祗 䆒究 埤𡌨 隸𨽻 那郍 派𣲖 撰𢰅 漾𣻌 䝉蒙 厎底 狶豨 隱𨼆 䍐罕 侯𠋫 㓂寇 裦襃 選𨕖 䨇雙 涵𣹢 倚𠋣 麓𪋤 巂雟 彝𢑱 閻𨶒 濂濓 㝷尋 㳫沓 淫滛 棻𦯳 贑贛 慿憑 盡𥁞 弻弼 虗虛 傳𫝊 䴡麗 㓨刺 發𤼵 圖圗 確礭 瑣𤨏 䆳邃 妃𡚱 急𢚩 隸𨽾 㑹會 樹𣗳 裦褒 䜟讖 卑𤰞 䧟陷 䘮喪 㸃點 冡冢 䕫夔 䟦跋 敶陳 傚效 仝全".split()
C="辦辨 戴載 冐冑 摸模 晝畫 摳樞 壬王 朿束 閣閤 觧鮮 庭廷 脯酺 伺司 俸奉 壯牡 壙曠 土士 冐胄 例列 卣鹵 且旦 廬盧 卬卯 簿薄 儀義 昂昴 東柬 宄究 大太 曼蔓 戌戍 刀刁 管菅 丹舟 戊戌 爪瓜 閈閉".split()

# CV4 判（2026-11-23，GM3 复核全唐文异体闸时提出；依据见 config/dicts/variants.tsv 同日注释）。
# 巿(fú，韍)与市(shì)：形近不同义，edges.tsv 只有 zi:UCV／zi:link 字形统一类的边，不是异体，按文意判。
CV4_V = {"䕶護": "教育部異體字字典 護 A03894_012；全唐文 001:47:5:1",
         "蹖踳": "chǔn 义同踳（集韻、魏都賦李善注）；全唐文 013:106:4:20",
         "梁鿄": "鿄 U+9FC4 木部6画 liáng，梁省一点（TC-4A76、JARIB）；GM3 全唐文金标 11-24"}
CV4_C = {"巿市": "巿 fú＝韍、市 shì，形近不同义；全唐文异体闸复核 4 格",
         "潁頴": "頴 是 穎 的异体（moe／yitizi／unihan／hydzd 多源），潁 是水名（潁川），不同字；只有 hydzd 单源把 頴 记成 潁 的异体，不可靠；A31 初判 V 改 C（CV4 12-23，CV0 查出；康熙04 131:1:16a）",
         "着著": "部分义通用，需文意（通用於 zhuó（附著、穿）、zháo、zhāo（著數）、zhe（助詞）；著另有 zhù 的顯著／著作／撰述義是着所無，故不可無條件併為同字）；CV4 12-23 异体对体检，出处见 ai-team CV4/异体对体检-1223",
         "冡冢": "部分义通用，需文意（冡冢說文本為二字（冡=覆/蒙，冢=高墳），俗書二形混用，冡常被寫作冢的異體（冡宰＝冢宰、冡土等）；作墳塚義時可通，但冡另有獨立的「覆、蒙」義，不能當同字，需看文意。）；CV4 12-23 异体对体检，出处见 ai-team CV4/异体对体检-1223",
         "厎底": "部分义通用，需文意（厎本義柔石/砥（磨石、磨礪、平），另有致、定、至（厎績＝底績）義；底在「止、定、致」義上與厎通用，但底的最下部/底稿等義、厎的砥義各自獨立，不可當同字。）；CV4 12-23 异体对体检，出处见 ai-team CV4/异体对体检-1223",
         "巂雟": "部分义通用，需文意（子規／越巂（xī）義項二字互通，但巂另有 juàn、通『規』、周燕本義等獨立義，漢典不把雟列為巂異體，故不能當完全同字（把握中等））；CV4 12-23 异体对体检，出处见 ai-team CV4/异体对体检-1223",
         "乾漧": "部分义通用，需文意（『乾燥』義（gān）可通；乾另有 qián（乾卦、天、乾坤）獨立義，漧無，且乾↔干 另有關係，不能當同字）；CV4 12-23 异体对体检，出处见 ai-team CV4/异体对体检-1223",
         "濂濓": "查不实，暂不当同字（两字互列异体、用法同为水名/濂溪，但无独立第二出处直接证明同字，且濂另有「薄」义，本地另有 Unihan spoofing 标记，保守判查不实（倾向专名用字通用））；CV4 12-23 异体对体检，出处见 ai-team CV4/异体对体检-1223",
         "妄𡚶": "查不实，暂不当同字（仅见汉典/大字典一源，生僻 CJK-B 字，本地另有 𡚶↔寥 负边，不能硬判）；CV4 12-23 异体对体检，出处见 ai-team CV4/异体对体检-1223",
         "閻𨶒": "查不实，暂不当同字（仅汉典一源称其为閻之异体；教育部異體字典閻條頁未列𨶒，人名字無字書書證，判查不實）；CV4 12-23 异体对体检，出处见 ai-team CV4/异体对体检-1223",
         "耶𫆀": "查不实，暂不当同字（只有一個來源且為『疑同』，未查實；耶本身與邪另有部分通用關係，𫆀不宜併入）；CV4 12-23 异体对体检，出处见 ai-team CV4/异体对体检-1223",
         "㫪春": "查不实，暂不当同字（來源矛盾：㫪在字典裡既掛在春下、說明又寫是舂（春舂本是兩字）的異體；碑別字書歸春字，疑作『春』的俗寫，但字典不能直接證實，需對圖看字形/文意（引文是春還是舂）再判。）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "節莭": "部分义通用，需文意（莭多作節的艹頭俗寫（同音jié，可互換），但字書另有獨立義『草約/草節』，不是純異體，刻本中按文意判，多數應是節。）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "助𦔳": "查不实，暂不当同字（只有漢典一處（注明為人名用字）說同助，無第二獨立出處，且讀音lè怪異；本地twedu邊未能在教育部站複現。判不實，需對圖。）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "倡唱": "部分义通用，需文意（倡chàng義（倡導、倡和）與唱通用；但倡另有chāng音獨立義項（倡優樂人、娼妓、倡狂），唱亦有獨立義項（歌唱、唱名等），不能當同字，需文意判。）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "祖袓": "部分义通用，需文意（礻/衤混写使刻本中袓常作祖的俗写（教育部列为祖异体）；但袓本身另有独立字头与读音义(jù事好、jiē袓厲)，须文意判，多数语境应读祖）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "儋擔": "部分义通用，需文意（「负荷、肩挑」义通用（擔/担古作儋）；但儋另有地名（儋州、儋耳）、姓氏、人名等独立义，擔(dān/dàn)也有「担当」等义，不可一律互换）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "克𠑽": "部分义通用，需文意（𠑽是克與充兩字共用的俗寫形(同形異字)，不能無條件當克，須文意判是克還是充（辭書主要把它當充的俗字）。）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "㧾總": "部分义通用，需文意（㧾作為字書字有獨立義項(擊、拂塵)，僅在俗寫/碑別字層面與總(手旁訛作糸旁形)同形；刻本中多為總的俗寫，但不能當同字，需文意判。）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "洛𠗂": "部分义通用，需文意（𠗂本是「冰貌」(~凙)的獨立字，僅在碑刻中被誤寫作洛的訛體；刻本中若見於地名/水名多半是洛的訛寫，若為冰義則不是，需文意判。）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "儗擬": "部分义通用，需文意（比擬／擬度義通用（儗通擬）；儗另有僭越、疑滯、茂盛、佁儗、儓儗 及 yì 讀等獨立義，不能當同字，需文意判）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223",
         "仿彷": "部分义通用，需文意（仿佛／彷彿、相似義通用；仿另有仿效、仿宋、仿書（模仿義），彷另有 páng 彷徨、彷徉義，各有獨立義項）；CV4 12-23 异体对体检（单源偏弱第一批），出处见 ai-team CV4/异体对体检-1223"}

HEAD = ("# 字对关系表：V 同义异体 / C 不是同一个字（纯形近、通假、只有部分义相通）。真源是 hanzi 仓同名文件（2026-12-28 起），本份照抄，不在这里单改；说明见 open_guji_cv/pair_kind.py，核对 python scripts/check_near_conflicts.py --hanzi <hanzi 仓>。\n"
        "# 字甲\t字乙\tV|C\t来源\t备注\n")


def _pair(s):
    cs = list(s)
    assert len(cs) == 2, s
    return tuple(sorted(cs))


# CV3 看图判的 V 对（来源 CV3判）：关系图原本没边、刻本图上确认同字的补边
CV3_V = {
    "𬒳被": "异体字字典 TVAR-A03718 被之异体（hanzi 边 zi:link）；脉经 5:11:12:8 整理本 𬒳、库首位 被，本书被刻例多；CV3 12-11",
    "㸔看": "异体字字典 看之异体（hanzi 边 zi:link）；脉经 6:7:8:3 图上为看（手下目）；CV3 看图 12-11",
}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="只读：只报会改什么，不写文件；有出入退出码 1")
    args = ap.parse_args(argv)
    rows = {}
    existing_kept: set = set()
    old_keys: set = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            f = line.split("\t")
            if len(f) >= 4 and not line.startswith("#"):
                old_keys.add(tuple(sorted((f[0], f[1]))))
    for s in V:
        rows[_pair(s)] = ("V", "A31初判", "")
    for s in C:
        rows[_pair(s)] = ("C", "A31初判", "")
    for s, note in CV4_V.items():
        rows[_pair(s)] = ("V", "CV4判", note)
    for s, note in CV4_C.items():
        rows[_pair(s)] = ("C", "CV4判", note)
    for s, note in CV3_V.items():
        rows[_pair(s)] = ("V", "CV3判", note)
    if NEVER.exists():
        for p in json.loads(NEVER.read_text(encoding="utf-8")).get("pairs", []):
            if len(p) == 2 and p[0] != p[1]:
                rows[_pair("".join(p))] = ("C", "never_group", "")
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            f = line.split("\t")
            if len(f) >= 4 and not line.startswith("#"):
                key = tuple(sorted((f[0], f[1])))
                if True:                                        # 表里已有的行一律压过脚本名单（人定、别人登记的、改过说明的），脚本只补缺行
                    rows[key] = (f[2], f[3], f[4] if len(f) > 4 else "")
                    existing_kept.add(key)
    # 与手工语义表（variants.tsv，人工确认）直接矛盾的 C 对不写，留给人定（例：回/迴，never_group 说不是、手工表说是）
    manual = {}
    for line in (ROOT / "config" / "dicts" / "variants.tsv").read_text(encoding="utf-8").splitlines():
        f = line.split("\t")
        if len(f) >= 2 and not line.startswith("#"):
            manual[f[0]] = f[1]
    for key in [k for k, v in rows.items() if v[0] == "C" and v[1] != "人定"
                and (manual.get(k[0]) == k[1] or manual.get(k[1]) == k[0])]:
        print("与手工表矛盾，未写入:", "".join(key))
        del rows[key]
    lost = old_keys - set(rows)                                  # 「与手工表矛盾」删的是脚本自己生成的 C 行；表里已有的行只许增不许减
    orient = {}
    order = {}                                                   # 保持现表的行序，新增的行排在后面（不为排序制造整表 diff）
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            f = line.split("\t")
            if len(f) >= 4 and not line.startswith("#"):
                order.setdefault(tuple(sorted((f[0], f[1]))), len(order))
                orient.setdefault(tuple(sorted((f[0], f[1]))), (f[0], f[1]))
    keys = sorted(rows, key=lambda k: (order.get(k, len(order)), k))
    lines = [HEAD] + [f"{orient.get(k, k)[0]}\t{orient.get(k, k)[1]}\t{rows[k][0]}\t{rows[k][1]}\t{rows[k][2]}\n" for k in keys]
    text = "".join(lines)
    if lost:
        print("会丢掉表里已有的行，不写：", " ".join("".join(k) for k in sorted(lost)))
        raise SystemExit(1)
    if args.check:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print(f"{OUT.name}: {'与现表一致' if same else '与现表有出入（只读，未写）'}；现 {len(old_keys)} 行、生成后 {len(rows)} 行")
        raise SystemExit(0 if same else 1)
    OUT.write_text(text, encoding="utf-8")
    nv = sum(1 for v in rows.values() if v[0] == "V")
    print(f"{OUT.name}: V {nv}、C {len(rows) - nv}")


if __name__ == "__main__":
    main()
