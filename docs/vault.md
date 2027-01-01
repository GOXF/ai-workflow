# 密码库（Vaultwarden）与 secret 命令

真实地址、AI 账号、组织名写在服务器私密说明 projects/Vaultwarden.md，本文只写通用用法。
依据：用户 2026-12-05 03:26 北京原话要点「密码要先记录起来，然后再去注册或登录，其他 AI 也能读取」「同个网站不能有多个账号，多个账号就直接覆盖了」；03:37 北京批准「先记再注册」+ 分类 + 同一网站多账号不能互相覆盖。

## 放在哪
- AI 账号只读：用户开放给 AI 读的「AI 可读」集合（用户自己的条目）。
- AI 账号只写：同一组织下的「AI 新建」集合（可编辑）。AI 建的、改的都只在这里；用户私人条目不碰。
- 组织名 2026-12-06 由「AI 共享」改为「GOXF 服务器」（集合名不变）。secret 只按集合名「AI 新建」找写入位置、按条目名读取，不看组织名，改名不影响读写。
- 集合要由密码库所有者在网页后台建（组织密钥只在所有者那边），步骤见服务器私密说明。没建好时 `secret new` 直接报错（退出码 5），不会写到别处。

## 命名（防撞）
条目名「项目/网站域名/账号」，例如 `通用/example.com/alice@example.com`。录服务器密钥时中间段可以是服务名（如 `服务器/frps/token`），这时 uri 必须单独给。
- 网站写主机名：去掉协议、路径、端口和开头的 www.。项目默认「通用」，按项目分文件夹。
- uri、username 必填；notes 自动写「建：工具/账号；日期：北京时间；用途」。
- 同名，或同网站同账号（哪怕在别的项目下）都算已存在：拒绝，不覆盖。

## 用法（在服务器上跑）
```
secret new <网站> <账号> [--project P] [--len N] [--note 用途] [--by 工具/账号] [--print]
secret rotate <条目名> [--len N] [--note 原因] [--by 工具/账号] [--print]
secret <网站> --user <账号> [password|username|totp|notes|uri|item]
secret <条目名> [字段]
secret <条目名|网站> attachment <附件名> [输出路径]
secret list [关键词]
secret import <网站或服务> <账号或用途> [--project P] [--uri U] [--src 来源文件] [--user 用户名] [--note 用途] < 值
secret manifest import|check <清单.json>
secret mdcheck <文件...>
secret catalog [输出.md] [--check|--scan]
```
- `new`：生成强密码（默认 24 位，含大小写、数字、符号）→ 写进「AI 新建」→ 同步后读回比对 → 才输出「已存：<条目名>」。默认不打印密码；`--print` 只把密码写到标准输出，给浏览器填表的管道用，别让它进聊天和日志。
- `import`（录入已有或服务器自生成的值）成功时打印「已录：<条目名>（已读回确认）」，等同 `new` 的「已存」，可以接着用；没看到这行就当没录（2026-12-12 教训）。
- `rotate`：只认完整条目名，只改「AI 新建」里的条目；旧值进 Vaultwarden 自带的密码历史，读回确认新值、旧值在历史里才算成功。
- 取值：只给网站且有多个账号时，列出候选并以退出码 3 结束，不随便取第一个；加 `--user` 精确取。老条目（不按命名规则的）按名字或 uri 主机照样能取。
- `--by` 不写时读环境变量 SECRET_BY，建议设成「工具/账号」。

退出码：0 成功 · 1 用法 · 2 找不到 · 3 多个候选（没取） · 4 已存在（没覆盖） · 5 没有可写集合（没写） · 6 写后读回不一致（别去网站提交） · 7 bw 出错 · 8 清单里有条目库里没有、不一致或取不到。

## 替用户注册、改密码的顺序
1. `secret new <网站> <账号> --note <用途>`（改密码：`secret rotate <条目名>`），看到「已存」。
2. 再去网站提交；填表要密码时 `secret <网站> --user <账号>` 取，不让用户手输。
3. 网站提交失败（账号名被占等）：条目留着，在 notes 里说明，或告诉用户由用户在网页后台删；不要换个名字再建一条同账号的。
4. 接了服务器命令 MCP（有 run_command）的等同 SSH，照样在服务器跑 secret。只接了只读规则 MCP 或两样都没有的：不经 MCP 外放密码，按 onboarding 问用户，或用工具自己的密钥存储（2026-12-09 加，依据：全流程走查漏洞，用户 2026-12-09 20:50 北京批）。

