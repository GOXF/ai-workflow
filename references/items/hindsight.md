---
title: vectorize-io/hindsight
url: https://github.com/vectorize-io/hindsight
type: 项目
license: MIT
seen: 2026-12-03
tags: [记忆, 经验, 冲突检测]
status: 借鉴
snapshot: https://web.archive.org/web/20261201122256/https://github.com/vectorize-io/hindsight
---

## 摘要
- Agent 记忆系统（看的版本 v1.3.1，2026-12-02 发布）
- 事实 → 观察（带证据和变化史）→ 常问答案的分层沉淀，冲突检测，按预算召回

## 借鉴了
- 用户 2026-12-03 16:07 北京说「借鉴思维」，落地 #38：教训分「纠正/踩坑」（GLOBAL-RULES 二、lessons/README）
- 升格写依据和反例（lessons/README）
- 取代旧规则与体检查矛盾（AGENTS.md 红线）

## 没借鉴
- 不装：要 Postgres+pgvector、至少 4GB 内存（会和编译机抢服务器）、每次提炼都调付费 LLM
- 自动提炼的记忆不经 PR，没法审、难追前因后果
