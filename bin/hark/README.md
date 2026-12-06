Hark 沙箱用的两个小脚本（沙箱没有 ssh 客户端）。沙箱重置后从这里复制回 /workspace/work/bin/ 即可。
- srv '<命令>' [超时秒]：paramiko + 服务器登录钥匙跑命令，校验 /workspace/.ssh/known_hosts，超时退出码 124；22 端口拒连时等 30 秒自动重试一次，再拒退出码 75、3 分钟内不再连；srv --bg <名字> '<命令>' 后台跑长命令，srv --poll <名字> 看结果。
- srvput 本地文件 服务器路径：base64 拼进命令传文件。
- 首次用：pip install --target /workspace/work/pylib paramiko；服务器地址（见 local.md）写进 /workspace/.ssh/srv-host（权限 600）。
- vault-tunnel（在 bin/vault/）：沙箱里直接调服务器密码库 API，没有 ssh 时自动用 paramiko 做端口转发：python3 bin/vault/vault-tunnel check。
