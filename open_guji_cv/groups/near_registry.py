"""形近字组登记表 `near_groups/2` 的读口（2026-11-28，第三步重构 W1 第一期）。

表是 `config/near_groups/v2.json`，由 `scripts/build_near_groups_v2.py` 从六处现有来源确定性生成；schema、来源与
「谁还在读旧表」见 `doc/3-识字/形近字组登记表.md`。**这一期只加读口，现役代码一处都不改读它**（第二期再迁，要 code_equiv）。

    from open_guji_cv.groups import near_registry as NR
    reg = NR.load()                     # 缺省读仓里的表；书级版本给 path
    reg.get("guan").chars               # ('官', '宫', '宮')
    reg.groups_of("宫")                 # 这个字在哪些组（注册组在前、单立字对在后）
    reg.by_type("near")                 # 按类型过滤：near（形近异义）／variant（异体，同义异码）；2026-11-28 起没有 fold
    reg.glyph_near_spec("guan", book="<书>")   # 转成 3b 书配置 groups.<组> 那种 dict
    reg.handling_of("jys")              # 本组处理方式 {methods, context, aspect, action, threshold}（2026-11-28）
    reg.pair_type("愼", "慎")           # 这一对的定性 variant／near，没登记成一对 → None（2026-12-28）

## 按对问定性一律用 `pair_type`（2026-12-28）

组可以混类（宫宮官 组里 宫宮 是异体、宫官 是形近），一对字只有一种定性。`pair_type(a, b)` 先看组里写的 `pair_types`，没有才看组类型；
拆了小组的组（`split`，如 43 字的 xjz）里不在同一小组的两个字不算一对。**别再拿「两个字同在某个 near 组／variant 组」当按对的判断。**
`handling_for(组, 字…)`：这几个字全在组内某个自带处理方式的小组里（混用字 千干、冑胄、戍戌）就用小组的，否则用组的。

## 书配置引用登记表（`ref`）

    params:
      glyph_near:
        groups:
          gong: {ref: guan, methods: {cnn_small: models/glyph_near_gong}}   # ref 之外写的键盖过登记表

`expand_refs(groups, book)` 把带 `ref` 的组展开成 3b 认的 `{chars, fold, methods, trigger, delta, topk}`（`ref` 键本身不留，
参数指纹只跟内容走）；**一个 `ref` 都没写时原样返回同一个对象**，接进 `GlyphNearParams` 后没写 `ref` 的书参数哈希逐位不变。
3b 已接线（2026-11-28）：`GlyphNearStep.book_params` 按本册 id 调 `resolve`（＝`expand_refs`＋守 `handling.methods`），
展开后重算 `methods_sha`。

## 处理方式 `handling`（2026-11-28，Sheldon 定「每组自定」）

`handling_of(组)` → `{methods, context, aspect, action, threshold}`（字段见 `doc/3-识字/形近字组登记表.md` 第三节）：
`methods` 是本组**允许**用的 3b 看图方法（[]＝不做字形区分，如 日曰、己已巳），`context`／`aspect`／`action`／`threshold`
给收尾与 4d 读。表里这组没写 `handling`（旧版书级表）→ `DEFAULT_HANDLING`（不配看图方法、不走文意、宽高比关、只出证据、门槛未定）。
**书配置优先、handling 是缺省**（Sheldon 11-28）：`handling_of(组, over=书级覆盖)`，覆盖只认 context／aspect／action／threshold，
`methods` 不许书级放宽。书级覆盖写在哪个书配置键由读它的步定（4d／收尾归 CV4），取值一律经这个函数合。

**3b 守 `handling.methods`**（`resolve`）：书配置 `glyph_near.groups` 里某组挂了不在登记表那组 `handling.methods` 里的方法——
- 哪个登记表组：写了 `ref` 就是 `ref` 指的组；没写 `ref`、写了 `chars` 的，取登记表里**包含这几个字的成员最少的组**
  （同 `scripts/build_near_groups_v2.py` 把书配置挂到组上的规则，id 序破平；殿本 `gong`＝宫宮官 → `guan`）；哪组都不包含 → 不守；
  保留伪组（`_guard`，near_knn 用）不对应登记表组，不守。
- 过渡期（`STRICT_METHODS = False`，CV4 11-28 定）：**警告、跳过这个方法并计数**（一组的方法全被跳过就整组不跑；`resolve` 返回的 skipped 列表；3b 产物
  `PageNear.skipped_methods` 记「组:方法」，日志 warning 一次）。各书配置清干净后改 `STRICT_METHODS = True`：配置载入时就报错，
  信息里写清书配置组、登记表组、方法与允许的方法。
"""
from __future__ import annotations

