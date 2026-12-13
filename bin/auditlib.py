#!/usr/bin/env python3
"""体检（bin/audit.py）用的小函数，拆出来好写离线测试（tests/test_auditlib.py）。"""
import os, posixpath, re

# 服务器路径：projects/… 或 /root/… 开头；前面紧跟「仓库」两字的是仓库里的文件，不算
_PATH = re.compile(r'(?<![\w/.\-])((?:/root/[\w.\-/]+|projects/[\w.\-/]+)\.md)')


def note_paths(cell, ops=None):
    ops = ops or os.environ.get('AIW_OPS', '/root/ops')
    """projects.md 最后一列「私密说明」→ 要在服务器上存在的文件绝对路径列表。
    按这一列写的位置找，不用项目显示名拼（显示名可能带「（青史）」之类）；
    写的是「仓库 AGENTS.md」这类非服务器位置时返回 []，不报缺失（2026-12-07 加）。"""
    out = []
    for m in _PATH.finditer(cell):
        if cell[:m.start()].rstrip().endswith('仓库'):
            continue
        p = m.group(1)
        join = posixpath.join if str(ops).startswith('/') else os.path.join
        out.append(p if p.startswith('/') else join(ops, p))
    return out


def check_notes(rows, ops=None, exists=os.path.exists):
    ops = ops or os.environ.get('AIW_OPS', '/root/ops')
    """[(级别, 消息)]：级别 warn/ok。rows 是 projects.md 拆好的列。"""
    res = []
    for c in rows:
        name, paths = c[0], note_paths(c[-1], ops)
        if not paths:
            res.append(('ok', '项目 %s 私密说明不在服务器（%s）' % (name, c[-1][:30])))
            continue
        miss = [p for p in paths if not exists(p)]
        for p in miss:
            res.append(('warn', '项目 %s 没有私密说明 %s' % (name, os.path.relpath(p, ops).replace(os.sep, '/') if p.startswith(ops) else p)))
        if not miss:
            res.append(('ok', '项目 %s 私密说明在' % name))
    return res


# 只能走慢通道却没写原因（2026-12-08 加，依据：用户 2026-12-08 10:14 北京纠正，见 onboarding「直连优先」）
_SLOW = re.compile(r'(只能|只用|只走|默认用?)\s*(WebSSH|网页控制台|网页终端|慢通道)', re.I)
_WHY = re.compile(r'原因|因为|报错|拒绝|refused|timed? ?out|超时|不通', re.I)


def slow_only(files):
    """[(文件名, 行号, 行首)]：写了只能/默认 WebSSH 等慢通道、同一行却没写原因的行。files: {名字: 文本}。"""
    res = []
    for name, text in sorted(files.items()):
        for i, line in enumerate(text.splitlines(), 1):
            if _SLOW.search(line) and not _WHY.search(line):
                res.append((name, i, line.strip()[:40]))
    return res


# 初始化步骤 /init 与模板比对（2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批）
_PH = re.compile(r'<[^<>\n]{1,20}>')


def init_drift(template, published, start, end):
    """模板 templates/OPENING.md 与已发布 init.txt 各取 start..end 段（同 bin/init-publish.py 的取法），
    模板每个非空行把占位符当通配，在已发布段里找不到同样的行就列出来。返回 [模板行]；找不到段落返回 None。"""
    def seg(t):
        i = t.find(start); j = t.find(end, i) if i >= 0 else -1
        return None if i < 0 or j < 0 else t[i:j + len(end)]
    a, b = seg(template), seg(published)
    if a is None or b is None:
        return None
    pub = [l.strip() for l in b.splitlines() if l.strip()]
    out = []
    for l in (x.strip() for x in a.splitlines()):
        if not l:
            continue
        pat = re.compile('.+?'.join(re.escape(x) for x in _PH.split(l)) + r'\Z')
        if not any(pat.match(p) for p in pub):
            out.append(l)
    return out
