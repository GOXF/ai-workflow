"""merge.py --auth 离线测试：python3 tests/test_merge_auth.py"""
import importlib.util, os
spec = importlib.util.spec_from_file_location('mg', os.path.join(os.path.dirname(__file__), '..', 'bin', 'merge.py'))
mg = importlib.util.module_from_spec(spec); spec.loader.exec_module(mg)
assert not mg.auth_ok(None)[0]
assert not mg.auth_ok('  ')[0]
ok, msg = mg.auth_ok('好 2026-12-13 13:00')
assert not ok and '合并' in msg
ok, msg = mg.auth_ok('合并 #5 2026-12-13 13:00')
assert ok and '#5' in msg
print('ok')
