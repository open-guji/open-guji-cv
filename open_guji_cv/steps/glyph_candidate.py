"""3c 按图给候选 `glyph_candidate`（2026-11-27，第三步重构；CV3，规格见 Claude Doc「候选字线：待审格格式、3c／4b 接口与 benchmark」第三节）。

只看字块图：把字块图过 r5 向量网络，对**全字表**（EmbPack 约 10.2 万字、含扩 B 以后）的字体模板向量取余弦，
取前 `topk` 个。**不看上下文、不判放行、不改别的小步的结果**；分怎么变成 p、怎么和 3a／3b 合，归收尾 `glyph_analyzer`。

## 为什么这样做

测试集 `char-candidates` 的基线（2026-11-27，甲层难格 5,342）：现行 3b `rare_candidates` 首位 54.7%／前 10 87.8%，
r5 向量单路全字表 76.9%／95.6%；扩 B 以后的字 3b 首位只有 1.5%（升级档在多数格不触发），全字表单路 16.2%／前 10 76.7%。
所以去掉分类头与 RRF 融合、不再分基集与升级档，一律对全字表。试过的负结果：CSLS 式去枢纽性校正全线更差（首位 −1 点、前 10 −1 点）。

## 异体族展开

取首位 5 个字的异体族成员（`hanzi.db.family`），按它们自己的图像余弦排好，插在前 10 之后、其余之前，总数仍是 `topk`。
扩 B 以后的字前 30 命中 80.1%→93.5%、前 50 88.9%→95.2%，其他层不降；`fam_of` 记并入关系，供收尾只当证据看。

## 并进 3f 外部 OCR 候选（`ocr_fuse`，2026-12-04）

`ocr_fuse` > 0 且 3f `glyph_ocr` 有这格时，3c 候选并上 OCR 前 20 个字（补进来的字取它对全字表的真余弦），
按「余弦＋ocr_fuse·ln(OCR 分)」重排（`uni_ocr.fuse`）；产物里的分仍是 r5 余弦，只改次序、补字。
char-candidates 实测 λ=0.01：首位 72.9→78.4、前 10 94.1→96.6、前 50 97.3→97.8（ai-team 部首目录 README 第二十二节）。
缺省 0＝不并，**只在大于 0 时进参数指纹**，没开的书产物逐字节不变。

## 缺省关

`enabled: false`（缺省）＝不跑（`StepSpec.enabled_by`），各书产物不受影响；打开后产物进收尾的 `evidence.c`。
"""
from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel, model_serializer

from ..core.spec import StepSpec
from ..hanzi.slices import BASELINE_FAMILY, family_digest
from ..core.step import STEPS, RunContext, Step, register_step
from ..products.kinds.chars import CharRec, PageChars
from ..products.kinds.read import CandRec, ColumnCand, PageCand

_PACK: dict = {}


