# 规则服务（MCP）

bin/mcp-rules.py 把本仓库的工作流规则以只读 MCP 服务发布，内容每次请求现读仓库文件，不留副本。计划与验收见 docs/plans/skills-over-mcp.md。

## 发布哪些
global-rules、onboarding、workflow、standard、skills-guide、lessons、reply-template（对照表在脚本 RULES 里）。只有公开文件，没有写入或执行命令的工具。

## 两种读法
- Skills 扩展（协议 2026-07-28 及以后）：Claude、Claude Code（v2.1.331 起）、VS Code Copilot 等自动发现，按需加载，技能名形如 `aiw:global-rules`。
- 普通工具 list_rules / get_rule(name) / fingerprint：给老协议或不支持 Skills 的工具（如 Hark 的 mcpcall）。老协议握手拿不到 Skills 扩展（SDK 已知限制），用工具即可。

## 本地接入（不开端口）
```
pip install "fastmcp>=4.2,<5"
claude mcp add aiw -- python3 <仓库>/bin/mcp-rules.py
```
## 远程接入
服务器部署后由私密说明给出地址和令牌（环境变量 AIW_MCP_TOKEN 开启 Bearer 校验）。部署是改服务器，要用户同意。

## 自检
- `python3 bin/mcp-rules.py --check`：列出各规则和指纹（与 `sha256sum 文件 | cut -c1-12` 一致），缺文件则失败。CI 会跑。
- `npx @modelcontextprotocol/inspector --cli --protocol-era modern python3 bin/mcp-rules.py --method skills/list --verify`：按 SEP-2640 校验摘要、大小、frontmatter。
