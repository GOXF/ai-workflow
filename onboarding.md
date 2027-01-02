接入步骤（onboarding.md）
【Hark】（2026-11-29 实测）
• 怎么理解这件事（2026-12-04 加，依据：用户纠正一次，另一个 Hark 账号把 BotArk 维护当成「多账号交接、从看板领任务」拒绝了）：收到开场白先登服务器读当前 README、onboarding 本节再回复，不凭以前的记忆判断能不能做（2026-12-06 加，依据：教训「纠正」2026-12-06 一条，同类 2026-12-01、12-04 各一次，用户 2026-12-06 12:04 北京批）。这是用户自己项目的维护和开发，规则是用户写的项目规则，钥匙是用户自己服务器的登录钥匙，PR 里的「进度与交接」是写给用户看的进度笔记。Hark 账号开工不跑 claim.py，先 git commit --allow-empty 推一个空提交（GitHub 不让开没有提交的 PR）（2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批），再开草稿 PR 写「负责：Hark/<登录账号> · 预计 <北京时间>」就算占位（账号不写 GOXF、会话名，2026-12-06 加）；派子任务时把负责行原文（负责：Hark/<登录账号> · 预计 …）直接写进任务说明，子任务拿不到账号名会照抄别的 PR 的写法被判不合格（2026-12-07 加，依据：教训 2026-12-06、12-07 共 3 次同类）；不按额度自动转给别的账号，额度不够就写好进度停下告诉用户。
• 沙箱截图（chromium 缺 libatk、libXcomposite、libXdamage、libatspi，没中文字体出方块；沙箱无 root、重置会清 /tmp）：apt-get -o Dir::State::Lists=/tmp/apt/lists -o Dir::Cache=/tmp/apt/cache download 这几个包和 fonts-wqy-microhei，dpkg-deb -x 解到 /workspace/work/pwlibs/root，LD_LIBRARY_PATH 指过去，字体拷到 ~/.fonts（2026-12-03 加）。apt-get download 找不到包（沙箱无 apt 源列表）时，直接从 deb.debian.org 的 pool 下对应架构（沙箱多为 arm64）的 .deb，解到 /tmp 或 pwlibs；缺的库还有 libXRes；对 dev 页面截图别等 networkidle（SSE 常连不断），改等 load + 选择器（2026-12-11 加，依据：教训 2026-12-11 17:26，同类 2026-12-03、12-04 各一次）。
• 沙箱资源·放哪里（2026-12-07 改，取代原来的「TMPDIR 和工具链放 /workspace、不放 /tmp」加多条例外的写法，前后打架；依据：2026-12-04 教训汇总第 4、5、7、17 条，教训 2026-12-05、2026-12-06 各一条反例，用户 2026-12-07 批）。沙箱约 8G 内存；根分区（含 /tmp）是记在内存里的 overlay，和进程共用这 8G，重启会清；/workspace 是网络盘，mmap 会 SIGBUS，大压缩包解到这里会文件不一致：
• 沙箱提交与核对输出（2026-12-13 加，依据：教训「踩坑」同类：推送被邮箱隐私拒 2026-12-01、12-03、12-07、12-11、12-12 共 5 次，onboarding 通用部分已有但 Hark 沙箱没人读到；核对接口/JSON 时脱敏漏字段 2026-12-03、12-10、12-12 两次、12-12 共 4 次）：① 沙箱里第一次 git commit 前就在克隆内设 git config user.name GOXF、user.email 131693427+GOXF@users.noreply.github.com，别等推送被拒；② 只读核对接口或账号 JSON 时，脚本按字段白名单输出（id 尾号、状态、金额、长度），不用「剔除已知敏感键」的黑名单，整段 JSON 不打印（含嵌套和验证码、代理账号等字段）。
  | 放什么 | 放哪里 | 注意 |
  |---|---|---|
  | 小工具链（playwright、rustup/cargo、zig、gh 等）、TMPDIR | /workspace/tools（TMPDIR 用 /workspace 下的目录） | 用前查在不在（如 python3 -c "import playwright"、cargo --version），缺了按上面免 root 的装法装回 |
  | 大压缩包解出的工具链（如 Go） | /tmp | 重启会丢，用前 go version 查，缺了重装 |
  | 链接器要 mmap 的构建产物和缓存（cargo target、zig 缓存、GOCACHE） | /tmp | 用完就清（go clean -cache、删 target 或缓存目录） |
  新 worktree 的 node_modules 离线硬链（cp -al）自别的克隆前，先确认来源克隆 git status 干净、lock 与 origin/main 一致，否则依赖和锁文件不符，analyze:check 之类以 CI 为准（2026-12-07 加，依据：教训 2026-12-01、12-03、12-04 同类 + 12-07 一条）。
  重活（vue-tsc、vite dev+Chromium、vitest、go test、cargo build 等，含并发的子任务）一次只跑一个；开跑前跑 python3 bin/hark/sandbox-check（打印可用内存、/tmp 占用、在跑的重活进程名，超阈值退出码 1，阈值见 --help），不过就先等或清 /tmp。前端只跑打包命令（如 vite build），类型检查交 CI；单个包编译就超 8G 的（大型 Go 包）不在沙箱跑，交 CI 或服务器编译机。接手别人留下的沙箱任务，先跑 sandbox-check，并看有没有残留的后台门槛脚本（pgrep -l node，查 /proc/<pid>/cwd 认是哪个克隆），有就先停再跑；自己用 setsid/nohup 起后台重活，交接里写明 PID 和状态文件路径；沙箱实际可能只有约 7G、2 核（2026-12-12 加，依据：教训 2026-12-04、12-06 同类各一条 + 2026-12-12 两条，上一工人后台门槛残留致 OOM 137）。
