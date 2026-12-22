"""第三步识字的收尾 `glyph_analyzer`（2026-11-27，第三步重构；设计见 ai-team《第三步识字重构设计》第四节）。

在本大步各小步（3a `glyph_match`、3b `glyph_near`、3c `glyph_candidate`、3d `cell_traits`、3e `glyph_vis`）都跑完之后跑，把它们汇总成每格一条：

    cands: [{char, p, evidence: {a: {...}, b: {...}, c: {...}, v: {...}}}, …]     按 p（再按 3a 分）降序
    p_map: {cut: …, border: …, residue: …, …}                 其他特征的概率；只放有校准来源的键
    p_src: "near:cnn_small:gong"                               p 从哪来
    traits: {cut: 0.12, border: 0.8, …}                        3d 原始分（未校准；3d 没跑不落盘）
    near: {组: {trigger, methods: {方法名: {method, …, model}}, [p, p_src]}}
                                                               3b 各组各方法这一格的证据原样＋模型版本（3b 没触发不落盘；
                                                               rr_shape 是 {char, why, nn, score, geo}，同第四步 rr_shape.judge）；
                                                               这组出了校准 p 才有 p／p_src。读旧文件用 `FinalRec.near_groups()`
    vis: {group, trigger, status, char, other, conf, why, model, prompt_sha, cache_hit, legacy, img_sha}
                                                               3e 看图大模型（只看图）这一格的结论（3e 没触发不落盘）；
                                                               答出字时那个候选另有 evidence.v = {conf, model, prompt_sha, cache_hit, legacy}

**第三步不判断放不放行**，第四步只读这里的 p 定放行（Sheldon 11-26）。

## 现在（glyph-analyzer/0）能给出 p 的范围

- 3b 触发了、方法带校准表（`calib.json`）的格：组内各字的 p＝方法分按校准表映射（宫官小 CNN 用 5 折留出概率标定）。
  组外的 3a 候选 p 为 None。
- 其余格：候选照 3a 列出，p 全为 None（`p_src` 空）。通用打分器（3a 相似度＋刻例数＋形近等特征 → p，
  字形库留一法标定）是设计里的第 5 期，还没做。
- `p_map` 暂空：3d `cell_traits`（2026-11-28）只出原始分，没有校准来源；3d 跑了时原始分原样放进每格 `traits`
  （{cut, border, residue, stain, merged, blank: 分}，不是概率），等人裁标注标定成 p 再写进 `p_map`。

## 校准表的版本与临时表（2026-11-28，CV3；3b bench `scripts/eval_near.py --fit-calib`）

校准表 `near-calib/1` 可以另写两个键：
- `version`：表的版本号。正式表写了版本时 `p_src`（和 `near[组].p_src`）是 `near:方法:组@版本`；没写（如殿本宫官那份）与之前逐字相同。
- `temporary: true`：**临时表**（按册留出的放行字拟合，金标出来之前先用；Sheldon 11-28 定**只给排序展示、不用于自动放行**）。
  临时表出的 p **不进** `cands[].p`、不进 `p_src`、不进 `near[组].p`，只写 `near[组].p_tmp`（{字: p}）、
  `near[组].p_tmp_src`（`near:方法:组@版本~tmp`）；候选次序不变。第四步读 p 的地方因此看不到它，
  审阅页、控制台要排序展示就读 `p_tmp`。同一组里正式表的方法优先；只有临时表的组才出 `p_tmp`。
  没有临时表的书收尾产物逐字节不变。

## 一格多组（2026-11-28，3b 一格可触发几个组）

- `cands[].evidence.b`：各组各方法给这个字的分，键「方法:组」（键本身带组，不撞）。B3 定稿（11-28）起不再另记 `b.group`／`b.groups`
  （从键的冒号后读得出）；`same_as` 照旧（异体不分的字跟它归的字）。字段定稿见 `doc/3-识字/收尾产物.md`。
- **p 的合并规则（保守）**：每组取第一个出校准 p 的方法（同之前）。**只有一个组出了 p** → 照旧落到候选上，`p_src`＝`near:方法:组`；
  **两个以上组都出了 p** → 候选 p 全为 None、`p_src` 空（各组的 p 各自在组内归一，拼不成这一格的一个分布；谁也不挑，
  第四步按「没有 p」走，既不按 p 放行也不按 p 降审），各组的 p 只留在 `near[组].p`／`near[组].p_src` 里当证据。
- `near`：按组 `{组: {trigger, methods, [p, p_src]}}`（之前是一格一组的 `{group, trigger, methods}`）。

## 3e 看图大模型（2026-11-28，CV3／CV4）

- 3e 这格有 `VisRec` 才写 `vis`（空不落盘）；答出字（hit／asked 且不是「其他」）时那个候选写 `evidence.v`，字不在 cands 里就补一条
  `FinalCand(char, p=None)` 排在最后（同 3c 补候选）。「其他」、弃权、pending、skipped 只在 `vis` 里。
- **不出 p**：大模型的 high／mid／low 没校准；`p`、`p_src`、候选排序一概不因 `vis` 改变。
- 没开 3e 的书：`vis_rec` 为 None，收尾产物与加 3e 之前逐字节相同（`core/code_equiv.py` 登记，测试 `test_glyph_vis` 守着）。

## 3f 外部单字 OCR（2026-12-04，CV3）

- 3f `glyph_ocr` 这格有记录时：已在 cands 里、又在 OCR 前 10 的候选写 `evidence.glyph_ocr = {rank, s}`（OCR 名次、分）；
  OCR 首位不在 cands 里就补一条 `FinalCand(char, p=None)` 排在最后（同 3c 补候选）。
- **不出 p、不改次序**：OCR 分未校准。第四步要用「3a 首位＝OCR 首位」这类一致信号，读 `evidence.glyph_ocr.rank == 1`。
  实页 bench（留出库）上「same 且一致」或「一致且 OCR 分≥0.99」：史記 42 高把握档 21%→31% 错 0、全唐文 053 48%→71% 错 1。
- 没开 3f 的书：`ocr_rec` 为 None，收尾产物逐字节不变。

`enabled: false`＝不跑（2026-12-05 起缺省开）（`StepSpec.enabled_by`）。
"""
from __future__ import annotations

