#!/usr/bin/env python3
"""单个 PR：merge.py 仓库 号码 --fp 指纹 [--reread] [--method squash|merge] --approval 独立许可编号
--dry-run 只读。不再认可自然语言授权、正文豁免或自动清理其他分支。"""
import argparse, hashlib, json, os, re, runpy, subprocess, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, '..', 'GLOBAL-RULES.md')
METHODS = ('squash', 'merge')   # 不开放 rebase：会改写对方提交


def rules_fp(path=RULES):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


sys.path.insert(0, os.path.join(HERE, 'ci'))
import guardstate

check = runpy.run_path(os.path.join(HERE, 'merge-check.py'))['check']


def auth_ok(ticket, expected=None):
    if not expected or not guardstate.permits(ticket, expected):
        return False, '✖ 合并需要独立许可，原话、标题或正文不是授权'
    return True, '已核实本次合并许可'


def fp_ok(given, path=RULES):
    """调用方传的指纹和服务器当前规则一致才放行；未提供则拒绝。返回 (能否继续, 说明)。"""
    cur = rules_fp(path)
    if given is None:
        return False, '✖ 没传 --fp：填你副本记的 12 位指纹（不是现查的），不一致先重读规则、覆盖副本（当前 %s）' % cur
    if given.strip().lower() != cur:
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


def subject(repo, number, pr, method):
    base, head = pr['base'], pr['head']
    if (pr.get('number') != number or base.get('repo', {}).get('full_name') != repo
            or not re.fullmatch('[a-f0-9]{40}', head['sha']) or not re.fullmatch('[a-f0-9]{40}', base['sha'])):
        raise ValueError('PR 身份或提交不明')
    return dict(action='merge', repo=repo, pr=number, sha=head['sha'],
                base=base['ref'], base_sha=base['sha'], method=method)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('repo')
    parser.add_argument('number', type=int)
    parser.add_argument('--fp')
    parser.add_argument('--approval')
    parser.add_argument('--auth', help='旧参数仅供拒绝提示，不作为许可')
    parser.add_argument('--method', choices=METHODS, default='squash')
    parser.add_argument('--reread', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--train')
    parser.add_argument('--allow-red', action='store_true')
    a = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+/[\w.-]+', a.repo) or a.repo.split('/')[1] in ('.', '..') or a.number < 1:
        parser.error('仓库或 PR 编号无效')
    if not a.dry_run and (a.allow_red or a.train or not a.approval or a.auth):
        print("✖ 只接受单 PR 独立许可；不接受原话、带红或打包写入")
        sys.exit(4)
    ok, msg = fp_ok(a.fp)
    if not ok:
        print(msg); sys.exit(3)
    last = rules_last_change()
    if last is None and not a.dry_run:
        print("✖ 无法核对规则版本"); sys.exit(3)
    ok, msg = reread_ok(a.reread, last)
    if not ok:
        print(msg); sys.exit(3)

    path = f'/repos/{a.repo}/pulls/{a.number}'
    gh = lambda p: api('GET', p)
    pr = gh(path)
    expected = subject(a.repo, a.number, pr, a.method)
    why, note = check(gh, a.repo, str(a.number), a.train, pr)
    if why:
        print('✖', '；'.join(why)); sys.exit(1)
    if a.dry_run:
        print('只读：', note); return
    current = gh(path)
    if (subject(a.repo, a.number, current, a.method) != expected
            or any(current.get(k) != pr.get(k) for k in ('state', 'draft', 'mergeable', 'body', 'title'))
            or gh(f"/repos/{a.repo}/branches/" + urllib.parse.quote(expected['base'], safe=''))['commit']['sha']
            != expected['base_sha'] or not fp_ok(a.fp)[0]):
        print('✖ 审查后对象发生变化'); sys.exit(1)
    # 许可不含部署。独立证明自动部署触发器已隔离；缺证时连合并也不执行。
    fence = dict(expected, action='isolate_deployment')
    if not guardstate.permits('fence-' + a.approval, fence):
        print('✖ 未核实部署隔离；只合并的许可不能触发部署'); sys.exit(4)
    why, _ = check(gh, a.repo, str(a.number), None, current)
    if why or gh(f"/repos/{a.repo}/branches/" + urllib.parse.quote(expected['base'], safe=''))['commit']['sha'] != expected['base_sha']:
        print('✖ 提交或必跑检查已变化'); sys.exit(1)
    if not guardstate.permits('fence-' + a.approval, fence):
        print('✖ 部署隔离回执已失效'); sys.exit(4)
    ok, msg = auth_ok(a.approval, expected)
    if not ok:
        print(msg); sys.exit(4)
    result = api('PUT', path + '/merge', {'merge_method': a.method, 'sha': expected['sha']})
    if result.get('merged') is not True:
        print('✖ 未确认合并，请核对，禁止自动重试'); sys.exit(1)
    print('✔ 已确认合并', a.repo, a.number)


if __name__ == '__main__':
    main()
