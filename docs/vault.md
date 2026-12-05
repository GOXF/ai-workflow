# 密码库（Vaultwarden）与 secret 命令

真实地址、AI 账号、组织名写在服务器私密说明 projects/Vaultwarden.md，本文只写通用用法。
依据：用户 2026-12-05 03:26 北京原话要点「密码要先记录起来，然后再去注册或登录，其他 AI 也能读取」「同个网站不能有多个账号，多个账号就直接覆盖了」；03:37 北京批准「先记再注册」+ 分类 + 同一网站多账号不能互相覆盖。

## 放在哪
- AI 账号只读：用户共享的「AI 可读」集合（用户自己的条目）。
- AI 账号只写：同一组织下的「AI 新建」集合（可编辑）。AI 建的、改的都只在这里；用户私人条目不碰。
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
```
- `new`：生成强密码（默认 24 位，含大小写、数字、符号）→ 写进「AI 新建」→ 同步后读回比对 → 才输出「已存：<条目名>」。默认不打印密码；`--print` 只把密码写到标准输出，给浏览器填表的管道用，别让它进聊天和日志。
- `rotate`：只认完整条目名，只改「AI 新建」里的条目；旧值进 Vaultwarden 自带的密码历史，读回确认新值、旧值在历史里才算成功。
- 取值：只给网站且有多个账号时，列出候选并以退出码 3 结束，不随便取第一个；加 `--user` 精确取。老条目（不按命名规则的）按名字或 uri 主机照样能取。
- `--by` 不写时读环境变量 SECRET_BY，建议设成「工具/账号」。

退出码：0 成功 · 1 用法 · 2 找不到 · 3 多个候选（没取） · 4 已存在（没覆盖） · 5 没有可写集合（没写） · 6 写后读回不一致（别去网站提交） · 7 bw 出错 · 8 清单里有条目库里没有、不一致或取不到。

## 替用户注册、改密码的顺序
1. `secret new <网站> <账号> --note <用途>`（改密码：`secret rotate <条目名>`），看到「已存」。
2. 再去网站提交；填表要密码时 `secret <网站> --user <账号>` 取，不让用户手输，不贴进聊天。
3. 网站提交失败（账号名被占等）：条目留着，在 notes 里说明，或告诉用户由用户在网页后台删；不要换个名字再建一条同账号的。
4. 没有 SSH 的工具：不经 MCP 外放密码。按 onboarding 问用户，或用工具自己的密钥存储。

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
- 怎么取（AI 与工作流一律先查库）：服务器上 `secret <条目名>`（文本值）、`secret <条目名> item`（整条 JSON，SSH 私钥在 sshKey.privateKey）、`secret <条目名> attachment <文件名> <输出路径>`（原文件，输出路径放只有自己能读的目录，用完删）；`secret list <关键词>` 查条目名。用户在密码库网页：组织「AI 共享」→ 集合「AI 新建」，打开条目看值、下载附件。文件路径只是服务运行副本的位置说明。
- 私密说明（local.md、machines.md、projects.md、projects/*.md 等）不写密码值，写「见密码库条目 <条目名>」；脚本要读的值保留，旁边注条目名。体检跑 `secret mdcheck`：私密说明里有疑似密码值、库里却没有同值条目时报「文件:行」（不打印值），退出码 8。体检也查 /root/.ssh 下的私钥文件有没有登记。
- 「AI 可读」AI 写不了：用户想把哪条变成正式只读，在网页里从「AI 新建」挪过去，AI 按条目名照样能取。

## 安装（服务器）
源码在本仓库 bin/vault/（secret、vaultlib.py、secret_write.py、secret_manifest.py、secret_files.py、secret_mdcheck.py），不含任何值；凭据文件里有 BW_EMAIL、BW_PASSWORD、BW_SERVER。
```
install -d /usr/local/lib/aiw-vault
install -m 755 bin/vault/secret /usr/local/lib/aiw-vault/
install -m 644 bin/vault/vaultlib.py bin/vault/secret_write.py bin/vault/secret_manifest.py bin/vault/secret_files.py bin/vault/secret_mdcheck.py /usr/local/lib/aiw-vault/
ln -sfn /usr/local/lib/aiw-vault/secret /usr/local/bin/secret
```
离线测试：`python3 tests/test_vault.py`。实测只用 `.invalid` 测试域名；没有「AI 新建」时可设 `SECRET_TEST_PERSONAL=1` 把 `.invalid` 测试条目写进 AI 账号自己的库，测完删掉（其他域名一律不允许）。
