# CI 拆片与动态调度（通用说明）

依据：用户 2026-12-29 13:58 北京批 runner 调度方案 Q1–Q11（强者优先、拆片并行、GitHub 云端兜底）。私密细节（地址、机器）在规则服务器私有位置，这里只放通用写法。

## 三件可复用的东西
| 文件 | 做什么 |
|---|---|
| `.github/workflows/ci-plan.yml` | 读调度领单口 `GET /capacity` 的空闲名额 F，输出片数 `N = clamp(ceil(F×1.5), min, max)` 和片号矩阵 |
| `.github/workflows/ci-merge.yml` | job 名固定 `ci-done`：按调用方传的 `result` 判成败；可选下载 `shard-*` 产物、核对片数、合并 JUnit |
| 调度器 `bin/ci/redispatch.py` | 某片因编译机掉线失败（lost communication / shutdown signal），自动 `rerun-failed-jobs`，同一运行最多 2 次 |

## 调用方写法
```yaml
jobs:
  plan:
    uses: GOXF/ai-workflow/.github/workflows/ci-plan.yml@main
    with: { need: linux, max_shards: 8, claim_url: "${{ vars.CI_CLAIM_URL }}" }
  test:
    needs: plan
    name: shard ${{ matrix.shard }}/${{ needs.plan.outputs.total }} (bot-ok)
    runs-on: [self-hosted, goxf-any, linux]
    strategy: { fail-fast: false, matrix: { shard: "${{ fromJSON(needs.plan.outputs.shards) }}" } }
    steps:
      - uses: actions/checkout@v4
      - run: npx vitest --shard=${{ matrix.shard }}/${{ needs.plan.outputs.total }}
  merge:
    needs: [plan, test]
    if: always()
    uses: GOXF/ai-workflow/.github/workflows/ci-merge.yml@main
    with: { result: "${{ needs.test.result }}", total: "${{ needs.plan.outputs.total }}" }
```
- 切法：`cargo nextest --partition hash:k/N`、`playwright test --shard=k/N`、`vitest --shard=k/N`、`pytest-split --splits N --group k`；编译按 crate / 目标平台拆。
- 每片至少约 3 分钟工作量（每个 job 有 1–1.5 分钟固定开销），不足就把 `max_shards` 调小。
- `bot-ok` 写在 **job 名字** 里（不要写进 runs-on）：只给无密钥、不部署、不发版的 job。
- runs-on 只写真实需求（linux / windows / arm64 / x64 / light），不要写 `tier-*`：能力档是编译机侧标签。

## 谁先接（强者优先）
排队后按「排队多少秒才出手」排先后：A 档 0–60 秒（东京 A1 0 秒；开发机仅空闲时 60 秒；生产机 120 秒、最后出手，2026-12-29 winbash 由 30 秒调整）→ B 档 bot 云电脑 45 秒 → C 档轻活机 20 秒（只接 `light`）→ 私有库排队超 15 分钟走溢出层（临时转公开交 GitHub）。公开库只用 GitHub 云端。

## 总开关
仓库变量 `CI_LINUX_RUNNER` / `CI_WINDOWS_RUNNER`：`cloud` = 全走 GitHub 云端，空或 `self` = 自建。（GOXF 是个人账号，没有组织变量，只能按仓库设。）

## 没写系统的任务（2026-12-29 winbash）
单测等 Linux、Windows 都能跑的段，runs-on 写 `[self-hosted, goxf-any]`（不写 linux），步骤 `shell: bash`；ci-plan 传 `need: any`，片数按 Linux 池 + 装了 bash 的 Windows 机器（开发机）的空闲名额算。依据：用户 2026-12-29 18:22 北京对「我建议：改调度器，让装了 bash 的 Windows 机器也接不限系统的单测，真正谁空谁接；同时把生产机调到开发机之后出手。……按我建议改，要不要顺便放宽"空闲 10 分钟才接"？」答「要，按建议」。
