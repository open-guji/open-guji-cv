# fang718 单字 OCR 微调试验（CV3，2026-12-04）

研究脚本，不进管线。设计与前序结果见 ai-team／项目文件夹 `A23/unicode-ocr研究-2026-12-04/研究报告.md`。

- `ft.py`：model.onnx → 补 SAME_UPPER 填充转 PyTorch（与 ONNX 差 1e-7）→ 全模型微调（真刻例＋字体合成混训、L2-SP 拉回原头权重），按册＋按字留出评测。
- 依赖：`torch onnx onnx2torch onnxruntime fonttools pillow numpy`（GTX 1070 用 CUDA 11.8 版 torch）。
- 注意：原模型在 W=320 口径；W=64 下未微调直接跑只有约 8%，要微调后才恢复，所以脚本里 before 同时报 W=320（原口径）和 W=64。
- 冒烟：`python ft.py --work <目录> --dataset <open-guji-dataset> --fonts <本仓 fonts> --smoke`。
