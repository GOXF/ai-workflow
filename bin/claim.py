#!/usr/bin/env python3
"""开工前认领：先查有没有人在做，没有就占位。
用法：
  claim.py <仓库|-> "<关键词 空格分隔>" --who <工具/账号> --eta <北京时间>   查 + 占位
  claim.py --list                    看所有占位
  claim.py --release <占位文件名>     做完或已开草稿 PR 后释放
  claim.py --renew <占位文件名>       还在做，续 1 小时
查重范围：仓库开着的 PR 标题/正文/分支名，和服务器 /root/ops/locks/ 里的占位。
退出码：0 已占位；1 有人在做（打印是谁）；2 用法错误。
占位超过 1 小时没续算过期，体检会报，可以接手但要先在 PR 或占位里留言。"""
import json, os, re, sys, time, urllib.request
OPS = os.environ.get('OPS') or os.environ.get('AIW_OPS', '/root/ops')
LOCKS = OPS + '/locks'
os.makedirs(LOCKS, exist_ok=True)
a = sys.argv[1:]
def opt(k):
    return a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else ''
if not a or a[0] in ('-h', '--help'):
    print(__doc__); sys.exit(2)
if a[0] == '--list':
    for f in sorted(os.listdir(LOCKS)):
        p = os.path.join(LOCKS, f)
        h = (time.time() - os.path.getmtime(p)) / 3600
        print('%s · %s%s' % (f, open(p).read().strip(), ' · 已过期' if h > 1 else ''))
    sys.exit(0)
if a[0] == '--renew':
    os.utime(os.path.join(LOCKS, os.path.basename(a[1]))); print('已续期', a[1]); sys.exit(0)
if a[0] == '--release':
    os.remove(os.path.join(LOCKS, os.path.basename(a[1]))); print('已释放', a[1]); sys.exit(0)
if len(a) < 2 or not opt('--who'):
    print(__doc__); sys.exit(2)
repo, words = a[0], [w.lower() for w in a[1].split() if w]
hits = []
for f in os.listdir(LOCKS):
    txt = open(os.path.join(LOCKS, f)).read()
    if any(w in (f + txt).lower() for w in words):
        hits.append('占位 %s：%s' % (f, txt.strip()))
if repo != '-':
    t = open('/root/keys/github-pat.txt').read().strip()
    u = 'https://api.github.com/repos/%s/pulls?state=open&per_page=100' % repo
    try:
        prs = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'Authorization': 'Bearer ' + t})))
    except Exception as e:
        print('查 PR 失败（%s），先别开工，告诉用户' % e); sys.exit(1)
    for p in prs:
        hay = ' '.join([p['title'], p.get('body') or '', p['head']['ref']]).lower()
        if any(w in hay for w in words):
            who = re.search(r'负责[:：]\s*([^\n·|]+)', p.get('body') or '')
            hits.append('PR #%d %s · 负责 %s' % (p['number'], p['title'], who.group(1).strip() if who else '没写'))
if hits:
    print('✖ 可能已有人在做，先看这些再决定（接手要先留言，或换任务）：')
    for h in hits: print('  ' + h)
    sys.exit(1)
slug = re.sub(r'[^\w-]+', '-', '%s__%s' % (repo.replace('/', '_'), '-'.join(words)))[:80]
fd = os.open(os.path.join(LOCKS, slug + '.txt'), os.O_CREAT | os.O_EXCL | os.O_WRONLY)  # 原子：两人同时抢，只有一个成功
os.write(fd, ('负责 %s · 预计 %s · 认领于 %s 北京\n' % (opt('--who'), opt('--eta') or '未写', time.strftime('%Y-%m-%d %H:%M', time.gmtime(time.time() + 8 * 3600)))).encode())
os.close(fd)
print('✔ 已占位 %s.txt。马上开草稿 PR（GitHub 不让开没有提交的 PR，先 git commit --allow-empty 推一个空提交；正文写「负责：」，2026-12-09 加），PR 开好后 --release 这个占位；没有仓库的任务做完再释放。' % slug)