from pydantic import BaseModel, model_serializer

from ..core.spec import StepSpec
from ..core.step import STEPS, RunContext, Step, register_step
from ..hanzi.slices import BASELINE_VARIANT, variant_digest
from ..products.kinds.read import ColumnFinal, FinalCand, FinalRec, PageFinal

MODEL = "glyph-analyzer/1"


class GlyphAnalyzerParams(BaseModel):
    enabled: bool = True
    """开不开收尾（书级）。缺省关。"""
    topk: int = 5
    """3a 候选列几个进 cands。"""
    oog_norm: bool = True
    """连组外一起归一（P4，Sheldon 11-28 定缺省开，书级可写 false 关）：校准表带 `in_rate`（拟合册上真字落在表能分的字里的比例，
    按 3a 首位在不在这些字里分 `r_top`／`r_off` 两档）时，组内各字的 p 乘对应那档，剩下的留给组外的字（不落到任何候选上）。
    表里没有 `in_rate` 时 p 原样（11-28 中心库与 R2 上的校准表都还没有这个键）。"""

    alt_columns: bool = True
    """备选切法列也出汇总（2026-11-29；2026-12-21 起缺省开，Sheldon「开关缺省开」）：用 3a／3b／3c／3d 的备选版合成（前面各步的 `alt_columns` 也都要开，缺一就整列不出备选版，所以四个同步缺省开）。
    上游 row_segment `alt_cut` 缺省关，没有备选列的书开了产物逐位不变；**缺省不进参数指纹，写 false 才进**。"""

    cand_src: bool = True
    """候选来源与库刻例数（2026-12-06，GM3 补候选需求单 R1/R2/R5）：开了每个候选写 `evidence.cand_src`（来源列表，字符串 `lib:名次`、`r5:名次`、
    `ocr:名次`、`carve:<被伴字>`，一个字可以有多个来源）和 `evidence.n_ex`（该字当时在字形库里的刻例数）。**只加证据、不改 p、不改候选次序**；
    `carve` 表名不空时再把「3a 候选／OCR 首位／3c 首位」的刻形伙伴并进 cands（排最后，p 为 None，来源 `carve:…`）。
    2026-12-21 起缺省开（只加证据，不改 p 与次序；`carve` 为空就不并候选）；**缺省不进参数指纹，写 false 才进**。"""
    carve: str = ""
    """`config/carve_pairs/<名>.tsv` 的名字（按书配置，如全唐文）。非空且 `cand_src` 开时才并刻形伙伴；缺省空，只在写了时进参数指纹。"""

    fuse: str | None = None
    """统一概率打分表（`fuse-score/1`，`clustering/fuse_score.py`）的路径：相对路径先找数据目录（随中心库走）再找仓根。
    缺省 None＝不出影子键 `fuse`，**只在写了时进参数指纹**。要 3a 开 `glyph_match.agree`（没有 `agree` 的格不出）。"""
    fuse_sha: str = ""
    """自动填：打分表文件的 sha256 前 16 位（表一换收尾就过期），yaml 里不用写。"""
    fuse_hanzi: str = ""
    """自动填（写了 `fuse` 才填）：打分表按异体族合并时读的那一片库内容的摘要（`hanzi.slices.variant_digest`，单字对的 variant 边）。
    与接入时的基线相同不进参数指纹；库的这一片变了才进、收尾才过期。"""

    def model_post_init(self, _ctx) -> None:
        if self.fuse and not self.fuse_sha:
            from ..clustering.fuse_score import file_sha
            from ..groups.near_methods._base import resolve_dir
            object.__setattr__(self, "fuse_sha", file_sha(resolve_dir(self.fuse)))
        if self.fuse and not self.fuse_hanzi:
            object.__setattr__(self, "fuse_hanzi", variant_digest())

    @model_serializer(mode="wrap")
    def _drop_default(self, handler, info):
        """缺省（开）的 `oog_norm` 不进 dump：没写它的书 `params_hash` 与加字段前逐位相同；只有书级写了 false 才进 dump。
        缺省（关）的 `alt_columns` 同理不进 dump。"""
        d = handler(self)
        if isinstance(d, dict) and self.oog_norm:
            d.pop("oog_norm", None)
        if isinstance(d, dict) and self.alt_columns:
            d.pop("alt_columns", None)
        if isinstance(d, dict) and self.cand_src:
            d.pop("cand_src", None)
        if isinstance(d, dict) and not self.carve:
            d.pop("carve", None)
        if isinstance(d, dict) and not self.fuse:
            d.pop("fuse", None)
            d.pop("fuse_sha", None)
            d.pop("fuse_hanzi", None)
        if isinstance(d, dict) and d.get("fuse_hanzi", "") in ("", BASELINE_VARIANT):
            d.pop("fuse_hanzi", None)
        return d


