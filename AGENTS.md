# ai-workflow · 项目规则
遵守通用规则（GLOBAL-RULES.md）。私密信息见服务器 /root/ops/projects/ai-workflow.md。本文件与通用规则冲突时先问用户。

## 目标与范围
维护项目的工作方法：规则、接入流程、脚本（bin/）、模板（templates/）、教训归档（lessons/）。服务器 /root/ops 是本仓库的克隆（私密主机不限服务器，路径可用 AIW_OPS 改，见 docs/private-home.md）。
不做：替各项目仓库修 bug。体检查到项目问题，写进服务器 projects/<项目>.md「待办（体检转来）」，由该项目的 AI 处理。

## 门槛
仓库 CI 全绿；合并只用 bin/merge.py（内含 merge-check）。改了 bin/ 下脚本，在服务器上实跑一次，结果写进 PR。

## 发版
合并即生效，服务器 cron 每 30 分钟 git pull。改 GLOBAL-RULES.md / onboarding.md / WORKFLOW.md 会改指纹，汇报里写新指纹。

## 红线
- 私密值（IP 以外的账号、钥匙、令牌、真实数据）不进本仓库，用占位符；私密值放服务器 local.md、projects/*、machines.md。
- 改服务器私密文件先备份到 /root/ops-bak/，记 CHANGELOG-private.md。
- 不在服务器 /root/ops 直接改仓库文件；LESSONS.md 是服务器私有收件箱，处理后去隐私经 PR 搬进 lessons/archive.md，原文整行搬进服务器 LESSONS-done.md（私有，只追加）。
- 提交作者用 GitHub 匿名邮箱。
- 改 WORKFLOW.md、onboarding.md 等规则文件、新增老 AI 也必须做的步骤时，同一个 PR 在 GLOBAL-RULES.md 加一句指向，让指纹变化触发老 AI 重读（已接入的老 AI 只对 GLOBAL-RULES 指纹）；确实不影响老 AI 的，PR 正文写「不影响老 AI」。CI「老 AI 指向检查」（bin/oldai-check.py）拦两样都没有的 PR（2026-12-05 加，依据：用户 2026-12-05 17:16 北京纠正：#57 在 WORKFLOW ③2b、onboarding 加了「开工前先 ref 搜」却没动 GLOBAL-RULES，老 AI 发现不了）。
- 常驻预算（2026-12-05 加，依据：用户 2026-12-05 21:37 北京，借鉴 Harness² 的成本顺序与 always_on_max）：新规矩按成本从低到高选落点——先做成脚本或 CI 检查，其次技能或按需文件（WORKFLOW、onboarding、docs/），常驻文字（GLOBAL-RULES.md）最后；GLOBAL-RULES 上限 12000 字节，要加常驻文字就同一个 PR 删掉或挪走等量文字（挪到按需文件，原处留一句指向，不删规则实质，PR 正文逐条列出挪动）。CI「常驻预算与引用检查」（bin/rules-check.py）拦超限、入口文件提到却不存在的 bin/ 路径、没被任何入口文件点名的脚本和技能（内部辅助脚本进 bin/internal-scripts.txt 白名单并说明）。
- 新规则推翻或改变已有规则时（2026-12-03 加，借鉴 Hindsight 的冲突检测）：直接改掉旧的那条，不让新旧并存；在改后的规则里写「（<日期> 改，取代原来的<一句话旧说法>）」，CHANGELOG 写出旧说法和用户原话。每周一体检通读 GLOBAL-RULES、WORKFLOW、AGENTS、CI.md、onboarding、lessons/README、README.md、docs/、templates/，找互相矛盾或重复的规则报给用户（README、docs/、templates/ 2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批）。

## 参考项目
用户给的参考项目或文章（2026-12-03 用户要求「以后我增加给你的项目参考也要适当的写清楚」）都要记，只看了没用上的也记：同一个 PR 用 `ref new <短名> --title … --url … --type 项目|文章|工具 --tags …` 在 references/items/ 建一条（一条一个文件：标题、链接、类型、许可、看的日期、标签、状态、快照；正文三行摘要、借鉴了什么并落在哪个文件/PR、没借鉴什么和原因），再 `ref index`、`ref check`；借鉴落地时 CHANGELOG 写出处。开工前（尤其选型、借鉴新东西前）先 `ref <关键词>` 搜一次。`ref new` 在自己的克隆或 worktree 里跑、走 PR，不在服务器 /root/ops 里建（会拒绝，2026-12-07 加）。格式见 references/README.md（2026-12-05 改，取代原来的「在 references/README.md 对应表里加一行」，依据：用户 2026-12-05 15:42–15:46 北京「参考资料像书签很多，先用轻方案、后期优化」）。

## 交接
handoff/state.md 当前状态（覆盖写，一屏内，每次合并后更新）。草稿 PR 正文写「负责：<工具>/<登录账号> · 预计 <YYYY-MM-DD HH:MM> 北京」（CI 工作流 owner 查，见 CI.md「负责行」）。开工按 WORKFLOW ③4 认领（Hark 不跑 claim.py）。