## 服务器上已有的令牌、密码（2026-12-05 加，依据：用户 2026-12-05 14:36 北京要求「把服务器上目前所有密码/令牌/密钥都录进密码库」）
- 服务读的是原文件（/root/keys/、/etc/ 下的 env、toml、json 等），那是运行副本，录进库后也不删不改。库里那份给 AI 和用户查、给其他机器取。
- 清单放服务器私密目录（`projects/vault-manifest.json`，600），每条写条目名、uri、来源文件 src、取值写法 get（可选 user_get 取用户名）、用途 note；不录的写进 skip 并写原因。清单不含任何值。
- 取值写法：`raw`、`line:N`、`env:KEY`、`toml:KEY`、`json:/a/b[0]/c`（列表优先按 `[tag=xxx]` 挑，不怕别人改顺序）、`bearer:N`、`docker-env:容器:KEY`（src 写 `docker:容器`）、`split:分隔符:序号`，用 `|` 串起来。
- `secret manifest import <清单>`：库里没有的录进「AI 新建」（notes 自动写来源、日期、用途、「原文件仍被服务读取，勿删」），读回比对；同名已在库里的只比对，不覆盖。`check` 只比对，不写。只打印条目名和状态，不打印值。
- 新增或更换密钥：先改原文件让服务用上 → 清单加一条（或改）→ 跑 import；已有条目值变了 check 会报「不一致」，到网页或 `bw edit` 改库里那条（「AI 新建」里的）。
- 体检 `audit.py` 有清单时跑 check，并对 /root/keys 下既没录也没写不录原因的文件报警告。
- 密钥文件也进库（2026-12-05 改，取代原来的「私钥默认不进库」，依据：用户 2026-12-05 15:08 北京要求「服务器里所有账号、密码、密钥，连同密钥文件，都放进密码库；工作流对接改为查密码库；用户通过密码库网页直接看到和使用」）：清单条目写 `kind`：
  - `ssh`：SSH 私钥 → Vaultwarden「SSH 密钥」类型（网页里私钥、公钥、指纹可直接复制），原文件同时作附件；
  - `file`：TLS 私钥、API 私钥等 → 安全笔记 + 原文件附件；`attach: [路径...]` 可再附证书链等（login 条目也能附，如把凭据文件原样附上）；
  - 取值写法多一个 `sqlite:SELECT ...`（只读打开 src 指的 SQLite 库，如面板账号在数据库里的）；`uri_get` 用同样写法从 src 取网址，清单里就不用写网址。
  - notes 自动写原路径、权限、大小、sha256 前 12 位、SSH 指纹和取用方法；import / check 对附件逐个下载到内存盘临时目录比 sha256，比完即删。
