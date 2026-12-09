# 二开同步上游（fork-sync）

2026-12-08 北京加，依据：用户 2026-12-08 12:36 北京「可以」。来源：公众号「道拾叁」2026-12-06《LunaCode v1.0.1 开源发布》（nidao003/lunacode 基于 pingdotgg/t3code，见 references/items/lunacode-fork.md）。
适用：GOXF 下 fork 别人的项目、在上面长期二开，又想持续拿到上游更新的仓库。登记这类项目（WORKFLOW ①3）时照本页做。

## 约定
1. **main = 上游只读镜像**。工作流 `sync-upstream.yml` 每 6 小时把上游默认分支 force 推到 main，人和 AI 都不往 main 提交、不从 main 开功能分支。
2. **定制分支叫 goxf**，设为仓库默认分支，发版、打 tag 都从它出。功能分支从 goxf 开、PR 回 goxf，绝不合进 main。用 worktree 时 base 显式写 goxf。
3. **上游合进 goxf 走 PR**。同步工作流在 `sync/upstream` 分支上把上游合进 goxf：
   - 合并干净 → 推 `sync/upstream`，开 PR「同步上游 <短 sha>」到 goxf（不直接推 goxf；已有同名开着的 PR 只更新分支，不重复开）。
   - 有冲突 → 开 Issue「上游同步冲突 <短 sha>」（同名开着的不重复），本次运行标红提醒。
   - 这个 PR 合并用 `merge.py <仓库> <PR号> --fp <指纹> --method merge`，保留上游提交，不 squash、不 rebase（否则下次同步又从老基点算，冲突反复出现）。
4. **定制台账 CUSTOMIZATIONS.md**（仓库根，模板 templates/fork-sync/CUSTOMIZATIONS.md）：每项编号 GX-001、GX-002…，列 编号 / 改了什么 / 涉及文件或目录 / 原因 / 能否回馈上游 / 状态（现役、退役；退役写原因和日期，如「上游已原生支持，2027-01-05」）。每个定制 PR 正文写对应编号（新项先在台账加一行）。合上游前对一遍台账，找可能撞车的文件。
5. **身份隔离**（按项目需要选）：改名（应用名、包名）、应用 ID / bundle ID、数据目录、更新源、遥测默认关，避免和上游原版装在同一台机器上互相覆盖数据，或把数据报给上游。每项进台账。

## 模板
- `templates/fork-sync/sync-upstream.yml` → 拷到 `.github/workflows/sync-upstream.yml`（放在 goxf 上，定时任务只从默认分支跑），改顶部 env 的 `UPSTREAM_REPO`、`UPSTREAM_BRANCH`。
- 仓库设置 → Actions → General：Workflow permissions 选 Read and write，勾 Allow GitHub Actions to create and approve pull requests；fork 默认关 Issues 的，开一下（或接受只靠运行标红提醒）。
- `GITHUB_TOKEN` 有两点限制：① 上游改了 `.github/workflows/` 时推送会被拒（没有 workflows 权限），这时在仓库 Secrets 加 `SYNC_PAT`（细粒度令牌，本仓库 contents + workflows + pull-requests 写），工作流会优先用它；② 它开的 PR 不会自动触发 CI，在 PR 页手动 re-run 或推一个空提交。

## 已有项目迁移（在该项目自己的对话里做，本工作流不跨仓库改）
1. 现有定制分支改名为 goxf（或新建 goxf 指向它），设为默认分支；开着的 PR base 改到 goxf。
2. main 重置成上游默认分支（`git push --force origin upstream/<分支>:main`；动前确认 main 上没有独有提交，有就先并进 goxf）。属于「改动线上仓库」，按通用规则先问用户、先备份分支（推一个 `backup/main-<日期>`）。
3. 补 CUSTOMIZATIONS.md：`git log --oneline upstream/<分支>..goxf` 和 `git diff --stat upstream/<分支>...goxf` 列出已有定制，逐项编号。
4. 拷同步工作流、开权限、手动跑一次（Actions → Sync upstream → Run workflow），看到 main 更新、PR 或 Issue 出现才算启用。
5. 项目 AGENTS.md 加一行「分支：main 只读镜像，定制在 goxf，见 CUSTOMIZATIONS.md」。

## 不用套的
- 只是收藏、没改动的 fork：不用。
- 只拿模板起步、已大幅分叉、不打算跟上游的（如基于 SoybeanAdmin 的后台）：在项目 AGENTS.md 写一句「不跟上游（原因）」即可；体检看到它是 fork 又有自己的提交，会提示「二开无台账」，在仓库根放一个只写「不跟上游：原因」的 CUSTOMIZATIONS.md 就不再提示。

## 已知坑与体检
- GitHub 对 fork 仓库的定时工作流默认不启用；仓库 60 天没有活动会自动停用定时工作流，也可能被人手动停用。镜像 main 只由机器人推送，不算「活动」时更容易停。
- 体检（bin/audit.py 调 bin/forksync.py）对 GOXF 下「是 fork」或「根目录有 CUSTOMIZATIONS.md」的仓库：
  - 有同步工作流但状态不是 active → ⚠ 同步被停用（到 Actions 页重新 Enable）。
  - main 落后上游 >0 且上游最新提交超过 7 天 → ⚠ 同步没跟上（看工作流运行记录）。
  - 默认分支相对上游有自己的提交、却没有 CUSTOMIZATIONS.md → ⚠ 二开无台账。
- 单独跑：`python3 bin/forksync.py`（令牌读 GITHUB_TOKEN 环境变量或服务器 /root/keys/github-pat.txt；只读）。
