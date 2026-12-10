"""secret catalog [输出.md] [--check]：生成密码库目录（只有名字和说明，绝不含任何值）。

依据：用户 2026-12-05 15:17 北京要导一份 md；15:41 北京批「导出一份不含任何密码值的 md 目录」。
每条写：条目名、类型、uri、用户名有/无（不写用户名本身）、用途、来源路径、录入日期、附件文件名。
notes 只取「用途：」「来源：」「日期：」这几个字段（secret 写入时的固定格式），解析不到就不写；
password、totp、私钥、自定义字段、notes 其余内容一概不读进目录。
写出前自扫：库里每个 password / totp / 私钥 / 隐藏字段值（6 位以上）都不能出现在目录里，再跑 mdcheck 规则；
任一命中就不写文件、退出码 6，只报命中个数。默认输出 /root/ops/vault-catalog.md（权限 600，不进仓库）。
--check：只比对现有目录与库是否一致（忽略生成时间），过期退出码 8，给体检用。
--scan：只对现有目录文件再自扫一次（复制给别人前用），命中退出码 6。
"""
import hashlib, os, re, sys
from collections import defaultdict
import vaultlib as V

DEFAULT_OUT = os.environ.get('SECRET_CATALOG', os.path.join(os.environ.get('AIW_OPS', '/root/ops'), 'vault-catalog.md'))
TYPES = {1: '登录', 2: '安全笔记', 3: '卡片', 4: '身份', 5: 'SSH 密钥'}
NOTE_KEYS = ('用途', '来源', '日期')


def note_fields(notes):
    """从 notes 里取「用途/来源/日期」；只认 secret 写入的「键：值；」格式，取不到就不给。"""
    out = {}
    first = (notes or '').split('\n', 1)[0]
    for part in re.split(r'[；;]', first):
        if '：' not in part:
            continue
        k, v = part.split('：', 1)
        k, v = k.strip(), v.strip()
        if k in NOTE_KEYS and v and k not in out:
            if k == '来源':
                v = v.split('（', 1)[0].strip()
            out[k] = v[:120]
    return out


def secret_values(items):
    vals = set()
    for i in items:
        lg = i.get('login') or {}
        vals.update(v for v in (lg.get('password'), lg.get('totp')) if v)
        sk = i.get('sshKey') or {}
        if sk.get('privateKey'):
            vals.add(sk['privateKey'])
            vals.update(l for l in sk['privateKey'].splitlines() if len(l) >= 16 and 'PRIVATE KEY' not in l)
        vals.update(f.get('value') for f in i.get('fields') or [] if f.get('value') and f.get('type') == 1)
        card = i.get('card') or {}
        vals.update(v for v in (card.get('number'), card.get('code')) if v)
    return {v for v in vals if isinstance(v, str) and len(v.strip()) >= 6}


def folder_names(bw):
    return {f.get('id'): f.get('name') for f in bw.jlist('folders')}


def render(items, folders, stamp):
    groups = defaultdict(list)
    for i in items:
        groups[folders.get(i.get('folderId')) or '（无文件夹）'].append(i)
    n_att = sum(len(i.get('attachments') or []) for i in items)
    lines = ['# 密码库目录（不含任何值）', '',
             '生成：%s · 条目 %d · 附件 %d · 文件夹 %d' % (stamp, len(items), n_att, len(groups)),
             '取值：服务器上 `secret <条目名> [password|username|totp|item]`、'
             '`secret <条目名> attachment <文件名> <输出路径>`；网页：组织「GOXF 服务器」。', '']
    for g in sorted(groups):
        lines += ['## %s（%d）' % (g, len(groups[g])), '',
                  '| 条目名 | 类型 | uri | 用户名 | 用途 | 来源 | 录入日期 | 附件 |', '|---|---|---|---|---|---|---|---|']
        for i in sorted(groups[g], key=lambda x: x.get('name') or ''):
            nf = note_fields(i.get('notes'))
            lg = i.get('login') or {}
            atts = ', '.join(a.get('fileName') or '?' for a in i.get('attachments') or []) or '无'
            row = [i.get('name') or '', TYPES.get(i.get('type'), str(i.get('type'))), V.first_uri(i),
                   '有' if lg.get('username') else '无', nf.get('用途', ''), nf.get('来源', ''),
                   nf.get('日期', ''), atts]
            lines.append('| ' + ' | '.join(c.replace('|', '\\|').replace('\n', ' ') for c in row) + ' |')
        lines.append('')
    return '\n'.join(lines)


def leaks(text, items):
    """→ 命中个数：库里的值出现在目录里，或 mdcheck 规则认为是疑似值、又不是条目名。"""
    n = sum(1 for v in secret_values(items) if v in text)
    import secret_mdcheck as D
    names = {hashlib.sha256((i.get('name') or '').encode()).hexdigest() for i in items}
    for line in text.splitlines():
        n += sum(1 for v in D.candidates(line) if hashlib.sha256(v.encode()).hexdigest() not in names)
    return n


def body(text):
    return '\n'.join(l for l in text.splitlines() if not l.startswith('生成：')).rstrip()


def run(bw, args):
    check, scan = '--check' in args, '--scan' in args
    args = [a for a in args if a not in ('--check', '--scan')]
    out = args[0] if args else DEFAULT_OUT
    bw.sync()
    items = bw.items()
    if scan:
        k = leaks(open(out, encoding='utf-8').read(), items)
        print('自扫 %s：%d 处疑似值' % (out, k))
        sys.exit(V.EXIT_VERIFY if k else 0)
    text = render(items, folder_names(bw), V.beijing_now())
    if check:
        try:
            old = open(out, encoding='utf-8').read()
        except OSError:
            print('目录不存在：%s' % out)
            sys.exit(V.EXIT_DRIFT)
        same = body(old) == body(text)
        print('目录%s：%s' % ('是最新的' if same else '过期了（跑 secret catalog 重新生成）', out))
        sys.exit(0 if same else V.EXIT_DRIFT)
    k = leaks(text, items)
    if k:
        V.die('自扫发现 %d 处疑似值，没写文件' % k, V.EXIT_VERIFY)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(text.rstrip() + '\n')
    print('已写目录：%s（条目 %d，自扫 0 处疑似值）' % (out, len(items)))
