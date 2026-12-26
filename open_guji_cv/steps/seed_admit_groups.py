"""C1 进库准入（`seed_admit`）的字组流程（第四步 4d `group_decision`）：group_flow、看图判裁定、折叠组、近形 p、人裁字形表。

CV4 整理 P1a（2026-11-28）从 seed_admit.py **原样搬来，不改行为**。
"""

from __future__ import annotations

from . import seed_admit_common as _C
from ..utils import cellkey as _cellkey
from ..utils.gap import GAP_CHARS
from .decide import _opt, coord_refs
from .seed_admit_common import PatchUnavailable
from .seed_admit_common import _LANE_GARBLE
from .seed_admit_common import _LANE_HARD
from .seed_admit_common import _RARE_REF_HARD
from .seed_admit_common import _VIS_RULING_HARD
from .seed_admit_common import _demote
from .seed_admit_common import _hard_blocked
from .seed_admit_common import _log
from functools import lru_cache










#: 4d 快照 `action: evidence` 的组不跑的字组流程方法：图像路＋`near_p`（读 3b 校准 p）；`context: false` 的组不跑文意 `ctx`
def _img_solvers() -> frozenset:
    from ..groups.flow import IMG_SOLVERS
    return frozenset(IMG_SOLVERS) | {"near_p"}


#: `handling_read` 按组门控的看图遍：遍名（同 3b 方法名）。`near_knn` 挂伪组 `_guard`、不对应登记表组，不在内
GATED_SHAPE_PASSES = ("rr_shape", "wu_shape", "hou_shape", "part_shape", "pair_shape", "book_knn", "stroke_veto")


class HandlingGate:
    """收尾读 4d `group_decision` 产物里的 handling 快照，按各组 `action`／`context`／`aspect`／`methods` 选证据（CV4 B1 后半，2026-11-28；
    开关 `SeedAdmitParams.handling_read`，缺省关，关时不建本对象、逐字节同）。

    - `skip_solvers()`：字组流程每组不跑的方法（`FlowConfig.skip_solvers`）——`action: evidence` 去图像路与 `near_p`，`context: false` 去 `ctx`；
    - `aspect_ok(gid)`／`ctx_ok(gid)`：折叠组 `_fold_pass` 里这组能不能用字框宽高、文意（裁定缓存、`fold_ctx_vias`）；
    - `blocked(方法, 字…)`：看图遍对这格不许放行／改字／降审的判断——格上相关的字（遍前、遍后的字）落在快照里的组，**没有任何一组**同时「`methods` 含该方法、`action` 为 admit」。
      格的字不在快照任何组里 → 不管。
    快照里没有的组（书没配、登记表没有）一律不受影响，所以初值＝现役行为的登记表在殿本、史記上应 0 翻转。"""

    def __init__(self, snap: dict):
        self.snap = {g: dict(h) for g, h in (snap or {}).items()}
        self._mem: dict[str, frozenset] = {}

    @classmethod
    def read(cls, ctx, page: int) -> "HandlingGate":
        gd = _opt(ctx, "group_decision", page)
        if gd is None:
            raise ValueError("handling_read 开着，但这页没有 4d `group_decision` 产物：要同时开 `group_decision.enabled`（快照只在 4d 产物里，收尾不现算）")
        return cls(gd.handling)

    def _members(self, g: str) -> frozenset:
        m = self._mem.get(g)
        if m is None:
            m = _group_members(g)
            if not m:
                from ..groups import near_registry as nr
                reg = nr.load()
                m = frozenset(reg.get(g).chars) if g in reg else frozenset()
            self._mem[g] = m
        return m

    def skip_solvers(self) -> dict:
        img = _img_solvers()
        out = {}
        for g, h in self.snap.items():
            s = set()
            if not h.get("context", True):
                s.add("ctx")
            if h.get("action", "admit") != "admit":
                s |= img
            if s:
                out[g] = frozenset(s)
        return out

    def aspect_ok(self, gid: str) -> bool:
        h = self.snap.get(gid)
        return True if h is None else bool(h.get("aspect"))

    def ctx_ok(self, gid: str) -> bool:
        h = self.snap.get(gid)
        return True if h is None else bool(h.get("context"))

    def blocked(self, method: str, *chars) -> bool:
        cs = {c for c in chars if c}
        rel = [g for g in self.snap if cs & self._members(g)]
        if not rel:
            return False
        return not any(method in (self.snap[g].get("methods") or ()) and self.snap[g].get("action") == "admit" for g in rel)


def gated_shape_pass(gate, method: str, out: list, run, veto: bool = False) -> int:
    """看图遍 `run()`（无参，返回放行数净增，hou 无返回值按 0）；`gate` 不许这类格放行／改字／降审的，遍后退回遍前（只留这遍写下的证据，
    加 `evidence.handling_hold`）。→ 遍的返回数（扣掉退回的；`veto` 真＝降审遍，返回的是降审数）。`gate` 为 None（`handling_read` 关）原样调。"""
    if gate is None:
        return run()
    snap = {r.id: (r, r.admit, r.char, r.channel, r.provenance, list(r.doubts or []), dict(r.evidence or {}))
            for c in out for r in c.chars or []}
    d = run()
    fix = 0
    for rid, (r, admit0, char0, ch0, pv0, ds0, ev0) in snap.items():
        if (r.admit, r.char, r.channel, r.provenance) == (admit0, char0, ch0, pv0):
            continue
        if not gate.blocked(method, char0, r.char):
            continue
        if veto:
            fix += 1 if (admit0 and not r.admit) else 0       # 降审遍的返回数＝降审格数：退回一格少一
        else:
            fix += 1 if (r.admit and not admit0) else -1 if (admit0 and not r.admit) else 0    # 升降净增：退回升格少一、退回降格多一
        new_ev = {k: v for k, v in (r.evidence or {}).items() if k not in ev0 and k not in ("lifted_from", "fixed_from", "demoted_from")}
        r.admit, r.char, r.channel, r.provenance, r.doubts = admit0, char0, ch0, pv0, ds0
        r.evidence = {**ev0, **new_ev, "handling_hold": [*(ev0.get("handling_hold") or []), method]}
    return (d or 0) - fix if d is not None else d


def _id_sub(cid: str | None) -> str | None:
    """格 id 末段的子列（`a`／`b`／嵌套小注 `ba`…），正文格 None；口径同 utils/cellkey。"""
    sn = _cellkey.split_slot((cid or "").rsplit(":", 1)[-1])
    return (sn[1] or None) if sn else ((cid or "")[-1:] if (cid or "")[-1:] in ("a", "b") else None)


def _group_members(gid) -> frozenset:
    from ..groups import near_registry as NR
    g = NR.load().groups.get(gid) if gid else None
    return frozenset(g.chars) if g is not None and g.registered else frozenset()


def _group_variant(gid) -> bool:
    from ..groups import near_registry as NR
    g = NR.load().groups.get(gid) if gid else None
    return g is not None and g.registered and (g.raw.get("registry") or {}).get("kind") == "variant"


def _provisional_forms(gid) -> frozenset:
    from ..groups.registry import PROVISIONAL
    pv = PROVISIONAL.get(gid) if gid else None
    return pv.forms if pv is not None else frozenset()


def _clf_ctx(seq: list, amap: dict, i: int, step: int, width: int = 30) -> str:
    """第 i 格前（step=-1）/后（step=1）至多 width 字，读序；只用邻格**已放行**的字，否则用整理本对位字，再没有记「□」。
    与离线 G0 快照的取法一致（`research/char_groups/build.py`：未放行格用整理本字补）。"""
    out: list[str] = []
    j = i + step
    while 0 <= j < len(seq) and len(out) < width:
        # 只用已放行的字：待审格的 `char` 是库 top1 默认字（`_pick_char`），可能是乱码，不是读法
        out.append((seq[j].char if seq[j].admit else None) or (amap.get(seq[j].id) or (None, None))[0] or "□")
        j += step
    return "".join(reversed(out)) if step < 0 else "".join(out)


def _stable_ctx(seq: list, char_of, i: int, step: int, width: int = 30) -> str:
    """第 i 格前／后至多 width 字，读序，字取**上游稳定字**（`wenyi.CTX_SRC`＝`ref_or_3a`：整理本对位字，没有用 3a 首位，都没有记「□」）。
    只给缓存键用（`vis_ruling` 窗口键新口径）：不看第四步放行中途的状态，邻格放行与否、被别的遍改字都不让键漂。给判法看的上下文仍用 `_clf_ctx`。"""
    out: list[str] = []
    j = i + step
    while 0 <= j < len(seq) and len(out) < width:
        out.append(char_of(seq[j].id) or "□")
        j += step
    return "".join(reversed(out)) if step < 0 else "".join(out)


def _is_alt_col_id(cid: str, cols) -> bool:
    """格 id（册:页:列:格[a/b]）的列号在备选列集合里。"""
    try:
        return int(cid.split(":")[2]) in cols
    except (IndexError, ValueError):
        return False


from pathlib import Path  # noqa: E402
from ..clustering.col_order import sort_cols  # noqa: E402


class _Layered:
    """相对路径在几个根里依次找：`/` 往下接、`.exists()` 任一根有就算有、`str()` 给第一个有的（都没有给第一个根）。
    给 `_resolve_group_flow_paths` 里一串 `cfg / "x.json"` 用，让本书没有的模型文件回落到所属配置组副本（待办 #38）。"""

    def __init__(self, roots, rel: Path):
        self.roots, self.rel = list(roots), Path(rel)

    def __truediv__(self, o):
        return _Layered(self.roots, self.rel / o)

    def _hit(self) -> Path:
        return next((r / self.rel for r in self.roots if (r / self.rel).exists()), self.roots[0] / self.rel)

    def exists(self) -> bool:
        return any((r / self.rel).exists() for r in self.roots)

    def __str__(self) -> str:
        return str(self._hit())

    __fspath__ = __str__


