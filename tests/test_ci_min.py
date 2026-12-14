"""最小 CI 模板离线测试：python3 tests/test_ci_min.py"""
import os, re, subprocess, sys, tempfile, textwrap
here = os.path.dirname(os.path.abspath(__file__))
yml = open(os.path.join(here, '..', 'templates', 'ci-min', 'min-check.yml'), encoding='utf-8').read()
code = textwrap.dedent(re.search(r'( *# MIN-CHECK-BEGIN\n.*?# MIN-CHECK-END)', yml, re.S).group(1))

def run(files):
    with tempfile.TemporaryDirectory() as d:
        for name, data in files.items():
            p = os.path.join(d, name); os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, 'wb').write(data)
        return subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', '-c', code], cwd=d,
                              capture_output=True, encoding='utf-8')

assert run({'README.md': b'# hi', 'a.json': b'{"x": 1}'}).returncode == 0
r = run({'big.bin': b'0' * (6 * 1024 * 1024)}); assert r.returncode == 1 and '5 MB' in r.stdout
fake = b'-----BEGIN OPENSSH ' + b'PRIVATE KEY-----\nabc'
r = run({'k.txt': fake}); assert r.returncode == 1 and 'abc' not in r.stdout
r = run({'bad.json': b'{x'}); assert r.returncode == 1 and 'JSON' in r.stdout
assert run({'node_modules/x/big.bin': b'0' * (6 * 1024 * 1024)}).returncode == 0
assert 'runs-on' in yml and 'goxf-a1' in yml
print('test_ci_min 通过')
