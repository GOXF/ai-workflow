#!/usr/bin/env python3
"""正本机定时收副本机 outbox 里的教训、提醒（2026-12-27 加，配 bin/privappend.py；依据：用户 2026-12-27 18:10 北京
「其他 AI 记教训的脚本默认写 A1，要改」）。
副本机上跑 lesson-add.py、prwatch 等写进的是 $AIW_OPS/outbox/<名>；本脚本经 SSH 把 privappend.py 当 stdin 送过去跑 take，
收回的行按 privappend 的规则去重后追加进本机正本，再 ack 删掉副本机上收走的部分。只用正本机已有的 SSH 钥匙，副本机不需要任何新钥匙。
机器清单放私密文件 $AIW_OPS/outbox-hosts.json（不进仓库）：
  [{"name": "<机器名>", "ssh": "<用户>@<地址>", "key": "<本机私钥路径>", "sudo": true, "ops": "/root/ops"}]
用法：outbox-pull.py [--only 机器名] [--dry-run]（cron 每 10 分钟；--dry-run 只 take 并打印条数，不写正本、不 ack，
  下次 take 会连同这次收的一起再交）。退出码：0 全部成功，1 有机器连不上或出错（其余照收），2 本机不是正本机。"""
import argparse, fcntl, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import privappend as pa

SRC = os.path.join(HERE, 'privappend.py')


def hosts(base):
    p = os.environ.get('OUTBOX_HOSTS') or os.path.join(base, 'outbox-hosts.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else []


def remote(h, *args, timeout=60):
    cmd = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15']
    if h.get('key'):
        cmd += ['-i', h['key']]
    rc = ['python3', '-', *args]
    cmd += [h['ssh'], ' '.join((['sudo', '-n'] if h.get('sudo') else []) + rc)]
    r = subprocess.run(cmd, input=open(SRC, encoding='utf-8').read(), capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError('ssh 退出 %d：%s' % (r.returncode, (r.stderr or '').strip()[-200:]))
    return r.stdout


def pull(h, base, dry=False):
    got = json.loads(remote(h, 'take', h.get('ops', '/root/ops')))
    out = []
    for name, lines in got['files'].items():
        if name not in pa.NAMES:
            continue
        added = [] if dry else pa._locked_append(os.path.join(base, name), lines)
        out.append('%s %d 行，新增 %d' % (name, len(lines), len(added)))
    if got['files'] and not dry:
        remote(h, 'ack', h.get('ops', '/root/ops'), got['stamp'])
    return '；'.join(out) or '无'


def main(argv=None):
    ap = argparse.ArgumentParser(description='收副本机 outbox 进正本')
    ap.add_argument('--only'); ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)
    base = pa.ops()
    if not pa.is_canonical(base):
        print('✖ 本机 %s 有「README-正本在*.md」标记，不是正本机，不收' % base); return 2
    lock = open(os.environ.get('OUTBOX_LOCK', '/var/tmp/outbox-pull.lock'), 'w')
    fcntl.flock(lock, fcntl.LOCK_EX)
    bad = 0
    for h in hosts(base):
        if a.only and h['name'] != a.only:
            continue
        try:
            print('%s：%s' % (h['name'], pull(h, base, a.dry_run)))
        except Exception as e:
            bad += 1
            print('✖ %s：%s' % (h['name'], type(e).__name__ + ' ' + str(e)[:200]), file=sys.stderr)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