def match_algo(gp) -> str:
    """3a 用的相似度算法名：覆盖分（elastic）或 CNN（＋融合方式、权重 sha 前 12 位）。"""
    sm = getattr(gp, "sim_model", None)
    if not sm:
        return "elastic"
    from ..clustering.sim_cnn import SimModelConfig
    c = SimModelConfig.from_any(sm)
    sha = str(getattr(gp, "sim_model_sha", "") or "")[:12]
    return f"cnn:{c.path}" + (f"+cov/{c.fuse}" if c.fuse else "") + (f"@{sha}" if sha else "")


def _near_list(near_rec) -> list:
    """`merge_cell` 的 3b 输入：None、一条 NearRec、或这格各组的 [NearRec…] → 按组 id 排的列表。"""
    if near_rec is None:
        return []
    if isinstance(near_rec, (list, tuple)):
        return sorted(near_rec, key=lambda r: r.group)
    return [near_rec]


def merge_cell(match_rec, near_rec, calibrators: dict, topk: int, algo: str, cand_rec=None, cand_k: int = 10,
               traits_rec=None, near_models: dict | None = None, vis_rec=None, oog: bool = True,
               fuse_table=None, ocr_rec=None, cand_src: bool = False, carve_map: dict | None = None,
               lib_counts: dict | None = None) -> FinalRec:
    """一格：3a 记录 ＋（可选）3b、3c、3d 记录 → FinalRec。`calibrators`：{方法全名: 方法对象}（有 `calibrate`）。
    `near_rec`：这格 3b 各组的 [NearRec…]（`PageNear.by_id_all()` 的一项；单条 NearRec 也认）。
    3d `traits_rec` 的原始分原样放进 `traits`（未校准，不进 `p_map`）。3b 各方法的证据原样放进 `near[组].methods[方法名]`，
    `near_models`（3b 产物的 `PageNear.models`）给了就带上 `model`。多组时 p 怎么合见模块头「一格多组」。
    `vis_rec`：这格 3e 的 `VisRec`（没有为 None），见模块头「3e 看图大模型」。
    `oog`：连组外一起归一（参数 `oog_norm`，缺省开），校准表带 `in_rate` 的组 p 乘它。
    `fuse_table`：统一概率打分表（`fuse_score.FuseTable`）；给了且这格 3a 落了对得上的 `agree` 就写影子键 `fuse`，
    `cands[].p`、`p_src`、候选次序一概不因它改变。"""
    cands: dict[str, FinalCand] = {}
    order: list[str] = []
    for c, s in (match_rec.candidates or [])[:topk]:
        c = str(c)
        if c not in cands:
            cands[c] = FinalCand(char=c, evidence={"a": {"sim": round(float(s), 4), "algo": algo}})
            order.append(c)
    if not cands and match_rec.char:
        cands[match_rec.char] = FinalCand(char=match_rec.char,
                                          evidence={"a": {"sim": round(float(match_rec.cov or 0), 4), "algo": algo}})
        order.append(match_rec.char)
    p_src = ""
    if cand_rec is not None and cand_rec.ran:
        # 3c 按图候选：前 cand_k 个并进来（3a 已有的补上证据 c，没有的新增、排在 3a 候选之后）
        for c, s in cand_rec.cands[:cand_k]:
            fc = cands.get(c)
            if fc is None:
                fc = cands[c] = FinalCand(char=c)
                order.append(c)
            ev = {"sim": round(float(s), 4)}
            if c in (cand_rec.fam_of or {}):
                ev["fam_of"] = cand_rec.fam_of[c]
            fc.evidence["c"] = ev
    nrs = _near_list(near_rec)
    group_p: list[tuple[str, str, object, dict]] = []      # 出了校准 p 的组：(组, 方法全名, 方法对象, {字: p})
    group_tmp: dict[str, tuple[str, dict]] = {}            # 只有临时校准表出了 p 的组：组 → (p_tmp_src, {字: p})
    for nr in nrs:
        got = None
        tmp = None
        for mo in nr.methods:
            for c, s in mo.sims.items():
                fc = cands.get(c)
                if fc is None:
                    fc = cands[c] = FinalCand(char=c)
                    order.append(c)
                fc.evidence.setdefault("b", {})[mo.method] = s      # 键「方法:组」本身带组（B3：不另记 group／groups）
            if got is None:
                m = calibrators.get(mo.method)
                ps = m.calibrate(mo.sims) if m is not None else None
                if ps and oog:
                    ps = _oog_scale(m, ps, (match_rec.candidates or [(match_rec.char, None)])[0][0])
                if ps:
                    ver, temporary = calib_tag(m)
                    if not temporary:
                        got = (nr.group, mo.method, m, ps)      # 一组内取第一个出正式 p 的方法（同之前一格一组时）
                    elif tmp is None:
                        tmp = (f"near:{mo.method}@{ver or '?'}~tmp", ps)    # 临时表：只当排序展示的 p_tmp，见模块头
        if got is not None:
            group_p.append(got)
        elif tmp is not None:
            group_tmp[nr.group] = tmp
    # 多组时 p 的合并（保守）：只有一个组出了校准 p 才把 p 落到候选上；两个以上组都出 p（各组 p 各自归一，拼不成一格的分布）
    # → 候选 p 全不给、`p_src` 空，各组的 p 只留在 `near[组].p` 里当证据，第四步按「没有 p」走（不按 p 放行也不按 p 降审）
    if len(group_p) == 1:
        _gid, meth, m, ps = group_p[0]
        p_src = _p_src(meth, m)
        for c, pv in ps.items():
            if c in cands:
                cands[c].p = pv
        # 异体不分（方法的 merge）：异体跟它归的字同 p，但只当证据看，不另算概率
        for a, b in (getattr(m, "merge", None) or {}).items():
            if a in cands and b in ps:
                cands[a].evidence.setdefault("b", {})["same_as"] = b
    vis = _vis_of(vis_rec, cands, order) if vis_rec is not None else {}
    if ocr_rec is not None and getattr(ocr_rec, "ran", False) and ocr_rec.cands:
        _ocr_of(ocr_rec, cands, order)
    if cand_src:
        _cand_src_of(match_rec, cand_rec, ocr_rec, cands, order, topk, cand_k, carve_map or {}, lib_counts or {})
    rank = {c: i for i, c in enumerate(order)}
    # 异体不分的字（same_as）p 记 None：概率只算在它归的字上一次，各候选 p 之和不超过 1
    for fc in cands.values():
        if (fc.evidence.get("b") or {}).get("same_as"):
            fc.p = None
    out = sorted(cands.values(), key=lambda fc: (-(fc.p if fc.p is not None else -1.0), rank[fc.char]))
    traits = dict(traits_rec.scores) if traits_rec is not None else {}
    near: dict = {}
    gp = {g: (_p_src(meth, m), ps) for g, meth, m, ps in group_p}
    for nr in nrs:
        meth = {}
        for mo in nr.methods:
            name = mo.method.split(":", 1)[0]
            rec = {"method": name, **mo.evidence}
            if near_models and mo.method in near_models:
                rec["model"] = near_models[mo.method]
            meth[name] = rec
        near[nr.group] = {"trigger": nr.trigger, "methods": meth}
        if nr.group in gp:
            near[nr.group]["p"] = dict(gp[nr.group][1])
            near[nr.group]["p_src"] = gp[nr.group][0]
        elif nr.group in group_tmp:
            near[nr.group]["p_tmp"] = dict(group_tmp[nr.group][1])
            near[nr.group]["p_tmp_src"] = group_tmp[nr.group][0]
    fuse: dict = {}
    if fuse_table is not None:
        from ..clustering.fuse_score import is_variant, score
        fuse = score(match_rec.candidates or [], getattr(match_rec, "agree", None), fuse_table, is_variant) or {}
    return FinalRec(id=match_rec.id, slot=match_rec.slot, sub=match_rec.sub, cands=out, p_src=p_src, traits=traits,
                    near=near, vis=vis, fuse=fuse)


