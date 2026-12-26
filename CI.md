服务器编译机（2026-11-30 北京建立）

先看这条（2026-12-01 用户定）
• 派哪台机器：谁空谁跑，见 docs/machine-pick.md（2026-12-10 用户定，取代下文「私有仓库多机分工」「优先用 A1」里的派活顺序；资源上限照旧）。调度按「谁空谁接」：任务只写需求，每台编译机按自己的能力接，有空位就接，不等原定机器、不等离线超时（2026-12-13 改，计划 docs/plans/any-free-machine.md，依据：用户 2026-12-13 14:29 北京「我要求的是所有任务都只有（谁空谁接），不止 linux 或者 windows。其他的也是这个规则。他们的区分无非就是什么机器能跑他们」、14:32「按推荐，批了」；取代原来的「原定机器忙或连不上、排队超 2 分钟才由服务器接走，否则按离线判断」）。
• 公共池、谁空谁先接（2026-12-13 加，依据：用户 2026-12-13 12:19 北京「不要存在什么项目只用什么编译…能不排队，能有空闲，能并发，一切以快速完成为基础」）：私有库的自托管任务不分项目、不点名某台机器。runs-on 只写需求（2026-12-13 改，依据同上一条，取代原来的「统一写 [self-hosted, goxf-a1]，必须 x86 的才写 goxf-server」）：Linux 任务 runs-on: [self-hosted, goxf-any, linux]，Windows 任务 runs-on: [self-hosted, goxf-any, windows]；需要特定架构或工具再加 x64 / arm64 / docker / rust-xwin 等（原来写 goxf-server 表示「必须 x86」的，改写 [self-hosted, goxf-any, linux, x64]）；不写 goxf-server、goxf-a1、开发机标签这类具体机器标签。老写法不用急着改：机器标签按映射当需求（goxf-server→linux、x64，goxf-a1→linux，goxf-win、项目登记的开发机标签→windows，私密配置 label_needs 可改），照样进公共池。机器能跑什么不另登记（2026-12-13 15:17 北京用户：「机器为什么要登记能力？……实际哪些能跑AI不都能判断出来？」）：从机器清单 machines.json 的 os、arch、labels、可选 tools 推出（主服务器 linux、x64；A1 linux、arm64；生产机等桥机器 windows、x64），清单读不到按本机实测；任务要的工具清单里没列就不接，谁都没有则提醒（实现 bin/ci/caps.py）。谁先出手按 docs/machine-pick.md 第 4 条的风险：A1 排队即接，主服务器排队超 1 分钟接，生产机超 2 分钟接（设定 claim_delay）；带某台机器自己标签的任务那台马上接。两台同时为一个任务起了编译机，GitHub 只派给一个，没接到活的那台 3 分钟内注销（bin/ci/reap.py）。慈云调度按此刻可用内存和负载决定再开几个重任务（settings.py mem_per_heavy_gb），不再固定 1 个。机器清单 machines.json 可写 "max_heavy": "auto"、"mem_per_heavy"；只有 MCP 桥的 Windows 机器写 "connect": "mcp-bridge"、"bridge_url"、"key_file"，machines-idle 经桥探测。
• 生产机当编译机（2026-12-13 加，依据：用户 2026-12-13 12:30 北京「要…只需要保证他在80%的时候不进行这些就行」、12:31「生产机能接什么就接什么。门槛设置好就行」）：慈云调度经 MCP 桥派活（bin/ci/bridgerun.py，私密配置 bridge_runners），GitHub 令牌不放生产机，每个任务现发一次性注册串。CPU 或内存使用率任一 ≥ 80% 不接新任务，编译机低优先级运行，跑完自动注销。接（2026-12-13 改，和上一条同一套匹配）：需求里有 windows、且都在它能力内（机器清单同名条目的 os、arch、labels、tools，没有条目按 windows、x64）的任务；写了 goxf-win 的马上接，其余（goxf-any 的 Windows 任务、开发机的任务）排队超 2 分钟接（claim_delay 120 秒，生产机风险最高、最后出手），不再等开发机离线。Linux 专属任务不接（生产机没 WSL、Docker，装 WSL 要重启，不装）。
• 草稿不跑、纯文档不跑、推送攒批（2026-12-13 加，依据同上；当天 GoPlus 最近 15 次运行 10 次被同分支新推送取消）：项目 CI 的 pull_request 写 types: [opened, synchronize, reopened, ready_for_review]，门槛任务加 if: github.event_name != 'pull_request' || !github.event.pull_request.draft；加 paths-ignore: ['docs/**', '**/*.md']（main 推送同样）。AI 在自己沙箱或空闲机器先跑门槛，绿了再 gh pr ready；同一个 PR 在排队或在跑时不追加推送，改完一批一次推。
• 公开仓库：默认用 GitHub 自带机器（ubuntu-latest、ubuntu-24.04-arm、windows-latest、macos-latest），公开库这些都免费、不计分钟。
  GitHub 自带机器做不了或很吃力的情况：单个任务超过 6 小时；磁盘不够（Linux 机器空余约 14GB）；需要 GPU 或更大内存；依赖缓存超过 10GB 反复下载很慢；需要连服务器内网或读服务器上的东西。
  磁盘不够不用问，先自己腾：在流程开头加一步删掉机器上预装但用不到的东西（Linux 上如 /usr/share/dotnet、/usr/local/lib/android、/opt/ghc、/opt/hostedtoolcache/CodeQL，以及 docker image prune -af），一般能多出 20GB 以上。每个任务都是一台全新的临时机器，删的只是这台，任务结束整台作废，不影响别的任务和仓库，下次任务又是完整的。删前确认本流程确实用不到（例如要 .NET 就别删 dotnet）。Windows、Mac 机器空间本来较大，一般不用删。腾了还不够，再按下面问用户。
  遇到这些先问用户再定（可选：拆小任务、清磁盘、开发机、服务器；付费大机器不选，见下面「要花钱的一律不走 GitHub」）。公开库确要用服务器时，只允许自己分支 push 或手动触发，不允许外人 PR 触发（外人代码会在服务器上跑）。
