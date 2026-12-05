# 参考过的项目

记下看过的项目、借鉴了什么、没借鉴什么和原因。每周体检会看这些项目近期有没有值得借鉴的新东西。
新增参考（用户给的都要记，见 AGENTS.md「参考项目」）：在表里加一行，写清链接、看的版本/日期、借鉴了什么并落在哪个文件、没借鉴什么和原因；借鉴落地后在 CHANGELOG 里写出处。

## 工作流与规则管理

| 项目 | 是什么 | 看的时间 | 借鉴了 | 没借鉴 / 原因 |
|---|---|---|---|---|
| [Tencent/teamai-cli](https://github.com/Tencent/teamai-cli)（MIT） | 用一个 git 仓库做团队 AI 规则、技能、文档、hooks、MCP 的唯一主本，改完走合并请求，各成员下次开会话自动拉取；支持 21 款工具 | 2026-11-30；2026-12-01 复看（公众号《腾讯内部在用的 AI 协作工具开源了》https://mp.weixin.qq.com/s/AYN-Erx47KdIlTb2e8rEcQ） | 规则主本放 git 仓库（本仓库）；副本自动同步思路（→ 指纹核对）；**摩擦分**：被打断、被拒绝、被纠正、命令反复报错才提示记经验（→ LESSONS 记录条件）；**经验升格**：经验满一定时间、多人多次采纳才升为正式规则（→ 每周体检升格条件）；接任务前先判断相关性再检索（→ 分层读）；提交前统一扫密钥（→ 隐私检查 CI）；从合并请求评审里提炼经验（→ 体检建议） | 不整体装：它只管规则和技能，不管钥匙、服务器、本地机器、交接；要能跑命令、装 Node 20+ 的 AI 才能用；只能对话的 AI 用不上。以后命令行 AI 工具多了，可用它自动装技能，规则仍以本仓库为准 |
| [MageByte-Zero/spec-superflow](https://github.com/MageByte-Zero/spec-superflow) | 一个改动从定范围到验证完成的流程技能 | 2026-11-30 | 三条进通用规则：小改动直接做、大改动先一页计划批一次；说「完成」必须附验证凭据；同一问题修三次停下问 | 不整体安装：和草稿 PR + state.md 的进度记录重叠，会多出一套记进度的地方 |

## 记忆与上下文

| 资料 | 看的时间 | 借鉴了 | 没借鉴 / 原因 |
|---|---|---|---|
| 公众号文章《Agent 记忆到底怎么做？一文讲透 8 种 Memory 策略，从窗口到 Memory OS》（https://mp.weixin.qq.com/s/KHXvhFMVdyyy3sV2VciYyw） | 2026-12-01 | 记忆=管理上下文的四问（记、忘、找回、压缩）；分层 + 摘要 + 按需换入；对照表见 docs/memory.md 第七节 | 向量库、知识图谱：我们规模小，用文件 + grep + 表格更准更省；文中提到的 MemGPT/Letta 留作以后参考 |
| [vectorize-io/hindsight](https://github.com/vectorize-io/hindsight)（MIT，v1.3.1，2026-12-02 发布） | 2026-12-03 | 思路：事实→观察（带证据和变化史）→常问答案的分层沉淀、冲突检测、按预算召回；用户 2026-12-03 16:07 北京说「借鉴思维」，落地 #38：教训分「纠正/踩坑」（GLOBAL-RULES 二、lessons/README）、升格写依据和反例（lessons/README）、取代旧规则与体检查矛盾（AGENTS.md 红线） | 不装：要 Postgres+pgvector、至少 4GB 内存（会和编译机抢服务器）、每次提炼都调付费 LLM；自动提炼的记忆不经 PR，没法审、难追前因后果 |

## 编码与界面技能（skills.md 清单的来源）

| 项目 | 用途 | 状态 |
|---|---|---|
| [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) | 减少常见编码失误 | 常开 |
| [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | 精简开发 | 常开 |
| [ayghri/i-have-adhd](https://github.com/ayghri/i-have-adhd) | 注意力友好输出 | 常开 |
| [mattpocock/skills](https://github.com/mattpocock/skills) | 编码按需 | 不整体装，需要时取对应文件 |
| [anthropics/skills](https://github.com/anthropics/skills)（frontend-design、webapp-testing） | 界面设计、网页测试 | 常开 |
| [mouse-lin/finesse-brief](https://github.com/mouse-lin/finesse-brief) | 工作台类产品先定义规格 | 按需 |
| [mouse-lin/finesse-term](https://github.com/mouse-lin/finesse-term) | 大白话 ↔ 界面术语 | 按需 |
| [oil-oil/oil-ui](https://github.com/oil-oil/oil-ui) | 风格并排比较、按截图打磨 | 备用（不用其付费更新和生图） |
| [mouse-lin/finesse-skill](https://github.com/mouse-lin/finesse-skill)（finesse-ui） | 高完成度界面、动效、重设计 | 备用 |

## 测试与排障

| 资料 | 看的时间 | 借鉴了 | 没借鉴 / 原因 |
|---|---|---|---|
| 公众号文章《别瞎猜Bug在哪了！Trace+Skills+MCP全流程实战》（https://mp.weixin.qq.com/s/HY2uVLOj8Bf2TDynVTrtcw，测试视角） | 2026-12-05 | 用户 2026-12-05 14:25 北京批：① 探索后固化成 Playwright 脚本进 CI，日常只跑脚本；② 关键元素加 data-testid 稳定定位；④ 夹具/种子造数据，不稳定交互写明人工测（→ WORKFLOW ③10、skills.md 二.4）；③ 报 bug/说修好附请求、响应、截图或 trace 证据包（→ GLOBAL-RULES 五「说完成要有凭据」） | Trae：作者自认不如 Cursor，工作流不绑定工具；Postman MCP：要第三方账号和 key，写脚本即可；MySQL MCP：直连有碰真实数据的风险；lark-cli：需求不在飞书时无用；文末「回 666」模板：引流 |

## 知识库与笔记

| 项目 | 是什么 | 看的时间 | 借鉴了 | 没借鉴 / 原因 |
|---|---|---|---|---|
| [silverbulletmd/silverbullet](https://github.com/silverbulletmd/silverbullet)（MIT；fork 在 GOXF/silverbullet） | 浏览器里用的 Markdown 笔记本，页面互链、可写脚本查询 | 2026-11 部署试用；2026-12-05 改为参考 | 暂无；参考资料库后期优化时再对照它的页面互链和查询 | 用户 2026-12-05 15:49 北京定：改为参考项目、从服务器撤下。笔记是明文存服务器，不适合放密码（密码一律进密码库）；参考资料库先用仓库文件 + 搜索的轻方案 |

## 设计与界面

| 项目 | 看的时间 | 借鉴了 | 没借鉴 / 原因 |
|---|---|---|---|
| [google-labs-code/stitch-skills](https://github.com/google-labs-code/stitch-skills)（经公众号文章 https://mp.weixin.qq.com/s/3l4xRcerFSvxpxtFc7rIoA 了解） | 2026-12-01 | ① 技能目录标准：SKILL.md + scripts/（自动校验）+ resources/（检查表）+ examples/（样例），用进 templates/skills；② 没有设计文档的老项目，先从代码反向整理出 DESIGN.md 再改界面 | 不安装：要 Google Stitch 账号和 MCP 凭证，官方标注为实验项目；设计 Token 双向同步要整个团队在用 Stitch 才划算。以后真用 Stitch 画稿再评估 |
| ui-ux-pro-max-skill（NextLevelBuilder，文中对比项） | 2026-12-01 | 记录备查：不绑定设计工具，内置 UI 规则与无障碍检查 | 与已装的 frontend-design、oil-ui、finesse-ui 重叠，暂不装 |

## 项目相关

| 项目 | 关系 |
|---|---|
| [qybaihe/botark](https://github.com/qybaihe/botark) | BotArk 上游；GOXF/botark 是自用 fork，main 保持上游镜像 |
| [darren00111/ai-customer-service-workbench](https://github.com/darren00111/ai-customer-service-workbench)（提交 cbaa66f） | 飞鸽客服项目借鉴思路：试聊与改正、库存价格发货进商品资料、漏答卡片（见该项目 PR #21 docs/borrowed-ideas.md）。该仓库未采用开源许可：只借思路，不抄代码 |

## GitHub 官方机制（规则依据）

| 机制 | 用在哪 |
|---|---|
| Actions 计费：公开库标准机器免费；私有库 Windows ×2、macOS ×10 | CI.md 编译分工 |
| 托管机器限制：单任务 6 小时、Linux 空余磁盘约 14GB、缓存 10GB | CI.md「做不了的情况」 |
| 分支保护：私有库需付费版，公开库免费 | merge-check.py 的由来 |
| Node 20 action 弃用 | audit.py 检查旧版 action |
