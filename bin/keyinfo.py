#!/usr/bin/env python3
"""看凭据文件长什么样，又不把钥匙带进上下文：python3 bin/keyinfo.py <文件>...
每个文件只打印：行数、非空行数、每行的长度、前缀类型（如 sk-、ghp_、eyJ、https://、纯十六进制、其他）、sha256 前 8 位。
不打印任何原文片段（包括「遮住一部分」的写法：遮挡靠正则，漏一处就泄露；2026-12-13 加，依据：教训 12-13 13:50 sed 遮挡打印，
凭据进上下文同类累计 12-01、12-05、12-10、12-11、12-13 多次）。"""
import hashlib, re, sys

PREFIX = (('sk-', 'sk-'), ('ghp_', 'ghp_'), ('github_pat_', 'github_pat_'), ('eyJ', 'jwt'), ('https://', 'https-url'),
          ('http://', 'http-url'), ('-----BEGIN', 'pem'), ('ssh-', 'ssh-pubkey'))


def kind(line):
    for p, name in PREFIX:
        if line.startswith(p):
            return name
    if re.fullmatch(r'[0-9a-fA-F]{16,}', line):
        return 'hex'
    if re.fullmatch(r'[A-Za-z0-9+/=_-]{16,}', line):
        return 'base64/token'
    return 'other'


def info(text):
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        t = line.strip()
        if t:
            out.append('  行%d 长度%d 类型%s sha8=%s' % (i, len(t), kind(t), hashlib.sha256(t.encode()).hexdigest()[:8]))
    return out


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    for f in sys.argv[1:]:
        try:
            lines = info(open(f, errors='replace').read())
        except OSError as e:
            print('%s：打不开（%s）' % (f, type(e).__name__)); continue
        print('%s：非空 %d 行' % (f, len(lines)))
        print('\n'.join(lines))