• 私有仓库：Linux 能做的默认走服务器编译机；必须 Windows 的才用 windows-latest（私有库 Windows 按 2 倍扣额度，能用 cargo-xwin 交叉编译就别用）；必须 macOS 的同理（按 10 倍扣）。
• 「编译优先服务器」只指私有仓库。
• 要花钱的一律不走 GitHub（2026-12-02 用户定）：付费大机器、私有库超出免费额度都算，改用服务器或开发机。

是什么
• 服务器自己当 GitHub Actions 的编译机，跑在它上面的任务不占 GitHub 额度。
• 默认只服务 GOXF 的私有仓库；公开仓库默认不接（别人的 PR 会在服务器上跑代码，且公开仓库在 GitHub 上本来免费），例外见上面「先看这条」。
• 一个调度服务 goxf-ci（systemd）每分钟查一次所有私有仓库，有本机能跑的排队任务（见上「公共池」），就用 GitHub 令牌临时注册一个一次性编译机（带上任务的全部标签）去跑，跑完自动注销、删工作目录。新仓库不用做任何注册。

怎么用（仓库的流程文件里）
• runs-on 只写需求，不写具体机器（2026-12-13 改，取代原来的「Linux 写 [self-hosted, goxf-server]、必须 Windows 写 windows-latest」，依据见「先看这条」公共池一条）：
  - Linux 能做的（脚本检查、类型检查、lint、测试、前端构建、用 cargo-xwin 交叉编译 Windows exe）：runs-on: [self-hosted, goxf-any, linux]
  - 必须 Windows 的（WinUI、要在 Windows 上跑的测试、exe 编译）：runs-on: [self-hosted, goxf-any, windows]（生产机、开发机按能力接，不占 GitHub 额度）
  - 要特定架构或工具再加：x64（x86 Docker、只有 x64 预编译包的步骤）、arm64、docker 等；机器清单里该机器 "tools" 列了才接，没人有就一直排队并提醒。
  - 老写法 [self-hosted, goxf-server]、[self-hosted, goxf-a1]、[self-hosted, goxf-win]、开发机标签照样进公共池（按映射当需求），改到时顺手换成新写法。
