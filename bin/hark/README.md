Hark 沙箱用的小脚本（沙箱没有 ssh 客户端）。沙箱重置后把 srv、srvput、srv_rate.py 一起复制回 /workspace/work/bin/ 即可。
- srv '<命令>' [超时秒]：paramiko + 服务器登录钥匙跑命令，校验 /workspace/.ssh/known_hosts，超时退出码 124；22 端口拒连时等 30 秒自动重试一次，再拒退出码 75、3 分钟内不再连；srv --bg <名字> '<命令>' 后台跑长命令，srv --poll <名字> 看结果。每次连接前本机限速：30 秒内最多 5 次（服务器 ufw 限 6 次），超了自动排队等，不用手动数。
- srvput 本地文件 服务器路径：base64 拼进命令传文件（大于 90KB 走 SFTP），同样过本机限速。
- srv_rate.py：限速模块，记录在 /workspace/.ssh/srv-conn，多个 srv 并发时用文件锁排队。
- 首次用：pip install --target /workspace/work/pylib paramiko；服务器地址（见 local.md）写进 /workspace/.ssh/srv-host（权限 600）。
- vault-tunnel（在 bin/vault/）：沙箱里直接调服务器密码库 API，没有 ssh 时自动用 paramiko 做端口转发：python3 bin/vault/vault-tunnel check。
