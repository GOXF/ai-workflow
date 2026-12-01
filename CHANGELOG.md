# 修改记录（公开部分）

更早的记录含机器和地址等私密信息，保存在服务器 CHANGELOG-private.md。

## 2026-12-01 北京 · 规则服务
- 规则服务 bin/mcp-rules.py：只读 MCP，Skills 扩展 + 普通工具 list_rules/get_rule/fingerprint，现读仓库文件；说明 docs/mcp-rules.md；CI 查规则文件齐全（#16，计划用户 2026-12-01 17:25 北京批准）。
- 规则服务已部署到服务器（用户 18:02 北京同意）；onboarding 加接入说明，GLOBAL-RULES「副本核对」可用 MCP 指纹；audit.py 在线检查规则服务（#17）。

## 2026-12-01 北京 · 当天改进（PR #1–#12）
- 体检：查服务器 /root/ops 克隆与仓库是否一致（#1）。
- 项目列表 list-projects.py 一行一个、连续编号，原样贴给用户（#2）；本仓库登记为项目，加 AGENTS.md、handoff/state.md（#10）。
- 教训改为服务器私有收件箱，处理后去隐私归档到 lessons/archive.md（#4）；从每周改为每天 21:00 汇总，安全类当场报（#12）。
- 回复模板 templates/reply.md（#4）；开工先认领 bin/claim.py（#5）。
- 登录：所有 AI 共用一把公共 SSH 钥匙，不各自生成（#3、#6）；规则冲突时停下问用户。
- 合并前查绿：PR 标「修主线」且自身全绿可放行（#7，待用户定是否保留）。
- 分工：做工作流的不跨去修项目仓库，体检问题转项目待办（#8）。
- 规则只在仓库，服务器私密文件只放值和条目；先合并再改服务器；教训规则搬到 lessons/README.md；CI 查 PR 是否记了 CHANGELOG；体检查私密文件夹规则、修正交接误报（#14）。
- 提交作者一律用 GitHub 匿名邮箱（#9）；GitHub 已开「阻止暴露邮箱的推送」。

## 2026-12-01 北京 · 建立本仓库
- 把工作方式从服务器搬进公开仓库，便于持续优化、多人协作；私密内容留服务器，文中用尖括号占位符。
- 新增：体检 bin/audit.py（含多 PR 改同一文件检查）、合并前查绿 bin/merge-check.py、教训本 LESSONS.md、隐私检查 CI。
- 新增文档：docs/diagrams.md（流程图合集）、docs/server-role.md（服务器是角色、本地电脑内网穿透）、docs/memory.md（记忆分层、多 AI 同时干活）、references/（参考项目）。
- 规则：教训回流、合并前查绿、通用规则副本按指纹核对、项目规则副本按 AGENTS.md 提交号核对、公开库默认用 GitHub 自带机器、生产机先探活。

## 2026-11-26 至 11-30 北京 · 前身（摘要）
- 11-26 定稿通用规则；11-29 改为不绑定具体 AI 工具，建立四层分工与 STANDARD.md、onboarding.md、模板。
- 11-30 建服务器编译机（私有库），借鉴 spec-superflow 三条规则，加公共 SSH 私钥接入。