• 很轻的任务（脚本语法检查这类几秒钟、几乎不占内存的）再加 light：runs-on: [self-hosted, goxf-any, linux, light]，可以和别的任务并行。
• 没代码的仓库（纯文档、只同步上游的 fork、刚建的新仓库）不用写完整 CI，复制 templates/ci-min/min-check.yml 即可，见 docs/ci-min.md（2026-12-11 加，依据：用户 2026-12-11 11:28 北京「要」）。有代码的项目仍要完整 CI。
• 并行规则：同时最多 3 个任务；没标 light 的算吃内存的任务，一次只跑 1 个。
• windows-latest 等 GitHub 自带机器：私有库只在自建机器都跑不了时用（占 GitHub 额度，Windows 按 2 倍扣，先问用户）。
• 本地电脑默认不编译（用户 2026-11-30 定：本地空间不够；只有很耗资源或要加速时才在本地编译）。

放在哪、占多少
• 全部在数据盘：/data/ci.img（固定上限 15GB 的独立空间，稀疏文件，实际只占用掉的部分），挂在 /data/ci。系统盘只装了编译机程序需要的几十 MB 系统依赖。
  /data/ci/bin/dispatch.py   调度程序（root 才能读）
  /data/ci/runner-dist/     编译机程序（每天自动看一次新版本）
  /data/ci/jobs/            每个任务的临时目录，跑完即删
  /data/ci/cache/           依赖缓存（npm、pnpm、node 等），保留以加速；空间用到 80% 自动清空
• 资源上限：内存超过 3GB 先挤到虚拟内存（变慢不杀），硬上限 4.5GB（另有 4GB 虚拟内存）；最多 4 个核；低优先级；单任务最长 3 小时。设置在 /etc/systemd/system/goxf-ci.service.d/memory.conf。
• 交叉编译工具：系统装了 clang、lld、llvm；Rust 工具链、cargo-xwin、Windows SDK 都在 /data/ci/cache。
• 产物：GitHub 的 Actions 存储额度很小，编译出的 exe 不传 artifact，存为该仓库的草稿发布 ci-<提交前 7 位>（只留最近 3 个）。
• 任务以 ci 用户运行，读不到 /root（钥匙和本目录都读不到）。

流量（服务器每月 3TB）
• 编译机流量主要是：拉代码、下载依赖（有缓存，第一次之后多数不再下载）、上传草稿发布的 exe。按 2026-11-30 起的记录，整台服务器每天约 4GB，一个月约 150GB 以内，约占 3TB 的 5%。
• 查看：vnstat -m（按月）、vnstat -d（按天）。
• 提醒线：本月超过 1TB 就停下来问用户（先看是哪天、哪个任务涨的）；超过 2TB 停用编译机 systemctl disable --now goxf-ci，私有库临时改回 GitHub 或开发机。
• 省流量：保留 /data/ci/cache 别随手清；草稿发布只留最近 3 个；不在编译机里下载大模型、镜像这类大文件。

开编即报时（2026-12-03 北京 用户要）
• 服务器常驻服务 goxf-eta（代码 bin/ci/eta.py，和调度 goxf-ci 分开，出错不影响派任务）每分钟看最近 6 小时推送过的 GOXF 仓库（公开、私有都看），PR 触发的运行一开始，就在该 PR 下写一条评论「预计 xx:xx（北京）编完」，编完改成结果（通过/失败、几点编完、用时、原预计）。
• 每个 PR 只留一条（带标记 goxf-eta），每个流程一行，只写 PR 最新提交的运行；push 触发、没有 PR 的运行不写。
• 预计 = 这次开始排队的时间 + 同一流程最近 5 次成功运行用时的中位数（含排队）；没有历史就写「算不出预计」；超时写「已超出 N 分钟」。
• 状态：systemctl status goxf-eta；日志 journalctl -u goxf-eta -n 50；状态文件 /data/ci/eta-state.json。停用 systemctl disable --now goxf-eta（不影响编译）。
• 改它后的实测：服务器跑 ETA_ONLY=ai-workflow ETA_STATE=/tmp/eta-test.json python3 eta.py --once，只碰本仓库自己的 PR，不往项目 PR 写测试评论。

