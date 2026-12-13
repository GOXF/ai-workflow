#!/usr/bin/env python3
"""体检：python3 /root/ops/bin/audit.py [--brief] [--prs] [--fp]
只读。检查规则副本指纹、文档一致性、钥匙登记、各仓库状态、编译机、流量、令牌到期、教训本。
输出每行以「✔ / ⚠ / ✖」开头；--brief 只出指纹、问题和警告（省 token，接手时用）；--fp 只出指纹（1 秒内）；--fp --all 另列每份规则文件的指纹。
指纹先打印；GitHub 检查总共限 DEADLINE 秒（默认 80，环境变量 AUDIT_DEADLINE 可改），到点跳过剩下的并给一条警告，整体约 100 秒内结束。
"""
import time, json, os, re, subprocess, sys, hashlib, datetime, urllib.request, urllib.error, glob

OPS = os.environ.get('AIW_OPS', '/root/ops')
BRIEF = '--brief' in sys.argv
PRS = '--prs' in sys.argv
DEADLINE = time.time() + int(os.environ.get('AUDIT_DEADLINE', '80'))
skipped = []   # 每个开着的 PR 一行：负责人 · 下一步 · 天数
TZ = datetime.timezone(datetime.timedelta(hours=8))
NOW = datetime.datetime.now(TZ)
out = []

def ok(m, always=False):
    if always or not BRIEF: out.append('✔ ' + m)
def warn(m): out.append('⚠ ' + m)
def bad(m): out.append('✖ ' + m)

def fp(path):
    try: return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:12]
    except OSError: return '缺失'


token_exp = None

def gh(path):
    global token_exp
    if time.time() > DEADLINE:   # 网络慢时不拖住接手的 AI
        raise Skip
    req = urllib.request.Request('https://api.github.com' + path, headers={
        'Authorization': 'token ' + TOKEN, 'Accept': 'application/vnd.github+json', 'User-Agent': 'goxf-audit'})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            token_exp = r.headers.get('github-authentication-token-expiration') or token_exp
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 401:   # 2026-12-09 改：不再整体退出，记一行后其余检查照跑（密码库 API 等）
            m = 'GitHub 401：服务器令牌失效，按 onboarding「GitHub 返回 401」处理'
            if '✖ ' + m not in out: bad(m)
            raise Skip
        return None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise Skip

def days_ago(iso):
    t = datetime.datetime.fromisoformat(iso.replace('Z', '+00:00'))
    return (NOW - t).days

# 1 指纹
# 规则总指纹（2026-12-13 加，依据：用户 2026-12-13 11:09 北京「实际应该是对工作流的所有指纹吧」；
# 起因：只对 GLOBAL-RULES，onboarding、WORKFLOW、CI.md、docs/ 改了没察觉，教训 2026-12-13）
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import rulefp
RULES_NOW = rulefp.each(OPS)
total = rulefp.total(RULES_NOW)
out.append('规则总指纹 %s（%d 份规则与文档；和你记下的比，不同就加 --all 看哪份变了，重读变了的、先核对定制差异再更新副本）' % (total, len(RULES_NOW)))
out.append('指纹 GLOBAL-RULES %s · onboarding %s · WORKFLOW %s（merge.py --fp 用 GLOBAL-RULES 这份）' % (
    fp(OPS + '/GLOBAL-RULES.md'), fp(OPS + '/onboarding.md'), fp(OPS + '/WORKFLOW.md')))
if '--all' in sys.argv:
    out.extend('  %s %s' % (h, f) for f, h in RULES_NOW)
out.append('适用版本 ' + rulefp.applicable(OPS))
if '--fp' in sys.argv:
    print('体检 %s 北京' % NOW.strftime('%Y-%m-%d %H:%M'))
    print('\n'.join(out), flush=True)
    raise SystemExit(0)
TOKEN = open('/root/keys/github-pat.txt').read().strip()
out.append('GitHub 令牌主本 github-pat.txt 修改于 %s 北京（比你存令牌的时间新就先按 onboarding 换掉你的副本）' % datetime.datetime.fromtimestamp(
    os.path.getmtime('/root/keys/github-pat.txt'), TZ).strftime('%Y-%m-%d %H:%M'))
print('体检 %s 北京' % NOW.strftime('%Y-%m-%d %H:%M'))   # 指纹先出，后面的慢检查超时也不影响对指纹
print('\n'.join(out), flush=True); out.clear()

