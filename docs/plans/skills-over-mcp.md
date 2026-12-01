# 计划：用 MCP 发布工作流规则（Skills over MCP）

状态：用户 2026-12-01 17:25 北京批准；任务 1–6 已完成（2026-12-01 北京）；Hark mcpcall 与 Claude Code 真机实测待接入时做

## 要解决的问题
各 AI 手里存的是规则副本：要比指纹、过期要重读覆盖、只能聊天的工具要用户贴，Hark 项目规则还装不下大文件。教训收件箱里多条都是「副本旧了」。

## 思路
在服务器跑一个只读 MCP 服务，内容直接取自服务器上的本仓库克隆（cron 每 30 分钟 pull），所以永远是 main 最新版。同时用两种方式提供：
1. **Skills 扩展**（io.modelcontextprotocol/skills，SEP-2640 已定稿）：skills/list、skills/get、resources/read。Claude、Claude Code（v2.1.331 起，公开 Beta）等支持的工具自动发现、按需加载，不用装副本。
2. **普通工具**（给不支持 Skills 扩展的工具，如 Hark 的 mcpcall）：`list_rules`、`get_rule(name)`、`fingerprint()`。这些工具的本地副本缩成三行：「开工调用 get_rule 读最新规则」。

## 发布哪些
GLOBAL-RULES、onboarding、WORKFLOW、STANDARD、skills.md、lessons/README、templates/reply.md，各做成一个技能目录（SKILL.md 带 name、description，正文就是原文件）。只发本仓库（公开内容），不发服务器私密文件、钥匙、projects/*。

## 不做什么
- 不发任何私密内容；不提供写入或执行命令的工具。
- 不改现有规则内容；副本与指纹机制保留，作为 MCP 连不上时的退路。
- 不用 Tasks、Elicitation、File Uploads（对现在的工作流用处不大）。

## 验收条件
- MCP Inspector（skill 校验）对服务 skills/list、skills/get、resources/read 通过，摘要与大小一致。
- Claude Code 接上后 `/skills` 能看到并加载 GLOBAL-RULES。
- Hark 用 mcpcall 调 get_rule 能拿到与服务器文件 sha256 一致的内容。
- 仓库合并新提交后 30 分钟内，MCP 返回的指纹随之变化。
- 隐私检查 CI 绿；体检 audit.py 增加一项「MCP 服务在线、指纹与克隆一致」。

## 主要风险
- **服务器要开一个对外端口**（安全事项，需用户同意）：只读、内容本来就公开；用 HTTPS 加路径钥匙（钥匙存 /root/keys/），限流。也可先只给 Claude Code 用本地 stdio 方式（克隆仓库后本地运行，不开端口），验证好再上远程。
- Skills 扩展还是公开 Beta，客户端行为可能变；退路是副本机制。
- Hark 是否支持 Skills 扩展未验证，先走普通工具。
- 部署要改服务器（加服务、反向代理），先备份、留回滚（停服务即可）。

## 任务清单
1. [x] bin/mcp-rules.py：依赖 fastmcp>=4.2（官方 Python SDK 的 Skills 支持尚未发布），单文件约 140 行，支持 stdio 与 HTTP。
2. [x] 技能清单由脚本从仓库文件生成，摘要现场计算。
3. [x] 本地实测：MCP Inspector --verify 7 个技能全部 verified；stdio、HTTP（无令牌 401、有令牌通过）均通；改文件不重启即更新。Claude Code 真机未测（沙箱没有），留给接入时。
4. [x] 经用户同意（2026-12-01 18:02 北京）后部署到服务器（systemd + 反向代理 + 路径钥匙），记 CHANGELOG-private。
5. [x] onboarding.md 各工具小节加「接 MCP 规则服务」，GLOBAL-RULES「副本核对」加一句：能连 MCP 的以 MCP 为准。
6. [x] audit.py 加在线检查；CHANGELOG、state 更新。

预计：批准后约 2 小时完成 1–3（北京 2026-12-01 20:00 前），4–6 视你同意部署的时间再定。
