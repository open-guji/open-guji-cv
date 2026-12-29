"""Pipeline：一条 DAG，来自 pipelines/<id>.yaml。2026-11-28 起只有一条默认链 `guji_default`，
按册的版式（grid／free／print）展开（`load_pipeline`）；旧链 id 当别名认。

边由 consumes / produces 推出；yaml 里的 steps 顺序必须是一个合法拓扑序
（上游在前），加载时校验，不自动重排——顺序本身是人写给人看的。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


from .step import STEPS, Step

PIPELINES_DIR = Path(__file__).resolve().parent.parent / "pipelines"


def active_gate(steps: list[str], step: Step):
    """`step` 出口挂的闸在**这条管线**里是否生效，生效则返回 GateSpec。

    同一个 Step 在两条链里复用（如 `cell_shrink` 刻本/现代两链共用），挂的闸只适用于其中一条：
    闸的硬上游（`consumes`）在本管线里没有任何 Step 产出，就判不适用（现代链没有 `column_geometry`，
    不跑 `cut_gate`；它走 `column_crop` 的 `column_gate`）。"""
    g = step.spec.gate
    if not g:
        return None
    gstep = STEPS[g.id]
    pool: set[str] = set()
    for sid in steps:
        s = STEPS[sid]
        pool |= set(s.spec.produces)
        sg = s.spec.gate
        if sg and sg.id != g.id:
            pool |= set(STEPS[sg.id].spec.produces)
    own = set(gstep.spec.produces)
    return g if all(k in pool or k in own or k in _EXTERNAL_KINDS for k in gstep.spec.consumes) else None


def _produces(step: Step, steps: list[str] | None = None) -> set[str]:
    """一个 Step 实际能产出的种类集合，含它出口挂的闸产出的种类。

    闸自己是正常注册进 `STEPS` 的 Step（有自己的 `produces`），这里只是在算拓扑时
    把它记到被挂的 Step 头上——闸不出现在 yaml 的 `steps:` 里，但它产出的东西
    （如 `gate_manifest`）下游 Step 仍然要能在 `Pipeline.validate()`/`upstream()`
    里查到是谁「提供」的，否则移走闸这一个节点会让下游看起来断了链。"""
    out = set(step.spec.produces)
    g = active_gate(steps, step) if steps is not None else step.spec.gate
    if g:
        out |= set(STEPS[g.id].spec.produces)
    return out


@dataclass
class Pipeline:
    id: str
    title: str
    steps: list[str]
    selector: dict = field(default_factory=dict)
    needs: dict[str, list[str]] = field(default_factory=dict)   # 显式补充的边
    notes: str = ""
    #: yaml 的 `params:` 段——**这条管线下**各 Step（含闸）的默认参数覆盖
    #: `{step_id: {字段: 值}}`（2026-09-14 加，三模式方案「地基 1」）。同一份 Step 代码在
    #: 刻本链与现代链里默认参数不同，差异写在这里而不是分叉代码；CLI `--params` /
    #: 控制台的覆盖仍然优先于它（见 `Engine.__init__`）。
    params: dict[str, dict] = field(default_factory=dict)
    #: 四大步（2026-11-22）：大步名 → 本管线里属于它的步骤 id（按管线顺序）。只是分组，不进指纹；
    #: `slice()` 的起止可以写大步名。由骨架 `stages:` 展开（`expand_stages`）。
    stages: dict[str, list[str]] = field(default_factory=dict)
    #: 大步收尾（2026-11-27 用户定）：大步名 → 收尾步骤 id。由骨架 `finals:` 来，只收本管线里有的；
    #: 收尾必须是该大步的最后一步（`expand_finals` 校验），在本大步其他步骤之后、下一大步之前跑。
    finals: dict[str, str] = field(default_factory=dict)
    #: 版式（2026-11-28 三链合一）：`guji_default` 按哪个版式展开的（grid／free／print）；没有版式的管线（测试自造）为 None。
    #: 只决定链里放哪几步，不进指纹。
    layout: str | None = None

    @property
    def ref(self) -> str:
        """能原样交回 `load_pipeline` 的引用：有版式写 `链@版式`，否则就是 id。"""
        return f"{self.id}@{self.layout}" if self.layout else self.id

    def final_of(self, stage: str) -> str | None:
        """大步 `stage` 的收尾步骤 id；没有给 None。"""
        return self.finals.get(stage)

    # ── 图 ───────────────────────────────────────────────────────────
    def gate_of(self, sid: str):
        """本管线里 `sid` 出口生效的闸（GateSpec）或 None。"""
        return active_gate(self.steps, STEPS[sid])

    def step(self, sid: str) -> Step:
        return STEPS[sid]

    def producer_of(self, kind_id: str) -> Step:
        """**本管线里**产出 `kind_id` 的 Step（含各 Step 出口挂的闸）；本管线没有再退回
        全局注册表（`core.step.producer_of`）。

        2026-09-14 加（三模式方案「地基 2」）：同一种产物可以有多个产出者——刻本链
        `border_detect` 与现代链 `line_detect` 都产 `borders`，各自的闸都产
        `border_detect_gate_manifest`。全局注册表按注册顺序取第一个，会让现代链读到
        刻本 Step 的产物目录；查产物必须按当前管线来。"""
        for sid in self.steps:
            s = STEPS[sid]
            if kind_id in s.spec.produces:
                return s
            g = active_gate(self.steps, s)
            if g and kind_id in STEPS[g.id].spec.produces:
                return STEPS[g.id]
        from .step import producer_of as _global
        return _global(kind_id)

    def upstream(self, sid: str) -> list[str]:
        """直接上游：产出本步 consumes / optional_consumes 的那些步（含它们出口挂的
        闸产出的）+ needs 里显式写的。

        **可选上游也算图上的边**——硬/可选的区别只在"缺席时阻不阻塞"（见
        `StepSpec.optional_consumes`），拓扑序与过期传播两件事上两者一样：
        `rare_candidates` 重跑了（开关开着时），`align_ref` 那一页照样该标 stale。
        """
        me = STEPS[sid]
        wants = (*me.spec.consumes, *me.spec.optional_consumes)
        if "char_index" in wants and "table_char_index" in {k for s_ in self.steps for k in STEPS[s_].spec.produces}:
            wants = (*wants, "table_char_index")   # 表格页适配器的字框经 RunContext 读口并进 char_index：它也是读 char_index 各步的上游
        ups: list[str] = []
        for other in self.steps:
            if other == sid:
                break
            o = STEPS[other]
            if any(k in _produces(o, self.steps) for k in wants) or other in self.needs.get(sid, []):
                ups.append(other)
        return ups

    def downstream(self, sid: str) -> list[str]:
        return [s for s in self.steps if sid in self.upstream(s)]

    def descendants(self, sid: str) -> list[str]:
        seen: list[str] = []
        stack = [sid]
        while stack:
            cur = stack.pop()
            for d in self.downstream(cur):
                if d not in seen:
                    seen.append(d)
                    stack.append(d)
        return [s for s in self.steps if s in seen]

    def _gate_host(self, gate_id: str) -> str | None:
        """`gate_id` 是不是挂在本 pipeline 某个步骤出口的闸；是则返回那个步骤的 id。

        闸（`attach_gate` 挂的那种）不出现在 yaml 的 `steps:` 里、也不在
        `self.steps` 中——它跟着被挂的那个 Step 自动跑（见 `Engine.run`）。
        """
        for sid in self.steps:
            g = active_gate(self.steps, STEPS[sid])
            if g and g.id == gate_id:
                return sid
        return None

    def _index(self, sid: str | None) -> int | None:
        # 空字符串按「不设限」处理，同 None——表单/查询串里留空传的是
        # `''` 不是 `null`，两者混过来都该是「不设下限/上限」（2026-09-09
        # 控制台「跑这批」实锤：前端漏转，'' 被当真步骤名查，报「没有步骤 ''」）。
        if not sid:
            return None
        if sid in self.steps:
            return self.steps.index(sid)
        host = self._gate_host(sid)
        if host:
            raise ValueError(
                f"{sid!r} 是挂在 {host!r} 出口的闸，不是独立的 pipeline 步骤，"
                f"不能单独 `step {sid}`——用 `step {host}` 代替"
                f"（跑完 {host} 会自动跟着跑 {sid}）。"
            )
        raise ValueError(f"pipeline {self.id} 没有步骤 {sid!r}")

    def stage_of(self, sid: str) -> str | None:
        """步骤 `sid` 属于哪个大步（layout／cut／read／decide）；不属于任何大步给 None。"""
        return next((k for k, v in self.stages.items() if sid in v), None)

    def slice(self, from_step: str | None = None, to_step: str | None = None) -> list[str]:
        """`from_step`／`to_step` 可写步骤 id，也可写大步名（取该大步的第一步／最后一步）。收尾步旧名 `seed_admit` 当 `char_decide`（P3a-3）。"""
        from .decide_names import canonical_step
        from_step = canonical_step(from_step) if from_step else from_step
        to_step = canonical_step(to_step) if to_step else to_step
        if from_step and from_step in self.stages and from_step not in self.steps:
            from_step = self._stage_end(from_step, first=True)
        if to_step and to_step in self.stages and to_step not in self.steps:
            to_step = self._stage_end(to_step, first=False)
        i = self._index(from_step)
        i = i if i is not None else 0
        j = self._index(to_step)
        j = j + 1 if j is not None else len(self.steps)
        if i >= j:
            raise ValueError(f"步骤范围为空: {from_step} → {to_step}")
        # 4c cell_state、4d group_decision 是收尾 char_decide 的必需上游（2026-11-28 缺省开）：范围含收尾就把它们补进来，
        # 否则 `--from char_decide`（按页重放、老册没有这两份产物）会因上游缺失整册失败。
        if "char_decide" in self.steps[i:j]:
            need = [k for k in ("cell_state", "group_decision") if k in self.steps and self.steps.index(k) < i]
            if need:
                i = min(self.steps.index(k) for k in need)
        return self.steps[i:j]

    def _stage_end(self, stage: str, first: bool) -> str:
        members = self.stages[stage]
        if not members:
            raise ValueError(f"pipeline {self.id} 的大步 {stage!r} 里没有步骤")
        return members[0] if first else members[-1]

    def edges(self) -> list[tuple[str, str, str]]:
        """(上游, 下游, 产物种类) 三元组，给控制台画图。"""
        out = []
        for sid in self.steps:
            me = STEPS[sid]
            wants = (*me.spec.consumes, *me.spec.optional_consumes)
            for up in self.upstream(sid):
                kinds = [k for k in wants if k in _produces(STEPS[up], self.steps)] or ["needs"]
                for k in kinds:
                    out.append((up, sid, k))
        return out

    def validate(self) -> None:
        seen: set[str] = set()
        for sid in self.steps:
            if sid not in STEPS:
                raise ValueError(f"pipeline {self.id}: 未注册的 Step {sid!r}")
            s = STEPS[sid]
            provided = {k for p in seen for k in _produces(STEPS[p], self.steps)}
            wants = (*s.spec.consumes, *s.spec.optional_consumes)
            missing = [k for k in wants if k not in provided and k not in _EXTERNAL_KINDS]
            # 可选上游的生产者**在这条管线里**就必须排在前面（写反了顺序要报）；整条管线都没有它的生产者，
            # 就当这条链里这一路永远缺席（`provides()` 为假，读不到、不进指纹）。
            # 2026-11-03 改：以前一律要求有生产者，cell_shrink 10-22 加可选上游 seals 后 modern_body
            # 整条加载不了，默认选管线时被 `except` 吞掉、现代书悄悄退回刻本链。
            hard = [k for k in missing if k in s.spec.consumes or self.provides(k)]
            if hard:
                raise ValueError(f"pipeline {self.id}: {sid} 需要 {hard}，但前面没有步骤产出它")
            seen.add(sid)

    def provides(self, kind_id: str) -> bool:
        """这条管线里有没有步骤（含出口挂的闸）产出 `kind_id`；`raw_page` 等外部种类算有。"""
        return kind_id in _EXTERNAL_KINDS or any(kind_id in _produces(STEPS[s], self.steps) for s in self.steps)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "layout": self.layout, "ref": self.ref, "title": self.title, "selector": self.selector,
            "steps": [STEPS[s].describe() for s in self.steps],
            "edges": [{"from": a, "to": b, "kind": k} for a, b, k in self.edges()],
            "notes": self.notes,
        }


# 由 Book 提供、不由任何 Step 产出的种类
_EXTERNAL_KINDS = {"raw_page"}


SKELETON_ID = "_skeleton"


def expand_slots(chain: dict, skeleton: dict, pid: str = "?") -> list[str]:
    """骨架 + 链 yaml 的 `slots:` → 完整的步骤顺序（2026-11-03 管线重组方案 B 第二期）。

    骨架 `steps:` 里写步骤 id 原样保留，写 `{slot: 名}` 的换成链里这个槽位的步骤表（链没写就用骨架 `slots:` 的缺省，
    都没有且在 `required` 里就报错）。链 yaml 里点了骨架没有的槽位也报错——拼错槽位名不能悄悄不生效。"""
    given = chain.get("slots") or {}
    defaults = skeleton.get("slots") or {}
    names = [x["slot"] for x in skeleton.get("steps", []) if isinstance(x, dict)]
    unknown = [k for k in given if k not in names]
    if unknown:
        raise ValueError(f"pipeline {pid}: slots: 里有骨架没有的槽位 {unknown}，骨架槽位是 {names}")
    missing = [k for k in (skeleton.get("required") or []) if k not in given]
    if missing:
        raise ValueError(f"pipeline {pid}: slots: 缺必填槽位 {missing}")
    out: list[str] = []
    for x in skeleton.get("steps", []):
        if isinstance(x, dict):
            lst = given[x["slot"]] if x["slot"] in given else defaults.get(x["slot"], [])
            if not isinstance(lst, list):
                raise ValueError(f"pipeline {pid}: 槽位 {x['slot']} 要写成步骤 id 的列表")
            out.extend(str(i) for i in lst)
        else:
            out.append(str(x))
    return out


def expand_stages(chain: dict, skeleton: dict, steps: list[str]) -> dict[str, list[str]]:
    """骨架 `stages:` + 链 yaml 的 `slots:` → {大步名: 本管线里属于它的步骤 id}（按 `steps` 顺序）。

    骨架里大步成员写步骤 id，或写 `slot:<槽位>`（这个槽位里链放的步骤都归这一大步）。
    槽位 `recognition` 不点名，里面的步骤按 id 归。一步只能归一个大步。"""
    given = chain.get("slots") or {}
    defaults = skeleton.get("slots") or {}
    owner: dict[str, str] = {}
    for stage, members in (skeleton.get("stages") or {}).items():
        for m in members or []:
            m = str(m)
            ids = ([str(i) for i in given.get(m[5:], defaults.get(m[5:], []))]
                   if m.startswith("slot:") else [m])
            for sid in ids:
                if sid in owner and owner[sid] != stage:
                    raise ValueError(f"步骤 {sid} 同时归大步 {owner[sid]} 和 {stage}")
                owner[sid] = stage
    out: dict[str, list[str]] = {k: [] for k in (skeleton.get("stages") or {})}
    for sid in steps:
        if sid in owner:
            out[owner[sid]].append(sid)
    return out


def expand_finals(skeleton: dict, stages: dict[str, list[str]]) -> dict[str, str]:
    """骨架 `finals:`（大步名 → 收尾步骤 id）→ 本管线里有的那些收尾。收尾不是该大步最后一步就报错。"""
    out: dict[str, str] = {}
    for stage, sid in (skeleton.get("finals") or {}).items():
        stage, sid = str(stage), str(sid)
        if stage not in (skeleton.get("stages") or {}):
            raise ValueError(f"骨架 finals: 里的 {stage!r} 不是大步")
        members = stages.get(stage) or []
        if sid not in members:
            continue                          # 这条链没有这个收尾（如 recognition 槽为空的链）
        if members[-1] != sid:
            raise ValueError(f"大步 {stage} 的收尾 {sid} 必须是该大步的最后一步，实际最后一步是 {members[-1]}")
        out[stage] = sid
    return out


def load_pipeline(pid: str, pipelines_dir: Path | None = None, *, layout: str | None = None, book=None) -> Pipeline:
    """加载管线。`pid` 可写：

    - `guji_default@<版式>`：默认链按这个版式展开；
    - 旧链 id `keben_body_v2`／`keben_free`／`modern_body`（2026-11-28 三链合一后的别名）：等于 `guji_default@grid|free|print`；
    - `guji_default`：版式取 `layout`，没给就按 `book` 定（`seg_set.layout_of`），都没有就 grid。

    yaml 里写了 `layouts:` 的管线按版式取那一块的 `slots:`／`title`／`notes`；其余与以前相同。"""
    import open_guji_cv.steps  # noqa: F401  —— 触发 Step 注册
    from .seg_set import layout_of, split_ref, validate_layout

    pdir = pipelines_dir or PIPELINES_DIR
    if not (pdir / f"{pid}.yaml").exists():
        base, ref_layout = split_ref(pid)
        pid = base or pid
        if ref_layout is not None:
            layout = ref_layout                 # 引用里写死的版式优先（旧 id 的含义不变）
    path = pdir / f"{pid}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"没有这条 pipeline: {path}")
    from .yaml_cache import load_yaml_cached
    d = load_yaml_cached(path)
    lay: str | None = None
    if "layouts" in d:
        variants = d.get("layouts") or {}
        lay = validate_layout(layout) or (layout_of(book) if book is not None else "grid")
        if lay not in variants:
            raise ValueError(f"pipeline {pid} 没有版式 {lay!r}，有 {list(variants)}")
        v = variants[lay] or {}
        d = {k: x for k, x in d.items() if k != "layouts"}
        d.update({k: v[k] for k in ("slots", "steps", "params", "needs", "notes") if k in v})
        if v.get("title"):
            d["title"] = f"{d.get('title', pid)}：{v['title']}"
    stages: dict[str, list[str]] = {}
    finals: dict[str, str] = {}
    if "slots" in d:                  # 链 yaml 只写槽位，步骤顺序由骨架展开
        if "steps" in d:
            raise ValueError(f"pipeline {pid}: slots: 和 steps: 不能同时写")
        sk_path = pdir / f"{SKELETON_ID}.yaml"
        if not sk_path.exists():
            raise FileNotFoundError(f"pipeline {pid} 用了 slots:，但没有骨架 {sk_path}")
        skeleton = load_yaml_cached(sk_path)
        d = {**d, "steps": expand_slots(d, skeleton, pid)}
        stages = expand_stages(d, skeleton, d["steps"])
        finals = expand_finals(skeleton, stages)
    params_raw = d.get("params") or {}
    if not isinstance(params_raw, dict) or any(not isinstance(v, dict) for v in params_raw.values()):
        raise ValueError(f"pipeline {pid} 的 params: 必须是 {{step_id: {{字段: 值}}}}")
    from .decide_names import fold_admit_params
    params_raw = fold_admit_params(params_raw)         # 收尾步新旧名并认（P3a-1）
    p = Pipeline(
        id=d.get("id", pid), title=d.get("title", pid),
        steps=[str(s) for s in d.get("steps", [])],
        selector=d.get("selector") or {}, needs=d.get("needs") or {},
        notes=d.get("notes", ""),
        params={str(k): dict(v) for k, v in params_raw.items()},
        stages=stages, finals=finals, layout=lay,
    )
    p.validate()
    for sid in p.params:
        if sid not in STEPS:
            raise ValueError(f"pipeline {pid} 的 params: 里有未注册的 Step {sid!r}")
    return p


def pipeline_for(book, pid: str | None = None, pipelines_dir: Path | None = None) -> Pipeline:
    """这册书该跑的管线：`pid` 不给按册推（`default_pipeline_id`）；给了 `guji_default` 也按册的版式展开。"""
    return load_pipeline(pid or default_pipeline_id(book, pipelines_dir), pipelines_dir, book=book)


def list_pipelines(pipelines_dir: Path | None = None) -> list[str]:
    """能交给 `load_pipeline` 的引用。写了 `layouts:` 的管线每个版式列一条（`guji_default@grid` …），
    这样按管线遍历步骤（大步表、状态矩阵）不会漏掉别的版式里的步。"""
    d = pipelines_dir or PIPELINES_DIR
    if not d.exists():
        return []
    from .yaml_cache import load_yaml_cached
    out: list[str] = []
    for p in sorted(d.glob("*.yaml")):
        if p.stem.startswith("_"):
            continue
        try:
            lays = (load_yaml_cached(p) or {}).get("layouts")
        except Exception:      # noqa: BLE001 —— 坏 yaml 照列名字，加载时再报
            lays = None
        out.extend(f"{p.stem}@{k}" for k in lays) if lays else out.append(p.stem)
    return out


DEFAULT_PIPELINE_ID = "guji_default"


def default_pipeline_id(book, pipelines_dir: Path | None = None) -> str:
    """这册书走哪条管线，返回能原样交回 `load_pipeline` 的引用（2026-11-28 三链合一）：

    - 册 yaml 显式写了别的 `pipeline:`（不是旧链 id，如测试自造的管线）照它；
    - 其余一律 `guji_default@<版式>`，版式按 `seg_set.layout_of`（`layout:` ＞ 旧 `pipeline:` ＞ seg_set ＞ 书仓 base ＞
      edition ＞ grid）。"""
    from .seg_set import LEGACY_PIPELINES, layout_of
    explicit = getattr(book, "pipeline", None)
    if explicit and explicit not in LEGACY_PIPELINES and "@" not in explicit and explicit != DEFAULT_PIPELINE_ID:
        return explicit
    if explicit and "@" in explicit:
        return explicit
    return f"{DEFAULT_PIPELINE_ID}@{layout_of(book)}"


def base_param_layers(pipeline: Pipeline, book) -> list[tuple[str, dict[str, dict]]]:
    """册配置之下的参数层，低 → 高：管线 yaml `params:`、套书缺省 `books/<套书>/defaults.yaml`。

    2026-11-03 管线重组方案 B 第一期：同一份 Step 代码在不同套书下的缺省参数写在套书目录里，
    不再写在管线 yaml（现有三条管线的 `params:` 已搬空，这一层只为兼容留着）。"""
    from .seg_set import seg_set_for_run, seg_set_params
    ss = seg_set_for_run(book, pipeline.id, getattr(pipeline, "layout", None))
    from .decide_names import fold_admit_params
    sp = fold_admit_params(seg_set_params(ss))         # 收尾步新旧名并认（P3a-1）
    for sid in sp:
        if sid not in STEPS:
            raise ValueError(f"套书 {ss} 的 defaults.yaml params: 里有未注册的 Step {sid!r}")
    return [("管线 yaml", dict(pipeline.params or {})), (f"套书缺省（{ss}）", sp)]


#: 五小步拆分（2026-11-25）前写在 `column_warp:` 下的参数，现在归新 Step：`{旧 Step: {字段: 新 Step}}`。
#: 册配置、套书缺省、管线 yaml、CLI `--params` 里的旧写法继续有效，加载时自动搬到新 Step 名下（不需要改中心库里的册配置）。
LEGACY_PARAM_HOMES: dict[str, dict[str, str]] = {
    "column_warp": {"tight_rule_band": "column_band", "inner_bar_span": "column_band"},
}


#: 出口闸改造（2026-11-25）：刻本链的 `column_gate` 拆成 `column_geometry`（算几何）与 `cut_gate`（判质量），
#: 但现代链仍用 `column_gate`，所以旧 `column_gate:` 的字段**复制**（不搬走）到新 Step 里它们自己有的字段上。
LEGACY_PARAM_COPIES: dict[str, tuple[str, ...]] = {
    "column_gate": ("column_geometry", "cut_gate"),
}


#: 单个字段的复制（整步复制会连同名的别的字段一起带过去）：(旧 Step, 字段) → 还要写到哪些 Step。
FIELD_COPIES: dict[tuple[str, str], tuple[str, ...]] = {
    ("column_gate", "table_cols"): ("border_detect_gate",),     # 半文半表页出 table_grid 要知道表在哪几列（只在 table_grid 开着时用）
}


def rehome_params(layer: dict[str, dict]) -> dict[str, dict]:
    """把一层参数里的旧位置字段搬到新 Step 名下；新位置已写的字段优先。原字典不改。

    收尾步改名（P3a-1，2026-11-28）：`char_decide:` 与 `seed_admit:` 两个键都认，并成现在生效的名字；同层同时写报错。"""
    from .decide_names import fold_admit_params
    layer = fold_admit_params(layer)
    out = {sid: dict(kv) for sid, kv in layer.items()}
    for old, news in LEGACY_PARAM_COPIES.items():
        kv = layer.get(old)
        if not kv:
            continue
        for new in news:
            if new not in STEPS:
                continue
            fields = STEPS[new].spec.params.model_fields if STEPS[new].spec.params else {}
            for f, v in kv.items():
                if f in fields:
                    out.setdefault(new, {}).setdefault(f, v)
    for (old, f), news in FIELD_COPIES.items():
        if f in (layer.get(old) or {}):
            for new in news:
                if new in STEPS:
                    out.setdefault(new, {}).setdefault(f, layer[old][f])
    for old, fields in LEGACY_PARAM_HOMES.items():
        kv = out.get(old)
        if not kv:
            continue
        for f, new in fields.items():
            if f in kv:
                v = kv.pop(f)
                out.setdefault(new, {}).setdefault(f, v)
    return out


def base_params(pipeline: Pipeline, book) -> dict[str, dict]:
    """`base_param_layers` 按字段合并（上层优先；写 `null` = 去掉下层的值）。"""
    merged: dict[str, dict] = {}
    from .retired_params import check_layer
    for name, layer in base_param_layers(pipeline, book):
        for sid, kv in check_layer(rehome_params(layer), name).items():
            tgt = merged.setdefault(sid, {})
            for k, v in kv.items():
                if v is None:
                    tgt.pop(k, None)
                else:
                    tgt[k] = v
    return merged


def resolve_params(pipeline: Pipeline, book, overrides: dict[str, dict] | None = None) -> dict:
    """这册书这条管线各 Step 的参数 `{step_id: 参数对象}`（`Engine` 与不经 Engine 直接建的 `RunContext` 同一份）。

    层（低 → 高）：Step 默认 < 管线 yaml `params:` < 套书缺省（书仓 `code/defaults.yaml`）< 册配置 `params:`
    （写 `null` = 去掉下层的值）< 调用方覆盖 `overrides`（CLI `--params`／控制台表单；写 `null` = 去掉下层的值）。没在任何一层出现的 Step 不进表，
    `RunContext.params_for` 按 Step 默认＋册配置补。"""
    from .unknown_params import check as check_unknown
    check_unknown((base_param_layers(pipeline, book) if pipeline is not None else [])
                  + [("册配置", getattr(book, "params", None) or {}),
                     ("运行覆盖（--params／交单 params）", overrides or {})],
                  str(getattr(book, "id", "")))     # 不认的键停跑（`core/unknown_params.py`）
    merged: dict[str, dict] = base_params(pipeline, book)
    for sid, kv in rehome_params(getattr(book, "params", None) or {}).items():
        if sid not in STEPS:        # 册配置点名了没注册的 Step：同以前 `_with_book_params`，不报错、不生效
            continue
        tgt = merged.setdefault(sid, {})
        for k, v in kv.items():
            if v is None:
                tgt.pop(k, None)
            else:
                tgt[k] = v
    from .retired_params import check_layer
    for sid, override in check_layer(rehome_params(overrides or {}), "运行覆盖（--params／交单 params）").items():
        tgt = merged.setdefault(sid, {})
        for k, v in override.items():
            if v is None:           # 运行覆盖写 null = 去掉下层同名键（回 Step 默认），与册配置层、params_provenance 口径一致
                tgt.pop(k, None)
            else:
                _warn_dict_override_drops(sid, k, tgt.get(k), v)
                tgt[k] = v
    return {sid: STEPS[sid].spec.params(**kv) for sid, kv in merged.items()}


_WARNED_DROPS: set[str] = set()


def _dropped_subkeys(old, new, prefix: str = "") -> list[str]:
    """`new` 整段替换 `old`（两者都是字典）时，`old` 里有、`new` 里没有的子键路径。"""
    if not isinstance(old, dict) or not isinstance(new, dict):
        return []
    out: list[str] = []
    for k, ov in old.items():
        path = f"{prefix}{k}"
        if k not in new:
            out.append(path)
        else:
            out += _dropped_subkeys(ov, new[k], path + ".")
    return out


def _warn_dict_override_drops(sid: str, key: str, old, new) -> None:
    """运行覆盖（`--params`）按字段**整段替换**：字典型字段只写了几个子键，下层（管线 yaml／套书／册配置）
    其余子键会被静默丢掉。12-07 CV4 hou/ci A/B 因此丢了 `glyph_match.sim_model.fuse`、`stages.route/final/shape`，
    臂已不是生产现状，结论作废（CV0 优化清单 12-08 第 5 项）。行为不改（有人本就要整段替换），只在
    stderr 点名丢了哪些子键；要保留就把它们一并写进 `--params`。"""
    lost = _dropped_subkeys(old, new)
    if not lost:
        return
    msg = (f"[params] --params 整段替换了 {sid}.{key}，下层配置里这些子键被丢掉："
           f"{', '.join(f'{sid}.{key}.{p}' for p in lost)}（要保留请一并写进 --params）")
    if msg in _WARNED_DROPS:
        return
    _WARNED_DROPS.add(msg)
    import sys
    print(msg, file=sys.stderr, flush=True)
