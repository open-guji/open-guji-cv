#!/usr/bin/env bash
# cloud_layout_quickrun.sh — 云端会话一键：环境自检 → 拉原图 → 跑版面第一步（border_detect）到临时产物目录
# 用法：bash scripts/cloud_layout_quickrun.sh <书仓目录> <册号> <页号表达式> [--from X] [--to Y] [--override JSON] [--params JSON]
# 例：  bash scripts/cloud_layout_quickrun.sh ~/guji/96mid1ogzk-si-ku-zong-mu 01 87-130
# 说明：产物放 $GUJI_PRODUCTS_DIR（缺省 /tmp/guji_quick_products），会话结束即丢；缓存不持久，要留就自己另存。
#       册配置读书仓里的册 yaml；中心库里的册参数（column_grid／period_prior 等）云端取不到时，
#       要靠 --override/--params 显式补，否则开关可能没进对应模式（见经验收件箱 2026-12-09 复盘）。
set -euo pipefail
BOOK_DIR="${1:?书仓目录}"; VOL="${2:?册号}"; PAGES="${3:?页号表达式}"; shift 3
FROM=border_detect; TO=border_detect; EXTRA=()
while [ $# -gt 0 ]; do
  case "$1" in
    --from) FROM="$2"; shift 2;;
    --to) TO="$2"; shift 2;;
    --override) EXTRA+=(--override "$2"); shift 2;;
    --params) EXTRA+=(--params "$2"); shift 2;;
    *) echo "未知参数 $1" >&2; exit 2;;
  esac
done
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
bash "$ROOT/scripts/bootstrap_cloud.sh" --check || bash "$ROOT/scripts/bootstrap_cloud.sh"
[ -f "$ROOT/.venv/bin/activate" ] && . "$ROOT/.venv/bin/activate"
export GUJI_PRODUCTS_DIR="${GUJI_PRODUCTS_DIR:-/tmp/guji_quick_products}"
mkdir -p "$GUJI_PRODUCTS_DIR"
guji source pull "$VOL" -w "$BOOK_DIR"
guji pipeline guji_default "$VOL" -w "$BOOK_DIR" --pages "$PAGES" --from "$FROM" --to "$TO" \
  --no-prep --no-pack --force --why quickrun "${EXTRA[@]}"
echo "产物：$GUJI_PRODUCTS_DIR"
guji book show "$VOL" -w "$BOOK_DIR" --effective | head -60 || true
