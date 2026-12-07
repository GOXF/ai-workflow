---
title: kalil0321/reverse-api-engineer（rae：录浏览器流量，AI 生成接口客户端）
url: https://github.com/kalil0321/reverse-api-engineer
type: 项目
license: MIT
seen: 2026-12-06
tags: [逆向接口, 抓包, 自动化, 项目相关]
status: 参考
snapshot: https://web.archive.org/web/20261204095954/https://github.com/kalil0321/reverse-api-engineer
---

## 摘要
- 是什么：Python 工具（uv/pip 安装，需 Python 3.11+、Node 20.19+）。agent 模式 AI 自己开浏览器操作并录 HAR；manual 模式人手动过登录/滑块后交给 AI；engineer 模式按已录 run_id 重新生成代码。输出 Python/JS/TS/Go 等 10 种语言客户端；自带 Skill（npx skills add kalil0321/reverse-api-engineer）。
- 解决什么问题：没有文档的网站接口快速变成可调用的客户端；chrome-mcp 模式复用本机 Chrome 登录态（不存 HAR）。
- 我们为什么看它：出自用户 2026-12-06 给的公众号文章（条目 rae-article），飞鸽多店登录排查时提出。

## 借鉴了
- 暂无

## 没借鉴
- 飞鸽多店登录卡点：接口已知，卡在服务器端会话规则，录流量帮不上。
- 以后可用场景（待定）：抖店/飞鸽网页上新功能的接口摸底，用 manual 模式人工过滑块再生成客户端；用前核对只读、不录 Cookie 值进仓库。
