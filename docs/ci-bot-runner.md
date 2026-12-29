# bot 云电脑接入 CI（tier-b）与仓库侧写法

写代码的 AI（Hark、Grok、Dot、ChatGPT/Codex 等）多半有自己的 Linux 沙箱。这里说两件事：
1. **自测回写**：在沙箱里并行跑与 CI 相同的检查，结果写成提交状态 `ci-local/<名字>`；草稿 PR 据此跳过重复的重 job（合并前那次不跳过）。
2. **会话期间领单**：向领单口领一张一次性 JIT 配置，起 ephemeral runner 接 1 个标了 bot-ok 的 job，跑完自动注销。

调度整体（谁先接、能力档、拆片 ci-plan / 汇总 ci-merge、掉线重派）见 CI.md 和调度方案；本文只管 bot 侧与仓库侧。
地址、领单码都不写进仓库：地址用仓库变量 `CI_CLAIM_URL`，领单码在密码库 `CI/bot-claim/<bot>`。

## 一、文件

| 文件 | 放哪 | 干什么 |
|---|---|---|
| `templates/ci-bot/ci-local.sh` | 复制到各仓库 `scripts/ci-local.sh` | 读 `.github/ci-local.conf`，各段并行跑，输出 `ci-local-result.json`，`--post` 写提交状态 |
| `.github/ci-local.conf` | 各仓库 | 每行 `段名 \| 命令`，与 CI 的 job 一一对应（改 CI 时同步改它） |
| `.github/workflows/ci-gate.yml` | 本仓库（可复用） | 决定重 job 上自建还是云端；bot 自测通过时输出 `skip=true` |
| `templates/ci-bot/bot-runner.sh` | bot 沙箱里下载即用 | 领单 → 起 runner → 跑 1 个 job → 注销 → 清理 |
| `templates/ci-bot/shard-split.sh` | 复制到需要的仓库 | 按行稳定切片（没有 `--shard` 参数的工具用） |

## 二、仓库 workflow 写法（门卫 + 计划 + 分片 + 汇总）

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]   # 转正式会再跑一次完整的
  push:
    branches: [main]
