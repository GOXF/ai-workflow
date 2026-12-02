"""溢出层：开发机和服务器都满、私有库的 PR 任务排队太久时，临时转公开交 GitHub 自带机器，跑完转回私有。
规则见 CI.md「私有仓库多机分工」溢出层；用户 2026-12-02 12:29 北京同意前提全满足时算长期同意，每次事后记一条提醒。
只对服务器私密配置 /data/ci/config.json 里写了 "overflow": ["<仓库>", ...] 的仓库生效；项目要先把流程的
runs-on 写成「私有用自建、公开用 GitHub」：${{ github.event.repository.private && fromJSON('[...]') || 'ubuntu-latest' }}。
重跑沿用旧事件（还是私有），所以改用「关闭再打开 PR」触发新运行；只处理 pull_request 的运行。"""
import json, os, re, subprocess, time

WAIT = 15 * 60          # 排队超过 15 分钟才溢出
MAX_PUBLIC = 60 * 60    # 公开最多 1 小时，到点不管跑没跑完都转回
COOLDOWN = 30 * 60      # 转回后 30 分钟内不再转
PATS = {   # 与 bin/privacy-check.py 一致，外加服务器私密配置里的 forbid（服务器地址、域名等）
    'IP 地址': r'\b(?!127\.0\.0\.1\b|0\.0\.0\.0\b|192\.0\.2\.|198\.51\.100\.|203\.0\.113\.)(?:\d{1,3}\.){3}\d{1,3}\b',
    'GitHub 令牌': r'\b(ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}',
    '私钥': r'-----BEGIN [A-Z ]*PRIVATE KEY-----',
    'API 密钥': r'\b(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b',
}


def scan(text, forbid, where):
    pats = dict(PATS, **{'私密词': '|'.join(re.escape(w) for w in forbid)} if forbid else {})
    out = []
    for name, p in pats.items():
        m = re.search(p, text)
        if m: out.append('%s 有疑似%s（%s…）' % (where, name, m.group(0)[:6]))
    return out


def pages(api, path, key=None, limit=10):
    for page in range(1, limit + 1):
        r = api('GET', '%s%sper_page=100&page=%d' % (path, '&' if '?' in path else '?', page))
        items = r[key] if key else r
        yield from items
        if len(items) < 100: return


def precheck(api, owner, repo, forbid, workdir, token_file):
    """转公开前检查；返回问题列表（空 = 可以转）。顺手删掉旧运行日志和产物（规则：查不完的先删）。"""
    why, full = [], '%s/%s' % (owner, repo)
    # 1 全部 git 历史（所有分支）
    d = '%s/%s.git' % (workdir, repo)
    ask = '%s/askpass.sh' % workdir
    with open(ask, 'w') as f:
        f.write('#!/bin/sh\ncase "$1" in Username*) echo x-access-token;; *) cat %s;; esac\n' % token_file)
    os.chmod(ask, 0o700)
    env = dict(os.environ, GIT_ASKPASS=ask, GIT_TERMINAL_PROMPT='0')
    url = 'https://github.com/%s.git' % full
    if os.path.isdir(d):
        subprocess.run(['git', '-C', d, 'remote', 'update', '--prune'], env=env, check=True, capture_output=True, timeout=900)
    else:
        subprocess.run(['git', 'clone', '-q', '--mirror', url, d], env=env, check=True, capture_output=True, timeout=900)
    log = subprocess.run(['git', '-C', d, 'log', '--all', '-p', '--no-color', '-U0'], capture_output=True, timeout=900).stdout
    added = '\n'.join(l for l in log.decode('utf-8', 'replace').splitlines() if l.startswith('+') and not l.startswith('+++'))
    why += scan(added, forbid, 'git 历史')
    # 2 PR、issue 正文和评论
    text = []
    for it in pages(api, '/repos/%s/pulls?state=all' % full):
        text += [it.get('title') or '', it.get('body') or '']
    try:   # issue 要令牌有 Issues 读权限；读不到又开着 issue，就当没查过，不转
        for it in pages(api, '/repos/%s/issues?state=all' % full):
            text += [it.get('title') or '', it.get('body') or '']
    except Exception as e:
        if getattr(e, 'code', None) != 403: raise
        if api('GET', '/repos/%s' % full).get('has_issues'):
            why.append('读不到 issue（令牌没有 Issues 读权限），仓库又开着 issue，没法查')
    for path in ('/repos/%s/issues/comments' % full, '/repos/%s/pulls/comments' % full):
        text += [c.get('body') or '' for c in pages(api, path)]
    why += scan('\n'.join(text), forbid, 'PR/issue 正文或评论')
    if why: return why
    # 3 产物、旧运行日志：删掉（公开后谁都能看）
    for a in pages(api, '/repos/%s/actions/artifacts' % full, 'artifacts'):
        api('DELETE', '/repos/%s/actions/artifacts/%d' % (full, a['id']))
    for r in pages(api, '/repos/%s/actions/runs?status=completed' % full, 'workflow_runs'):
        try: api('DELETE', '/repos/%s/actions/runs/%d/logs' % (full, r['id']))
        except Exception: pass   # 已删过或日志已过期
    return []