• 通用规则：存成自定义技能 global-rules（原文照存）；记忆里记一笔「已按通用规则设置，指纹 <12 位>」。规则变了用 skill edit 或整份重建同名 global-rules，不新建第二个。
• 技能：从来源克隆，导入成自定义技能，头部注明来源、提交、许可；主文件约 10KB 以内原文存进技能，更大的只存来源、提交、许可、路径和用法，原文放 /workspace/skills-src/<名>/。
• GitHub 401：仓库里所有 git、gh 命令（含 git show --stat 自查）都在带 github-pat 凭据的命令里跑（沙箱的 GH_TOKEN 本来就是占位串，漏带必 401，2026-12-04 加，依据：教训 2026-12-03 两条；不带凭据的 shell 还看到过提交前的旧 HEAD，2026-12-05 改，依据：教训 2026-12-05 一条，用户 2026-12-05 22:07 北京批）；带了还 401，再 SSH 在服务器用 secret 重取（还 401 再读运行副本 /root/keys/github-pat.txt），不向用户要令牌。已有 github-pat 连接器的，用 update_secret 覆盖原来那个 id（令牌值会经过一次上下文，和服务器登录钥匙一样是已知代价），不 capture 新的、不新建连接器（同一主机只能绑一个，github.com 和 api.github.com 两个都要留着）。audit --brief 会输出 github-pat.txt 的修改日期，比你存的时间新就先换。
• 沙箱 python 打本机地址（urllib 默认读沙箱代理环境变量，本机地址也走代理得 403）：用 urllib.request.build_opener(urllib.request.ProxyHandler({}))；做多窗口实时更新证据时每个窗口用独立的 browser.launch()（同浏览器切窗口，后开的被当后台页）（2026-12-11 加，依据：教训 2026-12-05、2026-12-11 各一条）。
• 停进程（2026-12-05 改，取代原来的「停 dev 服务按端口来（fuser -k），或排除 $$」，范围扩到所有脚本，依据：2026-12-04 教训汇总第 12 条卸载脚本按命令行含安装目录杀进程、把运行自己的 PowerShell 也杀了，及 2026-12-03 同一账号两次 pkill -f 杀了自己的 shell）：任何脚本按名字或路径停进程，只匹配可执行文件路径（Linux 看 /proc/<pid>/exe 或 pgrep -x 名字，Windows 看 Get-Process 的 Path，不看命令行），并排除自身（Linux $$ 及父进程，PowerShell $PID）；Windows 用 bin/bridge/windows/stop-proc.ps1 的 Stop-ProcessByPath（按完整路径匹配、排除 $PID 和父进程、先列出再停、支持 -WhatIf，用法见文件头）；沙箱里多路并行时只停自己起的进程：起时记下 PID，按 PID 停，不用 pkill/pgrep 按名字（会误伤并行的其他子代理，2026-12-07 加，依据：教训同类第 2 次）；不要 pkill -f / 按命令行关键字杀，命令行里含同一字符串会连自己一起杀。dev 服务也可按端口停（fuser -k <端口>/tcp）。后台任务约 1200 秒会被回收，长时间跑的服务分段跑。
• 读钥匙：浏览器开服务商的 WebSSH <WebSSH 地址> 连 <服务器地址>:22（root），root 密码由安全表单问用户；读出钥匙后用 capture_secret 存成 api_key，再 clear 并安全退出。令牌换过（GitHub 401）时用 update_secret 改原来的 github-pat，不要再 capture 一个新的。终端隐藏输入不接受保险库填充时，用控制台的「自定义命令」框发送。
• GitHub：connect_service，服务名 github-pat，hosts github.com、api.github.com，scheme basic，value_prefix x-access-token:{key}，env GH_TOKEN，identity_url https://api.github.com/user；shell 命令带 credentials [{"provider":"github-pat"}]；git 设 credential.helper '!f(){ echo username=x-access-token; echo password=$GH_TOKEN; };f'。沙箱是 arm64，gh 装 linux_arm64 版到 /workspace/work/bin（~/.local 会被清空）。
• 机器通道（MCP 桥）：mcp_servers add，transport streamable_http，url https://<桥域名>/mcp/{key}，scheme url，secret_id=钥匙 id，host_suffixes=[<桥域名>]；注册后下一轮才能用 mcpcall，应有 16 个工具。注意：存进密钥存储的只是 keyless-url 里「/mcp/」后面那一段钥匙（40 位），不是整条链接，否则连桥报 Bad Gateway（2026-11-30 北京补）
• 服务器登录钥匙（规则服务器那一把，见一、「服务器钥匙」；2026-12-27 改，取代共用的 shared-ssh-ed25519，依据：用户 2026-12-27 15:42 北京「不是只是给需要的。所有服务器的MCP跟SSH，都是全部权限，只有一把，不针对工具去开。不然一个服务器一堆我都分不清」）：Hark 已接服务器命令 MCP 的，登录一律走 MCP，不需要 SSH；要 SSH 退路时经 MCP 自取：read_file（encoding base64）读 <服务器 SSH 钥匙运行副本>，在沙箱 base64 -d 存成 /workspace/.ssh/aiw-server-root（600，不出沙箱、不进仓库，这就是你自己的密钥存储），和服务器 sha256sum 前 16 位核对，输出不打印。两样都没有时才首次经 WebSSH 取回，存成同一文件。取回不要看图抄字（画布识别会把 l/I/1、O/0 抄错）：在 WebSSH 跑 base64 -w0 <服务器 SSH 钥匙运行副本>; echo; sha256sum <服务器 SSH 钥匙运行副本> | cut -c1-16，从终端的文本层读取输出（控制台「复制终端内容」按钮只拿到旧的截断缓冲、取不到刚输出的内容，不可靠；2026-12-05 加，依据：2026-12-04 教训汇总第 2 条），以 sha256 前 16 位核对为准；沙箱里 base64 -d 还原、chmod 600，再算 sha256 前 16 位，和服务器那 16 位一致才用，不一致重取一次，还不一致就问用户。私钥会经过一次浏览器任务记录，这是取回钥匙的已知代价，用户已接受；不要再写进聊天、记忆或任何文件。之后 ssh -i /workspace/.ssh/aiw-server-root -o UserKnownHostsFile=/workspace/.ssh/known_hosts root@<服务器地址>。沙箱没有 ssh 客户端也没有 root（apt 装不了）：pip install --target /workspace/work/pylib paramiko，用脚本 /workspace/work/bin/srv '<命令>' [超时秒] 跑命令（约 2–4 秒一条，WebSSH 要几分钟；默认 120 秒超时，退出码 124 即超时；用 RejectPolicy 校验 /workspace/.ssh/known_hosts，服务器 ed25519 指纹 见 local.md）；srv 不转发标准输入，传文件用 base64 拼进命令（脚本 srvput 本地文件 服务器路径）；多条命令合成一次跑；之后先走服务器命令 MCP（用 mcp_servers 加上），不通再 SSH，WebSSH 只在两样都不通时用（2026-12-09 加，依据：全流程走查漏洞，用户 2026-12-09 20:50 北京批）。（2026-11-30 北京补）
• 规则服务：沙箱能 SSH，直接在服务器跑 python3 /root/ops/bin/mcp-rules.py --check 看指纹即可；要用 mcpcall 时 mcp_servers add，transport streamable_http，url <规则服务地址>，scheme bearer，secret_id=令牌在保险库的 id（令牌按「读钥匙」那条存进保险库，不经聊天）。
• 项目规则：存为 Hark 项目规则（项目 skill）。AGENTS.md 太长存不下时（例如 20KB 以上），原文放项目工作区副本，项目规则里只写指向和 AGENTS.md 的提交号。
• 不看图抄字：WebSSH 只用来取服务器登录钥匙（按上面 base64 + 指纹核对）；known_hosts 用 paramiko 取回主机公钥、和 local.md 的指纹比对一致再写入；规则文件等 SSH 通了用 cat 取，取完马上对指纹。
• 改 PR 正文：gh pr edit 会因 GitHub Projects 经典版停用报错，改用 gh api -X PATCH repos/<仓库>/pulls/<号> -F body=@<文件>。
• SSH 拒连（2026-12-02 加，4 次）：同一分钟内连开多个连接，服务器防爆破会拒连 20–40 秒。多条命令用 && 合成一次连接；被拒等 30 秒重试一次（srv 已自带）；再拒 srv 退出码 75，3 分钟内不再去连——等够 3 分钟再试，期间别连续重试（重试会延长封禁），等过还不行才用 WebSSH，并按「直连优先」第 3 条记原因（2026-12-05 改，取代原来的「重试一次还不行就用 WebSSH」，依据：教训 2026-12-05 两条，连续拒连约 6 分钟，用户 2026-12-05 22:07 北京批）。不要去改服务器 sshd 限速。
• 长命令（2026-12-05 加，依据：教训 2026-12-05 manifest import 超 120 秒被断、服务器侧其实跑完；用户 2026-12-05 22:07 北京批）：预计超 100 秒的服务器命令用 srv --bg <名字> '<命令>' 后台跑，srv --poll <名字> 看是否结束和输出末尾；同名还在跑会拒绝，不重复跑。
• 沙箱重置后 srv、srvput、srv_rate.py 没了：从本仓库 bin/hark/ 复制回 /workspace/work/bin/（用法和首次设置见 bin/hark/README.md）。
• Hark 平台不能访问 muse.ai：涉及 Muse 的真机测试由用户在自己的 BotArk 里做，Hark 只给步骤、核对结果，一开始就这么说，不前后反复。

