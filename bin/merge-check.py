#!/usr/bin/env python3
"""合并前查绿：python3 /root/ops/bin/merge-check.py GOXF/<仓库> <PR号> [--train <打包分支>]
私有库免费版没有分支保护，靠这一步拦住「红了照样合」。
通过（退出码 0）才合；不通过列出原因（退出码 1）。用户原话同意带着红合并时，把原话写进 PR 再合。
本 PR 就是修主线的：标题写「修主线」或正文单独一行以「修主线」开头，自身全绿即放行（主线红降为提醒）；修主线的 PR 不进打包。
--train：几个 PR 合到打包分支（如 train/2026-12-02）跑一次门槛，绿了按顺序合。放行条件（见 CI.md「打包合并」）：
  打包分支最新提交的 CI 全绿；本 PR 的头提交包含在打包里；打包开跑时的主线是绿的；
  那之后主线进的每个提交都属于本批（对应 PR 的头提交也在打包里）。本 PR 自己不用再跑 CI。
"""
import json, os, sys, time, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ci'))
import walkcheck   # 规则类改动要有五种身份走查（2026-12-11 加）
import owner   # 「负责」行检查（2026-12-06 加，依据：用户 2026-12-06 12:23 北京）


def latest_runs(gh, repo, q):
    latest = {}
    for r in gh('/repos/%s/actions/runs?%s&per_page=50' % (repo, q))['workflow_runs']:
        if r['name'] not in latest: latest[r['name']] = r   # 同一流程只看最新一次
    return list(latest.values())


def red(runs, what):
    why = [] if runs else ['%s没有任何 CI 运行（CI 没跑）' % what]
    for r in runs:
        if r['status'] != 'completed': why.append('%sCI 未完成：%s' % (what, r['name']))
        elif r['conclusion'] not in ('success', 'skipped', 'neutral'): why.append('%sCI %s：%s' % (what, r['conclusion'], r['name']))
    return why


def contains(gh, repo, train_sha, sha):
    st = gh('/repos/%s/compare/%s...%s' % (repo, sha, train_sha))['status']
    return st in ('ahead', 'identical')


def check_train(gh, repo, pr, train):
    why, base = [], pr['base']['ref']
    tsha = gh('/repos/%s/branches/%s' % (repo, train))['commit']['sha']
    why += red(latest_runs(gh, repo, 'head_sha=' + tsha), '打包 %s ' % train)
    if not contains(gh, repo, tsha, pr['head']['sha']): why.append('本 PR 的头提交不在打包 %s 里（打包后又推了新提交？重打包）' % train)
    cmp = gh('/repos/%s/compare/%s...%s' % (repo, base, tsha))
    mb = cmp['merge_base_commit']['sha']   # 打包开跑时的主线
    done = [r for r in latest_runs(gh, repo, 'head_sha=' + mb) if r['status'] == 'completed' and r['conclusion'] != 'cancelled']   # 被 concurrency 取消的不算红，往前找上一次真正跑完的
    if any(r['conclusion'] != 'success' for r in done): why.append('打包开跑时的主线 %s 是红的：先单独合修主线的 PR，再重打包' % mb[:7])
    for c in gh('/repos/%s/compare/%s...%s' % (repo, mb, base))['commits']:   # 之后主线进的提交
        prs = gh('/repos/%s/commits/%s/pulls' % (repo, c['sha']))
        if not prs or not all(contains(gh, repo, tsha, p['head']['sha']) for p in prs):
            why.append('主线在打包后进了本批以外的提交 %s：重打包' % c['sha'][:7])
    return why


def check(gh, repo, num, train=None):
    pr = gh('/repos/%s/pulls/%s' % (repo, num))
    why, notes = [], []
    if pr['state'] != 'open': why.append('PR 不是打开状态')
    if pr['draft']: why.append('还是草稿')
    if pr.get('mergeable') is False: why.append('有冲突')
    u = pr.get('user') or {}
    if not owner.is_bot(u.get('login'), u.get('type', '')):
        ok, msg, _ = owner.check(pr.get('body'), time.gmtime(time.time() + 8 * 3600).tm_year)
        if not ok: why.append('「负责」行不合格：' + msg)
    if not train:
        files, page = [], 1
        while True:
            got = gh('/repos/%s/pulls/%s/files?per_page=100&page=%d' % (repo, num, page))
            files += [f['filename'] for f in got]
            if len(got) < 100: break
            page += 1
        ok, msg = walkcheck.check(files, pr.get('body'))
        if not ok: why.append(msg.lstrip('✖ '))
    # 只认标题，或正文里单独一行以「修主线」开头（正文顺带提到这个词不算）
    fixmain = '修主线' in pr['title'] or any(l.strip().startswith('修主线') for l in (pr.get('body') or '').splitlines())
    if train:
        if fixmain: why.append('修主线的 PR 单独合，不进打包')
        else: why += check_train(gh, repo, pr, train)
        return why, '打包 %s 全绿' % train
    runs = latest_runs(gh, repo, 'head_sha=' + pr['head']['sha'])   # 令牌没有 Checks 权限，用 Actions 运行记录
    why += red(runs, '这个提交')
    base = pr['base']['ref']
    done = [r for r in gh('/repos/%s/actions/runs?branch=%s&per_page=5' % (repo, base))['workflow_runs'] if r['status'] == 'completed' and r['conclusion'] != 'cancelled']   # 被 concurrency 取消的不算红，往前找上一次真正跑完的
    mainred = bool(done) and done[0]['conclusion'] != 'success'
    if mainred:
        if fixmain and runs and not why:
            print('⚠ 主线 %s 是红的（%s），但本 PR 标了「修主线」且自身全绿，放行；合并后看主线是否转绿' % (base, done[0]['name']))
        else:
            why.append('目标分支 %s 本身是红的（%s）：先修绿主线；如果本 PR 就是修主线的，在标题写「修主线」' % (base, done[0]['name']))
    return why, '%d 个流程全绿%s' % (len(runs), '' if mainred else '，%s 主线绿' % base)


def main():
    a = sys.argv[1:]
    train = a[a.index('--train') + 1] if '--train' in a else None
    repo, num = a[0], a[1]
    token = open('/root/keys/github-pat.txt').read().strip()

    def gh(p):
        r = urllib.request.Request('https://api.github.com' + p, headers={
            'Authorization': 'token ' + token, 'Accept': 'application/vnd.github+json', 'User-Agent': 'goxf-merge-check'})
        return json.load(urllib.request.urlopen(r, timeout=20))
    why, ok = check(gh, repo, num, train)
    if why:
        print('✖ 不能合并 %s#%s：\n  - ' % (repo, num) + '\n  - '.join(why)); sys.exit(1)
    print('✔ 可以合并 %s#%s（%s）' % (repo, num, ok))


if __name__ == '__main__':
    main()
