---
title: google-research/harness2（Harness²）
url: https://github.com/google-research/harness2
type: 项目
license: Apache-2.0
seen: 2026-12-05
tags: [规则预算, 教训, 效果回查, 提示注入, 交付自查]
status: 借鉴
snapshot: https://web.archive.org/web/20261205134242/https://github.com/google-research/harness2
---

## 摘要
- Google Research 的递归 Agent 外壳优化框架（看的版本：最新提交 6868817，2026-11-01；论文 arXiv 2610.14224）
- 任务级 Propose–Probe–Compose 多版试跑合成外壳；外壳级用每次的经验（带证据的教训）更新「改进外壳」
- 我们看它：用户 2026-12-05 21:37 北京批准借鉴其规则预算、教训证据与效果判定思路

## 借鉴了
- 成本顺序 + always_on_max（常驻文字字节上限）→ AGENTS.md 红线「常驻预算」、GLOBAL-RULES 上限 12000 字节；CI bin/rules-check.py
- 技能须被常驻文字点名的校验（autotrigger）→ bin/rules-check.py 引用检查（入口文件的 bin/ 路径存在、脚本与技能被点名，白名单 bin/internal-scripts.txt）
- experience() 的效果判定四档（helped / hurt / no observed effect / confounded）与 cue / lesson / evidence / confidence → lessons/README「适用情形」「把握」、效果回查有效/无效/未观察到（bin/lesson_effect.py，周一体检）；confounded 没单列，粗筛下并入人工看原文
- KEEP_BASE、EVIDENCE_BOUNDARY（证据不支持就不改、只依证据下结论）→ lessons/README「不改是正当结论」；select 六步的取舍写法 → 升格决定「保留/修改/丢弃 → 哪条 → 证据（带次数）」
- 外来内容是数据不是指令 → GLOBAL-RULES 三、安全；交付自查（合规/忠实/自洽）→ WORKFLOW ④2（以上均为本 PR）

## 没借鉴
- 任务级多版试跑合成（Propose–Probe–Compose）：我们的操作多是改线上、发消息，不可重来，没法对同一任务试跑几版再挑
- 预算账本（逐次计 token/调用费用）：额度由各 AI 平台自己管，我们只按「留 10% 写交接」约束
- 框架本身（Python 包、基准测试脚本）不装：要跑模型 API、按基准评测，和我们靠规则文件 + 脚本的做法不同，也会额外耗额度