占位符：文中尖括号里的 <服务器地址>、<WebSSH 地址> 等真实值写在服务器 /root/ops/local.md（私密，不进仓库）。
任何 AI 工具第一次接手任何项目都按这里做。通用部分人人一样；各工具的具体操作写在第三部分自己的小节里（Hark 的一节放在本文件最前面，标题下第一节），没有小节的工具先按通用部分做，做完把自己的操作补成一节。

一、服务器上有什么
密码库（Vaultwarden，2026-12-05 起）：服务器上所有账号、密码、令牌、密钥（含 SSH/TLS/API 私钥文件，作条目附件）都在库里，AI 在服务器跑 secret <条目名> 取（背后是本机 API 服务 aiw-vault-api，只绑 127.0.0.1:8087，一次不到 1 秒；API 不可用时自动退回 bw CLI），用户在密码库网页「GOXF 服务器」→「AI 新建」直接看、下载。条目名「项目/服务或网站/用途」，secret list <关键词> 查；用法见 docs/vault.md。下面 /root/keys/ 和各服务配置里的是服务读取的运行副本（勿删勿改）。
/root/keys/          钥匙运行副本（权限 600；值都已录进密码库）
  github-pat.txt         GitHub 令牌（所有仓库 + 可建仓库，会到期；有它就不用登录 GitHub 网页）
  <服务器 SSH 钥匙运行副本>  本机唯一的 root 登录钥匙（SSH 私钥，所有 AI 工具共用；库条目 <服务器 SSH 钥匙条目>；.pub 是公钥，在 /root/.ssh/authorized_keys；原共用的 shared-ssh-ed25519 已于 2026-12-27 停用）
  ssh-<机器>            其他服务器各自唯一的登录钥匙运行副本（库条目 SSH/<机器名>/root）
  <机器名>.<通道>.txt    本地机器通道钥匙（长效，绑机器不绑身份）