def _resolve_group_flow_paths(p) -> None:
    """`group_flow` 的表路径：相对路径按工作区解释；没给时找工作区约定位置
    （字频 `config/groups/freq.json`、文意 L2 表 `config/groups/l2/<组>.json`），找不到就空着（该解法弃权）。
    路径不进参数哈希，表内容哈希进 `group_flow_fingerprint`。"""
    from pathlib import Path
    from ..core.workspace import REPO_ROOT, data_root, workspace_root
    from ..groups.registry import FLOW_GROUPS as GROUPS
    base = workspace_root() or REPO_ROOT
    from ..core.book_config import data_roots
    cfg = _Layered([*data_roots(), *([] if data_roots() else [REPO_ROOT])], Path("config") / "groups")   # 迁到中心库后在数据目录（GUJI-608），本书没有的回落到所属组副本（#38）

    def _abs(v: str) -> str:
        q = Path(v).expanduser()
        return str(q if q.is_absolute() else base / q)
    freq = _abs(p.group_flow_freq) if p.group_flow_freq else ""
    if not freq and (cfg / "freq.json").exists():
        freq = str(cfg / "freq.json")
    tables = {g: _abs(v) for g, v in p.group_flow_tables.items()}
    for g in p.group_flow:
        if "ctx" in GROUPS[g].flow.solvers and g not in tables:
            t = cfg / "l2" / f"{g}.json"
            if t.exists():
                tables[g] = str(t)
    models = {g: _abs(v) for g, v in p.group_flow_models.items()}
    for g in p.group_flow:
        if "ctx" in GROUPS[g].flow.solvers and g not in models:
            t = cfg / "l2model" / f"{g}.json"
            if t.exists():
                models[g] = str(t)
    object.__setattr__(p, "group_flow_freq", freq)
    object.__setattr__(p, "group_flow_tables", tables)
    object.__setattr__(p, "group_flow_models", models)
    rs = _abs(p.group_flow_rr_shape) if p.group_flow_rr_shape else ""
    if not rs and "rr" in p.group_flow and (cfg / "rr_shape.json").exists():
        rs = str(cfg / "rr_shape.json")
    object.__setattr__(p, "group_flow_rr_shape", rs)
    ws = _abs(p.group_flow_wu_shape) if p.group_flow_wu_shape else ""
    if not ws and "wu" in p.group_flow and (cfg / "wu_shape.json").exists():
        ws = str(cfg / "wu_shape.json")
    object.__setattr__(p, "group_flow_wu_shape", ws)
    hs = _abs(p.group_flow_hou_shape) if p.group_flow_hou_shape else ""
    if not hs and "hou" in p.group_flow and (cfg / "hou_shape.json").exists():
        hs = str(cfg / "hou_shape.json")
    object.__setattr__(p, "group_flow_hou_shape", hs)
    if p.group_flow_part_shape:                  # 相对路径先找数据目录（config/groups/part_shape.json，随中心库走），再找工作区
        _q = Path(p.group_flow_part_shape).expanduser()
        _hit = next((r / _q for r in data_roots() if not _q.is_absolute() and (r / _q).exists()), None)
        object.__setattr__(p, "group_flow_part_shape", str(_hit) if _hit is not None else _abs(p.group_flow_part_shape))
    if p.group_flow_pair_shape:
        object.__setattr__(p, "group_flow_pair_shape", _abs(p.group_flow_pair_shape))
    if p.group_flow_pair_shapes:                 # 相对路径先找数据目录（模型随中心库走：config/groups/pair_shape_<组>.json），再找工作区
        def _abs_data(v: str) -> str:
            q = Path(v).expanduser()
            for droot in data_roots():
                if not q.is_absolute() and (droot / q).exists():
                    return str(droot / q)
            return _abs(v)
        object.__setattr__(p, "group_flow_pair_shapes", {k: _abs_data(v) for k, v in p.group_flow_pair_shapes.items()})
    bk = {g: _abs(v) for g, v in p.group_flow_book_knn.items()}
    for g in p.group_flow:
        t = cfg / "book_knn" / f"{g}.json"
        if g not in bk and t.exists():
            bk[g] = str(t)
    object.__setattr__(p, "group_flow_book_knn", bk)
    nk = _abs(p.group_flow_near_knn) if p.group_flow_near_knn else ""
    if not nk and (cfg / "near_knn.json").exists():
        nk = str(cfg / "near_knn.json")
    object.__setattr__(p, "group_flow_near_knn", nk)


def _l3_groups(p) -> tuple:
    from ..groups.flow import rules_path
    if not p.group_flow_llm_model:
        return ()
    return tuple(g for g in p.group_flow_llm_groups
                 if g in p.group_flow and rules_path(g).with_name("prompt.md").exists())


_L3_ONLINE: dict = {}


_FLOW_MOUNT_LOGGED: list = []     # 本进程只记一次文意挂载情况（见 _flow_config）


def _l3_online(p) -> dict:
    """文意 L3 在线各组的 {system, ver, rulings}：提示词按本书变量填好（`prompt_template`），问过的窗口存成大模型裁定事件
    （`feedback/rulings`，按窗口内容查，见 `groups/ctx_llm`）。"""
    from ..core.workspace import REPO_ROOT, data_root
    from ..groups.flow import rules_path
    from ..groups.prompt_template import book_prompt_vars, load_rendered_prompt
    gs = _l3_groups(p)
    root = data_root() or REPO_ROOT
    key = (gs, str(root)) + (("skip_human",) if _VIS_SKIP_HUMAN[0] else ())
    if key not in _L3_ONLINE:
        bv = book_prompt_vars()
        d = {}
        for g in gs:
            try:
                meta, body = load_rendered_prompt(rules_path(g).with_name("prompt.md"), bv)
            except KeyError:              # 本书没给提示词变量（book_prompt.json）：这组不问
                continue
            d[g] = {"system": body, "ver": meta.get("ver", "")}
        if d:                  # 问过的窗口存成裁定事件（feedback/rulings，同人裁事件库），下次先查它
            from ..feedback.rulings import RulingCache, RulingStore
            rc = _vis_cache() if _VIS_SKIP_HUMAN[0] else RulingCache(RulingStore())    # 评测口径：与看图判共用不读人判的那一份
            for o in d.values():
                o["rulings"] = rc
        _L3_ONLINE[key] = d
    return _L3_ONLINE[key]


_VIS_CACHE: list = []
_VIS_SKIP_HUMAN: list = [False]


def set_vis_skip_human(on: bool) -> None:
    """按本册参数 `vis_ruling_skip_human` 定裁定库读不读人判裁定（seed_admit 每页开头调；值变了才重建缓存，缺省 False＝与原来同）。"""
    if bool(on) != _VIS_SKIP_HUMAN[0]:
        _VIS_SKIP_HUMAN[0] = bool(on)
        _VIS_CACHE.clear()


def _vis_cache():
    """字块图像＋文意 L4 的缓存：同文意 L3，落裁定库（按组、字块哈希、前后文）。"""
    if not _VIS_CACHE:
        from ..feedback.rulings import RulingCache, RulingStore
        _VIS_CACHE.append(RulingCache(RulingStore(skip_human=True) if _VIS_SKIP_HUMAN[0] else RulingStore()))
    return _VIS_CACHE[0]


def _l3_fingerprint(p) -> str:
    import hashlib
    h = hashlib.sha256(f"{p.group_flow_llm_model}|{p.group_flow_llm_effort}|False|{','.join(p.group_flow_llm_panel)}|{','.join(p.group_flow_llm_panel_groups)}".encode())
    for g, o in sorted(_l3_online(p).items()):
        h.update(f"|{g}|{o['ver']}|".encode() + o["system"].encode("utf-8"))
    return h.hexdigest()[:16]


#: 字组统一流程不碰的格：硬护栏（同规则 A）＋待审补放不碰的＋乱码护栏＋排除、非字、超时；形近护栏除外（见 `blocked`）
_GROUP_FLOW_OWN_GUARDS = frozenset({"never_match", "conflict", "open_set"})


_GROUP_FLOW_OWN_DOUBTS = frozenset({"near_form"} | {f"护栏:{g}" for g in _GROUP_FLOW_OWN_GUARDS})


_GROUP_FLOW_HARD = ((frozenset(_RARE_REF_HARD) | _LANE_HARD | _LANE_GARBLE | {"excluded", "glyph_timeout"})
                    - _GROUP_FLOW_OWN_DOUBTS)


#: 看图判裁定（`feedback/rulings`，group=O）：提示词版本、A24 名下的子类、不碰的疑问
from ..feedback.rulings import VIS_RULING_GROUP as _VIS_RULING_GROUP, VIS_RULING_SPECS as _RULING_SPECS   # noqa: E402  写入校验同一份


_VIS_RULING_VER = _RULING_SPECS[0][0]


_VIS_RULING_SUBCLASSES = _RULING_SPECS[0][1]


#: 整理本缺字（〓）按新图源文本层取字／私用码「一码一字」表（`research/a24/pua_src`，A24 2026-11-03），提示词版本 → 收的子类
#: ctx-m1＝只读文意终审（A24 2026-11-04，两路独立会话双 high＋字形分或≥2 来源，按组定越不越过整理本；`admit_ok` 写入时已判），Z＝字组格、N＝形近护栏格
_VIS_RULING_SPECS = _RULING_SPECS


_VIS_HALF_BAD = frozenset({"clipped", "frame_residue"})   # vis_ruling_half 下带这些切分疑点的半格不放


def _ruling_han(c) -> bool:
    """裁定字须是汉字（统一表意文字各区＋兼容表意）：汉字区以外的码位、私用码、符号、占位一律不放（Ext J 的 U+323B0–3347F 是 Unicode 17 的真汉字，算）
    （A31 11-05：不能让非汉字经 vis_ruling 通道放行；比 `_is_han` 严，后者连私用码也算）。"""
    if not c or len(c) != 1:
        return False
    o = ord(c)
    return (0x3400 <= o <= 0x4DBF or 0x4E00 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0x20000 <= o <= 0x323AF
            or 0x323B0 <= o <= 0x3347F or 0x2F800 <= o <= 0x2FA1F)


def _override_ok(groups, a: str, b: str) -> bool:
    """a、b 同属 `groups` 里的某个字组（成员含两字）。"""
    from ..groups import near_registry as NR
    reg = NR.load().groups
    return any(g in reg and reg[g].registered and a in reg[g].chars and b in reg[g].chars for g in groups)


def _anchor_cells_sha(ctx, page: int) -> str | None:
    """格锚点后备键用的本页 cells_sha；裁定库里没有带 cells_sha 的裁定就不算（返回 None，行为与没有锚点时完全一样）。"""
    if ctx is None or not _vis_cache().store_.has_anchors():
        return None
    from ..feedback.rulings import page_cells_sha
    return page_cells_sha(ctx.book.id, page, ctx.store)


def _cell_book(cid: str | None) -> str | None:
    """格号的册前缀（`vol31:12:3:4a` → `vol31`）。"""
    return cid.split(":", 1)[0] if cid and ":" in cid else None


def _uid_map(p, ctx, page: int) -> dict | None:
    """`ruling_by_u` 用的本页 {格号: u}（字格身份账按本页当前 cells_sha 查）。开关关、裁定库里没有带 u 的裁定、账里没这一页这次切分
    → None（不读账、不算 sha，行为与开关关时完全一样）。"""
    if not getattr(p, "ruling_by_u", False) or ctx is None:
        return None
    st = _vis_cache().store_
    if not st.has_u():
        return None
    from ..feedback.rulings import page_cells_sha
    sha = page_cells_sha(ctx.book.id, page, ctx.store)
    return st.uid_ledger().lookup(ctx.book.id, page, sha) or None


_U_MISS_WARNED: set = set()


def _warn_u_miss(ctx, page: int, out: list) -> None:
    """按 u 查的读口（`ruling_by_u`、`wenyi_read`）共用：这页有格取不到 u 时打**一行** warning（册:页、缺 u 的格数、原因、cells_sha），
    每页每进程只打一次。只是日志，不改放行、不进产物与指纹（CV0 2026-12-01）。"""
    if ctx is None or (ctx.book.id, page) in _U_MISS_WARNED:
        return
    _U_MISS_WARNED.add((ctx.book.id, page))
    from ..feedback.rulings import u_miss
    try:
        r = u_miss(ctx.book.id, page, ctx.store, [x.id for c in out for x in c.chars], _vis_cache().store_.uid_ledger())
    except Exception as e:  # noqa: BLE001 —— 日志不许把这页弄崩
        _log.warning("u_miss %s:%s 查身份账出错：%s: %s", ctx.book.id, page, type(e).__name__, e)
        return
    if r:
        _log.warning("u_miss %s:%s 缺 u %d／%d 格：%s（cells_sha=%s）", r["book"], r["page"], r["n"], r["total"], r["reason"], r["cells_sha"])