def _oog_scale(m, ps: dict, top: str | None = None) -> dict:
    """校准表的 `in_rate` → 各字 p 乘它；没有就原样。`in_rate` 带 `r_top`／`r_off` 时按 3a 候选首位 `top`
    在不在这张表能分的字（`ps` 的键）里挑一档，否则用总比例 `r`（也认直接写一个数）。"""
    cal = getattr(m, "calib", None)
    ir = cal.get("in_rate") if isinstance(cal, dict) else None
    if isinstance(ir, dict):
        k = "r_top" if top is not None and top in ps else "r_off"
        r = ir.get(k) if isinstance(ir.get(k), (int, float)) else ir.get("r")
    else:
        r = ir
    if not isinstance(r, (int, float)) or not 0 < r <= 1:
        return ps
    return {c: round(float(v) * float(r), 6) for c, v in ps.items()}


def calib_tag(m) -> tuple[str | None, bool]:
    """方法带的校准表 → (版本号 `version`, 是不是临时表 `temporary`)；没有表或没写这两个键 → (None, False)。"""
    cal = getattr(m, "calib", None)
    if not isinstance(cal, dict):
        return None, False
    v = cal.get("version")
    return (None if v is None else str(v)), bool(cal.get("temporary"))


def _p_src(meth: str, m) -> str:
    """正式 p 的来源：`near:方法:组`，校准表写了 `version` 时再接 `@版本`（没写版本的表与之前逐字相同）。"""
    ver, _tmp = calib_tag(m)
    return f"near:{meth}" + (f"@{ver}" if ver else "")


