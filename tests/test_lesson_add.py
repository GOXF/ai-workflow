"""lesson-add 离线测试：python3 tests/test_lesson_add.py"""
import contextlib, datetime, importlib.util, io, os, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('lesson_add', os.path.join(here, '..', 'bin', 'lesson-add.py'))
la = importlib.util.module_from_spec(spec); spec.loader.exec_module(la)

ARGS = ['--who', 'Hark/acc', '--kind', '踩坑', '--what', '现象\n两行', '--why', '原因 · 带分隔符',
        '--when', '沙箱里跑重活', '--sure', '中：只见一次', '--suggest', 'onboarding【Hark】沙箱资源',
        '--date', '2026-12-07 11:30']
def run(argv, env_path):
    os.environ['LESSONS_FILE'] = env_path
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = la.main(argv)
    return rc, out.getvalue()

d = tempfile.mkdtemp(); f = os.path.join(d, 'LESSONS.md')
open(f, 'w', encoding='utf-8').write('- [ ] 旧条目没换行')
want = '- [ ] 2026-12-07 11:30 北京 · Hark/acc · 踩坑 · 现象 两行 · 原因，带分隔符 · 沙箱里跑重活 · 中：只见一次 · onboarding【Hark】沙箱资源'
# dry-run 不写
rc, out = run(ARGS + ['--dry-run'], f)
assert rc == 0 and want in out, out
assert open(f, encoding='utf-8').read() == '- [ ] 旧条目没换行'
# 真写：补换行、一条一行、8 栏
rc, out = run(ARGS, f)
lines = open(f, encoding='utf-8').read().split('\n')
assert rc == 0 and lines == ['- [ ] 旧条目没换行', want, ''], lines
assert len(lines[1][len('- [ ] '):].split(' · ')) == 8
# 新文件也能写
g = os.path.join(d, 'new.md'); rc, _ = run(ARGS, g)
assert rc == 0 and open(g, encoding='utf-8').read() == want + '\n'
# 校验：kind、把握、空栏
for bad in (['--kind', '其他'], ['--sure', '大概吧'], ['--what', '  ']):
    a = list(ARGS); i = a.index(bad[0]); a[i + 1] = bad[1]
    rc, out = run(a + ['--dry-run'], f)
    assert rc == 2 and '✖' in out, (bad, out)
# 默认日期是北京时间
ns = la.argparse.Namespace(**{k: v for k, v in zip(['who','kind','what','why','when','sure','suggest'],
     ['a/b','纠正','x','y','z','高：复现','s'])}, date=None)
t = datetime.datetime(2026, 12, 6, 20, 5, tzinfo=datetime.timezone.utc).astimezone(la.BJ)
assert la.build(ns, now=t).startswith('- [ ] 2026-12-07 04:05 北京 · a/b · 纠正')
print('✔ lesson-add 离线测试通过')
