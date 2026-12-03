#!/usr/bin/env python3
"""合并只用这个：python3 /root/ops/bin/merge.py GOXF/<仓库> <PR号> [<PR号>...] [--train <打包分支>] [--allow-red]
按顺序：先跑 merge-check.py，通过才 squash 合并并删分支；任何一个不过就停，后面的不合。
--allow-red：用户原话同意带着红合并时用；PR 正文必须有一行以「用户同意带红合并：」开头，写原话。
（2026-12-02 加：两次有人合并前漏跑 merge-check，规则有了但没执行，所以把检查和合并绑成一步。）"""
import json, os, subprocess, sys, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def api(method, path, body=None):
    token = open('/root/keys/github-pat.txt').read().strip()
    r = urllib.request.Request('https://api.github.com' + path, method=method,
                               data=json.dumps(body).encode() if body is not None else None, headers={
        'Authorization': 'token ' + token, 'Accept': 'application/vnd.github+json', 'User-Agent': 'goxf-merge'})
    with urllib.request.urlopen(r, timeout=30) as resp:
        t = resp.read()
    return json.loads(t) if t else {}


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] in ('-h', '--help'):
        print(__doc__); sys.exit(2)
    allow_red = '--allow-red' in a
    train = a[a.index('--train') + 1] if '--train' in a else None
    skip = {'--allow-red', '--train', train}
    repo, nums = a[0], [x for x in a[1:] if x not in skip]
    for n in nums:
        pr = api('GET', '/repos/%s/pulls/%s' % (repo, n))
        cmd = [sys.executable, os.path.join(HERE, 'merge-check.py'), repo, n] + (['--train', train] if train else [])
        if subprocess.call(cmd) != 0:
            quote = [l for l in (pr.get('body') or '').splitlines() if l.startswith('用户同意带红合并：')]
            if not (allow_red and quote):
                print('✖ 停在 #%s，后面的没合。' % n + ('' if not allow_red else '（--allow-red 需要正文有「用户同意带红合并：」一行）'))
                sys.exit(1)
            print('⚠ #%s 带红合并，依据：%s' % (n, quote[0]))
        api('PUT', '/repos/%s/pulls/%s/merge' % (repo, n), {'merge_method': 'squash', 'sha': pr['head']['sha']})
        print('✔ 已合并 %s#%s' % (repo, n))
        if pr['head']['repo'] and pr['head']['repo']['full_name'] == repo:
            # 先把叠在这个分支上的 PR 改到它合入的分支，再删分支，否则 GitHub 会自动关掉它们（2026-12-03 加）
            for s in api('GET', '/repos/%s/pulls?state=open&base=%s&per_page=100' % (repo, urllib.parse.quote(pr['head']['ref']))):
                api('PATCH', '/repos/%s/pulls/%s' % (repo, s['number']), {'base': pr['base']['ref']})
                print('  #%s 的 base 已改到 %s' % (s['number'], pr['base']['ref']))
            try:
                api('DELETE', '/repos/%s/git/refs/heads/%s' % (repo, pr['head']['ref']))
            except Exception as e:
                print('  分支没删掉：%s' % e)


if __name__ == '__main__':
    main()