def _anchor_cand_ok(ch: str, cid: str, ref: str | None, mmap: dict | None) -> bool:
    """格锚点命中的附加条件：裁定字＝整理本对位字，或在这格库候选里。"""
    if ref and ch == ref:
        return True
    m = (mmap or {}).get(cid)
    return bool(m and any(c[0] == ch for c in (m.candidates or [])))


def _vis_ruling_pass(p, out: list, amap: dict, store=None, cells_sha: str | None = None, mmap: dict | None = None,
                     umap: dict | None = None, stable: tuple | None = None, same=None) -> int:
    """无组格的看图判裁定（`SeedAdmitParams.vis_rulings`）：待审格按前后文窗口（与 `ctx_hash` 同口径，宽 20）查裁定库，
    命中高把握可放的裁定 → 放行成裁定的字（通道 `vis_ruling`，provenance `match`，`evidence.vis_ruling` 留裁定摘要）。
    另：已放行格命中 `route=code_conflict` 的 src-1 裁定（同一私用码在源文本里是另一个字）→ 降回待审（见下）。
    → 放行格净增数（新放行减降审；调用方据此改页头 n_auto/n_review，v0.6.2 漏减降审致页头与格数不符）。窗口先整页算好再改格（相邻漏字格互为上下文，边改边算会让窗口变样、键对不上）。"""
    from ..groups.context import WIDTH
    from ..utils.jiazhu_order import sort_by_reading
    store = store if store is not None else _vis_cache().store_
    seq = [r for c in sort_cols(out) for r in sort_by_reading(c.chars)
           if not (r.doubts and "excluded" in r.doubts)]
    todo, adm = [], []
    for i, r in enumerate(seq):
        if r.provenance == "human" or r.channel == "human":
            continue
        if _VIS_RULING_HARD & {d for d in (r.doubts or []) if isinstance(d, str)} or (r.evidence or {}).get("occluded"):
            continue
        (adm if r.admit else todo).append((r, _clf_ctx(seq, amap, i, -1, WIDTH), _clf_ctx(seq, amap, i, 1, WIDTH)))
    # 窗口键新口径（`vis_ruling_stable_ctx`，缺省关）：键的前后文改取上游稳定字。过渡期新旧都查——先新后旧，一格只取先命中的那条、不合并，
    # 命中记 `vis_ruling.ctx_hit`＝new|old（CV0 2026-12-01；去掉旧口径的条件见 doc/4-定字/看图判裁定窗口键.md）
    swin: dict = {}
    if getattr(p, "vis_ruling_stable_ctx", False) and stable is not None:
        from ..feedback import wenyi as _wy
        _cof = _wy.stable_char_of(*stable)
        swin = {r.id: (_stable_ctx(seq, _cof, i, -1, WIDTH), _stable_ctx(seq, _cof, i, 1, WIDTH)) for i, r in enumerate(seq)}
    n = 0
    # 降审：已放行（非人裁）格的窗口命中 src-1 的 code_conflict 裁定（该码的唯一字≠现放行字，admit_ok=False）→ 降回待审，
    # doubt `src_code_conflict`。从净增数里减掉；放行遍在后，同格不会被本遍降下来又放回去（它已是 admit 才进 adm）。
    for r, left, right in adm:
        v = store.get(_VIS_RULING_GROUP, "src-1", left, right)
        if (not v or v.get("route") != "code_conflict" or v.get("admit_ok") or v.get("conf") != "high"
                or v.get("subclass") != "PUA" or not v.get("char") or v["char"] == r.char
                or (v.get("ref") or "") != ((amap.get(r.id) or (None,))[0] or "")):
            continue
        _demote(r, "src_code_conflict")
        r.evidence = {**(r.evidence or {}), "src_code_conflict": {k: v.get(k) for k in ("char", "why", "cell", "src")}}
        r.admit, r.channel, r.provenance = False, None, ""
        r.doubts = list(dict.fromkeys(list(r.doubts or []) + ["src_code_conflict"]))
        n -= 1
    ovr = p.ruling_override_groups
    extra = frozenset(x.strip() for x in (getattr(p, "vis_ruling_ctx_subclasses", "") or "").split(",") if x.strip())
    specs = tuple((ver, subs | extra) if ver == "ctx-m1" else (ver, subs) for ver, subs in _VIS_RULING_SPECS) if extra else _VIS_RULING_SPECS
    skip_half = getattr(p, "group_flow_llm_skip_half", False) and not getattr(p, "vis_ruling_half", False)
    half_ok = getattr(p, "group_flow_llm_skip_half", False) and getattr(p, "vis_ruling_half", False)
    rget = getattr(store, "get_equiv", store.get)
    loose = getattr(p, "ruling_anchor_loose", False)
    from ..feedback.rulings import payload_level
    o1_ok = frozenset(x.strip() for x in (getattr(p, "vis_o1_release_batches", "") or "").split(",") if x.strip())
    blocked: list = []                               # 本格命中但按口径不放的 vis-o1 裁定（只记候选）

    def _may(ver, x) -> bool:
        if ver != "vis-o1" or payload_level(x) == "human" or x.get("_batch") in o1_ok or "*" in o1_ok:
            return True
        blocked.append({"char": x.get("char"), "ver": ver, "batch": x.get("_batch"), "cell": x.get("cell")})
        return False

    for r, left, right in todo:
        blocked.clear()
        # 当场记下本遍的窗口（裁定键）：产物是整遍跑完的状态，后面几遍放行／降审的邻格会让从产物重算的窗口与这里不同，
        # manager 写终审裁定键、rulings-hits 补键直接用这个（A33 11-20，全唐文 027:59:4:7）。
        r.evidence = {**(r.evidence or {}), "vis_ctx": {"left": left, "right": right,
                                                        "ref": (amap.get(r.id) or (None,))[0] or ""}}
        is_half = (r.id or "")[-1:] in ("a", "b")
        if half_ok and is_half and any(isinstance(d, str) and (d in _VIS_HALF_BAD or d.startswith(("jiazhu_", "split_")))
                                        for d in (r.doubts or [])):
            continue                                 # 半格本身带切分疑点：不放（A22 评估 11-12）
        if skip_half and (r.id or "")[-1:] in ("a", "b"):
            continue                                 # 夹注半格不靠终审裁定放行（等金标证据再开）
        # 精确键没中再查版本等价表（`RulingStore.get_equiv`，GM4／CV4 11-24）；护栏照旧，白名单按目标版本 vt 判
        def _win_hit(lf, rt):
            return next(((ver, x) for ver, subs in specs
                         for x in [rget(_VIS_RULING_GROUP, ver, lf, rt)]
                         if x and x.get("admit_ok") and x.get("conf") == "high" and x.get("char") and not x.get("other")
                         and _ruling_han(x["char"]) and x.get("subclass") in subs and _may(ver, x)), None)
        ctx_hit = None
        if swin:
            sl, sr = swin[r.id]
            r.evidence["vis_ctx_stable"] = {"left": sl, "right": sr, "src": _wy.CTX_SRC}     # 写方按它写新口径的窗口键
            hit, hit_old = _win_hit(sl, sr), _win_hit(left, right)
            if hit is not None:
                ctx_hit = {"ctx_hit": "new"}
                if hit_old is not None and hit_old[1].get("char") != hit[1].get("char"):
                    ctx_hit["ctx_old_char"] = hit_old[1].get("char")     # 新旧两条字不同：只取新的，记下供翻转清单核（出现即 bug）
            elif hit_old is not None:
                hit, ctx_hit = hit_old, {"ctx_hit": "old"}
        else:
            hit = _win_hit(left, right)
        ref_ = (amap.get(r.id) or (None,))[0]
        if hit is None and cells_sha:
            # 格锚点后备键（GM4／CV4 11-24，裁定键长期方案③）：窗口键都没中 → 格号＋写裁定时 cells_sha＋ref 全对，
            # 且裁定字在库候选里或＝整理本字；其余护栏同上
            if loose:
                ancs = [(ver, subs, store.get_anchor(_VIS_RULING_GROUP, ver, r.id, cells_sha, ref_, left, right, loose=True))
                        for ver, subs in specs]
                cf = [x for _, _, x in ancs if x and x.get("ruling_conflict")]
                if cf:
                    r.evidence = {**(r.evidence or {}), "ruling_conflict": cf[0]["rows"]}   # 同格多条裁定字不同：不放行
                    continue
                hit = next(((ver, x) for ver, subs, x in ancs
                            if x and x.get("admit_ok") and x.get("conf") == "high" and x.get("char") and not x.get("other")
                            and _ruling_han(x["char"]) and x.get("subclass") in subs and _anchor_cand_ok(x["char"], r.id, ref_, mmap) and _may(ver, x)), None)
            else:
                hit = next(((ver, x) for ver, subs in specs
                            for x in [store.get_anchor(_VIS_RULING_GROUP, ver, r.id, cells_sha, ref_, left, right)]
                            if x and x.get("admit_ok") and x.get("conf") == "high" and x.get("char") and not x.get("other")
                            and _ruling_han(x["char"]) and x.get("subclass") in subs and _anchor_cand_ok(x["char"], r.id, ref_, mmap) and _may(ver, x)), None)
        if hit is None and umap and umap.get(r.id):
            # 按字格永久编号 u 查（书级 `ruling_by_u`，CV0 T3 11-24）：窗口键、等价、锚点都没中 → 同册同 u 的裁定（宽松档口径），
            # 裁定字在库候选或＝整理本字；其余护栏同上，ref 一致等照旧在下面核
            ubs = [(ver, subs, store.get_by_u(_VIS_RULING_GROUP, ver, _cell_book(r.id), umap[r.id], left, right)) for ver, subs in specs]
            cf = [x for _, _, x in ubs if x and x.get("ruling_conflict")]
            if cf:
                r.evidence = {**(r.evidence or {}), "ruling_conflict": cf[0]["rows"]}   # 同 u 多条裁定字不同：不放行
                continue
            hit = next(((ver, x) for ver, subs, x in ubs
                        if x and x.get("admit_ok") and x.get("conf") == "high" and x.get("char") and not x.get("other")
                        and _ruling_han(x["char"]) and x.get("subclass") in subs and _anchor_cand_ok(x["char"], r.id, ref_, mmap) and _may(ver, x)), None)
        vt, v = hit if hit else (None, None)
        if not v:
            if blocked:
                r.evidence = {**(r.evidence or {}), "vis_candidate": dict(blocked[0])}
            f = store.get(_VIS_RULING_GROUP, "ctx-m1", left, right)
            if f and f.get("gate") == "ref_lead_fail" and (f.get("ref") or "") == (ref_ or ""):
                r.evidence = {**(r.evidence or {}), "ref_lead_fail": f.get("ref_lead") or {}}   # 终审 ref_lead 证人没过：留审，记下供统计
            continue
        if (v.get("ref") or "") != (ref_ or ""):
            continue                                 # 整理本对位字变了：不是当初看的那一格
        if getattr(p, "ruling_release_gate", True):
            # AI 放行闸（2026-12-03，用户定「放行要有第二个独立证据」；groups/release_gate）：B（等于机器首选或整理本字）、A（纯文意组）放；
            # G（形近组内、与二者都不同）须有看图路／检索出处；C（组外）、两路不一致、非 high 不放，留人审并记 `release_gate_hold`
            from ..groups import release_gate as _rg
            _m = (mmap or {}).get(r.id)
            _cands = list(getattr(_m, "candidates", None) or [])
            _machine = (_cands[0][0] if _cands else None) or r.char or ""
            _why = _rg.release_gate(v["char"], _machine, ref_ or "", v, same=same, carve=_rg.carve_pairs(getattr(p, "ruling_carve_pairs", "")),
                                    diff_hold=getattr(p, "ref_diff_blind_hold", True),
                                    ref_tier=getattr(p, "ref_quality_tier", "very_high"))
            if _why:
                r.evidence = {**(r.evidence or {}), "release_gate_hold": {"char": v["char"], "why": _why, "ver": vt}}
                continue
        if half_ok and is_half and (v.get("cell") != r.id or v["char"] != ref_):
            continue                                 # 半格：裁定的格号须＝当前格号（重切后不落到别的图），且字＝整理本字（不走白名单越过）
        if ovr is not None and vt == "ctx-m1" and ref_ and v["char"] != ref_ and not _override_ok(ovr, v["char"], ref_):
            continue                                 # 越过整理本：字与整理本字不同属白名单字组 → 留审
        ds = list(r.doubts or [])
        vr = {k: v.get(k) for k in ("char", "conf", "why", "model", "prompt_ver", "cell", "subclass", "route")}
        # 终审 ref_lead 证人放行：via=ref_lead（层、领先量）；ruling_key／ruling_ver 只在非窗口精确命中时有
        vr.update({k: v[k] for k in ("via", "ref_lead", "ruling_key", "ruling_ver") if v.get(k)})
        if ctx_hit:
            vr.update(ctx_hit)                       # 窗口键命中的是新口径还是旧口径
        if getattr(p, "vis_ruling_mark_human", False):
            from ..feedback.rulings import payload_level
            _lv = payload_level(v)
            if _lv != "ai":
                vr["level"] = _lv                    # 审计口径：命中的是人判（human）或来源不明（unknown）的裁定（评测 human_leak 数它）；ai 不写；缺省关＝不写
        if v.get("ruling_key") == "u":
            vr.update({"u": v.get("u"), "win_sides": v.get("win_sides")})   # 按 u 命中：u 与前后 2 字哪侧相同
        elif v.get("ruling_key") == "anchor":
            if v.get("win_sides"):
                vr["win_sides"] = v["win_sides"]     # 宽松档：前后 2 字哪侧相同
            else:
                vr["window_diff"] = v.get("window_diff")
        r.evidence = {**(r.evidence or {}), "vis_ruling": vr,
                      "lifted_from": {"char": r.char, "doubts": ds}}
        if half_ok and is_half:
            r.evidence["half"] = True                # 统计用，字形库可据此排除
        r.char, r.admit, r.channel, r.provenance, r.doubts = v["char"], True, "vis_ruling", "match", []
        n += 1
    return n


