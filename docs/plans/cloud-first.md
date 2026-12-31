# 计划：云电脑（bot 沙箱）优先接 CI（cloud-first）

2026-12-31 北京 加。依据：用户 2026-12-31 16:45 北京「ci 优先用云电脑跑哈」「注意更新一下调度规则」。
状态：**只是计划，未实现、未部署**。规则已在 CI.md「先看这条」、docs/machine-pick.md 第 4、7 条写明；下面的调度改动等 #217（bot 云电脑接入）、#218（调度核心：领单口 claimsvc、ci-plan、ci-merge）合并后，另开实现 PR 做，部署、重启调度服务照旧先经用户同意。

## 目标
- 派活顺序：① 云电脑（写代码的 AI 会话在自己沙箱先跑与 CI 相同的检查并回写 ci-local，会话期间按 bot-ok 领单接 job）→ ② A1 → ③ 主服务器 → ④ 生产机；GitHub 自带机器兜底。
- 有在线云电脑会话时，名字含 bot-ok 的排队 job 先留给云电脑领；没人领或没有在线会话时，照原来的 claim_delay 谁空谁接，不等。

## 不做什么
- 不改非 bot-ok job 的接法（发版、部署、带密钥、写仓库的 job 永远不给云电脑）。
- 不改合并判定：仍以 GitHub 上该提交的 workflow 结论为准（merge.py / merge-check 照旧）。
- 不让云电脑成为常驻机：不为等它而排队超过 N 秒；领单口连不上时 A1、主服务器当作没有在线会话。
- 本计划所在 PR 不改代码、不部署、不重启任何调度服务。

## 改动（实现 PR，叠在 #218 之后）
1. claimsvc.py：bot 的发单延时 `DELAY_BOT` 由 45 秒改为可配（环境变量 `CLAIM_DELAY_BOT`，云电脑优先后默认 0）；取代 #218 里「强者优先：A1 0 秒先接、bot ≥45 秒才发」对 bot-ok job 的先后（trusted 轻活 20 秒不变）。
2. claimsvc.py：`GET /v1/capacity` 回包加 `bots_online`（按架构计：非 trusted 码、心跳在 HEART 内、会话剩余 ≥ MIN_SESSION、30 分钟内没掉线的 bot 数）。只读，不含任何码。
3. dispatch.py（A1、主服务器同一份）：接 job 前，若 job 是 bot-ok 且领单口报 `bots_online > 0`，有效延时 = max(本机 claim_delay, `bot_yield`)；该 job 已被领单口发出（claims 里有）就跳过；超过 `bot_yield` 仍没人接就照常接。`bot_yield` 进 settings.py，默认 N = 30 秒（待用户定）。查领单口失败或超时 2 秒 → 按 0 处理（不等）。
4. bridgerun.py（生产机）不用改：它本来最后出手（120 秒），且只接 Windows，云电脑只接 Linux。

## 验收
- 单测（tests/test_dispatch.py 扩）：① 有在线 bot + bot-ok job 排队 10 秒 → A1 不接；② 同上排队 > N 秒 → A1 接；③ 没有在线 bot → A1 0 秒接；④ 非 bot-ok job → A1 0 秒接（不受影响）；⑤ 领单口连不上 → A1 0 秒接；⑥ job 已被 bot 领走 → A1 跳过。全部亲眼看到通过；①的反例（把延时去掉）要亲眼看到测试变红。
- 实测（部署经用户同意后）：一个测试仓库 PR 带 bot-ok 分片 job，Hark 会话起 bot-runner：job 的编译机名以 `bot-` 开头；关掉 bot-runner 再推一次：A1 在 ≤ N+30 秒内接走，没有排队超过 1 分钟的 job。

## 风险
- **慢**：云电脑多为 2 核 8G（Hark 实测），比 A1 4 核 24G 慢；重的 bot-ok 分片交给云电脑，整体可能更慢。缓解：拆片（ci-plan）让每片小；若实测更慢，用户可改为只让 light 分片。
- **死心跳**：bot 心跳还新但实际已卡死 → 该 job 最多多等 N 秒，之后 A1 照接；领单口 CLAIM_TTL 180 秒收回。
- **标签误接（已知缺口，docs/ci-bot-runner.md 第五节 3）**：GitHub 可能把同仓库标签相容的非 bot-ok job 派给 bot 编译机；领单口发单前的 rivals 检查照旧，bot-runner 事后核对并报告。
- **与 12-29 方案冲突**：用户 2026-12-29 13:58 北京批的方案是「强者优先」（A1 先、bot 后）；本计划对 bot-ok job 反过来，需用户确认取代（PR 正文已列为拍板点）。

## 任务清单
- [ ] 用户拍板：取代「强者优先」、N 秒、是否只让 light 分片
- [ ] #217、#218 合并
- [ ] 实现 PR：claimsvc 延时可配 + capacity 加 bots_online；dispatch bot_yield；单测 6 条
- [ ] 部署（经用户同意，先备份、留回滚）；实测两条
