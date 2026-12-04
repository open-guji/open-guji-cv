"""bench 取「这本书真实配置」的唯一入口（CV0 2026-11-30 定：bench 一律按书的真实配置跑，不在脚本里写死参数）。

入口只有两个名字（都在 `BenchCtx` 上）：`ctx.real_params(step, 册)` 给参数对象、`ctx.real_kv(step, 册)` 给可序列化的显式键
（传子进程脚本用），另有 `ctx.config_src(册)` 记来源。本模块是它们的实现，给出与 `guji pipeline` 同一份的参数：Step 默认 < 管线 yaml < 套书缺省 < 配置组／书层
缺省 < 册 yaml `params:`（`core.pipeline.resolve_params`），再叠 bench 的运行覆盖（`guji bench ab` 的 B 组）。
bench 脚本要换的只有「资源」（字形库路径、输出目录），不是算法参数。

写新 bench 的规矩：算法参数（门槛、k、模型、开关）一律从这里拿；确实要脱离书配置量的（如方法研究 bench 用冻结的
组表），在登记项 title 或模块头写明「不按书配置」及理由，并在结果里记 `config_src`。
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

#: 资源类字段：跟着机器和库版本走，不算算法参数；bench 自己填，不从册配置抄
RESOURCE_KEYS = ("db_path", "db_fingerprint", "sim_model_sha", "stages_sha", "methods_sha", "borrow_fingerprint")


@contextmanager
def _env(ws: Path, data_home: Path | None):
    old = {k: os.environ.get(k) for k in ("GUJI_WORKSPACE", "GUJI_DATA_HOME")}
    os.environ["GUJI_WORKSPACE"] = str(ws)
    if data_home is not None:
        os.environ["GUJI_DATA_HOME"] = str(data_home)
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def config_vol(books_dir: Path | str | None, vols=None, want: str | None = None) -> str | None:
    """取哪一册的配置：点名的 `want` > bench 这次跑的第一册 > `books/` 里排第一的册 yaml。没有册 yaml 返回 None。"""
    books = Path(books_dir) if books_dir else None
    have = sorted(p.stem for p in books.glob("*.yaml")) if books and books.is_dir() else []
    if not have:
        return None
    from .bench import vol_mapper
    canon = vol_mapper(have, books)                      # 金标里的旧册名（殿本 vol02）按册 yaml aliases 归到现名（02）
    for v in (want, *(vols or [])):
        if v and (c := canon(str(v))) in have:
            return c
    return have[0]


def step_kv(books_dir: Path | str, vol: str, step: str, overrides: dict | None = None, *,
            ws: Path | str | None = None, data_home: Path | str | None = None, pipeline: str | None = None) -> dict:
    """这册书 `step` **显式写出来的参数**（各层合并后的字典，去掉资源类字段）；`overrides`＝`{step: {键: 值}}` 运行覆盖
    （不是 Step 名的键、值不是字典的项不理：有的 bench 的 `--params` 是它自己的平铺旋钮）。

    合并与 `core.pipeline.resolve_params` 逐行相同（`tests/eval/test_bench_framework.py` 守着两边相等），只是不建参数对象：
    建对象要模型文件在本机（`sim_model_sha` 现算），而 bench 得先知道配置里写了哪个模型才能去取。"""
    import open_guji_cv.steps  # noqa: F401  —— 触发 Step 注册
    from ..core.book import load_book
    from ..core.pipeline import base_params, pipeline_for, rehome_params
    from ..core.step import STEPS
    books_dir = Path(books_dir)
    with _env(Path(ws) if ws else books_dir.parent, Path(data_home) if data_home else None):
        book = load_book(str(vol), books_dir)
        merged = base_params(pipeline_for(book, pipeline), book)
    ov = {k: v for k, v in (overrides or {}).items() if k in STEPS and isinstance(v, dict)}
    for layer, drop_null in ((getattr(book, "params", None) or {}, True), (ov, False)):
        for sid, kv in rehome_params(layer).items():
            if sid not in STEPS:
                continue
            tgt = merged.setdefault(sid, {})
            for k, v in kv.items():
                if v is None and drop_null:
                    tgt.pop(k, None)
                else:
                    tgt[k] = v
    kv = {k: v for k, v in (merged.get(step) or {}).items() if k not in RESOURCE_KEYS}
    # 册级属性并进参数（同 GlyphMatchStep.run_page：笔宽归一是册的属性，参数没写就用册的）
    if step == "glyph_match" and kv.get("norm_stroke") is None and getattr(book, "norm_stroke", None):
        kv["norm_stroke"] = int(book.norm_stroke)
    return kv


def ctx_kv(ctx, step: str, *, vol: str | None = None) -> tuple[dict, str]:
    """`BenchCtx.real_kv`／`config_src` 的实现：`ctx` → (这本书 `step` 的显式参数, 配置来源说明)。bench 里请用 `ctx.real_kv`。

    册配置从 `res["data"]`／`res["ws"]` 的 `books/` 读（`guji bench run` 备的是中心库数据目录）。没有册 yaml（散跑没备）
    → `(只有运行覆盖, "step-default")`：按 Step 默认跑，结果里照实记来源。`--arg cfg_vol=<册>` 点名取哪册的配置。"""
    from .bench import _books_dir
    ov = ctx.params if isinstance(ctx.params, dict) else None
    own = dict(ov[step]) if ov and isinstance(ov.get(step), dict) else {}
    bd = _books_dir(ctx.res)
    v = config_vol(bd, [vol, *ctx.vols] if vol else ctx.vols, ctx.args.get("cfg_vol"))
    if v is None:
        return own, "step-default"
    dh = ctx.res.get("data_home")
    if not dh and ctx.res.get("data"):
        dh = Path(ctx.res["data"]).parent.parent           # <数据目录>/<分支>/<工作区 id>
    return step_kv(bd, v, step, ov, ws=ctx.res.get("ws"), data_home=dh), f"book:{ctx.book}/{v}"
