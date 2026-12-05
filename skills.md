通用技能清单（skills.md）
适用代码项目。装法见 /root/ops/onboarding.md 各工具小节。项目技能优先于本清单。

一、清单
| 名字 | 来源 | 说明 |
| karpathy-guidelines | https://github.com/multica-ai/andrej-karpathy-skills.git | 减少常见编码失误 |
| ponytail | https://github.com/DietrichGebert/ponytail.git | 精简开发 |
| i-have-adhd | https://github.com/ayghri/i-have-adhd.git | 注意力友好输出 |
| mattpocock-skills | https://github.com/mattpocock/skills.git | 编码按需，不整体装，需要时取对应文件读 |
| frontend-design | https://github.com/anthropics/skills.git（skills/frontend-design，Apache 2.0） | 界面设计 |
| webapp-testing | https://github.com/anthropics/skills.git（skills/webapp-testing，Apache 2.0） | 网页测试 |
| finesse-brief | https://github.com/mouse-lin/finesse-brief.git | 工作台架构师 |
| finesse-term | https://github.com/mouse-lin/finesse-term.git | 术语说法层 |
| oil-ui（备用） | https://github.com/oil-oil/oil-ui.git | 不用它的付费更新和生图服务 |
| finesse-ui（备用） | https://github.com/mouse-lin/finesse-skill.git | 高完成度界面 |
装的时候记下所用提交；备用技能也装，标明「备用：默认不先用，判断更合适时换用」。

二、什么时候用
1. 写代码前：karpathy-guidelines、ponytail。
2. 新做工作台、后台、控制台类产品：先用 finesse-brief 定义规格，再做界面。
3. 做界面前：默认 frontend-design。判断更合适时换用或加用备用技能，并在开工说明里一句话说明用了哪个、为什么：
   • oil-ui：方向未定、要几种风格并排比较；按真实截图打磨视觉层级；项目里有 DESIGN.md 要排查冲突。
   • finesse-ui：高完成度成品（品牌站、后台与工作流、AI 工作台、电商、H5/移动端）；专门做动效、审查打磨（加强/收敛）、重设计。
4. 测试网页、本地网页应用的界面和功能：webapp-testing。关键流程第一次跑通后存成 Playwright 脚本进仓库和 CI，日常回归只跑脚本，页面改版才重新探索；脚本按 data-testid 定位，测试数据用夹具/种子脚本，拖拽、画布、地图写明人工测（详见 WORKFLOW ③10，2026-12-05 加）。
5. 评审现有界面：webapp-testing 取截图，按 frontend-design 的标准评。
6. 我用大白话描述界面效果或故障：finesse-term。
7. 给我输出：遵循 i-have-adhd（工具自身的格式规则优先）。