def _cand_src_of(match_rec, cand_rec, ocr_rec, cands: dict, order: list, topk: int, cand_k: int,
                 carve_map: dict, lib_counts: dict) -> None:
    """`evidence.cand_src`／`evidence.n_ex`，并（给了 carve_map 时）并入刻形伙伴。只加证据与排在最后的补充候选，不动已有候选的 p 与次序。
    伙伴只取这三路的字：3a 候选、OCR 首位、3c 首位（不取 3c 前 10 全部，免得候选膨胀）。"""
    src: dict[str, list[str]] = {}
    for i, (c, _s) in enumerate((match_rec.candidates or [])[:topk]):
        src.setdefault(str(c), []).append(f"lib:{i + 1}")
    seeds = [str(c) for c, _ in (match_rec.candidates or [])[:topk]]
    if cand_rec is not None and cand_rec.ran:
        for i, (c, _s) in enumerate(cand_rec.cands[:cand_k]):
            src.setdefault(str(c), []).append(f"r5:{i + 1}")
        if cand_rec.cands:
            seeds.append(str(cand_rec.cands[0][0]))
    if ocr_rec is not None and getattr(ocr_rec, "ran", False) and ocr_rec.cands:
        for i, (c, _s) in enumerate(ocr_rec.cands[:cand_k]):
            src.setdefault(str(c), []).append(f"ocr:{i + 1}")
        seeds.append(str(ocr_rec.cands[0][0]))
    for c in dict.fromkeys(seeds):
        for q in sorted(carve_map.get(c, ())):
            src.setdefault(q, []).append(f"carve:{c}")
            if q not in cands:
                cands[q] = FinalCand(char=q)
                order.append(q)
    for c, fc in cands.items():
        fc.evidence["cand_src"] = src.get(c, [])
        if lib_counts:
            fc.evidence["n_ex"] = int(lib_counts.get(c, 0))


