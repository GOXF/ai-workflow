---
title: 公众号「野生码匠」2026-12-05 文章《别再手扒 F12 了！这个开源神器把任意网站直接“逆向”成现成 API 客户端》
url: https://mp.weixin.qq.com/s/BySGSRQe7mrzgjPcaIvbTw
type: 文章
license: 
seen: 2026-12-06
tags: [逆向接口, 抓包, 自动化, 项目相关]
status: 参考
snapshot: server:projects/ai-workflow/ref-snapshots/rae-article.md
---

## 摘要
- 是什么：介绍开源工具 Reverse API Engineer（rae，条目 reverse-api-engineer）：浏览器逛一遍网站，录成 HAR，大模型生成带类型的 API 客户端（10 种语言）。
- 解决什么问题：没有官方 API 的网站，不用手翻 F12 拼 Headers/Cookie/分页。
- 我们为什么看它：用户 2026-12-06 18:05 北京在飞鸽多店「登录一次、全部上线」排查中提出，要求收进参考。

## 借鉴了
- 暂无

## 没借鉴
- 用它解飞鸽多店登录卡点：抖店登录、选店接口已摸清；卡点是服务器端规则（同一登录挂多家店会不会被收回），录流量看不出，只能实测（2026-12-06 用 Chrome for Testing + CDP 实测）。
- 录飞鸽 PC 客户端流量：它只录浏览器，不录桌面客户端。
