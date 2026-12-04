"""多 OCR 引擎在同一黄金集上的准确率对比。

黄金集构建原则：取**双来源共识**（VLM 与 OCR 独立给出同一首选）的簇——
它们几乎确定正确，且不偏向任何被测引擎（tesseract 未参与构建）。

用法：
    python -m open_guji_cv bench-ocr <book_out_dir> [--engines rapidocr,tesseract]
"""

from __future__ import annotations


import cv2
import numpy as np


# ── 引擎适配器（统一接口：patch → 候选字列表，首个为 top-1）────

class Engine:
    name = "base"

    def recognize(self, patch: np.ndarray) -> list[str]:
        raise NotImplementedError


class RapidOcrEngine(Engine):
    name = "rapidocr"

    def __init__(self, s2t: bool = True):
        from .candidates import RapidOcrSource
        self.src = RapidOcrSource(s2t=s2t)
        self.name = "rapidocr+s2t" if s2t else "rapidocr"

    def recognize(self, patch):
        return [p.char for p in self.src.propose([patch], [])]


class TesseractEngine(Engine):
    """Tesseract 繁体模型：纯繁体字表，不会输出简体（与 PP-OCR 互补）。"""

    name = "tesseract"

    def __init__(self, lang: str = "chi_tra", psm: int = 10,
                 scale: float = 3.0):
        self.lang, self.psm, self.scale = lang, psm, scale
        self.name = f"tesseract:{lang}"

    def recognize(self, patch):
        import pytesseract
        from PIL import Image
        img = cv2.resize(patch, None, fx=self.scale, fy=self.scale,
                         interpolation=cv2.INTER_CUBIC)
        txt = pytesseract.image_to_string(
            Image.fromarray(img), lang=self.lang,
            config=f"--psm {self.psm}").strip().replace(" ", "")
        return [c for c in txt[:1] if not c.isascii()]


def make_engine(spec: str) -> Engine:
    if spec == "rapidocr":
        return RapidOcrEngine(s2t=True)
    if spec == "rapidocr-raw":
        return RapidOcrEngine(s2t=False)
    if spec.startswith("tesseract"):
        lang = spec.split(":", 1)[1] if ":" in spec else "chi_tra"
        return TesseractEngine(lang=lang)
    raise ValueError(f"未知引擎: {spec}")


