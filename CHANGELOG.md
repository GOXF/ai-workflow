# 修改记录（公开部分）

更早的记录含机器和地址等私密信息，保存在服务器 CHANGELOG-private.md。

## 2026-12-01 北京 · 建立本仓库
- 把工作方式从服务器搬进公开仓库，便于持续优化、多人协作；私密内容留服务器，文中用尖括号占位符。
- 新增：体检 bin/audit.py（含多 PR 改同一文件检查）、合并前查绿 bin/merge-check.py、教训本 LESSONS.md、隐私检查 CI。
- 新增文档：docs/diagrams.md（流程图合集）、docs/server-role.md（服务器是角色、本地电脑内网穿透）、docs/memory.md（记忆分层、多 AI 同时干活）、references/（参考项目）。
- 规则：教训回流、合并前查绿、通用规则副本按指纹核对、项目规则副本按 AGENTS.md 提交号核对、公开库默认用 GitHub 自带机器、生产机先探活。

## 2026-11-26 至 11-30 北京 · 前身（摘要）
- 11-26 定稿通用规则；11-29 改为不绑定具体 AI 工具，建立四层分工与 STANDARD.md、onboarding.md、模板。
- 11-30 建服务器编译机（私有库），借鉴 spec-superflow 三条规则，加公共 SSH 私钥接入。
