"""benchmark 统一接口（CV0 2026-11-28，用户定「每个 benchmark 统一接口、命令接进 guji-manager」）。

设计：Claude Doc《benchmark 统一接口设计》；分派单 ai-team `domain/CV/规范/bench统一接口-2026-11-28.md`。

分工：
- **本模块（cv）**：登记表 `BenchSpec`、交给 bench 的上下文 `BenchCtx`、统一结果 `BenchResult`、护栏判定、
  翻转清单、结果落盘。各 bench 的跑法与打分放 `eval/benches/<名>.py`，跟算法一起发版。
- **guji-manager**：命令 `guji bench list|fetch|run|ab|guard|show`，按书备齐资源（金标、册配置、原图、产物包、
  字形库、模型、语料）填进 `BenchCtx.res`，再调本模块。bench 自己不找路径、不读环境变量。

约束：按书（没有金标报 `no_gold`，`nogold=True` 的只跑体检）；可复现（不在线问大模型、不带人裁）；
不写任何正式数据（金标、中心库、产物都不动）。结果格式 `schema: 1` 见 `BenchResult.to_json`。
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

SCHEMA = 1
STATUSES = ("ok", "regressed", "skipped", "no_gold", "failed")   # failed：跑崩了（不是结论，护栏按不过算）
#: 资源种类（manager 按这些取，填进 ctx.res 的同名键）
#: bench5b：5b 评测集 cache/glyph_bench、oov_bench（不进数据集仓，manager 按钉死 sha 从冻结包 train_bundle.zip 解；GM2 11-28）
NEEDS = ("gold", "config", "code", "raw", "products", "glyph_lib", "models", "corpus", "bench5b", "torch", "gpu", "ocr")


@dataclass(frozen=True)
class Guard:
    metric: str
    dir: str            # max：不许超过 limit；min：不许低于 limit
    limit: float

    def check(self, value) -> str:
        if value is None:
            return "unverified"
        bad = value > self.limit if self.dir == "max" else value < self.limit
        return "regressed" if bad else "ok"


#: `BenchSpec.params` 常用的步骤组（`--from cut --to cut`／`--from layout --to layout`／定字那一段）
CUT_STEPS = ('column_warp', 'column_band', 'column_end', 'column_geometry', 'column_gate', 'column_crop', 'column_trace', 'line_ocr', 'row_segment', 'row_segment_gate', 'row_segment_runs', 'cell_shrink', 'cell_cut', 'free_to_cells', 'table_pre', 'cut_gate')
LAYOUT_STEPS = ('page_survey', 'invert_detect', 'border_detect', 'border_detect_gate', 'seal_detect', 'line_detect', 'line_detect_gate', 'block_detect', 'gap_detect', 'gap_detect_gate')
DECIDE_STEPS = ('align_ref', 'context_decide', 'context_layered', 'context_rank', 'cell_state', 'group_decision', 'char_decide', 'glyph_match', 'glyph_ocr', 'glyph_near', 'glyph_candidate', 'glyph_candidate_late', 'glyph_vis', 'glyph_final', 'glyph_analyzer', 'cell_traits') + CUT_STEPS


@dataclass(frozen=True)
class BenchSpec:
    id: str
    title: str
    steps: tuple[str, ...]
    owner: str
    #: 金标：dataset 里的分片。字符串＝按约定 `<分片>/<书id>/`；字典＝显式表
    #: `{书id: 路径}` 或册一级 `{书id: {册: 路径}}`（路径相对 dataset 根）。
    gold: str | dict
    needs: tuple[str, ...]
    primary: str
    run: Callable[["BenchCtx"], Path]
    score: Callable[["BenchCtx", Path], "BenchResult"]
    mode: str = "run"                       # read：只读现成产物；run：从冻结输入跑
    guards: tuple[Guard, ...] = ()
    #: 按书改护栏阈值：`{书id: {指标: limit}}`，只覆盖 `guards` 里同名指标的 limit（方向不变）。
    #: 用于该书有已知、已登记的基线（如殿本 page-type 裸分类器 lost_pages=2，管线出口闸已救回）。
    guard_overrides: dict = field(default_factory=dict)
    #: light：一本书 10 分钟内；heavy：要 GPU、大库或更久。可按书写 `{书id: "heavy", "default": "light"}`
    #: （CV3 11-28：全唐文跑 CNN 20 分钟、殿本 30 秒）；取用一律走 `cost_of(书)`
    cost: str | dict = "light"
    nogold: bool = False                    # 没金标的书能不能只跑体检
    #: 结果里逐样本的键与「对不对」字段（翻转清单用）
    item_key: str = "id"
    item_ok: str = "ok"
    #: bench 自己的参数（`guji bench run … --arg k=v`），值是说明
    args: dict = field(default_factory=dict)
    suites: tuple[str, ...] = ()
    deprecated: str = ""
    #: 金标涉及哪些册、哪些页：`plan(金标目录, 书, 点名的册) -> {册: [页…] 或 None（整册）}`。
    #: manager 按它取原图（只取这些页）和产物包（按册）；不给＝不知道，原图、产物按 `--vol` 取整册。
    plan: Callable[[Path, str, list], dict] | None = None
    #: 除 `gold` 外还要从测试集仓取的目录（相对 dataset 根），如切字小步的兄弟分片 `char-segmentation/band-ink`。
    #: manager 在干净会话里稀疏克隆测试集仓时一并检出；bench 从 `ctx.res["dataset"]` 下读。
    gold_extra: tuple[str, ...] = ()
    #: 可信门（CV0 2026-11-30，见 `trust_check`）：缺样本率上限，超了判 failed（缺页、缺产物不许当通过）。
    #: 缺样本率取 `metrics["missing_rate"]`，没有就按 `metrics["missing"] / n` 算。None＝不查。
    max_missing: float | None = 0.05
    #: 主指标可以合法地没数时写理由（如检出率在金标里没有坏样本时无定义）；空＝主指标没出数判 failed。
    primary_none_ok: str = ""
    #: 计分口径版本（GM2 12-01，发版护栏自动升基线用）：改了计分口径（主分算法、样本范围、指标定义，如 #2449
    #: decide 主分只算未覆盖格）就 +1。写进结果 env.score_rev；manager 见与基线不同就不自动升基线、发卡给用户。
    #: 只改实现、分数逐位不变的不用加。
    score_rev: int = 1
    #: 主指标的好方向（CV2 2026-12-20，SCADA 复盘第 4 项：脉經 layout line_ok_rate 0.859→0.7821 被判 ok）：
    #: min＝越大越好，max＝越小越好，空＝不设（旧行为）。设了且带 `--against`（对照上一版结果的 result.json）时，
    #: 主指标比上版退步超过容忍度 → 追加护栏 `primary_drop`（退步量，max 容忍度）→ regressed。
    #: 容忍度＝`max(primary_tol, 1/n)`（比例类绝对值，且至少容一个样本的抖动）；按书可在 `guard_overrides` 写 `primary_tol`。
    #: 绝对下限不在这里写：进 dataset `guards/*.yaml`（metric＝主指标、dir、limit 或 baseline＋margin）。
    primary_dir: str = ""
    primary_tol: float = 0.02
    #: 这个 bench 真的会用到的 `--params` 键（CV0 2026-12-23）。缺省空＝不收任何参数。写法：
    #: `"<步骤 id>"`＝`{步骤: {字段}}`，字段须在该步 Params 里；`"<步骤 id>.<字段>"`＝只认这一个；
    #: `"flat:<步骤 id>"`＝平铺写该步字段；其余＝平铺旋钮名。不在表里的键直接 failed，不许静默忽略。
    params: tuple[str, ...] = ()

    def __post_init__(self):
        bad = set(self.needs) - set(NEEDS)
        if bad:
            raise ValueError(f"bench {self.id}：未知资源 {sorted(bad)}，只认 {NEEDS}")
        costs = set(self.cost.values()) if isinstance(self.cost, dict) else {self.cost}
        if self.mode not in ("run", "read") or not costs or not costs <= {"light", "heavy"}:
            raise ValueError(f"bench {self.id}：mode／cost 写错")

    def cost_of(self, book: str | None = None) -> str:
        """这本书跑一次算 light 还是 heavy；`cost` 按书写时没列的书取 `default`（缺省 light）。"""
        if isinstance(self.cost, dict):
            return self.cost.get(book, self.cost.get("default", "light")) if book else (
                "heavy" if "heavy" in self.cost.values() else "light")
        return self.cost

    def gold_rel(self, book: str, vol: str | None = None) -> str | None:
        """这本书（或这册）的金标相对路径；没有返回 None。"""
        g = self.gold
        if isinstance(g, str):
            return f"{g.rstrip('/')}/{book}"
        v = g.get(book)
        if isinstance(v, dict):
            return v.get(vol) if vol is not None else next(iter(v.values()), None)
        return v

    def gold_books(self) -> list[str] | None:
        """有金标的书；约定式分片要看 dataset 目录才知道，返回 None。"""
        return None if isinstance(self.gold, str) else sorted(self.gold)


@dataclass
class BenchCtx:
    book: str                               # 书 id（工作区 id）
    vols: list[str]
    work: Path                              # 这次的工作目录（bench 随便写）
    res: dict[str, Any]                     # 资源本地路径：gold、data、ws、products、glyph_lib…
    pages: dict[str, list[int]] | None = None
    params: dict | None = None              # 运行覆盖（只给 run 模式）
    args: dict[str, str] = field(default_factory=dict)
    env: dict[str, Any] = field(default_factory=dict)   # 资源版本、cv／manager 版本，原样进结果

    def real_kv(self, step: str, vol: str | None = None) -> dict:
        """这册书在生产里这个 Step **显式写出来的参数**（可序列化、去掉字形库路径等资源键）：传给子进程脚本用，
        脚本里 `Params(**kv, 资源…)`。合并同 `real_params`（实现 `eval/book_cfg.py`）。没有册配置时只剩本次 `--params` 那一层。"""
        from .book_cfg import ctx_kv
        return ctx_kv(self, step, vol=vol)[0]

    def config_src(self, vol: str | None = None) -> str:
        """`real_kv`／`real_params` 读的是哪儿：`book:<书>/<册>`，没有册配置是 `step-default`。bench 把它记进结果。"""
        from .book_cfg import ctx_kv
        return ctx_kv(self, "page_survey", vol=vol)[1]

    def real_params(self, step: str, vol: str | None = None):
        """这册书在生产里这个 Step 实际用的参数对象（CV0 2026-11-30 原则「bench 一律按书的真实配置跑，不写死」）。

        层同生产 `core.pipeline.resolve_params`：Step 默认 < 管线 yaml < 套书缺省 < 册配置（含基础配置、运行覆盖）
        < 本次 `--params`。册配置从 `res["data"]`／`res["ws"]` 的 `books/` 读；`vol` 缺省取 `--arg cfg_vol`、这次跑的第一册、
        再不行取 `books/` 里排第一的册。直接调内部函数（不经 `guji-cv pipeline`）的 bench 必须从这里（或 `real_kv`）取参数，
        不许自己写死缺省值（v0.10.9 护栏 read-3a-e2e 写死 knn_k=10、per_char=0，生产是 15／3，殿本 novel 误放误报变坏）。
        配置里点名的模型文件不在本机时抛带模型名的错（先 `guji model fetch`，或用 `real_kv` 读出名字再取）。"""
        from ..core.step import STEPS
        from .book_cfg import ctx_kv
        kv, src = ctx_kv(self, step, vol=vol)
        if src == "step-default" and not _books_dir(self.res):
            raise ValueError("real_params 要册配置（res 里 data／ws 下没有 books/）；散跑想按 Step 默认用 real_kv")
        cls = STEPS[step].spec.params
        try:
            return cls(**kv)
        except FileNotFoundError as e:
            names = [str(v.get("path") if isinstance(v, dict) else v) for k, v in kv.items()
                     if "model" in k and v and not isinstance(v, (bool, int, float))]
            raise FileNotFoundError(f"{step} 的书配置（{src}）点名的模型不在本机：{names or kv}（{e}）；"
                                    "先 guji model fetch，或用 ctx.real_kv 读出模型名再取") from e

    def vol_of_gold(self, name) -> str | None:
        """金标里的册名 → `self.vols` 里同一册的写法；不是点名的册返回 None。

        册改过名（11-27 册号位数统一：殿本 `vol01`→`01`、脉经 `01`→`1`）后金标不改写，manager 按中心库册名给 `vols`，
        bench 读金标时一律经这里归一（#18723：殿本 bottom-border 金标写 vol02、vols 是 02，精确比 0 行）。
        `vols` 为空时返回中心库新名（册 yaml `aliases`），没有别名原样。"""
        f = getattr(self, "_vol_fn", None)
        if f is None:
            f = vol_mapper(self.vols, _books_dir(self.res))
            object.__setattr__(self, "_vol_fn", f)
        return f(name)

    def gold_rows(self, rows, key: str = "vol") -> list[dict]:
        """按 `vol_of_gold` 过滤金标行，并把 `key` 换成 `vols` 的写法（返回副本，金标不动）。"""
        return gold_rows(self, rows, key)


def vol_fn(ctx) -> Callable[[Any], str | None]:
    """`ctx.vol_of_gold`；ctx 不是 BenchCtx（单测里的 SimpleNamespace）时按它的 vols／res 现造一个。"""
    f = getattr(ctx, "vol_of_gold", None)
    return f if f is not None else vol_mapper(getattr(ctx, "vols", None), _books_dir(getattr(ctx, "res", None) or {}))


def gold_rows(ctx, rows, key: str = "vol") -> list[dict]:
    """同 `BenchCtx.gold_rows`，ctx 可以是任意带 vols／res 的对象。"""
    f = vol_fn(ctx)
    out = []
    for r in rows:
        v = f(r.get(key))
        if v is not None:
            out.append(r if str(r.get(key)) == v else {**r, key: v})
    return out


_VOL_NUM = re.compile(r"(?:vol)?0*(\d+)")


def _vol_num(s) -> int | None:
    m = _VOL_NUM.fullmatch(str(s))
    return int(m.group(1)) if m else None


def _books_dir(res: dict) -> Path | None:
    for k in ("data", "ws"):
        if res.get(k) and (Path(res[k]) / "books").is_dir():
            return Path(res[k]) / "books"
    return None


def vol_mapper(vols, books_dir: Path | None = None) -> Callable[[Any], str | None]:
    """金标册名 → `vols` 里同一册的写法（字面相同 > 册 yaml `aliases` > 册序数值相同，`vol03`／`03`／`3` 同册）。"""
    from ..core.volume_alias import alias_map
    vs = [str(v) for v in (vols or [])]
    try:
        amap = alias_map(books_dir) if books_dir is not None else {}
    except (OSError, ValueError):
        amap = {}

    def f(name) -> str | None:
        if name is None:
            return None
        name = str(name)
        new = amap.get(name, name)
        if not vs:
            return new
        for c in (name, new):
            if c in vs:
                return c
        n = _vol_num(new)
        if n is None:
            n = _vol_num(name)
        hit = [v for v in vs if n is not None and _vol_num(v) == n]
        return hit[0] if len(hit) == 1 else None
    return f


@dataclass
class BenchResult:
    bench: str
    book: str
    vols: list[str]
    metrics: dict[str, Any]
    primary: str
    items: list[dict] = field(default_factory=list)
    n: int = 0
    status: str = "ok"
    reason: str = ""
    guards: list[dict] = field(default_factory=list)
    against: dict | None = None
    env: dict = field(default_factory=dict)
    seconds: float = 0.0
    #: 可信门结果（`trust_check`）：{"ok": bool, "missing_rate": …, "max_missing": …, "why": [...]}
    trust: dict = field(default_factory=dict)
    primary_dir: str = ""                  # 主指标好方向（min／max／空），execute 从 spec 填；写进 result.json 的 primary.dir
    #: 非数值的明细（格键列表、按来源／层分档的嵌套计数）；写进 result.json 顶层 `extra`，不进 metrics（SCADA／manager 不会把它当数值比；整份 result 须 <1MB，列表只放格键，12-22 CV0 定）
    extra: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return {"bench": self.bench, "schema": SCHEMA, "book": self.book, "vols": self.vols, "n": self.n,
                "primary": {"name": self.primary, "value": self.metrics.get(self.primary),
                            **({"dir": self.primary_dir} if self.primary_dir else {})},
                "metrics": self.metrics, "guards": self.guards, "status": self.status, "reason": self.reason,
                "against": self.against, "env": self.env, "seconds": round(self.seconds, 1),
                **({"trust": self.trust} if self.trust else {}), **({"extra": self.extra} if self.extra else {})}


class BenchSkip(Exception):
    """bench 的 `run` 发现缺一份输入、但不是跑崩了（如留出臂要的 splits/testset.yaml 没取到）：`execute` 接住，
    写成 `skipped`（reason＝异常文字）出 result.json，不抛、不记 failed、不判分。"""


def skipped(spec: BenchSpec, ctx: BenchCtx, reason: str, status: str = "skipped") -> BenchResult:
    return BenchResult(spec.id, ctx.book, ctx.vols, {}, spec.primary, status=status, reason=reason, env=ctx.env)


def apply_guards(spec: BenchSpec, r: BenchResult) -> BenchResult:
    """按登记的护栏逐条判；任一条越线 → regressed。护栏阈值以 dataset `guards/` 为准时由调用方传进 extra。"""
    ov = spec.guard_overrides.get(r.book) or {}
    vov = ov.get("by_vol") or {}                 # 按册的门：{"册": {指标: 上限}}，只管 by_vol 里有这个指标的 max 护栏
    byv = r.metrics.get("by_vol") or {}
    for d in byv.values():
        d.pop("guards", None)                    # 重判不叠加
    for g in spec.guards:
        dflt = g.limit
        if g.metric in ov:
            g = Guard(g.metric, g.dir, ov[g.metric])
        per = {}
        if vov and g.dir == "max" and any(g.metric in d for d in byv.values()):
            per = {vol: (vov.get(vol) or {}).get(g.metric, dflt) for vol in byv}
            g = Guard(g.metric, g.dir, sum(per.values()))          # 总门＝各册门之和（没写的册用护栏缺省）
        v = r.metrics.get(g.metric)
        # 翻转类护栏只在带 --against 时有意义；不带就记 n/a（不是 ok，也不算没验到）
        st = "n/a" if (v is None and g.metric.startswith("flip_") and r.against is None) else g.check(v)
        r.guards.append({"metric": g.metric, "dir": g.dir, "limit": g.limit, "value": v, "status": st})
        if st == "regressed" and r.status == "ok":
            r.status = "regressed"
        for vol, lim in per.items():                                 # 每册的门写进 by_vol[册].guards（GM2 约定），越线同样 regressed
            pv = byv[vol].get(g.metric)
            ps = Guard(g.metric, g.dir, lim).check(pv)
            byv[vol].setdefault("guards", []).append({"metric": g.metric, "dir": g.dir, "limit": lim, "value": pv, "status": ps})
            if ps == "regressed" and r.status == "ok":
                r.status = "regressed"
    return r


def _against_primary(against, name: str):
    """上一版结果 result.json 里该主指标的值；读不到返回 None。"""
    if against is None:
        return None
    try:
        d = json.loads((Path(against) / "result.json").read_text(encoding="utf-8"))
    except Exception:                                    # noqa: BLE001 — 对照文件缺／坏：不判，不拦
        return None
    v = (d.get("metrics") or {}).get(name)
    if v is None:
        v = (d.get("primary") or {}).get("value")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def apply_primary_drop(spec: BenchSpec, r: BenchResult, against) -> BenchResult:
    """主指标相对上版退步超过容忍度 → 护栏 `primary_drop` 越线（regressed）。只在 spec.primary_dir 设了、
    带 --against、两边主指标都有数时判；否则不加这条（缺对照不算过也不算错）。"""
    if spec.primary_dir not in ("min", "max") or against is None:
        return r
    now = r.metrics.get(spec.primary)
    base = _against_primary(against, spec.primary)
    if not isinstance(now, (int, float)) or isinstance(now, bool) or base is None:
        return r
    drop = round((base - now) if spec.primary_dir == "min" else (now - base), 4)
    ov = spec.guard_overrides.get(r.book) or {}
    tol = max(float(ov.get("primary_tol", spec.primary_tol)), (1.0 / r.n) if r.n else 0.0)
    r.metrics["primary_base"] = base
    r.metrics["primary_drop"] = drop
    g = Guard("primary_drop", "max", round(tol, 4))
    st = g.check(drop)
    r.guards.append({"metric": "primary_drop", "dir": "max", "limit": g.limit, "value": drop, "status": st,
                     "baseline": base, "primary": spec.primary})
    if st == "regressed" and r.status == "ok":
        r.status = "regressed"
        r.reason = r.reason or f"主指标 {spec.primary} 比上版退步 {drop}（{base}→{now}，容忍 {g.limit}）"
    return r


def compare(spec: BenchSpec, now: list[dict], before: list[dict]) -> dict:
    """逐样本比：对→错算变坏，错→对算好转，两边都在但别的字段变了算其他。
    任一边带 `cmp_skip`（如 decide 的缺格：切分变了格对不上）的样本不比，另由缺格率之类的指标管。"""
    k, ok = spec.item_key, spec.item_ok
    old = {x[k]: x for x in before}
    better, worse, other = [], [], []
    for x in now:
        y = old.get(x[k])
        if y is None or x.get("cmp_skip") or y.get("cmp_skip"):
            continue
        if bool(y.get(ok)) and not bool(x.get(ok)):
            worse.append(x[k])
        elif not bool(y.get(ok)) and bool(x.get(ok)):
            better.append(x[k])
        elif {a: b for a, b in x.items() if a != k} != {a: b for a, b in y.items() if a != k}:
            other.append(x[k])
    return {"better": len(better), "worse": len(worse), "other": len(other),
            "worse_items": worse, "better_items": better, "other_items": other}


def dataset_guards(bench_id: str, book: str, dataset: str | Path | None) -> list[dict]:
    """dataset `guards/*.yaml` 里 `bench: <id>` 且 `ws: <书id>` 的护栏（`metric`、`dir`、`limit`、`baseline`…）。
    框架统一读（CV3 提议，11-28 从 `benches/read.py` 挪来）：`execute` 跑完自动判，bench 不用自己调。"""
    if not dataset:
        return []
    d = Path(dataset) / "guards"
    if not d.is_dir():
        return []
    import yaml
    out = []
    for f in sorted(d.glob("*.yaml")):
        for g in (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("guards") or []:
            if g.get("bench") == bench_id and str(g.get("ws")) == book:
                out.append(g)
    return out


def apply_dataset_guards(r: BenchResult, ctx: BenchCtx) -> BenchResult:
    """按 dataset 护栏表逐条判（同 `apply_guards` 的口径）；越线 → regressed，指标缺了记 unverified（不算过）。
    已判过（`src: dataset guards`）的不再判，可重复调。"""
    if r.status not in ("ok", "regressed") or any(g.get("src") == "dataset guards" for g in r.guards):
        return r
    for g in dataset_guards(r.bench, ctx.book, ctx.res.get("dataset")):
        # limit 可省：写 baseline＋margin 时下限＝baseline−margin（min）／上限＝baseline＋margin（max）
        lim = g["limit"] if g.get("limit") is not None else (
            float(g["baseline"]) + (float(g.get("margin", 0)) if g["dir"] == "max" else -float(g.get("margin", 0))))
        gd = Guard(str(g["metric"]), g["dir"], float(lim))
        v = r.metrics.get(gd.metric)
        st = gd.check(v)
        # 库指纹（12-25，脉经同一 cv 隔几小时首位 96.8→65.3、库快照已变）：护栏行写了 lib_sha（基线量时的库 sha 前缀，字串或列表）时，
        # 本次实际用的库（env.glyph_lib_files 的值）一个都对不上＝不可比，记 unverified 不判过，reason 里写两边指纹。
        want = g.get("lib_sha")
        if want:
            want = [str(want)] if isinstance(want, (str, int)) else [str(w) for w in want]
            got = [str(x) for x in ((r.env or {}).get("glyph_lib_files") or {}).values()]
            if not any(x.startswith(w) or w.startswith(x) for x in got for w in want):
                st = "unverified"
                r.reason = r.reason or f"库指纹与基线不同，不可比（基线 {','.join(want)}，本次 {','.join(got) or '未记'}）"
        r.guards.append({"metric": gd.metric, "dir": gd.dir, "limit": gd.limit, "value": v, "status": st,
                         "baseline": g.get("baseline"), "lib_sha": g.get("lib_sha"), "src": "dataset guards"})
        if st in ("regressed", "unverified") and r.status == "ok":
            r.status = "regressed"
            r.reason = r.reason or f"护栏 {gd.metric}：{v}（{'≤' if gd.dir == 'max' else '≥'} {gd.limit}）"
    return r


def missing_rate(r: BenchResult) -> float | None:
    """缺样本率：bench 报了 `missing_rate` 就用它；否则 `missing`（整数）/ n；都没有返回 None。"""
    m = r.metrics
    v = m.get("missing_rate")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    k = m.get("missing")
    if isinstance(k, int) and not isinstance(k, bool) and k > 0:
        return 1.0 if not r.n else round(k / r.n, 4)
    if isinstance(k, int) and k == 0:
        return 0.0
    return None


def trust_check(spec: BenchSpec, r: BenchResult) -> BenchResult:
    """可信门（CV0 2026-11-30，v0.10.9 护栏暴露：汉书 iou90 0.0 因 246 格全缺仍判 ok、缺页直接崩）。
    只看有结论的结果（ok／regressed），三条任一不过 → failed（护栏按不过算），原因进 `reason`、明细进 `trust`：
    1. 主指标没出数（None），且登记表没写 `primary_none_ok`；
    2. 一个样本都没有（n＝0）且主指标没数；
    3. 缺样本率 > `max_missing`（缺页、缺产物、金标对不上产物）；
    4. 人裁泄漏 `metrics.human_leak` > 0（CV0 2026-12-01）：被评产物里有格走了人裁来源（admit:human、vis_ruling
       读到人判裁定等）又在金标里，拿人裁评人裁，精度虚高。报不报由各 bench 定，没报不拦。
    5. 回退旧产物 `metrics.fallback_cells` > 0（CV0 2026-12-02）：本步没出产物、读了快照里的旧产物顶替
       （如 decide 读旧 seed_admit），分数不是被评版本的；12-02 human_leak 1474 虚惊即此。
    6. 身份账覆盖 `metrics.uid_gap_pages` > 0 且 `uid_gap_strict`（CV4 2026-12-03）：现行切分的 cells_sha 不在字格身份账里，
       带 u 的无框人裁悄悄丢、看着像「少放行」。只在本次带 strict_uid 时判。
    7. 身份账接不上的裁定 `metrics.uid_gone_ruled` > 0（CV0 2026-12-03，GM2）：bench 副本两段走里现行产物 advance 进副本账后，
       旧 u 接不上（gone）又挂着人裁／AI 裁定／钉子的格——这些裁定在现行切分上落空，分数不可信。不分 strict。
    8. 语料漂移放过开关（CV0 2026-12-04，总管定）：起跑时环境里 `GUJI_CORPUS_DRIFT=warn`（钉住的语料与当前文件不符也照跑），
       结果不是按书的真实钉子跑的，判 failed。dev 上遇 CorpusDrift 走中心库 exp/ 分支或改钉，不用 warn 绕。"""
    if r.status not in ("ok", "regressed"):
        return r
    bad = []
    pv = r.metrics.get(spec.primary)
    if pv is None and not spec.primary_none_ok:
        bad.append(f"主指标 {spec.primary} 没出数")
    if not r.n and pv is None:
        bad.append("0 个样本")
    mr = missing_rate(r)
    if mr is not None:
        r.metrics.setdefault("missing_rate", mr)
        if spec.max_missing is not None and mr > spec.max_missing:
            bad.append(f"缺样本率 {mr:.2%} > {spec.max_missing:.0%}")
    hl = r.metrics.get("human_leak")
    if isinstance(hl, (int, float)) and hl > 0:
        bad.append(f"人裁泄漏 {hl} 格（被评产物走了人裁又在金标里）")
    if (r.env or {}).get("corpus_drift_warn"):
        bad.append("起跑设了 GUJI_CORPUS_DRIFT=warn（语料漂移被放过，不是按书的钉子跑的）；走中心库 exp/ 分支或改钉")
    fb = r.metrics.get("fallback_cells")
    if isinstance(fb, (int, float)) and fb > 0:
        bad.append(f"回退旧产物 {fb} 格（本步没出产物，读了快照里的旧产物）")
    ug = r.metrics.get("uid_gap_pages")
    if r.metrics.get("uid_gap_strict") and isinstance(ug, (int, float)) and ug > 0:
        bad.append(f"身份账没覆盖现行切分 {ug} 页（带 u 的无框人裁会悄悄丢，先 guji uid advance；CV0/GM2 2026-12-03）")
    gr = r.metrics.get("uid_gone_ruled")
    if isinstance(gr, (int, float)) and gr > 0:
        ex = "、".join(f"u{x.get('u')}(p{x.get('page')})" for x in (r.metrics.get("uid_gone_ruled_cells") or [])[:5])
        bad.append(f"身份账接不上的裁定 {gr} 格（现行切分上旧 u 落空却挂着裁定{('，如 ' + ex) if ex else ''}；CV0/GM2 2026-12-03）")
    r.trust = {"ok": not bad, "missing_rate": mr, "max_missing": spec.max_missing, "why": bad}
    if bad:
        was = f"（原 {r.status}{'：' + r.reason if r.reason else ''}）" if (r.status != "ok" or r.reason) else ""
        r.reason = "不可信：" + "；".join(bad) + was
        r.status = "failed"
    return r


def frozen_config_drift(ctx: "BenchCtx") -> dict[str, list[str]]:
    """冻结包打包时 vs 现在，这本书**书层显式写的参数**有没有变（CV0 2026-12-01）：{册: [变了的步…]}。

    冻结包是从当时的生产产物打的；之后书层改了上游参数（汉书 12-01 书层写 `vline_track: false`，冻结的
    after-layout 仍是开着的版面），下游 bench 量的就不是这本书的现状。只看书层（含本次 `--params`）显式写出的键
    （`ctx.real_kv`），逐字段比冻结包索引 `sources.<册>.param_parts` 里打包时的字段短哈希：cv 缺省变了不算
    （v0.10.12 首版比整份 params_hash，缺省进 dump 的改动让 76 张单全报，太宽）。打包时没记 param_parts 的旧包不报。
    只记不判 failed，进 `env.frozen_config_drift`，护栏总表归「书层换钉·需重冻」。取不到的步跳过。"""
    fz = ctx.res.get("frozen")
    if not fz or _books_dir(ctx.res) is None or not Path(fz).is_dir():
        return {}
    from ..core.engine import param_parts
    from ..core.step import STEPS
    from .frozen_pack import load_indexes
    out: dict[str, list[str]] = {}
    for idx in load_indexes(fz):
        for v, src in sorted((idx.get("sources") or {}).items()):
            old_all = (src or {}).get("param_parts") or {}
            for step, old in sorted(old_all.items()):
                if step not in STEPS:
                    continue
                spec = STEPS[step].spec
                try:
                    kv = ctx.real_kv(step, v)
                    now = param_parts(ctx.real_params(step, v), spec.soft_params, spec.path_params)
                    dflt = param_parts(spec.params(), spec.soft_params, spec.path_params)
                except Exception:                    # noqa: BLE001 — 取不到就不报，不拦 bench
                    continue
                changed = False
                for k in kv:
                    if k not in now:
                        continue
                    if k in old:
                        changed = now[k] not in old[k]
                    else:                            # 打包时该字段没进 dump（缺省关不进 dump 的开关）：现在写成非缺省才算变
                        changed = now[k] != dflt.get(k)
                    if changed:
                        break
                if changed and step not in out.get(v, []):
                    out.setdefault(v, []).append(step)
    return out

def unused_params(spec: BenchSpec, params: dict | None) -> list[str]:
    """`--params` 里这个 bench 用不上或不认识的键（点号路径）。"""
    if not params:
        return []
    if not spec.params and not spec.run.__module__.startswith("open_guji_cv."):
        return []          # 仓外登记的 bench（manager 测试的假件等）没声明就不查
    from .. import steps as _steps  # noqa: F401  —— 触发 Step 注册
    from ..core.pipeline import rehome_params
    from ..core.step import STEPS
    # 旧键名照生产认（`seed_admit` → `char_decide` 等）
    params = {**params, **rehome_params({k: v for k, v in params.items() if k in STEPS or k == "seed_admit" or k == "column_gate"
                                          if isinstance(v, dict)})}
    params.pop("seed_admit", None)

    def fields(step: str) -> set:
        return set(STEPS[step].spec.params.model_fields) if step in STEPS else set()
    flat = {a for a in spec.params if "." not in a and ":" not in a and a not in STEPS}
    for a in spec.params:
        if a.startswith("flat:"):
            flat |= fields(a[5:])
    bad: list[str] = []
    for k, v in params.items():
        if k in flat:
            continue
        exact = {a.split(".", 1)[1] for a in spec.params if a.startswith(f"{k}.")}
        allowed = fields(k) if k in spec.params else exact
        if not allowed or not isinstance(v, dict):
            bad.append(k)
            continue
        bad += [f"{k}.{f}" for f in v if f not in allowed]
    return bad


def effective_params(spec: BenchSpec, ctx: BenchCtx) -> dict:
    """结果里记「实际生效」的参数（CV3 2026-12-24）：`given`＝这次 `--params`；`steps`＝各 Step 经书配置合并后显式写出的键，
    两臂核对用（font_rerank 两臂曾跑成同一份配置）。"""
    out: dict = {"given": ctx.params or {}}
    st: dict = {}
    for name in spec.steps:
        try:
            st[name] = ctx.real_kv(name)
        except Exception as e:  # noqa: BLE001 —— 记不出来不拦 bench，只留痕
            st[name] = f"读不出：{type(e).__name__}"
    if st:
        out["steps"] = st
    return out


#: 语料漂移放过开关的环境变量名。bench 代码里只有本文件可以出现这个名字（`tests/eval/test_bench_framework.py::test_bench_sources_no_drift_warn_default`
#: 扫的就是别处不许缺省设它）；别的 bench 模块（如 `decide_bench/ab_guard`）要判「环境里有没有设 warn」就调下面这个函数，别自己写名字。
CORPUS_DRIFT_ENV = "GUJI_CORPUS_DRIFT"


def corpus_drift_warn_hit(environ=None) -> str | None:
    """环境里设了「语料漂移照跑」（值为 warn）→ 返回 `名=值`（给报错用），否则 None。只读，不设。"""
    env = os.environ if environ is None else environ
    v = env.get(CORPUS_DRIFT_ENV)
    return f"{CORPUS_DRIFT_ENV}={v}" if str(v or "").strip().lower() == "warn" else None



#: 写入 `env.pins` 的标准资源钉键（供 SCADA `live_sync` / `tvq_engine` 统一采集，TEL-BENCH-PINS-READ）
PIN_KEYS: tuple[str, ...] = (
    "cv", "cv_git", "glyph_pin", "glyph_lib", "sim_model", "emb",
    "corpus", "dataset", "gold_tree", "methods_sha", "ckpt", "charset",
)


def _normalize_env_pins(spec: BenchSpec, env: dict[str, Any]) -> None:
    """补齐 `env["pins"]`（保留已有的 `r.env["pins"]` 字段）；缺失必要资源钉时记 `env["pins_missing"]`。"""
    raw = env.get("pins")
    pins: dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}
    for k in PIN_KEYS:
        v = env.get(k)
        if v is not None and v != "" and k not in pins:
            pins[k] = v
    if pins:
        env["pins"] = pins
    need_pin = [k for k, need in (("glyph_lib", "glyph_lib"), ("corpus", "corpus"))
                if need in spec.needs and k not in pins and k not in env and not (k == "glyph_lib" and ("glyph_pin" in pins or "glyph_pin" in env))]
    if need_pin:
        env["pins_missing"] = need_pin


def execute(spec: BenchSpec, ctx: BenchCtx, against: Path | None = None) -> BenchResult:
    """跑一次：run → score → 对照 → 护栏。缺资源由调用方先判（manager），这里只兜异常不兜假通过。"""
    t0 = time.time()
    from .testset import preflight
    # 共用测试页集：页单与 pages.yaml 不符、冻结包缺页、页图 sha 不符 → failed（不走缺样本率容忍）
    why = ""
    if bad := unused_params(spec, ctx.params):
        why = (f"--params 里的 {'、'.join(bad)} 这个 bench 用不上（认：{'、'.join(spec.params) or '不收任何参数'}）；"
               "照跑两臂会一样，「无差」是假的")
    why = why or preflight(ctx.res.get("gold"), ctx.res.get("dataset"), ctx.res.get("frozen"))
    if not why and "config" in spec.needs and _books_dir(ctx.res) is None:
        # 按书真实配置跑（CV0 11-30）：要书配置的 bench 没拿到 books/ 就会悄悄按 Step 缺省跑（殿本 read-3a-e2e
        # config_src=step-default、near_shape 缺省开，novel 多 1 格），这种结果不可信，直接 failed
        why = "没取到书配置（res.data／res.ws 下没有 books/），不按 Step 缺省代跑"
    if why:
        r = skipped(spec, ctx, why, status="failed")
        r.seconds = time.time() - t0
        return r
    try:
        pred = spec.run(ctx)
    except BenchSkip as e:
        r = skipped(spec, ctx, str(e))
        r.seconds = time.time() - t0
        return r
    r = spec.score(ctx, pred)
    r.env = {**ctx.env, **r.env}
    r.env["score_rev"] = spec.score_rev
    r.env["params_effective"] = effective_params(spec, ctx)
    _normalize_env_pins(spec, r.env)
    r.primary_dir = spec.primary_dir
    if corpus_drift_warn_hit():
        r.env["corpus_drift_warn"] = True                # 可信门第 6 条判 failed
    if "config" in spec.needs:
        drift = frozen_config_drift(ctx)
        if drift:
            r.env["frozen_config_drift"] = drift
    r.n = r.n or len(r.items)
    # 从按步冻结包起跑、包里缺上游产物而跳过的页（bench 的 run 记进 ctx.env["skipped_pages"]＝{册: [页…]}）：
    # 不计分、不记 0、不记通过，只在这里报数，manager 护栏总表「有跳过页」一节读 metrics.skipped_pages
    sk = ctx.env.get("skipped_pages") if isinstance(ctx.env.get("skipped_pages"), dict) else None
    if sk and any(sk.values()):
        r.metrics.setdefault("skipped_pages", sum(len(v) for v in sk.values()))
        r.metrics.setdefault("skipped_pages_list", [f"{v}:{p}" for v, ps in sorted(sk.items()) for p in ps][:50])
    if against is not None:
        cmp = compare(spec, r.items, load_items(against))
        r.against = {"result": str(against), **{k: v for k, v in cmp.items() if not k.endswith("_items")}}
        r.metrics.setdefault("flip_worse", cmp["worse"])
        r.metrics.setdefault("flip_better", cmp["better"])
        r._flips = cmp                                   # report.md 用
    apply_guards(spec, r)                                # 对照算完再判，flip_worse 护栏才有值
    apply_primary_drop(spec, r, against)                 # 主指标比上版退步超容忍度（spec.primary_dir 设了才判）
    apply_dataset_guards(r, ctx)                         # dataset guards/*.yaml 里登记的按书护栏
    trust_check(spec, r)                                 # 可信门：主指标没数、0 样本、缺样本过多 → failed
    r.seconds = time.time() - t0
    return r


def load_items(result_dir: Path) -> list[dict]:
    p = Path(result_dir) / "items.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_result(out: Path, r: BenchResult) -> Path:
    """落 `result.json`、`items.jsonl`、`report.md`。"""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(r.to_json(), ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    with open(out / "items.jsonl", "w", encoding="utf-8") as fh:
        for x in r.items:
            fh.write(json.dumps(x, ensure_ascii=False, default=str) + "\n")
    L = [f"# {r.bench} · {r.book}（{'、'.join(r.vols)}）", "",
         f"- 状态：**{r.status}**{('（' + r.reason + '）') if r.reason else ''}",
         f"- 主指标 {r.primary}：{r.metrics.get(r.primary)}（{r.n} 个样本）", ""]
    if r.metrics:
        L += ["| 指标 | 值 |", "|---|---|"] + [f"| {k} | {v} |" for k, v in r.metrics.items()
                                             if not isinstance(v, (dict, list))] + [""]
    if r.guards:
        L += ["护栏：", ""] + [f"- {g['metric']} {g['dir']} {g['limit']}：{g['value']} → {g['status']}" for g in r.guards] + [""]
    flips = getattr(r, "_flips", None)
    if flips:
        L += [f"对照 {r.against['result']}：好转 {flips['better']}、变坏 {flips['worse']}、其他 {flips['other']}", ""]
        L += [f"- 变坏 {x}" for x in flips["worse_items"][:20]]
    (out / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


# ---------------------------------------------------------------- 登记表
_REGISTRY: dict[str, BenchSpec] = {}


def register(spec: BenchSpec) -> BenchSpec:
    if spec.id in _REGISTRY:
        raise ValueError(f"bench id 重复：{spec.id}")
    _REGISTRY[spec.id] = spec
    return spec


def _load() -> None:
    from . import benches  # noqa: F401 —— 各 bench 模块在 import 时登记


def get(bench_id: str) -> BenchSpec:
    _load()
    if bench_id not in _REGISTRY:
        raise KeyError(f"没有 bench {bench_id!r}；有：{', '.join(sorted(_REGISTRY))}")
    return _REGISTRY[bench_id]


def all_specs() -> list[BenchSpec]:
    _load()
    return [_REGISTRY[k] for k in sorted(_REGISTRY)]


def expand(names: list[str]) -> list[BenchSpec]:
    """bench id 或 `@套名`（`suites` 里写了的）展开成登记项。"""
    _load()
    out: list[BenchSpec] = []
    for n in names:
        if n.startswith("@"):
            hit = [s for s in all_specs() if n[1:] in s.suites]
            if not hit:
                raise KeyError(f"没有 bench 套 {n}")
            out += hit
        else:
            out.append(get(n))
    return out
