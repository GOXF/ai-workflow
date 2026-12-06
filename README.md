# ai-workflow · 多个 AI 协作做项目的工作方式

我自己项目的一套工作方式：不管用哪家 AI、哪个账号、还是有人来帮忙，发一句开场白就能按同一套规则维护项目，做到哪一步写进 PR 给我看，出错会被体检和教训本发现，规则能持续进化。

不绑定任何 AI 工具，全中文，时间写北京时间。欢迎提 issue 或 PR 一起优化（见 [CONTRIBUTING.md](CONTRIBUTING.md)）。

## 一张图看懂

```mermaid
flowchart LR
  U([用户]) -- 一句开场白 --> AI[任何 AI / 协作者]
  AI -- 读方法 --> R[(本仓库<br/>规则·流程·模板·脚本)]
  AI -- SSH 读私密 --> S[(服务器角色<br/>钥匙·项目清单·机器)]
  AI -- 拉代码·开 PR --> G[(各项目仓库<br/>AGENTS.md·handoff/)]
  AI -- 经桥或 SSH --> M[本地机器<br/>按项目给身份]
  G -- CI --> C{编译}
  C -- 公开库 --> GH[GitHub 自带机器]
  C -- 私有库 --> S
  AI -. 出错就记 .-> L[服务器 LESSONS.md 收件箱]
  L -. 满 3 条即处理 .-> U
```

更多流程图（接手、做需求到合并、编译分工、钥匙与副本、记忆、自我进化）见 [docs/diagrams.md](docs/diagrams.md)。

## 文件地图

| 文件 | 内容 | 什么时候读 |
|---|---|---|
| [WORKFLOW.md](WORKFLOW.md) | 五个阶段一页看完 | 先看这个 |
| [GLOBAL-RULES.md](GLOBAL-RULES.md) | 所有项目都遵守的做事原则 | 接手时存成长期指令 |
| [onboarding.md](onboarding.md) | 任何 AI 第一次接手的步骤，含各工具小节 | 接手时 |
| [STANDARD.md](STANDARD.md) | 完整规范：四层分工、新项目怎么搭、维护 | 新建项目、改体系时 |
| [CI.md](CI.md) | 编译分工、服务器编译机、流量 | 写 CI 时 |
| [skills.md](skills.md) | 通用技能清单与何时用 | 写代码前 |
| 服务器 LESSONS.md（不在仓库） | 教训收件箱：出错就在服务器追加一行 | 随时记，满 3 条（或有安全类、ALERTS 非空、最早超 24 小时）即处理，Hark 每小时查（2026-12-06 改，取代 2026-12-01 每日 21:00 汇总；依据：用户 2026-12-06 11:37 北京）；安全类当场告诉用户 |
| [lessons/archive.md](lessons/archive.md) | 处理过的教训归档 | 想知道规则为什么这么定时 |
| [docs/server-role.md](docs/server-role.md) | 「服务器」是角色：云服务器还是本地电脑、内网穿透 | 选机器时 |
| [docs/memory.md](docs/memory.md) | 记忆系统：什么记在哪，各类 AI、bot 怎么读写 | 接手、交接时 |
| [docs/diagrams.md](docs/diagrams.md) | 全部流程图 | 想看全貌时 |
| [references/](references/README.md) | 参考过的项目和借鉴了什么 | 想找更好的做法时 |
| [templates/](templates/) | 新项目骨架、开场白模板、回复模板（reply.md） | 新建项目时；给用户回复时 |
| [bin/](bin/) | 体检 audit.py、合并前查绿 merge-check.py、项目列表 list-projects.py、认领 claim.py、参考资料搜索 ref | 接手、开工、合并、每周 |

## 公开与私密怎么分

- **本仓库（公开）**：方法本身。文中 `<服务器地址>`、`<WebSSH 地址>` 这类尖括号是占位符。
- **服务器 `/root/ops/`（私密）**：本仓库的一份克隆，外加不进仓库的文件：`local.md`（占位符的真实值、填好的开场白）、`projects.md` 与 `projects/`（项目清单、私密说明、机器身份）、`machines.md`、`CHANGELOG-private.md`、`HANDOFF.md`；钥匙在 `/root/keys/`。
- 提交前 CI 会自动扫一遍，发现 IP、令牌、私钥这类内容直接拦下（[bin/privacy-check.py](bin/privacy-check.py)）。

## 怎么让它自己进化

```mermaid
flowchart LR
  A[任何 AI 干活] -->|被纠正 / 修三次 / 意外| B[服务器 LESSONS.md 记一行]
  A -->|接手时| C[audit.py 体检]
  W[每周一 9:00 定时] --> C
  W --> B2[读教训本 + 参考项目新动态]
  C --> P[问题清单]
  B2 --> P
  P -->|一次列给用户批| U([用户])
  U -->|批了| PR[改规则的 PR]
  PR -->|合并| R[(本仓库)]
  R -->|服务器 git pull| S[(服务器)]
  S -->|指纹变了| X[各 AI 整份覆盖副本]
```

## 怎么修改这套体系

- **方法本身**（规则、流程、模板、脚本、文档）：改本仓库，开 PR，用户批了合并。服务器每 30 分钟自动 `git pull`，**不要直接在服务器上改这些文件**（会和仓库打架）。
- **私密内容**（地址、项目清单、机器、钥匙）：直接改服务器上不进仓库的文件（要用户同意，先备份），在服务器 `CHANGELOG-private.md` 记一笔。
- 改完流程记得同步流程图和 [CHANGELOG.md](CHANGELOG.md)；各 AI 的副本靠指纹核对自动跟上。