def _wenyi_umap(ctx, page: int) -> dict | None:
    """`wenyi_read` 用的本页 {格号: u}：同 `_uid_map`，但不要求 `ruling_by_u`、不要求裁定库有带 u 的裁定。没账／没这页这次切分 → None。"""
    if ctx is None:
        return None
    from ..feedback.rulings import page_cells_sha
    sha = page_cells_sha(ctx.book.id, page, ctx.store)
    return _vis_cache().store_.uid_ledger().lookup(ctx.book.id, page, sha) or None


_WENYI_BLOCK = frozenset({"near_form", "occluded", "excluded", "glyph_timeout", "llm_lowconf"})


def _wenyi_stable(align_page, match_page) -> tuple:
    """读口算键用的两张稳定取字表 `(ref, top)`：`wenyi.stable_maps`（写方读方同一处）。"""
    from ..feedback import wenyi as wy
    return wy.stable_maps(align_page, match_page)


def _is_seed_rec(r) -> bool:
    """这一格的现字是不是冷启动种子（第四步 char_decide 标 `provenance="seed"`，或 `evidence.seed`）。"""
    return r.provenance == "seed" or bool((r.evidence or {}).get("seed"))


def _wenyi_cache_pass(p, out: list, amap: dict, umap: dict | None, wstore=None, stable: tuple | None = None) -> int:
    """文意缓存读口（`SeedAdmitParams.wenyi_read`，缺省关；cv 跨板块接口第八节路径①）。→ 放行格净增数。
    条件见 `wenyi_read` 字段说明。键的上下文用**上游稳定字**（`wenyi.CTX_SRC`＝`ref_or_3a`：整理本对位字，没有用 3a 首位候选；
    `stable`＝`wenyi.stable_maps(align_ref 页, glyph_match 页)` 的两张表，与写方同一处），不用第四步放行中途的字——
    邻格被别的遍改字键不漂（2026-12-01，史記 37:83:1:14 因邻格「軰」后改「輩」读不中）。只升不降；放行记在现有通道名 `vis_ruling`、`evidence.wenyi`。"""
    from ..feedback import wenyi as wy
    from ..groups import wenyi as wg
    if not umap or not p.wenyi_models or not p.wenyi_prompt_shas:
        return 0
    wstore = wstore if wstore is not None else wy.open_store()
    gs = {g: set(cs) for g, cs in wg.groups().items() if g in set(p.wenyi_groups)}
    if not gs:
        return 0
    cols = [{"col": c.col, "chars": [{"id": r.id, "slot": r.slot, "sub": _id_sub(r.id),
                                      "char": None} for r in c.chars]} for c in out]     # 只定读序；字由 char_of 取
    char_of = wy.stable_char_of(*(stable or ({}, {})))
    todo = []
    for c in out:
        for r in c.chars:
            seed = _is_seed_rec(r)
            if not seed and (r.admit or r.provenance == "human" or r.channel == "human"):
                continue                                 # 种子格（冷启动字卡）不算人裁：照读缓存，但只记证据（见下）
            if (r.id or "")[-1:] in ("a", "b"):
                continue                                 # 夹注半格一律留人审
            if _WENYI_BLOCK & {d for d in (r.doubts or []) if isinstance(d, str)} or (r.evidence or {}).get("occluded"):
                continue
            if not umap.get(r.id):
                continue
            lr = wy.context([cols], r.id, char_of=char_of)
            if lr is not None:
                todo.append((r, wy.ctx_sha(*lr)))
    n = 0
    ovr = p.ruling_override_groups
    for r, sha in todo:
        seed = _is_seed_rec(r)
        ref_ = (amap.get(r.id) or (None,))[0]
        # 同格多套（模型, 提示）并存：按 `wenyi_models`×`wenyi_prompt_shas` 的书写顺序取第一条命中的当主记录（它没定就不放，不往后找）；
        # 后面命中的记录里有 settled 而字不同的 → 两套模型打架，不放
        hits = [x for m in p.wenyi_models for ps in p.wenyi_prompt_shas
                for x in [wstore.lookup(_cell_book(r.id), umap[r.id], sha, m, ps)] if x]
        if not hits:
            continue
        rec = hits[0]
        if any(x.get("state") == "settled" and x.get("char") != rec.get("char") for x in hits[1:]):
            r.evidence = {**(r.evidence or {}), "wenyi_seen": {"state": "conflict", "u": umap[r.id]}}   # 只记，不改放行
            continue
        st = rec.get("state")
        if st in ("variant", "blank"):
            r.evidence = {**(r.evidence or {}), "wenyi_seen": {"state": st, "u": umap[r.id]}}   # 只记，不改放行
            continue
        if seed:
            # 种子格（冷启动字卡，不算对该格上下文的人裁；GM3 口径 A，12-14）：只记缓存的判断，不改字、不改放行；
            # 判字≠种子字（第四步 char_decide 据 evidence.wenyi_vs_seed 决定挂待审）
            if st == "settled" and not rec.get("low_conf"):
                vs = wy.votes(rec)
                c0 = rec.get("char")
                r.evidence = {**(r.evidence or {}), "wenyi_vs_seed": {
                    "char": c0, "seed_char": r.char, "agree": c0 == r.char, "n": vs.get(c0, 0) if c0 else 0,
                    "model": rec.get("model"), "prompt_sha": rec.get("prompt_sha"), "u": umap[r.id], "ctx_sha": sha}}
            continue
        if st != "settled" or rec.get("low_conf"):
            continue
        v = wy.votes(rec)
        ch = rec.get("char")
        if not ch or len(v) != 1 or v.get(ch, 0) < 2 or not _ruling_han(ch):
            continue
        grp = next((g for g, m in gs.items() if ch in m and ((r.char in m) or (ref_ in m))), None)
        if grp is None:
            continue                                 # 答案字与格现字、整理本字都不同组：不是文意组问题，不放
        if ref_ and ch != ref_ and ovr is not None and not _override_ok(ovr, ch, ref_):
            continue
        ds = list(r.doubts or [])
        r.evidence = {**(r.evidence or {}),
                      "wenyi": {"char": ch, "group": grp, "n": v[ch], "model": rec.get("model"), "wenyi_ver": rec.get("wenyi_ver"),
                                "prompt_sha": rec.get("prompt_sha"), "u": umap[r.id], "ctx_sha": sha, "ctx_src": wy.CTX_SRC},
                      "lifted_from": {"char": r.char, "doubts": ds}}
        r.char, r.admit, r.channel, r.provenance, r.doubts = ch, True, "vis_ruling", "match", []
        n += 1
    return n


def _seed_wenyi_pass(out: list, min_votes: int = 2) -> int:
    """种子格 × 文意缓存（CV4 2026-12-14，GM3 口径 A）。→ 被降回待审的格数。

    `_wenyi_cache_pass` 对种子格（`provenance="seed"`）只记 `evidence.wenyi_vs_seed`。这里：AI 文意**高置信**
    （缓存 settled 且非 low_conf、采样同字票数 ≥ `min_votes`）判的字≠种子字 → 种子格退回待审（doubt `seed_wenyi_conflict`，
    保持 AI 分析、不放行、不改字），其余种子格不动（一致或没缓存都照种子字放行）。"""
    n = 0
    for c in out:
        for r in c.chars:
            if not r.admit or r.provenance != "seed":
                continue
            v = (r.evidence or {}).get("wenyi_vs_seed")
            if not v or v.get("agree") or not v.get("char") or int(v.get("n") or 0) < min_votes:
                continue
            _demote(r, "seed_wenyi_conflict")
            r.evidence = {**(r.evidence or {}), "seed_wenyi_conflict": {k: v.get(k) for k in ("char", "seed_char", "n", "model")}}
            r.admit, r.channel = False, None
            r.doubts = list(dict.fromkeys(list(r.doubts or []) + ["seed_wenyi_conflict"]))
            n += 1
    return n


