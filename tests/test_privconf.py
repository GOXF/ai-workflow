#!/usr/bin/env python3
"""bin/privconf.py：环境变量 > 私密配置文件 > 默认值；缺值报错指路；五个脚本不再写死私密值。"""
import json, os, re, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'bin'))

def fresh():
    import importlib, privconf
    return importlib.reload(privconf)

d = tempfile.mkdtemp(); p = os.path.join(d, 'c.json')
json.dump({'sub': {'k': 'file', 'obj': {'a': 1}}, 'kf': {'f': os.path.join(d, 'tok')}}, open(p, 'w'))
open(os.path.join(d, 'tok'), 'w').write('  secret-value\n')
os.environ['GOXF_PRIVCONF'] = p
pc = fresh()
assert pc.get('sub', 'k') == 'file'
assert pc.get('sub', 'obj') == {'a': 1}
assert pc.get('sub', 'none', 'dflt') == 'dflt'
assert pc.read_file('kf', 'f') == 'secret-value'
os.environ['GOXF_SUB_K'] = 'env'; assert pc.get('sub', 'k') == 'env'
os.environ['GOXF_SUB_OBJ'] = '{"b": 2}'; assert pc.get('sub', 'obj') == {'b': 2}
os.environ['GOXF_SUB-X_Y'.upper().replace('-', '_')] = 'dash'; assert pc.get('sub-x', 'y') == 'dash'
try:
    pc.get('sub', 'missing'); raise AssertionError('should exit')
except SystemExit as e:
    assert 'GOXF_SUB_MISSING' in str(e) and p in str(e)
os.environ['GOXF_PRIVCONF'] = os.path.join(d, 'nope.json'); pc = fresh()
assert pc.get('a', 'b', 3) == 3
del os.environ['GOXF_PRIVCONF']; os.environ['AIW_OPS'] = d; pc = fresh()
assert pc.path() == os.path.join(d, 'projects', 'scripts-private.json')
# 五个脚本：不写死 IP、sslip 域名、/root/keys、密码库条目名，都经 privconf 取
bad = re.compile(r'(\d{1,3}\.){3}\d{1,3}|sslip\.io|/root/keys|backup\.selfhost|botord|新加坡|D:\\\\')
for f in ('devbridge.py', 'winbridge.py', 'sg-mcp.py', 'selfhost-backup.py', 'subgen'):
    src = open(os.path.join(ROOT, 'bin', f), encoding='utf-8').read()
    assert 'privconf' in src, f
    hits = [l for l in src.splitlines() if bad.search(l)]
    assert not hits, (f, hits[:3])
    compile(src, f, 'exec')
json.load(open(os.path.join(ROOT, 'bin', 'privconf.example.json'), encoding='utf-8'))
# subgen 认旧说明行：路径改了也替换，不留重复块头
try:
    import yaml  # noqa: F401
except ImportError:
    print('test_privconf: ok（无 PyYAML，跳过 subgen 实跑）'); sys.exit(0)
env = dict(os.environ, GOXF_PRIVCONF=os.path.join(d, 'sg.json'))
sub = os.path.join(d, 'sub', 'k'); os.makedirs(sub)
json.dump({'subgen': {'devices': os.path.join(d, 'dev.json'), 'inventory': os.path.join(d, 'inv.json'),
                      'config': os.path.join(d, 'sgc.json'), 'subroot': os.path.join(d, 'sub'), 'self_path': '/x/subgen'}},
          open(env['GOXF_PRIVCONF'], 'w'))
json.dump({'devices': [{'id': 'a', 'ip': '192.0.2.10'}]}, open(os.path.join(d, 'dev.json'), 'w'))
json.dump({'retired_ips': []}, open(os.path.join(d, 'inv.json'), 'w'))
y = os.path.join(sub, 'c.yaml')
open(y, 'w').write("proxies: []\nproxy-groups: []\nrules:\n# subgen 生成：旧说明行（旧路径）\n- IP-CIDR,192.0.2.9/32,DIRECT,no-resolve\n# subgen 结束\n- MATCH,DIRECT\n")
r = subprocess.run([sys.executable, os.path.join(ROOT, 'bin', 'subgen'), '--write', '--stamp', '1', '--backup-dir', os.path.join(d, 'bak')],
                   env=env, capture_output=True, text=True)
assert r.returncode == 0, r.stdout + r.stderr
out = open(y).read()
assert out.count('# subgen 生成：') == 1 and '192.0.2.10/32' in out and '192.0.2.9/' not in out and '/x/subgen' in out, out
# subgen.relay：订阅在别的机器上，经中转 files 读、put 整份写（2026-12-29）
fake = os.path.join(d, 'relay.py'); putlog = os.path.join(d, 'put.json')
open(fake, 'w').write('''import json, sys
txt = "proxies: []\\nproxy-groups: []\\nrules:\\n- IP-CIDR,192.0.2.9/32,DIRECT,no-resolve\\n- MATCH,DIRECT\\n"
if sys.argv[1] == 'files':
    print(json.dumps({'ok': True, 'rev': 7, 'source': 'S', 'files': [{'file': 'r', 'ext': '.yml', 'text': txt}]}))
else:
    open(%r, 'w').write(sys.stdin.read()); print(json.dumps({'ok': True, 'source': 'S', 'detail': 'done', 'backup': 'b1'}))
''' % putlog)
json.dump({'subgen': {'devices': os.path.join(d, 'dev.json'), 'inventory': os.path.join(d, 'inv.json'),
                      'config': os.path.join(d, 'sgc.json'), 'relay': [sys.executable, fake], 'self_path': '/x/subgen'}},
          open(env['GOXF_PRIVCONF'], 'w'))
sg = [sys.executable, os.path.join(ROOT, 'bin', 'subgen')]
r = subprocess.run(sg, env=env, capture_output=True, text=True)
assert r.returncode == 1 and 'r.yml' in r.stdout and not os.path.exists(putlog), r.stdout + r.stderr
r = subprocess.run(sg + ['--write', '--stamp', '1'], env=env, capture_output=True, text=True)
assert r.returncode == 0 and 'b1' in r.stdout, r.stdout + r.stderr
put = json.load(open(putlog))
assert put['rev'] == 7 and list(put['files']) == ['r'] and '192.0.2.10/32' in put['files']['r'] and '192.0.2.9/' not in put['files']['r'], put
print('test_privconf: ok')