class GlyphCandidateParams(BaseModel):
    _DROP_IF_TRUE: ClassVar[tuple[str, ...]] = ()
    enabled: bool = True
    """开不开全格 3c（书级）。缺省开（2026-12-16 Sheldon 定：所有书都跑 3c）；**2026-12-23 起实际生效值由 `route_3c` 推出**：
    analyzer 开且 read_3c 关的书（绝大多数）走按需 3c，这里写什么都当退役键，全格不跑。"""
    topk: int = 50
    """每格留几个候选（含并进来的异体族成员）。"""
    fam_top: int = 5
    """取图像前几名的异体族并进来；0＝不展开。"""
    fam_after: int = 10
    """异体族成员插在图像前几名之后。"""
    model: str = ""
    """向量模型与字表包的版本，**自动填**（`model_version`），yaml 里不用写；进参数指纹。"""
    ocr_fuse: float = 0.0
    """并进 3f `glyph_ocr` 候选重排的权重 λ（见模块头）；0＝不并。**只在大于 0 时进参数指纹**。"""
    font_rerank: str = ""
    """前 `font_rerank_k` 名按「逐字体取最大」重排（2026-12-15）：缺省空＝不重排；`max`＝每字对 8 个字体档各算余弦、取最大。
    全唐文金标 1,838 格：首位 69.0→83.9、前 3 88.1→96.1、前 10 持平（均值向量会把渲染规整的标准字排前，扩 B 以后的异体首位只有 3%）；
    **史記不增反略降**（71.5→70.4），所以按书开、不进全局缺省。前 K 名内每字的分取 max(自己的 r5 余弦, 逐字体最大分)，
    输出按这个分降序——次序与分一致，下游（出卡再按分排）不会把重排抵消（v0.11.9 起；v0.11.8 是排位置换＋还原各字原余弦，分在前 K 内不单调）。
    **只在非空时进参数指纹**。"""
    font_rerank_k: int = 60
    """重排前几名（只在 font_rerank 非空时有意义、才进指纹）。v0.11.9 起缺省 60（原 30 会漏掉原排序 27–60 名的正确字；全唐文 300 格金标 前3 +0.6、前10 +0.7，100 不比 60 好）。"""
    font_rerank_fonts: str = ""
    """参与取最大的字体，逗号分隔的字体文件名前缀（`FONT_ORDER` 里的 iming／jigmo／kangxi／genmin）；空＝全部。
    康熙体（TypeLand）是商业字体、授权待定，书层可在此去掉。只在 font_rerank 非空时进指纹。"""
    font_rerank_keep_top1: bool = False
    """（2026-12-24）`font_rerank` 开着时原首位不动，只重排其余：重排前 3a 前的 r5 余弦首位那个字仍排第 1，其余前 k 名按
    逐字体最大分重排，且分不超过原首位的原分（不抬高首位的分）。缺省关；**只在 font_rerank 非空且本键为真时进参数指纹**。
    史記 02 离线估计：整体重排 @1 −1.1pt，保首位后 @1 回到原样、@10 保住约 2/3 以上；精确数见 bench。"""
    hanzi: str = ""
    """异体族展开读的那一片库内容的摘要（`hanzi.slices.family_digest`），**自动填**（开着才填），yaml 里不用写；
    与接入时的基线相同就不进参数指纹（已有产物逐位不变），库的这一片变了才进、产物才过期。"""

    @model_serializer(mode="wrap")
    def _drop_default(self, handler):
        d = handler(self)
        for k in self._DROP_IF_TRUE:   # 子类（3c 按需 glyph_candidate_late）自带的「缺省真不进指纹」键
            if isinstance(d, dict) and d.get(k):
                d.pop(k, None)
        if isinstance(d, dict) and not d.get("ocr_fuse"):
            d.pop("ocr_fuse", None)
        if isinstance(d, dict) and not d.get("font_rerank"):
            for k in ("font_rerank", "font_rerank_k", "font_rerank_fonts", "font_rerank_keep_top1"):
                d.pop(k, None)
        if isinstance(d, dict) and not d.get("font_rerank_keep_top1"):
            d.pop("font_rerank_keep_top1", None)
        if isinstance(d, dict) and d.get("hanzi", "") in ("", BASELINE_FAMILY):
            d.pop("hanzi", None)
        return d

    def model_post_init(self, _ctx) -> None:
        if self.enabled and not self.model:
            object.__setattr__(self, "model", model_version())
        if self.enabled and self.fam_top > 0 and not self.hanzi:
            object.__setattr__(self, "hanzi", family_digest())


_READ_3C_STEPS = ("align_ref", "context_decide", "char_decide")


def route_3c(ctx) -> str:
    """本书 3c 走哪条路（2026-12-23 转正，CV4 定的三条，按顺序判；不另设书层开关）：
    1. `glyph_analyzer` 关着 → "keep"：不跑按需 3c，全格 `glyph_candidate` 照书配置（维持现状，史記／殿本／四庫總目这类 141 册）；
    2. 任一读口 `read_3c` 开着（脉经 2–6）→ "full"：全格 3c，不跑按需；
    3. 其余 → "late"：按需 3c（`glyph_candidate_late`＋`glyph_final`），全格不跑，书配置里旧的 `glyph_candidate.enabled` 当退役键处理
       （写了 true 也不再跑全格；`font_rerank`、`ocr_fuse` 等算法键由按需步骤原样沿用）。"""
    if not getattr(ctx.params_for(STEPS["glyph_analyzer"]), "enabled", True):
        return "keep"
    if any(bool(getattr(ctx.params_for(STEPS[sid]), "read_3c", False)) for sid in _READ_3C_STEPS if sid in STEPS):
        return "full"
    return "late"


def model_version() -> str:
    from ..clustering.cnn_candidates import fingerprint
    from ..clustering.emb_pack import current_spec, find
    m = find(current_spec())
    return f"r5@{fingerprint()[:8]}+{m['version'] if m else 'nopack'}"


