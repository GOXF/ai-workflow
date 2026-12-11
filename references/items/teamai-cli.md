---
title: Tencent/teamai-cli
url: https://github.com/Tencent/teamai-cli
type: 项目
license: MIT
seen: 2026-12-11
tags: [工作流, 规则管理, 技能, 经验]
status: 借鉴
snapshot: https://web.archive.org/web/20261010090522/https://github.com/Tencent/teamai-cli
---

## 摘要
- 用一个 git 仓库做团队 AI 规则、技能、文档、hooks、MCP 的唯一主本，改完走合并请求
- 各成员下次开会话自动拉取，支持 21 款工具
- 2026-11-30 初看；2026-12-01 经公众号《腾讯内部在用的 AI 协作工具开源了》（https://mp.weixin.qq.com/s/AYN-Erx47KdIlTb2e8rEcQ）复看

## 借鉴了
- 规则主本放 git 仓库（本仓库）
- 副本自动同步思路 → 指纹核对（GLOBAL-RULES「副本核对」）
- 摩擦分：被打断、被拒绝、被纠正、命令反复报错才提示记经验 → LESSONS 记录条件
- 经验升格：满一定时间、多人多次采纳才升为正式规则 → 每周体检升格条件（lessons/README.md）
- 接任务前先判断相关性再检索 → 分层读
- 提交前统一扫密钥 → 隐私检查 CI（bin/privacy-check.py）
- 从合并请求评审里提炼经验 → 体检建议
- 一行装技能再初始化（2026-12-11，用户 12:05 北京「要」）：初始化步骤打包成技能 aiw-init，开场白改为「装这个技能」。起因：Muse 等平台把自己去网址取来的内容当外来内容不照做，装进 AI 自己技能目录的技能不受此限 → templates/OPENING-SHORT.md、OPENING-SKILL-HEAD.md、bin/init-publish.py

## 没借鉴
- 不整体装：只管规则和技能，不管钥匙、服务器、本地机器、交接
- 要能跑命令、装 Node 20+ 的 AI 才能用，只能对话的 AI 用不上
- 以后命令行 AI 工具多了，可用它自动装技能，规则仍以本仓库为准
