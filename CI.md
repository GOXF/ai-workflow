服务器编译机（2026-11-30 北京建立）

先看这条（2026-12-01 用户定）
• 公开仓库：默认用 GitHub 自带机器（ubuntu-latest、ubuntu-24.04-arm、windows-latest、macos-latest），公开库这些都免费、不计分钟。
  GitHub 自带机器做不了或很吃力的情况：单个任务超过 6 小时；磁盘不够（Linux 机器空余约 14GB）；需要 GPU 或更大内存（要付费大机器）；依赖缓存超过 10GB 反复下载很慢；需要连服务器内网或读服务器上的东西。
  磁盘不够不用问，先自己腾：在流程开头加一步删掉机器上预装但用不到的东西（Linux 上如 /usr/share/dotnet、/usr/local/lib/android、/opt/ghc、/opt/hostedtoolcache/CodeQL，以及 docker image prune -af），一般能多出 20GB 以上。每个任务都是一台全新的临时机器，删的只是这台，任务结束整台作废，不影响别的任务和仓库，下次任务又是完整的。删前确认本流程确实用不到（例如要 .NET 就别删 dotnet）。Windows、Mac 机器空间本来较大，一般不用删。腾了还不够，再按下面问用户。
  遇到这些先问用户再定（可选：拆小任务、清磁盘、付费大机器、开发机、服务器）。公开库确要用服务器时，只允许自己分支 push 或手动触发，不允许外人 PR 触发（外人代码会在服务器上跑）。
• 私有仓库：Linux 能做的默认走服务器编译机；必须 Windows 的才用 windows-latest（私有库 Windows 按 2 倍扣额度，能用 cargo-xwin 交叉编译就别用）；必须 macOS 的同理（按 10 倍扣）。
• 「编译优先服务器」只指私有仓库。
• 要花钱的一律不走 GitHub（2026-12-02 用户定）：付费大机器、私有库超出免费额度都算，改用服务器或开发机。

是什么
• 服务器自己当 GitHub Actions 的编译机，跑在它上面的任务不占 GitHub 额度。
• 默认只服务 GOXF 的私有仓库；公开仓库默认不接（别人的 PR 会在服务器上跑代码，且公开仓库在 GitHub 上本来免费），例外见上面「先看这条」。
• 一个调度服务 goxf-ci（systemd）每分钟查一次所有私有仓库，有任务在等标签 goxf-server 的编译机，就用 GitHub 令牌临时注册一个一次性编译机去跑，跑完自动注销、删工作目录。新仓库不用做任何注册。

怎么用（仓库的流程文件里）
• Linux 能做的（脚本检查、类型检查、lint、测试、前端构建、用 cargo-xwin 交叉编译 Windows exe）：runs-on: [self-hosted, goxf-server]
• 很轻的任务（脚本语法检查这类几秒钟、几乎不占内存的）再加 light：runs-on: [self-hosted, goxf-server, light]，可以和别的任务并行。
• 并行规则：同时最多 3 个任务；没标 light 的算吃内存的任务，一次只跑 1 个。
• 必须 Windows 的（exe 编译）：runs-on: windows-latest（占 GitHub 额度，私有仓库每月免费额度有限）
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

运维
• 状态：systemctl status goxf-ci；日志：journalctl -u goxf-ci -n 50
• 查编译机进程别用完整 ps aux（会带出 Runner 的一次性注册凭据）：用 pgrep -a -f Runner | cut -c1-120
• 停用：systemctl disable --now goxf-ci（不影响其他服务）
• 彻底删除：停用后 umount /data/ci，删 /etc/fstab 里 /data/ci.img 那行（安装前的备份 /etc/fstab.bak-20261130），删 /data/ci.img 和 /etc/systemd/system/goxf-ci.service，userdel ci
• 令牌：读 /root/keys/github-pat.txt（需要 Administration、Actions 权限）；令牌换新后无需改这里。

## 合并前查绿的例外
修主线的 PR（目的就是让红的主线转绿）在标题或正文写「修主线」，merge-check 在它自身全绿时放行。

## 私有仓库多机分工（2026-12-02 北京 用户定，待实施）
目的：让服务器和开发机同时干活，不是二选一；一次门槛从串行约 7.5 分钟降到约 4–5 分钟，一批 PR 一次出结果。

• 机器：服务器一次性编译机（标签 goxf-server，light 可并行）；项目登记的开发机（仓库级常驻编译机，项目自己的标签，例如 <项目>-dev）；GitHub 自带机器只作溢出。
• 门槛拆成并行任务，按重量分：
  - 开发机：最重的那步（通常是测试，含只能在 Windows 跑的测试）。
  - 服务器：其余步骤拆成两三个 light 任务（如 typecheck+lint、build+产物检查），不占「重任务一次只跑 1 个」的名额。
  - 开发机离线超过 10 分钟：调度程序把重任务改派服务器，并在用户的提醒入口（不弹窗）留一条「开发机编译机离线」。
• 不要单独的「选编译机」任务：每次临时起一台编译机只为做选择，白花 10 秒到 3 分钟，偶尔卡 10 分钟。改由流程固定标签 + 调度程序处理改派。
• 溢出层（不优先）：开发机和服务器都满、且仍有任务排队时，调度程序可把私有库临时转公开，让排队的任务交给 GitHub 自带机器（公开库免费），跑完再转回私有。用户接受公开期间代码与日志可见、被 fork 的副本收不回的风险。前提：
  - 门槛要的私有依赖改成用密钥从私有处下载，不靠服务器或开发机本地文件；
  - 第一次转公开前用 privacy-check 和密钥扫描查一遍全部历史；
  - 仓库设置「外部协作者的 PR 需审批才跑」，自建编译机只接自己分支 push 和手动触发；
  - 等 GitHub 机器上的任务全部结束再转回私有，转回后核对仓库确实是私有。
• 打包合并：几个待合 PR 合到临时分支 train/<日期> 跑一次门槛，绿了按顺序一起合；红了对半拆开找出是哪个。merge-check 需要认打包分支的绿（PR 头提交都包含在已通过的打包提交里，且打包基于当前主线）。
• 不建议：在开发机上同时开第二个编译机（测试已占满 CPU，并跑会让性能测试误判）。
• 开发机注意：编译机不要依赖本机代理等非常驻服务（重启后起不来就整台离线）；GitHub action 包下不动时用编译机的本地 action 缓存（ACTIONS_RUNNER_ACTION_ARCHIVE_CACHE）。机器细节写在服务器私密说明，不进本仓库。