from open_guji_cv.cv_root import cv_root
import json
from dataclasses import dataclass, field
import logging
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)

REPO = cv_root()
DEFAULT_PATH = REPO / "config" / "near_groups" / "v2.json"
FORMAT = "near_groups/2"
TYPES = ("near", "variant")
#: 旧类型名 → 现类型（2026-11-28 Sheldon：只分 near／variant 两类；旧版书级表里的 fold 读成 near，组内异体归并在 `fold` 字段）
LEGACY_TYPES = {"fold": "near"}
#: 表里没写 `handling` 的组（旧版书级表）用这个：不配看图方法、不走文意、宽高比关、只出证据、门槛未定
DEFAULT_HANDLING = {"methods": [], "context": False, "aspect": False, "action": "evidence", "threshold": None}
#: 书配置挂了 `handling.methods` 以外的方法：False＝警告、跳过、计数（过渡期，CV4 11-28 定）；True＝载入时报错
STRICT_METHODS = False


class UnknownGroupRef(ValueError, KeyError):
    """书配置 `glyph_near.groups.<组>.ref` 指的组登记表里没有（组移出登记表后旧配置还在引用）。
    同时是 KeyError，旧的 `except KeyError` 照样接得住；`str()` 不带 KeyError 的引号。"""

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else ""
ACTIONS = ("admit", "evidence")
#: 书级可以覆盖的 handling 键（`handling_of(组, over)`）；methods 不在内
BOOK_OVERRIDE_KEYS = ("context", "aspect", "action", "threshold")
PAIR_PREFIX = "p:"
GLYPH_NEAR_KEYS = ("chars", "fold", "methods", "trigger", "delta", "topk")


@dataclass(frozen=True)
class NearGroup:
    id: str
    chars: tuple
    type: str
    methods: tuple = ()
    fold: dict = field(default_factory=dict)
    src: tuple = ()
    books: dict = field(default_factory=dict)
    handling: dict = field(default_factory=lambda: dict(DEFAULT_HANDLING))
    raw: dict = field(default_factory=dict, repr=False, compare=False)

    @property
    def registered(self) -> bool:
        """在注册字组表里（第四步 group_flow 有判法）。"""
        return "registry" in self.src

    @property
    def subgroups(self) -> tuple:
        return tuple(self.raw.get("subgroups") or ())

    @property
    def mixed_subsets(self) -> tuple:
        """组内的混用字小组（只按文意分，不按字形分）→ (frozenset, …)。"""
        return tuple(frozenset(x["chars"]) for x in self.subgroups if x.get("wenyi"))

    def related(self, a: str, b: str) -> bool:
        """两个组员算不算一对：拆了小组（`split`）的组只认同一小组。"""
        if a == b or a not in self.chars or b not in self.chars:
            return False
        return not self.raw.get("split") or any(a in x["chars"] and b in x["chars"] for x in self.subgroups)

    def pair_type(self, a: str, b: str) -> str | None:
        """这一对在本组里的定性；不算一对 → None。"""
        if not self.related(a, b):
            return None
        return (self.raw.get("pair_types") or {}).get(_pair_key(a, b), self.type)

    def handling_for(self, chars) -> dict:
        """这几个字该用的处理方式：全在某个自带处理方式的小组里 → 小组的，否则本组的。"""
        cs = set(chars or ())
        for x in self.subgroups:
            if cs and x.get("handling") and cs <= set(x["chars"]):
                return _handling(x["handling"])
        return self.handling

    @property
    def pairs(self) -> dict:
        return dict(self.raw.get("pairs") or {})

    def canon(self, ch: str) -> str:
        return self.fold.get(ch, ch)


