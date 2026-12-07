---
title: CodexHost（多编程 Agent 工作台：群聊、交接、委派）
url: https://github.com/BytePioneer-AI/codex-host
type: 项目
license: LGPL-3.0
seen: 2026-12-06
tags: [github, 上下文, 工作流, 项目相关]
status: 参考
snapshot: https://web.archive.org/web/20261207032054/https://github.com/BytePioneer-AI/codex-host
---

## 摘要
- 是什么：把 Codex、Claude Code、Pi、Grok 等 19+ 编程 Agent 聚进一个工作台，支持群聊、跨 Agent 交接、并行委派，桌面/Web/手机同步（看的版本 v0.36.0，cd8e1af）。
- 解决什么问题：多个 Agent 协作时人不用当传话筒；上下文按规则打包，不丢、不撑爆。
- 我们为什么看它：BotArk 群聊与群间交接、文件交接、多端同步（用户 2026-12-06 11:21 北京提）。

## 借鉴了
- 接力/交接打包「需求开头 + 回复结尾 + 中间省略目录」，非对称截断 → BotArk 接力摘录（草稿 PR，2026-12-06）
- 成员产出文件进群、传给下一棒；群聊右侧工作区预览 → BotArk「群文件」（草稿 PR）
- [[NO_REPLY]] 静默 + <activity> 谁在忙 → BotArk 群聊（草稿 PR）
- humanEpoch / relay generation 作废旧接力 → BotArk 群聊（草稿 PR）
- 座位重绑（member rebind）换人接手 → BotArk（草稿 PR）
- 桌面唯一后台、消息带 seq 按游标补齐 → BotArk 安卓/手机群聊同步（GOXF/botark #79）
- CDP 注入官方客户端 → BotArk 用于网页 Bot 补充取数（草稿 PR）

## 没借鉴
- git worktree 成员隔离：BotArk 成员多为网页 Bot，各自云端沙箱已隔离。
- 代码：LGPL-3.0，只借设计不搬代码。