负责行与超时无进度（2026-12-06 北京 加，依据：用户 2026-12-06 12:23 北京）
• 格式：PR 正文一行「负责：<工具>/<登录账号> · 预计 <YYYY-MM-DD HH:MM> 北京」；没人做写「负责：待认领」或「负责：待项目接手」（不需预计）。只写工具名、账号写组织名 GOXF、写会话名/任务名（含中文或空格）、缺这一行、预计没有绝对日期或没写北京，都不合格。机器人（dependabot 等）的 PR 豁免。检查代码 bin/ci/owner.py，三处共用：
  1. 本仓库：GitHub 工作流 owner（改 PR 正文自动重跑），不合格变红。
  2. GOXF 所有仓库合并前：merge-check 拦（merge.py 自动跑）。
  3. GOXF 所有仓库进行中：goxf-eta 每 10 分钟用一次 GraphQL 列全部打开的 PR（bin/ci/prwatch.py），6 小时内有动静的不合格 PR 下写一条「负责行不合格」。项目仓库不用加任何文件。
• 超时无进度：草稿 PR 负责人合格（不含待认领），过了预计时间，或 45 分钟没更新（开 PR、改正文、最新提交三者取最晚；评论不算），goxf-eta 在 PR 下写一条「超时无进度」，同时追加到 /root/ops/ALERTS.md（Hark 教训检查发现非空即转告用户）。同一 PR 同一状态只写一次：预计改了、或超时原因从「没更新」变成「过了预计」才再写。
• 选这个方案的原因：令牌对提交状态（Commit statuses）只读，goxf-eta 设不了红叉；每个项目仓库加可复用工作流要逐个改项目仓库、私有库还占编译机。要在项目 PR 上也看到红叉，二选一：令牌加 Commit statuses 读写（goxf-eta 改设提交状态），或项目自己加一个调用本仓库 owner 检查的工作流。
• 只看判定不写东西：服务器 python3 /root/ops/bin/ci/eta.py --report。实测：ETA_ONLY=ai-workflow ETA_STATE=/tmp/eta-test.json ETA_ALERTS=/tmp/alerts-test.md python3 eta.py --once。
• 提醒推手机（2026-12-14 加，用户 16:09 北京定先东京 AMD 再 ntfy）：ALERTS.md 新增的行由定时器 aiw-alertpush.timer 每分钟跑 bin/ci/alertpush.py 推出去——先走东京 AMD 统一推送（微信 → ntfy → Server酱 → outbox），AMD 连不上再直推慈云 ntfy，都失败下一分钟重推；同一条 6 小时内只推一次，上次推后 10 分钟内的新提醒攒成一条。私密值在服务器 /root/keys/alertpush.env（AMD、AMD_KEY、NTFY_ENV）。ALERTS.md 不动，Hark 教训检查照常转告。安装：复制 bin/ci/aiw-alertpush.{service,timer} 到 /etc/systemd/system，systemctl enable --now aiw-alertpush.timer；只看不推：alertpush.py --dry；停用：systemctl disable --now aiw-alertpush.timer。

运维
• 状态：systemctl status goxf-ci；日志：journalctl -u goxf-ci -n 50
• 查编译机进程别用完整 ps aux（会带出 Runner 的一次性注册凭据）：用 pgrep -l Runner（只出 PID 和进程名，不带 -a，也不带 -f：老版本 -lf 会带出完整命令行；2026-12-11 改，取代 pgrep -a ... | cut，截断不保险）（GLOBAL-RULES「安全」同此；各项目讲「CI 排队怎么查」的地方直接指向这里）
• 停用：systemctl disable --now goxf-ci（不影响其他服务）
• 彻底删除：停用后 umount /data/ci，删 /etc/fstab 里 /data/ci.img 那行（安装前的备份 /etc/fstab.bak-20261130），删 /data/ci.img 和 /etc/systemd/system/goxf-ci.service，userdel ci
• 令牌：读 /root/keys/github-pat.txt（需要 Administration、Actions 权限）；令牌换新后无需改这里。