# 2 文档一致性
rows = []
for line in open(OPS + '/projects.md'):
    c = [x.strip() for x in line.strip().strip('|').split('|')]
    if len(c) >= 6 and c[1].startswith('GOXF/'):
        rows.append(c)
sys.path.insert(0, OPS + '/bin'); import auditlib   # 按最后一列给的位置找私密说明（2026-12-07 改，原来用显示名拼路径）
for lv, m in auditlib.check_notes(rows, OPS): (warn if lv == 'warn' else ok)(m)
mach = open(OPS + '/machines.md').read()
if '待登记' in mach: warn('machines.md 还有「待登记」项')
try:   # 只能 WebSSH 却没写原因（onboarding「直连优先」，2026-12-08 加）
    notes = {os.path.relpath(f, OPS): open(f).read() for f in [OPS + '/machines.md'] + glob.glob(OPS + '/projects/*.md')}
    for f, n, _ in auditlib.slow_only(notes)[:8]:
        warn('%s 第 %d 行写了只能/默认用 WebSSH 等慢通道却没写原因（按 onboarding「直连优先」补原因或改回直连）' % (f, n))
except Exception as e:
    warn('慢通道原因检查没跑完：%s' % type(e).__name__)
alltext = ''.join(open(f).read() for f in glob.glob(OPS + '/*.md') + glob.glob(OPS + '/projects/*.md'))
for f in sorted(os.listdir('/root/keys')):
    if '.bak' in f or f.endswith('.pub') or f == 'README.txt': continue
    stem = f.rsplit('.', 1)[0] if f.endswith('.txt') else f
    if stem not in alltext: warn('钥匙 /root/keys/%s 没在任何文档登记用途' % f)
lessons = OPS + '/LESSONS.md'
if os.path.exists(lessons):
    n = sum(1 for l in open(lessons) if l.startswith('- [ ]'))
    (warn if n else ok)('教训本待处理 %d 条' % n)
    extra = [l for l in open(lessons) if l.strip() and not l.startswith('- [') and not l.startswith('#') and '规则见仓库' not in l]
    if extra: warn('LESSONS.md 里有 %d 行不是条目（规则只能写在仓库 lessons/README.md）' % len(extra))
# 教训效果回查（2026-12-05 加，依据：用户 2026-12-05 21:37 北京，借鉴 Harness²）：已升格的规则之后有没有同类再现
try:
    sys.path.insert(0, OPS + '/bin'); import lesson_effect
    ls = lesson_effect.report(lesson_effect.main([]))
    (warn if any(l.startswith('无效') for l in ls) else ok)(ls[0])   # 已修订只是告知，不算警告（2026-12-07）
    for l in ls[1:9]: (warn if l.startswith('无效') else ok)(l[:160])
except Exception as e:
    warn('教训效果回查没跑完：%s' % type(e).__name__)
for f in glob.glob(OPS + '/projects/*.md'):
    rl = [l for l in open(f) if l.startswith('由负责本项目的 AI 处理')]
    if rl: warn('%s 夹了规则文字（应改成「规则见仓库 WORKFLOW.md」）' % os.path.basename(f))

# 3 仓库
STALE = 7
NODE20 = ['actions/checkout@v4', 'actions/setup-node@v4', 'pnpm/action-setup@v4', 'actions/cache@v4',
          'actions/upload-artifact@v4', 'actions/download-artifact@v4', 'actions/setup-python@v5']
