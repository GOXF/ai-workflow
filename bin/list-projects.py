#!/usr/bin/env python3
# 列出已登记项目和 GOXF 上未登记的仓库：自建、fork（注明上游）分两组，不含 -releases
# （2026-12-06 改，取代原来的「跳过所有 fork」，依据：用户纠正，未登记的 fork 选不到，用户 2026-12-06 12:04 北京批）
import os
import json, re, urllib.request
P = os.path.join(os.environ.get('AIW_OPS', '/root/ops'), 'projects.md')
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


def upstream(n):
    q = urllib.request.Request('https://api.github.com/repos/GOXF/' + n, headers={'Authorization': 'Bearer ' + t})
    try:
        return json.load(urllib.request.urlopen(q)).get('parent', {}).get('full_name', '上游未知')
    except Exception:
        return '上游未知'


left = [r for r in sorted(rs or [], key=lambda r: r['pushed_at'], reverse=True)
        if r['name'] not in reg and not r['name'].endswith('-releases')]
for title, grp in (('GOXF 上还没登记的自建仓库（选了要先登记）：', [r for r in left if not r['fork']]),
                   ('GOXF 上还没登记的 fork（选了要先登记）：', [r for r in left if r['fork']])):
    if rs is None or not grp:
        continue
    print()
    print(title)
    for r in grp:
        k += 1
        up = '，fork 自 ' + upstream(r['name']) if r['fork'] else ''
        print('%d. %s（%s%s，最后更新 %s）' % (k, r['name'], '私有' if r['private'] else '公开', up, r['pushed_at'][:10]))
print()
print('%d. 新建项目' % (k + 1))