def _load():
    """进程级缓存：(CnnCandidates, 归一化模板矩阵 float32, 字表, 字→行号, 族查询函数)。"""
    if not _PACK:
        import numpy as np

        from ..clustering.cnn_candidates import shared
        from ..clustering.emb_pack import load_current
        from ..hanzi.db import shared as hanzi
        cnn = shared()
        pack = load_current(download=True)
        if not cnn.available or pack is None:
            raise RuntimeError("3c glyph_candidate：r5 权重或全字表向量包不可用（guji cache pull-rare-index）")
        m = pack.mat.astype(np.float32)
        m /= (np.linalg.norm(m, axis=1, keepdims=True) + 1e-9)
        hz = hanzi()
        fam_cache: dict = {}

        def family(c: str) -> list[str]:
            if c not in fam_cache:
                try:
                    fam_cache[c] = list(hz.family(c).keys())
                except Exception:  # noqa: BLE001 —— 族查不到就当没有，不拖累候选
                    fam_cache[c] = []
            return fam_cache[c]

        _PACK.update(cnn=cnn, mat=m, chars=pack.chars, index=pack.index, family=family)
    return _PACK


_FONT_EMB: dict = {}
_DISK: dict = {}


def _disk_cache(L: dict, files: list[str]):
    """逐字体向量的落盘缓存（2026-12-24，CV3；史記 02 的 126 张待审卡重排出卡多花约 8 倍，主要是每卡现渲染前 60 名的逐字体向量）。
    按字存（字＋字体档清单为键）的 sqlite，一个指纹一个文件：指纹＝r5 权重内容指纹＋字体文件（名＋大小＋头尾各 64KB 的 sha1）＋渲染代码
    （`clustering/synth.py` 源码 sha1，含字号等参数）＋torch 版本＋设备类型。换模型／字体／渲染代码自动换文件（旧文件不读）。
    向量按 float32 原字节存，命中与现算**逐位相同**。缓存只是加速：任何出错（只读盘、锁超时）都退回现算，不影响结果。
    位置：`cache_root()/font_emb/`（`GUJI_CACHE_DIR` 可改）；`GUJI_FONT_EMB_CACHE=0` 关闭。"""
    import os
    if os.environ.get("GUJI_FONT_EMB_CACHE", "1") == "0":
        return None
    key = tuple(files)
    if key in _DISK:
        return _DISK[key]
    db = None
    try:
        import hashlib
        import inspect
        import sqlite3

        import torch

        from ..clustering import synth
        from ..clustering.cnn_candidates import fingerprint
        from ..core.workspace import cache_root
        h = hashlib.sha1()
        h.update(fingerprint().encode())
        for f in files:
            st = os.stat(f)
            with open(f, "rb") as fh:
                head = fh.read(65536)
                fh.seek(max(0, st.st_size - 65536))
                tail = fh.read(65536)
            h.update(f"{os.path.basename(f)}:{st.st_size}".encode() + hashlib.sha1(head).digest() + hashlib.sha1(tail).digest())
        h.update(hashlib.sha1(inspect.getsource(synth).encode()).digest())
        h.update(f"{torch.__version__}:{L['cnn']._dev}".encode())
        d = cache_root() / "font_emb"
        d.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(d / f"{h.hexdigest()[:16]}.sqlite"), timeout=30)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS emb (ch TEXT PRIMARY KEY, n INTEGER NOT NULL, v BLOB NOT NULL)")
        db.commit()
    except Exception:  # noqa: BLE001 —— 不能落盘就只用进程内缓存
        db = None
    _DISK[key] = db
    return db


def _char_font_embs(L: dict, ch: str, files: list[str]):
    """一个字在各字体档下的单位化向量 (n, 256)；进程内缓存＋落盘缓存（`_disk_cache`），字体渲染不出的档跳过。"""
    import numpy as np
    key = (ch, tuple(files))
    v = _FONT_EMB.get(key)
    if v is not None:
        return v
    db = _disk_cache(L, files)
    if db is not None:
        try:
            row = db.execute("SELECT n, v FROM emb WHERE ch=?", (ch,)).fetchone()
            if row is not None:
                v = np.frombuffer(row[1], np.float32).reshape(row[0], 256).copy()
                _FONT_EMB[key] = v
                return v
        except Exception:  # noqa: BLE001
            pass
    import torch
    from ..clustering.synth import render_char
    ims = []
    for fp in files:
        try:
            im = render_char(ch, fp, size=64)
        except Exception:  # noqa: BLE001 —— 这个字体没这个字：跳过
            continue
        if im is not None and im.any():
            ims.append(im.astype(np.uint8))
    if ims:
        net, dev = L["cnn"]._net, L["cnn"]._dev
        with torch.no_grad():
            x = torch.tensor(np.stack(ims)[:, None].astype(np.float32), device=dev)
            e, _, _ = net(x)
            v = (e / (e.norm(dim=1, keepdim=True) + 1e-9)).cpu().numpy()
    else:
        v = np.zeros((0, 256), np.float32)
    _FONT_EMB[key] = v
    if db is not None:
        try:
            db.execute("INSERT OR IGNORE INTO emb VALUES (?,?,?)", (ch, int(v.shape[0]), np.ascontiguousarray(v, np.float32).tobytes()))
            db.commit()
        except Exception:  # noqa: BLE001
            pass
    return v