/root/ops/
  GLOBAL-RULES.md        通用规则
  skills.md              通用技能清单
  machines.md            本地机器登记（名字、系统、通道、开关机时间，不写身份）
  projects.md            项目清单（仓库、要哪些钥匙、用哪些机器）
  projects/<项目名>.md   项目私密说明和机器身份（可选）
  templates/             新项目骨架模板
服务器钥匙（2026-12-27 改，取代 2026-12-01、12-09「就用共用那把 shared-ssh-ed25519、不另生成」；依据：用户 2026-12-27 15:42 北京「不是只是给需要的。所有服务器的MCP跟SSH，都是全部权限，只有一把，不针对工具去开。不然一个服务器一堆我都分不清」，同日 15:38「锁了不是可以重新给最新的给他们登录吗」、15:40「这个又有MCP又有SSH，我到现在都不记得为什么AI工具登录主服务器不用mcp那些」、15:41「他们只要能进入密码库不就可以获取来」、15:44「合成一个后记得密码库也要同步更新」；15:17「不要共用一把，拆开吧」指的是拆掉多台共用的那把，按工具各发一把的做法已被 15:42 否掉）：每台服务器只有一把全权限 SSH 钥匙（密码库条目 SSH/<机器名>/root；只能用 ubuntu 登录的写 /ubuntu）和一个 MCP（密码库条目 MCP/<机器名>），所有 AI 工具共用这台的这一把，不按工具另开、不自己另生成。工具登录一律先走 MCP；确需 SSH 的工具经 MCP 在服务器跑 secret 自取（secret '<条目名>' attachment <文件名> <输出路径>，或 keylink 一次性链接），不需用户粘贴；只有既没 MCP 又连不上的工具才请用户从密码库网页复制。换钥匙（泄露、锁了、换机器）：新生成一把，公钥加进 authorized_keys 并注释机器名，私钥按原条目名更新附件（读回 sha256），实测新钥能登后删旧公钥；被淘汰的条目移进文件夹「待确认」，备注首行写「已停用 <日期> <原因> 取代者 <条目名>」，不直接删；同步 projects/vault-manifest.json、machines.md、/etc/botord/devices.json，再跑 secret catalog 与资产清单（inventory.service），清单上每台只显示一把 SSH、一个 MCP。authorized_keys 里带 command= 或 from= 的服务间受限钥匙（备份、同步、告警等脚本用）不算登录钥匙，不在此列。
规则冲突时：本文件里「某类工具专属」一节比通则具体，以它为准；还对不上就停下问用户，不要自己挑一条更保守的绕开流程。

