"""merge-check 离线测试（假 GitHub）：python3 tests/test_merge_check.py"""
import importlib.util, os, re
spec = importlib.util.spec_from_file_location('mc', os.path.join(os.path.dirname(__file__), '..', 'bin', 'merge-check.py'))
mc = importlib.util.module_from_spec(spec); spec.loader.exec_module(mc)

mc.policy = lambda repo: {"pull_request": ["check.yml"], "push": ["check.yml"]}
files = {}
def fake(prs, runs, contains, main_after, commit_prs, mb='c'*39+'0', train_sha='b'*39+'1'):
    if not main_after:
        mb = '0'*40
    def gh(p):
        if '/files?' in p:
            rows = files.get(re.search(r'pulls/(\d+)', p).group(1), [])
            offset = (int(p.split('&page=')[1]) - 1) * 100
            return rows[offset:offset+100]
        if m := re.match(r'/repos/r/pulls/(\d+)$', p): return dict(prs[m.group(1)], number=int(m.group(1)))
        if m := re.search(r'head_sha=(\w+)', p):
            sha = m.group(1)
            key = 'main' if sha == '0'*40 else sha
            event = 'pull_request' if 'event=pull_request' in p else 'push'
            number = next((int(n) for n, v in prs.items() if v['head']['sha'] == sha), 1)
            return {'total_count': len(runs.get(key, [])), 'workflow_runs': [dict(r, id=1, path='.github/workflows/check.yml', run_number=1,
                run_attempt=1, head_sha=sha, event=event, head_branch='train/x' if sha == train_sha else 'main',
                pull_requests=[dict(number=number, head=dict(sha=sha), base=dict(sha='0'*40))]) for r in runs.get(key, [])]}
        if p.endswith('/branches/main'): return {'commit': {'sha': '0'*40}}
        if '/branches/' in p: return {'commit': {'sha': train_sha}}
        if m := re.match(r'/repos/r/compare/(\w+)\.\.\.(\w+)$', p):
            a, b = m.groups()
            if a == '0'*40 and b == train_sha: return {'merge_base_commit': {'sha': mb}}
            if a == mb and b == '0'*40:
                return {'total_commits': len(main_after), 'commits': [{'sha': s} for s in main_after]}
            return {'status': 'ahead' if a in contains else 'diverged'}
        if m := re.match(r'/repos/r/commits/(\w+)/pulls', p): return commit_prs.get(m.group(1), [])
        raise AssertionError(p)
    return gh

G = [{'name': 'check', 'status': 'completed', 'conclusion': 'success'}]
R = [{'name': 'check', 'status': 'completed', 'conclusion': 'failure'}]
def pr(h, title='x'):
    return dict(state='open', changed_files=0, draft=False, mergeable=True, title=title,
                body='负责：Hark/tester · 预计 2026-12-06 14:00 北京', head=dict(sha=h),
                base=dict(ref='main', sha='0'*40, repo=dict(full_name='r')))
prs = {'1': pr('a'*39+'1'), '2': pr('a'*39+'2'), '3': pr('a'*39+'3', '修主线 x')}

# 打包绿、第一个还没合：放行
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': G, 'a'*39+'2': G, 'main': G}, {'a'*39+'1', 'a'*39+'2'}, [], {})
assert mc.check(gh, 'r', '1', 'train/x')[0] == []
# 第一个已合（主线多了 C1，属于本批）：第二个仍放行——旧写法「基于当前主线」会在这里拦
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': G, 'a'*39+'2': G, 'main': G}, {'a'*39+'1', 'a'*39+'2'}, ['0'*40], {'0'*40: [{'head': {'sha': 'a'*39+'1'}}]})
assert mc.check(gh, 'r', '2', 'train/x')[0] == []
# 比较结果截断或打包分支在核验中变更，连只读建议也不能报绿。
def incomplete(p):
    result = gh(p)
    if isinstance(result, dict) and 'commits' in result:
        result['total_commits'] += 1
    return result
assert mc.check(incomplete, 'r', '2', 'train/x')[0]
def moved(p):
    reads.append(p)
    if '/branches/train' in p and reads.count(p) > 1:
        return {'commit': {'sha': 'e'*40}}
    return gh(p)
reads = []
assert mc.check(moved, 'r', '2', 'train/x')[0]
# 打包绿不能代替单个 PR 的红灯
mixed = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': R, 'main': G}, {'a'*39+'1'}, [], {})
assert mc.check(mixed, 'r', '1', 'train/x')[0]
# 主线进了本批以外的提交：拦
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': G, 'a'*39+'2': G, 'main': G}, {'a'*39+'1', 'a'*39+'2'}, ['0'*40], {'0'*40: [{'head': {'sha': 'a'*39+'9'}}]})
assert any('本批以外' in w for w in mc.check(gh, 'r', '2', 'train/x')[0])
# 打包红：拦
gh = fake(prs, {'b'*39+'1': R, 'c'*39+'0': G}, {'a'*39+'1', 'a'*39+'2'}, [], {})
assert mc.check(gh, 'r', '1', 'train/x')[0]
# PR 头不在打包里：拦
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': G, 'a'*39+'2': G, 'main': G}, {'a'*39+'1'}, [], {})
assert any('不在打包' in w for w in mc.check(gh, 'r', '2', 'train/x')[0])
# 开跑时主线红：拦
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': R, 'main': G, 'a'*39+'1': G},
          {'a'*39+'1'}, ['0'*40], {'0'*40: [{'head': {'sha': 'a'*39+'1'}}]})