def font_files(spec: str) -> list[str]:
    """`font_rerank_fonts`（逗号分隔文件名前缀，空＝全部）→ 字体文件清单。"""
    from ..clustering.font_candidates import _font_files
    fs = _font_files()
    keep = [t.strip().lower() for t in spec.split(",") if t.strip()]
    if keep:
        import os
        fs = [f for f in fs if any(os.path.basename(f).lower().startswith(t) or os.path.basename(os.path.dirname(f)).lower().startswith(t) for t in keep)]
    return fs


def font_rerank_sims(L: dict, q, s, k: int, files: list[str], keep_top1: bool = False):
    """前 k 名的分换成 max(自己的 r5 余弦, 逐字体最大余弦)，其余位置不动；返回新的 sims 向量。

    `rank_cell` 照旧按 sims 排序、族展开读各字 sims，所以输出的次序与分一致（下游再按分排也不变）。纯函数部分见 `overlay_head`。
    """
    import numpy as np
    n = min(k, len(s))
    top = np.argpartition(-s, n - 1)[:n] if len(s) > n else np.arange(len(s))
    top = top[np.argsort(-s[top])]
    m = np.full(len(top), -1.0, np.float32)
    for i, j in enumerate(top):
        v = _char_font_embs(L, L["chars"][int(j)], files)
        if len(v):
            m[i] = float((v @ q).max())
    return overlay_head(s, top, m, keep_top1)


def overlay_head(s, top, m, keep_top1: bool = False):
    """`top`（行号）里每字的分取 max(s, m)；m=-1（该字没有任何字体渲染）时等于原分；其余位置不动。

    `keep_top1`：`top` 已按原分降序，`top[0]` 是原首位，保持它排第 1 且分不变；其余前 k 名里分超过「原首位原分 − 1e-6」的，
    按重排后的次序压到略低于它（每名再低 1e-7），次序不变。"""
    import numpy as np
    out = np.array(s, copy=True)
    out[top] = np.maximum(out[top], np.asarray(m, out.dtype))
    if keep_top1 and len(top) > 1:
        j0, rest = top[0], np.asarray(top[1:])
        cap = out.dtype.type(s[j0] - 1e-6)
        out[j0] = s[j0]
        over = rest[out[rest] > cap]
        if len(over):
            for r, j in enumerate(over[np.argsort(-out[over], kind="stable")]):
                out[j] = cap - out.dtype.type(1e-7) * r
    return out


def rank_cell(sims, chars: list[str], index: dict, family, topk: int = 50, fam_top: int = 5,
              fam_after: int = 10) -> tuple[list[list], dict[str, str]]:
    """一格的余弦向量 sims（对 chars 逐字）→ (候选 [[字, 分]…], fam_of)。纯函数，测试直接调。"""
    import numpy as np
    n = min(len(sims), max(topk * 4, 200))
    top = np.argpartition(-sims, n - 1)[:n] if len(sims) > n else np.arange(len(sims))
    top = top[np.argsort(-sims[top])]
    base = [(chars[j], float(sims[j])) for j in top]
    head = base[:fam_after]
    seen = {c for c, _ in head}
    fam_of: dict[str, str] = {}
    fam_members: list[tuple[str, float]] = []
    for c, _ in base[:fam_top]:
        for m in family(c):
            if m in seen:
                continue
            j = index.get(m)
            if j is None:
                continue
            seen.add(m)
            fam_members.append((m, float(sims[j])))
            fam_of[m] = c
    fam_members.sort(key=lambda t: -t[1])
    rest = [(c, s) for c, s in base[fam_after:] if c not in seen]
    out = (head + fam_members + rest)[:topk]
    keep = {c for c, _ in out}
    return [[c, round(s, 4)] for c, s in out], {k: v for k, v in fam_of.items() if k in keep}


