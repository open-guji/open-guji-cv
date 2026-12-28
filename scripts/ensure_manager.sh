# ensure_manager — 开工时把 guji-manager 装好并跟到最新正式 tag（vX.Y.Z，不收 rc／dev、不跟 main）。由 rerun_prep.sh、guji_jobs.sh source。
# 拆分 P0 2026-11-02；2026-12-07 改为跟正式 tag（sheldon 定：package 一定要用 latest 正式版）。
#
# 云端快照的 setup 脚本已把 manager 克隆到 /opt/guji-manager-seed 并 editable 装进 /opt/guji-venv，但快照不会自己更新；
# 这里每 10 分钟最多取一次 tags，切到最大的 vX.Y.Z（工作区有未提交改动时不切）。cv 删掉搬走的包之后，没装 manager 的会话会缺命令，所以缺了就当场克隆安装。
# 失败只警告、不拦（manager 用旧 cv 也能跑：guji_manager._cv 兜底）。可覆盖：GUJI_MANAGER_DIR、GUJI_MANAGER_PY。
ensure_manager() {
  local d=${GUJI_MANAGER_DIR:-/opt/guji-manager-seed} py=${GUJI_MANAGER_PY:-/opt/guji-venv/bin/python}
  local stamp=${GUJI_JOBS_HOME:-$HOME/.guji-jobs}/manager_fresh
  mkdir -p "$(dirname "$stamp")"
  if [ ! -d "$d/.git" ]; then
    git clone -q --filter=blob:none https://github.com/open-guji/guji-manager "$d" 2>/dev/null \
      || { echo "ⓘ guji-manager 克隆失败（$d），先用 cv 自带的命令" >&2; return 0; }
  elif [ -z "$(find "$stamp" -mmin -10 2>/dev/null)" ]; then
    local t cur
    git -C "$d" fetch -q --tags origin 2>/dev/null || echo "ⓘ guji-manager 取 tag 失败，用 $d 现有的" >&2
    t=$(git -C "$d" tag -l 'v[0-9]*.[0-9]*.[0-9]*' --sort=-v:refname | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | head -n 1) || true
    # 2026-12-28 GM2：不再一律切最新 tag。要跟哪个 tag 由 manager 的 jobs/release_pick.py 定（runner 自更新同用它）：
    # 名单（dev 上 guji_manager/config/self_claim_target.json）给了目标就取目标与最新的较小者；名单读不到／坏时保持本机现有版本。
    # 脚本和名单都从 manager dev 现取（不随 manager 版本）；取不到、跑不出来就保持本机版本（本机没版本才用最新 tag）。
    local pv pk rp pw
    pv=$(sed -n 's/^version *= *"\([^"]*\)".*/\1/p' "$d/pyproject.toml" 2>/dev/null | head -n 1)
    pw=${GUJI_JOBS_WHO:-$(hostname)}
    if git -C "$d" fetch -q --depth 1 origin dev 2>/dev/null \
       && rp=$(git -C "$d" show FETCH_HEAD:guji_manager/jobs/release_pick.py 2>/dev/null) && [ -n "$rp" ]; then
      local tf; tf=$(mktemp)
      git -C "$d" show FETCH_HEAD:guji_manager/config/self_claim_target.json > "$tf" 2>/dev/null || : > "$tf"
      pk=$(git -C "$d" ls-remote --tags origin 'refs/tags/v*' 2>/dev/null \
           | python3 -c "$rp" "$pw" --target "$tf" ${pv:+--current "$pv"} 2>&2) || pk=""
      rm -f "$tf"
      [ -n "$pk" ] && t=$pk
      [ -n "$pk" ] && git -C "$d" fetch -q --depth 1 origin "refs/tags/$pk:refs/tags/$pk" 2>/dev/null || true
    elif [ -n "$pv" ]; then
      t="v$pv"; echo "ⓘ guji-manager 取不到版本名单（manager dev），保持本机 $t" >&2
    fi
    # 种子仓 HEAD 不在任何 tag 上（main 发版合并后、打 tag 前拉到；或停在分支上）时 describe 退出 128，调用方 set -e 会整个脚本退出
    # （2026-12-22 manager v0.8.73 合 main 到打 tag 之间，四台执行机准备「cv」段 128）：必须兜底
    cur=$(git -C "$d" describe --tags --exact-match 2>/dev/null) || cur=""
    if [ -z "$t" ]; then echo "ⓘ guji-manager 没有正式 tag，用 $d 现有的" >&2
    elif [ "$cur" != "$t" ]; then
      if [ -n "$(git -C "$d" status --porcelain --untracked-files=no)" ]; then
        echo "ⓘ guji-manager 工作区有未提交改动，不切到 $t（现 ${cur:-非 tag}）" >&2
      else git -C "$d" checkout -q "$t" 2>/dev/null || echo "ⓘ guji-manager checkout $t 失败" >&2; fi
    fi
  fi
  touch "$stamp"
  # 已 editable 装在 $d 也要核版本：git 拉新代码不会更新 dist-info，新加的入口点（如 guji.hooks 的 prepare）认不到，
  # pipeline 会报「manager 没装或太旧」（11-05 SJ r11、殿本 #447 在已拉到 v0.4.1 的执行方上退出码 2）。版本对不上就重装。
  if ! "$py" -c "import guji_manager, os, re, sys; from importlib.metadata import version
d = os.path.realpath('$d'); ok = os.path.realpath(guji_manager.__file__).startswith(d)
want = re.search(r'^version *= *\"([^\"]+)\"', open(os.path.join(d, 'pyproject.toml'), encoding='utf-8').read(), re.M)
sys.exit(0 if ok and (not want or version('guji-manager') == want.group(1)) else 1)" 2>/dev/null; then
    { command -v uv >/dev/null && uv pip install -q --python "$py" --no-deps -e "$d"; } \
      || "$py" -m pip install -q --no-deps -e "$d" 2>/dev/null \
      || { echo "ⓘ guji-manager 没装上（$d），先用 cv 自带的命令" >&2; return 0; }
  fi
  echo "guji-manager $(git -C "$d" rev-parse --short HEAD 2>/dev/null)"
}
