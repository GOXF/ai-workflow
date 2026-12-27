"""privappend / outbox-pull / lesson-add 正本副本离线测试：python3 tests/test_privappend.py"""
import contextlib, importlib.util, io, json, os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(here, '..', 'bin')
sys.path.insert(0, B)
os.environ.pop('AIW_CANONICAL', None); os.environ.pop('LESSONS_FILE', None)
import privappend as pa


def load(name, file):
    s = importlib.util.spec_from_file_location(name, os.path.join(B, file))
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


main = tempfile.mkdtemp(); rep = tempfile.mkdtemp()
open(os.path.join(rep, 'README-正本在X.md'), 'w').write('标记')
assert pa.is_canonical(main) and not pa.is_canonical(rep)
L1 = '- [ ] 2026-12-27 18:30 北京 · T/acc · 踩坑 · 现象 · 原因 · 情形 · 中：一次 · 不升格'
L1b = '- [ ] 2026-12-27 18:41 北京 · T/acc · 踩坑 · 现象 · 原因 · 情形 · 中：一次 · 不升格'   # 同一条换个时间
L2 = '- [ ] 2026-12-27 18:31 北京 · T/acc · 纠正 · 另一条 · 原因 · 情形 · 高：复现 · 不升格'

# 正本：追加、去重（忽略日期）、补换行
open(os.path.join(main, 'LESSONS.md'), 'w').write('- [ ] 旧条目没换行')
assert pa.append('LESSONS.md', L1, main) == ('added', os.path.join(main, 'LESSONS.md'))
assert pa.append('LESSONS.md', L1b, main)[0] == 'dup'
assert open(os.path.join(main, 'LESSONS.md')).read() == '- [ ] 旧条目没换行\n' + L1 + '\n'
# 副本：不碰本机 LESSONS.md，进 outbox，同样去重
open(os.path.join(rep, 'LESSONS.md'), 'w').write('占位\n')
assert pa.append('LESSONS.md', L1, rep)[0] == 'queued'
assert pa.append('LESSONS.md', L1, rep)[0] == 'queued-dup'
assert pa.append('LESSONS.md', L2, rep)[0] == 'queued'
assert pa.append('ALERTS.md', '- 2026-12-27 18:32 北京 · 提醒一条', rep)[0] == 'queued'
assert open(os.path.join(rep, 'LESSONS.md')).read() == '占位\n'
try:
    pa.append('local.md', 'x', main); raise SystemExit('应拒绝')
except ValueError:
    pass
# AIW_CANONICAL 覆盖标记
os.environ['AIW_CANONICAL'] = '1'; assert pa.is_canonical(rep); os.environ.pop('AIW_CANONICAL')

# outbox-pull：远端换成本机子进程跑同一份 privappend.py（等价于 ssh 送 stdin）
op = load('outbox_pull', 'outbox-pull.py')
def fake_remote(h, *args, timeout=60):
    r = subprocess.run([sys.executable, '-', *args], input=open(op.SRC).read(), capture_output=True, text=True, timeout=timeout)
    assert r.returncode == 0, r.stderr
    return r.stdout
op.remote = fake_remote
hosts = os.path.join(tempfile.mkdtemp(), 'h.json')
json.dump([{'name': 'rep', 'ssh': 'u@h', 'ops': rep}], open(hosts, 'w'))
os.environ.update(AIW_OPS=main, OUTBOX_HOSTS=hosts, OUTBOX_LOCK=os.path.join(main, '.lock'))
L3 = '- [ ] 2026-12-27 18:33 北京 · Old/acc · 踩坑 · 老 AI 直接 echo 追加 · y · z · 低：猜 · 不升格'
open(os.path.join(rep, 'LESSONS.md'), 'a').write(L3 + '\n')                 # 老 AI 在副本机直接追加
out = io.StringIO()
with contextlib.redirect_stdout(out):
    assert op.main([]) == 0
assert 'LESSONS.md 3 行，新增 2' in out.getvalue(), out.getvalue()      # L1 正本已有，进 L2、L3
assert open(os.path.join(main, 'LESSONS.md')).read().splitlines()[1:] == [L1, L2, L3]
assert open(os.path.join(rep, 'LESSONS.md')).read() == '占位\n'                # 占位留下
try:
    pa.take(main); raise AssertionError('正本机 take 应拒绝')
except SystemExit:
    pass
assert open(os.path.join(main, 'ALERTS.md')).read() == '- 2026-12-27 18:32 北京 · 提醒一条\n'
assert os.listdir(os.path.join(rep, 'outbox')) == [], os.listdir(os.path.join(rep, 'outbox'))
# 再收一次：没东西，正本不变
with contextlib.redirect_stdout(io.StringIO()):
    assert op.main([]) == 0
assert len(open(os.path.join(main, 'LESSONS.md')).read().splitlines()) == 4
# 没 ack 的下次再交：take 后不 ack，再 take 仍拿到
pa.append('LESSONS.md', L1, rep); t1 = pa.take(rep); t2 = pa.take(rep)
assert t1['files']['LESSONS.md'] == [L1] and t2['files']['LESSONS.md'] == [L1]
pa.ack(t2['stamp'], rep); assert pa.take(rep)['files'] == {}
# 副本机上跑 outbox-pull 拒绝
os.environ['AIW_OPS'] = rep
with contextlib.redirect_stdout(io.StringIO()):
    assert op.main([]) == 2

# lesson-add 不设 LESSONS_FILE：副本机进 outbox
la = load('lesson_add', 'lesson-add.py')
args = ['--who', 'T/acc', '--kind', '踩坑', '--what', '第三条', '--why', 'y', '--when', 'z', '--sure', '低：猜', '--suggest', '不升格']
out = io.StringIO()
with contextlib.redirect_stdout(out):
    assert la.main(args) == 0
assert '本机不是正本机' in out.getvalue() and '第三条' in open(os.path.join(rep, 'outbox', 'LESSONS.md')).read()
os.environ['AIW_OPS'] = main
la.DEFAULT = os.path.join(main, 'LESSONS.md')
with contextlib.redirect_stdout(io.StringIO()):
    assert la.main(args) == 0 and la.main(args) == 0
assert open(os.path.join(main, 'LESSONS.md')).read().count('第三条') == 1
print('✔ privappend / outbox-pull 离线测试通过')