@register_step
class GlyphCandidateStep(Step):
    spec = StepSpec(
        id="glyph_candidate", title="3c 按图候选", version="0.1", unit="cell",
        consumes=("char_index", "char_patch"), produces=("glyph_candidate",),
        optional_consumes=("glyph_ocr",),
        params=GlyphCandidateParams,
        needs=("model",),
        code_deps=("open_guji_cv.clustering.cnn_candidates", "open_guji_cv.clustering.emb_pack",
                   "open_guji_cv.clustering.normalize", "open_guji_cv.clustering.bar_rules", "open_guji_cv.hanzi.db", "open_guji_cv.clustering.uni_ocr",
                   "open_guji_cv.clustering.font_candidates", "open_guji_cv.clustering.synth"),
        enabled_by="enabled",
    )

    def route(self, ctx) -> str:
        return route_3c(ctx)

    def book_params(self, p, ctx):
        """`enabled` 按 `route_3c` 定：late 路一律关全格；full 路开全格；keep 路不动。"""
        route = route_3c(ctx)
        on = {"late": False, "full": True}.get(route, p.enabled)
        if p.enabled == on:
            return p
        upd: dict = {"enabled": on}
        if on:
            upd["model"] = p.model or model_version()
            if p.fam_top > 0:
                upd["hanzi"] = p.hanzi or family_digest()
        return p.model_copy(update=upd)

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: GlyphCandidateParams = ctx.params_for(self)  # type: ignore[assignment]
        chars: PageChars = ctx.product("char_index", page)
        ocr_by: dict = {}
        if p.ocr_fuse > 0:
            try:
                ocr_by = ctx.product("glyph_ocr", page).by_id()
            except Exception:  # noqa: BLE001 —— 可选上游：3f 没开或没跑就不并
                ocr_by = {}
        cols = self._cands(ctx, p, chars.columns, ocr_by)
        # 备选列与主切法同号同 id，字块键带备选标记（`CharRec.patch_key`）；单独一遍，不进主切法那批
        ran = bool(chars.alt_columns)
        alt: list = []
        if ran:
            from ..products.alt_id import alt_groups, carry_alt_id
            for _aid, grp in alt_groups(chars.alt_columns):        # 一列多份备选（`alt_k`）：每份各一遍
                alt += carry_alt_id(self._cands(ctx, p, grp), grp)
        return {"glyph_candidate": PageCand(page=page, model=p.model, columns=cols, alt_columns=alt, alt_ran=ran)}

    def _cands(self, ctx: RunContext, p: GlyphCandidateParams, columns, ocr_by: dict | None = None) -> list[ColumnCand]:
        import numpy as np

        from ..clustering.normalize import normalize_patch
        queue: list[tuple[int, CharRec]] = []
        imgs: list = []
        col_recs: dict[int, list[CandRec]] = {}
        for cc in columns:
            if not cc.ok:
                continue
            col_recs[cc.col] = []
            for r in cc.chars:
                if r.cell_type != "char" or not r.patch_key:
                    continue
                try:
                    imgs.append(normalize_patch(ctx.image("char_patch", r.patch_key)))
                except Exception:  # noqa: BLE001 —— 单格图读不出：留一条 ran=False，不拖累整页
                    col_recs[cc.col].append(CandRec(id=r.id, slot=r.slot, sub=r.sub, ran=False))
                    continue
                queue.append((cc.col, r))
        if imgs:
            L = _load()
            q = L["cnn"].embed(imgs)
            sims = q @ L["mat"].T
            files = font_files(p.font_rerank_fonts) if p.font_rerank == "max" else []
            for qi, ((col, r), s) in enumerate(zip(queue, sims)):
                s = np.asarray(s)
                s_rank = font_rerank_sims(L, q[qi], s, p.font_rerank_k, files, p.font_rerank_keep_top1) if files else s
                cands, fam_of = rank_cell(s_rank, L["chars"], L["index"], L["family"],
                                          p.topk, p.fam_top, p.fam_after)
                o = (ocr_by or {}).get(r.id)
                if o is not None and o.ran and o.cands:
                    from ..clustering.uni_ocr import fuse
                    cands = fuse(cands, o.cands, np.asarray(s), L["index"], p.ocr_fuse, topk=p.topk)
                    fam_of = {k: v for k, v in fam_of.items() if any(c == k for c, _ in cands)}
                col_recs[col].append(CandRec(id=r.id, slot=r.slot, sub=r.sub, cands=cands, fam_of=fam_of))
        return [ColumnCand(col=cc.col, chars=col_recs.get(cc.col, [])) for cc in columns if cc.ok]
