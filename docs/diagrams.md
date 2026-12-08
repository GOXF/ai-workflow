# 流程图合集

GitHub 会直接把下面的 Mermaid 代码画成图。

## 1. 四层分工

```mermaid
flowchart TB
  U([用户：提需求、批、合并]) --> AI
  subgraph AI[执行层：任何 AI / 协作者]
    A1[云电脑写代码] --- A2[跑门槛] --- A3[开 PR]
  end
  AI --> G[(GitHub：代码 · PR · CI · 项目规则 · 交接)]
  AI --> S[(服务器：钥匙 · 私密说明 · 项目清单 · 编译机)]
  AI --> M[本地机器：只做真机事项<br/>身份由项目指定]
```

## 2. 接手（发一句开场白之后）

```mermaid
flowchart TD
  O[用户发开场白] --> K{有服务器登录钥匙<br/>且能跑 SSH?}
  K -->|有| SSH[直接 SSH 登录]
  K -->|没有 / 不确定| WS[WebSSH 登录<br/>密码走安全输入] --> GET[当次取私钥存好<br/>立刻改直连 SSH 验证]
  SSH --> AUD[跑 audit.py --brief]
  GET --> SSH
  AUD --> FP{指纹和副本一样?}
  FP -->|一样| PJ
  FP -->|不一样 / 第一次| READ[读 README → onboarding<br/>存规则副本 + 指纹] --> PJ
  PJ{开场白填了项目名?}
  PJ -->|填了| CHK[核对登记]
  PJ -->|没填| LIST[list-projects.py 列给用户选]
  LIST --> CHK
  CHK --> KEY[按项目取钥匙 → 存进自己的密钥存储]
  KEY --> CH[连本地机器通道，实测一次]
  CH --> CL[clone → 读 AGENTS.md、state.md、PR]
  CL --> REP[汇报：能力档 · 通了哪些 · 状态 · 体检里的 ✖ → 等需求]
  SSH -.登不上.-> WHY[记原因：教训 + 机器私密说明] -.-> WS
```

## 3. 做需求到合并

```mermaid
flowchart TD
  N[用户说完需求] --> E[报范围 · 分几路 · 各自完成时间 · 额度]
  E --> SZ{改动大小}
  SZ -->|小| DO[直接做]
  SZ -->|大| PL[草稿 PR 写一页计划] --> OK{用户批}
  OK -->|批| DO
  UI{界面改动?} -->|是| MOCK[先出效果图，用户说开工才写]
  DO --> UI
  UI -->|否| PR
  MOCK --> RG[关键流程跑通后固化 Playwright 脚本进 CI<br/>按 data-testid 定位 · 夹具造数据]
  RG --> PR[一个验收单元一个草稿 PR<br/>写负责人 · 勤推送 · 更新进度与交接]
  PR --> CI[CI 门槛]
  CI --> MC{merge-check.py<br/>PR 和主线都绿?}
  MC -->|红| FIX[修] --> T{同一问题第 3 次?}
  T -->|否| CI
  T -->|是| ASK[停下，把三次做法告诉用户]
  MC -->|绿| LS[完工一次列给用户] --> MG[用户说「合并」]
  MG --> REL[自动出测试版，报版本号]
  REL --> HO[覆盖 state.md · 追加 log · 有决定写 decisions]
```

## 4. 编译分工

```mermaid
flowchart TD
  J[一个 CI 任务] --> V{仓库公开?}
  V -->|公开| GH[GitHub 自带机器<br/>Linux / Windows / Mac 免费]
  GH --> LIM{超 6 小时 / 磁盘不够 / 要 GPU<br/>/ 缓存超 10GB / 要连服务器?}
  LIM -->|磁盘不够| CLEAN[先删预装软件腾 20GB+]
  LIM -->|其他| ASK[问用户：拆小 / 开发机 / 服务器<br/>不用付费大机器]
  V -->|私有| SPLIT[门槛拆并行：最重的给开发机<br/>其余 light 任务给服务器]
  SPLIT --> FULL{两边都满还有任务排队?}
  FULL -->|是| OVF[临时转公开交 GitHub 跑<br/>跑完转回私有]
  FULL -->|否| OS{必须 Windows / Mac?}
  OS -->|否| SRV[服务器编译机<br/>不占额度]
  OS -->|Windows exe| XW[能 cargo-xwin 交叉编译 → 服务器]
  OS -->|必须真机| PAY[GitHub Windows ×2 / Mac ×10 扣额度<br/>只在发版或手动触发时跑]
  SRV --> TR{本月流量}
  TR -->|超 1TB| Q[问用户]
  TR -->|超 2TB| STOP[停编译机，改回 GitHub 或开发机]
```

## 5. 钥匙与副本同步

```mermaid
flowchart LR
  K[(服务器密码库<br/>secret 取 · 网页看)] -->|接手时读一次| V[AI 自己的密钥存储<br/>副本]
  V -->|调用| API[GitHub 等]
  API -->|401| R[重读主本 → 同名覆盖副本]
  R -->|还是 401| U([告诉用户换令牌])
  T[每周体检] -->|到期前 21 天| U
```

## 6. 记忆分层

见 [memory.md](memory.md) 里的两张图。

## 7. 自我进化

```mermaid
sequenceDiagram
  participant AI as 任何 AI
  participant L as LESSONS.md
  participant A as audit.py
  participant W as 每周定时
  participant D as 每小时检查（满 3 条即处理）
  participant U as 用户
  participant R as 本仓库
  AI->>L: 被纠正 / 修三次 / 意外 → 记一行（不用批）
  AI->>A: 接手时体检
  W->>A: 每周一 9:00 体检
  W->>U: 体检问题（项目的转各项目待办）
  D->>L: 读未处理教训（不满 3 条、无安全类、ALERTS 空、最早未超 24 小时就不打扰）
  D->>U: 一次列出：建议改哪条规则（安全类当场报）
  U->>R: 批了 → 改规则 PR 合并
  R->>AI: 指纹变了 → 下次开工整份覆盖副本
```
