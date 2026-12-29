"""形近字几张表互相打架的检查：字对关系表、永不并组表、登记表 v2、类型人定覆盖、混用字表。

    python scripts/check_near_conflicts.py                  # 打印冲突清单与各类数量
    python scripts/check_near_conflicts.py --json           # 同样内容，near_conflicts/1 格式
    python scripts/check_near_conflicts.py --write          # 重写快照 doc/3-识字/near_conflicts.json 与文档里的数量标记块
    python scripts/check_near_conflicts.py --check          # 快照、文档数量与现算不一致返回 1（守卫 tests/guards/test_near_conflicts.py）
    python scripts/check_near_conflicts.py --hanzi <hanzi 仓>  # 另列两仓小表（pairkind、never_group）的差异，不进快照

只读、不联网、不改任何表。冲突种类见 `KINDS`；一对字可以同时犯几种，每种各记一条，所以 `counts.total` 是条数不是对数。
`hints` 是提示级，不算冲突。混用字只查 `layer=global`、`wenyi_kind=mixed` 的组（书级混用字由书配置管，不该改全局处理方式）。
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FORMAT = "near_conflicts/1"
SNAPSHOT = ROOT / "doc" / "3-识字" / "near_conflicts.json"
DOCS = (ROOT / "doc" / "3-识字" / "形近字组登记表.md", ROOT / "doc" / "4-定字" / "字组" / "README.md")
KINDS = {
    "c_but_variant": "字对关系表判 C（不同字），登记表却当同义（variant 组，或 near 组里归并成一个字）",
    "v_but_near": "字对关系表判 V（同义异体），登记表却当不同义（near）",
    "never_but_variant": "在永不并组表里，登记表却当同义",
    "never_but_v": "在永不并组表里，字对关系表却判 V",
    "two_types": "同一对字在几个组里定性不一样（既算异体又算形近）",
    "near_in_variant_component": "登记表记不同义，两个字却能经别的同义对连到一起",
    "mixed_image_methods": "混用字（只按文意判），所用的登记表组还挂着看图方法",
    "mixed_context_off": "混用字（只按文意判），所用的登记表组文意关着",
}
_BLOCK = re.compile(r"(<!-- near-counts:start -->\n).*?(<!-- near-counts:end -->)", re.S)


def key(a: str, b: str) -> str:
    return "".join(sorted((a, b)))


@dataclass
class Tables:
    """检查的输入；测试直接造。`groups`＝v2.json 的 groups，`wenyi`＝wenyi.json 的 groups。"""
    groups: dict
    kinds: dict = field(default_factory=dict)       # {对: (V|C, 来源, 备注)}
    never: set = field(default_factory=set)
    override: dict = field(default_factory=dict)    # {对: {type, note}}
    wenyi: dict = field(default_factory=dict)


def read_kinds(path: Path) -> dict[str, tuple[str, str, str]]:
    """{对: (V|C, 来源, 备注)}。关系取值走现役读口，来源与备注另读原行（同一对写了几行取最后一行，与读口一致）。"""
    from open_guji_cv.pair_kind import load_pair_kinds
    kinds = {key(*p): k for p, k in load_pair_kinds(path).items()}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        f = line.split("\t") + ["", ""]
        if not line.startswith("#") and len(f) >= 5 and f[0] and f[1] and key(f[0], f[1]) in kinds:
            out[key(f[0], f[1])] = (kinds[key(f[0], f[1])], f[3].strip(), f[4].strip())
    return out


def read_never(path: Path) -> set[str]:
    return {key(*p) for p in json.loads(path.read_text(encoding="utf-8"))["pairs"]}


def load_tables() -> Tables:
    from open_guji_cv.groups import near_registry, wenyi
    cfg = ROOT / "config"
    reg = near_registry.load(cfg / "near_groups" / "v2.json")
    over = json.loads((cfg / "near_groups" / "type_override.json").read_text(encoding="utf-8"))["types"]
    return Tables(groups={gid: {**g.raw, "type": g.type, "handling": g.handling} for gid, g in reg.groups.items()},
                  kinds=read_kinds(cfg / "dicts" / "variants.pairkind.tsv"),
                  never=read_never(cfg / "variants" / "never_group.json"),
                  override={key(*k): v for k, v in over.items() if len(k) == 2},
                  wenyi=wenyi.entries(cfg / "near_groups" / "wenyi.json"))


def group_pairs(groups: dict) -> dict[str, dict[str, set]]:
    """{对: {"same": {组…}, "near": {组…}}}：组内成员两两展开，按对的定性（`pair_types`）分；拆了小组的组只算同一小组的对。"""
    out: dict[str, dict[str, set]] = {}
    for gid, g in groups.items():
        for cs in ([x["chars"] for x in g["subgroups"]] if g.get("split") else [g["chars"]]):
            for a, b in itertools.combinations(sorted(set(cs)), 2):
                same = (g.get("pair_types") or {}).get(a + b, g["type"]) == "variant"
                out.setdefault(a + b, {"same": set(), "near": set()})["same" if same else "near"].add(gid)
    return out


def _adjacency(pairs: dict) -> dict[str, set]:
    adj: dict[str, set] = {}
    for p, v in pairs.items():
        if v["same"]:
            adj.setdefault(p[0], set()).add(p[1])
            adj.setdefault(p[1], set()).add(p[0])
    return adj


def _path(adj: dict, a: str, b: str) -> str:
    """同义对连成的图里 a 到 b 的最短路（同长取码位序），连不到为空串。"""
    seen, front = {a}, [a]
    while front:
        nxt = []
        for path in front:
            for c in sorted(adj.get(path[-1], ())):
                if c == b:
                    return path + c
                if c not in seen:
                    seen.add(c)
                    nxt.append(path + c)
        front = nxt
    return ""


def find_conflicts(t: Tables) -> list[dict]:
    pairs = group_pairs(t.groups)
    adj = _adjacency(pairs)
    items = []

    def add(pair, kind, gids, detail):
        items.append({"pair": pair, "kind": kind, "group": ",".join(sorted(gids)), "detail": detail})

    def said(p):
        k = t.kinds.get(p)
        s = f"字对表 {k[0]}（{k[1]}）" if k else "字对表没有"
        return s + (f"；type_override 记 {t.override[p]['type']}" if p in t.override else "")

    for p, v in pairs.items():
        kind = (t.kinds.get(p) or ("",))[0]
        if v["same"] and v["near"]:
            add(p, "two_types", v["same"] | v["near"], said(p))
        if v["same"]:
            if kind == "C":
                add(p, "c_but_variant", v["same"], said(p))
            if p in t.never:
                add(p, "never_but_variant", v["same"], said(p))
        elif kind == "V":
            add(p, "v_but_near", v["near"], said(p))
        elif _path(adj, *p):
            add(p, "near_in_variant_component", v["near"], f"经 {_path(adj, *p)} 相连；{said(p)}")
    for p in t.never:
        if (t.kinds.get(p) or ("",))[0] == "V":
            add(p, "never_but_v", (), said(p))
    for wid, w in t.wenyi.items():
        if w.get("wenyi_kind") != "mixed" or w.get("layer") != "global":
            continue
        gid = wid if wid in t.groups else w.get("parent")
        if gid not in t.groups:
            raise ValueError(f"混用字组 {wid} 在登记表里没有对应组（parent={gid!r}）")
        name = "".join(w["chars"])           # 大组里的混用字小组自带处理方式
        h = next((x["handling"] for x in t.groups[gid].get("subgroups") or () if x.get("handling") and set(w["chars"]) <= set(x["chars"])),
                 t.groups[gid]["handling"])
        if h["methods"]:
            add(name, "mixed_image_methods", [gid], f"混用字组 {wid}；挂着 {' '.join(h['methods'])}")
        if not h["context"]:
            add(name, "mixed_context_off", [gid], f"混用字组 {wid}；handling.context=false")
    order = list(KINDS)
    return sorted(items, key=lambda x: (order.index(x["kind"]), x["pair"], x["group"]))


def summarize(t: Tables) -> dict:
    items, gs = find_conflicts(t), t.groups.values()
    reg = sum("registry" in (g.get("src") or ()) for g in gs)
    return {
        "format": FORMAT,
        "counts": {"total": len(items), "by_kind": {k: sum(x["kind"] == k for x in items) for k in KINDS}},
        "hints": {"near_context_off": sum(g["type"] == "near" and not g["handling"]["context"] for g in gs)},
        "items": items,
        "registry": {"groups": len(gs), "registered": reg, "single": len(gs) - reg,
                     "variant": sum(g["type"] == "variant" for g in gs), "near": sum(g["type"] == "near" for g in gs),
                     "pairs": len({p for g in gs for p in g.get("pairs") or ()})},
    }


def dumps(s: dict) -> str:
    return json.dumps(s, ensure_ascii=False, indent=1) + "\n"


def counts_block(t: Tables, s: dict) -> str:
    """文档标记块的内容：登记表现数与各来源对数。"""
    L = lambda rel: json.loads((ROOT / "config" / rel).read_text(encoding="utf-8"))   # noqa: E731
    v2, r = L("near_groups/v2.json"), s["registry"]
    tab = {}
    typ = {"variant": 0, "near": 0}
    for g in t.groups.values():
        if g.get("registry"):
            tab[g["registry"]["table"]] = tab.get(g["registry"]["table"], 0) + 1
            typ[g["type"]] += 1
    src = v2["n_pairs_by_src"]
    vc = [sum(k[0] == x for k in t.kinds.values()) for x in "VC"]
    fmt = lambda d: "、".join(f"{k} {v:,}" for k, v in d.items())   # noqa: E731
    rows = [
        ("组", f"{r['groups']:,}＝注册 {r['registered']:,}（{fmt(tab)}）＋单立字对 {r['single']:,}"),
        ("类型", f"variant {r['variant']:,}（注册 {typ['variant']}）、near {r['near']:,}（注册 {typ['near']}；文意关着 {s['hints']['near_context_off']}）"),
        ("字对", f"{r['pairs']:,}（去重，同一对可有几个来源）"),
        ("来源 1 手工否决对", f"{src.get('hand', 0)} 对"),
        ("来源 2 字体自动表", f"{len(L('confusable_font_degraded.json')['pairs']):,} 对，取 τ≥{v2['font_tau']} 的 {src.get('font', 0)} 对"),
        ("来源 3 人裁表", f"{src.get('human', 0)} 对"),
        ("来源 4 形近字组表", f"{src.get('near_groups', 0)} 对"),
        ("来源 7 刻形判法字对", f"{src.get('shape', 0)} 对"),
        ("来源 8 字对关系表", f"V {vc[0]} 对（全部收进）；C {vc[1]} 对不作来源，只定 `dict.class`"),
        ("`dict.class`", fmt(v2["n_pairs_by_class"])),
        ("`scope`", fmt(v2["n_pairs_by_scope"])),
        ("各表互相冲突", f"{s['counts']['total']} 条，清单见 `doc/3-识字/near_conflicts.json`"),
    ]
    return ("（`python scripts/check_near_conflicts.py --write` 生成，勿手改）\n\n| 项 | 现数 |\n|---|---|\n"
            + "".join(f"| {a} | {b} |\n" for a, b in rows))


def fill(text: str, block: str, name: str = "") -> str:
    if len(_BLOCK.findall(text)) != 1:
        raise ValueError(f"{name} 里要恰好有一对 near-counts:start／near-counts:end 标记")
    return _BLOCK.sub(lambda m: m[1] + block + m[2], text)


def outputs() -> dict[Path, str]:
    """{文件: 应有内容}：快照与两份文档。"""
    t = load_tables()
    s = summarize(t)
    block = counts_block(t, s)
    return {SNAPSHOT: dumps(s), **{d: fill(d.read_text(encoding="utf-8"), block, d.name) for d in DOCS}}


def stale() -> list[str]:
    return [p.relative_to(ROOT).as_posix() for p, want in outputs().items()
            if not p.exists() or p.read_text(encoding="utf-8") != want]


def diff_hanzi(hanzi: Path) -> dict:
    """两仓小表差异：各自多出的对、关系不同的对。"""
    rel_k, rel_n = Path("config/dicts/variants.pairkind.tsv"), Path("config/variants/never_group.json")
    for r in (rel_k, rel_n):
        if not (hanzi / r).exists():
            raise FileNotFoundError(f"{hanzi / r} 不存在：--hanzi 要给 hanzi 仓的根目录")
    a, b = read_kinds(ROOT / rel_k), read_kinds(hanzi / rel_k)
    na, nb = read_never(ROOT / rel_n), read_never(hanzi / rel_n)
    return {"pairkind": {"cv_only": sorted(f"{p} {a[p][0]}" for p in a.keys() - b.keys()),
                         "hanzi_only": sorted(f"{p} {b[p][0]}" for p in b.keys() - a.keys()),
                         "differ": sorted(f"{p} cv={a[p][0]} hanzi={b[p][0]}" for p in a.keys() & b.keys() if a[p][0] != b[p][0])},
            "never_group": {"cv_only": sorted(na - nb), "hanzi_only": sorted(nb - na)}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true", help="按 near_conflicts/1 打印")
    ap.add_argument("--write", action="store_true", help="重写快照与文档标记块")
    ap.add_argument("--check", action="store_true", help="快照或文档数量过期返回 1")
    ap.add_argument("--hanzi", type=Path, help="hanzi 仓根目录：另列两仓小表差异")
    a = ap.parse_args(argv)
    if a.write:
        for p, text in outputs().items():
            p.write_text(text, encoding="utf-8", newline="\n")
        print(f"已写 {SNAPSHOT.relative_to(ROOT)} 与 {len(DOCS)} 份文档的数量")
        return 0
    if a.check:
        bad = stale()
        print("不一致：" + "、".join(bad) + "；重跑 python scripts/check_near_conflicts.py --write 再提交" if bad else "一致")
        return 1 if bad else 0
    s = summarize(load_tables())
    if a.hanzi:
        s["hanzi_diff"] = diff_hanzi(a.hanzi)
    if a.json:
        sys.stdout.write(dumps(s))
        return 0
    for k, text in KINDS.items():
        print(f"{k} {s['counts']['by_kind'][k]}：{text}")
        for x in s["items"]:
            if x["kind"] == k:
                print(f"  {x['pair']}  [{x['group']}]  {x['detail']}")
    print(f"冲突共 {s['counts']['total']} 条；提示：near 组文意关着 {s['hints']['near_context_off']} 组")
    for table, d in (s.get("hanzi_diff") or {}).items():
        for side, ps in d.items():
            print(f"{table} {side} {len(ps)}：{'、'.join(ps)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