def _ocr_of(o, cands: dict, order: list, k: int = 10) -> None:
    """3f 一格 → cands 里在 OCR 前 k 的候选写 `evidence.glyph_ocr`；OCR 首位不在 cands 里就补一条（p 为 None）。"""
    top = str(o.cands[0][0])
    if top not in cands:
        cands[top] = FinalCand(char=top)
        order.append(top)
    for i, (c, s) in enumerate(o.cands[:k]):
        fc = cands.get(str(c))
        if fc is not None:
            fc.evidence["glyph_ocr"] = {"rank": i + 1, "s": round(float(s), 4)}


def _vis_of(v, cands: dict, order: list) -> dict:
    """3e 一格 → `FinalRec.vis`；答出字时给那个候选写 `evidence.v`（不在 cands 里就补一条，p 为 None）。"""
    out = {"group": v.group, "trigger": list(v.trigger), "status": v.status, "char": v.char, "other": v.other,
           "conf": v.conf, "why": v.why, "model": v.model, "prompt_sha": v.prompt_sha, "cache_hit": v.cache_hit,
           "legacy": v.legacy, "img_sha": v.img_sha}
    if v.groups:
        out["groups"] = list(v.groups)
    if v.char and v.status in ("hit", "asked"):
        fc = cands.get(v.char)
        if fc is None:
            fc = cands[v.char] = FinalCand(char=v.char)
            order.append(v.char)
        fc.evidence["v"] = {"conf": v.conf, "model": v.model, "prompt_sha": v.prompt_sha, "cache_hit": v.cache_hit,
                            "legacy": v.legacy}
    return out


