# 服务器命令 MCP（aiw-shell-mcp）

2026-12-09 北京加（依据：用户 2026-12-09 16:11 北京「现在是开发机生产机可以，没啥问题啊」，批准服务器开同开发机桥一样的长效网址 MCP）。

## 用途
让 AI 工具不经 SSH 也能在服务器上干活：网址本身就是长效钥匙，把网址加进 AI 工具（远程 MCP，streamable HTTP）即用，用法同开发机桥。接了就优先用它，没有才 SSH 直连（2026-12-09 改，依据：用户 2026-12-09 16:41 北京「有 mcp 的都优先走 mcp」）。
工具（都以 root 身份）：
- `run_command(command, timeout=120)`：跑 bash（工作目录 /root），timeout 上限 600 秒；返回 exit_code、stdout、stderr、timed_out；stdout、stderr 各超过 10 万字符截断，note 里说明；超时结束整个进程组并返回已有输出。
- `read_file(path, offset=0, max_bytes=200000, encoding=text|base64)`：上限 500 万字节，truncated 表示后面还有。
- `write_file(path, content, mode=overwrite|append, encoding=text|base64, make_dirs=false)`。

## 地址
`https://<规则服务域名>/shell/<钥匙>/mcp`。域名同规则服务（见服务器 local.md「规则服务地址」）；完整网址见密码库条目 `服务器/<规则服务域名>/shell-mcp`。网址即权限（等于服务器 root），只放进 AI 工具自己的密钥/配置存储，不贴进聊天、记忆、报告、仓库。

## 组成
- 代码 bin/shell-mcp/aiw-shell-mcp.py（fastmcp，复用规则服务的虚拟环境 /opt/aiw-mcp），只绑 127.0.0.1:8796。服务只认 `/shell/<钥匙>/mcp` 一个路径，其他路径 404；所以本机其他账号直连端口也拿不到 root。启动信息和访问日志都不打印路径。
- systemd：bin/shell-mcp/aiw-shell-mcp.service → /etc/systemd/system/aiw-shell-mcp.service。
- Caddy：规则服务站点下 `handle /shell/* { reverse_proxy 127.0.0.1:8796 }`；钥匙不写进 Caddyfile。
- 钥匙：/root/keys/aiw-shell-mcp-key.txt（600，随机 32 字节 url-safe），服务读取的运行副本；密码库条目存完整网址。
- 日志：/var/log/aiw-shell-mcp.log（600），每次调用一行：北京时间、工具、命令前 200 字或文件路径；不记文件内容、不记钥匙。logrotate：bin/shell-mcp/aiw-shell-mcp.logrotate → /etc/logrotate.d/aiw-shell-mcp（每周、留 8 份、压缩）。
- 自检：`python3 bin/shell-mcp/aiw-shell-mcp.py --selftest`（CI 会跑）。

## 部署（服务器）
```
install -m 644 /root/ops/bin/shell-mcp/aiw-shell-mcp.service /etc/systemd/system/
install -m 644 /root/ops/bin/shell-mcp/aiw-shell-mcp.logrotate /etc/logrotate.d/aiw-shell-mcp
systemctl daemon-reload && systemctl enable --now aiw-shell-mcp
```
代码随 /root/ops pull 更新，改了代码要 `systemctl restart aiw-shell-mcp`。

## 换钥匙（旧网址立即作废）
1. `python3 -c 'import secrets;print(secrets.token_urlsafe(32))' > /root/keys/aiw-shell-mcp-key.txt.new && chmod 600 …new && mv …new /root/keys/aiw-shell-mcp-key.txt`
2. `systemctl restart aiw-shell-mcp`（旧路径从此 404）。
3. 更新密码库条目 `服务器/<规则服务域名>/shell-mcp` 的网址（`secret rotate` 只管随机密码，这里用网页或 API 改该条目），再把新网址换进各 AI 工具。
4. 不打印钥匙值；验证只看新网址 initialize 返回 200、旧网址返回 404。

## 停用 / 回滚
1. `systemctl disable --now aiw-shell-mcp`（立刻停，网址全部失效：Caddy 返回 502）。
2. 彻底回滚：Caddyfile 用部署前备份 /root/ops-bak/Caddyfile.bak-shellmcp-20261209 还原（或删掉 `handle /shell/*` 一段），`caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy`；删 /etc/systemd/system/aiw-shell-mcp.service、/etc/logrotate.d/aiw-shell-mcp，`systemctl daemon-reload`；钥匙文件和密码库条目可留作记录或删除。