class NearRegistry:
    def __init__(self, data: dict, path: str = ""):
        if data.get("format") != FORMAT:
            raise ValueError(f"{path or '登记表'} 的 format 不是 {FORMAT}：{data.get('format')!r}")
        self.path = path
        self.meta = {k: v for k, v in data.items() if k != "groups"}
        self.groups: dict[str, NearGroup] = {}
        idx: dict[str, list[str]] = {}
        for gid, g in (data.get("groups") or {}).items():
            typ = str(g.get("type") or "")
            typ = LEGACY_TYPES.get(typ, typ)
            if typ not in TYPES:
                raise ValueError(f"组 {gid} 的 type 不认识：{typ!r}（应为 {TYPES}）")
            ng = NearGroup(id=gid, chars=tuple(g.get("chars") or ()), type=typ, methods=tuple(g.get("methods") or ()),
                           fold=dict(g.get("fold") or {}), src=tuple(g.get("src") or ()), books=dict(g.get("books") or {}),
                           handling=_handling(g.get("handling")), raw=g)
            self.groups[gid] = ng
            for c in ng.chars:
                idx.setdefault(c, []).append(gid)
        self._by_char = {c: tuple(sorted(v, key=lambda x: (x.startswith(PAIR_PREFIX), x))) for c, v in idx.items()}

    def __contains__(self, gid: str) -> bool:
        return gid in self.groups

    def __len__(self) -> int:
        return len(self.groups)

    def get(self, gid: str) -> NearGroup:
        g = self.groups.get(gid)
        if g is None:
            raise KeyError(f"形近字组登记表里没有组 {gid!r}（{self.path}）")
        return g

    def _ref_group(self, name: str, gid: str, book: str | None = None) -> NearGroup:
        """书配置组 `name` 的 `ref: gid` → 登记表组；登记表里没有就报 `UnknownGroupRef`，写清哪本书、哪个书配置组、哪个 ref。"""
        g = self.groups.get(gid)
        if g is None:
            raise UnknownGroupRef(
                f"glyph_near{f'（{book}）' if book else ''}：书配置组 {name!r} 写了 ref: {gid!r}，形近字组登记表里没有这个组"
                f"（{self.path}）。该组可能已移出登记表（如 p:之矣 2026-11-29 移出）：请改书配置（或 bench 的组配置），"
                "删掉这组，或不用 ref、直接写 chars。")
        return g

    def groups_of(self, ch: str, types: tuple | str | None = None) -> list[NearGroup]:
        """一个字所在的组：注册组在前（按 id），单立字对在后。`types` 给了就只要这几类。"""
        want = (types,) if isinstance(types, str) else types
        return [self.groups[g] for g in self._by_char.get(ch, ()) if want is None or self.groups[g].type in want]

    def pair_type(self, a: str, b: str) -> str | None:
        """a、b 这一对字的定性：`variant`（同一个字的不同写法）、`near`（形近的不同字），没登记成一对 → None。
        生成脚本保证同一对在几个组里定性一致；旧版书级表没写 `pair_types`、几个组说法不一时算 near。"""
        ts = {self.groups[g].pair_type(a, b) for g in set(self._by_char.get(a, ())) & set(self._by_char.get(b, ()))} - {None}
        return "near" if "near" in ts else "variant" if ts else None

    def in_near_group(self, a: str, b: str) -> bool:
        """a、b 同在某个形近（near）组里——哪怕这一对自己是异体（愼慎 在 tsh、㓂寇 在 kgc）。几处「异体对不许只凭整理本放」的拦法
        （`is_variant_hold_pair`、`ref_only_form`、`_group_flow_variant_weak_pass`）量过的范围不含这类对，用它划开。"""
        return any(g.type == "near" and g.related(a, b) for g in self.groups_of(a) if b in g.chars)

    def variant_partners(self, ch: str) -> frozenset:
        """登记为 `ch` 的异体的字（`pair_type` 为 variant）。"""
        return frozenset(c for g in self._by_char.get(ch, ()) for c in self.groups[g].chars
                         if c != ch and self.pair_type(ch, c) == "variant")

    def by_type(self, *types: str) -> list[NearGroup]:
        bad = set(types) - set(TYPES)
        if bad:
            raise ValueError(f"不认识的类型 {sorted(bad)}（应为 {TYPES}；fold 2026-11-28 已取消，归 near）")
        return [g for g in self.groups.values() if g.type in types]

    def handling_of(self, gid: str, over: dict | None = None) -> dict:
        """本组处理方式 `{methods, context, aspect, action, threshold}`（新 dict，`methods` 是 list；人定表写了 note 的另带 `note`）。
        组不在表里报 KeyError。

        `over`：书级覆盖（**书配置优先、登记表 handling 是缺省**，Sheldon 11-28）：只认 `BOOK_OVERRIDE_KEYS`
        （context／aspect／action／threshold），写了的键盖过登记表；`methods` 不许书级放宽（3b 守的就是它），写了报错。"""
        h = self.get(gid).handling
        out = {**h, "methods": list(h["methods"])}
        for k, v in (over or {}).items():
            if k not in BOOK_OVERRIDE_KEYS:
                raise ValueError(f"组 {gid} 的书级 handling 覆盖不认识的键 {k!r}（可写 {BOOK_OVERRIDE_KEYS}；methods 只能改登记表）")
            if k in ("context", "aspect") and not isinstance(v, bool):
                raise ValueError(f"组 {gid} 的书级 handling 覆盖 {k} 要写 true／false：{v!r}")
            if k == "action" and v not in ACTIONS:
                raise ValueError(f"组 {gid} 的书级 handling 覆盖 action {v!r} 不认识（应为 {ACTIONS}）")
            if k == "threshold" and v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
                raise ValueError(f"组 {gid} 的书级 handling 覆盖 threshold 要写数或 null：{v!r}")
            out[k] = v
        return out

    def match_chars(self, chars) -> str | None:
        """书配置里没写 `ref` 的组按 `chars` 对到登记表组：包含这几个字的成员最少的组（id 序破平）；哪组都不包含 → None。"""
        want = set(chars or ())
        if not want:
            return None
        hit = set(self._by_char.get(next(iter(want)), ()))
        for c in want:
            hit &= set(self._by_char.get(c, ()))
        return min(hit, key=lambda x: (len(self.groups[x].chars), x)) if hit else None

    def registry_group_of(self, name: str, spec) -> str | None:
        """书配置 `glyph_near.groups.<name>` 守哪个登记表组的 `handling`：`ref` 指的组；没 `ref` 按 `chars` 对；伪组 → None。"""
        if name.startswith("_") or not isinstance(spec, dict):
            return None
        if "ref" in spec:
            return str(spec["ref"])
        return self.match_chars(spec.get("chars"))

    def check_methods(self, groups: dict, strict: bool | None = None, book: str | None = None) -> list[tuple[str, str, str]]:
        """书配置（展开 `ref` 之前的）`glyph_near.groups` 里挂了登记表组 `handling.methods` 以外的方法 → [(书配置组, 登记表组, 方法)]，
        按书配置组、方法排序。`strict`（缺省 `STRICT_METHODS`）为真时有一条就报 ValueError。"""
        bad: list[tuple[str, str, str]] = []
        for name, spec in sorted((groups or {}).items()):
            gid = self.registry_group_of(name, spec)
            if gid is None:
                continue
            allowed = set(self._ref_group(name, gid, book).handling_for(spec.get("chars"))["methods"])
            for m in sorted((spec.get("methods") or {})):
                if m not in allowed:
                    bad.append((name, gid, m))
        if bad and (STRICT_METHODS if strict is None else strict):
            raise ValueError("glyph_near：书配置给形近字组挂了登记表 handling.methods 以外的方法（config/near_groups/handling.json）："
                             + "；".join(f"组 {n}（登记表 {g}，允许 {sorted(self.get(g).handling_for(groups[n].get('chars'))['methods'])}）挂了 {m}"
                                        for n, g, m in bad))
        return bad

    def resolve(self, groups: dict, book: str | None = None, strict: bool | None = None) -> tuple[dict, list]:
        """书配置 `glyph_near.groups` → (展开 `ref`、去掉 `handling.methods` 以外方法后的 dict, 跳过的 [(书配置组, 登记表组, 方法)])。
        一组挂的方法全被跳过时整组去掉。没有要跳过的方法时等于 `expand`（一个 `ref` 都没有就原样返回同一个对象）。"""
        for name, spec in (groups or {}).items():      # ref 指的组先核（报错带书 id），再核方法
            gid = self.registry_group_of(name, spec)
            if gid is not None:
                self._ref_group(name, gid, book)
        bad = self.check_methods(groups, strict)
        if bad:
            drop: dict[str, set] = {}
            for n, _, m in bad:
                drop.setdefault(n, set()).add(m)
            out = {}
            for n, s in groups.items():
                if n in drop:
                    left = {k: v for k, v in (s.get("methods") or {}).items() if k not in drop[n]}
                    if not left:
                        continue                 # 这组挂的方法全被跳过：整组不跑（不出只有触发、没有方法的空记录）
                    s = {**s, "methods": left}
                out[n] = s
            groups = out
            log.warning("glyph_near%s：跳过 %d 个登记表 handling.methods 以外的方法：%s", f"（{book}）" if book else "",
                        len(bad), "、".join(f"{n}:{m}（登记表 {g}）" for n, g, m in bad))
        return self.expand(groups, book), bad

    def glyph_near_spec(self, gid: str, book: str | None = None, **over) -> dict:
        """一组 → 3b `glyph_near` 书配置里 `groups.<组>` 那种 dict：`chars`、`fold`（折叠组才有）、`methods`
        （这本书在登记表里的 `books.<书>.glyph_near`，没有就空），再拿 `over` 盖（书配置里 `ref` 以外写的键）。
        只出写了值的键，缺的照 3b 的缺省（trigger=close、delta=0.03、topk=3）。"""
        g = self.get(gid)
        out: dict = {"chars": list(g.chars)}
        if g.fold:
            out["fold"] = dict(g.fold)
        bk = dict(((g.books.get(book) or {}).get("glyph_near") or {})) if book else {}
        out["methods"] = dict(bk.get("methods") or {})
        for k in ("trigger", "delta", "topk"):
            if k in bk:
                out[k] = bk[k]
        for k, v in over.items():
            if k == "ref":
                continue
            if k not in GLYPH_NEAR_KEYS:
                raise ValueError(f"glyph_near.groups 引用 {gid} 时不认识的键 {k!r}（可写 {GLYPH_NEAR_KEYS}）")
            out[k] = v
        return out

    def expand(self, groups: dict, book: str | None = None) -> dict:
        """书配置 `glyph_near.groups` → 展开 `ref` 后的 dict。一个 `ref` 都没有就原样返回同一个对象。"""
        if not any(isinstance(s, dict) and "ref" in s for s in (groups or {}).values()):
            return groups
        out = {}
        for name, spec in groups.items():
            if name.startswith("_") and isinstance(spec, dict) and "ref" in spec:
                raise ValueError(f"glyph_near 组 {name!r} 是保留伪组（如 `_guard`），不引用登记表，不写 ref")
            if isinstance(spec, dict) and "ref" in spec:
                self._ref_group(name, str(spec["ref"]), book)
                out[name] = self.glyph_near_spec(str(spec["ref"]), book, **{k: v for k, v in spec.items() if k != "ref"})
            else:
                out[name] = spec
        return out


