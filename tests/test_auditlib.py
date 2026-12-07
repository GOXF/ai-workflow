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
print('✔ auditlib 离线测试 8 项通过')
