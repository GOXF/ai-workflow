#!/usr/bin/env python3
"""私密追加类写入（教训 LESSONS.md、提醒 ALERTS.md）的统一入口：不管从哪台机器发起，都落到正本机（2026-12-27 加，
依据：用户 2026-12-27 18:10 北京「其他 AI 记教训的脚本默认写 A1，要改」）。

- 正本机（规则服务器，私密资料正本所在那台）：直接追加到 $AIW_OPS/<名>，收件箱里已有同一条（去掉勾选框和日期后相同）就跳过。
- 副本机（$AIW_OPS 下有 README-正本在*.md 标记，编译机等只放规则副本的机器）：不碰本机的同名文件，
  追加到 $AIW_OPS/outbox/<名>（同样去重）；正本机 bin/outbox-pull.py 定时经 SSH 收走、去重后追加进正本。
  老 AI 在副本机上直接 echo 追加进本机 LESSONS.md / ALERTS.md 的条目行（「- 」开头），take 时也一并挪进 outbox 收走，占位说明留下。
- AIW_CANONICAL=1/0 强制按正本/副本处理（测试或标记缺失时用）。
命令行（outbox-pull 经 SSH 把本文件当 stdin 在副本机上跑，不依赖副本机部署的版本）：
  privappend.py take [ops目录]          把 outbox 里待收的改名为 .taking-<戳> 并以 JSON 打印 {"stamp":…, "files":{名:[行…]}}
  privappend.py ack  [ops目录] <戳>     收好后删掉对应的 .taking-<戳>（没 ack 的下次 take 会再交一次，正本侧去重兜底）"""
import fcntl, glob, json, os, re, sys, time

NAMES = ('LESSONS.md', 'ALERTS.md')          # 只认这几个收件箱，别的名字一律拒绝
MARKER = 'README-正本在*.md'
HEAD = re.compile(r'^- (\[[ xX]\] )?\d{4}-\d{2}-\d{2} \d{2}:\d{2} 北京 · ')


def ops(base=None):
    return base or os.environ.get('AIW_OPS', '/root/ops')


def is_canonical(base=None):
    v = os.environ.get('AIW_CANONICAL')
    if v in ('0', '1'):
        return v == '1'
    return not glob.glob(os.path.join(ops(base), MARKER))


def key(line):
    """去重用：去掉勾选框和「日期 北京 · 」，同一条换个时间重记也算重复。"""
    line = ' '.join(line.split())
    return HEAD.sub('', line, count=1)


def _locked_append(path, lines):
    """加锁读一遍再追加，返回真正写进去的行。"""
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    while True:
        f = open(path, 'a+', encoding='utf-8')
        fcntl.flock(f, fcntl.LOCK_EX)
        try:   # 等锁期间文件被 take 改名走了，就重开新文件，免得写进已收走的那份
            if os.stat(path).st_ino == os.fstat(f.fileno()).st_ino:
                break
        except FileNotFoundError:
            pass
        f.close()
    with f:
        f.seek(0)
        text = f.read()
        seen = {key(l) for l in text.splitlines() if l.strip()}
        new = []
        for l in lines:
            l = l.rstrip('\n')
            if l.strip() and key(l) not in seen:
                seen.add(key(l)); new.append(l)
        if new:
            f.write(('\n' if text and not text.endswith('\n') else '') + '\n'.join(new) + '\n')
            f.flush(); os.fsync(f.fileno())
        return new


def append(name, line, base=None, canonical=None):
    """返回 (状态, 路径)：added / dup（正本）、queued / queued-dup（副本机 outbox）。"""
    if name not in NAMES:
        raise ValueError('只能写 %s' % ' / '.join(NAMES))
    canon = is_canonical(base) if canonical is None else canonical
    path = os.path.join(ops(base), name) if canon else os.path.join(ops(base), 'outbox', name)
    added = _locked_append(path, [line])
    return ('added' if canon else 'queued') if added else ('dup' if canon else 'queued-dup'), path


def sweep(src, box):
    """副本机上老 AI 直接 echo 追加到本机 LESSONS.md / ALERTS.md 的条目行（「- 」开头）挪进 outbox，占位说明留下。"""
    if not os.path.exists(src):
        return 0
    with open(src, 'r+', encoding='utf-8') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        lines = f.read().splitlines()
        got = [l for l in lines if l.startswith('- ')]
        if got:
            _locked_append(box, got)
            f.seek(0); f.truncate(); f.write(''.join(l + '\n' for l in lines if not l.startswith('- ')))
        return len(got)


def take(base=None):
    if is_canonical(base):   # 正本机上跑会把正本收件箱扫走，拒绝
        raise SystemExit('✖ %s 是正本机，不能 take' % ops(base))
    box = os.path.join(ops(base), 'outbox')
    stamp = time.strftime('%Y%m%d%H%M%S')
    files = {}
    for name in NAMES:
        sweep(os.path.join(ops(base), name), os.path.join(box, name))
        p = os.path.join(box, name)
        if os.path.exists(p):
            with open(p, 'a+', encoding='utf-8') as f:   # 和 append 用同一把锁，改名期间没人写一半
                fcntl.flock(f, fcntl.LOCK_EX)
                os.rename(p, '%s.taking-%s' % (p, stamp))
        lines = []
        for q in sorted(glob.glob(p + '.taking-*')):      # 含以前没 ack 的
            lines += [l for l in open(q, encoding='utf-8').read().splitlines() if l.strip()]
        if lines:
            files[name] = lines
    return {'stamp': stamp, 'files': files}


def ack(stamp, base=None):
    n = 0
    for name in NAMES:
        for q in glob.glob(os.path.join(ops(base), 'outbox', name + '.taking-*')):
            if q.rsplit('-', 1)[1] <= stamp:
                os.remove(q); n += 1
    return n


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['take']:
        print(json.dumps(take(a[1] if len(a) > 1 else None), ensure_ascii=False))
    elif a[:1] == ['ack'] and len(a) >= 2:
        print('acked %d' % ack(a[-1], a[1] if len(a) > 2 else None))
    else:
        print(__doc__); sys.exit(1)