def _handling(h) -> dict:
    """表里一组的 `handling` → 补齐键的 dict（缺键取 `DEFAULT_HANDLING`；`methods` 存成 tuple）。"""
    out = {**DEFAULT_HANDLING, **dict(h or {})}
    out["methods"] = tuple(out.get("methods") or ())
    return out


@lru_cache(maxsize=4)
def _load(path: str, mtime: float) -> NearRegistry:
    return NearRegistry(json.loads(Path(path).read_text(encoding="utf-8")), path)


def load(path: str | Path | None = None) -> NearRegistry:
    """读登记表（按文件修改时间缓存）。缺省读仓里的 `config/near_groups/v2.json`。"""
    p = Path(path) if path else DEFAULT_PATH
    return _load(str(p), p.stat().st_mtime)


def resolve(groups: dict, book: str | None = None, path: str | Path | None = None,
            strict: bool | None = None) -> tuple[dict, list]:
    """同 `NearRegistry.resolve`；`groups` 空时不读表、原样返回。"""
    if not groups:
        return groups, []
    return load(path).resolve(groups, book, strict)


def universal_groups(path: str | Path | None = None) -> dict:
    """通用 3b 组（2026-12-05）：登记表里 `handling.methods` 含 `flow_shape` 的注册组（不带书级模型）→ `glyph_near.groups` 条目
    `{ref: 组, trigger: cands, methods: {flow_shape: {path: config/groups, group: 组}}}`。按组 id 排序，确定性。"""
    reg = load(path)
    return {gid: {"ref": gid, "trigger": "cands", "methods": {"flow_shape": {"path": "config/groups", "group": gid}}}
            for gid, g in sorted(reg.groups.items())
            if not gid.startswith("p:") and "flow_shape" in reg.handling_of(gid)["methods"]}


