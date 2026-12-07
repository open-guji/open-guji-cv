# 长跑任务的断点续跑（longrun）

**解决什么**：云端容器空闲会被回收——**磁盘保留、后台进程全死**。会话被叫醒后，一条命令让没跑完的长任务从断点接着跑；已完成的步骤不重算，已完成的页由 `guji` 自己的指纹跳过。
**不做什么**：不改引擎、不写事件、不碰正式 `products/`（产物走沙箱）；不是调度器，只在你（或被叫醒的会话）敲 `resume` 时才续。

## 1. 任务状态与续跑判定
用法（`bootstrap_cloud.sh`、`longrun.sh start／status／resume／stop／compare`）见 Wiki [运行与运维 · 长跑续跑](https://github.com/open-guji/open-guji-cv/wiki/运行与运维)（仓里 `wiki/运行与运维.md`，2026-12-07 从本篇移去）。

任务状态与日志在 `$GUJI_LONGRUN_DIR`（默认 `~/guji-longrun/<名字>/`：`logs/<步骤>.log`、`done/`、`runner.log`）。`resume` 先打印 `uptime`（回收过会是 `up 0 min`），再对每个任务判断：已完成→不动；runner 还在→不重起；否则续跑。runner 是否在跑看 `flock`，不看 pid 文件，所以回收后不会误判「还在跑」。

## 2. 写一个 job 文件（bash，用 `step` 声明步骤，按序执行）
```bash
step <步骤名> '<命令>' ['<验证命令>']
```
- **命令必须幂等**（原样重跑安全）。`guji pipeline`／`guji step` 满足：只重算过期或缺失的页。
- **验证命令**写了就必须 rc 0 才算这步完成。`guji pipeline` 即便有页失败也可能 rc 0，所以要验：
  `guji status <册> -w $WS --pages all --json 2>/dev/null | python3 -I scripts/longrun_fresh_check.py <步骤,步骤>`（要求每页都 fresh）。
- 步骤名＋命令＋验证命令的哈希进完成戳：改了命令，这一步重跑，别的步不动。
- 一步失败：runner 停在那里（状态 `失败`，日志在 `logs/<步骤>.log`），不会往下跑；排除原因后再 `resume`。
- 完成戳只在「命令 rc 0 且验证过」才原子写入；被杀在半路没有戳，重跑该步（页级进度靠命令自己跳过）。

## 3. 用例
首个用例 GUJI-208ex 2b（vol01–07 全册字节对比：main 代码 vs 窄对合并分支，job 文件 `scripts/jobs/narrow_pair_2b.job.sh`）的命令见上面的 Wiki 页。

## 4. 对比口径与坑
- `compare` 默认排除 `_manifest.jsonl`（带 `ts`／`elapsed`／`code_rev`，两次运行必不同）和 `_raw_index.json`（图片索引，按需增长），**但**另按「页键→产物 sha256＋状态」比 manifest 语义，所以「页文件逐字节一致」和「manifest 里记的产物 sha 一致」都被查。
- 别用 `pkill -f <脚本名>` 杀 runner：会连自己所在的 shell 一起杀。用 `longrun.sh stop <名字>`。
- 别在 runner 还活着时 `rm -rf` 任务状态目录：锁文件被换掉，会出现两个 runner。
- `--env` 只存路径之类的变量到 `env.sh`（权限 600），**别放密码**。
- 起任务的机器要能访问 job 里写的路径；换容器后路径不存在，`resume` 会在第一步就失败并写明原因。
- job 文件在 `start` 时被存档到任务目录；之后改源文件，`resume` 读不到（Ethan GUJI-520 踩到）。要让改动生效：对同一名字再 `start <改好的job文件> <名字> --env …`（runner 不在时会刷新存档，命令改过的步骤重跑，其余已完成的步骤不动），或换个名字重起。
- 只杀了 guji 子进程（kill -9 某个 worker）而 runner 还在时，该步会以 rc=137 结束、`status` 显示「被外部终止（rc=137…）」（旧版显示「失败」，Eren GUJI-519 提）；两种显示 `resume` 都照样从该步续。rc=143／130 同理。真正的失败（如 rc=3）仍显示「失败」，先看 `logs/<步骤>.log` 再续。
