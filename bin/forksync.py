#!/usr/bin/env python3
"""二开同步上游体检（docs/fork-sync.md；2026-12-08 加，依据：用户 2026-12-08 12:36 北京「可以」）。
对 GOXF 下「是 GitHub fork」或「仓库根有 CUSTOMIZATIONS.md」的仓库：
  有 .github/workflows/sync-upstream.yml → 工作流状态非 active 报「同步被停用」；
    main 落后上游 >0 且上游最新提交超过 7 天报「同步没跟上」；
  默认分支相对上游有自己的提交、却没有 CUSTOMIZATIONS.md → 报「二开无台账」。
只读。网络出错只报一行，不让体检失败；输出不含令牌。
用法：python3 bin/forksync.py [--owner GOXF]；bin/audit.py 调 run()。
令牌：环境变量 GITHUB_TOKEN / GH_TOKEN，否则 /root/keys/github-pat.txt；都没有就不带（由网关代填时用）。
纯函数（pick_repos、ledger_upstream、judge）在 tests/test_forksync.py 离线测。"""
import base64, datetime, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

OWNER = 'GOXF'
LEDGER = 'CUSTOMIZATIONS.md'
WORKFLOW = '.github/workflows/sync-upstream.yml'
STALE_DAYS = 7


class NetErr(Exception):
    pass


# ---------- 纯函数 ----------
def pick_repos(repos, owner=OWNER):
    """/user/repos 列表 → 归 owner 的仓库 [(全名, 是否 fork)]，按名排序。归档的跳过。"""
    out = []
    for r in repos or []:
        if (r.get('owner') or {}).get('login', '').lower() != owner.lower() or r.get('archived'):
            continue
        out.append((r['full_name'], bool(r.get('fork'))))
    return sorted(out)


_UP = re.compile(r'fork\s*自\s*`?([\w.\-]+/[\w.\-]+?)`?(?=[\s（(，,。;；`]|$)', re.I)
_UPBR = re.compile(r'上游分支\s*`?([\w./\-]+?)`?(?=[\s）)，,。;；`]|$)')


def ledger_upstream(text):
    """台账首段「fork 自 owner/name（上游分支 main）」→ (owner/name, 分支或 None)；写的是占位符或没写返回 (None, None)。"""
    m = _UP.search(text or '')
    if not m or '<' in m.group(1):
        return None, None
    b = _UPBR.search(text or '')
    return m.group(1), (b.group(1) if b and '<' not in b.group(1) else None)


def days_between(iso, now):
    t = datetime.datetime.fromisoformat(iso.replace('Z', '+00:00'))
    return (now - t).total_seconds() / 86400


def judge(name, *, has_ledger, has_workflow, wf_state=None, main_behind=None,
          upstream_date=None, default_ahead=None, upstream=None, now=None,
          custom_branch=None, custom_ahead=None):
    """一个仓库的结论 → [(级别 warn/ok, 消息)]。None 表示没查到（不下结论）。"""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    res = []
    up = upstream or '上游'
    if has_workflow:
        if wf_state is not None and wf_state != 'active':
            res.append(('warn', '%s 同步被停用（sync-upstream 状态 %s；到 Actions 页重新 Enable，见 docs/fork-sync.md）' % (name, wf_state)))
        if main_behind and upstream_date and days_between(upstream_date, now) > STALE_DAYS:
            res.append(('warn', '%s 同步没跟上：main 落后 %s %d 个提交，上游最新提交已 %d 天（看 sync-upstream 运行记录）' % (
                name, up, main_behind, int(days_between(upstream_date, now)))))
    if default_ahead and not has_ledger:
        res.append(('warn', '%s 二开无台账：默认分支比 %s 多 %d 个自己的提交，没有 %s（按 docs/fork-sync.md 补；不跟上游的写一句原因）' % (
            name, up, default_ahead, LEDGER)))
    elif custom_ahead and not has_ledger:
        res.append(('warn', '%s 二开无台账：%s 分支（开着的 PR 多以它为目标）比 %s 多 %d 个自己的提交，没有 %s（按 docs/fork-sync.md 定为定制分支并补台账）' % (
            name, custom_branch, up, custom_ahead, LEDGER)))
    if not res:
        bits = ['有台账' if has_ledger else '无台账', '有同步工作流' if has_workflow else '无同步工作流']
        if wf_state: bits.append('工作流 ' + wf_state)
        if main_behind is not None: bits.append('main 落后 %d' % main_behind)
        if default_ahead is not None: bits.append('默认分支领先 %d' % default_ahead)
        res.append(('ok', '%s 二开同步：%s' % (name, '，'.join(bits))))
    return res


# ---------- 网络 ----------
def _token():
    t = os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN')
    if t: return t.strip()
    try: return open('/root/keys/github-pat.txt').read().strip()
    except OSError: return ''