def handling_of(gid: str, over: dict | None = None, path: str | Path | None = None) -> dict:
    """同 `NearRegistry.handling_of`（`over`＝书级覆盖），读缺省（或 `path`）的表。"""
    return load(path).handling_of(gid, over)


def pair_type(a: str, b: str, path: str | Path | None = None) -> str | None:
    """同 `NearRegistry.pair_type`，读缺省（或 `path`）的表。"""
    return load(path).pair_type(a, b)


@lru_cache(maxsize=1)
def mixed_subsets() -> dict:
    """{注册组 id: (混用字小组 frozenset, …)}：组内这几个字只按文意分，字形方法给的字不能拿来在它们之间选（`flow.decide`）。进程内缓存。"""
    return {gid: ms for gid, g in load().groups.items() if (ms := g.mixed_subsets)}


def expand_refs(groups: dict, book: str | None = None, path: str | Path | None = None) -> dict:
    """同 `NearRegistry.expand`；没写 `ref` 时不读表、原样返回。"""
    if not any(isinstance(s, dict) and "ref" in s for s in (groups or {}).values()):
        return groups
    return load(path).expand(groups, book)


def _pair_key(a: str, b: str) -> str:
    return "".join(sorted((a, b)))


def _read_pair_clf_summary(path: Path | None, scope: str) -> dict:
    """Read pair_clf.json metadata via stdlib JSON (no numpy/torch import)."""
    if path is None or not path.is_file():
        return {"status": "missing", "scope": "none", "path": None, "n_pairs": 0, "n_context_pairs": 0,
                "sim_model": None, "_pairs": {}, "_context": frozenset()}
    raw = json.loads(path.read_text(encoding="utf-8"))
    pairs_raw = raw.get("pairs") or {}
    pairs = {}
    for k, rec in pairs_raw.items():
        if isinstance(rec, dict) and rec.get("a") and rec.get("b"):
            pk = _pair_key(str(rec["a"]), str(rec["b"]))
        elif len(k) == 2:
            pk = _pair_key(k[0], k[1])
        else:
            continue
        pairs[pk] = rec.get("tier")
    ctx = frozenset(_pair_key(s[0], s[1:]) for s in (raw.get("context") or ()) if isinstance(s, str) and len(s) >= 2)
    status = "book_override" if scope == "book" else "shared_default"
    return {"status": status, "scope": scope, "path": str(path), "n_pairs": len(pairs), "n_context_pairs": len(ctx),
            "sim_model": raw.get("sim_model"), "_pairs": pairs, "_context": ctx}


