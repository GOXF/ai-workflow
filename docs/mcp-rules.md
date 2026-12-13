# 规则服务（MCP）

bin/mcp-rules.py 把本仓库的工作流规则以只读 MCP 服务发布，默认每次请求现读仓库文件；受管端只读已送达版本。计划与验收见 docs/plans/skills-over-mcp.md。

## 发布哪些
2026-12-14 改：普通工具覆盖 bin/rulecatalog.py 明列的 27 份公开规则、说明与模板，名称和原相对路径都可读取；保留原 7 个 Skills 名和旧 total 算法。applicable 另核稳定标识、路径、内容与适用关系。目录不全、重复来源、关系循环或链接越界时拒绝；不暴露运行配置。详见 `baseline/W03.md`，先核对项目定制再更新。
启用本地版本通道时，AIW_RULE_LEDGER 指向受控目录内的发布账本，AIW_RULE_ENDPOINT 绑定已登记端；旧工具按一次请求的同一已送达版本读取。没有登记、没有版本或已撤权则拒绝，不退回任意文件。总指纹对应发布正文，含旧入口的工作流变动提示；audit.py --fp 仍对源文件计算。详见 runnorm/README.md。
另有只读工具 ref_search(query, tag, limit)：搜参考资料库 references/items/（同 `ref` 命令，打分逻辑在 bin/reflib.py），只返回仓库公开内容；全文按返回的 file 去仓库看（2026-12-05 加）。新增工具要重启 aiw-mcp 才生效（pull 只更新文件内容）。

## 两种读法
- Skills 扩展（协议 2026-07-28 及以后）：Claude、Claude Code（v2.1.331 起）、VS Code Copilot 等自动发现，按需加载，技能名形如 `aiw:global-rules`。
- 普通工具 list_rules / get_rule(name) / fingerprint：给老协议或不支持 Skills 的工具（如 Hark 的 mcpcall）。老协议握手拿不到 Skills 扩展（SDK 已知限制），用工具即可。

## 本地接入（不开端口）
```
pip install "fastmcp>=4.2,<5"
claude mcp add aiw -- python3 <仓库>/bin/mcp-rules.py
```
## 远程接入
已部署（2026-12-01 北京）：地址 <规则服务地址> 见服务器 local.md，令牌用 secret 取（条目名见 local.md；运行副本 /root/keys/aiw-mcp-token.txt）；服务随 /root/ops 每 30 分钟 pull 自动更新，不用重启。各工具怎么接见 onboarding.md「规则服务」。体检 audit.py 会在服务器本机调 fingerprint，和仓库指纹不一致或连不上就报 ✖。

## 自检
- `python3 bin/mcp-rules.py --check`：默认核对仓库指纹（与 `sha256sum 文件 | cut -c1-12` 一致），缺文件则失败。配置受管端时，自检、正文和总指纹均只使用该端已送达的可读内容；停用项不列出，无权或无可读规则则自检失败。自检成功不代表已加载。
- `npx @modelcontextprotocol/inspector --cli --protocol-era modern python3 bin/mcp-rules.py --method skills/list --verify`：按 SEP-2640 校验摘要、大小、frontmatter。
