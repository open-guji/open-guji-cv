"""第三步识字的 bench（CV3，2026-11-28）接统一接口：包现成的 `scripts/eval_*.py`，按书取分片、出逐样本清单。

| bench id | 量什么 | 老评测器（`guji eval run`） |
|---|---|---|
| `read-3a-advset` | 3a 库外拒识：库里没有的字被生产判官判 same（形近层题数） | advset、advset_shiji、advset_qtw |
| `read-3a-damaged` | 3a 真实残损格：首位、放行、误放 | match_pool、match_pool_shiji |
| `read-3b-near` | 3b 形近字组整体：触发、覆盖、组内判对／误判、弃权、ECE、耗时 | near |
| `read-3d-traits` | 3d 其他特征：殿本列端尺子 border／cut、三书待审卡人裁非字格 cut／blank 的检出与误报（原始分 ≥0.5） | — |
| `read-3e-vis` | 3e 看图大模型：缺省参数下的触发量（按记号）、最小测试集 50 格的候选覆盖与缓存答对率（不问模型） | — |
| `read-final` | 识字收尾 glyph_analyzer 整步：未定格（待审卡回放）前 1／3／10、收尾 p 的 ECE（正式表；临时表另报） | — |

护栏阈值在 dataset `guards/read.yaml`（按书按集；本模块按 `bench:`＋`ws:` 两个键取，见 `dataset_guards`），
不写在登记项里；登记项只带 `flip_worse ≤ 0`（带 `--against` 时才有值）。
指标名与老框架（manager `eval/extract.py`）一字不差，护栏表两边通用。

脚本在 cv 仓的 `scripts/` 下：只支持检出安装（`pip install -e`），找不到脚本报 skipped。
"""
from __future__ import annotations

from open_guji_cv.cv_root import cv_root
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

# dataset 护栏 11-28 挪进框架（`execute` 自动判）；这两个名字留着兼容旧调用
from ..bench import (  # noqa: F401
    BenchCtx,
    BenchResult,
    BenchSpec,
    Guard,
    apply_dataset_guards,
    dataset_guards,
    register,
    skipped,
)

REPO = cv_root()
SCRIPTS = REPO / "scripts"
#: 殿本用书 id 96mid1ogzk（同 cut-2d、decide；dataset 里有的地方记旧工作区名 siku-zongmu）
SIKU, SHIJI, QTW = "96mid1ogzk", "988g3f0wsu", "995ejelvk0"
#: 跳过记号：run 返回它，score 照它出 skipped（run 里缺件不算跑崩）
_SKIP = "SKIP.txt"


# ------------------------------------------------------------------ 共用
def _skip(ctx: BenchCtx, why: str) -> Path:
    p = Path(ctx.work) / _SKIP
    p.write_text(why, encoding="utf-8")
    return p


def _skipped(spec_id: str, ctx: BenchCtx, pred: Path) -> BenchResult | None:
    if Path(pred).name != _SKIP:
        return None
    from ..bench import get
    return skipped(get(spec_id), ctx, Path(pred).read_text(encoding="utf-8"))


def _book_env(ctx: BenchCtx) -> dict:
    """让子进程按这本书的工作区解析书配置里的相对路径（`stages` 的 config/…、配置组）：同 `guji pipeline -w <工作区>`。"""
    e = {}
    if ctx.res.get("ws"):
        e["GUJI_WORKSPACE"] = str(ctx.res["ws"])
    dh = ctx.res.get("data_home") or (Path(ctx.res["data"]).parent.parent if ctx.res.get("data") else None)
    if dh:
        e["GUJI_DATA_HOME"] = str(dh)
    return e


def _script(ctx: BenchCtx, name: str, argv: list[str], log: str, extra_env: dict | None = None) -> None:
    """跑 `scripts/<name>`（cwd＝cv 仓根，`PYTHONPATH=.`）；不在线问大模型。非零退出抛错（记 failed）。"""
    env = {k: v for k, v in os.environ.items() if k not in ("GUJI_ANTHROPIC_API_KEY", "GUJI_LLM_ONLINE")}
    env.update(extra_env or {})
    env["PYTHONPATH"] = str(REPO) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    r = subprocess.run([sys.executable, str(SCRIPTS / name), *argv], cwd=str(REPO), env=env,
                       capture_output=True, text=True, check=False)
    (Path(ctx.work) / log).write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"{name} 失败（日志 {ctx.work}/{log}）：{r.stderr[-500:]}")


def _need_script(ctx: BenchCtx, name: str) -> Path | None:
    if (SCRIPTS / name).is_file():
        return None
    return _skip(ctx, f"cv 仓里没有 scripts/{name}（第三步 bench 只支持检出安装：pip install -e open-guji-cv）")


def _need_models(ctx: BenchCtx, rel: str) -> Path | None:
    """cv 仓 `models/` 下的文件；缺了按 `config/model-registry.json` 从 R2 取回，取不到报 skipped。"""
    if (REPO / rel).is_file():
        return None
    try:
        from ...ops.model_blobs import ensure_repo_models
        ensure_repo_models()
    except Exception:                                      # noqa: BLE001
        pass
    if (REPO / rel).is_file():
        return None
    return _skip(ctx, f"缺模型 {rel}：设好 R2 读令牌后 `guji model fetch`（或跑一次 guji pipeline 自动取回）")


def _pct(x):
    return None if x is None else round(100.0 * x, 2)


def _read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


# ------------------------------------------------------------------ 3a 库外拒识（advset）
ADVSET = {SIKU: "glyph-match/advset-siku-v2", SHIJI: "glyph-match/advset-shiji", QTW: "glyph-match/advset-qtw"}
def _step_default_sim() -> dict:
    from open_guji_cv.steps.glyph_match import DEFAULT_SIM_MODEL
    return dict(DEFAULT_SIM_MODEL)


def _sim_cfg(ctx: BenchCtx) -> tuple[dict | None, str]:
    """这本书 3a 用的相似度模型配置（`glyph_match.sim_model`：path／fuse／same／low）与来源说明。

    一律读书配置（`ctx.real_kv`；CV0 2026-11-30：不在 bench 里按书写死模型——原来这里写死全唐文 glyph_sim_qtw、
    殿本史記覆盖分，书换了模型 bench 还在量旧的）。`--arg sim_model=<权重>` 仍可点名（A/B 用；`cov`＝只覆盖分）。"""
    if "sim_model" in ctx.args:
        m = ctx.args["sim_model"]
        return (None if m in ("", "none", "cov") else {"path": m, "fuse": "mean"}), "arg:sim_model"
    kv, src = ctx.real_kv("glyph_match"), ctx.config_src()
    v = kv["sim_model"] if "sim_model" in kv else _step_default_sim()     # 没写＝Step 缺省（2026-12-02 起通用底座）；写 false＝只覆盖分
    return ({"path": v} if isinstance(v, str) else (dict(v) if v else None)), src


def _sim_argv(ctx: BenchCtx) -> tuple[list[str], Path | None]:
    cfg, src = _sim_cfg(ctx)
    (Path(ctx.work) / "config_src.txt").write_text(src, encoding="utf-8")
    if not cfg:
        return [], None
    return ["--sim-cfg", json.dumps(cfg, ensure_ascii=False)], _need_models(ctx, cfg["path"])


def _config_src(ctx: BenchCtx) -> str | None:
    f = Path(ctx.work) / "config_src.txt"
    return f.read_text(encoding="utf-8") if f.is_file() else None


def _origin_split(m: dict, rows: list, key: str, bad: set, label: str, gold: Path) -> None:
    """金标写入者分口径（cv eval/gold_origin，CV4）：写进 m 的 `金标写入者 格数`（model／pending／human／unknown／unresolved）、
    `金标名单`，以及「去掉模型」「去掉模型和待查」两个口径下的题数与 {label} 数（bad＝出错题 id 集合）。unknown、unresolved 单列，不并进真人。"""
    from collections import Counter

    from ..gold_origin import ModelBatches, classify
    mb = ModelBatches.from_gold_path(Path(gold) / "items.jsonl")
    org = {r[key]: classify(r, mb) for r in rows}
    m["金标写入者 题数"] = dict(Counter(org.values()))
    m["金标名单"] = mb.info()
    for name, drop in (("去掉模型写的", {"model"}), ("去掉模型和待查", {"model", "pending"})):
        ids = [q for q, o in org.items() if o not in drop]
        m[f"n_query({name})"] = len(ids)
        m[f"{label}({name})"] = sum(1 for q in ids if q in bad)


def advset_run(ctx: BenchCtx) -> Path:
    if (s := _need_script(ctx, "eval_advset.py")):
        return s
    sim_argv, s = _sim_argv(ctx)
    if s:
        return s
    out = Path(ctx.work) / "advset.json"
    argv = [ctx.res["gold"], "--out", str(out), "--workers", ctx.args.get("workers", "4"), *sim_argv]
    _script(ctx, "eval_advset.py", argv, "advset.log")
    return out