class Skip(Exception): pass
def check_repo(c):
    name, repo = c[0], c[1].split('（')[0].strip()
    info = gh('/repos/' + repo)
    if not info: bad('%s 仓库读不到' % repo); return
    private = info['private']
    m = re.search(r'工作分支\s*([\w./-]+)', ' '.join(c))
    br = m.group(1) if m else info['default_branch']
    handoff = 'docs/handoff' if 'docs/handoff' in ' '.join(c) else 'handoff/state.md'
    for f in ('AGENTS.md', handoff):
        if gh('/repos/%s/contents/%s?ref=%s' % (repo, f, br)) is None: bad('%s@%s 缺 %s' % (name, br, f))
    runs = gh('/repos/%s/actions/runs?branch=%s&per_page=5' % (repo, br)) or {}
    done = [r for r in runs.get('workflow_runs', []) if r['status'] == 'completed']
    if done:
        r = done[0]
        if r['conclusion'] != 'success':
            bad('%s 主线 %s 最近一次编译 %s（%s）：主线红着，先修绿再合别的' % (name, br, r['conclusion'], r['name']))
        else: ok('%s 主线绿' % name)
    wfs = gh('/repos/%s/contents/.github/workflows?ref=%s' % (repo, br)) or []
    if not wfs: bad('%s 没有 CI 流程' % name)
    for w in wfs:
        txt = subprocess.run(['curl', '-s', w['download_url'], '-H', 'Authorization: token ' + TOKEN],
                             capture_output=True, text=True).stdout
        if not private and 'self-hosted' in txt and 'workflow_dispatch' not in txt:
            bad('%s 公开库 %s 用了服务器编译机（外人 PR 会在服务器跑代码）' % (name, w['name']))
        if private and re.search(r'runs-on:\s*macos', txt): warn('%s 私有库 %s 用 macOS（10 倍扣额度）' % (name, w['name']))
        if private and re.search(r'runs-on:\s*windows', txt): warn('%s 私有库 %s 用 Windows（2 倍扣额度，能交叉编译就换）' % (name, w['name']))
        old = [a for a in NODE20 if a in txt]
        if old: warn('%s %s 还在用旧版 action：%s（Node 20 已弃用）' % (name, w['name'], ', '.join(old)))
    prs = gh('/repos/%s/pulls?state=open&per_page=50' % repo) or []
    if PRS:
        for p_ in prs:
            body = p_.get('body') or ''
            who = re.search(r'负责[:：]\s*([^\n·|]+)', body)
            nxt = re.search(r'下一步[:：]\s*([^\n]+)', body)
            out.append('  %s #%d %s%s · %s · 负责 %s · 下一步 %s · %d 天前动过' % (
                name, p_['number'], '[草稿] ' if p_['draft'] else '', p_['title'][:30],
                p_['head']['ref'][:28], who.group(1).strip()[:20] if who else '未写',
                nxt.group(1).strip()[:40] if nxt else '未写', days_ago(p_['updated_at'])))
    nowho = ['#%d' % p_['number'] for p_ in prs if not re.search(r'负责[:：]', p_.get('body') or '')]
    if nowho: warn('%s 有 %d 个开着的 PR 没写「负责：」：%s（不知道谁在做，容易撞车或没人跟）' % (name, len(nowho), ' '.join(nowho)))
    stale = ['#%d' % p['number'] for p in prs if days_ago(p['updated_at']) > STALE]
    if stale: warn('%s 有 %d 个 PR 超过 %d 天没动：%s' % (name, len(stale), STALE, ' '.join(stale)))
    # 两个开着的 PR 改了同一批文件（多个 AI 同时干活时撞车）
    files = {}
    for pr in prs[:20]:
        fl = gh('/repos/%s/pulls/%d/files?per_page=100' % (repo, pr['number'])) or []
        files[pr['number']] = {f['filename'] for f in fl if not f['filename'].startswith('handoff/')}
    nums = sorted(files); pairs = []
    for i, a in enumerate(nums):
        for b in nums[i + 1:]:
            both = files[a] & files[b]
            if both: pairs.append('#%d↔#%d(%d)' % (a, b, len(both)))
    if pairs:
        warn('%s 有 %d 对开着的 PR 改了同样的文件（括号里是文件数）：%s。先说好合并顺序，后合的负责解决冲突' % (name, len(pairs), ' '.join(pairs)))
    st = gh('/repos/%s/commits?path=%s&sha=%s&per_page=1' % (repo, handoff, br)) or []
    mg = gh('/repos/%s/pulls?state=closed&base=%s&sort=updated&direction=desc&per_page=5' % (repo, br)) or []
    merged = [p['merged_at'] for p in mg if p.get('merged_at')]
    def ts(x): return datetime.datetime.strptime(x[:19], '%Y-%m-%dT%H:%M:%S')
    if st and merged and (ts(merged[0]) - ts(st[0]['commit']['committer']['date'])).total_seconds() > 300:
        warn('%s 合并后没更新交接 %s（最后合并 %s）' % (name, handoff, merged[0][:10]))

