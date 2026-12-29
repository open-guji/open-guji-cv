"""形近字组登记表 `config/near_groups/v2.json`（格式 `near_groups/2`）的确定性生成。schema 与六处来源见
`doc/3-识字/形近字组登记表.md`，读口 `open_guji_cv/groups/near_registry.py`。

    python scripts/build_near_groups_v2.py                     # 重写 config/near_groups/v2.json（只读仓内来源）
    python scripts/build_near_groups_v2.py --check             # 只比对，与提交的不一致返回 1（tests/groups/test_near_registry.py 同款守卫）

    # 书级版本：再并上一本书的 pair_clf 分类器文件、书配置里的 glyph_near 组（都在数据目录，不进仓），写到仓外
    python scripts/build_near_groups_v2.py --pair-clf <书>=<数据目录>/config/groups/pair_clf.json \\
        --glyph-near <书>=<册配置.yaml 或 groups 的 json> --out <数据目录>/config/near_groups/v2.json

仓内六处来源里五处在仓里（手工否决对 `config/near_groups/registry.json` 的 `veto_pairs`／`veto_pair_groups`（原 hand.json，12-04 并入）、字体表、人裁表、`near_groups.json`、注册字组表），第六处 pair_clf 的对是书级文件，
只在带 `--pair-clf` 时并进来；提交的 v2.json 不带任何书级输入，所以 `books` 全空。

合并规则：
- 注册字组表（`groups/registry.py` 的 `FLOW_GROUPS`；组数据真源 `config/near_groups/registry.json`，FlowSpec 在 registry.py）每组一条，组 id 照旧；
- 字对来源（手工、人裁、字体 τ≥`confusable.FONT_TAU`、`near_groups.json`、书级 pair_clf）按无序对去重，`src` 记全部来源；
  两个字同在某个注册组里的对挂到那个组（同在几个组就挂几个）的 `pairs` 下，其余每对单立一组，id 为 `p:<两字按码位序>`；
- 剔除名单 `config/near_groups_drop.tsv` 里的对，没有手工／人裁／刻形（shape）来源的不收（同 `build_near_groups.py merge`）；
- 单立字对组的类型**派生**（2026-11-30 Sheldon 同意，不再从「`near_groups.json` 的 src 有没有 variant」推）：这一对的
  `dict.class` 是 `same`（人定字对表判 V，或关系库里 ≥2 个字典家族认异体，或有刻本实证边）→ variant，其余 → near；
  再叠 `config/near_groups/type_override.json` 的人工覆盖（2026-11-28 Sheldon：pair_clf 来的 侣侶 记 variant、凊淸 保持 near）；
  字对关系表（真源 hanzi 仓）与永不并组表已判的对以那两张表为准，压过 type_override（2026-12-28）；
- **一对字只有一种定性**（2026-12-28）：组可以混类，对不可以。组内某对的定性与组的 `type` 不同，写进该组的 `pair_types`
  （`decide_pair_types`：两张人定表 > 混用字＝near > type_override > near 组里归并成一个字的＝variant > 组类型，near 优先）；
- **小组**（2026-12-28）：`config/near_groups/subgroups.json` 把凑在一起的大组拆成真正相关的小组（写进 `subgroups`，`split: true`，
  不在同一小组的两个字当作没有关系）；`wenyi.json` 里带 `parent` 的全书混用组（冑胄 千干 戍戌）并成所属大组的一个小组，
  自带「只按文意」的处理方式。大组的 id、判法、模型都不动；
- 每个字对带两个派生字段（同日）：`dict`＝字典与人定怎么说（`pair_dict`），`scope`＝这对字为什么像、在多大范围内像
  （`pair_scope`：font 字体级／ids 结构级／books 只在 `scope_books` 这几部书的刻形里近／hand 人工登记／none）。
  证据来自人定字对表 `config/dicts/variants.pairkind.tsv`、关系库核心包 `config/hanzi/core/edges.tsv`（按来源家族去重，
  `hanzi/families.py`）、字体形近表全表与 `config/ids/` 两张形近对表；**这几张表改了也要重跑本脚本**。现役读口不读这三样；
- 来源 7（2026-11-28）`config/near_groups/shape_pairs.json`：第四步书级刻形判法挂着、别处没登记的字对（史记 之矣），
  src＝`shape`，只为 3b `glyph_near` 的书配置能 `ref` 到一个组；现役读口按 src 取 hand／human／font，不读它。
- 类型只有 `variant`（异体，同义异码）与 `near`（形近异义）两类（2026-11-28 Sheldon 定，不再有 fold）：注册组 kind=variant →
  variant，其余 → near（原「fold」组，即带 `families` 的 near_form 组，归 near；组内异体归并照旧写在 `fold` 字段）。
- 每组的处理方式 `handling`（2026-11-28 Sheldon 定「每组自定」）：先按缺省规则（`default_handling`，即现役行为）生成，
  再拿人定表 `config/near_groups/handling.json` 逐键盖；字段与规则见 `doc/3-识字/形近字组登记表.md` 第三节。

本脚本只生成表。第二期（2026-11-28）起 `confusable.NEVER_MATCH_FAMILIES`／`partners()` 从本表派生，所以手工表不能再从
`confusable` 读（会读回自己），改读真源（注册字组表 `config/near_groups/registry.json` 的 `veto_pairs`／`veto_pair_groups`，12-04 起；原 `hand.json`）；改了任何来源都要重跑本脚本，否则现役护栏跟不上。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FORMAT = "near_groups/2"
OUT = ROOT / "config" / "near_groups" / "v2.json"
TYPES = {"near": "形近异义（组内是不同的字；组内若另有某字的异体，`fold` 字段把异体归到它归的字）",
         "variant": "异体，同义异码（组内是同一个字的不同码位／写法）"}
#: `handling` 的键（次序即写进表的次序）；`note` 只在人定表写了时带上
HANDLING_KEYS = ("methods", "context", "aspect", "action", "threshold")
ACTIONS = ("admit", "evidence")
#: 3b 看图方法里，现役第四步会因它的结论放行或改字的（stroke_veto 只降审；near_knn 挂保留伪组 `_guard`，不对应登记表组）
ADMIT_METHODS = frozenset({"cnn_small", "rr_shape", "wu_shape", "hou_shape", "part_shape", "pair_shape", "book_knn"})
#: 第四步 group_flow 里看图的解法：`groups/flow.IMG_SOLVERS` 加 `near_p`（读 3b cnn_small 的校准 p）
FLOW_IMG_EXTRA = frozenset({"near_p"})
HANDLING = ROOT / "config" / "near_groups" / "handling.json"
SUBGROUPS = ROOT / "config" / "near_groups" / "subgroups.json"
#: 混用字小组的处理方式：只按文意，不配看图方法（用户 11-27、12-14、12-23 定）
MIXED_HANDLING = {"methods": [], "context": True, "aspect": False, "action": "evidence", "threshold": None}
PAIR_PREFIX = "p:"
#: `dict.class` 的取值（字典与人定对一对字的说法，次序即 `n_pairs_by_class` 的次序）
DICT_CLASSES = {"same": "同一个字：人定字对表判 V，或 ≥2 个字典家族认异体，或有刻本实证边",
                "one": "只有一个字典家族认异体（要人看）",
                "related": "有关系但不等同：简繁、部件类推、通假、形近易混，或只有非字典来源说是异体",
                "veto": "人定不是同一个字（字对表判 C，或有永不并组的负边）；这时若 fams／other 非空，就是字典把它列成了异体",
                "none": "字典没有任何关系"}
#: `scope` 的取值（这对字为什么像，按这个次序取第一个成立的）
SCOPES = {"font": "字体级：字体形近表里有（任何书都像）",
          "ids": "结构级：IDS 形近对表里有",
          "books": "只在 scope_books 这几部书的刻形里近（从该书字形库挖出，或该书按对分类器登记）",
          "hand": "人工登记（手工表、人裁表、刻形判法字对），没有上面几种证据",
          "none": "没有字形证据（只因异体关系登记）"}
DOC = ("形近字组登记表（scripts/build_near_groups_v2.py 生成，勿手改；读口 open_guji_cv/groups/near_registry.py，"
       "schema 与来源见 doc/3-识字/形近字组登记表.md）。groups 的键是组 id：注册字组表的组 id 照旧，其余字对单立 p:<两字>。"
       "src：registry＝注册字组表、hand＝config/near_groups/registry.json 的 veto_pairs／veto_pair_groups（手工核过的形近否决对，原 hand.json）、human＝config/confusable_human.json、"
       "font＝字体形近表 τ≥font_tau、near_groups＝config/near_groups.json、"
       "shape＝config/near_groups/shape_pairs.json（第四步书级刻形判法的字对，只给 3b ref，现役护栏与分流不读）、"
       "pair_clf:<书>＝该书的按对分类器文件。"
       "type 只有 near（形近异义）与 variant（异体，同义异码）两类；fold＝组内异体 → 它归的字（near 组里的异体归并）。"
       "单立字对组的 type 从该对的 dict.class 派生（same → variant，其余 near；type_override.json 人定覆盖，字对关系表与永不并组表再盖）。"
       "pair_types＝组内定性与组 type 不同的对（一对字全表只有一种定性，按对判断看它，不看组 type）；"
       "subgroups＝组内的小组（混用字小组带 wenyi 与自己的 handling），split 为 true 时不在同一小组的两个字没有关系；"
       "context_from＝handling.context 的来由（flow 第四步方法里有文意、hand 人定、default 缺省）。"
       "字对的派生字段：dict＝字典与人定怎么说（class 见 dict_classes；fams 认异体的字典家族、human 人定字对表 V／C、"
       "distinct 有永不并组负边、other 别的关系）；scope＝为什么像（见 scopes），scope 为 books 时 scope_books 列出是哪几部书。"
       "methods＝第四步 group_flow 的方法数组（按顺序）；handling＝本组处理方式：handling.methods 允许用的 3b 看图方法"
       "（[]＝不做字形区分）、context 收尾走不走文意、aspect 4d 宽高比一路开不开、action admit（看图结论可放行／改字）或 evidence"
       "（只出证据）、threshold 组门槛（null 未定）；缺省规则见文档，人定值在 config/near_groups/handling.json。"
       "books＝按书覆盖（哪本书开哪些方法、用哪个模型文件）。")


def pair_key(a: str, b: str) -> str:
    """无序字对的键：两字按码位序拼起来（同 `pair_clf.pair_key`）。"""
    return "".join(sorted((a, b)))


# ── 读仓内来源 ──────────────────────────────────────────────────────


def read_drop(path: Path) -> set[str]:
    out = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                k = line.split("\t", 1)[0].strip()
                if len(k) == 2:
                    out.add(pair_key(k[0], k[1]))
    return out


def repo_pair_sources(root: Path = ROOT) -> dict[str, dict]:
    """仓内字对来源（手工、人裁、字体、near_groups.json、刻形判法字对 shape）→ {对: {"src": {标签…}, …附带字段}}。"""
    from open_guji_cv.clustering.confusable import FONT_TAU, hand_pairs
    cfg = root / "config"
    acc: dict[str, dict] = {}

    def add(a: str, b: str, tag: str, **extra):
        if a == b:
            return
        e = acc.setdefault(pair_key(a, b), {"src": set()})
        e["src"].add(tag)
        e.update(extra)

    for a, b in hand_pairs(cfg / "near_groups" / "registry.json"):   # 否决对真源（注册字组表 veto_pairs，原 hand.json）；confusable.NEVER_MATCH_FAMILIES 反过来从本表派生
        add(a, b, "hand")
    human = json.loads((cfg / "confusable_human.json").read_text(encoding="utf-8")).get("pairs", {})
    for k in human:
        if len(k) == 2:
            add(k[0], k[1], "human")
    font = json.loads((cfg / "confusable_font_degraded.json").read_text(encoding="utf-8"))
    for k, v in (font.get("pairs") or {}).items():
        if len(k) == 2 and float(v) >= FONT_TAU:
            add(k[0], k[1], "font", font=round(float(v), 4))
    ng = json.loads((cfg / "near_groups.json").read_text(encoding="utf-8"))
    for k, e in (ng.get("pairs") or {}).items():
        if len(k) == 2:
            extra = {"ng_src": sorted(e.get("src") or ()), "core": bool(e.get("core"))}
            if e.get("near"):
                extra["near"] = dict(sorted(e["near"].items()))
            add(k[0], k[1], "near_groups", **extra)
    shape = cfg / "near_groups" / "shape_pairs.json"            # 来源 7：第四步书级刻形判法的字对，只进登记表（2026-11-28）
    if shape.exists():
        for e in json.loads(shape.read_text(encoding="utf-8")).get("pairs") or ():
            add(str(e["a"]), str(e["b"]), "shape")
    from open_guji_cv.pair_kind import load_pair_kinds        # 来源 8（2026-12-24，CV3）：人定字对表的 V 行——同义异体登记在这张表，
    for k, kind in load_pair_kinds(cfg / "dicts" / "variants.pairkind.tsv").items():   # 不进候选就进不了 v2，is_variant_pair 读不到（㸔看 被𬒳 踳蹖 曾因此不生效）
        if kind == "V" and len(k) == 2:
            a, b = sorted(k)
            add(a, b, "pairkind_v")
    drop = read_drop(cfg / "near_groups_drop.tsv")
    return {k: e for k, e in acc.items() if not (k in drop and not {"hand", "human", "shape", "pairkind_v"} & e["src"])}


def repo_pair_evidence(keys, root: Path = ROOT) -> dict[str, dict]:
    """字对 → 仓内各表对它的说法 `{fams, other, distinct, human, font, ids}`（只含非空的键），给 `build(evidence=)`。

    - `fams`／`other`／`distinct`：关系库核心包 `config/hanzi/core/edges.tsv`（`hanzi.families.pair_evidence`）；
    - `human`：人定字对表 `config/dicts/variants.pairkind.tsv` 的 V／C；
    - `font`：字体形近表全表里的分（表只存 ≥ 它的 cutoff 的对，不看 `FONT_TAU`）；`ids`：`config/ids/` 两张形近对表里有。"""
    from open_guji_cv.hanzi.families import pair_evidence
    from open_guji_cv.hanzi.schema import NEAR_FILES
    from open_guji_cv.pair_kind import load_pair_kinds
    cfg = root / "config"
    keys = sorted(set(keys))
    want = {frozenset(k) for k in keys}
    ev = pair_evidence(want, cfg / "hanzi" / "core" / "edges.tsv")
    kinds = load_pair_kinds(cfg / "dicts" / "variants.pairkind.tsv")
    font = {frozenset(k): float(v) for k, v in
            (json.loads((cfg / "confusable_font_degraded.json").read_text(encoding="utf-8")).get("pairs") or {}).items()
            if len(k) == 2}
    ids: set[frozenset] = set()
    for rel in NEAR_FILES.values():
        f = root / rel
        if not f.exists():
            continue
        with f.open(encoding="utf-8") as fh:
            for line in fh:
                c = line.split("\t", 2)
                if len(c) >= 2 and frozenset((c[0], c[1])) in want:
                    ids.add(frozenset((c[0], c[1])))
    out: dict[str, dict] = {}
    for key in keys:
        k = frozenset(key)
        e = ev.get(k)
        rec: dict = {}
        if e and e.fams:
            rec["fams"] = list(e.fams)
        if e and e.other:
            rec["other"] = list(e.other)
        if e and e.distinct:
            rec["distinct"] = True
        if k in kinds:
            rec["human"] = kinds[k]
        if k in font:
            rec["font"] = round(font[k], 4)
        if k in ids:
            rec["ids"] = True
        if rec:
            out[key] = rec
    return out


def pair_dict(ev: dict | None) -> dict:
    """一对字的 `dict` 字段：字典与人定怎么说。`class` 见 `DICT_CLASSES`；其余键只在非空时带。
    人定优先：字对表判 C 或有永不并组负边 → veto（哪怕字典多家说是异体）；判 V → same。"""
    from open_guji_cv.hanzi.families import confirmed
    ev = ev or {}
    fams, other = list(ev.get("fams") or ()), list(ev.get("other") or ())
    if ev.get("human") == "C" or ev.get("distinct"):
        cls = "veto"
    elif ev.get("human") == "V" or confirmed(fams):
        cls = "same"
    elif fams:
        cls = "one"
    elif other:
        cls = "related"
    else:
        cls = "none"
    out: dict = {"class": cls}
    if fams:
        out["fams"] = fams
    if ev.get("human"):
        out["human"] = ev["human"]
    if ev.get("distinct"):
        out["distinct"] = True
    if other:
        out["other"] = other
    return out


def pair_scope(e: dict, ev: dict | None) -> tuple[str, list[str]]:
    """一对字的 `scope`（见 `SCOPES`，按次序取第一个成立的）与 `scope_books`（只在 scope 为 books 时非空）。
    书来自 `near_groups.json` 的 `lib:<书>`（该书字形库挖出）和书级的 `pair_clf:<书>`。"""
    ev = ev or {}
    src = set(e.get("src") or ()) | set(e.get("ng_src") or ())
    if ev.get("font") or e.get("font"):
        return "font", []
    if ev.get("ids"):
        return "ids", []
    books = sorted({s.split(":", 1)[1] for s in src if s.startswith(("lib:", "pair_clf:"))})
    if books:
        return "books", books
    if src & {"hand", "human", "shape"}:
        return "hand", []
    return "none", []


def registry_groups() -> list[dict]:
    """注册字组表 `FLOW_GROUPS` → [{id, chars, type, name, fold, canon, methods…, registry}]，按组 id 排序。"""
    from open_guji_cv.groups import registry as R
    tables = {"GROUPS": R.GROUPS, "CODEPOINT_GROUPS": R.CODEPOINT_GROUPS, "SHAPE_GROUPS": R.SHAPE_GROUPS,
              "OPT_IN_GROUPS": R.OPT_IN_GROUPS}
    default = set(R.generic_flow_names())
    out = []
    for gid in sorted(R.FLOW_GROUPS):
        g = R.FLOW_GROUPS[gid]
        f = g.flow
        fams = tuple(f.families) if f and f.families else ()
        fold = {c: fam[0] for fam in fams for c in fam[1:]}
        typ = "variant" if g.kind == "variant" else "near"     # 只分两类（2026-11-28）；原 fold 组归 near，异体归并仍在 `fold`
        rec = {"id": gid, "chars": sorted(g.members), "type": typ, "name": g.name}
        if fold:
            rec["fold"] = dict(sorted(fold.items()))
            rec["families"] = list(fams)
        pv = R.PROVISIONAL.get(gid)
        if pv is not None:
            rec["canon"] = pv.to
        rec["methods"] = list(f.solvers) if f else []
        if f:
            rec["combine"] = f.combine
            if f.review_methods:
                rec["review_methods"] = list(f.review_solvers)
            if fams:
                rec["form_methods"] = list(f.form_solvers)
        rec["registry"] = {"table": next(t for t, d in tables.items() if gid in d), "kind": g.kind,
                           "config_dir": g.config_dir, "overlaps": list(g.overlaps), "default_flow": gid in default}
        out.append(rec)
    return out


# ── 书级来源（数据目录，不进仓）────────────────────────────────────────


def book_pair_clf(book: str, path: Path) -> tuple[dict[str, dict], dict[str, object]]:
    """书级 pair_clf 文件 → (字对来源, {对: 档})。档：0–3 或 "context"。"""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    src: dict[str, dict] = {}
    tiers: dict[str, object] = {}
    for k, p in (d.get("pairs") or {}).items():
        a, b = str(p.get("a") or k[0]), str(p.get("b") or k[1:])
        key = pair_key(a, b)
        tiers[key] = p.get("tier")
        src[key] = {"src": {f"pair_clf:{book}"}}
    for s in d.get("context") or ():
        if len(s) >= 2:
            key = pair_key(s[0], s[1:])
            tiers.setdefault(key, "context")
            src.setdefault(key, {"src": {f"pair_clf:{book}"}})
    return src, tiers


def book_glyph_near(path: Path) -> dict:
    """册配置（yaml）或 groups 的 json → glyph_near 的 groups dict。"""
    text = Path(path).read_text(encoding="utf-8")
    if str(path).endswith((".yaml", ".yml")):
        import yaml
        d = yaml.safe_load(text) or {}
    else:
        d = json.loads(text)
    for k in ("params", "glyph_near", "groups"):
        if isinstance(d, dict) and k in d:
            d = d[k]
    return dict(d or {})


# ── 合表 ──────────────────────────────────────────────────────────────


def _merge_pair(dst: dict, e: dict) -> None:
    dst["src"] = sorted(set(dst.get("src") or ()) | set(e["src"]))
    for k, v in e.items():
        if k != "src":
            dst[k] = v


def read_type_override(path: Path) -> dict[str, str]:
    """单立字对组的类型人定覆盖 `config/near_groups/type_override.json` → {对: 类型}（键按码位序重排）。没有文件 → {}。"""
    if not Path(path).exists():
        return {}
    out = {}
    for k, e in (json.loads(Path(path).read_text(encoding="utf-8")).get("types") or {}).items():
        t = str(e["type"] if isinstance(e, dict) else e)
        if t not in TYPES:
            raise ValueError(f"{path}：{k} 的 type {t!r} 不认识（应为 {sorted(TYPES)}）")
        out[pair_key(k[0], k[1:])] = t
    return out


def read_decided(root: Path = ROOT) -> dict[str, str]:
    """两张人定表对字对的判定 → {对: 类型}：字对关系表 V → variant、C → near；永不并组表 → near（与 V 打架时 near）。"""
    from open_guji_cv.pair_kind import load_pair_kinds
    cfg = Path(root) / "config"
    out = {pair_key(*k): ("variant" if v == "V" else "near")
           for k, v in load_pair_kinds(cfg / "dicts" / "variants.pairkind.tsv").items()}
    for a, b in json.loads((cfg / "variants" / "never_group.json").read_text(encoding="utf-8"))["pairs"]:
        out[pair_key(a, b)] = "near"
    return out


def read_subgroups(path: Path = SUBGROUPS) -> dict[str, list[str]]:
    """人定小组 `config/near_groups/subgroups.json` → {注册组 id: [小组的字…]}。没有文件 → {}。"""
    if not Path(path).exists():
        return {}
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return {gid: [str(x) for x in e["subgroups"]] for gid, e in (doc.get("groups") or {}).items()}


def read_mixed(path: Path = ROOT / "config" / "near_groups" / "wenyi.json") -> dict[str, dict]:
    """`wenyi.json` 里所有书通用的混用字组 → {组 id: {"chars": 字, "parent": 所属注册组或 None}}。"""
    from open_guji_cv.groups import wenyi
    return {gid: {"chars": "".join(e["chars"]), "parent": e.get("parent")} for gid, e in wenyi.entries(path).items()
            if e.get("wenyi_kind") == "mixed" and e.get("layer") == "global"}


def group_subgroups(groups: dict[str, dict], split: dict[str, list[str]], mixed: dict[str, dict]) -> None:
    """就地写 `subgroups`／`split`。小组：{"chars": [按码位序], 混用字另带 "wenyi": 组 id 与 "handling"}。
    拆了的组（`split`）每个成员都要落在某个小组里，否则报错。"""
    for gid in sorted(set(split) | {m["parent"] for m in mixed.values() if m["parent"]}):
        if gid not in groups:
            raise ValueError(f"小组所属的组 {gid} 登记表里没有")
        g, mem = groups[gid], set(groups[gid]["chars"])
        subs = [{"chars": sorted(m["chars"]), "wenyi": wid, "handling": {**MIXED_HANDLING, "methods": []}}
                for wid, m in sorted(mixed.items()) if m["parent"] == gid]
        subs += [{"chars": sorted(cs)} for cs in split.get(gid, ())]
        for x in subs:
            if len(x["chars"]) < 2 or not set(x["chars"]) <= mem:
                raise ValueError(f"组 {gid} 的小组 {''.join(x['chars'])} 不对：至少两个字，且都要是组员")
        if len({tuple(x["chars"]) for x in subs}) != len(subs):
            raise ValueError(f"组 {gid} 的小组有重复")
        if gid in split:
            left = mem - {c for x in subs for c in x["chars"]}
            if left:
                raise ValueError(f"组 {gid} 拆了小组，但 {''.join(sorted(left))} 不在任何小组里")
            g["split"] = True
        g["subgroups"] = subs


def group_pairs(g: dict) -> list[str]:
    """一组里算得上「一对」的字对（拆了小组的只算同一小组的）。"""
    import itertools
    sets = [x["chars"] for x in g["subgroups"]] if g.get("split") else [g["chars"]]
    return sorted({pair_key(a, b) for cs in sets for a, b in itertools.combinations(sorted(set(cs)), 2)})


def decide_pair_types(groups: dict[str, dict], decided: dict[str, str], override: dict[str, str], mixed: dict[str, dict]) -> None:
    """就地写 `pair_types`：每对字全表只有一种定性（次序见模块头），与组 `type` 不同的才写。"""
    mx = [set(m["chars"]) for m in mixed.values()]
    where: dict[str, list[str]] = {}
    for gid, g in groups.items():
        for k in group_pairs(g):
            where.setdefault(k, []).append(gid)
    for k, gids in where.items():
        gs = [groups[x] for x in gids]
        if any(k[0] in m and k[1] in m for m in mx):
            t = "near"
        elif k in decided or k in override:
            t = decided.get(k) or override[k]
        elif any(g["type"] == "near" and g.get("fold") and g["fold"].get(k[0], k[0]) == g["fold"].get(k[1], k[1]) for g in gs):
            t = "variant"
        else:
            t = "near" if any(g["type"] == "near" for g in gs) else "variant"
        for g in gs:
            if g["type"] != t:
                g.setdefault("pair_types", {})[k] = t


def _flow_img() -> frozenset:
    from open_guji_cv.groups.flow import IMG_SOLVERS
    return frozenset(IMG_SOLVERS) | FLOW_IMG_EXTRA


def flow_solvers(gid: str | None) -> list[str]:
    """注册组主数组里搬进 3b 的只看图解法 → `flow_solver.<解法>` 方法名（按 `flow_solver.SOLVERS` 次序）。"""
    if not gid:
        return []
    from open_guji_cv.groups.near_methods.flow_solver import SOLVERS, _main_method
    return [f"flow_solver.{s}" for s in SOLVERS if (m := _main_method(gid, s)) is not None and m.needs_patch]


def default_handling(g: dict, methods: list | None = None, gid: str | None = None) -> dict:
    """一组的缺省处理方式（＝现役行为，2026-11-28）：
    - `methods`：注册组里有只吃字块图的方法（`shape_stage.shape_methods`）→ flow_shape（5a.2 字组看图判法，结构拆分 A4）；
      主数组里有搬进 3b 的只看图解法 → 各 `flow_solver.<解法>`（4d 清理，2026-11-28）；
      各组都许 pair_clf（5a.3 按书字对分类器，挂哪对由书的分类器文件定，A4）与 group_disc（同一份文件的多成员版，Q4）；别的看图方法要人定，写在 handling.json；
    - `context`：形近异义（near）组 → true（不同的字，缺省许按文意判；2026-12-28）；异体组看第四步 group_flow 的方法
      （`methods`／`review_methods`／`form_methods`）里有没有文意 `ctx`；
    - `aspect`：false（现役宽高比只有 seed_admit `_fold_pass` 对日曰一组，日曰在 handling.json 里定 true）；
    - `action`：group_flow 有看图解法（`flow.IMG_SOLVERS`＋`near_p`），或 `methods` 里有现役会放行／改字的 3b 方法
      （`ADMIT_METHODS`）→ admit，否则 evidence；
    - `threshold`：null。
    `methods` 给了就按它算 action（人定表里写了 methods 没写 action 时用）。"""
    flow = set(g.get("methods") or ()) | set(g.get("review_methods") or ()) | set(g.get("form_methods") or ())
    if methods is None:
        from open_guji_cv.groups.shape_stage import shape_methods
        methods = (["flow_shape"] if gid and shape_methods(gid) else []) + flow_solvers(gid) + ["pair_clf", "group_disc"]
    ms = list(methods)
    admit = bool(flow & _flow_img()) or bool(set(ms) & ADMIT_METHODS)
    return {"methods": ms, "context": g.get("type") == "near" or "ctx" in flow, "aspect": False, "action": "admit" if admit else "evidence",
            "threshold": None}


def read_handling(path: Path) -> dict[str, dict]:
    """人定处理方式 `config/near_groups/handling.json` → {组 id: {键: 值}}（只含写了的键）。没有文件 → {}。
    键、方法名、取值不认识就报错。"""
    if not Path(path).exists():
        return {}
    from open_guji_cv.groups.near_methods import METHODS
    out = {}
    for gid, e in (json.loads(Path(path).read_text(encoding="utf-8")).get("groups") or {}).items():
        bad = set(e) - set(HANDLING_KEYS) - {"note"}
        if bad:
            raise ValueError(f"{path}：组 {gid} 不认识的键 {sorted(bad)}（可写 {HANDLING_KEYS} 与 note）")
        if "methods" in e:
            ms = e["methods"]
            if not isinstance(ms, list) or set(ms) - set(METHODS):
                raise ValueError(f"{path}：组 {gid} 的 methods {ms!r} 里有 3b 不认识的方法（可用 {sorted(METHODS)}）")
        for k in ("context", "aspect"):
            if k in e and not isinstance(e[k], bool):
                raise ValueError(f"{path}：组 {gid} 的 {k} 要写 true／false：{e[k]!r}")
        if "action" in e and e["action"] not in ACTIONS:
            raise ValueError(f"{path}：组 {gid} 的 action {e['action']!r} 不认识（应为 {ACTIONS}）")
        th = e.get("threshold")
        if th is not None and (isinstance(th, bool) or not isinstance(th, (int, float))):
            raise ValueError(f"{path}：组 {gid} 的 threshold 要写数或 null：{th!r}")
        out[gid] = dict(e)
    return out


def _handling(g: dict, over: dict | None, gid: str | None = None) -> dict:
    over = over or {}
    h = default_handling(g, over.get("methods"), gid)
    for k in HANDLING_KEYS:
        if k in over:
            h[k] = list(over[k]) if k == "methods" else over[k]
    if over.get("note"):
        h["note"] = over["note"]
    return h


def build(reg: list[dict], pairs: dict[str, dict], book_pairs: dict[str, tuple[dict, dict]] | None = None,
          book_gn: dict[str, dict] | None = None, font_tau: float | None = None,
          type_override: dict[str, str] | None = None, handling: dict[str, dict] | None = None,
          evidence: dict[str, dict] | None = None, decided: dict[str, str] | None = None,
          split: dict[str, list[str]] | None = None, mixed: dict[str, dict] | None = None) -> dict:
    """纯函数：注册组 ＋ 字对来源 ＋ 书级输入 → `near_groups/2` 整张表（dict，键序确定）。

    - `reg`：`registry_groups()` 的形状；`pairs`：{对: {"src": {标签}, …}}；
    - `book_pairs`：{书: (字对来源, {对: 档})}；`book_gn`：{书: glyph_near 的 groups dict}；
    - `type_override`：{对: 类型}，单立字对组的类型人定覆盖（只管 `p:` 组；对没进表就不起作用）；
    - `evidence`：{对: `repo_pair_evidence` 的形状}，字典、人定与字形证据；没给的对当「字典无关系、无额外字形证据」。
      每个字对由它派生 `dict`／`scope`（`scope_books`），单立字对组的类型由 `dict.class` 派生；
    - `decided`：{对: 类型}，两张人定表的判定（`read_decided`），压过 `type_override`；
    - `split`：{注册组: [小组的字…]}（`read_subgroups`）；`mixed`：全书混用字组（`read_mixed`）；
    - `handling`：{组 id: {键: 值}}，处理方式人定值（`read_handling`），盖过 `default_handling`；组 id 不在表里报错
      （书级输入并进来的单立字对组也可以写）。"""
    book_pairs = book_pairs or {}
    handling = handling or {}
    book_gn = book_gn or {}
    type_override = type_override or {}
    evidence = evidence or {}
    decided = decided or {}
    mixed = mixed or {}
    allp: dict[str, dict] = {}
    for k, e in pairs.items():
        _merge_pair(allp.setdefault(k, {}), e)
    for _, (src, _) in sorted(book_pairs.items()):
        for k, e in src.items():
            _merge_pair(allp.setdefault(k, {}), e)

    groups: dict[str, dict] = {}
    by_char: dict[str, list[str]] = {}
    for r in reg:
        g = {k: v for k, v in r.items() if k != "id"}
        g["src"] = ["registry"]
        groups[r["id"]] = g
        for c in r["chars"]:
            by_char.setdefault(c, []).append(r["id"])

    def covering(key: str) -> list[str]:
        return sorted(set(by_char.get(key[0], ())) & set(by_char.get(key[1], ())))

    for key in sorted(allp):
        e = allp[key]
        e["dict"] = pair_dict(evidence.get(key))
        e["scope"], books = pair_scope(e, evidence.get(key))
        if books:
            e["scope_books"] = books
        gids = covering(key)
        if not gids:
            gid = PAIR_PREFIX + key
            typ = decided.get(key) or type_override.get(key) or ("variant" if e["dict"]["class"] == "same" else "near")
            groups[gid] = {"chars": [key[0], key[1]], "type": typ, "methods": [], "src": []}
            gids = [gid]
        for gid in gids:
            g = groups[gid]
            g.setdefault("pairs", {})[key] = dict(sorted(e.items()))
            g["src"] = sorted(set(g["src"]) | set(e["src"]))

    for book, (_, tiers) in sorted(book_pairs.items()):
        for key, tier in sorted(tiers.items()):
            gids = covering(key) or [PAIR_PREFIX + key]
            for gid in gids:
                b = groups[gid].setdefault("books", {}).setdefault(book, {})
                pc = b.setdefault("pair_clf", {"model": "config/groups/pair_clf.json", "pairs": {}})
                pc["pairs"][key] = tier

    for book, gn in sorted(book_gn.items()):
        for gn_id, spec in sorted(gn.items()):
            spec = dict(spec or {})
            chars = set(spec.get("chars") or ())
            hit = sorted(gid for gid, g in groups.items() if chars and chars <= set(g["chars"]))
            if not hit:
                continue
            # 最贴的组：成员最少的那个（gong 宫宮官 → guan，不挂到更大的组）
            gid = min(hit, key=lambda x: (len(groups[x]["chars"]), x))
            b = groups[gid].setdefault("books", {}).setdefault(book, {})
            b["glyph_near"] = {"id": gn_id, **{k: spec[k] for k in ("methods", "trigger", "delta", "topk") if k in spec}}

    unknown = sorted(set(handling) - set(groups))
    if unknown:
        raise ValueError(f"handling 里的组 {unknown} 登记表里没有（组 id 写错了？）")
    group_subgroups(groups, split or {}, mixed)
    decide_pair_types(groups, decided, type_override, mixed)
    for gid, g in groups.items():
        g["handling"] = _handling(g, handling.get(gid), gid)
        flow = {m for k in ("methods", "review_methods", "form_methods") for m in g.get(k) or ()}
        if g["handling"]["context"]:
            g["context_from"] = "hand" if "context" in handling.get(gid, {}) else "flow" if "ctx" in flow else "default"

    order = sorted(groups, key=lambda g: (g.startswith(PAIR_PREFIX), g))
    groups = {gid: dict(sorted(groups[gid].items())) for gid in order}
    n_type: dict[str, int] = {}
    n_src: dict[str, int] = {}
    for g in groups.values():
        n_type[g["type"]] = n_type.get(g["type"], 0) + 1
        for s in g["src"]:
            n_src[s] = n_src.get(s, 0) + 1
    n_pair_src: dict[str, int] = {}
    n_class = {c: 0 for c in DICT_CLASSES}
    n_scope = {c: 0 for c in SCOPES}
    for e in allp.values():
        for s in e["src"]:
            n_pair_src[s] = n_pair_src.get(s, 0) + 1
        n_class[e["dict"]["class"]] += 1
        n_scope[e["scope"]] += 1
    return {
        "format": FORMAT,
        "_doc": DOC,
        "types": TYPES,
        "dict_classes": DICT_CLASSES,
        "scopes": SCOPES,
        "font_tau": font_tau,
        "n_groups": len(groups),
        "n_registry": sum(1 for g in groups.values() if "registry" in g["src"]),
        "n_pair_groups": sum(1 for gid in groups if gid.startswith(PAIR_PREFIX)),
        "n_pairs": len(allp),
        "n_by_type": dict(sorted(n_type.items())),
        "n_groups_by_src": dict(sorted(n_src.items())),
        "n_pairs_by_src": dict(sorted(n_pair_src.items())),
        "n_pairs_by_class": n_class,
        "n_pairs_by_scope": n_scope,
        "books": sorted(set(book_pairs) | set(book_gn)),
        "groups": groups,
        "families": same_families(groups),
    }


def same_families(groups: dict) -> list[dict]:
    """同字家族（12-29 用户：很多不是两个字一组，要合并）：`dict.class` 为 same 的字对连起来的连通块，3 字以上的列出，
    带它横跨的组 id。只是派生给看的（选字页、训练按家族取候选写法），判法、组 id、模型都不变；现役读口不读它。"""
    par: dict[str, str] = {}

    def find(x: str) -> str:
        par.setdefault(x, x)
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x

    edges = []
    for gid, g in groups.items():
        for pk, r in (g.get("pairs") or {}).items():
            if len(pk) == 2 and (r.get("dict") or {}).get("class") == "same":
                edges.append((pk, gid))
                par[find(pk[0])] = find(pk[1])
    chars: dict[str, set] = {}
    gids: dict[str, set] = {}
    for pk, gid in edges:
        root = find(pk[0])
        chars.setdefault(root, set()).update(pk)
        gids.setdefault(root, set()).add(gid)
    fams = [{"chars": "".join(sorted(cs)), "groups": sorted(gids[r])} for r, cs in chars.items() if len(cs) >= 3]
    return sorted(fams, key=lambda f: f["chars"])


def build_from_repo(pair_clf: dict[str, Path] | None = None, glyph_near: dict[str, Path] | None = None) -> dict:
    from open_guji_cv.clustering.confusable import FONT_TAU
    bp = {b: book_pair_clf(b, p) for b, p in (pair_clf or {}).items()}
    bg = {b: book_glyph_near(p) for b, p in (glyph_near or {}).items()}
    pairs = repo_pair_sources(ROOT)
    keys = set(pairs) | {k for src, _ in bp.values() for k in src}
    return build(registry_groups(), pairs, bp, bg, font_tau=FONT_TAU,
                 type_override=read_type_override(ROOT / "config" / "near_groups" / "type_override.json"),
                 handling=read_handling(HANDLING), evidence=repo_pair_evidence(keys, ROOT),
                 decided=read_decided(ROOT), split=read_subgroups(), mixed=read_mixed())


def dumps(table: dict) -> str:
    return json.dumps(table, ensure_ascii=False, indent=1) + "\n"


def _kv(items: list[str] | None, flag: str) -> dict[str, Path]:
    out = {}
    for s in items or ():
        if "=" not in s:
            raise SystemExit(f"{flag} 要写成 <书>=<文件>：{s!r}")
        b, p = s.split("=", 1)
        out[b] = Path(p)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--check", action="store_true", help="只比对 --out 与现生成的是否一致")
    ap.add_argument("--pair-clf", action="append", help="<书>=<pair_clf.json>（书级，结果别提交进仓）")
    ap.add_argument("--glyph-near", action="append", help="<书>=<册配置 yaml 或 glyph_near groups 的 json>（书级）")
    a = ap.parse_args(argv)
    bp, bg = _kv(a.pair_clf, "--pair-clf"), _kv(a.glyph_near, "--glyph-near")
    text = dumps(build_from_repo(bp, bg))
    out = Path(a.out)
    if a.check:
        same = out.exists() and out.read_text(encoding="utf-8") == text
        print("一致" if same else f"不一致：重跑 python scripts/build_near_groups_v2.py 再提交 {out}")
        return 0 if same else 1
    if (bp or bg) and out.resolve() == OUT.resolve():
        raise SystemExit("带书级输入生成的是书级版本，别写进仓里的 config/near_groups/v2.json；用 --out 指到数据目录")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    t = json.loads(text)
    print(f"{out}：{t['n_groups']} 组（注册 {t['n_registry']}、单立字对 {t['n_pair_groups']}），字对 {t['n_pairs']}；"
          f"按类型 {t['n_by_type']}；字对来源 {t['n_pairs_by_src']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
