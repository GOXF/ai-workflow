#!/usr/bin/env python3
"""教训效果回查（2026-12-05 加，依据：用户 2026-12-05 21:37 北京，借鉴 Harness² experience() 的效果判定）。
对 lessons/archive.md 里已升格（「→ 规则：」）的每条，看升格之后有没有点名同一份文件同一节的教训再出现：
  无效 —— 升格后又出现同类教训或反例（按 lessons/README「反例」流程提给用户）
  有效 —— 升格满 WINDOW 天，没有同类再现（弱证据：只说明没再踩，不证明规则起了作用）
  未观察到 —— 升格不满 WINDOW 天
「同类」是粗筛：同一文件名 + 同一节名（「」里的字或节号）。体检只报，结论由人看原文定。
用法：python3 bin/lesson_effect.py [archive.md] [后来的教训文件…]（默认服务器 /root/ops 的 archive、LESSONS-done、LESSONS）"""
import datetime, re, sys

WINDOW = 14
FILES = ('GLOBAL-RULES', 'WORKFLOW', 'onboarding', 'AGENTS', 'CI.md', 'lessons/README', 'skills.md', 'docs/')
DATE = re.compile(r'(20\d\d-\d\d-\d\d)')
QUOTE = re.compile(r'「([^」]{2,30})」')


def targets(text):
    """「→ 规则：A；规则：B；代码：C」里取出 A、B（只认规则）。"""
    m = text.split('→', 1)
    if len(m) < 2:
        return []
    return [x.strip() for x in re.findall(r'规则：([^；;]+)', m[1])]


def key(target):
    """(文件, [节名…])：文件取说法里最先出现的那个；节名取「」里的字，没有就取文件后第一个词
    （「Hark 小节X」取 X），去掉括号里的补充说明和「取代「旧说法」」。"""
    target = re.sub(r'取代「[^」]*」', '', target)
    pos = [(target.find(x), x) for x in FILES if x in target]
    if not pos:
        return None
    f = min(pos)[1]
    secs = QUOTE.findall(target)
    if not secs:
        rest = target.split(f, 1)[1].lstrip('.md').strip(' ·：:')
        rest = re.split(r'[（(，,；]', rest)[0].strip()
        rest = re.sub(r'^Hark\s*(小节)?', '', rest).strip()
        w = rest.split()
        secs = [' '.join(w[:2]) if w and len(w[0]) < 2 else (w[0] if w else '')]
    return f, [s for s in secs if s]


def rules(archive_text):
    """返回 [(升格日期, 规则说法, key)]。升格日期取所在「## <日期> 处理/汇总」小节的日期，没有就取条目日期。"""
    out, sec_date = [], None
    for line in archive_text.splitlines():
        if line.startswith('## '):
            d = DATE.search(line); sec_date = d.group(1) if d else None
            continue
        if not line.startswith('- [x]') or '→ 规则' not in line:
            continue
        d = sec_date or (DATE.search(line).group(1) if DATE.search(line) else None)
        for t in targets(line):
            k = key(t)
            if d and k and k[1]:
                out.append((d, t, k))
    return out


def later(lines):
    out = []
    for l in lines:
        if l.startswith('- ['):
            d = DATE.search(l)
            if d:
                out.append((d.group(1), l))
    return out


def judge(rule_list, lesson_list, today):
    res = []
    for d, t, (f, secs) in rule_list:
        hits = [(ld, l) for ld, l in lesson_list
                if ld > d and f in l and any(s in l for s in secs)]
        age = (today - datetime.date.fromisoformat(d)).days
        v = '无效' if hits else ('有效' if age >= WINDOW else '未观察到')
        res.append((v, d, t, hits))
    return res


def report(res):
    n = {v: sum(1 for r in res if r[0] == v) for v in ('有效', '无效', '未观察到')}
    lines = ['教训效果回查：有效 %(有效)d、无效 %(无效)d、未观察到 %(未观察到)d（同类按文件+节名粗筛）' % n]
    for v, d, t, hits in res:
        if v == '无效':
            lines.append('无效：%s 升格的「%s」之后又有 %d 条同类教训（最近 %s）→ 按反例流程提'
                         % (d, t[:40], len(hits), max(h[0] for h in hits)))
    return lines


def main(argv):
    ops = '/root/ops'
    arch = argv[0] if argv else ops + '/lessons/archive.md'
    rest = argv[1:] or [ops + '/LESSONS-done.md', ops + '/LESSONS.md']
    lessons = []
    for p in rest:
        try:
            lessons += later(open(p, encoding='utf-8').read().splitlines())
        except OSError:
            pass
    res = judge(rules(open(arch, encoding='utf-8').read()), lessons, datetime.date.today())
    return res


if __name__ == '__main__':
    print('\n'.join(report(main(sys.argv[1:]))))