def lock_forks(api, full):
    """外部协作者的 PR 要审批才跑。这项设置只对公开仓库有效（私有时实测 422），所以转公开后马上设。"""
    api('PUT', '/repos/%s/actions/permissions/fork-pr-contributor-approval' % full,
        {'approval_policy': 'all_external_contributors'})


class Overflow:
    """state：{仓库: {"since": 转公开时间, "runs": [新运行 id]}}；cool：{仓库: 转回时间}。"""
    def __init__(self, api, owner, alert, cfg, workdir, token_file, now=time.time, check=precheck):
        self.api, self.owner, self.alert, self.now, self.check = api, owner, alert, now, check
        self.repos = set(cfg.get('overflow', [])); self.forbid = cfg.get('forbid', [])
        self.workdir, self.token_file = workdir, token_file
        self.wait = cfg.get('overflow_wait', WAIT)   # 只给测试仓库调短
        os.makedirs(workdir, exist_ok=True)
        self.file = '%s/state.json' % workdir   # 调度程序重启后接着管，免得仓库一直公开
        try:
            with open(self.file) as f: d = json.load(f)
        except (FileNotFoundError, ValueError): d = {}
        self.state, self.cool = d.get('state', {}), d.get('cool', {})

    def save(self):
        with open(self.file + '.tmp', 'w') as f: json.dump({'state': self.state, 'cool': self.cool}, f)
        os.replace(self.file + '.tmp', self.file)

    def public(self): return set(self.state)

    def consider(self, repo, waiting):
        """waiting：本仓库排队中、服务器这一轮没接的任务 [{"age": 秒, "event", "run", "pr"}]。"""
        if repo not in self.repos or repo in self.state: return
        if self.now() - self.cool.get(repo, 0) < COOLDOWN: return
        prs = {(w['run'], w['pr']) for w in waiting if w['age'] >= self.wait and w['event'] == 'pull_request' and w['pr']}
        if not prs: return
        full = '%s/%s' % (self.owner, repo)
        why = self.check(self.api, self.owner, repo, self.forbid, self.workdir, self.token_file)
        if why:
            self.alert('%s 排队超 %d 分钟，想转公开交 GitHub，但前提不满足，没转：%s' % (repo, self.wait // 60, '；'.join(why)[:300]))
            self.cool[repo] = self.now(); self.save(); return
        self.state[repo] = {'since': self.now(), 'runs': []}; self.save()   # 先记再转：转到一半重启也会转回
        self.api('PATCH', '/repos/%s' % full, {'visibility': 'public'})
        try: lock_forks(self.api, full)
        except Exception as e:   # 设不上就马上转回，不在没审批的状态下公开
            self.api('PATCH', '/repos/%s' % full, {'visibility': 'private'})
            del self.state[repo]; self.cool[repo] = self.now(); self.save()
            self.alert('%s 转公开后设不上「外部 PR 要审批」（%r），已马上转回私有，没溢出' % (repo, e)); return
        for run, pr in sorted(prs):
            try: self.api('POST', '/repos/%s/actions/runs/%d/cancel' % (full, run))
            except Exception: pass
            self.api('PATCH', '/repos/%s/pulls/%d' % (full, pr), {'state': 'closed'})
            self.api('PATCH', '/repos/%s/pulls/%d' % (full, pr), {'state': 'open'})
        self.alert('%s 已临时转公开，%d 个 PR 交 GitHub 自带机器跑（排队超 %d 分钟）' % (repo, len(prs), self.wait // 60))

    def tick(self):
        """公开中的仓库：转公开之后起的运行都结束了，或公开满 1 小时，就转回私有并核对。"""
        for repo, st in list(self.state.items()):
            full = '%s/%s' % (self.owner, repo)
            since = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(st['since'] - 5))
            runs = self.api('GET', '/repos/%s/actions/runs?created=%%3E%%3D%s&per_page=50' % (full, since))['workflow_runs']
            busy = [r for r in runs if r['status'] != 'completed']
            late = self.now() - st['since'] >= MAX_PUBLIC
            if busy and not late: continue
            if busy:
                for r in busy:
                    try: self.api('POST', '/repos/%s/actions/runs/%d/cancel' % (full, r['id']))
                    except Exception: pass
            self.api('PATCH', '/repos/%s' % full, {'visibility': 'private'})
            ok = self.api('GET', '/repos/%s' % full).get('private') is True
            mins = int((self.now() - st['since']) // 60)
            self.alert('%s 已转回私有（公开 %d 分钟%s）%s' % (repo, mins, '，到 1 小时上限，取消了 %d 个没跑完的' % len(busy) if busy else '',
                                                    '' if ok else '。✖ 核对失败：仓库仍不是私有，请马上处理'))
            if ok: del self.state[repo]
            self.cool[repo] = self.now(); self.save()
