"""keyinfo 离线测试：python3 tests/test_keyinfo.py"""
import importlib.util, os
spec = importlib.util.spec_from_file_location('ki', os.path.join(os.path.dirname(__file__), '..', 'bin', 'keyinfo.py'))
ki = importlib.util.module_from_spec(spec); spec.loader.exec_module(ki)
secret = 'ghp_' + 'A1b2C3d4' * 5
out = '\n'.join(ki.info('\n' + secret + '\n'))
assert 'ghp_' in out and '长度44' in out and secret not in out and 'A1b2' not in out
assert ki.kind('deadbeef' * 4) == 'hex'
print('ok')