concurrency: { group: ci-${{ github.ref }}, cancel-in-progress: true }
jobs:
  gate:
    permissions: { contents: read, statuses: read }   # 读 ci-local 状态要 statuses: read
    uses: GOXF/ai-workflow/.github/workflows/ci-gate.yml@main
  plan:
    uses: GOXF/ai-workflow/.github/workflows/ci-plan.yml@main
    with: { need: linux, max_shards: 6 }
  test:
    needs: [gate, plan]
    if: ${{ needs.gate.outputs.skip != 'true' }}
    name: test ${{ matrix.shard }}/${{ needs.plan.outputs.total }} (bot-ok)   # 名字含 bot-ok = 可给 bot
    runs-on: ${{ fromJSON(needs.gate.outputs.runs_on) }}
    strategy: { fail-fast: false, matrix: { shard: "${{ fromJSON(needs.plan.outputs.shards) }}" } }
    steps:
      - uses: actions/checkout@v4
      - run: <测试命令> --shard=${{ matrix.shard }}/${{ needs.plan.outputs.total }}
  done:
    needs: [gate, plan, test]
    if: ${{ always() }}
    uses: GOXF/ai-workflow/.github/workflows/ci-merge.yml@main
    with:
      total: ${{ needs.plan.outputs.total }}
      result: ${{ needs.gate.outputs.skip == 'true' && 'success' || (contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled')) && 'failure' || 'success' }}
```

要点：
- **runs-on 只写真实需求**（`linux`、`windows`、`arm64`、`light`…），公共池标记 `goxf-any`；不要写 `tier-*`、`bot-ok`（老调度器会当需求、谁都不接）。`ci-gate` 的 `runs_on` 已处理：外部 fork PR、公开库、总开关 `CI_LINUX_RUNNER=cloud` → `ubuntu-latest`，否则 `["self-hosted","goxf-any","linux"]`（要别的需求就传 `self_runs_on`）。
- **bot-ok** = job 名字含 `bot-ok`。只给：不读 secrets、不部署、不发版、不写仓库（`contents: read`）的 job。发版、部署、带密钥的 job 永远不加。
- 跳过只发生在**草稿 PR**，且必须有可信账号（默认 `GOXF`，即领单口/规则服务器代写）写的 `ci-local/*` 成功状态，描述里的哈希等于本提交 `scripts/ci-local.sh` + `.github/ci-local.conf` 的哈希。转正式（ready_for_review）和 push 默认分支一定完整跑。
- **公开库**：外部 PR 只上云端（门卫已处理）；仓库设置里打开「外部贡献者的 workflow 需批准」。调度器只给私有库派自建机器，所以门卫对公开库默认给 `ubuntu-latest`（免费，4 核 16G）；以后调度器支持公开库了，传 `public_self: true` 即可让自己人的分支用自建。
- 发版/部署 workflow 不改、不拆片、不接门卫。

## 三、自测回写（ci-local）

```bash
scripts/ci-local.sh            # 只跑，看结果
scripts/ci-local.sh --post     # 跑完写提交状态 ci-local/$GOXF_BOT_NAME
```
- 只在工作区干净、已提交、且跑了**全部**段时才写状态（`--only` 不写）。
- 写状态的通道（按顺序取第一个）：`GOXF_CLAIM_URL`+`GOXF_BOT_KEY`（领单口代写，bot 不持有 GitHub 令牌，推荐）→ `GOXF_STATUS_CMD`（自定义命令，从标准输入收 JSON）→ `GH_TOKEN`（只给人用；用人自己的令牌写的状态，门卫默认不认）。
- 不要为了通过去改 `ci-local.sh` 或 conf：哈希一变，门卫就不认这次结果。

## 四、会话期间领单（bot-runner）

前提：能出网 443 到 github.com、能起后台进程、会话剩余 ≥20 分钟、Linux x64/arm64。

```bash
curl -fsSLo bot-runner.sh https://raw.githubusercontent.com/GOXF/ai-workflow/main/templates/ci-bot/bot-runner.sh
chmod +x bot-runner.sh
./bot-runner.sh --probe                         # 实测规格，报给用户
export GOXF_BOT_NAME=<名字> GOXF_CLAIM_URL=<领单口基址> GOXF_BOT_KEY_FILE=<领单码文件>
./bot-runner.sh                                 # 前台：领 1 个、跑完、退出
./bot-runner.sh --background --jobs 2           # 单条命令有时长上限时用后台；./bot-runner.sh --status 看进度
./bot-runner.sh --stop                          # 会话快结束（剩 <10 分钟）时停掉
```
- 领单码默认一次性（`uses=1`）、6 小时过期；只能领单，不能做别的。领单口按 `/claim` 请求里的规格挑一个你能跑、排队最久、名字含 bot-ok 的 job。
- JIT 配置只用一次：runner 接 1 个 job 跑完就从 GitHub 注销；`claim_ttl_s`（默认 600 秒）内没接上，脚本自己退出，领单口把 job 放回池子并注销 runner。
- runner 包从 GitHub 官方发布下载，按官方 sha256 校验；job 目录跑完即删，包缓存在 `~/.goxf-runner/dist`。
- 退出码：0 成功 / 10 没活 / 11 job 失败 / 12 领单口或网络错误 / 13 runner 起不来。结果记在 `~/.goxf-runner/state/results.jsonl`（不含任何口令）。
- 缺系统库（libicu 等）时 runner 起不来：有 sudo 就跑 `<runner 目录>/bin/installdependencies.sh`，没有就报告。

## 五、安全

1. bot 只拿一次性 JIT 配置和只能领单的领单码，永远不拿 GitHub 令牌；领单码、JIT 配置不打印、不进聊天/记忆/报告/仓库，用完即删。
2. 只接名字含 bot-ok 的 job；发版、部署、带密钥的 job 一律不给。
3. **已知缺口**：GitHub 会把同一仓库里任一标签被 runner 覆盖的排队 job 派给它，不一定是领到的那个。领单口在发配置前要确认该仓库没有标签相容的非 bot-ok 排队 job；`bot-runner.sh` 事后核对实际接的 job，不同会提示，必须报告。
4. 公开库外部 PR 只上 GitHub 云端；自建 runner 只挂单个仓库、只接一个 job。
5. 自测状态只认指定账号；合并前那次必须完整跑真 CI。

## 六、各平台待实测清单

第一次接入先跑 `--probe` 并报告：架构、核数、可用内存、本地盘、出网 github.com、单核测速、会话还能活多久、能否起后台进程、有无 sudo/docker。
已实测：Hark（arm64，2 核 8G，/tmp 约 5G，能起后台 runner 并连上 GitHub）。其余平台以实测为准。

接入时直接粘贴给 bot 的指令：见调度方案附带的接入指令（与本文第三、四节一致）。