## 东京 A1 编译机（ARM）（2026-12-08 北京 加，计划 docs/plans/a1-runner.md）
• 是什么：东京 Oracle A1（aarch64），和主服务器同一份调度程序 bin/ci/dispatch.py，按能力接（linux、arm64）：带 goxf-a1 的任务马上接，其余需求 ⊆ 能力的任务排队即接（claim_delay 0，风险最低先出手）；两台可能同时为一个任务注册，GitHub 只派一个，多余的 3 分钟内注销（2026-12-13 改，取代「只认标签 goxf-a1，两台标签分开」）。地址、登录见服务器私密说明 machines.md。
• 机器设定（bin/ci/settings.py）：标签、并发、重任务数、私密配置路径、角色、架构可由环境变量 GOXF_CI_<键大写> 或设定文件（GOXF_CI_SETTINGS 指的 JSON）设；什么都不设 = 主服务器原值（goxf-server、共 3、重任务 1、primary），所以主服务器行为不变。东京用 bin/ci/a1/settings.json：role secondary（只接活，按能力接；不做溢出、卡住重跑、取消重跑、转公开，2026-12-13 改，取代「只接自己标签」），重任务 = 核数-1、共 = 重任务+2（auto，升配后重启服务即重算），编译机程序按架构下 linux-arm64，编译机带 ARM64 标签。
• A1 先接（2026-12-08 加；2026-12-13 改为由 claim_delay 实现，runs-on 不再写 goxf-a1，见「先看这条」公共池）：A1 4 核 24G、编译可用约 17G，排队即接；下面「不能接」的任务写 runs-on 时加 x64，A1 就不会接。拿不准先不加 x64 跑一次，失败再写明原因加 x64。项目改 runs-on 由项目自己做。
• 能接：Rust 用 cargo-xwin 出 Windows exe（--target x86_64-pc-windows-msvc）；Go 设 GOOS=windows GOARCH=amd64；前端 TS/Vue（pnpm build）；.NET dotnet publish -r win-x64（不含 AOT）；Python 脚本检查。工具链路径与主服务器相同（/data/ci/cache/rustup、cargo、xwin），项目流程不用为 A1 改任何东西。
• 不能接：C# WinUI、要在 Windows 上跑的测试、x86 Docker 镜像（ARM 机器构建出来不对架构）、用了只有 x64 预编译包的步骤（实测为准）。
• 资源上限（bin/ci/a1/limits.sh，每次服务启动按当前硬件算）：内存留 6G 给系统和 keepalive，MemoryMax = 总内存-6G、MemoryHigh 再少 1G、不用虚拟内存；CPU = 核数×100%-50%；低优先级、IO idle；单任务最长 3 小时。/data/ci 是 25GB 稀疏镜像（/data/ci.img），用到 80% 清缓存。
• 放在哪：调度程序是本仓库的只读克隆 /opt/goxf-ci（公开仓库，不用令牌），更新 goxf-ci-update（git pull，有任务在跑就不重启）；设定 /etc/goxf-ci/settings.json；令牌运行副本 /root/keys/github-pat.txt（600 root，库里条目 GitHub/github.com/GitHub-2026-11-29）；提醒只写 /data/ci/alerts.md 和 journalctl -u goxf-ci（东京没有 /root/ops）。
• 安装 / 卸载：root 跑 bin/ci/a1/install.sh [分支]（装前状态存 /root/ci-preinstall/）；卸载 bin/ci/a1/uninstall.sh（停服务、删 /data/ci、ci 用户、软链；系统包加 --purge-packages 才删）。不碰实例规格、不停 keepalive.service（用户 2026-12-08 10:08 北京：升级配置不用 AI 做、别碰）。
• 新增或变更共享基础设施（编译机、调度、通用脚本）的 PR，完成条件加一条：列出受影响项目，各开切换 PR 或在服务器 projects.md 记待切；项目开工时核对自己 ci.yml 的 runs-on 和本文件现有编译机（2026-12-08 加，依据：教训「纠正」12-08，A1 合并后 feige-qwen-bot 仍排队 22 分钟）。
• A1 离线：不用单独改派，goxf-a1 和公共池的 Linux 任务排队超 1 分钟主服务器就按能力接；只有 A1 能跑的（arm64）任务谁都接不了时，主服务器在 ALERTS.md 写一条（2026-12-13 改，取代「排队超 3 分钟、离线 10 分钟才改派服务器」）。
• 回滚：东京 systemctl disable --now goxf-ci；主服务器照常按能力接 Linux 任务。
• 注意：项目改用 goxf-any 写法前，主服务器和 A1 都要先跑上「谁空谁接」版调度（合并后空闲时重启，见 PR #165 部署步骤）：老版本不认 goxf-any，任务会一直排队，主服务器老版本还会 15 分钟后 cancel+rerun。


