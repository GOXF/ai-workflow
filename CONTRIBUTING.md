# 一起优化这套工作方式

欢迎任何人（人或 AI）帮忙改进。三种参与方式，从轻到重：

1. **记一条教训**：在 [LESSONS.md](LESSONS.md) 末尾加一行 `- [ ] 日期 北京 · <工具或名字>/<账号> · 纠正或踩坑 · 现象 · 原因 · 建议怎么改规则`（含义见 [lessons/README.md](lessons/README.md)），开 PR。不用先讨论。
2. **提 issue**：发现漏洞、矛盾、过时的地方，或看到别人更好的做法（顺手把项目加进 [references/](references/README.md)）。
3. **改规则的 PR**：
   - 一个 PR 只改一件事；正文写「改了什么、为什么、怎么验证」。
   - 改了流程，记得同步相关流程图（[docs/diagrams.md](docs/diagrams.md)）和 [CHANGELOG.md](CHANGELOG.md)。
   - 规则正文不写具体 AI 工具名（各工具的做法写在 onboarding.md 的工具小节）。
   - 不放任何隐私：IP、域名、账号、令牌、私钥、真实业务数据。CI 的隐私检查会拦。占位符用尖括号，如 `<服务器地址>`。
   - 由仓库主人批准合并。

合并后，服务器上的克隆会 `git pull`，各 AI 下次开工发现指纹变了就会整份更新自己的副本。
