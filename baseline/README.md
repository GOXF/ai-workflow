# RunNorm · W01 离线基线

[工单 #174](https://github.com/GOXF/ai-workflow/issues/174) · [规划 #173](https://github.com/GOXF/ai-workflow/pull/173) · [控制台草稿 #199](https://github.com/GOXF/ai-workflow/pull/199)

**只读对照，不接管业务。** 从开工主线建立工作区，#199 只作输入，不把它并入主线。
脚本只用本地 Git 固定对象、合成样例和临时目录，不需要运行数据、服务器配置、令牌或额外安装包。
缺少快照就停止，不自动拉取或改用别的版本。不要用真实数据替换样例。

## 从仓库根目录复跑

需本地已有下表三个提交、Git、CPython 3.10+ 和 Rust/Cargo（支持 v4 锁文件）。Linux 可将 `python` 换成 `python3`。

```sh
python -B -X utf8 baseline/inventory.py
python -B -X utf8 baseline/inventory.py --paths
python -B -X utf8 baseline/replay.py
cargo test --offline --locked
cargo run --offline --locked --release --bin runnorm-baseline
python -B -X utf8 baseline/bench.py
```

- `--paths` 输出每个路径的 SHA-256、语言、物理行数、建议核验包、脚本/服务/测试的静态引用线索、规则成员和工作流命令。静态文件名及 import 不能证明真实调用；找不到调用者也保留旧入口。
- `replay.py` 先独立执行原 `tests/test_console.py`，再给旧脚本注入北京时间、临时状态、假机器和假队列。业务回放拦截子进程及网络，任何意外调用都算失败。不启动 Web、定时器或发送服务。
- Rust 不含发送端。默认固定在合成北京时间 2026-01-03 09:30；`--stream` 每行收一个自 1 月 1 日零点起的分钟数，返回排序后的模拟出站键，不写回。`bench.py` 支持 Windows/Linux，含离线 release 构建。

## 固定输入与变动（2026-12-13）

| 对照 | Git 提交 | 路径 | Markdown | 测试文件 |
|---|---|---:|---:|---:|
| #172 历史 | `bf64b6d216c692589a9e2654bbc04d86c0e0b6b7` | 184 | 78 | 31 |
| #198 开工主线 | `5105476911c6166bff01db7066a531f992cbd373` | 184 | 78 | 31 |
| #199 草稿 | `758939ca01371352e909cb831f6454374388dd7b` | 221 | 79 | 32 |

- #172 → #198：只改 `CHANGELOG.md`、`bin/ci/bridgerun.py`、`tests/test_bridgerun.py`。Windows runner 的 PATH 以 #198 为准。
- #198 → #199：新增 `console/` 36 条和 `tests/test_console.py`，修改 `CHANGELOG.md`，无删除。三份清单按路径比对，不相加。
- 三版均为 27 份规则。`bin/audit.py` 与 `bin/mcp-rules.py` 共用 `bin/rulefp.py`。同一批 Git 字节，Linux 原生总指纹 `21ddecd35798`，Windows 原生 `913c0156a215`；差异来自 glob 结果的路径分隔符。报告另列路径按 `/` 比较的值，不改现行协议。W03/W04 需兼容已下发的值。
- 旧入口还有 `bin/ref`、`bin/ops-pull.py`、`bin/claim.py`、`bin/merge.py`、`bin/ci/dispatch.py`、`bin/vault/` 及机器桥。只查引用，不运行生产写入。#199 从 `console/render.py` 到运行副本，`infra-page-refresh.service` 对应 `refresh.py`，`task-watch.service` 对应 `watch.py`。6 个 timer、9 个 service 均保留，未据此认定已启用。

## 原有行为和缺口

| 功能 | #199 入口及合成证据 | 尚未验收 |
|---|---|---|
| 日程 | `#home`、`gen.py:board`：今天的手工项和明天的一次项分开 | W09 冲突、阻塞、跨日与筛选 |
| 任务 | `/__tasks/state`、`gen.py:tasks`：手工象限 2→1；完成后退出日程，保留明细 | W07 稳定 ID、认领、并发回写；W10 核销 |
| 提醒 | `task-remind.timer` → `task_remind.py`：失败不记账，模拟成功后同一键去重 | W07 完成/撤销定义；W11 授权；W17 回执 |
| 规则页 | `#workflow`、`wfgen.py`、`flowgen.py`：原文转义、CI 分节、过期图提示 | W03 唯一来源；W06 装载与验证回执 |
| CI 实况 | `ci-state.timer` → `cistat.py` → `/__ci/state`：合并机器和调度，过滤已结束项 | W14 决策对照；W16 过期与真实卡顿 |
| 自问 | `/__life/reflect`、`gen.py:board`：两题答一题，对应时段标完成 | W19 授权边界；不将个人回答当作项目复盘 |

**反例**：`template.html:doneT` 标记完成不清除 `remind`，生成器又从活动任务列表移除该任务。旧提醒脚本仍会选中到点的残留键，模拟消息提示任务已消失。W01 保留这个观察，不把它当成功能要求，也不擅自改发送策略。这里只验证生成和选择逻辑，未做浏览器点击或线上收发。

## 测试文件、CI 与独立回归

#199 上 [check](https://github.com/GOXF/ai-workflow/actions/runs/49122606832/job/151107098621) 跑 29 个测试脚本，[oldai](https://github.com/GOXF/ai-workflow/actions/runs/49122606862/job/151107098525) 另跑 2 个，[owner](https://github.com/GOXF/ai-workflow/actions/runs/49122606826/job/151107098417) 重跑 `test_owner.py`。三项作业步骤均成功：32 次调用、31 个不同脚本。**没有运行 `test_console.py`**。这不是 W01 的远端 CI 结果。

本地断网 Linux 两次独立回归：#198 为 31/31，#199 为同内容的 31/31 加控制台 1/1。后者检查占位符、隐私、重复渲染及缺值不写，不能代替上表六项。复跑旧测试需一次性 Linux 环境，仅开启回环，有 Git、Bash、Python 及 `/proc`；以下命令在该环境的仓库根执行：

```sh
set -eu
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL=file
export PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
for rev in 5105476911c6166bff01db7066a531f992cbd373 758939ca01371352e909cb831f6454374388dd7b; do
  d=$(mktemp -d)
  git --no-replace-objects archive --format=tar -o "$d/tree.tar" "$rev"
  (cd "$d"; export HOME="$d"; tar xf tree.tar
   for t in tests/test_*.py; do echo "$t"; python3 "$t"; done)
done
```

## 同机结果：只计提醒选择，不外推整个系统

Windows x64，同一台机器，CPython 3.13.15、Rust 1.99.1 release。`reminders.tsv` 9 行样例。直接取 #199 选择段，Python 按旧格式解析本地 ISO 时间，Rust 用已归一的分钟。逐分比较 568–6331，**5,764/5,764** 个时钟输入的有序键一致，含未来、恰好 48 小时、已发送、同任务多时点和空集。

| 单进程串行 | 样本 | P50 / P95（微秒） | 请求/秒 | 进程峰值 KiB |
|---|---:|---:|---:|---:|
| Python 冷启动 | 30 | 25393.8 / 26952.1 | 38.9 | 10932 |
| Rust 冷启动 | 30 | 5839.1 / 6653.1 | 168.8 | 4000 |
| Python 样例缓存命中 | 3000 | 25.3 / 40.1 | 36592.8 | 11016 |
| Rust 样例缓存命中 | 3000 | 12.2 / 15.6 | 77405.6 | 3996 |

冷启动从创建进程到首行回复，不清系统磁盘缓存；常驻进程预热一次，重复输入 3450，复用样例而非结果缓存。均含管道往返，吞吐按总响应耗时计，不含构建、进程退出、网络和真实发送。Windows 取峰值工作集，Linux 取 VmHWM。P50 约 4.35× / 2.07×，**不是**全链路提速，不能据此认定达到 100× 或减码 90%。

| 物理行（含注释和空行） | Python | Shell | PowerShell | HTML（含内联脚本） | Markdown | YAML | systemd | JSON | 其他文本 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| #172 | 7576 | 282 | 274 | 0 | 3468 | 228 | 77 | 39 | 74 |
| #198 | 7578 | 282 | 274 | 0 | 3473 | 228 | 77 | 39 | 74 |
| #199 | 9258 | 282 | 274 | 1103 | 3504 | 228 | 187 | 62 | 74 |

三版均无 Rust；字体只计文件。W01 在 #198 上净增 Rust 84 行、Python 460 行（含测试和测量工具），没有删除旧实现，没有第三方 crate 或 Python 包。功能只覆盖一个选择步骤，不把测试工具算作重构节省。

## 首轮估算与回退

按人日估算，不是承诺或已用工时。W01 原 2–4，现估 **2–3**：直接复用入口与测试，架构/测试核查 0.5–1；需适配时钟、隔离服务和平台口径，兼容验证 0.5–1；确需新增 Cargo 与对照器，Rust/测试实现及回退 1。已有页面不重算开发费。

| 核验责任 | 原估 | 首估 | 计入的工作 |
|---|---:|---:|---|
| P1 架构、规则与客户端 | 22–37 | 19–33 | W01–06 分别 2–3、4–7、3–5、4–7、4–7、2–4；复用规则、监听、模板，新增保护和离线回执 |
| P2 协作与控制台 | 16–29 | 12–23 | 沿用页面、任务、核销；适配稳定 ID、接口及状态联动 |
| P3 审批、执行与调度 | 20–34 | 19–33 | 复用排队展示；保留授权、三端、决策对照成本 |
| P4–P6 恢复、复盘、切换 | 42–75 | 42–75 | 不能以已有视图抵扣恢复、授权、真实联调和退役观察 |

合计暂估 **92–164**（原 100–175）。P1 验收再按真实适配、失败重试、兼容及回退工时校准。未含外部审批等待、受限环境接入和观察期。撤回 W01 提交即可停止本地对照；没有迁移数据、写者或服务需要切回。