def advset_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped("read-3a-advset", ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    h = d["headline"]
    way = h["way"]
    res = d["result"][way]
    near, var = res["形近"], res["异体"]
    m = {"形近误认": h["near_false_same"], "形近误认率": _pct(h["near_false_same_rate"]),
         "其中对家": near["partner_false_same"], "异体下 same": h["variant_false_same"],
         "n_query": near["n_query"], "test 形近误认": near["by_split"]["test"], "判官": way,
         "sim_model": d.get("sim_model"), "config_src": _config_src(ctx)}
    bad_near = {x.split("|", 1)[0] for x in d["flips"].get(f"{way}|形近", [])}
    bad_var = {x.split("|", 1)[0] for x in d["flips"].get(f"{way}|异体", [])}
    gold_rows = _read_jsonl(Path(ctx.res["gold"]) / "items.jsonl")
    qids = sorted({it["query_id"] for it in gold_rows})
    _origin_split(m, gold_rows, "query_id", bad_near, "形近误认", Path(ctx.res["gold"]))
    items = [{"id": q, "ok": q not in bad_near, "variant_same": q in bad_var} for q in qids]
    r = BenchResult("read-3a-advset", ctx.book, ctx.vols, m, "形近误认", items=items, n=len(qids),
                    env={"sim_model": d.get("sim_model") or "cov-only"})
    return r


register(BenchSpec(
    id="read-3a-advset", params=("glyph_match.sim_model",), title="3a 库外拒识（库里没有的字被判 same，形近层题数）", steps=("glyph_match",), owner="CV3",
    gold=ADVSET, needs=("gold", "config"), primary="形近误认", run=advset_run, score=advset_score, mode="run", cost="light",
    guards=(Guard("flip_worse", "max", 0),), suites=("read", "read-3a"), item_key="id", item_ok="ok",
    args={"sim_model": "点名相似度模型权重（缺省读书配置 glyph_match.sim_model；cov＝只覆盖分）", "cfg_vol": "取哪一册的配置（缺省这次跑的第一册）",
          "workers": "进程数（缺省 4）"}))


# ------------------------------------------------------------------ 3a 要字形库的三个（e2e、nearform、sim）
#: 三书人裁冻结分片（char-clustering/samples）；库＝该书册钉的字形库（框架按 glyph_lib 建 `output/glyph-g<N>.db`）
E2E_SHARD = {SIKU: "004-siku-v2-human", SHIJI: "005-shiji-human", QTW: "006-qtw-human"}
#: `--arg eval_set=`：`r1224`（缺省，2026-12-24 起）＝按现行切分重冻的版本（旧块缺偏旁／格号漂移的格换图，见各分片 expected.json 的
#: recut_1224 与逐格 crop_src）；`old`＝11-05 冻的旧版。换尺子：基线要连同评测集版本一起记。
EVAL_SET_SUFFIX = {"old": "", "r1224": "-r1224"}
EVAL_SET_DEFAULT = "r1224"


#: 评测字块里「旧块」（11-05 从当时库图冻的、没按现行切分核过）超过这个占比就在结果里告警（12-24 CV0 要求：防评测字块再过期）
STALE_CROP_WARN = 0.30


def crop_source_info(expected: dict) -> dict:
    """分片 expected.json → 字块来源汇总：每格 `crop_src`（recut-r1224：…／old-kept：…／old-2026-11-05，旧版分片没有这个字段算旧块）、
    重冻的册与版本（`recut_1224`）。旧块占比超 `STALE_CROP_WARN` 给告警字样。"""
    cnt: dict[str, int] = {}
    for x in expected.get("instances") or []:
        k = str(x.get("crop_src") or "old-2026-11-05").split(":")[0]
        cnt[k] = cnt.get(k, 0) + 1
    n = sum(cnt.values()) or 1
    old = sum(v for k, v in cnt.items() if k.startswith("old"))
    out = {"crop_src": cnt, "旧块占比": round(old / n, 4), "recut": expected.get("recut_1224") or None}
    if old / n > STALE_CROP_WARN:
        out["告警"] = (f"评测字块有 {old / n:.0%} 是旧块（11-05 冻，没按现行切分核过；已重冻的册："
                     f"{(expected.get('recut_1224') or {}).get('vols') or '无'}）：切字类改动后这些格的结论要打折")
    return out


def _e2e_shard(ctx) -> str:
    es = str(ctx.args.get("eval_set", "") or EVAL_SET_DEFAULT)
    if es not in EVAL_SET_SUFFIX:
        raise ValueError(f"--arg eval_set= 只认 {sorted(EVAL_SET_SUFFIX)}")
    return E2E_SHARD[ctx.book] + EVAL_SET_SUFFIX[es]


def _shard_vol(items: Path) -> str | None:
    """分片格 id（`v2:<册>:页:列:格`）里最常见的册：只用来定取哪版字形库（册钉 glyph_pin）。"""
    cnt: dict = {}
    for x in _read_jsonl(items):
        parts = str(x.get("id", "")).split(":")
        v = parts[1] if parts and parts[0] == "v2" and len(parts) > 2 else (parts[0] if len(parts) > 3 else None)
        if v:
            cnt[v] = cnt.get(v, 0) + 1
    return max(cnt, key=lambda k: (cnt[k], k)) if cnt else None


def _lib_plan(rel_items):
    def plan(gold: Path, book: str, vols: list) -> dict:
        if vols:
            return {vols[0]: None}
        f = Path(gold) / rel_items(book)
        v = _shard_vol(f) if f.is_file() else None
        return {v: None} if v else {}
    return plan


def _lib_sha(db: str | None) -> str | None:
    """库文件 sha256 前 16 位（与 `near_methods.lib_fingerprint` 同算法）；文件不在 → None。"""
    f = Path(db) if db else None
    if not f or not f.is_file():
        return None
    h = hashlib.sha256()
    with f.open("rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()[:16]


def _glyph_lib(ctx: BenchCtx) -> dict | None:
    """这次用哪份字形库：`{db, pin, src}`。次序：`--arg db=`（src=arg，库号不知道记 None）→ manager 在 res 里传的
    `res["glyph_lib"]={pin, db[, by_vol]}`（src=res，manager #1514）→ 老办法按 `env["glyph_pin"]` 在工作区 `output/` 下找
    （src=env.glyph_pin：钉了用 `glyph-g<N>.db`，没钉用重建过的 `glyph.db`）→ 没工作区时 `GUJI_GLYPH_DB`（src=GUJI_GLYPH_DB）。"""
    if ctx.args.get("db"):
        return {"db": ctx.args["db"], "pin": None, "src": "arg"}
    gl = ctx.res.get("glyph_lib")
    if isinstance(gl, dict) and gl.get("db"):
        out = {"db": str(gl["db"]), "pin": gl.get("pin"), "src": "res"}
        if isinstance(gl.get("by_vol"), dict):
            out["by_vol"] = gl["by_vol"]
        return out
    ws = ctx.res.get("ws")
    if not ws:
        db = os.environ.get("GUJI_GLYPH_DB")
        return {"db": db, "pin": None, "src": "GUJI_GLYPH_DB"} if db else None
    pins = (ctx.env or {}).get("glyph_pin") or {}
    n = next((x for x in pins.values() if isinstance(x, int)), None)
    f = Path(ws) / "output" / (f"glyph-g{n}.db" if n is not None else "glyph.db")
    return {"db": str(f), "pin": n, "src": "env.glyph_pin"} if f.is_file() else None


def _glyph_db(ctx: BenchCtx) -> str | None:
    """框架备好的本书字形库路径（取法见 `_glyph_lib`），顺手把库号与 sha 记进结果 env：
    `env["glyph_lib"]={pin, sha, file, src[, by_vol]}`——`pin`＝库号 N（g<N>；None＝没钉、现行 `glyph.db`，或 `--arg db=` 盖的），
    `sha`＝库文件 sha256 前 16 位，`by_vol`＝多册钉不同时各册的 `{pin, sha, file}`。核基线注记用（CV0 2026-12-01：
    史記基线曾错注成 g28、殿本 novel 数两边对不上都是说不清用的哪份库）。"""
    gl = _glyph_lib(ctx)
    if not gl:
        return None
    rec = {"pin": gl["pin"], "sha": _lib_sha(gl["db"]), "file": Path(gl["db"]).name, "src": gl["src"]}
    if gl.get("by_vol"):
        rec["by_vol"] = {str(v): {"pin": (x or {}).get("pin"), "sha": _lib_sha((x or {}).get("db")),
                                  "file": Path(x["db"]).name if (x or {}).get("db") else None}
                         for v, x in gl["by_vol"].items()}
    if isinstance(ctx.env, dict):
        ctx.env["glyph_lib"] = rec
    return gl["db"]


def _need_db(ctx: BenchCtx) -> tuple[str | None, Path | None]:
    db = _glyph_db(ctx)
    return (db, None) if db else (None, _skip(ctx, "没有本书字形库（要 glyph_lib：经 guji bench run／job 备齐，或 --arg db=<glyph.db>）"))


def e2e_run(ctx: BenchCtx, stem: str = "e2e", openset: bool = False) -> Path:
    if (s := _need_script(ctx, "eval_match_bench.py")):
        return s
    db, s = _need_db(ctx)
    if s:
        return s
    shard = _e2e_shard(ctx)
    out, rows = Path(ctx.work) / f"{stem}.json", Path(ctx.work) / f"{stem}-rows"
    sv = _shard_vol(Path(ctx.res["gold"]) / "samples" / shard / "rare.jsonl")
    kv, src = ctx.real_kv("glyph_match", sv), ctx.config_src(sv)
    pj = Path(ctx.work) / "glyph_match.params.json"
    pj.write_text(json.dumps(kv, ensure_ascii=False, indent=1), encoding="utf-8")
    sm = kv["sim_model"] if "sim_model" in kv else _step_default_sim()
    if sm and (s := _need_models(ctx, sm if isinstance(sm, str) else sm["path"])):
        return s
    argv = ["--book", f"{shard}:{db}", "--dataset", str(Path(ctx.res["gold"])), "--out", str(out), "--rows", str(rows),
            "--params-json", str(pj), "--config-src", src]
    if openset:
        argv += ["--openset"]
    elif ctx.args.get("perturb", "1") not in ("0", "", "no"):
        argv += ["--perturb"]
    if ctx.args.get("limit"):
        argv += ["--limit", str(ctx.args["limit"])]
    _script(ctx, "eval_match_bench.py", argv, f"{stem}.log", _book_env(ctx))
    return out


def e2e_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped("read-3a-e2e", ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    shard = _e2e_shard(ctx)
    h = d[shard]["headline"]
    n_ans = h.get("n_ans") or 0
    m = {"same 精度": _pct(h.get("same_prec")), "novel 误放": h.get("novel_false_same_n"),
         "same 覆盖": _pct(h.get("same_cov")), "rank1": _pct(h.get("rank1")), "rank5": _pct(h.get("rank5")),
         "auroc": h.get("auroc"), "P0.999 召回": _pct((h.get("recall@P0.999") or {}).get("recall")),
         "novel 误放·同形异码": h.get("novel_false_same_variant_n"), "same 错格·同形异码": h.get("same_err_variant"),
         "same 错格": h.get("same_err"), "answerable n": n_ans, "novel n": h.get("n_novel"), "ms/格 p50": h.get("ms_p50"),
         "hard_pair rank1": _pct((d[shard].get("hard_pair") or {}).get("rank1")),
         # 全部格口径（CV0 12-24 错格口径更正）：上面的汇总只算去掉 hard_pair 和体检标记格后的 clean_pop，这两类格认错判 same 不进去
         "全部格 same 精度": _pct((d[shard].get("all") or {}).get("same_prec")),
         "全部格 same 错格": (d[shard].get("all") or {}).get("same_err"),
         "全部格 novel 误放": (d[shard].get("all") or {}).get("novel_false_same_n"),
         "全部格 n": (d[shard].get("all") or {}).get("n"),
         "config_src": (d.get("protocol") or {}).get("config_src")}
    ef = Path(ctx.res["gold"]) / "samples" / shard / "expected.json" if ctx.res.get("gold") else None
    if ef is not None and ef.is_file():
        m["字块来源"] = crop_source_info(json.loads(ef.read_text(encoding="utf-8")))
        m["评测集"] = shard
    pert = {k: _pct((v.get("perturbed") or {}).get("rank1"))
            for k, v in (d[shard].get("perturb") or {}).items() if isinstance(v, dict)}
    if pert:
        m["扰动 rank1"] = pert
    items = []
    rf = Path(ctx.work) / f"e2e-rows.{shard}.jsonl"
    if rf.is_file():
        for x in _read_jsonl(rf):
            if x.get("variant") != "orig":
                continue
            ok = (x["verdict"] == "same" and x.get("char") == x["gold"]) if x["answerable"] else x["verdict"] != "same"
            items.append({"id": x["id"], "ok": bool(ok), "answerable": x["answerable"], "verdict": x["verdict"]})
    # 上面的「same 错格／精度」是 headline 口径：不含 hard_pair（形近字对）与体检标记格。
    # 这两类认错恰是最要看的，另按全部格记一项（含库外误放），判开关零错以它和逐格结果为准（12-24 near_shape 漏格）。
    if items:
        m["错 same·全部格"] = sum(x["verdict"] == "same" and not x["ok"] for x in items)
    return BenchResult("read-3a-e2e", ctx.book, ctx.vols, m, "same 精度", items=items, n=len(items) or None)


#: cost light：11-28 执行机实跑 e2e 三书各约 4.5 分、nearform 6 分、sim 6 分（含备字形库），都在 10 分钟内（CV0 核）
register(BenchSpec(
    id="read-3a-e2e", params=("glyph_match",), title="3a 端到端比对（三书人裁冻结分片×本书册钉字形库，留一；answerable／novel 分报，另加受控扰动）",
    steps=("glyph_match",), owner="CV3", gold={b: "char-clustering" for b in E2E_SHARD},
    needs=("gold", "config", "glyph_lib", "torch"), primary="same 精度", run=e2e_run, score=e2e_score, mode="run",
    cost="light", plan=_lib_plan(lambda b: f"samples/{E2E_SHARD.get(b, '')}/rare.jsonl"),
    guards=(Guard("flip_worse", "max", 0),), suites=("read", "read-3a"), item_key="id", item_ok="ok",
    args={"db": "字形库路径（缺省用框架按册钉备好的）", "perturb": "受控扰动（缺省 1；0 关）", "limit": "只取前 N 格（试跑）",
          "eval_set": "评测集版本：缺省 r1224（12-24 按现行切分重冻，换了缺偏旁／漂移的字块）；old＝11-05 冻的旧版"}))


def openset_run(ctx: BenchCtx) -> Path:
    return e2e_run(ctx, "openset", openset=True)


def openset_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    """库外模拟：主指标＝非异体同形的库外误认格数（全部桶）；长尾桶（字头库内 1–5 例，真会库外的字）单列。"""
    if (r := _skipped("read-3a-openset", ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    shard = _e2e_shard(ctx)
    o = d[shard].get("openset") or {}
    h = d[shard]["headline"]
    tail = (o.get("by_lib_n") or {}).get("1-5") or {}
    m = {"库外误认": o.get("other_n"), "库外误认率": _pct(o.get("other_n") / o["n"]) if o.get("n") else None,
         "异体同形误认": o.get("variant_n"), "库外模拟 n": o.get("n"),
         "长尾误认": tail.get("other_n"), "长尾异体同形": tail.get("variant_n"), "长尾 n": tail.get("n"),
         "same 覆盖": _pct(h.get("same_cov")), "same 精度": _pct(h.get("same_prec")),
         "来路": o.get("by_via"), "字对": {x["pair"]: x["n"] for x in (o.get("pairs") or [])[:20] if not x["variant"]},
         "config_src": (d.get("protocol") or {}).get("config_src")}
    items = []
    rf = Path(ctx.work) / f"openset-rows.{shard}.jsonl"
    if rf.is_file():
        for x in _read_jsonl(rf):
            if x.get("variant") == "openset":
                items.append({"id": x["id"], "ok": x["verdict"] != "same", "gold": x["gold"], "claim": x.get("char"),
                              "via": x.get("via"), "lib_n": x.get("lib_n")})
    return BenchResult("read-3a-openset", ctx.book, ctx.vols, m, "库外误认", items=items, n=len(items) or None)


#: cost：12-01 云端 4 核实测殿本 g24（覆盖分）全量约 5 分；史記（CNN＋fuse）10.5 分，全唐文库更大，两本记 heavy
register(BenchSpec(
    id="read-3a-openset", params=("glyph_match",), title="3a 库外模拟（三书人裁冻结分片；把金标字整个字头从库里摘掉后重查库重判，判 same 即库外误认）",
    steps=("glyph_match",), owner="CV3", gold={b: "char-clustering" for b in E2E_SHARD},
    needs=("gold", "config", "glyph_lib", "torch"), primary="库外误认", run=openset_run, score=openset_score, mode="run",
    cost={SHIJI: "heavy", QTW: "heavy", "default": "light"}, plan=_lib_plan(lambda b: f"samples/{E2E_SHARD.get(b, '')}/rare.jsonl"),
    guards=(Guard("flip_worse", "max", 0),), suites=("read", "read-3a"), item_key="id", item_ok="ok",
    args={"db": "字形库路径（缺省用框架按册钉备好的）", "limit": "只取前 N 格（试跑）", "eval_set": "同 read-3a-e2e"}))


NEARFORM = {QTW: "glyph-match/nearform-qtw"}


def _book_sim(ctx: BenchCtx) -> tuple[str | None, Path | None]:
    """这本书现役的 3a 相似度模型权重（书配置 `glyph_match.sim_model.path`）；书没配就跳过（这两个 bench 量的就是它）。"""
    cfg, _src = _sim_cfg(ctx)
    (Path(ctx.work) / "config_src.txt").write_text(_src, encoding="utf-8")
    if not cfg:
        return None, _skip(ctx, f"这本书的配置里没有 glyph_match.sim_model（来源 {_src}）；要点名模型用 --arg sim_model=<权重>")
    return cfg["path"], _need_models(ctx, cfg["path"])


def nearform_run(ctx: BenchCtx) -> Path:
    if (s := _need_script(ctx, "eval_nearform.py")):
        return s
    sim, s = _book_sim(ctx)
    if s:
        return s
    db, s = _need_db(ctx)
    if s:
        return s
    out = Path(ctx.work) / "nearform.json"
    _script(ctx, "eval_nearform.py", [ctx.res["gold"], "--db", db, "--sim-model", sim, "--out", str(out)], "nearform.log")
    return out


def nearform_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped("read-3a-nearform", ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    res = d.get("result") or {}
    m = {}
    for key, label in (("全部|全部", ""), ("全部|test", "test "), ("文意三对|全部", "文意三对 ")):
        x = res.get(key)
        if x:
            m |= {f"{label}对家误认": x.get("pair_confuse"), f"{label}首位对": x.get("top1"),
                  f"{label}两字间": x.get("two_way"), f"{label}n": x.get("n")}
    m["sim_model"] = d.get("sim_model")
    m["config_src"] = _config_src(ctx)
    return BenchResult("read-3a-nearform", ctx.book, ctx.vols, m, "对家误认", env={"sim_model": d.get("sim_model") or "cov-only"})


register(BenchSpec(
    id="read-3a-nearform", params=("glyph_match.sim_model",), title="3a 形近字组·全唐文（118 对、三轮人裁；生产嵌入对全库近邻，量首位是对家字）",
    steps=("glyph_match",), owner="CV3", gold=NEARFORM, needs=("gold", "config", "glyph_lib", "torch"),
    primary="对家误认", run=nearform_run, score=nearform_score, mode="run", cost="light",
    plan=_lib_plan(lambda b: "items.jsonl"), suites=("read", "read-3a"),
    args={"db": "字形库路径（缺省用框架按册钉备好的）"}))


def sim_run(ctx: BenchCtx) -> Path:
    if (s := _need_script(ctx, "eval_sim_bench.py")):
        return s
    sim, s = _book_sim(ctx)
    if s:
        return s
    db, s = _need_db(ctx)
    if s:
        return s
    out = Path(ctx.work) / "sim.json"
    _script(ctx, "eval_sim_bench.py", ["run", "--work", str(Path(ctx.work) / "sim"), "--db", db,
                                       "--shard", str(Path(ctx.res["gold"]) / "samples" / E2E_SHARD[QTW]),
                                       "--model", sim, "--name", "cnn_qtw", "--out", str(out),
                                       "--procs", ctx.args.get("procs", "4")], "sim.log")
    return out


def sim_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped("read-3a-sim", ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    m = {}
    for mode, label in (("strict", ""), ("fold_variants", "折叠 ")):
        for algo, r in (d.get(mode) or {}).items():
            if isinstance(r, dict):
                m |= {f"{label}{algo} auroc": r.get("auroc"), f"{label}{algo} tpr@0.1%": _pct(r.get("tpr01")),
                      f"{label}{algo} rank1": _pct(r.get("rank1"))}
    return BenchResult("read-3a-sim", ctx.book, ctx.vols, m, "cnn_qtw auroc", env={"sim_model": d.get("sim_model") or d.get("model") or "cov-only"})


register(BenchSpec(
    id="read-3a-sim", params=("glyph_match.sim_model",), title="3a 逐对相似度·全唐文（固定候选池、只换相似度函数：生产覆盖分、τ3、融合、CNN）",
    steps=("glyph_match",), owner="CV3", gold={QTW: "char-clustering"}, needs=("gold", "config", "glyph_lib", "torch"),
    primary="cnn_qtw auroc", run=sim_run, score=sim_score, mode="run", cost="light",
    plan=_lib_plan(lambda b: f"samples/{E2E_SHARD[QTW]}/rare.jsonl"), suites=("read", "read-3a"),
    args={"db": "字形库路径（缺省用框架按册钉备好的）", "procs": "进程数（缺省 4）"}))


# ------------------------------------------------------------------ 3a 真实残损（match_pool）
DAMAGED = {SIKU: "glyph-match/damaged-siku-v2", SHIJI: "glyph-match/damaged-shiji"}


def damaged_run(ctx: BenchCtx) -> Path:
    if (s := _need_script(ctx, "eval_match_pool.py")):
        return s
    sim_argv, s = _sim_argv(ctx)
    if s:
        return s
    out = Path(ctx.work) / "match_pool.json"
    argv = [ctx.res["gold"], "--out", str(out), "--workers", ctx.args.get("workers", "4"), *sim_argv]
    _script(ctx, "eval_match_pool.py", argv, "match_pool.log")
    return out


def damaged_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped("read-3a-damaged", ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    h = d["headline"]
    res = d["result"][h["way"]]
    m = {"误放": h["false_same"], "判官": h["way"], "sim_model": d.get("sim_model"), "config_src": _config_src(ctx)}
    for k in ["全部"] + sorted(x for x in res if x != "全部"):
        v = res[k]
        m[f"{k} 首位"] = _pct(v["rank1_rate"])
        m[f"{k} 放行"] = _pct(v["accept_rate"])
    bad = {}
    for x in d["flips"].get(h["way"], []):
        bad[x.split("|", 1)[0]] = "（误放）" in x
    its = _read_jsonl(Path(ctx.res["gold"]) / "items.jsonl")
    _origin_split(m, its, "query_id", {q for q, v in bad.items() if v}, "误放", Path(ctx.res["gold"]))
    items = [{"id": it["query_id"], "ok": it["query_id"] not in bad, "kind": it.get("kind"),
              "false_same": bad.get(it["query_id"], False)} for it in its]
    r = BenchResult("read-3a-damaged", ctx.book, ctx.vols, m, "误放", items=items, n=len(items),
                    env={"sim_model": d.get("sim_model") or "cov-only"})
    return r


register(BenchSpec(
    id="read-3a-damaged", params=("glyph_match.sim_model",), title="3a 真实残损格（误放、首位、放行，分残笔／细笔／对照）", steps=("glyph_match",),
    owner="CV3", gold=DAMAGED, needs=("gold", "config"), primary="误放", run=damaged_run, score=damaged_score, mode="run",
    guards=(Guard("flip_worse", "max", 0),), suites=("read", "read-3a"), item_key="id", item_ok="ok",
    args={"sim_model": "同 read-3a-advset", "workers": "进程数（缺省 4）"}))


# ------------------------------------------------------------------ 3b 形近字组整体（near）
NEAR_SHARD = "glyph-near/bench3b"


def _near_key(gold: Path, book: str) -> str | None:
    """bench.json 的书键（殿本键是书 id 96mid1ogzk、工作区 siku-zongmu），按键或 `ws` 对。"""
    b = json.loads((Path(gold) / "bench.json").read_text(encoding="utf-8"))["books"]
    return next((k for k, v in b.items() if k == book or v.get("ws") == book), None)


def near_plan(gold: Path, book: str, vols: list) -> dict:
    b = json.loads((Path(gold) / "bench.json").read_text(encoding="utf-8"))["books"]
    k = _near_key(gold, book)
    if k is None:
        return {}
    return {v: None for v, x in b[k]["vols"].items() if x["role"] == "test" and (not vols or v in vols)}


def near_run(ctx: BenchCtx) -> Path:
    if (s := _need_script(ctx, "eval_near.py")):
        return s
    key = _near_key(Path(ctx.res["gold"]), ctx.book)
    if key is None:
        raise LookupError("no_gold")
    out, rows = Path(ctx.work) / "near.json", Path(ctx.work) / "near-rows.jsonl"
    data = Path(ctx.res["data"]).parent                    # 分支层（含 <工作区 id>/）
    argv = [ctx.res["gold"], "--out", str(out), "--rows", str(rows), "--data", str(data), "--books", key,
            "--repeat", ctx.args.get("repeat", "50")]
    if ctx.args.get("calib_dir"):
        argv += ["--calib-dir", ctx.args["calib_dir"]]
    if ctx.params:                                         # guji bench ab 的 B 组，如 {"near_knn_pick": "vote"}（缺省 settle，eval_near 模块头）
        argv += ["--params", json.dumps(ctx.params, ensure_ascii=False)]
    _script(ctx, "eval_near.py", argv, "near.log")
    return out


def _near_gold_src(m: dict, gold: Path, bk: str, rep: dict) -> None:
    """冻结格 `label.gold_src`（model／pending／human／unknown／unresolved，dataset bench3b 1.2.0 起）按册计数，写进 m。
    3b 各方法的准确率仍按「全部」算；这里只报各档金标格数，模型／待查格多时再把方法准确率按档拆。"""
    import gzip
    from collections import Counter
    out: dict = {}
    for vol in sorted((rep.get("vols") or {})) or []:
        p = gold / bk / vol / "cells.jsonl.gz"
        if not p.is_file():
            continue
        c: Counter = Counter()
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                lb = (json.loads(line).get("label") or {})
                if lb.get("gold"):
                    c[lb.get("gold_src") or "no_gold_src"] += 1
        out[vol] = dict(c)
    m["金标写入者 格数(按册)"] = out


def near_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped("read-3b-near", ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    bk = next(iter(d["books"]))
    if "error" in d["books"][bk]:
        raise RuntimeError(d["books"][bk]["error"])
    hl = d.get("headline") or []
    # 刻例库方法（book_knn、near_knn）的库含 test 册与人裁放行格：只当护栏（误判照数），不进判对／判出／准确率（CV0 2026-12-01）
    acc_hl = [h for h in hl if not h.get("guard_only")]
    wrong = sum(h.get("wrong") or 0 for h in hl)
    right, decided = (sum(h.get(k) or 0 for h in acc_hl) for k in ("right", "decided"))
    per = {f"{h['method']}:{h['group']}": {k: h.get(k) for k in ("triggered", "scored", "decided", "right", "wrong",
                                                                    "acc", "abstain_rate", "ms_per_cell", "ece")}
           | {"coverage": (h.get("coverage") or {}).get("rate")}
           | {k: h[k] for k in ("guard_only", "test_in_lib", "test_in_lib_how", "lib_cells_from_vol") if k in h} for h in hl}
    rep = d["books"][bk]
    missing = sorted(k for k, v in (rep.get("models") or {}).items() if "error" in v)
    m = {"组内误判": wrong, "判对": right, "判出": decided, "准确率": _pct(right / decided) if decided else None,
         "方法数": len(hl), "缺模型": len(missing), "跳过方法": len(rep.get("skipped_methods") or []),
         "只当护栏的方法": sorted(k for k, v in per.items() if v.get("guard_only")),
         "test_in_lib": sum(h.get("test_in_lib") or 0 for h in hl),
         "by_method": per}
    if missing:
        m["missing_models"] = missing
    _near_gold_src(m, Path(ctx.res["gold"]), bk, rep)
    sk = _near_skips(rep)
    m["跳过方法"] = sk["methods"]
    m["跳过方法 少行上界"] = sk["rows_lost_upper"]
    m["missing_model"] = sk["missing_models"]
    items = _read_jsonl(Path(ctx.work) / "near-rows.jsonl")
    r = BenchResult("read-3b-near", ctx.book, ctx.vols, m, "组内误判", items=items, n=len(items),
                    env={"methods_sha": d.get("methods_sha", {}).get(bk), "skipped_methods": sk["methods"],
                         "skipped_rows_upper": sk["rows_lost_upper"], "models_missing": sk["missing_models"]})
    return r


register(BenchSpec(
    id="read-3b-near", params=("near_knn_pick",), title="3b 形近字组整体（组内误判、判对、弃权、覆盖、ECE、耗时）", steps=("glyph_near",),
    owner="CV3", gold={SIKU: NEAR_SHARD, SHIJI: NEAR_SHARD, QTW: NEAR_SHARD}, needs=("gold", "config"),
    primary="组内误判", run=near_run, score=near_score, mode="run", plan=near_plan,
    guards=(Guard("flip_worse", "max", 0), Guard("缺模型", "max", 0)), suites=("read", "near"),
    item_key="id", item_ok="ok",
    args={"repeat": "每个方法重打一遍比逐位相同的格数（缺省 50，0 不比）；运行覆盖 --params 认 near_knn_pick: settle（缺省）／vote（11-28 旧口径）",
          "calib_dir": "临时校准表根（叠在模型上算 ECE）"}))


# ------------------------------------------------------------------ （旧）生僻字候选（rare_candidates，退役中）
RARE = {SIKU: "char-clustering/samples/004-siku-v2-human", SHIJI: "char-clustering/samples/005-shiji-human",
        QTW: "char-clustering/samples/006-qtw-human"}
RARE_FIRSTSEEN = {QTW: "char-clustering/samples/007-qtw-firstseen"}
RARE_CHARSET = "unicode-cjk-ab"


def _rare_index_missing() -> str | None:
    """emb 检索要的全字表模板索引（`models/<ckpt>/emb_*.npz`）；不在就不跑（现建要几十分钟，且缺了会静默出 0%）。"""
    from ...clustering.charset_spec import base_charset
    from ...clustering.cnn_candidates import DEFAULT_CKPT, CnnCandidates
    inst = CnnCandidates(str(DEFAULT_CKPT))
    if not inst.available:
        if not Path(DEFAULT_CKPT).exists():
            return f"缺 CNN 权重 {DEFAULT_CKPT}（guji model fetch）"
        return "torch 装不上或起不来（uv pip install -e \".[torch]\"；装完 python -c \"import torch\" 自检）"
    # 3c glyph_candidate 读的是发布的全字表向量包（emb_pack），键含 ckpt／字体／代码指纹（12-21 ZM 殿本 28 册：只报笼统 RuntimeError）
    from ...clustering.emb_pack import current_spec, find, version_of
    from ..emb_explain import explain_mismatch
    from ...clustering.font_candidates import font_set_fingerprint
    if find(current_spec()) is None:
        if font_set_fingerprint() == "nofonts":
            return ("fonts/ 里一个字体都没有（字体 12-07 起不进 git）：先 `guji font fetch`，"
                    f"再 `guji cache pull-rare-index --charset {RARE_CHARSET}`")
        return (f"没有与本机同规格的全字表向量包（本机规格 {version_of(current_spec())}）：先 `guji font fetch`、`guji model fetch`，"
                f"再 `guji cache pull-rare-index --charset {RARE_CHARSET}`；仍不行＝本 cv 版本还没发布对应向量包，换到发布过的 cv 版本。"
                f"具体：{explain_mismatch()}")
    _k, f, _x = inst.emb_index_key(base_charset(RARE_CHARSET))
    if not f.exists():
        return (f"缺向量模板索引 {f.name}：先 `guji font fetch` 再 `guji cache pull-rare-index --charset {RARE_CHARSET}`"
                "（索引键含字体指纹，没取字体时键对不上 R2 的包）")
    return None


def rare_index_missing() -> str | None:
    """公开名（manager `land`／`pending add`／`pending cands` 在现算候选字 cands/1 前查前置条件，经 `manager_api.cands_prereq_missing`；2026-11-29）。
    2026-12-21 起并上 4b 填空模型（`preflight.ctx_lm_problem`）：缺 transformers／权重时 cands 只有图像序、`by` 带 noctx，
    汉书等六部书约 4.4 万条待审候选就是这样出的；现在缺了就不现算（`pending cands` 直接报错退出）。read 评测的 `_rare_index_missing` 不并这一项。"""
    return _rare_index_missing() or _ctx_lm_problem()


def _ctx_lm_problem() -> str | None:
    from ...preflight import ctx_lm_problem
    return ctx_lm_problem()


def rare_run(ctx: BenchCtx) -> Path:
    if (s := _need_script(ctx, "eval_oov.py")):
        return s
    if (why := _rare_index_missing()):
        return _skip(ctx, why)
    out, rows = Path(ctx.work) / "oov.json", Path(ctx.work) / "oov-rows.jsonl"
    _script(ctx, "eval_oov.py", ["--bench", ctx.res["gold"], "--items", "rare.jsonl", "--charset", RARE_CHARSET,
                                 "--json", str(out), "--rows", str(rows)], "oov.log")
    return out


def _rare_score(bench_id: str, primary: str, ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped(bench_id, ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    res = d["result"]
    emb = res.get("emb") or {}
    m = {"emb top1": emb.get("top1"), "emb top10": emb.get("top10")}
    for k, v in sorted(res.items()):
        if k.startswith("emb_") and isinstance(v, dict):
            m[f"{k[4:]} top1"], m[f"{k[4:]} top10"] = v.get("top1"), v.get("top10")
    m = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in m.items()}
    m["剔训练重叠"] = d.get("n_train_overlap", 0)        # dataset 打标 train_overlap 的格：不计分，只报个数
    if d.get("n") and not emb.get("top10"):
        raise RuntimeError("emb top10 为 0：多半向量包坏了（静默假数，判失败）")
    items = _read_jsonl(Path(ctx.work) / "oov-rows.jsonl")
    r = BenchResult(bench_id, ctx.book, ctx.vols, m, primary, items=items, n=len(items),
                    env={"ckpt": d.get("ckpt"), "charset": d.get("charset"), "emb": d.get("emb") or d.get("ckpt")})
    return r


def rare_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    return _rare_score("read-rare", "unseen top10", ctx, pred)


def rare_firstseen_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    return _rare_score("read-rare-firstseen", "emb top10", ctx, pred)


_RARE_ARGS = {}
register(BenchSpec(
    id="read-rare", title="（旧）生僻字候选：本书人裁少见字，emb 检索 unicode-cjk-ab 全表前 10 命中（分 unseen／oov）",
    steps=("rare_candidates",), owner="CV3", gold=RARE, needs=("gold", "torch"), primary="unseen top10",
    run=rare_run, score=rare_score, mode="run", cost="heavy", guards=(Guard("flip_worse", "max", 0),),
    suites=("read", "read-rare"), item_key="id", item_ok="ok", args=_RARE_ARGS))
register(BenchSpec(
    id="read-rare-firstseen", title="（旧）生僻字候选：全唐文首次字头格（库例 0–2，Sheldon 逐格选字）emb 前 10",
    steps=("rare_candidates",), owner="CV3", gold=RARE_FIRSTSEEN, needs=("gold", "torch"), primary="emb top10",
    run=rare_run, score=rare_firstseen_score, mode="run", cost="heavy", guards=(Guard("flip_worse", "max", 0),),
    suites=("read", "read-rare"), item_key="id", item_ok="ok", args=_RARE_ARGS))


# ------------------------------------------------------------------ 3a 匹配判据操作点（match_pairs）
PAIRS = {SIKU: "glyph-match/pairs-siku-v2", SHIJI: "glyph-match/pairs-shiji", QTW: "glyph-match/pairs-qtw"}


def pairs_run(ctx: BenchCtx) -> Path:
    if (s := _need_script(ctx, "eval_match_pairs.py")):
        return s
    out, rows = Path(ctx.work) / "pairs.json", Path(ctx.work) / "pairs-rows.jsonl"
    _script(ctx, "eval_match_pairs.py", [ctx.res["gold"], "--out", str(out), "--rows", str(rows)], "pairs.log")
    return out


def pairs_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped("read-3a-pairs", ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    k, bo = d.get("knn") or {}, d.get("best_operating_point") or {}
    m = {"knn 精度": _pct(k.get("precision")), "knn 召回": _pct(k.get("recall")), "knn 误放": k.get("fp"),
         "P≥0.999 最大召回": _pct(bo.get("recall")), "P≥0.999 闸": bo.get("cov_high"), "操作点": d.get("cov_high"),
         "对数": d.get("n_pairs"), "排除对数": d.get("n_pairs_excluded")}
    for og in ("random", "near_form"):
        if isinstance(d.get(og), dict):
            m[f"{og} 误放"] = d[og].get("fp")
    items = _read_jsonl(Path(ctx.work) / "pairs-rows.jsonl")
    r = BenchResult("read-3a-pairs", ctx.book, ctx.vols, m, "knn 精度", items=items, n=len(items), env={"pins": {"glyph_lib": "n/a", "sim_model": "n/a"}})
    return r


register(BenchSpec(
    id="read-3a-pairs", title="3a 匹配判据操作点（knn 对群精度／召回、P≥0.999 下最大召回；random、形近层误放）",
    steps=("glyph_match",), owner="CV3", gold=PAIRS, needs=("gold",), primary="knn 精度", run=pairs_run,
    score=pairs_score, mode="run", guards=(Guard("flip_worse", "max", 0),), suites=("read", "read-3a"),
    item_key="id", item_ok="ok"))


# ------------------------------------------------------------------ 3a 前置：字块归一化回归门（normalize）
def normalize_run(ctx: BenchCtx) -> Path:
    if (s := _need_script(ctx, "eval_normalize.py")):
        return s
    out = Path(ctx.work) / "normalize.json"
    try:
        _script(ctx, "eval_normalize.py", [ctx.res["gold"], "--out", str(out)], "normalize.log")
    except RuntimeError:
        if not out.exists():                               # 回归门没过脚本退出 1，报告照写；没写报告才是跑崩
            raise
    return out


def normalize_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped("read-normalize", ctx, pred)):
        return r
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    g, kd = d["gate"], d.get("known_defect") or {}
    m = {"回归门失败": len(g["failed"]), "回归门通过率": _pct(g["passed"] / g["n"]) if g["n"] else None,
         "已知缺陷层变了": len(kd.get("changed") or [])}
    items = [{"id": s["sample"], "ok": bool(s.get("passed", True)), "status": s.get("status"), "tier": s.get("tier")}
             for s in d.get("samples") or []]
    r = BenchResult("read-normalize", ctx.book, ctx.vols, m, "回归门失败", items=items, n=len(items), env={"pins": {"glyph_lib": "n/a", "sim_model": "n/a"}})
    return r


register(BenchSpec(
    id="read-normalize", title="字块归一化（normalize_patch）golden 回归门：失败样本数、已知缺陷层有没有变",
    steps=("glyph_match",), owner="CV3", gold={SIKU: "char-normalization"}, needs=("gold",), primary="回归门失败",
    run=normalize_run, score=normalize_score, mode="run",
    guards=(Guard("flip_worse", "max", 0), Guard("已知缺陷层变了", "max", 0)), suites=("read", "read-3a"),
    item_key="id", item_ok="ok"))


# ------------------------------------------------------------------ 3e 看图大模型 glyph_vis（触发量＋最小测试集）
VIS_MIN_PER_BOOK = 50


def vis_run(ctx: BenchCtx) -> Path:
    """3b bench 冻结的 test 册（glyph-near/bench3b）：3a 冻结记录＋现场跑 3b 方法 → 3e `glyph_vis.cell_trigger`
    （缺省参数），量触发量；有真字标签的触发格按 id 排序取前 50 个当最小测试集（人裁优先，其次放行字 silver）。
    **不问模型**：答对率缺省读分片里冻结的答案（`vis3e/answers.jsonl`），冻结里没有的格可再从本机看图缓存补
    （`--arg vis_root=<feedback 根> --arg models=a,b`）；都没有就报「待问」格数。"""
    if (s := _need_script(ctx, "eval_near.py")):
        return s
    shard = Path(ctx.res["gold"])
    key = _near_key(shard, ctx.book)
    if key is None:
        raise LookupError("no_gold")
    rows = Path(ctx.work) / "vis-rows.jsonl"
    base = {k: v for k, v in ctx.real_kv("glyph_vis").items() if k != "enabled"}     # 底子＝这本书的 glyph_vis 配置
    vp = {**base, **((ctx.params or {}).get("glyph_vis", ctx.params or {}))}
    _script(ctx, "eval_near.py", [str(shard), "--out", str(Path(ctx.work) / "vis-near.json"), "--vis-rows", str(rows),
                                  "--data", str(Path(ctx.res["data"]).parent), "--books", key, "--repeat", "0",
                                  *(["--vis-params", json.dumps(vp, ensure_ascii=False)] if vp else [])], "vis-near.log")
    return rows


#: 冻结的看图大模型答案（dataset `glyph-near/bench3b/vis3e/answers.jsonl`，2026-11-28 经 Sheldon 同意问过一遍，不再重问）
VIS_ANSWERS = "vis3e/answers.jsonl"
#: 同一批格换了候选的冻结答案（按格 id＋候选对上才用）：men 组截到 3a 前 5（2026-11-29 Sheldon 批问一轮，`cand_cap` 的 ab 用）
VIS_ANSWERS_EXTRA = ("vis3e/answers-men-top5.jsonl",)


def _vis_answers(ctx: BenchCtx, cells: list[dict]) -> tuple[dict, dict]:
    """这些格的答案 → ({格 id: 字或「其他」}, {格 id: 来源})。
    缺省读分片里冻结的 `vis3e/answers.jsonl`（S11 可复现）：格 id、字块图 `img_sha`、提示词哈希、候选四样都对上才算；
    再给 `--arg vis_root=<feedback 根> --arg models=a,b` 时，冻结里没有的格去本机看图缓存补（只当补充）。"""
    try:
        import cv2

        from ...feedback.vis_glyph import answer_of, open_store
        from ...groups import vis_img as V
        from ...utils.image_io import imread
    except Exception:                                    # noqa: BLE001
        return {}, {}
    if not ctx.res.get("gold"):
        return {}, {}
    shard = Path(ctx.res["gold"])
    psha = V.prompt_sha("vis-img-1")
    frozen: dict = {}
    for rel in (VIS_ANSWERS, *VIS_ANSWERS_EXTRA):
        fp = shard / rel
        if fp.is_file():
            for a in _read_jsonl(fp):
                frozen.setdefault(a["id"], []).append(a)
    root, models = ctx.args.get("vis_root"), [m for m in str(ctx.args.get("models", "")).split(",") if m]
    store = None
    if root and models:
        root = Path(root)
        if root.name == "vis_glyph":                     # 给成 <feedback>/vis_glyph 也认：库要的是 feedback 根
            root = root.parent
        store = open_store(root)
    out, src = {}, {}
    for x in cells:
        if not x.get("img"):
            continue
        bk, cid = x["id"].split(":", 1)
        g = imread(str(shard / bk / cid.split(":", 1)[0] / x["img"]), cv2.IMREAD_GRAYSCALE)
        if g is None:
            continue
        sha = V.img_sha(g)
        ck = V.cands_key(x["cands"])
        a = next((a for a in frozen.get(x["id"], []) if a.get("img_sha") == sha and a.get("prompt_sha") == psha
                  and V.cands_key(a.get("cands") or []) == ck), None)
        if a is not None:
            out[x["id"]], src[x["id"]] = answer_of(a), "frozen"
            continue
        got = store.lookup(sha, psha, x["cands"], models) if store is not None else None
        if got is not None:
            out[x["id"]], src[x["id"]] = answer_of(got), "cache"
    return out, src


def vis_minimal(rows: list[dict]) -> list[dict]:
    """触发格 → 最小测试集：有真字标签的，人裁优先、再按 id，取前 `VIS_MIN_PER_BOOK` 个（按 id 排回）。
    「人裁优先」按 `pick`（挂了任何人裁，含会漂移的旧格号人裁）挑，跟 11-28 冻结答案时同一批格；真字按 `truth`
    （旧格号人裁已退回放行字，见 `eval_near.drift_src`）。老 rows 没有 `pick` 时用 `gold`。"""
    lab = sorted((x for x in rows if x.get("truth")), key=lambda x: (not x.get("pick", x["gold"]), x["id"]))
    return sorted(lab[:VIS_MIN_PER_BOOK], key=lambda x: x["id"])


def vis_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if (r := _skipped("read-3e-vis", ctx, pred)):
        return r
    allr = _read_jsonl(Path(pred))
    meta = next((x for x in allr if "_n_cells" in x), {})
    rows = [x for x in allr if "_n_cells" not in x]
    n_cells = meta.get("_n_cells") or 0
    marks: dict = {}
    for x in rows:
        for mk in x["trigger"]:
            marks[mk] = marks.get(mk, 0) + 1
    mini = vis_minimal(rows)
    ans, src = _vis_answers(ctx, mini)
    answered = [x for x in mini if x["id"] in ans]
    right = [x for x in answered if ans[x["id"]] == x["truth"]]
    m = {"触发格": len(rows), "每千格触发": round(1000.0 * len(rows) / n_cells, 2) if n_cells else None,
         "by_mark": marks, "可问组": meta.get("_groups"), "最小测试集 n": len(mini),
         "其中人裁": sum(1 for x in mini if x["gold"]),
         "真字在候选里": round(100.0 * sum(1 for x in mini if x["in_cands"]) / len(mini), 2) if mini else None,
         "已有答案": len(answered), "待问": len(mini) - len(answered),
         "答案来自冻结": sum(1 for v in src.values() if v == "frozen"), "答案来自缓存": sum(1 for v in src.values() if v == "cache"),
         "答对率": round(100.0 * len(right) / len(answered), 2) if answered else None}
    items = [{"id": x["id"], "ok": bool(x["in_cands"]) if x["id"] not in ans else ans[x["id"]] == x["truth"],
              "trigger": x["trigger"], "answered": x["id"] in ans} for x in mini]
    return BenchResult("read-3e-vis", ctx.book, ctx.vols, m, "触发格", items=items, n=len(items), env={"pins": {"glyph_lib": "n/a", "sim_model": "n/a"}})


register(BenchSpec(
    id="read-3e-vis", params=("glyph_vis", "flat:glyph_vis"), title="3e 看图大模型 glyph_vis（缺省参数下的触发量；最小测试集 50 格的候选覆盖与答对率，答案缺省读冻结的 vis3e/answers.jsonl）",
    steps=("glyph_vis",), owner="CV3", gold={SIKU: NEAR_SHARD, "siku-zongmu": NEAR_SHARD, SHIJI: NEAR_SHARD, QTW: NEAR_SHARD},
    needs=("gold", "config"), primary="触发格", run=vis_run, score=vis_score, mode="run", plan=near_plan,
    guards=(Guard("flip_worse", "max", 0),), suites=("read",), item_key="id", item_ok="ok",
    args={"vis_root": "看图缓存所在的 feedback 根（或其下 vis_glyph 目录），冻结答案里没有的格从这里补；缺省只读冻结答案",
          "models": "认哪些模型值的答案，逗号分隔（对话判的写 session:<名>）"}))


# ------------------------------------------------------------------ 识字收尾 glyph_analyzer 整步（final）
FINAL_GOLD = "char-candidates"
#: char-candidates 的格图大多指向三书人裁分片里的 crops（路径相对 dataset 根）：干净机（执行机）只稀疏检出 gold，
#: 这些要经 `gold_extra` 一并取（11-28 执行机 read-final 缺 005-shiji-human/crops 跑崩）
FINAL_CROPS = (*RARE.values(), *RARE_FIRSTSEEN.values())
#: 测试集 items 里的书 id（殿本框架书 id 两种写法都认）
FINAL_ITEM_BOOK = {SIKU: SIKU, "siku-zongmu": SIKU, SHIJI: SHIJI, QTW: QTW}
FINAL_KS = (1, 3, 10)


def _final_u(ctx: BenchCtx) -> list[dict]:
    """未定格：char-candidates 乙层（发过待审卡、之后有人裁的格）＋甲层（三书人裁难格）。
    每格按产线收尾 `glyph_analyzer.merge_cell` 汇总：3a＝发卡时冻结的库前 5（乙层；甲层的 3a 是人裁入库后现跑的，
    金标已在库，不用），3c＝现场 r5 全字表（`glyph_candidate.rank_cell`，同产线参数），收尾取 3c 前 10 并进来。
    3b 不在这一路（卡片集没冻 3b 方法要的字块图）；收尾 p 的校准看 `_final_e`。"""
    from types import SimpleNamespace as NS

    from ...steps.glyph_analyzer import merge_cell
    from ...steps.glyph_candidate import GlyphCandidateParams, rank_cell
    from .. import cands_bench as CB
    root = Path(ctx.res["gold"])
    bk = FINAL_ITEM_BOOK.get(ctx.book, ctx.book)
    rows = [r for r in _read_jsonl(root / "items.jsonl") if r["book"] == bk]
    lim = int(ctx.args.get("limit", 0) or 0)
    if lim:
        rows = rows[:lim]
    nonchar: dict = {}
    for r in rows:
        if r["expected"]["status"] != "char":
            k = f"{r['layer']}:{r['expected']['status']}"
            nonchar[k] = nonchar.get(k, 0) + 1
    n_ov = sum(1 for r in rows if r["expected"]["status"] == "char" and r["stratum"].get("train_overlap"))
    if n_ov:
        nonchar["-:剔训练重叠"] = n_ov                    # 疑与模型训练例同一物理字（dataset 打标）：不计分，只报个数
    rows = [r for r in rows if r["expected"]["status"] == "char" and r["expected"].get("char")
            and not r["stratum"].get("selfcheck_flag") and not r["stratum"].get("train_overlap")]
    if not rows:
        return []
    from ..gold_origin import ModelBatches, classify
    mb = ModelBatches.from_gold_path(root / "items.jsonl")   # 写入者：model／human／unknown／unresolved（CV4 共用函数）
    img = CB.Image(root.parent)                          # 字块图路径相对 dataset 根
    S = img.sims(rows)
    gp = GlyphCandidateParams(**{k: v for k, v in ctx.real_kv("glyph_candidate").items() if k != "enabled"})
    a_topk = int(ctx.real_kv("glyph_analyzer").get("topk", 5))      # 收尾列几个 3a 候选：书配置，没写＝Step 默认 5
    out = []
    for r in rows:
        s = S.get(r["id"])
        if s is None:
            continue
        g = r["expected"]["char"]
        lib = ([(y["c"], float(y["s"])) for y in (r["input"].get("card") or {}).get("lib_top") or []]
               if r["layer"] == "B" else [])
        cand, fam = rank_cell(s, img.chars, img.pack.index, img.family, gp.topk, gp.fam_top, gp.fam_after)
        mrec = NS(id=r["id"], slot=0, sub="", char=lib[0][0] if lib else None, cov=None, candidates=lib)
        fr = merge_cell(mrec, None, {}, a_topk, "frozen", cand_rec=NS(ran=True, cands=cand, fam_of=fam))
        final = [x.char for x in fr.cands]
        out.append({"id": r["id"], "layer": r["layer"], "truth": g, "rank": CB.rank(final, g),
                    "rank_a": CB.rank([c for c, _ in lib], g) if lib else None,
                    "rank_c": CB.rank([c for c, _ in cand[:10]], g), "n_cands": len(final),
                    "gold_eq_ref": r["stratum"].get("gold_eq_ref"), "origin": classify(r, mb)})
    (ctx.work / "final-u-meta.json").write_text(json.dumps({"nonchar": nonchar, "gold_origin": mb.info(), "emb": str(
        getattr(img.pack, "version", None) or getattr(img.pack, "spec", ""))}, ensure_ascii=False), encoding="utf-8")
    return out


#: 测试集里冻结的 3b 临时校准表（金标未标、属临时校准；dataset #130），read-final 缺省读它算 ECE(临时表)
FINAL_CALIB = "calib-tmp"


def _final_calib_dir(ctx: BenchCtx, shard: Path) -> str | None:
    """`--arg calib_dir=` 给了用它（空串＝不用临时表）；没给用测试集冻结的 `<shard>/calib-tmp`（有才用）。"""
    if "calib_dir" in (ctx.args or {}):
        return ctx.args["calib_dir"] or None
    d = shard / FINAL_CALIB
    return str(d) if d.is_dir() else None


def _near_skips(rep: dict) -> dict:
    """3b 方法因缺模型／缺书级文件被跳过时的记录（CV3 12-22：殿本缺 siku-zongmu 目录别名，book_knn:men 静默跳过，
    触发格 E 行少了 616，n 对不上 12-01 基线却没人知道）。rep＝eval_near 一本书的报告；
    返回 {"methods": ["book_knn:men（missing_model）"…], "missing_models": 个数, "rows_lost_upper": 这些方法所在组在 test 册触发的格数（少行上界）}。"""
    bad = {k: v.get("error") for k, v in (rep.get("models") or {}).items() if v.get("error")}
    lost = 0
    for vs in (rep.get("per_vol") or {}).values():
        if vs.get("role") != "test":
            continue
        for k in bad:
            gid = k.split(":", 1)[1] if ":" in k else k
            lost += int(((vs.get("groups") or {}).get(gid) or {}).get("triggered") or 0)
    sk = list(rep.get("skipped_methods") or [])
    return {"methods": [f"{k}（{e}）" for k, e in bad.items()] + sk, "missing_models": len(bad), "rows_lost_upper": lost}


def _final_e(ctx: BenchCtx) -> tuple[list[dict] | None, str | None]:
    """收尾 p 的校准：3b bench 冻结的 test 册（glyph-near/bench3b），被触发的格过 `eval_near.py --final-rows`
    （产线 merge_cell＋各方法带的校准表）。标签是 silver（人裁优先，否则第四步放行字，去掉 3b 自己的放行通道）。"""
    ds = Path(ctx.res.get("dataset") or "")
    shard = ds / NEAR_SHARD
    if not (shard / "bench.json").is_file():
        return None, f"dataset 里没有 {NEAR_SHARD}"
    if not ctx.res.get("data"):
        return None, "没取中心库数据目录（3b 方法模型与校准表在那里）"
    key = _near_key(shard, ctx.book)
    if key is None:
        return None, f"{NEAR_SHARD} 没有这本书"
    if not (SCRIPTS / "eval_near.py").is_file():
        return None, "cv 仓里没有 scripts/eval_near.py"
    rows = Path(ctx.work) / "final-e-rows.jsonl"
    _script(ctx, "eval_near.py", [str(shard), "--out", str(Path(ctx.work) / "final-near.json"), "--final-rows", str(rows),
                                  "--data", str(Path(ctx.res["data"]).parent), "--books", key, "--repeat", "0",
                                  *(["--no-oog"] if str(ctx.args.get("oog", "1")) in ("0", "no", "off", "false") else []),
                                  *(["--calib-dir", str(cd)] if (cd := _final_calib_dir(ctx, shard)) else [])], "final-near.log")
    try:
        rep = json.loads((Path(ctx.work) / "final-near.json").read_text(encoding="utf-8"))["books"][key]
        (Path(ctx.work) / "final-skips.json").write_text(json.dumps(_near_skips(rep), ensure_ascii=False), encoding="utf-8")
    except (OSError, KeyError, ValueError):
        pass
    return _read_jsonl(rows), None


def final_run(ctx: BenchCtx) -> Path:
    u = _final_u(ctx)       # --params 只作用在未定格这一路，且只有 _final_u 真读的键：收尾 topk、3c 的 topk／fam_top／fam_after
    try:
        e, why = _final_e(ctx)
    except RuntimeError as ex:                           # 3b 那一路跑崩不连累未定格那一路，记下原因
        e, why = None, f"eval_near 失败：{str(ex)[:300]}"
    if not u and e is None:
        raise LookupError("no_gold")
    out = Path(ctx.work) / "final.json"
    out.write_text(json.dumps({"u": u, "e": e, "e_skip": why}, ensure_ascii=False), encoding="utf-8")
    return out


def _ece(conf: list[float], ok: list[bool], bins: int = 10) -> float | None:
    """同 `scripts/eval_near.py` 的 ECE（等宽 10 箱；分全 ≥0.5 时从 0.5 起分箱）。"""
    if not conf:
        return None
    lo = 0.5 if min(conf) >= 0.5 else 0.0
    w = (1.0 - lo) / bins
    tot = 0.0
    for b in range(bins):
        idx = [i for i, c in enumerate(conf) if min(bins - 1, max(0, int((c - lo) / w))) == b]
        if idx:
            tot += len(idx) / len(conf) * abs(sum(ok[i] for i in idx) / len(idx) - sum(conf[i] for i in idx) / len(idx))
    return round(tot, 4)


def final_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    d = json.loads(Path(pred).read_text(encoding="utf-8"))
    u, e = d["u"] or [], d["e"]
    meta_p = Path(ctx.work) / "final-u-meta.json"
    meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}

    def pct(xs, key, k):
        return round(100.0 * sum(1 for x in xs if x.get(key) and x[key] <= k) / len(xs), 2) if xs else None
    m: dict = {}
    b = [x for x in u if x["layer"] == "B"]
    a = [x for x in u if x["layer"] == "A"]
    m["未定格 n"] = len(b)
    for k in FINAL_KS:
        m[f"未定格 前{k}"] = pct(b, "rank", k)
    m["未定格 只3a 前1"] = pct(b, "rank_a", 1)              # 对照：收尾之前，只看 3a 库前 5
    m["未定格 只3a 前5"] = pct(b, "rank_a", 5)
    hard = [x for x in b if x.get("gold_eq_ref") is False]  # 金标 ≠ 参校字：真难题
    m["未定格·非参校 n"] = len(hard)
    m["未定格·非参校 前10"] = pct(hard, "rank", 10)
    m["难格 n"] = len(a)                                     # 甲层：3a 泄漏不用，只有 3c 一路，作对照
    m["难格 前10"] = pct(a, "rank", 10)
    m["非字格"] = meta.get("nonchar") or {}
    # 金标写入者（cv eval/gold_origin）：「全部」＝上面各数；「去掉模型写的」以下面为准；unknown／unresolved 单列、不并进真人
    from collections import Counter
    org = Counter(x.get("origin", "unresolved") for x in u)
    m["金标写入者 格数"] = dict(org)               # model／pending／human／unknown／unresolved（cv gold_origin，CV4）
    m["金标名单"] = meta.get("gold_origin")
    nm = [x for x in u if x.get("origin") != "model"]
    m["未定格 n(去掉模型写的)"] = sum(1 for x in nm if x["layer"] == "B")
    for k in FINAL_KS:
        m[f"未定格 前{k}(去掉模型写的)"] = pct([x for x in nm if x["layer"] == "B"], "rank", k)
    m["难格 前10(去掉模型写的)"] = pct([x for x in nm if x["layer"] == "A"], "rank", 10)
    np_ = [x for x in u if x.get("origin") not in ("model", "pending")]    # 待查批次未定性：再去掉的口径
    m["未定格 n(去掉模型和待查)"] = sum(1 for x in np_ if x["layer"] == "B")
    for k in FINAL_KS:
        m[f"未定格 前{k}(去掉模型和待查)"] = pct([x for x in np_ if x["layer"] == "B"], "rank", k)
    m["难格 前10(去掉模型和待查)"] = pct([x for x in np_ if x["layer"] == "A"], "rank", 10)
    items = [{"id": f"U:{x['id']}", "ok": bool(x["rank"] and x["rank"] <= 10), "rank": x["rank"], "layer": x["layer"]}
             for x in u]
    if e is not None:
        # 整步口径：收尾给了 p 的格全算（真字可能在组外：组内两类的校准表对组外真字照样给高 p）；
        # 组内口径：只算真字落在该组方法能分的字里的格（同 read-3b-near 的 ECE）
        fp = [x for x in e if x["p"] is not None]
        fi = [x for x in fp if x.get("p_in_scope")]
        m["p 覆盖格"] = len(fp)
        m["ECE"] = _ece([x["p"] for x in fp], [bool(x["ok_p"]) for x in fp])
        m["ECE(组内)"] = _ece([x["p"] for x in fi], [bool(x["ok_p"]) for x in fi])
        m["p 首位对率"] = round(100.0 * sum(bool(x["ok_p"]) for x in fp) / len(fp), 2) if fp else None
        tp = [t for x in e for t in x["tmp"]]
        ti = [t for t in tp if t.get("in_scope")]
        m["p_tmp 覆盖格"] = len(tp)                          # 临时表（只排序展示、不放行，Sheldon 11-28）
        m["ECE(临时表)"] = _ece([t["p"] for t in tp], [bool(t["ok"]) for t in tp])
        m["ECE(临时表·组内)"] = _ece([t["p"] for t in ti], [bool(t["ok"]) for t in ti])
        m["p_tmp 首位对率"] = round(100.0 * sum(bool(t["ok"]) for t in tp) / len(tp), 2) if tp else None
        m["多组都出p 格"] = sum(1 for x in e if x["multi_p"])
        m["触发格 首位对率"] = round(100.0 * sum(1 for x in e if x["rank"] == 1) / len(e), 2) if e else None
        items += [{"id": f"E:{x['id']}", "ok": x["rank"] == 1, "p": x["p"]} for x in e]
    else:
        m["ECE 跳过"] = d.get("e_skip")
    sk_p = Path(ctx.work) / "final-skips.json"
    sk = json.loads(sk_p.read_text(encoding="utf-8")) if sk_p.is_file() else {"methods": [], "missing_models": 0, "rows_lost_upper": 0}
    m["跳过方法"] = sk["methods"]
    m["跳过方法 少行上界"] = sk["rows_lost_upper"]
    m["missing_model"] = sk["missing_models"]               # manager 闸读它：>0 不当基线（GM2 12-22）
    # read-final 的未定格／难格来自 char-candidates，E 行来自 bench3b 的 test 册，都不随 --vol 变：不贴册标签，免得误导
    return BenchResult("read-final", ctx.book, [], m, "未定格 前10", items=items, n=len(items),
                       env={"emb": meta.get("emb"), "skipped_methods": sk["methods"], "skipped_rows_upper": sk["rows_lost_upper"],
                            "models_missing": sk["missing_models"], "vols_ignored": list(ctx.vols or [])})


register(BenchSpec(
    id="read-final", params=("glyph_analyzer.topk", "glyph_candidate.topk", "glyph_candidate.fam_top", "glyph_candidate.fam_after"), title="识字收尾 glyph_analyzer 整步（未定格前 1／前 10、p 的 ECE）", steps=("glyph_analyzer",),
    owner="CV3", gold={SIKU: FINAL_GOLD, "siku-zongmu": FINAL_GOLD, SHIJI: FINAL_GOLD, QTW: FINAL_GOLD},
    gold_extra=(*FINAL_CROPS, NEAR_SHARD), needs=("gold", "torch", "config"), primary="未定格 前10", run=final_run, score=final_score, mode="run",
    guards=(Guard("flip_worse", "max", 0),), suites=("read",), item_key="id", item_ok="ok",
    args={"limit": "未定格那一路只跑前 N 格（冒烟，缺省全部）", "oog": "收尾 oog_norm（缺省开，同产线）；0＝关着算，比开关前后用",
          "calib_dir": "临时校准表根（<工作区 id>/<模型相对路径>.calib.json）；缺省读测试集冻结的 glyph-near/bench3b/calib-tmp，给空串不用"}))


# ------------------------------------------------------------------ 3d 其他特征 cell_traits（最小测试集）
TRAITS_FEC = "char-segmentation/frame-end-crop"
TRAITS_THR = 0.5                                         # 原始分 0.5≈现行判法门槛（不是概率）
#: 待审卡上人裁的非字状态 → 3d 哪个键该亮（`seg` 切坏→cut；插图／非字／残损→blank）
TRAITS_CARD = {"seg": "cut", "figure": "blank", "unrec": "blank", "notchar": "blank", "damaged": "blank"}
#: dataset 3d 人裁金标（Sheldon 11-29，每键一个子目录，v1.1 起带冻结字块图）
TRAITS_GOLD = "cell-traits/gold"
#: 单格小图上量不出的键：产线里 cut／merged 取切字质量模型 cellq 的分（要整页原图、邻格框）或同字参照，blank 取 3a 置信，
#: 小图一路都没有，分恒近 0。以前照报「检出 0」，看着像判法全错（SCADA 2026-12、已知问题清单 2027-01-01），现报 None。
TRAITS_NEED_CTX = frozenset({"cut", "merged", "blank"})
#: A/B 可调的判法参数（`--params '{"residue_touch": true}'`，也认 `{"cell_traits": {...}}`）
TRAITS_PARAMS = ("residue_touch",)


def _traits_params(ctx: BenchCtx) -> dict:
    p = dict(ctx.params or {})
    p = dict(p.get("cell_traits") or p)
    bad = set(p) - set(TRAITS_PARAMS)
    if bad:
        raise ValueError(f"read-3d-traits 不认的参数：{sorted(bad)}（只认 {TRAITS_PARAMS}）")
    kv = ctx.real_kv("cell_traits")                 # 底子＝这本书的 cell_traits 配置（没给工作区＝Step 默认）
    return {**{k: v for k, v in kv.items() if k in TRAITS_PARAMS}, **p}


def _traits_score(patch, end=None, ref=None, residue_touch=False):
    from ...clustering import cell_traits as T
    sh = T.patch_shape(patch, residue_touch)
    s, _ev = T.score_cell(patch, sh, end=end, ref=ref, period=1.0 if ref else 0.0, residue_touch=residue_touch)
    return s, sh


def traits_run(ctx: BenchCtx) -> Path:
    """两把尺子，都只用冻结的字块图跑 `clustering.cell_traits.score_cell`（3d 的判法本体），不要整页产物：
    - 殿本 `frame-end-crop`（列端字块，Sheldon 11-04/05 看图单点：干净／带框／切笔）：border 用 img 口径（只看图），
      cut 用 ref 口径（尺子给的全册同字墨高比当参照；产线只取本页参照，偏乐观）；
    - 三书 `char-candidates` 乙层（发过待审卡、之后有人裁的格，卡上那张单格图）：人裁「切坏」→ cut、「插图／非字／残损」
      → blank，人裁是字的格当负例。只看图（没有切线穿墨、同字参照、格高、页内墨量），cut／blank 量不出，只数正例、检出报 None；
    - `cell-traits/gold`（史記、殿本，Sheldon 11-29 逐键看图点是／否）：冻结字块图只看图，量各键 ≥0.5 的检出／误报；
      cut／merged 量不出报 None（`TRAITS_NEED_CTX`）（stain 靠整页墨点密度与印框，只看图量不出，不报）。"""
    import cv2

    from ...utils.image_io import imread
    ds = Path(ctx.res.get("dataset") or Path(ctx.res["gold"]).parents[1])
    lim = int(ctx.args.get("limit", 0) or 0)
    tp = _traits_params(ctx)
    rt = bool(tp.get("residue_touch"))
    rows: list[dict] = []
    fec = ds / TRAITS_FEC
    if FINAL_ITEM_BOOK.get(ctx.book) == SIKU and (fec / "items.jsonl").is_file():
        for it in _read_jsonl(fec / "items.jsonl"):
            end = "top" if it["anchor"]["end"] == "top" else "bottom"
            for ver, c in it["expected"]["crops"].items():
                lab = c.get("label")
                if lab not in ("clean", "frame", "cut"):
                    continue
                g = imread(str(fec / c["file"]), cv2.IMREAD_GRAYSCALE)
                if g is None:
                    continue
                s_img, sh = _traits_score(g, end=end, residue_touch=rt)
                ratio = it["input"].get(f"ratio_{ver}")
                ref = (sh["h"] / ratio, 0.0, 5, 0.0) if ratio and sh["h"] else None
                s_ref = _traits_score(g, end=end, ref=ref, residue_touch=rt)[0] if ref else None
                rows.append({"id": f"F:{it['id']}:{ver}", "set": "fec", "label": lab, "img": s_img, "ref": s_ref})
    cc = ds / FINAL_GOLD
    bk = FINAL_ITEM_BOOK.get(ctx.book, ctx.book)
    if (cc / "items.jsonl").is_file():
        items = [r for r in _read_jsonl(cc / "items.jsonl") if r["book"] == bk and r["layer"] == "B"]
        if lim:
            items = items[:lim]
        for r in items:
            st = r["expected"]["status"]
            if st != "char" and st not in TRAITS_CARD:
                continue
            g = imread(str(ds / r["crop"]["path"]), cv2.IMREAD_GRAYSCALE)
            if g is None:
                continue
            rows.append({"id": f"K:{r['id']}", "set": "card", "label": st, "img": _traits_score(g, residue_touch=rt)[0], "ref": None})
    tg = ds / TRAITS_GOLD
    for key in ("border", "residue", "cut", "merged", "blank"):
        f = tg / key / "items.jsonl"
        if not f.is_file():
            continue
        for r in _read_jsonl(f):
            if r["book"] != bk or r.get("label") is None or not r.get("crop"):
                continue
            g = imread(str(tg / key / r["crop"]["path"]), cv2.IMREAD_GRAYSCALE)
            if g is None:
                continue
            sc, sh = _traits_score(g, residue_touch=rt)
            rows.append({"id": f"G:{key}:{r['book']}:{r['cell']}", "set": "gold", "key": key, "label": bool(r["label"]),
                         "img": sc, "ref": None, "w": float(r.get("stratum_weight") or 1.0), "seen_as": r.get("seen_as"),
                         "speck": sh.get("speck")})
    if not rows:
        raise LookupError("no_gold")
    out = Path(ctx.work) / "traits.json"
    out.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return out


def traits_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    rows = json.loads(Path(pred).read_text(encoding="utf-8"))
    t = TRAITS_THR

    def rate(xs, pred_):
        return round(100.0 * sum(1 for x in xs if pred_(x)) / len(xs), 2) if xs else None
    m: dict = {}
    items = []
    f = [x for x in rows if x["set"] == "fec"]
    if f:
        pos_b, neg_b = [x for x in f if x["label"] == "frame"], [x for x in f if x["label"] != "frame"]
        fr = [x for x in f if x["ref"] is not None]
        pos_c, neg_c = [x for x in fr if x["label"] == "cut"], [x for x in fr if x["label"] != "cut"]
        m.update({"列端 n": len(f), "border 检出": rate(pos_b, lambda x: x["img"]["border"] >= t),
                  "border 误报": rate(neg_b, lambda x: x["img"]["border"] >= t),
                  "cut 检出(参照)": rate(pos_c, lambda x: x["ref"]["cut"] >= t),
                  "cut 误报(参照)": rate(neg_c, lambda x: x["ref"]["cut"] >= t)})
        for x in f:
            key, sc = ("border", x["img"]) if x["label"] != "cut" else ("cut", x["ref"] or x["img"])
            hit = sc[key] >= t
            items.append({"id": x["id"], "ok": hit if x["label"] in ("frame", "cut") else
                          (x["img"]["border"] < t and (x["ref"] or x["img"])["cut"] < t), "label": x["label"]})
    k = [x for x in rows if x["set"] == "card"]
    neg = [x for x in k if x["label"] == "char"]
    m["卡·字 n"] = len(neg)
    m["卡·误报率"] = rate(neg, lambda x: max(x["img"].values()) >= t)       # 人裁是字、3d 有键 ≥0.5
    for key in ("cut", "blank"):                        # 只看图量不出（TRAITS_NEED_CTX）：报 None，不报 0
        m[f"卡·{key} 正例 n"] = sum(1 for x in k if TRAITS_CARD.get(x["label"]) == key)
        m[f"卡·{key} 检出"] = None
    m["卡·误报 by_key"] = {key: sum(1 for x in neg if x["img"].get(key, 0) >= t) for key in sorted({kk for x in k for kk in x["img"]})}
    for x in k:
        if TRAITS_CARD.get(x["label"]) is None:         # 正例（cut／blank）量不出，不进逐条对错
            items.append({"id": x["id"], "ok": max(x["img"].values()) < t, "label": x["label"]})
    gd = [x for x in rows if x["set"] == "gold"]
    for key in sorted({x["key"] for x in gd}):
        xs = [x for x in gd if x["key"] == key]
        pos, neg = [x for x in xs if x["label"]], [x for x in xs if not x["label"]]
        hit = [x for x in xs if x["img"][key] >= t]
        m[f"金标·{key} n"] = len(xs)
        if key in TRAITS_NEED_CTX:
            m[f"金标·{key} 检出"] = None
            continue
        m[f"金标·{key} 检出"] = rate(pos, lambda x, key=key: x["img"][key] >= t)
        m[f"金标·{key} 误报"] = rate(neg, lambda x, key=key: x["img"][key] >= t)
        m[f"金标·{key} 亮格"] = len(hit)
        if key == "residue":                             # 看图复核为污点的格（seen_as，CV3 非人裁）亮了几格
            m["金标·residue 亮格中污点"] = sum(1 for x in hit if x.get("seen_as") == "stain")
        for x in xs:
            items.append({"id": x["id"], "ok": (x["img"][key] >= t) == x["label"], "label": f"{key}:{x['label']}"})
    return BenchResult("read-3d-traits", ctx.book, ctx.vols, m, "卡·误报率", items=items, n=len(items), env={"pins": {"glyph_lib": "n/a", "sim_model": "n/a"}})


register(BenchSpec(
    id="read-3d-traits", params=("residue_touch", "cell_traits.residue_touch"), title="3d 其他特征 cell_traits（最小测试集：殿本列端尺子＋三书待审卡人裁非字格；原始分 ≥0.5 的检出／误报）",
    steps=("cell_traits",), owner="CV3", gold={SIKU: TRAITS_FEC, "siku-zongmu": TRAITS_FEC, SHIJI: FINAL_GOLD, QTW: FINAL_GOLD},
    gold_extra=(FINAL_GOLD, *FINAL_CROPS, TRAITS_GOLD), needs=("gold", "config"), primary="卡·误报率", run=traits_run, score=traits_score, mode="run",
    guards=(Guard("flip_worse", "max", 0),), suites=("read",), item_key="id", item_ok="ok",
    args={"limit": "待审卡那一路只取前 N 张（冒烟）"}))


# ------------------------------------------------------------------ 老评测器里不再接的（deprecated）
def _gone(ctx: BenchCtx) -> Path:
    raise RuntimeError("deprecated bench，不跑")


def _gone_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    raise RuntimeError("deprecated bench，不跑")


#: 11-28 在云端会话逐个试跑过（ai-team domain/CV/CV3/bench盘点-2026-11-28.md 第四节）。登记同名 bench 后
#: manager 老评测器清单不再列它，`guji bench list` 显示理由；分片留在测试集仓不删。
_SUPERSEDED = "；现行量法见 read-3a-e2e（match_bench）、read-3a-pairs、read-3a-advset"
_RARE_GONE = ("；旧生僻字候选 rare_candidates 退役中（读口迁 3c），按图候选召回由 read-3c-cands（3c r5 全字表）"
              "与 read-rare（三书人裁 unseen／oov 层）量")
_DEPRECATED = {
    "match_triplets": ("glyph-match/triplets", "3a 三元组排序（殿本 09 月旧集，只量排序）",
                       "能跑（4 秒），但集是殿本 vol01–02 旧库的三元组，排序由 match_bench 的 rank1 按三书量" + _SUPERSEDED),
    "match_pairs": ("glyph-match/pairs", "3a 匹配阈值（殿本旧集，不分书）",
                    "能跑，已由按书的 pairs-siku-v2／shiji／qtw（read-3a-pairs）取代" + _SUPERSEDED),
    "guard_ceiling": ("glyph-match/triplets", "3a 护栏天花板",
                      "研究工具，不是回归集：要先手跑 eval_match_pairs --dump 出 npz，注册表跑不起"),
    "db_match": ("char-clustering", "3a 库匹配（旧协议，殿本 vol01–02）",
                 "能跑（4 分钟），只报覆盖率、没有分母，量法已由 match_bench（归一图端到端，按书留一）取代" + _SUPERSEDED),
    "db_match_books": ("char-clustering", "3a 库匹配·三书人裁（册内增量协议）",
                       "能跑（3 分钟），只报覆盖率；同一批三书人裁分片由 match_bench 量 same 精度与 novel 误放" + _SUPERSEDED),
    "rare_char": ("rare-char", "（旧）生僻字识别", "要整理本语料，干净环境跑不起" + _RARE_GONE),
    "zero_shot": ("glyph-bench", "（旧）零样本拆字识别", "只出样本数 n、解析不到指标（研究脚本）" + _RARE_GONE),
    "zero_shot_fusion": ("glyph-bench", "（旧）零样本融合", "要整理本语料，干净环境跑不起" + _RARE_GONE),
    "oov": ("glyph-bench", "（旧）类外字 emb 检索（cache/oov_bench 314 条）",
            "要先建全字表向量索引，900 秒超时；同口径由 read-rare 的 oov 层按三书量" + _RARE_GONE),
    "degradation": ("glyph-bench", "（旧）退化稳定性（oov_bench 加模糊、断墨等）",
                    "能跑（7 分钟），但集是 09 月殿本库长出的 314 条、只出整体数没有逐条结果；真实残损由 read-3a-damaged 量" + _RARE_GONE),
    "struct_rerank": ("rare-char", "（旧）部件袋重排", "要 OCR 引擎或 GPU，干净环境跑不起" + _RARE_GONE),
    "struct_heads": ("rare-char", "（旧）结构头", "要 OCR 引擎或 GPU，干净环境跑不起" + _RARE_GONE),
}

for _id, (_shard, _what, _why) in _DEPRECATED.items():
    register(BenchSpec(id=_id, title=f"（旧）{_what}" if not _what.startswith("（旧）") else _what, steps=(),
                       owner="CV3", gold={}, needs=(), primary="", run=_gone, score=_gone_score, deprecated=_why))