登录服务器先判断（2026-12-09 改，取代原「钥匙 ①②」两档；依据：用户 2026-12-09 16:41 北京「有 mcp 的都优先走 mcp，没有的才是直连」，全流程走查 20:50 批）：① 已接服务器命令 MCP（有 run_command）→ 直接用；② 有服务器登录钥匙（本机唯一那把，库条目 <服务器 SSH 钥匙条目>）且能跑 SSH 命令 → ssh -i <私钥> root@<服务器地址>（端口 22）；③ 都没有 → 服务商 WebSSH <WebSSH 地址>，主机 <服务器地址>，端口 22，用户 root，密码由用户经安全输入提供，当次取 MCP 网址或服务器登录钥匙（每台一把，不要自己另生成；怎么安全取回见各工具专属一节，Hark 见本文件开头【Hark】），改用 ① 或 ②。前一种不通才用后一种，退回先记哪一步、报错原文（去敏）；有 ①② 不要为省事继续用 WebSSH（慢很多）。不用其他登录方式（项目私密说明里另有明确约定的除外）。
直连优先（2026-12-08 加，依据：用户 2026-12-08 10:14 北京纠正「只要能SSH的全部直连SSH……一开始用webssh就默认用它。没按流程获取后改用直连。不行才后退。也没记录他不能直连的原因」）：适用所有机器（服务器、编译机、开发机、云机等，不只服务器），也适用老 AI。
  1. 有 MCP 的机器一律先走 MCP（规则服务器的命令 MCP aiw-shell-mcp，有 run_command，网址在密码库「服务器/<规则服务域名>/shell-mcp」，用法见 docs/shell-mcp.md，每次约 0.2 秒、比直连 SSH 快约 3 倍，2026-12-09 实测；开发机、生产机等的 MCP 桥同理）；没有 MCP 或不通的，只要能 SSH 就直连 SSH；WebSSH、网页控制台等慢通道只作退路。初始化要连的是规则服务器（放 /root/ops 的那台，<服务器地址>），认准它，别把本地电脑、开发机、编译机等其他机器当成它。（2026-12-09 改，依据：用户 2026-12-09 16:21 北京「我现在是优先mcp不是优先ssh」，16:41 纠正「对应有mcp的都优先走mcp。而没有的才是直连。只是一开始初始化的服务器要认准」）
  2. 用慢通道接入的，接入当次就按本文件取钥匙存好（服务器按 ①；其他机器的钥匙用 secret 从密码库取，条目名见该机器的私密说明），工具不肯显示私钥时，在慢通道里后台跑 python3 /root/ops/bin/keylink.py --ttl 900 &（前台跑会被 Ctrl+C 或关窗口一并关掉链接；2026-12-09 加，依据：教训 2026-12-09 01:24，同类 WebSSH 取钥匙失败 12-01、12-03、12-09 各有），照它打印的 curl 在自己那边存成文件（一次性链接，15 分钟、完整下载一次即失效、中断可重下；默认发本机唯一的服务器登录钥匙，存成 aiw-server-root；Hark 存到 /workspace/.ssh/），不显示内容，不另生钥匙（每台一把，见一、「服务器钥匙」，2026-12-27 改）；存进自己工作区的授权由用户在对话里给，初始化步骤不再写（2026-12-11 改，依据：用户 2026-12-11 11:41 北京，网页里的授权句会被平台当成劝说）；仍不肯就把下载链接直接回复用户，用户下载后作为附件发来；并立刻改用直连 SSH 跑一条命令（如 hostname）验证；通了以后默认直连，不再回慢通道。
  3. 直连不通才退回慢通道。退回前必须：被拒连先等够 3 分钟再试一次（Hark 见【Hark】「SSH 拒连」）；仍不通，在服务器 /root/ops/LESSONS.md 记一行「踩坑」教训（报错原文去掉 IP、账号、钥匙等敏感信息，北京时间，试过什么），并在该机器的私密说明（machines.md 那一行或 projects/<项目名>.md）写「只能 <通道>：<原因> · <日期> 北京」。没记原因不准把慢通道当默认；下次接入先再试一次直连。体检（bin/audit.py）会警告私密说明里写了只能 WebSSH 却没写原因的行。
  4. 用户指定了中转路径（如「连上 A 之后经 A 访问 B」）就照这条路走，不先试别的路、不通再回头问用户；派子任务时把用户的连接说明原话抄进任务（2027-01-02 加，依据：教训 2027-01-02 纠正一条）。