for c in rows:
    n0 = len(out)
    try: check_repo(c)
    except Skip:
        del out[n0:]; skipped.append(c[0])   # 这个仓库查到一半时间到：整个仓库算跳过，不报半截结果

# 4 服务器
def sh(cmd):
    try: return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=20).stdout.strip()
    except subprocess.TimeoutExpired: return ''
(ok if sh('systemctl is-active goxf-ci') == 'active' else bad)('编译机 goxf-ci ' + sh('systemctl is-active goxf-ci'))
(ok if sh('systemctl is-active goxf-eta') == 'active' else warn)('开编报时 goxf-eta ' + sh('systemctl is-active goxf-eta'))
(ok if sh('test -c /dev/null && echo y') == 'y' else bad)('/dev/null 是字符设备（被写成普通文件时编译机一启动就失败，2026-12-06 加）')
for line in sh("df --output=pcent,target / /data /data/ci 2>/dev/null | tail -n +2").splitlines():
    p, t = line.split(); v = int(p.rstrip('%'))
    (bad if v >= 90 else warn if v >= 80 else ok)('磁盘 %s 已用 %s' % (t, p))
try:
    j = json.loads(sh('vnstat --json m 2>/dev/null'))
    m = j['interfaces'][0]['traffic']['month'][-1]
    tb = (m['rx'] + m['tx']) / 1024 ** 4
    (bad if tb >= 2 else warn if tb >= 1 else ok)('本月流量 %.2f TB（每月 3TB；超 1TB 问用户，超 2TB 停编译机）' % tb)
except Exception: warn('流量读不到（vnstat）')

# 4b 服务器上的方法克隆是否和仓库一致
st = sh('git -C %s status --porcelain --untracked-files=no' % OPS)
sh('git -C %s fetch -q origin main' % OPS)
behind = sh('git -C %s rev-list --count HEAD..origin/main' % OPS)
if st: bad('服务器 /root/ops 有未提交的改动（方法文件不要直接在服务器改，走仓库 PR）：%s' % st.replace(chr(10), ' ')[:120])
elif behind not in ('', '0'): warn('服务器 /root/ops 落后仓库 %s 个提交（cron 每 30 分钟 pull，看 /var/log/ops-pull.log）' % behind)
else: ok('服务器 /root/ops 与仓库一致')

# 4c 过期占位（claim.py）
for f in glob.glob(OPS + '/locks/*.txt'):
    if time.time() - os.path.getmtime(f) > 3600:
        warn('占位超 1 小时没续：%s（%s）——问负责人还做不做，不做就 claim.py --release' % (os.path.basename(f), open(f).read().strip()))

# 4d 规则服务（MCP，可选；没部署就跳过）
MCP_KEY = '/root/keys/aiw-mcp-token.txt'
def mcp_post(body, sid=None):
    h = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
         'Authorization': 'Bearer ' + open(MCP_KEY).read().strip()}
    if sid: h['mcp-session-id'] = sid
    req = urllib.request.Request('http://127.0.0.1:8765/mcp', json.dumps(body).encode(), h)
    with urllib.request.urlopen(req, timeout=10) as r:
        txt = r.read().decode()
        data = [l[5:] for l in txt.splitlines() if l.startswith('data:')]
        return r.headers.get('mcp-session-id') or sid, json.loads(data[-1] if data else txt or 'null')