## LLY 编译机（x86_64）（2026-12-26 北京 加，依据：用户 2026-12-26 18:20 北京「按这个装」）
• 是什么：规则服务器 LLY（新加坡，2 核、1.9G 内存）自己也当编译机，补上慈云停机后没人接的 x64 Linux 任务（如 douyin-console 门槛 [self-hosted, goxf-any, linux, x64]）。和只派单的 goxf-ci（primary，max 0）分开，单独一个调度实例 goxf-ci-build：同一份调度代码（/opt/goxf-sched 的副本 /opt/goxf-build，只把 BASE 改成读环境变量 GOXF_CI_BASE），role secondary，按「谁空谁接」接活：需求 ⊆ 能力（机器清单条目 lly-build：linux、x64，标签 goxf-lly-build），排队超 claim_delay 60 秒才接（风险高于 A1：它是规则服务器）。编译机带任务的全部标签（self-hosted、linux、x64、goxf-any 等），GitHub 才派得过去；两台同时注册时多余的 3 分钟内注销（reap.py）。
• 限制：一次只跑 1 个任务（max_heavy 1、max_total 1）；systemd 单元 Nice=19、CPUWeight=20、IO idle、MemoryHigh=1300M、MemoryMax=1.5G、swap 不设上限（MemorySwapMax=infinity）、OOMScoreAdjust=500（内存打满时先杀它，不杀调度和规则 MCP）；单任务最长 3 小时。为门槛的 NODE_OPTIONS=--max-old-space-size=4096 另加 4G swap 文件 /swapfile-ci（共 6G）。整机内存 ≥ 85% 不接新任务（调度程序自带）。
• 不接：老写法 [self-hosted, goxf-a1] 的任务（要 A1 的 Rust/cargo-xwin 工具链，LLY 没装；本实例私密配置 /etc/goxf-ci/build-config.json 把 goxf-a1 按 linux+arm64 算）；Windows、arm64、docker 等清单没列的需求。
• 放在哪：单元 /etc/systemd/system/goxf-ci-build.service；设定 /etc/goxf-ci/build.json（label_needs 读 /etc/goxf-ci/build-config.json，不读 /data/ci/config.json）；目录 /data/ci-build（runner-dist、jobs、cache、home，系统盘上，没有单独镜像）；任务以 ci 用户跑，读不到 /root。douyin-console 门槛要的 vean 私有包放 /opt/douyin-console/current/runtime/packages（只为编译用，LLY 没部署 douyin-console，见同目录上一级 README-LLY-CI.txt）。提醒只写 /data/ci-build/alerts.md 和 journalctl -u goxf-ci-build，不写 ALERTS.md（免得和 goxf-ci 重复推）。
• 安装 / 卸载：root 跑 bin/ci/lly/install.sh（装前状态 /root/ci-preinstall-lly/）；卸载 bin/ci/lly/uninstall.sh（停服务、删单元/设定/代码副本/目录/ci 用户、关并删 /swapfile-ci 和 vean 包；系统包加 --purge-packages 才删）。不碰 goxf-ci、规则 MCP、/data/ci、原来的 /swapfile。
• 状态：systemctl status goxf-ci-build；日志 journalctl -u goxf-ci-build -n 50；查编译机进程用 pgrep -l Runner（同「运维」）。停用：systemctl disable --now goxf-ci-build（只派单的 goxf-ci 照常）。
• 现状（2026-12-26 19:05 北京）：实测后停用（systemctl disable，文件都留着）。实测：门槛 pnpm build 6 分 16 秒（A1 1 分 16 秒）、typecheck 跑了 8 分 53 秒没完（A1 54 秒）时被 main 新推送取消；编译机 cgroup 内存峰值约 1.3G、swap 峰值约 3.4G（整机 swap 4.0G/6G）、负载最高 16.5、内存 PSI some avg10 最高约 98%，规则 MCP 响应最慢 21 秒；照此估算整个门槛超过 60 分钟时限。另：多一个调度实例，同一 GitHub 令牌每分钟多一轮查询，实测期间令牌 5000/小时额度用尽、goxf-ci 被 403 挡约 5 分钟。要再启用：systemctl enable --now goxf-ci-build（先看令牌余量，建议先加大内存上限或只接 light 任务）。
• 改调度代码后：/opt/goxf-build 是副本，/opt/goxf-sched 更新后重跑 install.sh（会重新复制并打 BASE 补丁），在没有任务跑时 systemctl restart goxf-ci-build。