#: `fold_aspect` 判窄字／宽字的组与字（组 id → (窄字, 宽字)）
_FOLD_ASPECT_PAIRS = {"ry": ("日", "曰")}


def _rg_carve(p) -> dict:
    """放行闸的刻形字对表（书级 `ruling_carve_pairs`；`ctx_release_gate` 关或没配＝空）。"""
    if not getattr(p, "ctx_release_gate", True) or not getattr(p, "ruling_carve_pairs", ""):
        return {}
    from ..groups import release_gate as _rg
    return _rg.carve_pairs(p.ruling_carve_pairs)


def _fold_pass(p, out: list, amap: dict, mmap: dict | None = None, store=None, coord: dict | None = None,
               wh: dict | None = None, dmap: dict | None = None, cells_sha: str | None = None, umap: dict | None = None,
               aspect: dict | None = None, gate=None, same=None) -> int:
    """折叠组（`SeedAdmitParams.fold_groups`）：待审格的字组在名单里、整理本字在组内 → 放整理本字。→ 放行数净增。
    护栏（缺省关）：`fold_ruling_first` 有本组裁定先用裁定字；`fold_lib_top_in_group` 库首位须在组内；
    扩展 `fold_coord_ref`（`coord` 由调用方给）：现役对位缺用坐标对位、未入组格按库首位入折叠组。
    字形宽高（`fold_aspect`，`wh` 由调用方给）按 `_FOLD_ASPECT_PAIRS` 判窄字／宽字；`fold_aspect_ctx_veto`（`dmap`＝context_decide）可否决。
    夹注 a/b 半格不处理（原 `fold_jiazhu`／`fold_aspect_jiazhu`／`fold_aspect_pairs`／`fold_aspect_ink` 无书开，2026-11-23 CV4 删）。
    框架与各书标定见 `doc/字组/折叠组.md`。"""
    from ..groups import near_registry as NR
    reg = NR.load().groups
    pairs = _FOLD_ASPECT_PAIRS
    wins: dict = {}
    no_ref = not p.fold_ref_char
    if p.fold_ruling_first or no_ref:
        from ..groups.context import WIDTH
        from ..utils.jiazhu_order import sort_by_reading
        seq = [r for c in sort_cols(out) for r in sort_by_reading(c.chars)
               if not (r.doubts and "excluded" in r.doubts)]
        wins = {r.id: (_clf_ctx(seq, amap, i, -1, WIDTH), _clf_ctx(seq, amap, i, 1, WIDTH)) for i, r in enumerate(seq)}
        store = store if store is not None else _vis_cache().store_
        l3 = _l3_online(p)
    n = 0
    for c in out:
        for r in c.chars or []:
            half = (r.id or "")[-1:] in ("a", "b")
            if r.admit or r.provenance == "human" or r.channel == "human" or half:
                continue
            ds = {d for d in (r.doubts or []) if isinstance(d, str)}
            occ = "occluded" in ds or bool((r.evidence or {}).get("occluded"))
            if (_VIS_RULING_HARD - {"occluded"}) & ds or "excluded" in ds or (occ and not p.fold_occluded):
                continue
            gid = ((r.evidence or {}).get("group") or {}).get("id")
            ref = (amap.get(r.id) or (None,))[0]
            via_coord = False
            if occ:
                # 遮挡格：整理本字与库首位须同在一个折叠组里才归组（整理本字只判归组，不定字，见 `fold_occluded`）
                cand0 = (list(getattr(mmap.get(r.id) if mmap else None, "candidates", None) or [(None, 0.0)]))[0]
                top = cand0[0]
                lax = p.fold_occluded_lib_max_cov is not None and float(cand0[1] or 0.0) < p.fold_occluded_lib_max_cov
                gid = next((g for g in p.fold_groups if g in reg and reg[g].registered and ref in reg[g].chars
                            and (lax or top in reg[g].chars)), None)
                if gid is None:
                    continue
            if p.fold_coord_ref:
                if not ref and coord and coord.get(r.id) not in (None, "", *GAP_CHARS):
                    ref, via_coord = coord[r.id], True
                if gid is None and ref:
                    top = (list(getattr(mmap.get(r.id) if mmap else None, "candidates", None) or [(None,)]))[0][0]
                    gid = next((g for g in p.fold_groups if g in reg and reg[g].registered and top in reg[g].chars
                                and ref in reg[g].chars), None)
            if gid not in p.fold_groups or gid not in reg or not reg[gid].registered:
                continue
            mem = reg[gid].chars
            if not no_ref and (not ref or ref not in mem):
                continue
            if p.fold_lib_top_in_group:
                cands = list(getattr(mmap.get(r.id) if mmap else None, "candidates", None) or [])
                if not cands or cands[0][0] not in mem:
                    continue
            ch, via, extra, veto = None, None, {}, None
            th = p.fold_aspect
            pair = pairs.get(gid)
            ar = None
            if th and pair and pair[0] in mem and pair[1] in mem and (gate is None or gate.aspect_ok(gid)):
                if aspect is not None:                # 4d（A2）按组宽高比证据：同一个 w/h，4d 已算好
                    ar = (aspect.get(r.id) or {}).get(gid)
                elif wh and r.id in wh:
                    w, h = wh[r.id]
                    ar = w / h if (h and h > 0 and w) else None
            if ar is not None:
                if ar >= th[1]:
                    ch = pair[1]
                elif ar <= th[0]:
                    ch = pair[0]
                if ch is not None:
                    via, extra = "aspect", {"aspect": round(ar, 3)}
                    if p.fold_aspect_ctx_veto is not None:
                        other = pair[0] if ch == pair[1] else pair[1]
                        pr = dict(getattr((dmap or {}).get(r.id), "ranked", None) or []).get(other, 0.0)
                        g_ev = (r.evidence or {}).get("group") or {}
                        gt = next((t for t in g_ev.get("solvers") or [] if t.get("solver") == "ctx"), None) if g_ev.get("id") == gid else None
                        # 组内文意：L1 规则不算（殿本 H01 37 格错 15、史記 06:46「李奇曰」ry-ext-r1 误给日，SJ 11-08）；带概率的（L2）要到阈值
                        g_other = bool(gt and gt.get("char") == other and str(gt.get("why", "")).startswith("agree")
                                       and str(gt.get("via") or "ctx").split(":")[-1] != "ctx_l1"
                                       and (gt.get("p") is None or float(gt["p"]) >= p.fold_aspect_ctx_veto))
                        if pr >= p.fold_aspect_ctx_veto or g_other:
                            # 上下文排名或字组文意解法给了另一个字（名单页「日講官」没有 context_decide 排名，组内文意给日，SJ 11-08）
                            veto = {"aspect": round(ar, 3), "char": ch, "ctx": other, "prob": round(pr, 3),
                                    **({"group_ctx": gt.get("via") or "ctx"} if g_other else {})}
                            ch, via, extra = None, None, {}
            if ch is None and (p.fold_ruling_first or no_ref) and r.id in wins and gid in l3 and (gate is None or gate.ctx_ok(gid)):
                v = getattr(store, "get_equiv", store.get)(gid, l3[gid]["ver"], *wins[r.id])
                if v is None and cells_sha:
                    # 格锚点后备键（裁定键长期方案③）：格号＋写裁定时 cells_sha＋整理本对位字全对，裁定字在库候选或＝对位字
                    aref = (amap.get(r.id) or (None,))[0]
                    if p.ruling_anchor_loose:
                        # 宽松档：只收 high（`_anchor_loose` 里筛）；同格多条字不同记 ruling_conflict 不放行
                        a = store.get_anchor(gid, l3[gid]["ver"], r.id, cells_sha, aref, *wins[r.id], loose=True)
                        if a and a.get("ruling_conflict"):
                            r.evidence = {**(r.evidence or {}), "ruling_conflict": a["rows"]}
                            a = None
                    else:
                        a = store.get_anchor(gid, l3[gid]["ver"], r.id, cells_sha, aref, *wins[r.id])
                    if a and a.get("char") and _anchor_cand_ok(a["char"], r.id, aref, mmap):
                        v = a
                if v is None and umap and umap.get(r.id):
                    # 按字格永久编号 u 查（书级 `ruling_by_u`，CV0 T3 11-24）：宽松档口径（只收 high），裁定字在库候选或＝对位字
                    aref = (amap.get(r.id) or (None,))[0]
                    a = store.get_by_u(gid, l3[gid]["ver"], _cell_book(r.id), umap[r.id], *wins[r.id])
                    if a and a.get("ruling_conflict"):
                        r.evidence = {**(r.evidence or {}), "ruling_conflict": a["rows"]}
                        a = None
                    if a and a.get("char") and _anchor_cand_ok(a["char"], r.id, aref, mmap):
                        v = a
                if v and v.get("char") in mem and v.get("conf") in ("high", "mid") and not v.get("other"):
                    ch, via = v["char"], "ruling"
                    extra = {k: v[k] for k in ("ruling_key", "ruling_ver") if v.get(k)}   # 版本等价／格锚点命中（GM4／CV4 11-24）
                    if v.get("ruling_key") == "u":
                        extra.update({"u": v.get("u"), "win_sides": v.get("win_sides")})
                    elif v.get("ruling_key") == "anchor":
                        if v.get("win_sides"):
                            extra["win_sides"] = v["win_sides"]
                        else:
                            extra["window_diff"] = v.get("window_diff")
            if ch is None and p.fold_ctx_vias and (gate is None or gate.ctx_ok(gid)):
                g_ev = (r.evidence or {}).get("group") or {}
                t = next((t for t in g_ev.get("solvers") or [] if t.get("solver") == "ctx"), None) if g_ev.get("id") == gid else None
                if (t and t.get("char") in mem and str(t.get("why", "")).startswith("agree")
                        and str(t.get("via") or "ctx").split(":")[-1] in p.fold_ctx_vias and (t.get("strong") or not p.fold_ctx_strong)):
                    ch, via, extra = t["char"], "ctx", {"ctx": t.get("via") or "ctx", **({"strong": True} if t.get("strong") else {})}
                    if getattr(p, "ctx_release_gate", True):
                        # 文意通道过放行闸（2026-12-04）：只有文意一路证据，B／A 档放，strong 的 G 要看图路（这里没有）、非 strong 只限 A／B 档；
                        # 被拦就当文意没给字：往下走整理本字（或待文意），记 `evidence.release_gate_hold`
                        from ..groups import release_gate as _rg
                        _m = (mmap or {}).get(r.id)
                        _cands = list(getattr(_m, "candidates", None) or [])
                        _why = _rg.ctx_release_gate(ch, (_cands[0][0] if _cands else None) or r.char or "", ref or "",
                                                    strong=bool(t.get("strong")), same=same, carve=_rg_carve(p),
                                                    diff_hold=getattr(p, "ref_diff_blind_hold", True),
                                    ref_tier=getattr(p, "ref_quality_tier", "very_high"))
                        if _why:
                            r.evidence = {**(r.evidence or {}), "release_gate_hold": {"char": ch, "why": _why, "via": "fold_ctx"}}
                            ch, via, extra = None, None, {}
            if ch is None:
                if no_ref:
                    fp = {"group": gid, **({"ctx_veto": veto} if veto else {})}
                    r.evidence = {**(r.evidence or {}), "fold_pending": fp}   # 已归组、字待文意
                    continue
                ch, via = ref, "ref"
            fold = {"group": gid, "ref": ref, "via": via, **extra}
            if via_coord:
                fold["coord"] = True
            r.evidence = {**(r.evidence or {}), "fold": fold,
                          "lifted_from": {"char": r.char, "doubts": list(r.doubts or [])}}
            r.char, r.admit, r.channel, r.provenance, r.doubts = ch, True, "fold", "match", []
            n += 1
    return n


