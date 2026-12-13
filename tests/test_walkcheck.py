import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin', 'ci'))
import walkcheck as w

GOOD = '''## 走查
- 有服务器 MCP：第 0 步①直接 A，通
- 能 SSH 直连：B，通
- SSH 被代理堵：④判出不了，走 C，请用户加 MCP
- 只有浏览器：C，通
- 只能聊天：告诉用户加 MCP
## 进度与交接
'''
assert w.check(['bin/x.py'], '')[0]
assert not w.check(['AGENTS.md'], '')[0]
assert not w.check(['skills/a/SKILL.md'], '## 走查\n- MCP 通\n')[0]
assert w.check(['templates/OPENING.md'], GOOD)[0]
assert w.check(['docs/x/AGENTS.md'], GOOD)[0]
assert not w.check(['CLAUDE.md'], '不涉及走查：只改错别字')[0]
assert not w.check(['WORKFLOW.md'], GOOD.replace('- 只能聊天：告诉用户加 MCP\n', ''))[0]
for f in ('skills.md', 'lessons/README.md', 'docs/memory.md'):
    assert not w.check([f], '不涉及走查：无影响')[0]
    assert not w.check([f], '## 走查\nMCP、能 SSH、代理、浏览器、聊天：通')[0]
    assert w.check([f], GOOD)[0]
print('test_walkcheck U06 通过')
