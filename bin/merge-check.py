#!/usr/bin/env python3
"""合并前只读校验：按仓库、事件、工作流路径、PR 和精确提交检查；不接受正文放行。"""
import hashlib, json, os, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ci'))
import guardstate, owner, walkcheck


def policy(repo):
    if repo == 'GOXF/ai-workflow':
        return {'pull_request': ['check.yml', 'oldai.yml', 'owner.yml'], 'push': ['check.yml']}
    try:
        data = guardstate.trusted('workflows-' + hashlib.sha256(repo.encode()).hexdigest())
        if data.get('repo') == repo:
            return data
    except (OSError, ValueError):
        pass
    return {}


def green(gh, repo, sha, event, target, base_sha=None):
    required = policy(repo).get(event)
    if (not isinstance(required, list) or not required or
            any(not isinstance(p, str) or not re.fullmatch(r'[\w.-]+\.ya?ml', p) for p in required)):
        return ['没有受信的必跑工作流清单']
    if not re.fullmatch('[a-f0-9]{40}', sha or ''):
        return ['目标提交无效']
    latest = {}
    for page in range(1, 11):
        url = f'/repos/{repo}/actions/runs?head_sha={sha}&event={event}&per_page=100&page={page}'
        runs = gh(url)['workflow_runs']
        for run in runs:
            if run.get('head_sha') != sha or run.get('event') != event:
                return ['运行与目标提交或事件不匹配']
            if event == 'pull_request':
                if not any(p.get('number') == int(target) and p.get('head', {}).get('sha') == sha
                           and base_sha and p.get('base', {}).get('sha') == base_sha
                           for p in run.get('pull_requests') or []):
                    continue
            elif run.get('head_branch') != target:
                continue
            path = run.get('path')
            if not path or any(type(run.get(k)) is not int or run[k] < 1
                               for k in ('run_number', 'run_attempt', 'id')):
                return ['工作流身份或代次不明']
            order = run['run_number'], run['run_attempt'], run['id']
            if path not in latest or order > latest[path][0]:
                latest[path] = (order, run)
            elif order == latest[path][0] and run != latest[path][1]:
                return ['同一代次结果冲突']
        if len(runs) < 100:
            break
    else:
        return ['工作流结果未读完']
    missing = {'.github/workflows/' + name for name in required} - latest.keys()
    why = [f'{target} 缺必跑流程 {p}' for p in sorted(missing)]
    for path, (_, run) in latest.items():
        if run.get('status') != 'completed' or run.get('conclusion') != 'success':
            why.append(f'{target} 的 {path} 未成功')
    return why


def contains(gh, repo, train_sha, sha):
    st = gh('/repos/%s/compare/%s...%s' % (repo, sha, train_sha))['status']
    return st in ('ahead', 'identical')


def check_train(gh, repo, pr, train):
    why, base = [], pr['base']['ref']
    tsha = gh('/repos/%s/branches/%s' % (repo, urllib.parse.quote(train, safe='')))['commit']['sha']
    why += green(gh, repo, tsha, 'push', train)
    if not contains(gh, repo, tsha, pr['head']['sha']): why.append('本 PR 的头提交不在打包 %s 里（打包后又推了新提交？重打包）' % train)
    cmp = gh('/repos/%s/compare/%s...%s' % (repo, base, tsha))
    mb = cmp['merge_base_commit']['sha']   # 打包开跑时的主线
    why += ['主线：' + w for w in green(gh, repo, mb, 'push', base)]
    for c in gh('/repos/%s/compare/%s...%s' % (repo, mb, base))['commits']:   # 之后主线进的提交
        prs = gh('/repos/%s/commits/%s/pulls' % (repo, c['sha']))
        if not prs or not all(contains(gh, repo, tsha, p['head']['sha']) for p in prs):
            why.append('主线在打包后进了本批以外的提交 %s：重打包' % c['sha'][:7])
    return why


def check(gh, repo, num, train=None, pr=None):
    pr = pr or gh('/repos/%s/pulls/%s' % (repo, num))
    why = []
    if pr['state'] != 'open': why.append('PR 不是打开状态')
    if pr['draft']: why.append('还是草稿')
    if pr.get('mergeable') is not True: why.append('有冲突或可合并状态未知')
    u = pr.get('user') or {}
    if not owner.is_bot(u.get('login'), u.get('type', '')):
        ok, msg, _ = owner.check(pr.get('body'), time.gmtime(time.time() + 8 * 3600).tm_year)
        if not ok: why.append('「负责」行不合格：' + msg)
    files, page = [], 1
    while True:
        got = gh('/repos/%s/pulls/%s/files?per_page=100&page=%d' % (repo, num, page))
        files += [f[k] for f in got for k in ('filename', 'previous_filename') if k in f]
        if len(got) < 100: break
        page += 1
    if pr.get('changed_files', 0) > 3000:
        why.append('PR 文件列表超过可核验上限')
    ok, msg = walkcheck.check(files, pr.get('body'))
    if not ok: why.append(msg.lstrip('✖ '))
    base = pr['base']
    why += green(gh, repo, pr['head']['sha'], 'pull_request', num, base.get('sha'))
    why += ['目标分支：' + w for w in green(gh, repo, base.get('sha'), 'push', base['ref'])]
    # 只用于禁止打包，不授予带红合并权。
    fixmain = '修主线' in pr['title'] or any(l.strip().startswith('修主线') for l in (pr.get('body') or '').splitlines())
    if train:
        if fixmain: why.append('修主线的 PR 单独合，不进打包')
        else: why += check_train(gh, repo, pr, train)
        return why, '打包 %s 全绿' % train
    return why, '本次 PR 和目标提交的必跑流程均成功'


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