def _resolve_data_path(v: str) -> str:
    """书级模型路径：绝对路径照用；相对路径先找数据目录（随中心库走），再找工作区。"""
    from pathlib import Path
    from ..core.workspace import REPO_ROOT, data_root, workspace_root
    q = Path(v).expanduser()
    if q.is_absolute():
        return str(q)
    from ..core.book_config import data_roots
    for droot in data_roots():
        if (droot / q).exists():
            return str(droot / q)
    return str((workspace_root() or REPO_ROOT) / q)


def _check_near_p_groups(p, ctx) -> None:
    """`group_flow_near_p` 配的组 id 必须是 3b `glyph_near.groups` 里配了的组 id（产物 `near[组]` 的键就是它）：对不上就报错，
    不静默取空（CV0 11-30 要求）。例：殿本 3b 组叫 gong、字组流程组叫 guan，开 near_p 要把 3b 组改名 guan。
    取不到 glyph_near 的参数（测试替身、没这一步）不检查。"""
    pf = getattr(ctx, "params_for", None)
    if pf is None:
        return
    try:
        from ..core.step import STEPS
        gn = pf(STEPS["glyph_near"])
    except Exception:                      # noqa: BLE001 —— 取不到参数就不检
        return
    have = getattr(gn, "groups", None)
    if not isinstance(have, dict):
        return
    miss = sorted(g for g in p.group_flow_near_p if g not in have)
    if miss:
        raise ValueError(f"group_flow_near_p 配了组 {miss}，但 glyph_near.groups 里没有这个组 id（现有：{sorted(have)}）；"
                         f"3b 组 id 必须与字组流程组 id 一致（near_p 读产物 near[组].p）")


def _near_p_map(p, ctx, page: int) -> dict:
    """第三步收尾 `glyph_analyzer` 的组内校准概率：{格 id: {字: p}}，读 `near[组].p`（只取 `group_flow_near_p` 里配了门槛的组，只收 p 不为 None 的字）。

    语义固定为「该组自己的 p」，**不读 `cands[].p`**、不按 `p_src` 前缀过滤（CV3 Q8 把 `cands[].p` 换成全格校准概率后这里不受影响；
    影子期两者同值，产物逐字节同）。
    注意：`near[组]` 的键是书配置 `glyph_near.groups` 里的组 id，必须与 `group_flow_near_p` 的组 id 一致（殿本现配的 3b 组叫 gong、字组流程组叫 guan，开 near_p 时要把 3b 组改名 guan，或另写别名）。没开 `group_flow_near_p` 或没产物 → 空；配的组 id 不在 `glyph_near.groups` 里 → ValueError。"""
    if not p.group_flow_near_p or ctx is None:
        return {}
    pf = _opt(ctx, "glyph_analyzer", page)
    if pf is None:
        return {}
    _check_near_p_groups(p, ctx)
    out: dict = {}
    for col in pf.columns:
        for rec in col.chars:
            ng = rec.near_groups()
            m: dict = {}
            for g in p.group_flow_near_p:
                for c, v in ((ng.get(g) or {}).get("p") or {}).items():
                    if v is not None:
                        m[c] = v
            if m:
                out[rec.id] = m
    return out


def _solver_3b_map(ctx, page: int, p, use_gd: bool = True) -> dict:
    """3b `glyph_near` 里 `flow_solver.<解法>:<组>` 的原样结论：{(格 id, 组 id, 解法): 证据（去 method）}（CV4 11-28，4d 只看图解法改读 3b）。

    只收 `group_flow_solver_from_3b` 里的解法、证据里有 `why` 且没有 `error` 的格（3b 只算主切法，备选切法列自然查不到 → 本地现算）。
    `methods_sha` 里 `<组>:flow_solver.<解法>=<指纹>` 与本地 `flow_solver.solver_fingerprint` 不符 → 警告一次、该 (组, 解法) 本页退回本地现算。
    没开、读不到 3b → 空表。`use_gd`：先读 4d `group_decision` 产物的快照；4d 步自己取快照时传 False。"""
    from ..groups.flow_solver import SOLVERS, solver_fingerprint
    on = set(getattr(p, "group_flow_solver_from_3b", None) or ()) & set(SOLVERS)
    if not on or ctx is None:
        return {}
    if use_gd:
        gd = _opt(ctx, "group_decision", page)
        if gd is not None and "solver" in gd.ran:
            return gd.solver_map()
    try:
        pn = ctx.product("glyph_near", page)
    except Exception:                      # noqa: BLE001 —— 可选上游：没有就全部本地现算
        return {}
    got: dict = {}
    for cn in getattr(pn, "columns", None) or []:
        for nr in cn.chars or []:
            for mo in nr.methods or []:
                head = mo.method.split(":", 1)[0]
                if not head.startswith("flow_solver."):
                    continue
                sv = head.split(".", 1)[1]
                ev = mo.evidence or {}
                if sv not in on or "error" in ev or "why" not in ev:
                    continue
                got[(nr.id, nr.group, sv)] = {k: v for k, v in ev.items() if k != "method"}
    if got:
        have = {}
        for x in (pn.methods_sha or "").split(";"):
            g, _, rest = x.partition(":")
            if rest.startswith("flow_solver."):
                have[(g, rest.split("=", 1)[0].split(".", 1)[1])] = rest.split("=", 1)[1] if "=" in rest else ""
        bad = {gs for gs in {(k[1], k[2]) for k in got} if have.get(gs) != solver_fingerprint(*gs)}
        if bad:
            if hasattr(ctx, "log"):
                ctx.log(f"⚠️ seed_admit p{page}：3b glyph_near 的 flow_solver 指纹与本步不一致（{sorted(f'{g}.{s}' for g, s in bad)}），"
                        f"这几个解法本页退回本地现算；让两边指同一份模板库／判法参数可读 3b")
            got = {k: v for k, v in got.items() if (k[1], k[2]) not in bad}
    return got


def _entry_config(p):
    """只够 `groups.flow.entry` 用的 `FlowConfig`（4d `group_decision` 出入口归属用；CV4 P3c 2026-11-28）：取值与 `_flow_config` 里同名字段逐个相同，
    但不装文意表、裁定库缓存、字频这些入口不读的东西（`tests/decide/test_group_decision.py` 核对两者入口读的字段一致）。"""
    from ..groups.flow import FlowConfig
    return FlowConfig(groups=tuple(p.group_flow), delta=p.group_flow_delta, min_cov=p.group_flow_min_cov, joint=True,
                      tolerate_extra={g: str(v) for g, v in p.group_flow_tolerate_extra.items()},
                      ref_free_groups=frozenset(p.group_flow_ref_free),
                      lift_ref_guard=True, provisional=p.group_flow_provisional, coord_outside_skip=True,
                      pv_ref_gap=p.group_flow_pv_ref_gap, pv_ref_cov=p.group_flow_pv_ref_cov,
                      provisional_to=dict(p.group_flow_provisional_to),
                      provisional_skip=frozenset(p.group_flow_provisional_skip),
                      lift_shape_ref=p._rt_lift_shape_ref(),
                      top1_cov=p.group_flow_top1_cov)


def _solver_3b_kw(p, ctx, page: int) -> dict:
    """`FlowConfig` 的 3b 只看图解法三项：读到的结论、开着的解法名、计数表（本页 3b 有 flow_solver 才开计数）。"""
    got = _solver_3b_map(ctx, page, p)
    if not got:
        return {}
    return {"solver_3b": got, "solver_3b_on": frozenset(p.group_flow_solver_from_3b), "solver_3b_tally": {"3b": 0, "local": 0}}


def _flow_config(p, ctx=None, page: int = 0, gate=None):
    """字组统一流程的 `FlowConfig`（`_group_flow_pass` 与 4d `group_decision` 共用；CV4 P3c 2026-11-28 从 `_group_flow_pass` 原样抽出，不改取值）。"""
    from ..groups.flow import FlowConfig
    from ..groups.freq import load as _load_freq, load_vols as _load_vols
    return FlowConfig(groups=tuple(p.group_flow), delta=p.group_flow_delta, min_cov=p.group_flow_min_cov,
                     top1_cov=p.group_flow_top1_cov, freq_major=p.group_flow_freq_major,
                     freq_vols=_load_vols(p.group_flow_freq) if p.group_flow_freq else {},
                     freq_min_vols=p.group_flow_freq_min_vols,
                     freq_table=_load_freq(p.group_flow_freq) if p.group_flow_freq else {},
                     l2_tables=dict(p.group_flow_tables), l2_models=dict(p.group_flow_models), l2_drift=p.group_flow_l2_drift, joint=True,
                     tolerate_extra={g: str(v) for g, v in p.group_flow_tolerate_extra.items()},
                     lift_shape_ref=p._rt_lift_shape_ref(),
                     near_p_min={g: ({c: float(x) for c, x in v.items()} if isinstance(v, dict) else float(v)) for g, v in p.group_flow_near_p.items()},
                     near_p=_near_p_map(p, ctx, page),
                     **_solver_3b_kw(p, ctx, page),
                     ref_free_groups=frozenset(p.group_flow_ref_free),
                     dissent_keep_form=True, same_writing_keep=frozenset(p.group_flow_same_writing_keep), review_fix_agree=frozenset(p.group_flow_review_fix_agree),
                     dissent_keep=frozenset(p.group_flow_dissent_keep), dissent_margin=p.group_flow_dissent_margin, dissent_l1=frozenset(p.group_flow_dissent_l1), ctx_agree=frozenset(p.group_flow_ctx_agree),
                     review_img_need=frozenset(p.group_flow_review_img_need), review_img_channels=tuple(p.group_flow_review_img_channels), review_img_abstain=p.group_flow_review_img_abstain,
                     ref_pair=frozenset(p.group_flow_ref_pair), ref_pair_margin=p.group_flow_ref_pair_margin, ref_pair_coord=p.group_flow_ref_pair_coord, pair_same_skip=p.group_flow_pair_same_skip,
                     lift_ref_veto=frozenset(p.group_flow_lift_ref_veto),
                     abstain_ref_ok=p._rt_abstain_ref_ok(),
                     shape_ref_ok=p._rt_shape_ref_ok(),
                     l3_online=_l3_online(p), l3_model=p.group_flow_llm_model, l3_effort=p.group_flow_llm_effort,
                     l3_skip_half=p.group_flow_llm_skip_half, ruling_first=frozenset(p.group_flow_ruling_first), l3_panel=tuple(p.group_flow_llm_panel), l3_panel_groups=tuple(p.group_flow_llm_panel_groups),
                     ctx_release_gate=getattr(p, "ctx_release_gate", True), ctx_carve=_rg_carve(p), ctx_diff_hold=getattr(p, "ref_diff_blind_hold", True), ctx_ref_tier=getattr(p, "ref_quality_tier", "very_high"),
                     vis_model=(p.group_flow_llm_model if p.group_flow_vis and p.group_flow_llm_model else None),
                     vis_cache=_vis_cache(),
                     vis3_agree=p.group_flow_vis3_agree, vis3_support=p.group_flow_vis3_agree_support, vis3_conf=p.group_flow_vis3_agree_conf,
                     lift_ref_guard=True, provisional=p.group_flow_provisional,
                     coord_outside_skip=True,
                     provisional_to=dict(p.group_flow_provisional_to),
                     provisional_skip=frozenset(p.group_flow_provisional_skip),
                     pv_ref_gap=p.group_flow_pv_ref_gap, pv_ref_cov=p.group_flow_pv_ref_cov,
                     # 文意 L2 表的键按码位归一再比：邻格放行字／整理本字只差书级码位时不算上下文变了
                     canon=(ctx.book.canonical_char if (ctx is not None and ctx.book.codepoints) else None),
                     skip_solvers=(gate.skip_solvers() if gate is not None else {}))


