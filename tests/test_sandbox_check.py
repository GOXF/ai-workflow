"""sandbox-check 离线测试（假 /proc）：python3 tests/test_sandbox_check.py"""
import contextlib, importlib.machinery, importlib.util, io, os, tempfile
here = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(here, '..', 'bin', 'hark', 'sandbox-check')
loader = importlib.machinery.SourceFileLoader('sandbox_check', path)
sc = importlib.util.module_from_spec(importlib.util.spec_from_loader('sandbox_check', loader)); loader.exec_module(sc)

proc = tempfile.mkdtemp(); tmp = tempfile.mkdtemp()
open(os.path.join(proc, 'meminfo'), 'w').write('MemTotal: 8000000 kB\nMemAvailable: 4194304 kB\n')
def mk(pid, comm, ppid, cmdline='secret-token-in-cmdline'):
    d = os.path.join(proc, str(pid)); os.makedirs(d)
    open(os.path.join(d, 'comm'), 'w').write(comm + '\n')
    open(os.path.join(d, 'stat'), 'w').write('%d (%s) S %d 0 0' % (pid, comm, ppid))
    open(os.path.join(d, 'statm'), 'w').write('1000 25600 0 0 0 0 0')
    open(os.path.join(d, 'cmdline'), 'w').write(cmdline)
mk(10, 'bash', 1); mk(11, 'python3', 10); mk(20, 'node', 1); mk(21, 'sleep', 1); mk(22, 'node', 11)

assert sc.avail_mb(proc) == 4096
assert sc.ancestors(proc, 11) == {11, 10, 1}
hv = sc.heavy(proc, sc.ancestors(proc, 11))
assert [(p, c) for p, c, _ in hv] == [(20, 'node'), (22, 'node')], hv

def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = sc.main(argv + ['--tmp', tmp], proc=proc)
    return rc, out.getvalue()
# 有 2 个重活在跑，默认 --max-heavy 0 → 1
rc, out = run([])
assert rc == 1 and '已有重活在跑' in out and 'secret-token' not in out, out
rc, out = run(['--max-heavy', '2', '--min-avail-mb', '1024'])
assert rc == 0 and '✔ 可以开跑' in out, out
rc, out = run(['--max-heavy', '2', '--min-avail-mb', '5000'])
assert rc == 1 and '可用内存不足' in out
open(os.path.join(tmp, 'big'), 'wb').write(b'x' * (3 * 1024 * 1024))
rc, out = run(['--max-heavy', '2', '--min-avail-mb', '1024', '--max-tmp-mb', '1'])
assert rc == 1 and '/tmp 占用过高' in out, out
assert sc.dir_mb(os.path.join(tmp, 'missing')) is None
with contextlib.redirect_stdout(io.StringIO()) as captured:
    assert sc.main(['--tmp', os.path.join(tmp, 'missing'), '--max-heavy', '2'], proc=proc) == 1
assert '容量未知' in captured.getvalue()
print('✔ sandbox-check 离线测试通过')
