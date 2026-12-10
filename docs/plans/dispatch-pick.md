# 计划：调度按「谁空谁跑」派活

依据：用户 2026-12-10 18:20 北京同意关闭 #109、改做本项；规则见 docs/machine-pick.md「实现」第 3 条。

## 目标
bin/ci/dispatch.py 的改派与「排队中改派」改用 machine-pick 同一套比法（能跑 → 空闲 → 风险 → 快和省），取代两条旧逻辑：
- 开发机编译机连续离线 10 分钟才改派；
- 东京 A1 优先（goxf-a1 任务排队 3 分钟、A1 离线 10 分钟才改派）。

## 做法
1. 把 machines-idle.py 的探测与排序抽成模块 bin/pick.py，machines-idle.py 与 dispatch.py 共用（machines-idle 命令行不变）。
2. dispatch 每轮：排队超过 120 秒的任务，查它原定机器（开发机、A1 等）是否空闲；原定机器忙或离线、本机空闲、任务能在本机系统和架构跑，就由本机接走（带原标签）。不再等离线满 10 分钟。
3. 探测结果缓存 60 秒，同一台机每分钟最多连一次（防 22 端口防爆破误封）。
4. 仍只改派项目确认能在 Linux 跑的仓库（/data/ci/config.json 的 reassign: true）；Windows、ARM64 专属任务只提醒。
5. status.json 增加各机器空闲情况，供仓库流程「选编译机」步骤读。

## 不做
- 不动东京 A1（死规则：只读、只派任务，不重启不改配置）、不动开发机和生产机上已装的编译机。
- 不改项目仓库；生产机能不能接 douyin-console 的任务，由该项目在自己仓库决定（douyin-console#410）。
- 不改溢出层（overflow.py）。

## 验收条件
- 单元测试：原定机器忙/离线/空闲、Windows/ARM64 任务、reassign 关闭、缓存不重复连接。
- 照 docs/ci-sandbox.md 建临时测试仓库实测：开发机标签任务在原定机器离线时 3 分钟内被服务器接走；A1 在线空闲时 goxf-a1 任务不被抢。测完删测试仓库。
- 部署到服务器（重启 goxf-ci 服务）前先问用户、先备份，留回滚。

## 主要风险
- 抢走原定机器本来更快的任务（缓存在那边）：只在排队超 120 秒才接。
- 频繁 SSH 探测被防爆破封：缓存 + 限频，MCP 接好后改走 MCP（machine-pick 实现第 2 条）。
- 误判 A1 离线：A1 只读探测，判不准时按「不知道」处理、不接。

## 任务清单
- [x] bin/pick.py 抽模块，machines-idle 改用它
- [x] dispatch.py 改派逻辑换成比法（清单里没写 labels 的机器保留旧判断作退路，未删）
- [x] tests/test_dispatch_pick.py
- [x] CI.md、machine-pick.md、CHANGELOG 同步
- [ ] 测试仓库实测
- [ ] 用户批准后部署服务器