def _group_flow_pass(p, out: list, amap: dict, mmap: dict, ctx=None, page: int = 0,
                     patch_missing: dict | None = None, gate=None) -> int:
    """字组统一流程（`SeedAdmitParams.group_flow`）：见 `groups/flow.py`。→ 放行数净增（补放减降级）。"""
    from ..groups.context import WIDTH
    from ..groups.flow import group_flow_pass
    from ..groups.registry import FLOW_GROUPS as GROUPS
    from ..utils.jiazhu_order import sort_by_reading
    # 读序展平，剔除排除名单格（与建 L2 表的 `research/m7/ctx/l2_make_book.py` 同一取法，表键才对得上）
    seq = [r for c in sort_cols(out) for r in sort_by_reading(c.chars)
           if not (r.doubts and "excluded" in r.doubts)]
    # 2026-10-31（A24 查 ctx_l2 没挂上）：本进程记一次文意各层的挂载情况（L2 小头、L3 在线、密钥有无），
    # 日志里一眼看得出 L2 小头／L3 在线有没有进来
    if not _FLOW_MOUNT_LOGGED:
        _FLOW_MOUNT_LOGGED.append(True)
        import os
        _log.warning("文意挂载：L2 小头 %s；L3 在线 %s；GUJI_ANTHROPIC_API_KEY %s", sorted(p.group_flow_models) or "无",
                     sorted(_l3_online(p)) or "无", "已设" if os.environ.get("GUJI_ANTHROPIC_API_KEY") else "未设")
    cfg = _flow_config(p, ctx, page, gate)

    def blocked(r) -> bool:
        m = mmap.get(r.id)
        guard = getattr(m, "guard", None)
        # 形近护栏（匹配器 `never_match`／`conflict`、疑问 `near_form`）说的正是「几个字形近、字形定不了」——
        # 落在字组里的格本来就该归字组判，不当硬护栏（补放时 `flow.entry` 仍要求紧咬的候选都在组里）。
        if guard in _GROUP_FLOW_OWN_GUARDS:
            guard = None
        ds = [d for d in (r.doubts or []) if isinstance(d, str) and d not in _GROUP_FLOW_OWN_DOUBTS]
        # 异体形近规则先于印章：遮挡不当硬护栏（放行后核对见下）；写法待定（Z06）交给组的刻形解法定形，定不了仍留 form_open
        ds = [d for d in ds if d not in ("occluded", "form_open")]
        # 字卡页点过的种子：字组是「字对不对」的遍，不碰（CV0 2026-12-24，同 `_pinned_char`）
        return r.provenance == "seed" or _hard_blocked(ds, guard) or any(d in _GROUP_FLOW_HARD for d in ds)

    def cands_of(cid: str):
        m = mmap.get(cid)
        return list(m.candidates or []) if m is not None else []
    patch_fn = None
    if any(GROUPS[g].flow.needs_patch for g in p.group_flow):
        slots = {r.id: (c.col, r.slot, r.sub) for c in out for r in c.chars or []}
        recs = {r.id: r for c in out for r in c.chars or []}
        miss = patch_missing if patch_missing is not None else {}

        def patch_fn(cid: str):
            col, slot, sub = slots[cid]
            try:
                return _C._page_patch(ctx, page, col, slot, sub)
            except PatchUnavailable:
                if p.patch_missing != "skip":
                    raise
                miss.setdefault(cid, []).append("group_flow")
                recs[cid].evidence = {**(recs[cid].evidence or {}), "patch_missing": list(miss[cid])}
                return None
    canon = ctx.book.canonical_char if ctx is not None else (lambda c: c)
    # 遮挡格先留底：字组流程放行的字不等于默认字（整理本字）时退回（印章底下字形类解法不可靠）
    occ_snap = ({r.id: (r, r.admit, r.channel, r.provenance, r.char, list(r.doubts or []), dict(r.evidence or {}))
                 for r in seq if (r.evidence or {}).get("occluded") and not r.admit})
    # 4d（2026-11-28 起缺省开、必需上游）：待审口径格的入口归属读 `group_decision` 产物；已放行格的 review entry 仍在 group_flow_pass 里现算（它读放行状态）。
    _gd = ctx.product("group_decision", page) if ctx is not None else None
    pre_entry = {c.id: c.lift for c in _gd.cells} if (_gd is not None and "entry" in _gd.ran) else None
    if pre_entry and p.gd_alt_ids_guard and hasattr(ctx, "alt_cols"):
        # 4d 产物只按主切法出、没有备选版：备选列的格号与主切法同号却可能不是同一格（备选格网剔了列头空白格等），
        # 读主切法的入口归属会把别的格的字组套到这格上（脉经 2:35:5 候→絶）。备选列的格不读，退回现算。
        _altc = set(ctx.alt_cols(page) or ())
        if _altc and not getattr(_gd, "alt_columns", None):
            pre_entry = {k: v for k, v in pre_entry.items() if not _is_alt_col_id(k, _altc)} or None
    vis3_fn = None
    if p.group_flow_vis3_agree:
        _fin = _opt(ctx, "glyph_analyzer", page) if ctx is not None else None
        _fb = _fin.by_id() if _fin is not None else {}

        def vis3_fn(cid: str):
            fr = _fb.get(cid)
            return (getattr(fr, "vis", None) or None) if fr is not None else None
    res = group_flow_pass(seq, amap, cands_of, blocked, cfg,
                          ctx_fn=lambda s, i, step: _clf_ctx(s, amap, i, step, WIDTH),
                          patch_fn=patch_fn, canon=canon,
                          veto_refs=coord_refs(_opt(ctx, "align_ref", page)) if ctx is not None else None,
                          pre_entry=pre_entry, vis3_fn=vis3_fn)
    if cfg.solver_3b_tally and hasattr(ctx, "log"):
        t = cfg.solver_3b_tally
        ctx.log(f"seed_admit p{page}: 字组只看图解法 读 3b {t['3b']}｜本地现算（3b 没触发、备选切法列、指纹不符）{t['local']}")
    net = res.lifted - res.demoted
    for rid, (r, admit0, ch0, pv0, char0, doubts0, ev0) in occ_snap.items():
        if not r.admit:                       # 没放成：原样退回，免得字组的复核疑问（`_LANE_HARD`）拦掉后面的 R5
            r.doubts, r.evidence = doubts0, ev0
            continue
        if r.char == char0:
            r.evidence = {**(r.evidence or {}), "occluded_variant_first": "group_flow"}
            continue
        r.admit, r.channel, r.provenance, r.char, r.doubts, r.evidence = admit0, ch0, pv0, char0, doubts0, ev0
        net -= 1
    return net


