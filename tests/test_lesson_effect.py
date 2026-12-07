#!/usr/bin/env python3
"""教训效果回查离线测试：python3 tests/test_lesson_effect.py"""
import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin'))
import lesson_effect as le

arch = '''# 归档
## 2026-12-01 处理
- [x] 2026-11-30 · Hark · 提交带进大文件 · → 规则：GLOBAL-RULES 五「提交后自查」，取代「提交前看 diff」
- [x] 2026-11-30 · Hark · 沙箱 OOM · → 规则：onboarding Hark 小节沙箱资源（重活只跑一个）；代码：x.py
## 2026-12-10 处理
- [x] 2026-12-09 · Hark · 界面没加载技能 · → 规则：WORKFLOW ③3 任何界面稿先加载设计技能
- [x] 2026-12-09 · 项目 · 转项目待办 · → 转项目待办
'''
rs = le.rules(arch)
assert [(d, k) for d, _, k in rs] == [('2026-12-01', ('GLOBAL-RULES', ['提交后自查'])),
                                      ('2026-12-01', ('onboarding', ['沙箱资源'])),
                                      ('2026-12-10', ('WORKFLOW', ['③3']))], rs
later = le.later([
    '- [ ] 2026-12-05 北京 · Hark · 踩坑 · 反例：GLOBAL-RULES 五「提交后自查」钩子在推送时又改文件 · …',
    '- [ ] 2026-12-01 北京 · Hark · 踩坑 · 同一天的不算 onboarding 沙箱资源',
    '- [ ] 2026-12-11 北京 · Hark · 踩坑 · 与规则无关的事',
    '不是条目的行 GLOBAL-RULES 提交后自查'])
res = le.judge(rs, later, datetime.date(2026, 12, 20))
assert [r[0] for r in res] == ['无效', '有效', '未观察到'], res   # 再现→无效；满 14 天无再现→有效；不满→未观察到
assert '取代' not in str(rs[0][2])                                  # 「取代「旧说法」」不当节名
out = le.report(res)
assert out[0].startswith('教训效果回查：有效 1、无效 1、已修订 0、未观察到 1') and '2026-12-05' in out[1], out

# 节名取整段，不只取第一个词：「GitHub 401」不该把只提「GitHub 403」的教训算同类
assert le.key('onboarding Hark 小节 GitHub 401') == ('onboarding', ['GitHub 401'])
assert le.key('onboarding Hark 小节停 dev 服务')[1] == ['停 dev 服务']
assert le.key('GLOBAL-RULES 五 git show --stat 与 push 分两条命令')[1] == ['五 git']   # 单字节号带下一个词
assert le.key('GLOBAL-RULES 三、安全（读凭据文件远端解析）')[1] == ['三、安全']

# 同节多次升格合一 + 命中的教训本身修订了同一节 → 已修订，从修订日重新计时
arch2 = '''## 2026-12-04 处理
- [x] a · → 规则：onboarding Hark 小节 GitHub 401
- [x] b · → 规则：onboarding Hark 小节沙箱资源
## 2026-12-05 处理
- [x] c · → 规则：onboarding Hark「GitHub 401」（所有 git 带凭据）
- [x] d · → 规则：onboarding 沙箱资源（工具链放 /workspace）
- [x] e · → 规则：onboarding 沙箱资源（TMPDIR 放 /workspace）
'''
later2 = le.later([
    '- [x] 2026-12-05 北京 · 踩坑 · git 不带凭据 · 建议 onboarding GitHub 401 · → 处理 2026-12-05：→ 规则：onboarding Hark「GitHub 401」',
    '- [~] 2026-12-06 北京 · 踩坑 · 给上游开 Issue 403 · → 处理 2026-12-06：已被 onboarding「GitHub 返回 403 或 404」覆盖',
    '- [~] 2026-12-06 北京 · 踩坑 · /tmp 吃内存 OOM · → 处理 2026-12-06：onboarding Hark「沙箱资源」补「/tmp 也吃内存」',
])
res2 = le.judge(le.rules(arch2), later2, datetime.date(2026, 12, 7))
assert [(r[0], r[1], r[4], r[5]) for r in res2] == [('已修订', '2026-12-04', '2026-12-05', 2),
                                                    ('已修订', '2026-12-04', '2026-12-06', 3)], res2
out2 = le.report(res2)
assert out2[0].startswith('教训效果回查：有效 0、无效 0、已修订 2、未观察到 0') and len(out2) == 3, out2
assert '含同节 3 次升格' in out2[2] and '2026-12-06 修订' in out2[2], out2
# 修订后又有不是修订的同类 → 仍算无效；修订后满 14 天无再现 → 有效
later3 = later2 + le.later(['- [ ] 2026-12-08 北京 · 踩坑 · onboarding 沙箱资源 又 OOM'])
assert [r[0] for r in le.judge(le.rules(arch2), later3, datetime.date(2026, 12, 9))] == ['已修订', '无效']
assert [r[0] for r in le.judge(le.rules(arch2), later2, datetime.date(2026, 12, 25))] == ['有效', '有效']
print('✔ lesson_effect 离线测试 12 项通过')
