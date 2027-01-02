"""册 yaml 旧写法 → page_layout 的改写核对（`guji-cv book migrate`，2027-01-02）。

改写前后各建一份 Engine（上游 sha 记成常量，不读产物），比受 page_layout 影响的各步：
- 新口径指纹逐页相同；
- 旧口径（12-22 前整表进参数哈希）：按页字段的字面写法会变（"3-51" → [3, …, 51]），整表哈希跟着变。
  记成 `legacy_params_hash: {步: [改写后, 改写前]}` 写进新 yaml，`Engine.legacy_fingerprint` 换回改写前的，
  旧产物照认新鲜；加上以后旧口径也应逐页相同。
"""
from __future__ import annotations

from pathlib import Path


import contextlib
import os
import tempfile


@contextlib.contextmanager
def copies(path: Path, old_doc: dict, new_doc: dict):
    """改写前、后两份册 yaml 各放进一个临时工作区（books/ 下同名，config、workspace.yaml 链回原书仓），
    册名、组归属都和原件一样。→ (改写前路径, 改写后路径)。"""
    import yaml
    path = Path(path).resolve()
    ws = path.parent.parent
    with tempfile.TemporaryDirectory() as td:
        outs = []
        for tag, doc in (("old", old_doc), ("new", new_doc)):
            root = Path(td) / tag
            (root / "books").mkdir(parents=True)
            for sub in os.listdir(ws):
                if sub != "books":
                    os.symlink(ws / sub, root / sub)
            for f in path.parent.iterdir():           # 同目录的基础配置（_base.yaml 等）也要
                if f.name != path.name and f.suffix == ".yaml" and f.name.startswith("_"):
                    os.symlink(f, root / "books" / f.name)
            q = root / "books" / path.name
            q.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
            outs.append(q)
        yield outs[0], outs[1]


_OFFLINE = "offline-pin"


@contextlib.contextmanager
def offline():
    """本机没有中心库数据（云端）时：语料钉不校验、内容指纹记成占位。两边一样地换，只比改写本身；
    但参数里带语料指纹的步，整表哈希就不是真的了——legacy_hashes 遇到这种步报错，不记假哈希。"""
    from . import corpus_pin
    saved = corpus_pin._check_pin_once, corpus_pin.corpus_token
    corpus_pin._check_pin_once = lambda *a, **k: None
    corpus_pin.corpus_token = lambda *a, **k: _OFFLINE
    try:
        yield
    finally:
        corpus_pin._check_pin_once, corpus_pin.corpus_token = saved


def _touch_steps():
    from .page_params import PAGE_PARAMS
    from .step import CPL_PAGES_STEPS
    return set(PAGE_PARAMS) | set(CPL_PAGES_STEPS) | {"block_detect"}


def _engine(yaml_path: Path):
    from .book import load_book
    from .engine import Engine
    from .pipeline import load_pipeline
    book = load_book(yaml_path.stem, yaml_path.parent)
    pl = load_pipeline(book.default_pipeline_id(), book=book)
    eng = Engine(book, pl, log=lambda s: None)
    eng.upstream_shas = lambda step, page: {"up": "0"}
    return eng


def _steps(eng):
    """管线里受 page_layout 影响的步（不管可选开关：关着的步也比，多比无害，省得为开关算全部步的参数）。"""
    from .step import STEPS
    touch = _touch_steps()
    return [STEPS[s] for s in eng.pipeline.steps if s in touch]


def check(old_yaml: Path, new_yaml: Path, pages: list[int]) -> tuple[dict, dict]:
    """一次建好两份 Engine：→ (legacy_params_hash, 记上它之后仍不同的指纹 {(口径, 步, 页): (前, 后)})。"""
    a, b = _engine(old_yaml), _engine(new_yaml)
    lh = _legacy(a, b)
    b.book.legacy_params_hash = dict(lh)
    return lh, _compare(a, b, pages)


def legacy_hashes(old_yaml: Path, new_yaml: Path) -> dict[str, list[str]]:
    """改写前后整表参数哈希不同、且改写前有旧口径的步 → {步: [改写后, 改写前]}。"""
    return _legacy(_engine(old_yaml), _engine(new_yaml))


def _legacy(a, b) -> dict[str, list[str]]:
    from .engine import has_legacy_form, params_hash
    out = {}
    for st in _steps(a):
        pa, pb = a._params(st), b._params(st)
        if not has_legacy_form(st, a.book, pa):
            continue
        ha = params_hash(pa, st.spec.soft_params, st.spec.path_params)
        hb = params_hash(pb, st.spec.soft_params, st.spec.path_params)
        if ha != hb:
            from .corpus_pin import PIN_FIELDS
            if any(getattr(pa, f, "") == _OFFLINE for f in PIN_FIELDS):
                raise RuntimeError(f"{st.spec.id} 的参数带语料指纹，离线算不出真的旧口径哈希：在有中心库数据的机器上跑")
            out[st.spec.id] = [hb, ha]
    return out


def compare(old_yaml: Path, new_yaml: Path, pages: list[int]) -> dict[tuple[str, str, int], tuple]:
    """逐步逐页比新、旧两种口径的指纹 → {(口径, 步, 页): (改写前, 改写后)}，只列不同的。"""
    return _compare(_engine(old_yaml), _engine(new_yaml), pages)


def _compare(a, b, pages) -> dict:
    diff = {}
    for st in _steps(a):
        for p in pages:
            for kind, f in (("新口径", lambda e: e.fingerprint(st, p)[0]), ("旧口径", lambda e: e.legacy_fingerprint(st, p))):
                x, y = f(a), f(b)
                if x != y:
                    diff[(kind, st.spec.id, p)] = (x, y)
    return diff