@lru_cache(maxsize=4)
def _human_relabeled_at(db_path: str) -> dict[str, str]:
    """库内审阅改标（`glyph_audit relabel`）重进的人裁刻例 → 入库时刻。`{裸 id: admitted_at}`。

    给 `bindings.rebind_library_shapes` 判「作废之后又改标重进」用：只认 `evidence.via == "glyph_audit"`，
    旧 confirm 事件重放进库的不算（那是被作废的旧裁决）。"""
    import json
    import sqlite3
    from pathlib import Path
    if not Path(db_path).exists():
        return {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        rows = conn.execute("SELECT instance_id, evidence, admitted_at FROM admissions "
                            "WHERE provenance='human' AND instance_id LIKE 'v2:%' "
                            "AND evidence LIKE '%glyph_audit%'").fetchall()
        conn.close()
    except sqlite3.Error:
        return {}
    out: dict[str, str] = {}
    for iid, ev, at in rows:
        try:
            via = (json.loads(ev) or {}).get("via") if ev else None
        except (TypeError, ValueError):
            via = None
        if via == "glyph_audit" and at:
            out[iid[3:]] = str(at)
    return out


def _lib_key_parts(key: str):
    """`册:页:列:格[子列]` → (册, 页, 列, 格, 子列)；认不出 None（子列口径走 utils.cellkey）。"""
    head, _, tail = key.rpartition(":")
    parts = head.split(":")
    sp = _cellkey.split_slot(tail)
    if sp is None or len(parts) < 3 or not (parts[-1].lstrip("-").isdigit() and parts[-2].isdigit()):
        return None
    return ":".join(parts[:-2]), int(parts[-2]), int(parts[-1]), sp[0], sp[1]


def _lib_cell_sims(ctx, page: int, db_path: str, shapes: dict, origin: dict) -> dict[str, float]:
    """字形库人裁刻例 vs 现格：本页每个库人裁位，库里存的那张图 与 现格字块 的 elastic 相似度。`{现格号: sim}`。

    （CV4 2026-12-22，殿本01:87:5:2 閶／八、史記03 164/39/94 页 9 格）库里按「格号」存的人裁刻例，重切后格号可能指到别的字——
    库里还是旧图旧标，却被当成这一格的人裁一票定案。判「是不是同一格」要拿图比：库里那张图（instances.patch_png）
    对现格字块（char_patch）。任一侧读不到图（缺字块、库里没图、格号不合形）就不报，调用方当「查不了、照旧」。
    相似度口径同 `feedback.bindings._similar`（normalize_patch ＋ verify_pair_elastic.f1）。"""
    import sqlite3

    import cv2
    import numpy as np

    from ..clustering.normalize import normalize_patch
    from ..clustering.verify import verify_pair_elastic
    _SC = _C

    todo: list[tuple[str, str, int, str, str]] = []
    for nk in shapes:
        kp = _lib_key_parts(nk)
        if kp is None or kp[1] != page or kp[0] != str(ctx.book.id):
            continue                         # 别册的刻例（借库、同工作区别的册）本册不用，不核
        todo.append((nk, origin.get(nk, nk), kp[2], kp[3], kp[4]))
    if not todo:
        return {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return {}
    out: dict[str, float] = {}
    try:
        for nk, ok_, col, slot, sub in todo:
            try:
                row = conn.execute("SELECT patch_png FROM instances WHERE instance_id IN (?, ?)", (f"v2:{ok_}", ok_)).fetchone()
            except sqlite3.Error:
                return out
            if not row or not row[0]:
                continue
            try:
                cur = _SC._page_patch(ctx, page, col, slot, sub)
            except Exception:                        # noqa: BLE001 —— 缺字块／读不出：查不了
                continue
            old = cv2.imdecode(np.frombuffer(row[0], np.uint8), cv2.IMREAD_GRAYSCALE)
            if old is None or cur is None:
                continue
            if cur.ndim == 3:
                cur = cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY)
            try:
                out[nk] = float(verify_pair_elastic(normalize_patch(cur), normalize_patch(old)).f1)
            except Exception:                        # noqa: BLE001
                continue
    finally:
        conn.close()
    return out


#: 库人裁刻例的来路批次名前缀：机器规则改标（`selfcheck-1128:auto_rule` 等）事后被回填成 level=human，并不是人逐条点的；不算「同格再裁一次」
_MACHINE_LIB_BATCHES = ("selfcheck-", "H-auto-")


@lru_cache(maxsize=4)
def _human_machine_rule_ids(db_path: str) -> frozenset[str]:
    """字形库 provenance=human 的刻例里，来路是机器规则改标（admissions.evidence.batch 以 `selfcheck-`／`H-auto-` 开头）的 → {裸 id}（去 v2:）。
    （CV4 2026-12-22，全唐文104:50:1:21：用户 11-17 看图改标 訏→訝 是真人裁；`selfcheck-1128:auto_rule` 那批是机器规则、只是回填成 human。）"""
    import json
    import sqlite3
    from pathlib import Path
    if not Path(db_path).exists():
        return frozenset()
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return frozenset()
    out: set[str] = set()
    try:
        for iid, ev in conn.execute("SELECT instance_id, evidence FROM admissions WHERE provenance='human' AND evidence LIKE '%batch%'"):
            try:
                b = str((json.loads(ev) or {}).get("batch") or "")
            except (ValueError, TypeError):
                continue
            if b.startswith(_MACHINE_LIB_BATCHES):
                out.add(iid[3:] if iid.startswith("v2:") else iid)
    except sqlite3.Error:
        return frozenset()
    finally:
        conn.close()
    return frozenset(out)


@lru_cache(maxsize=4)
def _human_lib_events(db_path: str) -> dict[str, str]:
    """字形库 provenance=human 刻例是哪条事件写进来的：`{裸 id: 事件 id}`（admissions.evidence.event；没记的不出现）。
    给「事件已作废／钉已删，库里的 human 刻例却还在」那一类用（CV0 12-22，康熙 03：KX 撤了 12-10 的 AI 确认，u_void 写了，
    库刻例没撤，`_human_shapes` 照旧当人裁，56 格 provenance 仍是 human）。"""
    import json
    import sqlite3
    from pathlib import Path
    if not Path(db_path).exists():
        return {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return {}
    out: dict[str, str] = {}
    try:
        for iid, ev in conn.execute("SELECT instance_id, evidence FROM admissions WHERE provenance='human' AND evidence LIKE '%event%'"):
            try:
                eid = str((json.loads(ev) or {}).get("event") or "")
            except (ValueError, TypeError, AttributeError):
                continue
            if eid:
                out[iid[3:] if iid.startswith("v2:") else iid] = eid
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    return out


def drop_revoked_library(human_shapes: dict, lib_events: dict, revoked) -> tuple[dict, list[str]]:
    """库人裁刻例里，写它的事件已作废（u_void）或钉已删（pins removed）的去掉：`(留下的, 去掉的裸 id)`。
    撤销只记了事件、没撤库刻例时，库这一路不能再当人裁一票定案；同格之后另有人裁的，由事件那一路（`human_chars`）照常采信。"""
    if not revoked or not lib_events:
        return human_shapes, []
    gone = [k for k in human_shapes if lib_events.get(k) in revoked]
    if not gone:
        return human_shapes, []
    g = set(gone)
    return {k: v for k, v in human_shapes.items() if k not in g}, gone


@lru_cache(maxsize=4)
def revoked_lib_cells(db_path: str, revoked: frozenset) -> dict[str, dict]:
    """来源事件已作废／钉已删的库刻例格 → `{裸 id: {"char", "event", "revoked": True}}`（CV0 12-22）。
    认 `provenance` 为 human 或 human_*（撤库只改来路、行留着的，如 human_revoked_<日期>），按 admissions.evidence.event ∈ `revoked` 认，
    不看来路是否仍是 human——撤库后这道「来源被撤→待审」闸照样认得出。行整条删掉的由 `revoked_event_cells` 按事件兜底。"""
    import json
    import sqlite3
    from pathlib import Path
    if not revoked or not Path(db_path).exists():
        return {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return {}
    out: dict[str, dict] = {}
    try:
        for iid, ch, ev in conn.execute("SELECT instance_id, char, evidence FROM admissions "
                                        "WHERE provenance LIKE 'human%' AND evidence LIKE '%event%'"):
            try:
                eid = str((json.loads(ev) or {}).get("event") or "")
            except (ValueError, TypeError, AttributeError):
                continue
            if eid and eid in revoked:
                out[iid[3:] if iid.startswith("v2:") else iid] = {"char": ch, "event": eid, "revoked": True}
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    return out


_REV_EV_MEMO: dict = {}


def revoked_event_cells(book: str, revoked, log=None) -> dict[str, dict]:
    """已作废／钉已删的 **AI 级**定字事件（event_level=ai）所指的格 → `{格号: {"char", "event", "revoked": True}}`（CV0 12-22）。
    库刻例被整行撤掉后，靠这张表仍认得出「这格来源被撤过」。只收 AI 级：页表 rev 不符等作废的人裁另有补锚，不在这里退审。"""
    if not revoked:
        return {}
    mk = (book, frozenset(revoked)) if log is None else None
    if mk is not None and mk in _REV_EV_MEMO:
        return _REV_EV_MEMO[mk]
    from ..feedback.events import EventLog, event_level, iter_events_readonly
    try:
        evs = iter_events_readonly(log or EventLog())
    except FileNotFoundError:
        return {}
    pre = f"{book}:"
    out: dict[str, dict] = {}
    for e in evs:
        if e.id not in revoked or event_level(e) != "ai":
            continue
        key = str(getattr(e.target, "key", "") or "")
        ch = (e.payload or {}).get("char")
        if key.startswith(pre) and ch:
            out[key] = {"char": ch, "event": e.id, "revoked": True}
    if mk is not None:
        _REV_EV_MEMO.clear()
        _REV_EV_MEMO[mk] = out
    return out


@lru_cache(maxsize=4)
def _human_lib_ts(db_path: str) -> dict[str, str]:
    """字形库 provenance=human 刻例的「人裁时刻」：`{裸 id: 'YYYY-MM-DDTHH:MM:SS'}`。取 admissions.evidence.ts（点选／事件时刻），没有就取 admitted_at（入库时刻；批量回库时只是回库时刻，
    调用方只在「真人批次」上用它定先后）。"""
    import json
    import sqlite3
    from pathlib import Path
    if not Path(db_path).exists():
        return {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return {}
    out: dict[str, str] = {}
    try:
        for iid, ev, at in conn.execute("SELECT instance_id, evidence, admitted_at FROM admissions WHERE provenance='human'"):
            ts = ""
            try:
                ts = str((json.loads(ev) or {}).get("ts") or "") if ev else ""
            except (ValueError, TypeError):
                ts = ""
            ts = (ts or str(at or ""))[:19]
            if ts:
                out[iid[3:] if iid.startswith("v2:") else iid] = ts
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    return out


@lru_cache(maxsize=4)
def _human_shapes(db_path: str) -> dict[str, str]:
    """字形库里人裁过的位 → 人裁的**字形**。`{裸 id: shape}`（去掉 v2: 前缀）。

    取 `provenance='human'` 的 admissions，字形从 glyphs 经 exemplars 取——
    `admissions.char` 存的是**释读**，己/已/巳 那三个字它与字形会分岔，
    拿它当字形会把「刻 巳 读 已」写成「刻 已」（09-06 那批 62 条脏数据就是这么来的）。

    ## ⚠️ 人裁会**过期**：切分改了，这一格就不是当初看的那一格

    「人裁一票定案」的前提是那一格没变。2026-09-08~11 那几批裁完之后 Step2/Step3 改过多轮
    （去框、候选池、U-Net 裁判），格重新分了、slot 号整体偏移，旧裁决就钉在了错误的格上：
    p75 列1 实测人裁 slot4=用 / 9=自 / 12=已，而重切后这三格的图是 互 / 左 / 言（逐格看图核对过，
    与整理本一致）。一旦钉住，`human` 压过库匹配与上下文，**整段跟着错**，且没有任何报错。

    vol02 全书查出 61 条这种「与列内上一位重字」的人裁位，撤掉其中与整理本不一致的 56 条后，
    全书一致率 97.43% → 97.61%、`sub.other` 335 → 288。撤法是把 `provenance` 改成
    `human_stale_<日期>`（不删账，本函数只认 `'human'`）。

    **这是个反复会犯的坑**：只要切分再改一次，现有人裁就可能再过期一批。检测签名见
    `scripts/check_stale_human.py`（人裁位与上一位重字 → 疑似错位），跑批后应该定期跑一次。

    ## ⚠️ 只认 `v2:` 前缀，v1 的记录一条都不能要

    库里 1,925 条人裁有 **1,021 条是 v1 的 id**（`book:page:col:idx`，idx 从 0、含
    margin 格），与 v2 的 `book:page:col:slot`（slot 从 1）**长得一模一样但指的不是
    同一格**——这正是 `glyphdb_admit` 当初给 v2 加前缀要隔离的东西
    （见该消费者 docstring「v2 的 id 必须加前缀，否则会污染 15332 条已有记录」）。
    第一版这里去掉前缀后不加区分地收，vol01 判据 A 当场从 100% 掉到 94.70%：
    `vol01:4:1:10` 判「編」而金标「三」，整列错开。
    """
    import sqlite3
    from pathlib import Path

    from ..feedback.mojibake import is_legal_shape
    if not Path(db_path).exists():
        return {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return {}
    try:
        from ..clustering.glyph_fp import HUMAN_SQL      # 与 human_fingerprint 同一条查询
        rows = conn.execute(HUMAN_SQL).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    # 字形字段合法性校验（2026-09-27，H 道乱码普查）：`glyphdb_admit` 写入口自
    # `b162e64` 起已经挡乱码（单字校验），但这道闸是那次改动之后才加的——库里
    # 可能留着更早年代写进去的坏数据（这里同样只挡、不吞：跳过并记 warning，
    # 不让老坏数据悄悄消失）。见 `feedback/mojibake.py`。
    out: dict[str, str] = {}
    for iid, ch in rows:
        if not ch:
            continue
        if not is_legal_shape(ch):
            _log.warning("_human_shapes: %s 字形字段不合法，跳过：%r", iid, ch)
            continue
        out[iid[3:]] = ch
    return out
