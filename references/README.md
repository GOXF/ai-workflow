# 参考资料库

看过的项目、文章、工具，像书签：一条一个文件，放在 items/<短名>.md；下面的索引表由脚本生成。每周体检会看快照缺失和链接失效，也会提醒看看这些项目近期有没有值得借鉴的新东西。
2026-12-05 起用这个轻方案（依据：用户 2026-12-05 15:42–15:46 北京「参考资料像书签很多，先用轻方案、后期优化」），取代原来「README 里分表登记」；后期再优化（可对照 items/silverbullet.md 的页面互链和查询）。

## 怎么用
- 开工前（尤其选型、借鉴新东西前）先搜一次：`ref <关键词>`、`ref --tag <标签>`、`ref show <短名>`、`ref tags`。服务器上直接 `ref`；仓库里 `python3 bin/ref`；能接规则服务（MCP）的用工具 `ref_search`。
- 新增一条（用户给的都要记，只看了没用上也记）：`ref new <短名> --title 标题 --url 链接 --type 项目|文章|工具 --tags a,b`，改好正文后 `ref index`、`ref check`，和借鉴落地的改动放同一个 PR；落地时 CHANGELOG 写出处。
- 同一资料只一条：复看就改那一条的看的日期和正文，不另建。

## 怎么写一条
front matter（键用英文，方便脚本）：
| 键 | 含义 | 必填 |
|---|---|---|
| title | 标题（仓库写 owner/name，文章写全名） | 是 |
| url | 链接 | 是 |
| type | 项目 / 文章 / 工具 | 是 |
| license | 许可（MIT、未声明、无开源许可……；文章可空） | 否 |
| seen | 看的日期 YYYY-MM-DD（复看改成最近一次，正文写历次） | 是 |
| tags | 标签，[a, b] | 是 |
| status | 借鉴（用上了）/ 参考（只看或跟踪）/ 备用（装了不默认用）/ 弃用 | 是 |
| snapshot | archive.org 快照链接，能取则写；archive.org 存不到正文的（如微信公众号文章跳验证页），用浏览器过验证取全文，存服务器 /root/ops/projects/ai-workflow/ref-snapshots/<短名>.md（全文不进公开仓库），写 `server:projects/ai-workflow/ref-snapshots/<短名>.md`；都取不到才留空 | 否 |

正文三节：`## 摘要`（最多三行）、`## 借鉴了`（每点写落在哪个文件 / PR；没有写「暂无」）、`## 没借鉴`（点 + 原因）。CI 跑 `ref check`：必填字段齐、取值合法、索引和文件一致。

## 索引

<!-- 索引开始：由 bin/ref index 生成，勿手改 -->
共 28 条。

