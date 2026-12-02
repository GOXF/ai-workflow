# 调度改动怎么实测（临时测试仓库）

改 bin/ci/ 下的调度程序（改派、离线提醒、溢出层）后，离线测试通过还不够，要在真 GitHub 上跑一遍。不用项目仓库试，按下面临时建一个测试仓库，测完删掉（用户 2026-12-02 15:18 北京：「删掉，以后改调度再按这套方式新建」）。

## 流程

```mermaid
flowchart LR
  A[建私有空仓库] --> B[放测试流程] --> C[服务器私密配置登记] --> D[触发、看结果] --> E[删仓库、撤登记]
```

1. 建仓库：GOXF 下新建私有仓库（如 ci-sandbox），只放下面的流程文件，不放真实代码。关掉 issue（溢出检查要读 issue，令牌没 Issues 权限时开着 issue 不会转公开）。
2. 测试流程（.github/workflows/）：
   - 改派：workflow_dispatch 触发，一个任务 `runs-on: [self-hosted, <测试标签>]`，一个 `runs-on: [self-hosted, <测试标签>, windows]`。期望：开发机离线超 10 分钟后，Linux 任务被服务器接走并成功，windows 任务只提醒、继续排队。
   - 溢出：pull_request 触发，`runs-on: ${{ github.event.repository.private && fromJSON('["self-hosted","<测试标签>"]') || 'ubuntu-latest' }}`。标签必须是登记过的开发机标签：调度只看得见服务器标签和登记的开发机标签，写个没人认的标签任务会被忽略（2026-12-02 实测踩过）。
3. 登记（服务器 /data/ci/config.json，改前备份 /root/ops-bak/，记 CHANGELOG-private.md）：`dev_runners` 加 `"<仓库>": {"label": "<测试标签>", "reassign": true/false}`（测溢出用 false，模拟排满）；测溢出再把仓库加进 `overflow`，并加 `"overflow_wait": 120`（只为测试缩短等待，测完必须去掉，回默认 15 分钟）。调度程序重启才读新代码，有任务在跑时等空闲再重启（重启会杀正在跑的任务）。
4. 触发：改派用 workflow_dispatch；溢出开一个 PR（之后可关闭再打开触发新运行）。看服务器 journalctl -u goxf-ci、/root/ops/ALERTS.md、仓库 visibility 和运行结论。验收要亲眼看到：转公开 → GitHub 自带机器 success → 转回私有且核对通过。
5. 收尾：删仓库；config.json 撤掉 dev_runners、overflow 项和 overflow_wait；删 /data/ci/overflow/<仓库>.git 和 state.json 里该仓库的条目；在对应 PR 评论里贴实测结果。

## 注意

- 转公开属于 CI.md 的长期同意范围，事后照记提醒；测试仓库同样遵守。
- 测试仓库也不放 IP、令牌、私密词，溢出检查会扫全部历史。
