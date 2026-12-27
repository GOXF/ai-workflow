#!/usr/bin/env python3
"""服务器 /root/ops 的定时拉取（取代 cron 里裸的 git pull --ff-only；2026-12-11 加，依据：教训「在服务器直接改进仓库的文件」2026-12-07、2026-12-11 各一次）。
行为：先看有没有已跟踪文件被改（方法文件不该在服务器直接改，规则只在仓库，走 PR）；有就往 ALERTS.md 追加一行提醒（同一批文件只提醒一次），
然后照常 git pull --ff-only；拉取因本地改动被拦时同样提醒。只提醒不动文件，不自己 stash 或还原（别人可能正在改）。
用法：ops-pull.py（cron 每 30 分钟）。环境变量：AIW_OPS 仓库目录（默认 /root/ops）、OPS_PULL_ALERTS 提醒文件、OPS_PULL_STATE 去重状态文件。"""
import datetime, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privappend

OPS = os.environ.get('AIW_OPS', '/root/ops')
ALERTS = os.environ.get('OPS_PULL_ALERTS')  # 不设：经 privappend 写正本 ALERTS.md（副本机进 outbox，2026-12-27 改）
STATE = os.environ.get('OPS_PULL_STATE', '/var/tmp/ops-pull-alert.state')


def git(*args):
    return subprocess.run(['git', '-C', OPS, *args], capture_output=True, text=True)


def dirty_tracked():
    """已跟踪文件里被改的（不算没跟踪的新文件）。"""
    out = git('status', '--porcelain', '--untracked-files=no').stdout
    return sorted(l[3:].strip() for l in out.splitlines() if l.strip())


def blocked_files(stderr):
    """拉取报「本地改动会被覆盖」时列出的文件名。"""
    m = re.search(r'would be overwritten by merge:\n((?:\t.*\n)+)', stderr or '')
    return sorted(l.strip() for l in m.group(1).splitlines()) if m else []


def alert(kind, files, now=None):
    sig = kind + ':' + ','.join(files)
    try:
        seen = open(STATE).read().splitlines()
    except OSError:
        seen = []
    if sig in seen:
        return False
    t = (now or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))).strftime('%Y-%m-%d %H:%M')
    msg = {'dirty': '服务器 /root/ops 有人直接改了进仓库的文件', 'blocked': '服务器 /root/ops 拉取被本地改动挡住'}[kind]
    line = f"- {t} 北京 · {msg}：{' '.join(files)[:200]}。规则只在仓库、走 PR；请改的人记一条教训并把改动还原或补进 PR（本脚本只提醒，不动文件）"
    if ALERTS:
        with open(ALERTS, 'a') as f:
            f.write(line + '\n')
    else:
        privappend.append('ALERTS.md', line, base=OPS)
    with open(STATE, 'a') as f:
        f.write(sig + '\n')
    return True


def main():
    files = dirty_tracked()
    if files:
        alert('dirty', files)
    r = git('pull', '-q', '--ff-only')
    if r.returncode != 0:
        sys.stderr.write(r.stderr)
        b = blocked_files(r.stderr)
        if b:
            alert('blocked', b)
    elif not files:
        try:
            os.remove(STATE)
        except OSError:
            pass
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
