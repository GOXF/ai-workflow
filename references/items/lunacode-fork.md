---
title: 公众号「道拾叁」2026-12-06 文章《LunaCode v1.0.1 开源发布》（nidao003/lunacode 基于 pingdotgg/t3code）
url: https://mp.weixin.qq.com/s/MjYj5Nnu6nZejcqueTtU0A
type: 文章
license: MIT
seen: 2026-12-08
tags: [fork, 二开, 上游同步, github]
status: 借鉴
snapshot: https://web.archive.org/web/20261208044301/https://github.com/nidao003/lunacode
---

## 摘要
- 文章介绍 LunaCode：fork pingdotgg/t3code 长期二开的 AI 编程桌面应用；开源仓库 https://github.com/nidao003/lunacode
- 仓库做法：main 是上游只读镜像（Actions 每 6 小时同步），定制在 lunacode 分支（默认分支），AGENTS.fork.md 写合并上游 SOP、冲突裁决和二开台账
- 我们看它：GOXF 有多个 fork 后二开的仓库（如 DeskBox），缺统一的同步上游和定制登记办法

## 借鉴了
- main 只读镜像 + 定制分支设为默认分支、功能分支从定制分支开 → docs/fork-sync.md（分支名定为 goxf）
- 同步工作流：每 6 小时、上游取不到就跳过、没有共同历史就拒绝、可选 PAT 推 workflows 改动 → templates/fork-sync/sync-upstream.yml
- 合并上游用 --no-ff、不 squash 不 rebase（保留合并基点）→ docs/fork-sync.md 第 3 条（merge.py --method merge）
- 二开台账 → templates/fork-sync/CUSTOMIZATIONS.md（编号 GX-001…）；体检 bin/forksync.py

## 没借鉴
- 同步工作流把上游直接合进定制分支并推送：改为开 PR「同步上游 <短 sha>」，过 CI、过 merge.py 再合
- 「只在上游发正式版才合」的版本门禁、独立 SemVer：各项目自己定，不做成通用规矩
- 用 git init + fetch 代替 actions/checkout（绕它仓库里的子模块问题）：我们的仓库没这问题
