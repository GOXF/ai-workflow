#!/usr/bin/env python3
"""二开同步体检纯函数离线测试：python3 tests/test_forksync.py"""
import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin'))
import forksync as fs

NOW = datetime.datetime(2026, 12, 8, 4, 0, tzinfo=datetime.timezone.utc)
n = 0
def ok(cond, msg=''):
    global n
    assert cond, msg
    n += 1

# pick_repos：只要 owner 的、跳过归档、按名排序
repos = [{'full_name': 'GOXF/b', 'owner': {'login': 'GOXF'}, 'fork': True},
         {'full_name': 'other/x', 'owner': {'login': 'other'}, 'fork': True},
         {'full_name': 'GOXF/a', 'owner': {'login': 'goxf'}, 'fork': False},
         {'full_name': 'GOXF/old', 'owner': {'login': 'GOXF'}, 'fork': True, 'archived': True}]
ok(fs.pick_repos(repos) == [('GOXF/a', False), ('GOXF/b', True)], fs.pick_repos(repos))
ok(fs.pick_repos(None) == [])

# ledger_upstream：台账首段写上游；占位符不算
ok(fs.ledger_upstream('本仓库 fork 自 pingdotgg/t3code（上游分支 main）。') == ('pingdotgg/t3code', 'main'))
ok(fs.ledger_upstream('fork 自 `a/b-c.d`，上游分支 dev') == ('a/b-c.d', 'dev'))
ok(fs.ledger_upstream('本仓库 fork 自 <上游 owner/name>（上游分支 <main>）') == (None, None))
ok(fs.ledger_upstream('不跟上游：模板起步') == (None, None))

def levels(r): return [x[0] for x in r]
recent = '2026-12-07T00:00:00Z'
old = '2026-11-20T00:00:00Z'
# 有工作流且 active、main 不落后、有台账 → ok
r = fs.judge('GOXF/a', has_ledger=True, has_workflow=True, wf_state='active', main_behind=0, default_ahead=3, now=NOW)
ok(levels(r) == ['ok'], r)
# 工作流被停用
r = fs.judge('GOXF/a', has_ledger=True, has_workflow=True, wf_state='disabled_inactivity', main_behind=0, now=NOW)
ok(levels(r) == ['warn'] and '同步被停用' in r[0][1], r)
# main 落后、上游最新提交超 7 天 → 警告；只超 1 天 → 不警告（可能只是还没到下一轮）
r = fs.judge('GOXF/a', has_ledger=True, has_workflow=True, wf_state='active', main_behind=5, upstream_date=old, now=NOW)
ok(levels(r) == ['warn'] and '同步没跟上' in r[0][1] and '18 天' in r[0][1], r)
r = fs.judge('GOXF/a', has_ledger=True, has_workflow=True, wf_state='active', main_behind=5, upstream_date=recent, now=NOW)
ok(levels(r) == ['ok'], r)
# 没工作流时不查落后
r = fs.judge('GOXF/a', has_ledger=True, has_workflow=False, main_behind=5, upstream_date=old, now=NOW)
ok(levels(r) == ['ok'], r)
# 二开无台账
r = fs.judge('GOXF/a', has_ledger=False, has_workflow=False, default_ahead=12, upstream='u/a@main', now=NOW)
ok(levels(r) == ['warn'] and '二开无台账' in r[0][1] and '12' in r[0][1] and 'u/a@main' in r[0][1], r)
# 没自己的提交的 fork（只是收藏）不警告
r = fs.judge('GOXF/a', has_ledger=False, has_workflow=False, default_ahead=0, now=NOW)
ok(levels(r) == ['ok'], r)
# 三样同时出 → 三条
r = fs.judge('GOXF/a', has_ledger=False, has_workflow=True, wf_state='disabled_manually', main_behind=2,
             upstream_date=old, default_ahead=1, now=NOW)
ok(levels(r) == ['warn'] * 3, r)
# 没查到（None）不下结论
r = fs.judge('GOXF/a', has_ledger=False, has_workflow=True, now=NOW)
ok(levels(r) == ['ok'], r)

# check_repo 用假 get 走一遍（不联网）
import base64
def fake(data):
    def get(path):
        if path in data: return data[path]
        if 'NETFAIL' in data: raise fs.NetErr('URLError')
        return None
    return get
led = base64.b64encode('fork 自 up/x（上游分支 dev）'.encode()).decode()
data = {'/repos/GOXF/x': {'default_branch': 'goxf'},
        '/repos/GOXF/x/contents/?ref=goxf': [{'name': 'CUSTOMIZATIONS.md'}],
        '/repos/GOXF/x/contents/CUSTOMIZATIONS.md?ref=goxf': {'content': led},
        '/repos/GOXF/x/contents/.github/workflows/sync-upstream.yml?ref=goxf': {'name': 'sync-upstream.yml'},
        '/repos/GOXF/x/actions/workflows/sync-upstream.yml': {'state': 'active'},
        '/repos/GOXF/x/compare/up%3Adev...GOXF%3Amain': {'ahead_by': 0, 'behind_by': 4},
        '/repos/up/x/commits/dev': {'commit': {'committer': {'date': old}}},
        '/repos/GOXF/x/compare/up%3Adev...GOXF%3Agoxf': {'ahead_by': 9, 'behind_by': 4}}
r = fs.check_repo(fake(data), 'GOXF/x', False, NOW)
ok(levels(r) == ['warn'] and '同步没跟上' in r[0][1] and 'up/x@dev' in r[0][1], r)
# 不是 fork 也没台账 → 不查
ok(fs.check_repo(fake({'/repos/GOXF/y': {'default_branch': 'main'}, '/repos/GOXF/y/contents/?ref=main': [{'name': 'README.md'}]}),
                 'GOXF/y', False, NOW) == [])
# 定制分支不是默认分支：靠开着的 PR 目标分支找到
ok(fs.busiest_base([{'base': {'ref': 'goxf/portable'}}, {'base': {'ref': 'goxf/portable'}}, {'base': {'ref': 'main'}}, {'base': {'ref': 'x'}}], 'main') == 'goxf/portable')
ok(fs.busiest_base([{'base': {'ref': 'main'}}], 'main') is None)
r = fs.judge('GOXF/b', has_ledger=False, has_workflow=False, default_ahead=0, custom_branch='goxf/portable', custom_ahead=480, upstream='q/b@main', now=NOW)
ok(levels(r) == ['warn'] and 'goxf/portable' in r[0][1] and '480' in r[0][1], r)
print('✔ forksync 离线测试 %d 项通过' % n)