| 短名 | 标题 | 类型 | 状态 | 标签 | 看的日期 |
|---|---|---|---|---|---|
| [ai-customer-service-workbench](items/ai-customer-service-workbench.md) | [darren00111/ai-customer-service-workbench](https://github.com/darren00111/ai-customer-service-workbench) | 项目 | 借鉴 | 项目相关、客服、工作台 | 2026-12-01 |
| [andrej-karpathy-skills](items/andrej-karpathy-skills.md) | [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) | 项目 | 借鉴 | 技能、编码 | 2026-12-01 |
| [anthropics-skills](items/anthropics-skills.md) | [anthropics/skills](https://github.com/anthropics/skills) | 项目 | 借鉴 | 技能、界面、测试 | 2026-12-01 |
| [finesse-brief](items/finesse-brief.md) | [mouse-lin/finesse-brief](https://github.com/mouse-lin/finesse-brief) | 项目 | 借鉴 | 技能、工作台、规格 | 2026-12-01 |
| [finesse-term](items/finesse-term.md) | [mouse-lin/finesse-term](https://github.com/mouse-lin/finesse-term) | 项目 | 借鉴 | 技能、界面、术语 | 2026-12-01 |
| [github-actions-billing](items/github-actions-billing.md) | [GitHub Actions 计费（公开库标准机器免费；私有库 Windows ×2、macOS ×10）](https://docs.github.com/en/billing/managing-billing-for-your-products/managing-billing-for-github-actions/about-billing-for-github-actions) | 工具 | 借鉴 | github、ci、计费、规则依据 | 2026-12-01 |
| [github-branch-protection](items/github-branch-protection.md) | [GitHub 分支保护（私有库需付费版，公开库免费）](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) | 工具 | 借鉴 | github、合并、规则依据 | 2026-12-01 |
| [github-hosted-runner-limits](items/github-hosted-runner-limits.md) | [GitHub 托管机器限制（单任务 6 小时、Linux 空余磁盘约 14GB、缓存 10GB）](https://docs.github.com/en/actions/administering-github-actions/usage-limits-billing-and-administration) | 工具 | 借鉴 | github、ci、限制、规则依据 | 2026-12-01 |
| [github-node20-deprecation](items/github-node20-deprecation.md) | [GitHub Actions 弃用 Node 20](https://github.blog/changelog/2025-09-19-deprecation-of-node-20-on-github-actions-runners/) | 文章 | 借鉴 | github、ci、action、规则依据 | 2026-12-01 |
| [harness2](items/harness2.md) | [google-research/harness2（Harness²）](https://github.com/google-research/harness2) | 项目 | 借鉴 | 规则预算、教训、效果回查、提示注入、交付自查 | 2026-12-05 |
| [hindsight](items/hindsight.md) | [vectorize-io/hindsight](https://github.com/vectorize-io/hindsight) | 项目 | 借鉴 | 记忆、经验、冲突检测 | 2026-12-03 |
| [i-have-adhd](items/i-have-adhd.md) | [ayghri/i-have-adhd](https://github.com/ayghri/i-have-adhd) | 项目 | 借鉴 | 技能、输出、沟通 | 2026-12-01 |
| [lunacode-fork](items/lunacode-fork.md) | [公众号「道拾叁」2026-12-06 文章《LunaCode v1.0.1 开源发布》（nidao003/lunacode 基于 pingdotgg/t3code）](https://mp.weixin.qq.com/s/MjYj5Nnu6nZejcqueTtU0A) | 文章 | 借鉴 | fork、二开、上游同步、github | 2026-12-08 |
| [memory-8-strategies](items/memory-8-strategies.md) | [公众号「智能体AI」2026-10-02 文章《Agent 记忆到底怎么做？一文讲透 8 种 Memory 策略，从窗口到 Memory OS》](https://mp.weixin.qq.com/s/KHXvhFMVdyyy3sV2VciYyw) | 文章 | 借鉴 | 记忆、上下文 | 2026-12-01 |
| [ponytail](items/ponytail.md) | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | 项目 | 借鉴 | 技能、编码、精简 | 2026-12-01 |
| [spec-superflow](items/spec-superflow.md) | [MageByte-Zero/spec-superflow](https://github.com/MageByte-Zero/spec-superflow) | 项目 | 借鉴 | 工作流、流程、验证 | 2026-11-30 |
| [stitch-skills](items/stitch-skills.md) | [google-labs-code/stitch-skills](https://github.com/google-labs-code/stitch-skills) | 项目 | 借鉴 | 技能、设计、界面 | 2026-12-01 |
| [teamai-cli](items/teamai-cli.md) | [Tencent/teamai-cli](https://github.com/Tencent/teamai-cli) | 项目 | 借鉴 | 工作流、规则管理、技能、经验 | 2026-12-11 |
| [trace-skills-mcp](items/trace-skills-mcp.md) | [公众号「夏愿678」2026-12-04 文章《别瞎猜Bug在哪了！Trace+Skills+MCP全流程实战》](https://mp.weixin.qq.com/s/HY2uVLOj8Bf2TDynVTrtcw) | 文章 | 借鉴 | 测试、排障、playwright、证据包 | 2026-12-05 |
| [botark](items/botark.md) | [qybaihe/botark](https://github.com/qybaihe/botark) | 项目 | 参考 | 项目相关、上游 | 2026-12-01 |
| [codex-host](items/codex-host.md) | [CodexHost（多编程 Agent 工作台：群聊、交接、委派）](https://github.com/BytePioneer-AI/codex-host) | 项目 | 参考 | github、上下文、工作流、项目相关 | 2026-12-06 |
| [mattpocock-skills](items/mattpocock-skills.md) | [mattpocock/skills](https://github.com/mattpocock/skills) | 项目 | 参考 | 技能、编码 | 2026-12-01 |
| [rae-article](items/rae-article.md) | [公众号「野生码匠」2026-12-05 文章《别再手扒 F12 了！这个开源神器把任意网站直接“逆向”成现成 API 客户端》](https://mp.weixin.qq.com/s/BySGSRQe7mrzgjPcaIvbTw) | 文章 | 参考 | 逆向接口、抓包、自动化、项目相关 | 2026-12-06 |
| [reverse-api-engineer](items/reverse-api-engineer.md) | [kalil0321/reverse-api-engineer（rae：录浏览器流量，AI 生成接口客户端）](https://github.com/kalil0321/reverse-api-engineer) | 项目 | 参考 | 逆向接口、抓包、自动化、项目相关 | 2026-12-06 |
| [silverbullet](items/silverbullet.md) | [silverbulletmd/silverbullet](https://github.com/silverbulletmd/silverbullet) | 项目 | 参考 | 知识库、笔记、markdown | 2026-12-05 |
| [ui-ux-pro-max-skill](items/ui-ux-pro-max-skill.md) | [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | 项目 | 参考 | 技能、设计、界面、无障碍 | 2026-12-01 |
| [finesse-ui](items/finesse-ui.md) | [mouse-lin/finesse-skill](https://github.com/mouse-lin/finesse-skill) | 项目 | 备用 | 技能、界面、动效 | 2026-12-01 |
| [oil-ui](items/oil-ui.md) | [oil-oil/oil-ui](https://github.com/oil-oil/oil-ui) | 项目 | 备用 | 技能、界面、设计 | 2026-12-01 |
<!-- 索引结束 -->
