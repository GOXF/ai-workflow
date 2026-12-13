# 所有任务谁空谁接（计划，2026-12-13）

依据：用户 2026-12-13 14:29 北京「我要求的是所有任务都只有（谁空谁接），不止 linux 或者 windows。其他的也是这个规则。他们的区分无非就是什么机器能跑他们」；14:29「可以」（A1 按负载派）。

## 现状与问题
- 任务 runs-on 写的是**机器标签**（goxf-server、goxf-a1、开发机标签）。调度按标签认机器：主服务器只接 goxf-server，A1（secondary）只接 goxf-a1，别台的任务要排队超时（GRACE / A1_GRACE）才改派。
- 生产机（桥）只接 goxf-win 或开发机离线排队的 Windows 任务，所以只要没有这类任务就一直闲着。
- 结果：12-13 下午 3 小时 A1 开 44 个、主服务器 19 个、生产机 0 个；忙的那台满了，空的那台在等。

## 目标
任务只说「需要什么」（系统、架构、可选工具），每台机器只说「能给什么」。有空位的机器直接接它能跑的任务，不等原定机器、不等超时。

## 做法
1. **能力来自机器清单 + 实时探测，不另登记**（2026-12-13 改，依据：用户 2026-12-13 15:17 北京「机器为什么要登记能力？不应该登记系统以及他的配置这些吗？实际哪些能跑AI不都能判断出来？」；取代原来的「私密 config.json 加 caps 能力表」）：每台机器能跑什么从 `/root/ops/machines.json` 条目推出——os（linux/windows）、arch（x86_64→x64、aarch64→arm64）、labels、可选 tools（AI 只读查到装了什么就填）；本机条目按 labels 含本机编译机标签找，清单读不到或没有本机条目时按本机实测（platform.system/machine），调度不停；桥机器按清单里同名 kind prod/dev、os windows 条目推出，没有条目按 windows、x64。内存、磁盘、负载够不够照旧实时判断（A1 mem_per_heavy_gb、生产机 80%），清单写了 mem_per_heavy / mem_reserve 优先，设定只作默认。
2. **任务需求**：runs-on 里的机器标签按 `label_needs` 映射成需求（只为老写法，默认写在代码里：goxf-server→linux+x64（保守按必须 x86，待用户拍板，可改成只 linux）、goxf-a1→linux、goxf-win→windows、开发机标签→windows）；任务要的工具标签只派给清单 tools 列了它的机器；新写法 `runs-on: [self-hosted, goxf-any, linux]` 直接写需求。老 workflow 不用改就能进公共池。
3. **认领**（拉取式，不加中心）：每台调度程序每轮看所有私有库排队任务，需求 ⊆ 本机能力、且本机有空位（按负载、内存、门槛）就接，起一次性编译机，注册时带上该任务的全部标签。两台同时接到同一个任务时 GitHub 只派给一个，另一个编译机没活，下一轮由现有清理（reap / 空闲注销）收掉；每台每轮最多新开 1 个，浪费有上限。
4. **按容量派**：A1 打开 `mem_per_heavy_gb`（本 PR 先改：3G/重任务、预留 2G），配合已停的保活脚本，负载数字才真实；生产机保留 80% 门槛、低优先级。
5. **只读的不变**：取消、重跑、转公开、溢出层仍只由主服务器做（primary），A1、生产机只接活。
6. **风险顺序**：多台都空时，按 machine-pick.md 第 4 条比（风险低的先用、再比快）：用「每轮延迟 N 秒才认领」实现，风险高的机器晚一点出手。

## 不做
- 不改各项目 workflow 的步骤内容；Linux 才能跑的任务不会派给 Windows（生产机要接 Linux 任务需装 WSL2 或 Docker，另批）。
- 不动 GitHub 付费机器，不改 A1 以外机器的服务配置（部署时另列）。

## 验收条件
1. 同时排 6 个 linux 任务（测试仓库）：主服务器、A1 按空位同时开跑，不出现一台满、一台空等的情况（日志可见每个任务谁接的）。
2. 标了开发机标签、开发机离线的 Windows 任务，下一轮就由生产机接（不等 GRACE）。
3. 重复认领：故意让两台同时接一个任务，多出的编译机 5 分钟内被注销，任务只跑一次。
4. A1 负载 ≥ 核数或可用内存不足时不再开新重任务。
5. 单元测试覆盖：需求映射、能力匹配、延迟认领、容量判断；check.yml 全绿。

## 主要风险
- 双重认领多起一次性编译机：有每轮 1 个上限和清理兜底。
- A1 规则写「只派任务、只读状态、不改配置」：部署新调度到 A1 要用户批（本次用户已口头同意 A1 按负载派）。
- 老任务的机器标签映射写错会派到跑不了的机器：映射写进私密配置，先只开 goxf-server↔goxf-a1 互通，再开 Windows。

## 任务清单
- [x] A1 设定 mem_per_heavy_gb / mem_reserve_gb（bin/ci/a1/settings.json）
- [x] settings.py 读 claim_delay、机器清单路径 machines（15:17 纠正后删掉 caps 键）；caps.py 从机器清单推能力，label_needs 默认写进代码
- [x] dispatch.py classify 改成「需求 ⊆ 能力」；secondary 也按能力接
- [x] bridgerun.accepts 改用同一套匹配
- [x] 测试 tests/test_any_free.py
- [x] docs/machine-pick.md、CI.md 更新「实现」一节；CI.md、WORKFLOW ③6 的 runs-on 写法改为只写需求（用户：「工作流的规则也调整成这样」）
- [x] 重复认领兜底：没接到活的编译机 3 分钟后注销（reap.py）
- [ ] 部署（另批）：machines.json 核对 a1、main-server、prod、dev 条目的 os、arch、labels（main-server 加 labels ["goxf-server"]），可选 tools；config.json 只在要改老标签映射时加 label_needs；主服务器、A1 重启调度
- [ ] 验收 1–4 真机实测（部署后，按 docs/ci-sandbox.md 建测试仓库）
