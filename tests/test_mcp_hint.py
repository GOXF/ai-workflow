"""规则服务开工提醒离线测试：python3 tests/test_mcp_hint.py（不需要 fastmcp）"""
import importlib.util, os
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('mcp_rules', os.path.join(here, '..', 'bin', 'mcp-rules.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
h = m.START_HINT
for word in ('fingerprint', 'get_rule', 'global-rules', '开工', '合并前', 'ref_search'):
    assert word in h, word
src = open(os.path.join(here, '..', 'bin', 'mcp-rules.py'), encoding='utf-8').read()
assert 'instructions=START_HINT' in src
assert len(h.encode()) < 1000
print('ok')
