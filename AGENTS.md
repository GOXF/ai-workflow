# ai-workflow · 项目规则
遵守通用规则（GLOBAL-RULES.md）。私密信息见服务器 /root/ops/projects/ai-workflow.md。本文件与通用规则冲突时先问用户。

## 目标与范围
维护各 AI 共用的工作方法：规则、接入流程、脚本（bin/）、模板（templates/）、教训归档（lessons/）。服务器 /root/ops 是本仓库的克隆。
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
- 新规则推翻或改变已有规则时（2026-12-03 加，借鉴 Hindsight 的冲突检测）：直接改掉旧的那条，不让新旧并存；在改后的规则里写「（<日期> 改，取代原来的<一句话旧说法>）」，CHANGELOG 写出旧说法和用户原话。每周一体检通读 GLOBAL-RULES、WORKFLOW、AGENTS、CI.md、onboarding、lessons/README，找互相矛盾或重复的规则报给用户。

## 参考项目
用户给的参考项目或文章（2026-12-03 用户要求「以后我增加给你的项目参考也要适当的写清楚」）：同一个 PR 在 references/README.md 对应表里加一行，写链接（仓库带提交号或看的日期）、是什么、借鉴了什么并落在哪个文件、没借鉴什么和原因；借鉴落地时 CHANGELOG 写出处。只看了没用上的也记一行。

## 交接
handoff/state.md 当前状态（覆盖写，一屏内，每次合并后更新）。草稿 PR 正文写「负责：<工具>/<账号> · 预计 <北京时间>」。开工先 bin/claim.py 认领。