assert any('主线' in w for w in mc.check(gh, 'r', '1', 'train/x')[0])
# 修主线的 PR 不进打包
assert any('单独合' in w for w in mc.check(fake(prs, {}, set(), [], {}), 'r', '3', 'train/x')[0])
# 不打包：老行为——主线红拦普通 PR，正文或标题不能豁免修主线
gh = fake(prs, {'a'*39+'1': G, 'a'*39+'3': G, 'main': R}, set(), [], {})
assert mc.check(gh, 'r', '1')[0] and mc.check(gh, 'r', '3')[0]
# 正文只是顺带提到「修主线」不算
p4 = pr('a'*39+'4'); p4['body'] = '说明：修主线的 PR 不进打包'; prs['4'] = p4
gh = fake(prs, {'a'*39+'4': G, 'main': R}, set(), [], {})
assert mc.check(gh, 'r', '4')[0]
p5 = pr('a'*39+'5'); p5['body'] = '负责：Hark/tester · 预计 2026-12-06 14:00 北京\nx\n修主线：lint 错\n'; prs['5'] = p5
gh = fake(prs, {'a'*39+'5': G, 'main': R}, set(), [], {})
assert mc.check(gh, 'r', '5')[0]
# 「负责」行（2026-12-06 加）：缺行或账号写组织名拦；机器人豁免
gh = fake(prs, {'a'*39+'6': G, 'main': G}, set(), [], {})
p6 = pr('a'*39+'6'); p6['body'] = '负责：Hark/GOXF'; prs['6'] = p6
assert any('负责' in w for w in mc.check(gh, 'r', '6')[0])
p6['body'] = ''; p6['user'] = {'login': 'dependabot[bot]', 'type': 'Bot'}
assert mc.check(gh, 'r', '6')[0] == []
print('merge-check 单项、批次、负责行测试通过')

# merge.py --fp：指纹不一致拒绝、一致放行、不传拒绝（2026-12-05 加）
import hashlib, sys, tempfile
spec2 = importlib.util.spec_from_file_location('mg', os.path.join(os.path.dirname(__file__), '..', 'bin', 'merge.py'))
mg = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(mg)
rf = tempfile.mktemp(); open(rf, 'wb').write('规则'.encode())
cur = hashlib.sha256('规则'.encode()).hexdigest()[:12]
assert mg.fp_ok(cur, rf)[0] and mg.fp_ok(cur.upper(), rf)[0]
assert mg.fp_ok('000000000000', rf) == (False, mg.fp_ok('000000000000', rf)[1]) and '不一致' in mg.fp_ok('000000000000', rf)[1]
assert not mg.fp_ok(None, rf)[0] and '没传 --fp' in mg.fp_ok(None, rf)[1]
print('merge --fp 测试：通过')

# 方法、实际写入与拒绝路径见 test_merge_auth.py。

# 规则类改动没写走查就拦（2026-12-11）
prs['1']['changed_files'] = 1
files['1'] = [{'filename': 'AGENTS.md', 'status': 'modified'}]
why, _ = mc.check(fake(prs, {'a'*39+'1': G, 'main': G}, [], [], {}), 'r', '1')
assert any('走查' in x for x in why), why
files['1'] = [dict(filename='renamed.txt', status='renamed', previous_filename='AGENTS.md')]
gh = fake(prs, {'a'*39+'1': G, 'main': G}, [], [], {})
assert any('走查' in x for x in mc.check(gh, 'r', '1')[0])

# 页数恰满不多取；下一页缺项、重页、改名漏原路径均不能以“没有规则改动”放行。
for size in (1, 100, 101, 3000):
    files['1'] = [dict(filename=f'file-{n}', status='modified') for n in range(size)]
    prs['1']['changed_files'] = size
    requests = []
    assert not mc.check(lambda p: requests.append(p) or gh(p), 'r', '1')[0]
    assert sum('/files?' in p for p in requests) == (size+99)//100
    files['1'].pop()
    assert mc.check(gh, 'r', '1')[0]
for count in (True, -1, 3001, None):
    prs['1']['changed_files'] = count
    assert mc.check(gh, 'r', '1')[0]
prs['1']['changed_files'] = 1
for row in (dict(filename='x', status='renamed'), dict(status='modified'), dict(filename='x'), None):
    files['1'] = [row]
    assert mc.check(gh, 'r', '1')[0]
files['1'] = []
prs['1']['changed_files'] = 0
print('test_merge_check 走查及文件分页通过')

def paged(size, fault=None):
    def fetch(p):
        page = int(p.split('&page=')[1])
        start = (page-1)*100
        rows = [dict(G[0], id=i, path='.github/workflows/check.yml', run_number=i, run_attempt=1,
                     head_sha='0'*40, event='push', head_branch='main') for i in range(start+1, min(start+100, size)+1)]
        if page == 2:
            if fault == 'duplicate': rows[0]['id'] = 1
            if fault == 'red': rows[0]['conclusion'] = 'failure'
            if fault == 'short': rows.pop()
            if fault == 'drift': return dict(total_count=size+1, workflow_runs=rows)
        assert page <= (size+99)//100, p
        return dict(total_count=size, workflow_runs=rows)
    return mc.green(fetch, 'r', '0'*40, 'push', 'main')
for size in (1, 100, 101, 999):
    assert not paged(size)
for fault in ('red', 'short', 'drift', 'duplicate'):
    assert paged(101, fault), fault
assert paged(1000)
print('test_merge_check 运行分页通过')