def _resolve_pair_clf_path(ws_path: Path | None, pair_clf_path: str | Path | None) -> tuple[Path | None, str]:
    if pair_clf_path is not None:
        p = Path(pair_clf_path)
        if not p.is_file():
            return p, "missing"
        try:
            if ws_path is not None and p.resolve().is_relative_to(ws_path.resolve()):
                return p, "book"
            if p.resolve().is_relative_to(REPO.resolve()):
                return p, "shared"
        except (OSError, ValueError):
            pass
        return p, "book" if ws_path is not None else "shared"
    if ws_path is not None:
        ws_pc = ws_path / "config" / "groups" / "pair_clf.json"
        if ws_pc.is_file():
            return ws_pc, "book"
    shared_pc = REPO / "config" / "groups" / "pair_clf.json"
    if shared_pc.is_file():
        return shared_pc, "shared"
    return None, "none"


def describe_inheritance(
    book: str | None = None,
    ws: str | Path | None = None,
    *,
    series: str | None = None,
    vol=None,
    path: str | Path | None = None,
    wenyi_path: str | Path | None = None,
    pair_clf_path: str | Path | None = None,
    handling_overrides: dict[str, dict] | None = None,
    emit_warnings: bool = False,
) -> dict:
    """只读检查形近字组三层继承链并返回结构化摘要与诊断警告（U12）。

    三层：
    1. 全局层（global）：`config/near_groups/v2.json`（及 `handling.json`）＋ `config/near_groups/wenyi.json`；
    2. 书/工作区覆盖层（book_override）：`ws/config/near_groups/{v2,handling,wenyi}.json`、登记表 `books.<book>`、
       `wenyi.json` 的系列/书/册条目与 `overrides`、以及显式传入的 `handling_overrides`；
       无任何覆盖时显式标注 `"using_global_default"`（不再静默回退）；
    3. 分类器层（pair_clf）：本书 `ws/config/groups/pair_clf.json`（`book_override`）vs 仓内共享缺省（`shared_default`）
       vs 缺失（`missing`）。

    只读、零副作用：不改动 `load`/`resolve`/`expand_refs`/`handling_of` 等热路径返回值。
    """
    from . import wenyi

    ws_path = Path(ws) if ws is not None else None
    ws_v2 = (ws_path / "config" / "near_groups" / "v2.json") if ws_path is not None else None
    ws_handling = (ws_path / "config" / "near_groups" / "handling.json") if ws_path is not None else None
    ws_wenyi = (ws_path / "config" / "near_groups" / "wenyi.json") if ws_path is not None else None

    ws_v2_ok = bool(ws_v2 and ws_v2.is_file())
    ws_handling_ok = bool(ws_handling and ws_handling.is_file())
    ws_wenyi_ok = bool(ws_wenyi and ws_wenyi.is_file())

    reg_path = Path(path) if path is not None else (ws_v2 if ws_v2_ok else DEFAULT_PATH)
    handling_path = ws_handling if ws_handling_ok else (REPO / "config" / "near_groups" / "handling.json")
    wy_path = Path(wenyi_path) if wenyi_path is not None else (ws_wenyi if ws_wenyi_ok else (REPO / "config" / "near_groups" / "wenyi.json"))

    reg = load(reg_path)
    wy_groups = wenyi.wenyi_groups_for(book=book, series=series, vol=vol, path=wy_path)
    mixed_groups = {gid: e for gid, e in wy_groups.items() if e.get("wenyi_kind") == "mixed"}

    reg_book_hits = sorted(gid for gid, g in reg.groups.items() if book and book in g.books)
    wy_scoped_groups = sorted(gid for gid, e in wy_groups.items() if e.get("layer") != "global")
    wy_ovs = [o for o in wenyi.overrides(path=wy_path) if wenyi._hit(o, book, series, vol)] if (book or series or vol is not None) else []
    h_ov_keys = sorted((handling_overrides or {}).keys())

    has_override = bool(ws_v2_ok or ws_handling_ok or ws_wenyi_ok or reg_book_hits or wy_scoped_groups or wy_ovs or h_ov_keys)
    override_status = "override_present" if has_override else "using_global_default"

    pc_path, pc_scope = _resolve_pair_clf_path(ws_path, pair_clf_path)
    pc_raw = _read_pair_clf_summary(pc_path, pc_scope)
    pc_pairs = pc_raw.pop("_pairs")
    pc_ctx = pc_raw.pop("_context")

    warnings: list[dict] = []

    if (book is not None or ws_path is not None) and not has_override:
        target = book or str(ws_path)
        warnings.append({
            "code": "using_global_default",
            "severity": "warning",
            "book": book,
            "ws": str(ws_path) if ws_path is not None else None,
            "message": f"book/ws {target!r} has no near_groups override; using_global_default ({reg_path})",
        })

    for gid, e in sorted(mixed_groups.items()):
        parent = e.get("parent")
        tgt = parent or gid
        in_reg = tgt in reg.groups
        over = (handling_overrides or {}).get(tgt)
        h = reg.handling_of(tgt, over=over) if in_reg else None
        if h is not None and parent and reg.get(tgt).handling_for(e.get("chars")) is not reg.get(tgt).handling:
            h = {**reg.get(tgt).handling_for(e.get("chars")), **(over or {})}     # 所属大组里的混用字小组自带处理方式
        eff_ctx = bool(h["context"]) if h is not None else False
        eff_methods = list(h["methods"]) if h is not None else []

        if not in_reg or not eff_ctx:
            warnings.append({
                "code": "mixed_missing_context",
                "severity": "warning",
                "group": gid,
                "target": tgt,
                "parent": parent,
                "chars": list(e.get("chars") or ()),
                "in_registry": in_reg,
                "effective_context": eff_ctx,
                "message": (
                    f"wenyi mixed group {gid!r} (target={tgt!r}, chars={''.join(e.get('chars') or ())}) "
                    + ("is missing from near_groups registry" if not in_reg else "has handling.context=false")
                ),
            })

        if "pair_clf" in eff_methods:
            scope_kind = "parent" if parent else "group"
            warnings.append({
                "code": "mixed_context_only_has_pair_clf",
                "severity": "warning",
                "scope": scope_kind,
                "group": gid,
                "target": tgt,
                "parent": parent,
                "chars": list(e.get("chars") or ()),
                "methods": eff_methods,
                "message": (
                    f"wenyi mixed context-only group {gid!r} "
                    f"({'via parent ' + repr(parent) if parent else 'standalone'}) "
                    f"allows visual classifier 'pair_clf' in handling.methods={eff_methods}"
                ),
            })

        if pc_pairs:
            cs = sorted(set(e.get("chars") or ()))
            for i, a in enumerate(cs):
                for b in cs[i + 1:]:
                    pk = _pair_key(a, b)
                    if pk in pc_pairs and pk not in pc_ctx and pc_pairs[pk] != "context":
                        warnings.append({
                            "code": "mixed_context_only_has_pair_clf",
                            "severity": "warning",
                            "scope": "pair_clf_model",
                            "group": gid,
                            "pair": pk,
                            "tier": pc_pairs[pk],
                            "path": pc_raw["path"],
                            "message": (
                                f"wenyi mixed context-only group {gid!r} has active visual pair_clf entry "
                                f"{pk!r} (tier={pc_pairs[pk]!r}) in {pc_raw['path']} not excluded by context[]"
                            ),
                        })

    if emit_warnings:
        for w in warnings:
            log.warning("[near_registry:%s] %s", w["code"], w["message"])

    return {
        "book": book,
        "series": series,
        "vol": vol,
        "ws": str(ws_path) if ws_path is not None else None,
        "layers": {
            "global": {
                "status": "loaded",
                "registry_path": str(reg_path),
                "handling_path": str(handling_path),
                "wenyi_path": str(wy_path),
                "n_groups": len(reg),
                "n_wenyi_active": len(wy_groups),
                "n_wenyi_mixed": len(mixed_groups),
            },
            "book_override": {
                "status": override_status,
                "ws_registry_path": str(ws_v2) if ws_v2_ok else None,
                "ws_handling_path": str(ws_handling) if ws_handling_ok else None,
                "ws_wenyi_path": str(ws_wenyi) if ws_wenyi_ok else None,
                "registry_books_hits": reg_book_hits,
                "wenyi_scoped_groups": wy_scoped_groups,
                "wenyi_overrides": wy_ovs,
                "handling_overrides": h_ov_keys,
            },
            "pair_clf": pc_raw,
        },
        "warnings": warnings,
    }


def check_inheritance_warnings(
    book: str | None = None,
    ws: str | Path | None = None,
    *,
    series: str | None = None,
    vol=None,
    path: str | Path | None = None,
    wenyi_path: str | Path | None = None,
    pair_clf_path: str | Path | None = None,
    handling_overrides: dict[str, dict] | None = None,
    emit_warnings: bool = True,
) -> list[dict]:
    """返回三层继承检查的结构化警告列表（缺省同时写入 `log.warning`）。"""
    return describe_inheritance(
        book=book,
        ws=ws,
        series=series,
        vol=vol,
        path=path,
        wenyi_path=wenyi_path,
        pair_clf_path=pair_clf_path,
        handling_overrides=handling_overrides,
        emit_warnings=emit_warnings,
    )["warnings"]