_LIB_COUNTS: dict = {}


def _lib_counts(gp) -> dict:
    """字形库（3a 用的那份，同 edition）里各字的刻例数，按 (库路径, 库指纹) 进程级缓存。"""
    import collections
    import sqlite3
    k = (str(gp.db_path), str(getattr(gp, "db_fingerprint", "")), getattr(gp, "edition", None))
    if k not in _LIB_COUNTS:
        _LIB_COUNTS.clear()
        cnt: collections.Counter = collections.Counter()
        ed = getattr(gp, "edition", None)
        sql = "SELECT g.char, COUNT(*) FROM exemplars e JOIN glyphs g ON g.glyph_id = e.glyph_id"   # 口径同 glyph_match.live_exemplars
        try:   # 没有字形库（样本库、测试夹具）：缺省开的 cand_src 不拦路，只是不写 n_ex
            with sqlite3.connect(f"file:{gp.db_path}?mode=ro", uri=True) as c:
                for ch, n in c.execute(sql + (" WHERE g.edition_tag = ? GROUP BY g.char" if ed else " GROUP BY g.char"),
                                       (ed,) if ed else ()):
                    cnt[str(ch)] += int(n)
        except sqlite3.Error:
            cnt.clear()
        _LIB_COUNTS[k] = dict(cnt)
    return _LIB_COUNTS[k]


