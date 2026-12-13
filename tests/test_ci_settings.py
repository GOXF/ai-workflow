"""bin/ci/settings.py 离线测试：python3 tests/test_ci_settings.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin', 'ci'))
import settings

# 什么都不设：与主服务器原值完全一致
s = settings.load(env={}, cpus=8, machine='x86_64')
assert (s['label'], s['max_total'], s['max_heavy'], s['config'], s['token_file'], s['name_prefix'], s['role'], s['arch']) == \
    ('goxf-server', 3, 1, '/data/ci/config.json', '/root/keys/github-pat.txt', 'server', 'primary', 'x64'), s
assert s['peer_labels'] == {'goxf-a1'}
# 东京 A1：设定文件 + auto 按核数算；ARM 选 arm64
f = tempfile.mktemp()
json.dump({'label': 'goxf-a1', 'max_heavy': 'auto', 'max_total': 'auto', 'role': 'secondary', 'name_prefix': 'a1'}, open(f, 'w'))
s = settings.load(env={'GOXF_CI_SETTINGS': f}, cpus=3, machine='aarch64')
assert (s['label'], s['max_heavy'], s['max_total'], s['arch'], s['role']) == ('goxf-a1', 2, 4, 'arm64', 'secondary'), s
assert s['peer_labels'] == {'goxf-server'}
assert settings.load(env={'GOXF_CI_SETTINGS': f}, cpus=4, machine='aarch64')['max_heavy'] == 3   # 升到 4 核
assert settings.load(env={'GOXF_CI_SETTINGS': f}, cpus=1, machine='aarch64')['max_heavy'] == 1   # 至少 1
# 环境变量优先于文件
assert settings.load(env={'GOXF_CI_SETTINGS': f, 'GOXF_CI_MAX_HEAVY': '1'}, cpus=3)['max_heavy'] == 1
assert settings.load(env={'GOXF_CI_ARCH': 'x64'}, machine='aarch64')['arch'] == 'x64'
try: settings.load(env={'GOXF_CI_ROLE': 'x'}); assert False
except ValueError: pass
os.remove(f)
print('test_ci_settings 通过')
assert settings.load(env={})['runner_env'] == {} and settings.load(env={})['alerts'] == '/root/ops/ALERTS.md'
f = tempfile.mktemp(); json.dump({'runner_env': {'CARGO_HOME': '/x'}}, open(f, 'w'))
assert settings.load(env={'GOXF_CI_SETTINGS': f})['runner_env'] == {'CARGO_HOME': '/x'}; os.remove(f)
print('test_ci_settings runner_env 通过')
s = settings.load(env={}, cpus=8)
assert (s['mem_per_heavy_gb'], s['mem_reserve_gb']) == (0.0, 1.0), s
s = settings.load(env={'GOXF_CI_MEM_PER_HEAVY_GB': '1.5', 'GOXF_CI_MAX_HEAVY': 'auto'}, cpus=8)
assert (s['mem_per_heavy_gb'], s['max_heavy']) == (1.5, 7), s
print('test_ci_settings 按容量派 通过')
