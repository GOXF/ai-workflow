"""merge.py --reread 离线测试：python3 tests/test_merge_reread.py"""
import importlib.util, os
spec = importlib.util.spec_from_file_location('mg', os.path.join(os.path.dirname(__file__), '..', 'bin', 'merge.py'))
mg = importlib.util.module_from_spec(spec); spec.loader.exec_module(mg)
now = 1_800_000_000
assert mg.reread_ok(False, None, now) == (True, '')
assert mg.reread_ok(False, (now - 25 * 3600, 'x'), now) == (True, '')
ok, msg = mg.reread_ok(False, (now - 3600, '教训批'), now)
assert not ok and '--reread' in msg and '教训批' in msg
ok, msg = mg.reread_ok(True, (now - 3600, '教训批'), now)
assert ok and '已声明重读' in msg
assert mg.rules_last_change('/nonexistent/GLOBAL-RULES.md') is None
print('ok')