## 合并前查绿的例外
修主线的 PR（目的就是让红的主线转绿）在标题写「修主线」（或正文单独一行以「修主线」开头；正文顺带提到不算），merge-check 在它自身全绿时放行（用户 2026-12-02 12:29 北京确认保留）。修主线的 PR 单独合，不进打包：主线红时打包永远绿不了。

## 私有仓库多机分工（2026-12-02 北京 用户定，待实施）
目的：让服务器和开发机同时干活，不是二选一；一次门槛从串行约 7.5 分钟降到约 4–5 分钟，一批 PR 一次出结果。

• 机器：服务器一次性编译机（标签 goxf-server，light 可并行）；项目登记的开发机（仓库级常驻编译机，项目自己的标签，例如 <项目>-dev）；GitHub 自带机器只作溢出。
• 门槛拆成并行任务，按重量分：
  - 开发机：最重的那步（通常是测试，含只能在 Windows 跑的测试）。
  - 服务器：其余步骤拆成两三个 light 任务（如 typecheck+lint、build+产物检查），不占「重任务一次只跑 1 个」的名额。
  - 开发机忙或离线：开发机标签按 Windows 需求算，排队超 2 分钟由生产机等桥机器按能力接；离线超过 10 分钟在用户的提醒入口（不弹窗）留一条「开发机编译机离线」（2026-12-13 改，取代「离线 10 分钟后改派服务器、只对写了 reassign 的仓库」，依据见「先看这条」；用户 14:32 批「开发机任务按 Windows 算」）。任务其实 Linux 也能跑的，runs-on 改写 [self-hosted, goxf-any, linux]，或私密配置 label_needs 把该开发机标签映射成 linux。提醒入口 = 服务器 /root/ops/ALERTS.md，由每小时教训任务报给用户（2026-12-09 改，依据：全流程走查，用户 2026-12-09 21:11 北京批）（取代原来的「每天 21:00 汇总」）。
  - 任务排队超过 10 分钟：在提醒入口留一条「<仓库> PR #<号> 任务 <id> 已排队 N 分钟」，每个任务只留一次；注册编译机报 409（同名残留）时自动删掉同名的离线残留再注册一次（2026-12-04 加，依据：教训 2026-12-03 feige-qwen-bot 两条）。
  - 调度看不见的排队运行（2026-12-05 加，依据：教训 2026-12-04 actions/runs?status=queued 筛选查不到一条排队中的运行）：除筛选外再看最近 20 条运行里没结束的；任务不在等待列表里的排队运行，超 10 分钟提醒，超 15 分钟自动 cancel 再 rerun 一次（bin/ci/stuck.py，做过的记在 /data/ci/stuck.json，每个运行只重跑一次，之后还卡只提醒）；看得见、只是服务器忙在排的不动。顺带修好「排队超 10 分钟提醒」原来读的是已清空的表、从没提醒过。
  - 调度程序代码在本仓库 bin/ci/dispatch.py，服务器直接跑 /root/ops 里的这份；改调度走 PR，合并后在没有任务跑时重启 goxf-ci 生效。
