#!/usr/bin/env python3
"""体检小函数离线测试：python3 tests/test_auditlib.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin'))
import auditlib as al

O = '/root/ops'
assert al.note_paths('projects/botark.md') == [O + '/projects/botark.md']
assert al.note_paths('projects/douyin-console.md、HANDOFF.md') == [O + '/projects/douyin-console.md']
assert al.note_paths('仓库 AGENTS.md；交接沿用 docs/handoff/（不用 handoff/state.md）') == []
assert al.note_paths('仓库 AGENTS.md；交接见草稿 PR #50') == []
assert al.note_paths('仓库 projects/x.md') == []                      # 前面写「仓库」的是仓库里的文件
assert al.note_paths('/root/ops/projects/a.md') == [O + '/projects/a.md']

rows = [['annals（青史）', 'GOXF/annals', '私有', 'github-pat', '…', 'projects/annals.md'],
        ['proxy-vps（代理 VPS 挑选）', 'GOXF/proxy-vps', '私有', '', '', 'projects/proxy-vps.md'],
        ['mail-workbench', 'GOXF/mail-workbench', '私有', '', '', '仓库 AGENTS.md；交接见草稿 PR #50'],
        ['gone', 'GOXF/gone', '私有', '', '', 'projects/gone.md']]
have = {O + '/projects/annals.md', O + '/projects/proxy-vps.md'}
res = al.check_notes(rows, O, exists=lambda p: p in have)
assert [r[0] for r in res] == ['ok', 'ok', 'ok', 'warn'], res          # 按最后一列找，不用显示名拼
assert res[3][1] == '项目 gone 没有私密说明 projects/gone.md', res
fs = {'machines.md': '| a | 只能 WebSSH |\n| b | 只能 WebSSH：原因 22 端口超时 · 2026-12-08 北京 |\n| c | SSH 直连 |',
      'projects/x.md': '默认用网页控制台登录\n只用 WebSSH，因为没有公网 IP'}
assert al.slow_only(fs) == [('machines.md', 1, '| a | 只能 WebSSH |'), ('projects/x.md', 1, '默认用网页控制台登录')], al.slow_only(fs)
assert al.slow_only({'m.md': 'WebSSH 只用来取钥匙'}) == []           # 讲用途的句子不算
# 初始化步骤比对（2026-12-09 加）
T = '头\n开始 <服务器地址> 端口 22\n\n  B. 用 <WebSSH 地址>\n结束。'
assert al.init_drift(T, 'x\n开始 srv-a 端口 22\nB. 用 https://w\n结束。\n', '开始', '结束。') == []
assert al.init_drift(T, '开始 srv-a 端口 2222\nB. 用 https://w\n结束。', '开始', '结束。') == ['开始 <服务器地址> 端口 22']
assert al.init_drift(T, '没有段落', '开始', '结束。') is None
print('✔ auditlib 离线测试 13 项通过')