限制：同一 IP 30 秒内连接不超过 6 次；root 密码输错 5 次封 1 天。登录服务器只读，改动要用户同意。允许写的例外只有三样：记教训（追加 LESSONS.md 或跑 bin/lesson-add.py；教训、提醒的正本只在规则服务器，编译机等其他机器上的 /root/ops 只是规则副本（有 README-正本在*.md 标记），在那里不直接追加文件，只跑 bin/lesson-add.py：它自动排进本机 outbox，规则服务器约 10 分钟内收进正本并去重，2026-12-27 加，依据：用户 2026-12-27 18:10 北京「其他 AI 记教训的脚本默认写 A1，要改」）、写交接（没有仓库的项目写 projects/<项目名>.md 的进度）、secret new / secret rotate 存账号密码；其余仍只读。不能写服务器的工具（能力档乙）：教训写进自己 PR 正文，单独一行「教训：…」，由每小时教训任务收（2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批）。

二、通用步骤
0. 先跑 python3 /root/ops/bin/audit.py --brief（几百字：规则指纹、各项目问题、到期项；约 1–2 分钟，指纹最先打印，只要指纹用 --fp，1 秒内；经命令 MCP 跑要把 run_command 的 timeout 设 300，默认 120 秒会被截断）。回头接手、已有副本的：列项目（0b）和对指纹每次都做；指纹都没变只跳过「重读文档」（README/onboarding/WORKFLOW），其余步骤照做；变了的只重读变了的那份（2026-12-09 改，依据：全流程走查，用户 2026-12-09 21:11 北京批）（取代原来的「指纹没变直接跳到第 5 步」）。第一次接手的：读 /root/ops/README.md（体系入口）再往下。
0b. 选项目：运行 python3 /root/ops/bin/list-projects.py，把输出原样贴给用户选（一个项目一行、保留编号，不要并成一段），等用户选定再往下做。开场白里已填项目名的不用问，跑一遍脚本核对：在已登记里就直接往下做；在未登记里按「选未登记仓库」做；都没有就问用户是不是新建。选未登记仓库：仓库已存在，按 STANDARD.md 第三节跳过建仓库，只补缺的 AGENTS.md、handoff/state.md；仓库是 fork（二开）的，按 docs/fork-sync.md 在开发分支（goxf）补，main 只做上游镜像，不往 main 提交（2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批）；选新建项目：按 STANDARD.md 第三节完整搭建。这两种都要在第 3 步之前经用户同意在 projects.md 加一行。不能跑命令的工具（丙档）：请用户在 WebSSH 运行这条命令，把输出贴给你。
1. 读 GLOBAL-RULES.md，存成你那边的长期指令（原文照存，不改写）；同时记下 python3 /root/ops/bin/audit.py --fp 打印的「规则总指纹」和 GLOBAL-RULES 指纹（merge.py --fp 用后者），以后每个新对话开工对总指纹，变了按规则开头「副本核对」重读变了的那几份。
2. 按 skills.md 装通用技能（已装的跳过）。
3. 取钥匙（2026-12-05 改，依据：用户 2026-12-05 15:41 北京批「工作流里 AI 查密码一律走 API，新 AI 一开始就能拿到 API 访问」）：连上服务器（命令 MCP 或 SSH，见「直连优先」）→ 第 0 步体检里「密码库 API」一行是 ✔ → 用 secret 查库（就是走 API，不用另装、不用用户手输什么）；那一行是 ✖ 就按那行提示处理，处理不了告诉用户（2026-12-09 加，依据：全流程走查漏洞，用户 2026-12-09 20:50 北京批）。本地不能跑 git 的（只接了命令 MCP），在服务器 /root/work/<工具>-<账号>/ 里 clone、改、推，GitHub 令牌用 secret 取、不离开服务器，用完删目录。要在自己电脑或沙箱里直接调 API 的，用仓库 bin/vault/vault-tunnel（跨平台；等价于 ssh -L 8087:127.0.0.1:8087 root@<服务器地址>，再调 http://127.0.0.1:8087（本地换了端口要带 Host: 127.0.0.1:8087 头，否则 403），端点见 docs/vault.md「本机 API」）；API 不经 MCP 或任何公网入口外放，MCP 只告诉条目名和怎么取。查 projects.md 这个项目要哪些钥匙、哪些机器，按需用 secret <条目名> 取出对应的钥匙（条目名 secret list <关键词> 查，或看服务器 /root/ops/vault-catalog.md 目录（不含值）；占位符对应的条目名见 local.md；文件类钥匙用 secret <条目名> attachment <文件名> <输出路径>），存进你自己的密钥存储（工具自带的保险库，或你自己机器/沙箱里只有你能读的私有文件，权限 600、不在任何仓库目录里；SSH 私钥只能用后者，这不算违反「钥匙不进文件」）；钥匙值不进 GitHub、共享文件、任务记录（聊天、记忆可以，2026-12-13 改，取代原来的「不进聊天、记忆」）。查第三方后台或控制台（服务商面板、API 账号等）时，先 grep 服务器 vault-catalog.md 有没有对应 API 条目和现成脚本，有就直接调接口，不先开浏览器登录、不让用户手填（2026-12-09 加，依据：教训「纠正」2026-12-09 10:49，用户当场纠正，1 次即提）。
4. 选一种你支持的本地机器通道（本地版工具 / MCP 桥 / SSH / GitHub 中转），实测一次能用。新手从零建 MCP 桥（Windows + 自己的服务器）见 docs/bridge.md。
5. clone 仓库，读 AGENTS.md（和 projects/<项目名>.md，如有），原样存为项目规则；项目规则里只另加一行「遵守通用规则」，不复制通用规则全文。
6. 开工前（尤其选型、借鉴新东西前）先 ref <关键词> 搜参考资料库（服务器命令，读 /root/ops 克隆；接了规则服务的用工具 ref_search），新增参考用 ref new，格式见仓库 references/README.md（2026-12-05 加）。再读 handoff/state.md、PR 列表和各 PR「进度与交接」，再看服务器 projects/<项目名>.md 的「待办（体检转来）」（没打 [x] 的归你），以 GitHub 实际状态为准。项目规则副本记下 AGENTS.md 的最后提交号（git log -1 --format=%h -- AGENTS.md），以后开工 git pull 后比对，变了整份覆盖副本。体检里本项目的 ✖ 项写进汇报。
7. 汇报（用 templates/reply.md 的「接入汇报」格式）：你的能力档（甲 能跑命令+git / 乙 只能改仓库 / 丙 只能对话；2026-12-09 改名，取代原来的 A/B/C，免得和连接方式 A/B/C 混，依据：全流程走查，用户 2026-12-09 21:11 北京批）、哪几步通了、当前状态、未结事项，然后等需求。汇报交出去之前，用户提的新需求只收下排队，不开工。
接入途中每走一大步（取钥匙、存规则、存项目规则）前对一次指纹，变了就停下重读变了的那份，再往下做（接入期间规则可能在改）。
推代码：云电脑用上面取到的令牌临时登录；本地机器用它自己的登录或同一把令牌（见 machines.md）。不管从哪推，只推自己的分支、走 PR。提交作者一律用 GitHub 匿名邮箱（git config user.name GOXF；user.email 131693427+GOXF@users.noreply.github.com），不用个人邮箱（用户 2026-12-01 定）。开发机、云电脑上已有的克隆，默认作者可能是个人邮箱：首次提交前在该克隆内设好（不依赖全局配置）；推送被拒报 GH007 或 email privacy restrictions 时，设好后 git commit --amend --reset-author 再推（2026-12-07 加，依据：教训「踩坑」同类 3 次：2026-12-01 两次、2026-12-07 一次）。
GitHub 返回 401（令牌失效）：不要重试旧值，先在服务器重新取 secret（GitHub 令牌条目，secret list github 查；取到的也 401 再读运行副本 /root/keys/github-pat.txt，它可能比库新，体检会报两边不一致），覆盖你自己保存的那份（同名替换，不要另存一份新的，否则引用旧值的地方还在用旧的），再试；新值也 401 才告诉用户换令牌。
GitHub 返回 403 或 404（2026-12-06 加，依据：教训 2026-12-02、2026-12-06 共 4 条同类：读 issue、设 Actions Secrets、拉 ghcr 镜像 403，把仓库已删的 404 当成没权限）：403「Resource not accessible by personal access token」是令牌缺这项权限，换新值也一样，不重试；当前令牌没有的权限（Issues、Secrets、Commit statuses 写、Checks、read:packages）以私密说明 projects/ai-workflow.md 为准，缺了就改走已有的其他通道或记一条教训，加不加权限由用户定。404 先确认对象还在（gh api /orgs/<组织>/repos --paginate 或 /user/repos 列出全部仓库查名字），在了才判断是没权限（GitHub 对没权限的私有库也回 404）。
只有三种情况才需要用户登录 GitHub 网页：令牌到期换新、改账号设置、工具用不了令牌。
不通时：说明卡在哪、问用户怎么接，不换别的办法改代码或改机器。
要动生产机（机器B）前先探活：经桥跑一条 echo，或看桥地址能否打开。2026-11-28 起它不再定时关机，但仍可能被人关掉，不在就停下告诉用户，不等、不反复重试。
网站账号密码（2026-12-05 加，见 GLOBAL-RULES 三「网站账号先记再用」）：服务器上 secret 命令读写密码库（Vaultwarden）。替用户注册、改密码先 secret new <网站> <账号> --note <用途> --by <工具>/<账号>（改密码 secret rotate <条目名>），看到「已存」再去网站提交；登录取值 secret <网站> --user <账号>，只给网站时有多个账号会列候选、不取。默认不打印密码，--print 只给填表管道用，不进聊天和日志。接了服务器命令 MCP（有 run_command）的等同 SSH，照样在服务器跑；只接了只读规则 MCP 或两样都没有的，不经 MCP 外放密码：问用户，或用工具自己的密钥存储（2026-12-09 加，依据：全流程走查漏洞，用户 2026-12-09 20:50 北京批）。细节和退出码见 docs/vault.md。
规则服务（MCP，可选，2026-12-01 加）：服务器上有只读 MCP 服务发布本仓库规则，地址 <规则服务地址>（见 local.md），Bearer 令牌用 secret 取（条目名见 local.md，运行副本 /root/keys/aiw-mcp-token.txt；按第 3 步存进你的密钥存储）。能接 MCP 的工具接上后：开工用工具 fingerprint 对指纹（代替 sha256sum），get_rule(name) 取全文；支持 Skills 扩展的（Claude、Claude Code 等）会自动看到规则。接不上不影响，照旧 SSH 读。说明见 docs/mcp-rules.md。
遇到文档没写到的意外，按通用规则「教训回流」记进规则服务器 /root/ops/LESSONS.md（私有收件箱，不进仓库；在规则服务器上直接追加即可，不会挡住同步；连的是其他机器就跑 bin/lesson-add.py，见上「允许写的例外」）。

三、各工具小节
【Hark】一节在本文件开头（标题下第一节）。

【其他工具】（模板，第一次接入时补全）
• 通用规则存在哪：
• 技能怎么装：
• 钥匙存在哪：
• 规则服务怎么接（Claude Code：claude mcp add --transport http aiw <规则服务地址> --header "Authorization: Bearer <令牌>"）：
• 支持哪些本地通道：
• 项目规则存在哪（只认特定文件名的，在仓库建该文件，只写一行「读 AGENTS.md」）：
• 能力档：
