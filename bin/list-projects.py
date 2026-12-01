#!/usr/bin/env python3
# 列出已登记项目和 GOXF 上未登记的自建仓库（不含 fork、-releases）
import json, re, urllib.request
P = '/root/ops/projects.md'
t = open('/root/keys/github-pat.txt').read().strip()
s = open(P).read()
reg = set(re.findall(r'GOXF/([\w.-]+)', s))
# 输出格式固定：一个项目一行、全局连续编号，转给用户时原样照贴，不要并成一段
k = 0
print('已登记的项目：')
for l in s.splitlines():
    if l.startswith('|') and 'GOXF/' in l:
        c = [x.strip() for x in l.split('|')]
        k += 1
        print('%d. %s（机器：%s）' % (k, c[1], c[5]))
rs, p = [], 1
while True:
    u = 'https://api.github.com/user/repos?affiliation=owner&per_page=100&page=%d' % p
    q = urllib.request.Request(u, headers={'Authorization': 'Bearer ' + t})
    try:
        d = json.load(urllib.request.urlopen(q))
    except Exception as e:
        print(); print('未登记仓库没列出：GitHub 请求失败（%s），令牌可能过期，告诉用户' % e)
        rs = None
        break
    if not d:
        break
    rs += d
    p += 1
if rs is not None:
    print()
    print('GOXF 上还没登记的仓库（选了要先登记）：')
for r in sorted(rs or [], key=lambda r: r['pushed_at'], reverse=True):
    n = r['name']
    if r['fork'] or n in reg or n.endswith('-releases'):
        continue
    k += 1
    print('%d. %s（%s，最后更新 %s）' % (k, n, '私有' if r['private'] else '公开', r['pushed_at'][:10]))
print()
print('%d. 新建项目' % (k + 1))
