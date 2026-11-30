"""bench 取「这本书真实配置」的唯一入口（CV0 2026-11-30 定：bench 一律按书的真实配置跑，不在脚本里写死参数）。

`step_kv(ws, vol, step)` 给出与 `guji pipeline` 同一份的参数：Step 默认 < 管线 yaml < 套书缺省 < 配置组／书层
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


def config_vol(ws: Path | str, vols=None, want: str | None = None) -> str | None:
    """取哪一册的配置：点名的 `want` > bench 这次跑的第一册 > 工作区里排第一的册 yaml。没有册 yaml 返回 None。"""
    books = Path(ws) / "books"
    have = sorted(p.stem for p in books.glob("*.yaml")) if books.is_dir() else []
    for v in (want, *(vols or [])):
        if v and str(v) in have:
            return str(v)
    return have[0] if have else None


def step_kv(ws: Path | str, vol: str, step: str, overrides: dict | None = None, *,
            data_home: Path | str | None = None, pipeline: str = "guji_default") -> dict:
    """这册书 `step` **显式写出来的参数**（各层合并后的 JSON 字典，去掉资源类字段）；`overrides`＝`{step: {键: 值}}` 运行覆盖。

    合并与 `core.pipeline.resolve_params` 逐行相同，只是不建参数对象：建对象要模型文件在本机（`sim_model_sha` 现算），
    而 bench 得先知道配置里写了哪个模型才能去取。调用方 `Params(**kv, 资源…)`，没写的键仍取 Step 默认。"""
    import open_guji_cv.steps  # noqa: F401  —— 触发 Step 注册
    from ..core.book import load_book
    from ..core.pipeline import base_params, load_pipeline, rehome_params
    from ..core.step import STEPS
    ws = Path(ws)
    with _env(ws, Path(data_home) if data_home else None):
        book = load_book(str(vol), ws / "books")
        merged = base_params(load_pipeline(pipeline, book=book), book)
    for layer, drop_null in ((getattr(book, "params", None) or {}, True), (overrides or {}, False)):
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
    """bench 里用：`ctx` → (这本书 `step` 的显式参数, 配置来源说明)。

    没给工作区（`needs` 里没有 config、或散跑没备）→ `({}, "step-default")`：按 Step 默认跑，结果里照实记来源。
    `--arg cfg_vol=<册>` 点名取哪册的配置；`ctx.params` 里 `{step: {...}}` 一层当运行覆盖。"""
    ws = ctx.res.get("ws")
    ov = {step: ctx.params[step]} if isinstance((ctx.params or {}).get(step), dict) else None
    if not ws:
        return (dict(ov[step]) if ov else {}), "step-default"
    v = config_vol(ws, [vol, *ctx.vols] if vol else ctx.vols, ctx.args.get("cfg_vol"))
    if v is None:
        return (dict(ov[step]) if ov else {}), "step-default"
    dh = ctx.res.get("data_home")
    if not dh and ctx.res.get("data"):
        dh = Path(ctx.res["data"]).parent.parent           # <数据目录>/<分支>/<工作区 id>
    return step_kv(ws, v, step, ov, data_home=dh), f"book:{ctx.book}/{v}"
