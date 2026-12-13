#!/usr/bin/env python3
"""合并只用这个：python3 /root/ops/bin/merge.py GOXF/<仓库> <PR号> [<PR号>...] --fp <指纹> --auth "<用户原话（含时间）>" [--train <打包分支>] [--allow-red] [--dry-run] [--method squash|merge] [--reread]
按顺序：先跑 merge-check.py，通过才合并（默认 squash）并删分支；任何一个不过就停，后面的不合。
--fp（必填，2026-12-09 改，不传拒绝合并）：你的通用规则副本记下的 12 位指纹。和服务器当前 GLOBAL-RULES.md 的不一致就拒绝合并（退出码 3），
  先重读规则、覆盖副本再合（2026-12-05 加，依据：教训 2026-12-03 对指纹和 merge.py 写在同一条命令里，指纹变了也照合）。
--reread：GLOBAL-RULES.md 最近 24 小时内改过时必须加，表示你已重读全文、覆盖副本；不加就拒绝（退出码 3）。
  （2026-12-08 加，依据：教训 12-03、12-07、12-08 同类 3 次，直接把服务器当前指纹传给 --fp、没先重读副本；用户 2026-12-08 16:19 北京「需要」）
--auth（必填，--dry-run 除外，2026-12-13 加，依据：教训 2026-12-13 13:45 北京，用户回「好」被当成合并授权误合 PR；用户 13:25 同意转来）：贴用户授权合并的原话和时间；
  原话里没有「合并」二字就拒绝（退出码 4）。只回「好」「可以」不算，要先问清「合并 #号？」得到回答再合。
--dry-run：只做指纹核对和 merge-check，不合并、不删分支。
--allow-red：用户原话同意带着红合并时用；PR 正文必须有一行以「用户同意带红合并：」开头，写原话。
--method merge：普通合并、保留历史，用于同步上游等要保留对方提交的 PR（2026-12-06 加，依据：用户 2026-12-06 11:24 北京批；squash 会把上游提交压成一个，下次同步重复冲突）。
（2026-12-02 加：两次有人合并前漏跑 merge-check，规则有了但没执行，所以把检查和合并绑成一步。）"""
import hashlib, json, os, subprocess, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, '..', 'GLOBAL-RULES.md')
METHODS = ('squash', 'merge')   # 不开放 rebase：会改写对方提交


def rules_fp(path=RULES):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


def auth_ok(text):
    """授权原话必须点名「合并」，只回「好」不算。返回 (能否继续, 说明)。"""
    if not text or not text.strip():
        return False, '✖ 没传 --auth：贴用户授权合并的原话和时间（原话要含「合并」二字）'
    if '合并' not in text:
        return False, '✖ --auth 原话里没有「合并」二字：「好」不等于授权，先问用户「合并 #号 吗？」再合'
    return True, '授权依据：%s' % text.strip()


def fp_ok(given, path=RULES):
    """调用方传的指纹和服务器当前规则一致才放行；不传只提醒。返回 (能否继续, 说明)。"""
    cur = rules_fp(path)
    if given is None:
        return False, '✖ 没传 --fp：填你副本记的 12 位指纹（不是现查的），不一致先重读规则、覆盖副本（当前 %s）' % cur
    if given.strip().lower()[:12] != cur:
        return False, '✖ 规则指纹不一致：你的副本 %s，服务器当前 %s。先重读 GLOBAL-RULES.md、覆盖副本，再合并。' % (given, cur)
    return True, '✔ 规则指纹一致：%s' % cur


RECENT = 24 * 3600


def rules_last_change(path=RULES):
    """GLOBAL-RULES.md 最后一次提交的 (时间戳, 标题)；拿不到返回 None。"""
    d = os.path.dirname(os.path.abspath(path))
    try:
        out = subprocess.run(['git', '-C', d, 'log', '-1', '--format=%ct|%s', '--', os.path.basename(path)],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        ts, subj = out.split('|', 1)
        return int(ts), subj
    except Exception:
        return None


def reread_ok(flag, last, now=None):
    """规则 24 小时内改过就要 --reread。返回 (能否继续, 说明或空)。"""
    if not last:
        return True, ''
    ts, subj = last
    age = (now or time.time()) - ts
    if age >= RECENT:
        return True, ''
    when = time.strftime('%m-%d %H:%M', time.gmtime(ts + 8 * 3600))
    if flag:
        return True, '✔ 规则 %s 北京刚改（%s），已声明重读' % (when, subj)
    return False, ('✖ GLOBAL-RULES.md %s 北京刚改（%s）。--fp 要填你副本记的指纹，不是现查的。'
                   '先重读全文、覆盖副本，再加 --reread 合并。' % (when, subj))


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
    allow_red, dry = '--allow-red' in a, '--dry-run' in a
    train = a[a.index('--train') + 1] if '--train' in a else None
    fp = a[a.index('--fp') + 1] if '--fp' in a else None
    method = a[a.index('--method') + 1] if '--method' in a else 'squash'
    auth = a[a.index('--auth') + 1] if '--auth' in a else None
    if method not in METHODS:
        print('✖ --method 只能是 %s' % '、'.join(METHODS)); sys.exit(2)
    skip = {'--allow-red', '--dry-run', '--reread', '--train', train, '--fp', fp, '--method', method, '--auth', auth}
    repo, nums = a[0], [x for x in a[1:] if x not in skip]
    ok, msg = fp_ok(fp)
    print(msg)
    if not ok:
        sys.exit(3)
    if fp is not None:
        ok, msg = reread_ok('--reread' in a, rules_last_change())
        if msg:
            print(msg)
        if not ok:
            sys.exit(3)
    if not dry:
        ok, msg = auth_ok(auth)
        print(msg)
        if not ok:
            sys.exit(4)
    for n in nums:
        pr = api('GET', '/repos/%s/pulls/%s' % (repo, n))
        cmd = [sys.executable, os.path.join(HERE, 'merge-check.py'), repo, n] + (['--train', train] if train else [])
        if subprocess.call(cmd) != 0:
            quote = [l for l in (pr.get('body') or '').splitlines() if l.startswith('用户同意带红合并：')]
            if not (allow_red and quote):
                print('✖ 停在 #%s，后面的没合。' % n + ('' if not allow_red else '（--allow-red 需要正文有「用户同意带红合并：」一行）'))
                sys.exit(1)
            print('⚠ #%s 带红合并，依据：%s' % (n, quote[0]))
        if dry:
            print('（--dry-run）#%s 检查通过，没合并' % n); continue
        api('PUT', '/repos/%s/pulls/%s/merge' % (repo, n), {'merge_method': method, 'sha': pr['head']['sha']})
        print('✔ 已合并 %s#%s（%s）' % (repo, n, method))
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
