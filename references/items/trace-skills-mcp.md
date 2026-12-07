---
title: 公众号「夏愿678」2026-12-04 文章《别瞎猜Bug在哪了！Trace+Skills+MCP全流程实战》
url: https://mp.weixin.qq.com/s/HY2uVLOj8Bf2TDynVTrtcw
type: 文章
license:
seen: 2026-12-05
tags: [测试, 排障, playwright, 证据包]
status: 借鉴
snapshot: server:projects/ai-workflow/ref-snapshots/trace-skills-mcp.md
---

## 摘要
- 测试视角讲用 Trace + Skills + MCP 定位 bug
- 探索后固化脚本、稳定定位、造数据、证据包

## 借鉴了
- 用户 2026-12-05 14:25 北京批：① 探索后固化成 Playwright 脚本进 CI，日常只跑脚本；② 关键元素加 data-testid 稳定定位；④ 夹具/种子造数据，不稳定交互写明人工测 → WORKFLOW ③10、skills.md 二.4
- ③ 报 bug/说修好附请求、响应、截图或 trace 证据包 → GLOBAL-RULES 五「说完成要有凭据」（#48）

## 没借鉴
- Trae：作者自认不如 Cursor，工作流不绑定工具
- Postman MCP：要第三方账号和 key，写脚本即可
- MySQL MCP：直连有碰真实数据的风险
- lark-cli：需求不在飞书时无用
- 文末「回 666」模板：引流
