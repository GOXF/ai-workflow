# CI 宿主机保护（gate 准入 + 隔离 + 看门狗）

目标：跑 CI 的机器**自己永远不卡死**。CI 只用业务剩下的、并且留足余量的资源；业务一开始等资源，CI 先让路。

## 组成
| 文件 | 跑在哪 | 作用 |
|---|---|---|
| `bin/ci/gate.py` | Linux 编译机（systemd 服务）；bot 沙箱用 `--once` 自检 | 每 15 秒采样 PSI（业务所在 system.slice）、MemAvailable、磁盘、steal、业务 CPU、本机健康探测，算三档与名额，写 state.json；按顺序降速 / 停接 / 暂停（cgroup.freeze）/ 杀（job scope） |
| `bin/ci/win/gate.ps1` | Windows 编译机（SYSTEM 计划任务，开机自启） | 同上；CI 进程进 Job Object（BelowNormal、CPU 硬上限、内存上限），挂起 / TerminateJobObject |
| `bin/ci/win/idle.ps1` | 开发机用户会话 | 写用户空闲秒数，gate 据此让路 |
| `bin/ci/snapgate.py` | 不自己轮询 GitHub 的调度器 | 读主调度的排队快照、本机 gate 准入 |
| `bin/ci/gatehub.py` | 领单口 | 汇总各机 gate，`/capacity` 只按 gate 名额；`POST /v1/queue` 发快照 |
| `bin/ci/ghapi.py` | 主调度、领单口 | GitHub REST GET 带 ETag 条件请求（304 不计额度） |
| `bin/ci/win/ci-runner-setup.ps1`、`switch-spare.ps1` | Windows | 低权限账户 ci-runner：只能写自己的工作目录；常驻编译机空闲时切账户 |

## 规则
- 保留量 = max(10%, 业务近 7 天 P95 + 5%)；历史不足 24 小时整机留 25%。
- 名额 = min(⌊CPU 预算/c⌋, ⌊内存预算/m⌋, ⌊磁盘预算/d⌋, 静态上限 − 在跑)；状态不是 OK 时为 0。
- 三档：BLOCK（停接并降到最低）/ HOLD（不加新，降速）/ OK；回到 OK 需连续 2 次平稳。
- 压力处理顺序：降速 → 停接 → 暂停（BLOCK ≥60 秒、看门狗变慢、内存低于地板）→ 杀 CI（暂停 ≥120 秒或内存低于地板一半）。
- 看门狗：本机健康探测耗时 > max(2 秒, 5×基线) 连续 2 次 → 立即暂停 CI。
- 阈值、画像、静态上限都在各机设定文件里（不进仓库），示例见本文件末尾。

## 设定示例（Linux）
```json
{"name": "<机器>", "ci_slice": "goxfci.slice", "biz_cgroup": "system.slice", "disks": ["/", "/data/ci"],
 "disk_floor_gb": 5, "mem_floor_gb": 1.0, "static_max": 3,
 "profiles": {"heavy": {"c": 1.5, "m": 3, "d": 4}, "light": {"c": 0.5, "m": 0.5, "d": 0.5}},
 "quota": {"normal": "300%", "slow": "150%", "block": "50%"}, "mem_high": {"normal": "11G", "slow": "7G"},
 "health": [{"name": "ssh", "tcp": "127.0.0.1:22", "banner": true}], "freeze_after": 60, "kill_after": 120}
```

## 2026-12-29 修订（sched3 / sched4）

- **sched3（gate 回归修复）**：Windows `gate.ps1` 只把 `Runner.Worker` 及其子孙收进 Job Object，`RunnerService` / `Runner.Listener` 不再收（之前 Listener 在 Job 里，新 Worker 继承 5–30% CPU 硬上限，30 秒启动交接超时，job 无日志失败）。新 Worker 出现 5 秒内先把 CPU 上限抬到 ≥ `grace_cap_pct`（默认 50%）再收进 Job，`worker_grace_s`（默认 60）秒内不降、不暂停，内存上限多留 1.5G。
- **sched3（领单口硬拦截）**：`claimsvc.py` 记下领单是否 light-only；对账发现轻活编译机实际开跑的 job 不含 `light` 标签 → 写 kill 并告警；`/v1/heartbeat` 回 kill。`claim_client.py` 开跑后每 10 秒心跳，收到 kill 立即结束编译机（job 判掉线，由掉线重派处理）。
- **sched4（CI 内存保底）**：`gate.json` 新键 `ci_mem_min_gb`（未配 = 0，即旧行为）。Job 内存上限 = max(`ci_mem_min_gb`, 原公式)。保底只抬上限，不改判档和「降速 → 停接 → 暂停 → 杀」：业务内存压力（可用内存跌破下限、换页且内存紧等进入 BLOCK）照样先降 CPU、停接、暂停，最后杀 CI。

## 开发机让路（Windows 开发机设定）
- `idle_required_s`：用户空闲满这么多秒才接新 CI（不到为 HOLD）；`idle_block_s`：空闲不到这么多秒（用户在用）为 BLOCK，按上面的顺序降速→暂停→杀。
- 2026-12-29 winbash：`idle_required_s` 600 → 180，`idle_block_s` 120 不变。依据：用户 2026-12-29 18:22 北京对「我建议：改调度器，让装了 bash 的 Windows 机器也接不限系统的单测，真正谁空谁接；同时把生产机调到开发机之后出手。……按我建议改，要不要顺便放宽"空闲 10 分钟才接"？」答「要，按建议」。理由：用户一回来 BLOCK 就会在 60 秒内暂停、120 秒内杀掉 CI，不影响用户；120–180 秒之间 HOLD 防止走开又回来时来回切；3 分钟没动键鼠已足够说明人走开了，等满 10 分钟会让开发机大半天接不到活。
- 设定文件在开发机本机（不进仓库），改后重启计划任务 goxf-ci-gate 生效（gate.ps1 只在启动时读设定）。