if os.path.exists(MCP_KEY):
    try:
        sid, _ = mcp_post({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
            'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'audit', 'version': '1'}}})
        mcp_post({'jsonrpc': '2.0', 'method': 'notifications/initialized'}, sid)
        _, r = mcp_post({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call',
                         'params': {'name': 'fingerprint', 'arguments': {}}}, sid)
        res = r['result']
        online = res.get('structuredContent') or json.loads(res['content'][0]['text'])
        online = online.get('result', online)
        want = fp(OPS + '/GLOBAL-RULES.md')
        (ok if online.get('global-rules') == want else bad)(
            '规则服务 global-rules 指纹 %s（仓库 %s）' % (online.get('global-rules'), want))
    except Exception as e:
        bad('规则服务读不到：%s（systemctl status aiw-mcp；回滚见私密说明）' % str(e)[:80])

# 4e 密码库：服务器密钥文件与库里是否都有、是否一致（清单在才查；只报条目名和状态，不碰值）
MANIFEST = OPS + '/projects/vault-manifest.json'
if os.path.exists(MANIFEST):
    try:
        r = subprocess.run(['/usr/local/bin/secret', 'manifest', 'check', MANIFEST],
                           capture_output=True, text=True, timeout=120)
        vrows = [l for l in r.stdout.splitlines() if l and not l.startswith(('不录', '合计'))]
        drift = [l for l in vrows if not l.startswith('一致')]
        for l in drift[:8]: warn('密码库：' + l[:100])
        if r.returncode not in (0, 8): warn('密码库体检出错：%s' % (r.stderr.strip()[:80]))
        elif not drift: ok('密码库：清单 %d 条与服务器文件一致' % len(vrows))
        m = json.load(open(MANIFEST))
        covered = {e.get('src') for e in m.get('entries', [])} | {x.get('src') for x in m.get('skip', [])}
        covered |= {p for e in m.get('entries', []) for p in (e.get('attach') or [])}
        for root, _, files in os.walk('/root/keys'):
            for f in files:
                p = os.path.join(root, f)
                if '.bak' in f or f.endswith('.pub') or f == 'README.txt' or p in covered: continue
                warn('钥匙 %s 没录进密码库清单，也没写不录原因（vault-manifest.json）' % p)
        # /root/.ssh 里的私钥文件也要进库（2026-12-05 加，依据：用户 2026-12-05 15:08 北京「密钥连同密钥文件都放进密码库」）
        for f in sorted(os.listdir('/root/.ssh')):
            p = '/root/.ssh/' + f
            if f.startswith(('authorized_keys', 'known_hosts', 'config')) or f.endswith('.pub') or p in covered: continue
            warn('SSH 私钥 %s 没录进密码库清单，也没写不录原因' % p)
    except Exception as e:
        warn('密码库体检没跑完：%s' % type(e).__name__)
# 4f 私密说明里的疑似密码值要有库条目（2026-12-05 加，依据同上：私密文件里的值改成「见密码库条目 <条目名>」）
try:
    mds = [OPS + '/' + f for f in ('local.md', 'machines.md', 'projects.md', 'HANDOFF.md', 'CHANGELOG-private.md')]
    mds += sorted(glob.glob(OPS + '/projects/*.md'))
    r = subprocess.run(['/usr/local/bin/secret', 'mdcheck'] + mds, capture_output=True, text=True, timeout=120)
    rows = [l for l in r.stdout.splitlines() if l.startswith('疑似值')]
    for l in rows[:8]: warn('私密说明：' + l.replace(OPS + '/', '')[:100] + '（录进库后把值换成「见密码库条目 <条目名>」）')
    if r.returncode not in (0, 8): warn('私密说明疑似值检查出错：%s' % r.stderr.strip()[:80])
    elif not rows: ok('私密说明里没有未入库的疑似密码值')
except Exception as e:
    warn('私密说明疑似值检查没跑完：%s' % type(e).__name__)

# 4g 密码库本机 API（2026-12-05 加，依据：用户 2026-12-05 15:41 北京批「工作流里 AI 查密码一律走 API」）
try:
    r = subprocess.run(['/usr/local/lib/aiw-vault/vault-api', 'status'], capture_output=True, text=True, timeout=30)
    st = json.loads(r.stdout or '{}')
    if st.get('active_seconds', -1) < 0: bad('密码库 API aiw-vault-api 没在跑（systemctl status aiw-vault-api）')
    elif not st.get('local_only'): bad('密码库 API 监听地址不是只有本机：%s' % ','.join(st.get('listen') or ['无']))
    elif st.get('status') != 'unlocked': bad('密码库 API 状态 %s（systemctl restart aiw-vault-api）' % st.get('status'))
    elif st.get('sync_age_seconds', 10 ** 9) > 900: warn('密码库 API 上次同步在 %d 分钟前（看 aiw-vault-api-watch.timer）' % (st['sync_age_seconds'] // 60))
    else: ok('密码库 API 在跑、只绑 %s、已解锁、%d 秒前同步' % (','.join(st['listen']), st['sync_age_seconds']), always=True)
except Exception as e:
    warn('密码库 API 检查没跑完：%s' % type(e).__name__)
# 4g2 密码库安装副本与仓库一致（2026-12-07 加，依据：教训「pull 不更新 /usr/local/lib/aiw-vault」）
try:
    import filecmp
    names = {'vault_api_serve.py': 'vault-api'}
    stale = []
    for f in sorted(glob.glob(OPS + '/bin/vault/*.py')) + [OPS + '/bin/vault/secret']:
        dst = '/usr/local/lib/aiw-vault/' + names.get(os.path.basename(f), os.path.basename(f))
        if not os.path.exists(dst) or not filecmp.cmp(f, dst, shallow=False): stale.append(os.path.basename(f))
    if stale: warn('密码库安装副本与仓库不一致：%s（按 docs/vault.md 的 install 命令重装）' % ','.join(stale)[:100])
    else: ok('密码库安装副本与仓库一致')
except Exception as e:
    warn('密码库安装副本检查没跑完：%s' % type(e).__name__)
# 4h 密码库目录过期（有目录才查；可选）
if os.path.exists(OPS + '/vault-catalog.md'):
    try:
        r = subprocess.run(['/usr/local/bin/secret', 'catalog', '--check'], capture_output=True, text=True, timeout=60)
        (ok if r.returncode == 0 else warn)('密码库目录' + ('是最新的' if r.returncode == 0 else '过期了（跑 secret catalog 重新生成）'))
    except Exception as e:
        warn('密码库目录检查没跑完：%s' % type(e).__name__)

# 4i 参考资料库（2026-12-05 加，依据：用户 2026-12-05 15:46 北京「每周体检：快照链接缺失、链接失效（限时、限量）给警告」）
try:
    sys.path.insert(0, OPS + '/bin'); import reflib
    rw = reflib.health(max_links=8 if BRIEF else 20, timeout=4 if BRIEF else 5, budget=15 if BRIEF else 40)
    for l in rw: warn(l[:160])
    if not rw: ok('参考资料 %d 条：快照齐全、抽查链接都通' % len(reflib.load()))
except Exception as e:
    warn('参考资料体检没跑完：%s' % type(e).__name__)

# 4j 二开同步上游（2026-12-08 加，依据：用户 2026-12-08 12:36 北京「可以」，见 docs/fork-sync.md）：同步停用、镜像落后、二开无台账
try:
    sys.path.insert(0, OPS + '/bin'); import forksync
    for lv, m in forksync.run(TOKEN, budget=int(os.environ.get('AUDIT_FORK_BUDGET', '30'))):
        (warn if lv == 'warn' else ok)(m[:200])
except Exception as e:
    warn('二开同步检查没跑完：%s' % type(e).__name__)

# 4k 初始化步骤 /init 与模板比对：复用 bin/init-publish.py 的段落起止和发布路径（2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批）
try:
    import importlib.util
    sp = importlib.util.spec_from_file_location('initpub', OPS + '/bin/init-publish.py'); ip = importlib.util.module_from_spec(sp); sp.loader.exec_module(ip)
    d = auditlib.init_drift(open(OPS + '/templates/OPENING.md', encoding='utf-8').read(), open(ip.DST, encoding='utf-8').read(), ip.START, ip.END)
    if d is None: warn('初始化步骤比对：模板或 %s 里找不到段落开头或结尾' % ip.DST)
    elif d: warn('初始化步骤 /init 与模板 templates/OPENING.md 有 %d 行对不上（第一处：%s…）：按模板改 local.md 后跑 bin/init-publish.py' % (len(d), d[0][:30]))
    else: ok('初始化步骤 /init 与模板 templates/OPENING.md 一致', always=True)
except Exception as e:
    warn('初始化步骤比对没跑完：%s' % type(e).__name__)

# 5 令牌
if token_exp:
    exp = datetime.datetime.strptime(token_exp[:19], '%Y-%m-%d %H:%M:%S')
    d = (exp.date() - NOW.date()).days
    (bad if d <= 7 else warn if d <= 21 else ok)('GitHub 令牌 %d 天后到期（%s）' % (d, token_exp[:10]))

if skipped: warn('GitHub 慢或超时，跳过 %d 个仓库的检查（%s）；要全量就设 AUDIT_DEADLINE=300 再跑' % (len(skipped), '、'.join(skipped)[:80]))
print('\n'.join(out))
probs = sum(1 for l in out if l.startswith('✖')); warns = sum(1 for l in out if l.startswith('⚠'))
print('合计：问题 %d，警告 %d' % (probs, warns))