- 不录的只剩会自动换的（Caddy/ACME 自动续期的证书私钥、会过期重生成的短期 JWT）、不是密钥的（脚本）和密码库自己的内部密钥，写进 skip 并写原因。
- 怎么取（AI 与工作流一律先查库）：服务器上 `secret <条目名>`（文本值）、`secret <条目名> item`（整条 JSON，SSH 私钥在 sshKey.privateKey）、`secret <条目名> attachment <文件名> <输出路径>`（原文件，输出路径放只有自己能读的目录，用完删）；`secret list <关键词>` 查条目名。用户在密码库网页：组织「GOXF 服务器」→ 集合「AI 新建」，打开条目看值、下载附件。文件路径只是服务运行副本的位置说明。
- 私密说明（local.md、machines.md、projects.md、projects/*.md 等）不写密码值，写「见密码库条目 <条目名>」；脚本要读的值保留，旁边注条目名。体检跑 `secret mdcheck`：私密说明里有疑似密码值、库里却没有同值条目时报「文件:行」（不打印值），退出码 8。体检也查 /root/.ssh 下的私钥文件有没有登记。
- 「AI 可读」AI 写不了：用户想把哪条变成正式只读，在网页里从「AI 新建」挪过去，AI 按条目名照样能取。

## 本机 API（2026-12-05 加，依据：用户 2026-12-05 15:17 北京问查库慢、有没有 API、导 md；15:41 北京批「工作流查这些采用 API，一开始就获取到 API」）
- 服务 `aiw-vault-api`：官方 `bw serve`（Vault Management API）常驻，用 AI 账号解锁，**只绑 127.0.0.1:8087**；不进 Caddy、ufw 不放行、不经 MCP 外放。用独立的 bw 数据目录（/root/.config/bw-ai-api），和 secret 的 CLI 退路不抢文件。
- 看门：`aiw-vault-api-watch.timer` 每 5 分钟跑 `vault-api watch`：连不上或锁了就重启服务（启动时重新登录解锁），然后 `POST /sync`。`secret new/rotate/import/manifest import` 写入后立即同步；普通读取上次同步超过 5 分钟才同步。
- `secret` 各子命令优先走 API；连不上或没解锁时自动退回 bw CLI，标准错误提示一次。`SECRET_NO_API=1` 强制走 CLI（排错用）。
- 状态：`/usr/local/lib/aiw-vault/vault-api status`（JSON：在跑多久、监听地址、是否只本机、解锁状态、上次同步距今秒数）；体检 audit.py 也查这几项。
- 别的电脑或沙箱：`bin/vault/vault-tunnel`（Linux/macOS/Windows，有 ssh 用 ssh，没有用 paramiko）：
  - `vault-tunnel` 开隧道（等价于 `ssh -N -L 8087:127.0.0.1:8087 root@<服务器地址>`），之后调 `http://127.0.0.1:8087`；
  - 注意：`bw serve` 只认 Host 头等于 `127.0.0.1:8087`（防 DNS 重绑定），别的值回 403。所以本地端口默认也用 8087；本地 8087 被占、改用 `--port` 别的端口时，自己调 API 要加 `-H 'Host: 127.0.0.1:8087'`（vault-tunnel 自带的 check/get 已处理）。
  - `vault-tunnel check` 只看解锁状态和上次同步；`vault-tunnel get <条目名> [password|username|totp|uri]` 取一个值到标准输出（管道给程序或存变量，别打进日志）。
- 常用端点（响应都是 `{"success":…, "data":…}`；值只给要用的程序，不打印）：
  - `GET /status`（status、lastSync）· `POST /sync`
  - `GET /list/object/items?search=<词>`（条目列表）· `GET /object/item/<id>` · `GET /object/password/<id>` · `GET /object/totp/<id>`
  - `GET /object/attachment/<附件id>?itemid=<条目id>`（附件原文件）· `POST /attachment?itemid=<id>`（multipart 字段 file）
  - `POST /object/item`、`PUT /object/item/<id>`、`POST /object/folder`（写入只写「AI 新建」，规则同 secret new）
- 风险：本机任何 root 进程都能不带口令调这个端口（服务器上没有别的登录用户，容器在 bridge 网络够不到宿主 127.0.0.1）；所以绝不改成绑 0.0.0.0、不加反代。
- 回滚：`systemctl disable --now aiw-vault-api aiw-vault-api-watch.timer`，删 /etc/systemd/system/aiw-vault-api*，`systemctl daemon-reload`；secret 自动退回 CLI，功能不变只是变慢。

## 目录（不含任何值）
- `secret catalog [输出.md]`：按文件夹分组，每条写条目名、类型、uri、用户名有/无、用途、来源路径、录入日期、附件文件名；notes 只取「用途/来源/日期」字段。默认写 /root/ops/vault-catalog.md（600，私密，不进仓库）。
- 写出前自扫：库里每个 password/totp/私钥/隐藏字段值都不能出现在目录里，再按 mdcheck 规则查疑似值；命中就不写，退出码 6。`--scan` 对现有目录再扫一次（复制给别人前用）；`--check` 比对是否过期（体检用，过期退出码 8）。

## 安装（服务器）
源码在本仓库 bin/vault/（secret、vaultlib.py、secret_write.py、secret_manifest.py、secret_files.py、secret_mdcheck.py、secret_catalog.py、vault_api.py、vault_api_serve.py、systemd/），不含任何值；凭据文件里有 BW_EMAIL、BW_PASSWORD、BW_SERVER。
```
install -d /usr/local/lib/aiw-vault
install -m 755 bin/vault/secret /usr/local/lib/aiw-vault/
install -m 644 bin/vault/vaultlib.py bin/vault/secret_write.py bin/vault/secret_manifest.py bin/vault/secret_files.py bin/vault/secret_mdcheck.py bin/vault/secret_catalog.py bin/vault/vault_api.py /usr/local/lib/aiw-vault/
install -m 755 bin/vault/vault_api_serve.py /usr/local/lib/aiw-vault/vault-api
ln -sfn /usr/local/lib/aiw-vault/secret /usr/local/bin/secret
install -m 644 bin/vault/systemd/aiw-vault-api.service bin/vault/systemd/aiw-vault-api-watch.service bin/vault/systemd/aiw-vault-api-watch.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now aiw-vault-api aiw-vault-api-watch.timer
```
离线测试：`python3 tests/test_vault.py`。实测只用 `.invalid` 测试域名；没有「AI 新建」时可设 `SECRET_TEST_PERSONAL=1` 把 `.invalid` 测试条目写进 AI 账号自己的库，测完删掉（其他域名一律不允许）。

## 看凭据文件的形状（2026-12-13 加，依据：教训 12-13 13:50 北京 sed 遮挡打印，凭据进上下文同类累计多次）
只想知道文件格式、有几把钥匙、是否变了：python3 bin/keyinfo.py <文件>，只出行数、每行长度、前缀类型、sha256 前 8 位，不出任何原文片段。不要用 sed/grep 遮挡后打印。

## MCP 与 SSH 条目命名（2026-12-27 加，依据：用户 2026-12-27 15:15 北京原话「密码库可以改名。按你推荐。」「C2也是按你推荐」）
- MCP 类（机器 MCP 完整网址、桥的链接钥匙、后端 Bearer、总钥匙）：`MCP/<机器名>`；一台有多个桥/钥匙用 `MCP/<机器名>/<桥名>`（如 `MCP/东京 Oracle A1/直连`、`MCP/东京 Oracle A1/经LLY中转`、`MCP/开发机 DESKTOP-VL1DS27/haisiku-path-key`）。放文件夹「MCP」。
- SSH 类（SSH 钥匙、root 密码登录）：`SSH/<机器名>/<用户>`；出站钥匙写 `SSH/<所在机器>/出站-<用途>`；多台共用的写 `SSH/共用/<名字>`，备注列出用它的机器。放文件夹「SSH」。
- 机器名照抄 `/root/ops/inventory.json` 的 `machines[].name`（含「·」和空格，如 `新加坡 · LLY`、`干杯 5 号线`、`干杯 CN2 GIA Mini`）；开发机/生产机写成「开发机 DESKTOP-VL1DS27」「生产机 DESKTOP-Q2AQGNG」。
- 每条备注首行：`机器：<机器名>（补充说明）；类型：MCP` 或 `类型：SSH`。资产清单（bin/inventory）按「机器：」行把条目挂到机器上；出站钥匙那行带「出站」两字，不挂到所在机器。
- Shlii DMIT LAX 280G：用户 2026-12-27 15:21 北京说不会开 MCP，15:35 已录入经 LLY 中转的 `MCP/Shlii DMIT LAX 280G`；SSH 见 `SSH/Shlii DMIT LAX 280G/root`（钥匙）、`.../root-密码`。
- 已知限制：`secret manifest` 的清单校验（vaultlib.parse_name）要求「三段且中间段无空格」，`MCP/<机器名>` 与中间段带空格的 `SSH/...` 名字过不了，清单里这类条目会让 `manifest check/import` 整体报「清单条目缺 name」退出码 1——待修 secret（见 CHANGELOG-private 2026-12-27）。取值 `secret <条目名>` 按全名精确匹配，不受影响（名字含空格要加引号）。
- 不确定去留的条目放文件夹「待确认」，不改名、不删，等用户定。
- 改名对照表（不含值）：/root/ops/archive/vault-pre-rename-20261227/mapping.json。