def make_get(token=None, deadline=None, timeout=10):
    token = _token() if token is None else token
    def get(path):
        if deadline and time.time() > deadline:
            raise NetErr('超时')
        h = {'Accept': 'application/vnd.github+json', 'User-Agent': 'goxf-forksync'}
        if token: h['Authorization'] = 'token ' + token
        req = urllib.request.Request('https://api.github.com' + path, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (404, 422): return None   # 422：compare 没有共同历史
            raise NetErr('HTTP %d' % e.code)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            raise NetErr(type(e).__name__)
    return get


def busiest_base(pulls, default):
    """开着的 PR 里最常见的目标分支（不算默认分支）；没有返回 None。定制分支不是默认分支时靠它找到。"""
    cnt = {}
    for p in pulls:
        b = (p.get('base') or {}).get('ref')
        if b and b != default: cnt[b] = cnt.get(b, 0) + 1
    return max(sorted(cnt), key=cnt.get) if cnt else None


def _q(s): return urllib.parse.quote(s, safe='')


def compare(get, repo, base, head):
    """repo 内比较 base...head（可写 owner:分支）→ (ahead_by, behind_by)；分支不存在返回 None。"""
    c = get('/repos/%s/compare/%s...%s' % (repo, _q(base), _q(head)))
    return (c.get('ahead_by', 0), c.get('behind_by', 0)) if c else None


def check_repo(get, full, is_fork, now=None):
    info = get('/repos/' + full)
    if not info: return [('warn', '%s 读不到仓库信息' % full)]
    default = info['default_branch']
    root = get('/repos/%s/contents/?ref=%s' % (full, _q(default))) or []
    names = {x.get('name') for x in root if isinstance(x, dict)}
    has_ledger = LEDGER in names
    if not is_fork and not has_ledger:
        return []
    up, up_br, text = None, None, ''
    if is_fork and info.get('parent'):
        up, up_br = info['parent']['full_name'], info['parent']['default_branch']
    if has_ledger:
        f = get('/repos/%s/contents/%s?ref=%s' % (full, LEDGER, _q(default)))
        if f and f.get('content'):
            text = base64.b64decode(f['content']).decode('utf-8', 'replace')
            u, b = ledger_upstream(text)
            if u and not up: up = u
            if b and u == up: up_br = b
    if up and not up_br:
        p = get('/repos/' + up)
        up_br = p['default_branch'] if p else None
    has_wf = get('/repos/%s/contents/%s?ref=%s' % (full, WORKFLOW, _q(default))) is not None
    kw = dict(has_ledger=has_ledger, has_workflow=has_wf, upstream=up and '%s@%s' % (up, up_br))
    if has_wf:
        w = get('/repos/%s/actions/workflows/sync-upstream.yml' % full)
        kw['wf_state'] = w.get('state') if w else 'not_found'
    if up and up_br:
        uo = up.split('/')[0]
        base = '%s:%s' % (uo, up_br)
        if has_wf:
            c = compare(get, full, base, '%s:main' % full.split('/')[0])
            if c:
                kw['main_behind'] = c[1]
                if c[1]:
                    cm = get('/repos/%s/commits/%s' % (up, _q(up_br)))
                    kw['upstream_date'] = cm and cm['commit']['committer']['date']
        c = compare(get, full, base, '%s:%s' % (full.split('/')[0], default))
        if c: kw['default_ahead'] = c[0]
        if not kw.get('default_ahead') and not has_ledger:
            cb = busiest_base(get('/repos/%s/pulls?state=open&per_page=50' % full) or [], default)
            if cb:
                c = compare(get, full, base, '%s:%s' % (full.split('/')[0], cb))
                if c and c[0]:
                    kw['custom_branch'], kw['custom_ahead'] = cb, c[0]
    elif '不跟上游' in text:
        return [('ok', '%s 台账写了不跟上游' % full)]
    else:
        return [('warn', '%s 是 fork/有台账，但找不到上游（台账首段写「fork 自 owner/name（上游分支 main）」）' % full)]
    return judge(full, now=now, **kw)


def list_repos(get, owner=OWNER):
    repos, page = [], 1
    while page <= 10:
        r = get('/user/repos?affiliation=owner&per_page=100&page=%d' % page) or []
        repos += r
        if len(r) < 100: break
        page += 1
    return pick_repos(repos, owner)


def run(token=None, owner=OWNER, budget=None, now=None):
    """→ [(级别, 消息)]。网络出错：已查的照报，另加一行 warn，不抛异常。"""
    get = make_get(token, time.time() + budget if budget else None)
    try:
        repos = list_repos(get, owner)
    except NetErr as e:
        return [('warn', '二开同步检查没跑：列仓库出错（%s）' % e)]
    def one(item):
        try:
            return check_repo(get, item[0], item[1], now), None
        except NetErr as e:
            return [], '%s（%s）' % (item[0], e)
        except (KeyError, TypeError) as e:
            return [('warn', '%s 二开同步检查返回格式不对（%s）' % (item[0], type(e).__name__))], None
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(one, repos))
    res, n = [], 0
    for r, _ in got:
        if r: n += 1
        res += r
    errs = [e for _, e in got if e]
    if errs:   # 网络出错只报一行
        res.append(('warn', '二开同步检查有 %d 个仓库网络出错跳过：%s' % (len(errs), '、'.join(errs)[:120])))
    if n == 0 and not any(l == 'warn' for l, _ in res):
        res.append(('ok', '二开同步：%s 下没有 fork 或带 %s 的仓库（共 %d 个仓库）' % (owner, LEDGER, len(repos))))
    return res


if __name__ == '__main__':
    o = sys.argv[sys.argv.index('--owner') + 1] if '--owner' in sys.argv else OWNER
    rs = run(owner=o)
    for lv, m in rs:
        print(('⚠ ' if lv == 'warn' else '✔ ') + m)
    print('合计：警告 %d' % sum(1 for lv, _ in rs if lv == 'warn'))
