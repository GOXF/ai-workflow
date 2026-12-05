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
assert out[0].startswith('教训效果回查：有效 1、无效 1、未观察到 1') and '2026-12-05' in out[1], out
print('✔ lesson_effect 离线测试 4 项通过')
