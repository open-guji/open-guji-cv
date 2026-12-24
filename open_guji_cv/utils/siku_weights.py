"""SikuRoBERTa（`SIKU-BERT/sikuroberta`@bb25260d）的 safetensors 转存：本地分片目录。

官方仓那一版只有旧格式 `pytorch_model.bin`（非 zip），torch 2.16 起 `weights_only=True` 读不了
（UnpicklingError: Cannot use weights_only=True with a checkpoint that is not in the zipfile format；
cc-C-1／cc-C-19 12-22 实测，本机 torch 2.15 能读、2.16.0+cpu 复现同错）。`models/ctx_siku_v1/` 是同一份权重转的
safetensors（R2 单文件限 72 MB，按 36 MB 切成 `model.safetensors.partNNN`，模型表 kind `ctx_siku`），
12-22 CV0 核：204 个张量与官方 bb25260d 逐位相同，4 句填空 logits／末层向量 torch 2.15、2.16 都逐位相同。

4b 填空（`clustering.ctx_fill`）和文意 L2（`groups.ctx_l2`）共用这一份；这里只拼文件，不 import torch。
"""
from __future__ import annotations

from pathlib import Path

NAME = "SIKU-BERT/sikuroberta"
REVISION = "bb25260d5c321924fe4fb353c09191c0aaf5c5c6"


def local_dir() -> Path | None:
    """拼好的本地目录 `models/.cache/ctx_siku_v1/`（config、分词表、`model.safetensors`）；本机没有分片返回 None。"""
    from ..cv_root import cv_root
    src = cv_root() / "models" / "ctx_siku_v1"
    parts = sorted(src.glob("model.safetensors.part*"))
    if not parts or not (src / "config.json").exists():
        return None
    out = cv_root() / "models" / ".cache" / "ctx_siku_v1"
    out.mkdir(parents=True, exist_ok=True)
    size = sum(f.stat().st_size for f in parts)
    tgt = out / "model.safetensors"
    if tgt.is_file() and tgt.stat().st_size == size and (out / ".complete").is_file():
        return out
    # 管线多进程同时第一次来拼：不加锁会互相截断 tmp／读到写了一半的文件，个别进程编码器加载失败，
    # 而 ctx_l2._encoder 把失败缓存成 None，该进程之后每页都「EncoderUnavailable」（12-22 #30842／#30844，CV 查）。
    # 所以：文件锁串行化；每份文件先写进本进程独有的临时名再 os.replace（读的人永远看到整份）；最后落 .complete 标记。
    import fcntl
    import os
    with open(out / ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            def put(dst: Path, chunks) -> None:
                tmp = dst.with_name(f"{dst.name}.{os.getpid()}.tmp")
                with open(tmp, "wb") as w:
                    for c in chunks:
                        w.write(c)
                tmp.replace(dst)
            for f in src.iterdir():
                if f.is_file() and ".part" not in f.name and not (out / f.name).exists():
                    put(out / f.name, [f.read_bytes()])
            if not tgt.is_file() or tgt.stat().st_size != size:
                put(tgt, (f.read_bytes() for f in parts))
            (out / ".complete").write_text(str(size))
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)
    return out


def for_encoder(name: str, revision: str | None) -> Path | None:
    """编码器是这一份（名字、revision 都对上）且本机有分片 → 本地目录；否则 None（照旧按名字＋revision 取）。"""
    if name != NAME or (revision or "") != REVISION:
        return None
    return local_dir()