• 不要单独的「选编译机」任务：每次临时起一台编译机只为做选择，白花 10 秒到 3 分钟，偶尔卡 10 分钟。改由流程固定标签 + 调度程序处理改派。
• 溢出层（不优先）：开发机和服务器都满、且仍有任务排队时，调度程序可把私有库临时转公开，让排队的任务交给 GitHub 自带机器（公开库免费），跑完再转回私有。用户接受公开期间代码与日志可见、被 fork 的副本收不回的风险。前提：
  - 门槛要的私有依赖改成用密钥从私有处下载，不靠服务器或开发机本地文件；
  - 第一次转公开前用 privacy-check 和密钥扫描查一遍全部历史；转公开时 Actions 运行日志、产物、PR 和 issue 正文也会公开，一并查，查不完的先删掉旧运行记录和产物；
  - 仓库设置「外部协作者的 PR 需审批才跑」，自建编译机只接自己分支 push 和手动触发；
  - 等 GitHub 机器上的任务全部结束再转回私有，转回后核对仓库确实是私有。
  - 已实现（bin/ci/overflow.py，2026-12-02）：PR 任务排队超 15 分钟才转；转前自动查全部 git 历史和 PR/issue 正文评论（有疑似 IP、令牌、私钥或私密词就不转，只提醒），删掉旧运行日志和产物，设外部 PR 需审批；转公开后取消排队的运行、关闭再打开 PR 触发新运行（重跑沿用旧事件，仍按私有选机器）；全部跑完或满 1 小时转回私有并核对，30 分钟内不再转。push 触发的运行不溢出。
  - 项目要开溢出：门槛任务的 runs-on 写成 ${{ github.event.repository.private && fromJSON('["self-hosted","<标签>"]') || 'ubuntu-latest' }}，并把仓库名加进服务器私密配置 /data/ci/config.json 的 overflow 列表（私密词放同一文件 forbid 列表）。
  - 改调度程序后的真机实测：按 docs/ci-sandbox.md 临时建测试仓库，测完删掉。
  - 长期同意：满足以上前提时，调度程序转公开不用逐次问（用户 2026-12-02 12:29 北京对「转公开算长期同意、每次事后记一条」回「好」）；每转一次都在用户的提醒入口事后记一条（哪个仓库、几点转公开、几点转回）。前提有一条不满足就不转，按排队等。
• 打包合并：几个待合 PR 合到临时分支 train/<日期> 跑一次门槛，绿了按顺序一起合；红了对半拆开找出是哪个。merge-check 加 --train <打包分支> 认打包分支的绿（python3 /root/ops/bin/merge-check.py <仓库> <PR号> --train train/<日期>）：PR 头提交都包含在已通过的打包提交里；打包基于开跑时的主线，且那之后主线只进了本批的 PR（不能写成「基于当前主线」，否则合完第一个，后面的全被拦）。打包里的 PR 靠打包的绿放行，不再逐个重跑。
• 不建议：在开发机上同时开第二个编译机（测试已占满 CPU，并跑会让性能测试误判）。
• 开发机注意：编译机不要依赖本机代理等非常驻服务（重启后起不来就整台离线）；GitHub action 包下不动时用编译机的本地 action 缓存（ACTIONS_RUNNER_ACTION_ARCHIVE_CACHE）。机器细节写在服务器私密说明，不进本仓库。