@register_step
class GlyphAnalyzerStep(Step):
    spec = StepSpec(
        id="glyph_analyzer", title="3 识字收尾（汇总）", version="0.3", unit="cell",
        consumes=("glyph_match",), produces=("glyph_analyzer",),
        optional_consumes=("glyph_near", "glyph_candidate", "cell_traits", "glyph_vis", "glyph_ocr"),
        params=GlyphAnalyzerParams,
        code_deps=("open_guji_cv.groups.near_methods", "open_guji_cv.groups.near_methods._base", "open_guji_cv.groups.near_methods.cnn_small", "open_guji_cv.groups.near_methods.rr_shape", "open_guji_cv.groups.near_methods.wu_shape", "open_guji_cv.groups.near_methods.hou_shape", "open_guji_cv.groups.near_methods.part_shape", "open_guji_cv.groups.near_methods.pair_shape", "open_guji_cv.groups.near_methods.book_knn", "open_guji_cv.groups.near_methods.near_knn", "open_guji_cv.groups.near_methods.stroke_veto", "open_guji_cv.groups.near_methods.flow_shape", "open_guji_cv.groups.near_methods.pair_clf", "open_guji_cv.groups.near_methods.group_disc", "open_guji_cv.groups.near_methods.family_clf", "open_guji_cv.groups.near_methods.flow_solver", "open_guji_cv.clustering.sim_cnn", "open_guji_cv.clustering.fuse_score", "open_guji_cv.groups.release_gate"),
        enabled_by="enabled",
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: GlyphAnalyzerParams = ctx.params_for(self)  # type: ignore[assignment]
        match = ctx.product("glyph_match", page)
        try:
            near = ctx.product("glyph_near", page)
        except Exception:  # noqa: BLE001 —— 可选上游：3b 没开或没跑就当没有这一路
            near = None
        near_by = near.by_id_all() if near is not None else {}
        try:
            cand = ctx.product("glyph_candidate", page)
        except Exception:  # noqa: BLE001 —— 可选上游：3c 没开或没跑就当没有这一路
            cand = None
        cand_by = cand.by_id() if cand is not None else {}
        try:
            traits = ctx.product("cell_traits", page)
        except Exception:  # noqa: BLE001 —— 可选上游：3d 没开或没跑就当没有这一路
            traits = None
        traits_by = traits.by_id() if traits is not None else {}
        try:
            vis = ctx.product("glyph_vis", page)
        except Exception:  # noqa: BLE001 —— 可选上游：3e 没开或没跑就当没有这一路
            vis = None
        vis_by = vis.by_id() if vis is not None else {}
        try:
            ocr = ctx.product("glyph_ocr", page)
        except Exception:  # noqa: BLE001 —— 可选上游：3f 没开或没跑就当没有这一路
            ocr = None
        ocr_by = ocr.by_id() if ocr is not None else {}

        calibrators: dict[str, object] = {}
        if near_by or (near is not None and near.alt_columns):
            from ..groups.near_methods import load_method
            np_ = ctx.params_for(STEPS["glyph_near"])
            for gid, spec in (getattr(np_, "groups", None) or {}).items():
                for name, mdir in ((spec or {}).get("methods") or {}).items():
                    calibrators[f"{name}:{gid}"] = load_method(name, mdir)
        algo = match_algo(ctx.params_for(STEPS["glyph_match"]))
        ftab = None
        if p.fuse:
            from ..clustering.fuse_score import load_table
            from ..groups.near_methods._base import resolve_dir
            ftab = load_table(resolve_dir(p.fuse))

        carve_map = None
        lib_counts = None
        if p.cand_src:
            from ..groups.release_gate import carve_pairs
            carve_map = carve_pairs(p.carve)
            lib_counts = _lib_counts(ctx.params_for(STEPS["glyph_match"]))
        cols = [ColumnFinal(col=cm.col, chars=[merge_cell(r, near_by.get(r.id), calibrators, p.topk, algo, cand_by.get(r.id),
                                                          cand_src=p.cand_src, carve_map=carve_map, lib_counts=lib_counts,
                                                          traits_rec=traits_by.get(r.id),
                                                          near_models=near.models if near is not None else None,
                                                          vis_rec=vis_by.get(r.id), oog=p.oog_norm, fuse_table=ftab,
                                                          ocr_rec=ocr_by.get(r.id))
                                               for r in cm.chars])
                for cm in match.columns]
        alt = self._alt_cols(ctx, p, match, near, cand, traits, calibrators, algo, ftab) if (p.alt_columns and match.alt_columns) else []
        return {"glyph_analyzer": PageFinal(page=page, model=MODEL, columns=cols, alt_columns=alt, alt_ran=bool(alt))}

    @staticmethod
    def _alt_cols(ctx, p, match, near, cand, traits, calibrators, algo, ftab=None) -> list:
        """备选列：3a／3b／3c／3d 都取备选版（`with_alt`）再 `merge_cell`，不混主切法同 id 记录。
        前面各步有产物（开着）的，它们自己的 `alt_columns` 参数也必须开，缺一就整页不出备选版（不退回读主切法）。
        3e 看图没有备选版（同号 id 的 vis 是主切法的），备选格不带 vis。"""
        for step_id, prod in (("glyph_near", near), ("glyph_candidate", cand), ("cell_traits", traits)):
            if prod is not None and not getattr(ctx.params_for(STEPS[step_id]), "alt_columns", False):
                return []
        from ..products.alt_id import alt_groups, carry_alt_id
        out = []
        for aid, grp in alt_groups(match.alt_columns):               # 一列多份备选（`alt_k`）：每份各合一遍，各步都取同一份
            acols = {c.col for c in grp}
            m_a = match.with_alt(acols, aid)
            near_by = near.with_alt(acols, aid).by_id_all() if near is not None else {}
            cand_by = cand.with_alt(acols, aid).by_id() if cand is not None else {}
            traits_by = traits.with_alt(acols, aid).by_id() if traits is not None else {}
            got = []
            for cm in m_a.columns:
                if cm.col not in acols:
                    continue
                got.append(ColumnFinal(col=cm.col, chars=[
                    merge_cell(r, near_by.get(r.id), calibrators, p.topk, algo, cand_by.get(r.id),
                               traits_rec=traits_by.get(r.id), near_models=near.models if near is not None else None,
                               vis_rec=None, oog=p.oog_norm, fuse_table=ftab)
                    for r in cm.chars]))
            out += carry_alt_id(got, grp)
        return out
