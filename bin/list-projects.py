#!/usr/bin/env python3
# 列出已登记项目和 GOXF 上未登记的自建仓库（不含 fork、-releases）
import json, re, urllib.request
P = '/root/ops/projects.md'
t = open('/root/keys/github-pat.txt').read().strip()
s = open(P).read()
reg = set(re.findall(r'GOXF/([\w.-]+)', s))
print('一、已登记项目（项目名 | 仓库 | 机器）')
for l in s.splitlines():
    if l.startswith('|') and 'GOXF/' in l:
        c = [x.strip() for x in l.split('|')]
        print('  ' + ' | '.join([c[1], c[2], c[5]]))
rs, p = [], 1
while True:
    u = 'https://api.github.com/user/repos?affiliation=owner&per_page=100&page=%d' % p
    q = urllib.request.Request(u, headers={'Authorization': 'Bearer ' + t})
    try:
        d = json.load(urllib.request.urlopen(q))
    except Exception as e:
        print('二、未登记仓库没列出：GitHub 请求失败（%s），令牌可能过期，告诉用户' % e)
        rs = None
        break
    if not d:
        break
    rs += d
    p += 1
if rs is not None:
    print('二、GOXF 上未登记的自建仓库（名称 | 可见性 | 最后推送）')
for r in sorted(rs or [], key=lambda r: r['pushed_at'], reverse=True):
    n = r['name']
    if r['fork'] or n in reg or n.endswith('-releases'):
        continue
    print('  ' + ' | '.join([n, '私有' if r['private'] else '公开', r['pushed_at'][:10]]))
print('三、新建项目')
