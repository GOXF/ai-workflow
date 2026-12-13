# 控制台（ops 页面）

服务器上的机器全貌页 / 任务页 / 日程页的代码和模板。仓库公开，所以：

- `src/`：页面生成和后台脚本（gen.py、refresh.py、watch.py 等）和 template.html、login.html、theme/。
  IP、域名、账号、机器名、钥匙路径都写成 `@@名字@@` 占位符。
- `systemd/`：对应的 systemd 单元（同样带占位符）。
- `vars.example.json`：所有占位符的名字（值是假的）。真值在服务器的私密文件里，不进仓库。
- `render.py`：把占位符换成真值，写到运行目录（服务一直从运行目录跑，不用改服务）。

## 运行目录和数据

运行目录里除了生成出来的代码，还有数据，render.py 不碰：
`*.json`（任务、到期、网址、分组、提醒等）、`auth.json`（登录，600）、`life/`、`bak/`、`out.html`、`board.json`。
私密值文件 `console.vars.json` 也在运行目录（600）。

## 改页面

1. 在仓库改 `console/src/` 或 `console/systemd/`，需要新的 IP/域名就在模板里写新占位符，并在服务器私密文件和 `vars.example.json` 里加同名键。
2. 走 PR，合并后服务器 `/root/ops` 自动拉取。
3. 在服务器跑 `python3 /root/ops/console/render.py --dry-run` 看会改哪些，再去掉 `--dry-run` 跑；旧文件在 `bak/render-时间/`。
4. 改了 systemd 单元：对比运行目录 `systemd/` 和 `/etc/systemd/system/`，拷过去再 `systemctl daemon-reload`。
5. 回滚：把 `bak/render-时间/` 里的文件拷回运行目录，或 revert PR 后再跑一次 render.py。

`tests/test_console.py` 检查仓库里没有漏掉的 IP、域名、账号，以及每个占位符在 `vars.example.json` 里都有。
