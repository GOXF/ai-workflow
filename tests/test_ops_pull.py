"""ops-pull 离线测试：python3 tests/test_ops_pull.py（本地裸仓库当上游，不联网）"""
import importlib.util, os, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('ops_pull', os.path.join(here, '..', 'bin', 'ops-pull.py'))
op = importlib.util.module_from_spec(spec)

def sh(*a, cwd=None):
    subprocess.run(a, cwd=cwd, check=True, capture_output=True, env={**os.environ, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@t'})

with tempfile.TemporaryDirectory() as d:
    up, work, ops = (os.path.join(d, n) for n in ('up.git', 'work', 'ops'))
    sh('git', 'init', '-q', '--bare', '-b', 'main', up)
    sh('git', 'clone', '-q', up, work)
    open(os.path.join(work, 'CHANGELOG.md'), 'w').write('a\n'); sh('git', 'add', '.', cwd=work); sh('git', 'commit', '-qm', 'one', cwd=work); sh('git', 'push', '-q', 'origin', 'HEAD:main', cwd=work)
    sh('git', 'clone', '-q', up, ops)
    os.environ.update(AIW_OPS=ops, OPS_PULL_ALERTS=os.path.join(d, 'ALERTS.md'), OPS_PULL_STATE=os.path.join(d, 'state'))
    os.environ.pop('AIW_RULE_LEDGER', None)  # Never import a host's release ledger.
    spec.loader.exec_module(op)
    alerts = lambda: open(os.environ['OPS_PULL_ALERTS']).read() if os.path.exists(os.environ['OPS_PULL_ALERTS']) else ''
    # 1 干净：拉取成功、不提醒
    assert op.main() == 0 and alerts() == ''
    # 2 服务器直接改了已跟踪文件、上游没变：提醒一次，再跑不重复
    open(os.path.join(ops, 'CHANGELOG.md'), 'a').write('local\n')
    open(os.path.join(ops, 'private.out'), 'w').write('x')  # 没跟踪的不算
    assert op.main() == 0
    assert alerts().count('CHANGELOG.md') == 1 and 'private.out' not in alerts()
    assert op.main() == 0 and alerts().count('CHANGELOG.md') == 1
    # 3 上游也改了同一文件：拉取被拦，提醒（拦住的文件和已提醒的是同一批，不重复刷屏也不漏）
    open(os.path.join(work, 'CHANGELOG.md'), 'a').write('up\n'); sh('git', 'commit', '-qam', 'two', cwd=work); sh('git', 'push', '-q', 'origin', 'HEAD:main', cwd=work)
    assert op.main() != 0
    assert 'CHANGELOG.md' in alerts() and '拉取被本地改动挡住' in alerts()
    n = alerts().count('\n')
    assert op.main() != 0 and alerts().count('\n') == n
    # 4 还原后：拉取成功、状态清掉、再改会再提醒
    sh('git', 'checkout', '--', 'CHANGELOG.md', cwd=ops)
    assert op.main() == 0 and not os.path.exists(os.environ['OPS_PULL_STATE'])
    print('ok')

    # A failed status is not a clean tree. A local edit can also arrive during the pull.
    import sys
    from types import SimpleNamespace
    from unittest.mock import patch
    deliveries = []
    hook = SimpleNamespace(after_pull=lambda: deliveries.append("received"))
    clean = subprocess.CompletedProcess([], 0, "", "")
    changed = subprocess.CompletedProcess([], 0, " M WORKFLOW.md\n", "")
    unknown = subprocess.CompletedProcess([], 3, "", "status unavailable\n")
    with patch.dict(sys.modules, {"runnorm.pull": hook}), patch.dict(os.environ, AIW_RULE_LEDGER="unused"):
        for before, after in ((unknown, clean), (clean, unknown), (clean, changed), (changed, clean), (clean, clean)):
            deliveries.clear()
            with patch.object(op, "git", side_effect=[before, clean, after]) as calls:
                code = op.main()
            assert bool(code) == (unknown in (before, after))
            assert deliveries == (["received"] if before == after == clean else [])
            if before == unknown:
                assert calls.call_count == 1
            if before == clean:
                assert [c.args[0] for c in calls.call_args_list] == ["status", "pull", "status"]
    print("W04: status before and after pull, dirty or unknown never delivers")
