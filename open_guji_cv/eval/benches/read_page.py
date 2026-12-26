"""read-3a-page：实页端到端识字（CV3 Q9，2026-11-30）。在共用测试页（cut-bench 页单）上，按字金标量 3a。

金标：dataset `char-segmentation/cut-bench/<短名>/chars.jsonl`（`scripts/build_cut_bench_chars.py` 出）：一格一行，
键 `page_image_sha256`＋`bbox_xywh`（原图左上角坐标，金标整格外接框）＋`u`；来源档 `src` human／agree／text／unknown／hold。
**主指标只算 human＋agree，严格按码位**（`eval/char_fold.py`）；文意组折叠只出参考列；`hold` 单列不计分。

两个可选臂（`--arg`）：
- `cut=pack`（缺省）：冻结产物包的切字，只重跑 `glyph_match`；`cut=rerun`：版面冻结，本机 cv 从切字重跑到 `glyph_match`。
  两臂之差＝换切法对识字的影响。重切时把中心库的人定切分（`feedback/verdicts/char-segmentation/`，seg_overrides、manual_cells）
  一并带进沙箱（`pins=off` 不带，量裸算法）：不带的话人钉过的列裸切必坏（全唐文 053 约 33 格，CV2 11-30 查明），不是产线的样子。
  别的人裁（字的裁决）一律不带，免得答案漏进 3a。书配置里钉着的切字参数与本机 cv 缺省不合时用 `--params` 显式写
  （如 cv #2287 之后重切全唐文要 `{"cell_shrink": {"ink_trim": false}}`）。
- `lib=heldout`（缺省）：沙箱字形库里删掉本册全部刻例（`instance_id` 以 `v2:<册>:` 开头）再跑，量的是「没见过这册」的识字；
  `lib=current`：现役库。两者之差＝库泄漏量。
各册按现役书配置跑（走 `guji-cv pipeline`，读沙箱里冻结的册配置）。

预测格与金标格按包含配对：预测紧框面积 ≥50% 落在金标格内的算进这格，取占比最大的一个；`n_pred_in`≠1 即切字框数不对。
`in_frac`＜1 表示切线越界。逐样本＝金标格（`册:u<u>`），`ok`＝首位命中（严格码位）。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from ..linkcopy import copytree_readonly
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from ...core.volume_alias import alias_map
from .. import char_fold as CF
from ..lib_holdout import leak_suspects
from ...utils.cellkey import SUB_RE
from ..bench import CUT_STEPS
from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register
from . import read_vol as RV
from .cut import GOLD

#: 带 `instance_id` 列、留出时要一并删的表
_LIB_TABLES = ("derived", "admissions", "evictions", "exemplars", "cluster_members", "approx_labels", "instances")
MAIN_SRC = ("human", "agree")


def load_chars(gold: Path) -> tuple[dict, list[dict]]:
    lines = (Path(gold) / "chars.jsonl").read_text(encoding="utf-8").splitlines()
    return json.loads(lines[0]).get("_meta", {}), [json.loads(x) for x in lines[1:] if x.strip()]


def plan(gold: Path, book: str, vols: list) -> dict:
    out: dict[str, set] = defaultdict(set)
    for r in load_chars(Path(gold))[1]:
        out[str(r["vol"])].add(int(r["page"]))
    return {v: sorted(p) for v, p in out.items() if not vols or v in {str(x) for x in vols}}


def hold_out(db: Path, vol: str, names: tuple[str, ...] = ()) -> int:
    """字形库 sqlite 里删掉一册的全部刻例，返回删掉的刻例数。

    `names`：这册的旧名（册 yaml `aliases`，如殿本 01 的 vol01）。实例号三种写法都删：`v2:<册>:…`、`v1:<册>:…`、
    不带前缀的 `<册>:…`（殿本库有 1.4 万条裸键，只删 v2 前缀的话测试册会认自己，12-01 人裁泄漏自查）。
    借来的刻例（`<书 id>:v2:…`）是别书的，不动。"""
    c = sqlite3.connect(db)
    likes = [f"{pre}{n}:%" for n in dict.fromkeys((str(vol), *names)) for pre in ("v2:", "v1:", "")]
    where = " or ".join("instance_id like ?" for _ in likes)
    n = c.execute(f"select count(*) from instances where {where}", likes).fetchone()[0]
    for t in _LIB_TABLES:
        cols = [r[1] for r in c.execute(f"pragma table_info({t})")]
        if "instance_id" in cols:
            c.execute(f"delete from {t} where {where}", likes)
    c.commit()
    c.execute("vacuum")
    c.close()
    return n


def drop_borrowed(db: Path, mode: str) -> int:
    """借库三情形对照（12-25，MJ 问脉经停不停借）：`none`＝删光借来的刻例（完全停借）；`missing`＝只删「本书自己已有该字刻例」的字的借例
    （本书没有该字才借）。返回删掉的条数。借来的＝label_status 以 borrowed 开头。"""
    c = sqlite3.connect(db)
    if mode == "none":
        where = "label_status like 'borrowed%'"
    else:
        where = ("label_status like 'borrowed%' and label in (select label from instances "
                 "where label is not null and (label_status is null or label_status not like 'borrowed%'))")
    n = c.execute(f"select count(*) from instances where {where}").fetchone()[0]
    c.execute("create temp table _rm as select instance_id from instances where " + where)
    for t in _LIB_TABLES:
        cols = [r[1] for r in c.execute(f"pragma table_info({t})")]
        if "instance_id" in cols:
            c.execute(f"delete from {t} where instance_id in (select instance_id from _rm)")
    c.commit()
    c.execute("vacuum")
    c.close()
    return n


def _borrow_check(ws: Path, info: dict) -> None:
    """配了借库（workspace.yaml glyph_lib.borrow）而字形库里一条 `borrowed*` 的刻例都没有＝借库没装进来，分数不可信，直接报错
    （12-25 脉经 3a 同一 cv 首位 96.8／65.3：65.3 那几次借库没装进来，留出后只剩本书 4110 条）。"""
    import yaml
    y = ws / "workspace.yaml"
    cfg = (yaml.safe_load(y.read_text(encoding="utf-8")) or {}) if y.is_file() else {}
    if not ((cfg.get("glyph_lib") or {}).get("borrow")):
        return
    n = 0
    for db in sorted((ws / "output").glob("glyph*.db")):
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            n += c.execute("select count(*) from instances where label_status like 'borrowed%'").fetchone()[0]
        finally:
            c.close()
    info["borrowed_instances"] = n
    if n == 0:
        raise RuntimeError("workspace.yaml 配了 glyph_lib.borrow，但字形库里没有一条借来的刻例：借库没装进来（借库副本缺／被磁盘清理淘汰／旧名对不上），分数不可信；"
                           "补齐借库副本后重跑")


def run(ctx: BenchCtx) -> Path:
    cut, lib = ctx.args.get("cut", "pack"), ctx.args.get("lib", "heldout")
    if cut not in ("pack", "rerun") or lib not in ("heldout", "current"):
        raise ValueError("--arg cut=pack|rerun、lib=heldout|current")
    pred = ctx.work / "pred"
    if pred.exists():
        shutil.rmtree(pred)
    want = plan(Path(ctx.res["gold"]), ctx.book, ctx.vols)
    frozen = RV._freeze(ctx, pred / "ws", "glyph_match", "cell_shrink")
    todo = {v: [p for p in ps if p in set(want.get(v, []))] for v, ps in frozen.items()}
    ctx.pages = todo
    info = {"cut": cut, "lib": lib, "dbs": {}, "pins": False}
    seg = Path(ctx.res["data"]) / "feedback" / "verdicts" / "char-segmentation" if ctx.res.get("data") else None
    if cut == "rerun" and ctx.args.get("pins", "on") != "off" and seg and seg.is_dir():
        shutil.copytree(seg, pred / "ws" / "feedback" / "verdicts" / "char-segmentation", dirs_exist_ok=True)
        info["pins"] = True
    old_names: dict[str, tuple[str, ...]] = {}
    for old, cur in alias_map(pred / "ws" / "books").items():
        old_names[cur] = (*old_names.get(cur, ()), old)
    for db in sorted((pred / "ws" / "output").glob("glyph*.db")):
        d = info["dbs"].setdefault(db.name, {})
        if lib == "heldout":
            d["removed"] = {v: hold_out(db, v, old_names.get(v, ())) for v in todo}
            d["rule"] = "delete instance_id like '[v2:|v1:]<册或旧名>:%'"
        if ctx.args.get("borrow", "all") in ("none", "missing"):
            d["borrow_dropped"] = drop_borrowed(db, ctx.args["borrow"])
        d["sha256"] = hashlib.sha256(db.read_bytes()).hexdigest()
    if ctx.args.get("borrow", "all") not in ("all", "none", "missing"):
        raise ValueError("--arg borrow=all|none|missing")
    if ctx.args.get("borrow", "all") == "all":
        _borrow_check(pred / "ws", info)
    if ctx.res.get("data_home") and (Path(ctx.res["data_home"]) / "main" / ".borrowed").exists():
        copytree_readonly(Path(ctx.res["data_home"]) / "main" / ".borrowed", pred / "datahome" / "main" / ".borrowed")
    env = RV._env(pred)
    jobs = str(max(1, min(4, (os.cpu_count() or 2))))
    for vol, pages in todo.items():
        if not pages:
            continue
        cmd = [sys.executable, "-m", "open_guji_cv", "pipeline", ctx.args.get("pipeline", "guji_default"), vol,
               "-w", str(pred / "ws"), "--from", "cut" if cut == "rerun" else "glyph_match", "--to", "glyph_match",
               "--pages", ",".join(map(str, pages)), "--force", "--no-pack", "--no-prep", "--allow-cv-mismatch",
               "--allow-missing-deps", "--why", "bench read-3a-page", "--jobs", jobs]
        if ctx.params:
            cmd += ["--params", json.dumps(ctx.params, ensure_ascii=False)]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        (ctx.work / f"run-{vol}.log").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(f"{vol} 跑失败（日志 {ctx.work}/run-{vol}.log）：{(r.stdout[-300:] + r.stderr[-500:])}")
    if info["pins"]:                    # 钉账自检（CV0 12-03）：账里有钉而产物人钉格 0 就报错，不量没带钉的结果
        from ..pin_check import check as _pin_check
        for vol, pages in todo.items():
            if pages:
                _pin_check(seg, pred / "ws" / "products", vol, set(pages))
    (pred / "plan.json").write_text(json.dumps(todo), encoding="utf-8")
    (pred / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return pred


def _page_width(ws: Path, data: Path | None, vol: str, page: int) -> int:
    from PIL import Image
    rel = RV._raw_rel(data, vol) if data else f"data_full/{vol}"
    with Image.open(ws / rel / f"{page}.png") as im:
        return im.size[0]


def match_rows(gold_rows: list[dict], cells: list[dict], matches: dict[str, dict], width: float,
               libn: Counter) -> list[dict]:
    """一页：金标格 × 预测格（`cell_shrink.char_index` 的格，`bbox_page` 是从右往左的页坐标）× 3a 记录。"""
    boxes = [(c["id"], c.get("patch_key"), [width - c["bbox_page"][2], c["bbox_page"][1], width - c["bbox_page"][0], c["bbox_page"][3]])
             for c in cells]
    rows = []
    for g in gold_rows:
        x, y, w, h = g["bbox_xywh"]
        gb = [x, y, x + w, y + h]
        hit = []
        for cid, pk, b in boxes:
            ix = max(0, min(gb[2], b[2]) - max(gb[0], b[0])) * max(0, min(gb[3], b[3]) - max(gb[1], b[1]))
            f = ix / max(1e-9, (b[2] - b[0]) * (b[3] - b[1]))
            if f >= 0.5:
                hit.append((f, cid, pk, b))
        hit.sort(key=lambda t: -t[0])
        gc = g.get("char")
        r = {"id": f"{g['vol']}:u{g['u']}" if g.get("u") is not None else f"{g['vol']}:p{g['page']}:{x:.0f},{y:.0f}",
             "vol": str(g["vol"]), "page": g["page"], "u": g.get("u"), "bbox_xywh": g["bbox_xywh"], "gold": gc, "src": g.get("src"),
             "split": g.get("split"), "tier": g.get("tier"), "kind": g.get("kind"), "n_pred_in": len(hit),
             "lib_n": libn.get(gc, 0) if gc else None, "answerable": bool(gc and libn.get(gc, 0) > 0), "ok": False}
        if hit:
            f, cid, pk, b = hit[0]
            r.update(cell=cid, patch_key=pk, in_frac=round(f, 3), h_ratio=round((b[3] - b[1]) / max(1e-9, h), 3))
            c = matches.get(cid)
            if c:
                cands = c.get("candidates") or []
                top = c.get("char") or (cands[0][0] if cands else None)
                r.update(verdict=c.get("verdict"), char=c.get("char"), via=c.get("via"), guard=c.get("guard"), cov=c.get("cov"),
                         wmax=c.get("wmax"), cands=cands[:5], top=top, cand_id=c.get("cand_id"), lib_n_top=libn.get(top, 0) if top else None)
                for mode, key in (("strict", "rank"), ("wenyi", "rank_wy")):
                    rk = next((i + 1 for i, (ch, _) in enumerate(cands) if CF.same(ch, gc, mode)), None)
                    if c.get("verdict") == "same" and CF.same(c.get("char"), gc, mode):
                        rk = 1
                    r[key] = rk
                r["ok"] = r.get("rank") == 1
        rows.append(r)
    return rows


def _p(a, b):
    return round(100.0 * a / b, 2) if b else None


def summarize(rows: list[dict]) -> dict:
    main = [r for r in rows if r["src"] in MAIN_SRC]
    ans = [r for r in main if r["answerable"]]
    nov = [r for r in main if not r["answerable"]]
    same = [r for r in ans if r.get("verdict") == "same"]
    ok = [r for r in same if CF.same(r.get("char"), r["gold"])]
    okw = [r for r in same if CF.same(r.get("char"), r["gold"], "wenyi")]
    return {"n": len(main), "answerable": len(ans), "novel": len(nov),
            "same覆盖": _p(len(same), len(ans)), "same精度": _p(len(ok), len(same)), "same错格": len(same) - len(ok),
            "首位": _p(sum(1 for r in ans if r.get("rank") == 1), len(ans)),
            "前五": _p(sum(1 for r in ans if r.get("rank") and r["rank"] <= 5), len(ans)),
            "novel误认same": sum(1 for r in nov if r.get("verdict") == "same"),
            "无预测格": sum(1 for r in main if "verdict" not in r),
            "框数不对": sum(1 for r in main if r["n_pred_in"] != 1),
            "参考·文意组折叠": {"same精度": _p(len(okw), len(same)), "same错格": len(same) - len(okw),
                          "首位": _p(sum(1 for r in ans if r.get("rank_wy") == 1), len(ans)),
                          "前五": _p(sum(1 for r in ans if r.get("rank_wy") and r["rank_wy"] <= 5), len(ans))}}


def _cut_layer(r: dict) -> str:
    if r["n_pred_in"] != 1:
        return "框数不对"
    f = r.get("in_frac", 1.0)
    return "越界>10%" if f < 0.9 else "越界2-10%" if f < 0.98 else "框内"


def _lib_tier(n) -> str:
    return "0" if not n else "1-2" if n <= 2 else "3-9" if n <= 9 else "10+"


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    gold = Path(ctx.res["gold"])
    meta, chars = load_chars(gold)
    todo = RV._plan_of(ctx, pred)
    root = pred / "ws" / "products"
    data = Path(ctx.res["data"]) if ctx.res.get("data") else None
    dbs = sorted((pred / "ws" / "output").glob("glyph-g*.db")) or sorted((pred / "ws" / "output").glob("glyph.db"))
    libn: Counter = Counter()
    if dbs:
        c = sqlite3.connect(dbs[0])
        libn = Counter(r[0] for r in c.execute("select label from instances where label is not null"))
        c.close()
    by_page: dict[tuple, list] = defaultdict(list)
    for g in chars:
        by_page[(str(g["vol"]), int(g["page"]))].append(g)
    rows, missing = [], []
    for (vol, page), gs in sorted(by_page.items()):
        if page not in set(todo.get(vol, [])):
            continue
        gm = RV._load(root / vol / "glyph_match" / f"p{page:04d}.json", "glyph_match")
        ci = RV._load(root / vol / "cell_shrink" / f"p{page:04d}.json", "char_index")
        if gm is None or ci is None:
            missing.append(f"{vol}:{page}")
            continue
        w = _page_width(pred / "ws", data, vol, page)
        rows += match_rows(gs, RV._main_chars(ci), {c["id"]: c for c in RV._main_chars(gm)}, w, libn)
    m = summarize(rows)
    # 漏题检查（12-25）：留出后库里仍有与考题同册同页列格同字的刻例，不论册名怎么写（lib_holdout.leak_suspects）；占比>2% 直接报错
    if (pred / "info.json").exists() and json.loads((pred / "info.json").read_text(encoding="utf-8")).get("lib") == "heldout":
        sus: dict = {}
        for vol in sorted({str(r["vol"]) for r in rows}):
            cells = set()
            for r in rows:
                mm = re.match(rf"^[^:]+:(\d+):(\d+):(\d+{SUB_RE})$", r.get("cell") or "")
                if str(r["vol"]) == vol and r.get("gold") and mm:
                    cells.add((int(mm.group(1)), int(mm.group(2)), mm.group(3), r["gold"]))
            sus[vol] = {d.name: leak_suspects(d, vol, cells) for d in sorted((pred / "ws" / "output").glob("glyph*.db"))}
        tot = max(sus.values(), key=lambda d: max(d.values(), default=0), default={})
        worst = max(tot.values(), default=0)
        m["疑漏题刻例"] = sus
        if rows and worst > 0.02 * len(rows):
            raise RuntimeError(f"留出没删净：库里仍有 {worst} 条与考题同册同页列格同字的刻例（占 {100 * worst / len(rows):.1f}%），分数不可信：{sus}")
    info = json.loads((pred / "info.json").read_text(encoding="utf-8")) if (pred / "info.json").exists() else {}
    m.update(cut=info.get("cut"), lib=info.get("lib"), pins=info.get("pins"), lib_dbs=info.get("dbs"), 口径="严格码位",
             cut_bench_version=meta.get("cut_bench_version"), pages_ref=meta.get("pages_ref"),
             hold不计分=sum(1 for r in rows if CF.is_hold(r["src"])), pages=sum(len(v) for v in todo.values()),
             pages_missing=len(missing), pages_missing_list=missing[:20],
             by_split={s: summarize([r for r in rows if r["split"] == s]) for s in sorted({r["split"] for r in rows if r["split"]})},
             by_lib_n={t: summarize([r for r in rows if _lib_tier(r["lib_n"]) == t]) for t in ("1-2", "3-9", "10+")},
             by_cut={k: {"n": len(v), "首位": _p(sum(1 for r in v if r.get("rank") == 1), len(v)),
                         "same": _p(sum(1 for r in v if r.get("verdict") == "same"), len(v))}
                     for k, v in sorted(_group([r for r in rows if r["src"] in MAIN_SRC and r["answerable"]], _cut_layer).items())})
    items = [r for r in rows if r["src"] in MAIN_SRC]          # 12-25 起库外字（answerable=false）也留逐格记录，查「novel 误认 same」要用
    return BenchResult("read-3a-page", ctx.book, list(todo), m, "首位", items=items, n=len(items))


def _group(rows: list[dict], key) -> dict:
    out: dict = defaultdict(list)
    for r in rows:
        out[key(r)].append(r)
    return out


register(BenchSpec(
    id="read-3a-page", params=("glyph_match", *CUT_STEPS), title="实页端到端识字（cut-bench 页单＋字金标，严格码位）：same 覆盖／精度、首位／前五、切线越界分层；"
                             "--arg cut=pack|rerun、lib=heldout|current",
    steps=("glyph_match",), owner="CV3", gold=GOLD,
    needs=("gold", "config", "code", "raw", "products", "glyph_lib", "models", "torch"),
    primary="首位", run=run, score=score, mode="run", cost="heavy",
    guards=(Guard("flip_worse", "max", 0),), suites=("read-page",), plan=plan, item_key="id", item_ok="ok",
    args={"cut": "pack（缺省，冻结产物包切字只重跑 3a）｜rerun（本机 cv 从切字重跑）",
          "lib": "heldout（缺省，库里删掉本册刻例）｜current（现役库）",
          "pins": "on（缺省，cut=rerun 时带人定切分）｜off（裸算法）",
          "pages": "只跑这些页（逗号分隔，冒烟）", "max_pages": "只跑前 N 页（冒烟）", "pipeline": "管线（缺省 guji_default）"}))
