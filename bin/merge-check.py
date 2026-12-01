#!/usr/bin/env python3
"""合并前查绿：python3 /root/ops/bin/merge-check.py GOXF/<仓库> <PR号>
私有库免费版没有分支保护，靠这一步拦住「红了照样合」。
通过（退出码 0）才合；不通过列出原因（退出码 1）。用户原话同意带着红合并时，把原话写进 PR 再合。
本 PR 就是修主线的：标题或正文写「修主线」，自身全绿即放行（主线红降为提醒）。
"""
import json, sys, urllib.request

repo, num = sys.argv[1], sys.argv[2]
TOKEN = open('/root/keys/github-pat.txt').read().strip()

def gh(p):
    r = urllib.request.Request('https://api.github.com' + p, headers={
        'Authorization': 'token ' + TOKEN, 'Accept': 'application/vnd.github+json', 'User-Agent': 'goxf-merge-check'})
    return json.load(urllib.request.urlopen(r, timeout=20))

pr = gh('/repos/%s/pulls/%s' % (repo, num))
why = []
if pr['state'] != 'open': why.append('PR 不是打开状态')
if pr['draft']: why.append('还是草稿')
if pr.get('mergeable') is False: why.append('有冲突')
# 令牌没有 Checks 权限，用 Actions 运行记录判断（同一流程只看最新一次）
allr = gh('/repos/%s/actions/runs?head_sha=%s&per_page=50' % (repo, pr['head']['sha']))['workflow_runs']
latest = {}
for r in allr:
    if r['name'] not in latest: latest[r['name']] = r
runs = list(latest.values())
if not runs: why.append('这个提交没有任何 CI 运行（CI 没跑）')
for r in runs:
    if r['status'] != 'completed': why.append('CI 未完成：' + r['name'])
    elif r['conclusion'] not in ('success', 'skipped', 'neutral'): why.append('CI %s：%s' % (r['conclusion'], r['name']))
base = pr['base']['ref']
br = gh('/repos/%s/actions/runs?branch=%s&per_page=5' % (repo, base))['workflow_runs']
done = [r for r in br if r['status'] == 'completed']
fixmain = '修主线' in (pr['title'] + (pr.get('body') or ''))
if done and done[0]['conclusion'] != 'success':
    if fixmain and runs and not why:
        print('⚠ 主线 %s 是红的（%s），但本 PR 标了「修主线」且自身全绿，放行；合并后看主线是否转绿' % (base, done[0]['name']))
    else:
        why.append('目标分支 %s 本身是红的（%s）：先修绿主线；如果本 PR 就是修主线的，在标题或正文写「修主线」' % (base, done[0]['name']))
if why:
    print('✖ 不能合并 %s#%s：\n  - ' % (repo, num) + '\n  - '.join(why)); sys.exit(1)
print('✔ 可以合并 %s#%s（%d 个流程全绿%s）' % (repo, num, len(runs), '' if fixmain and done and done[0]['conclusion'] != 'success' else '，%s 主线绿' % base))
