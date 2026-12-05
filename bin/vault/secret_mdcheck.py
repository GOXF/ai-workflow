"""secret mdcheck <文件...>：私密说明里有疑似密码值、库里却没有同值条目时报出（只报 文件:行，绝不打印值）。

依据：用户 2026-12-05 15:08 北京要求「服务器私密文件里的密码值改为写『见密码库条目 <条目名>』，体检在私密文件里
出现疑似密码值但没对应库条目时警告」。体检 audit.py 对 local.md、machines.md、projects.md、projects/*.md 等跑它。
疑似值：「密码/令牌/token/password…」后面跟冒号或等号的值；反引号里 16 位以上、大小写字母和数字都有的串；
24 位以上、大小写字母和数字都有的裸串。路径、网址、占位符（<…>）、「见…」引用、SHA256: 指纹、带中文的不算。
退出码：0 没发现 · 8 有疑似值没入库。
"""
import hashlib, re, sys
import vaultlib as V

KW = re.compile(r'(密码|口令|令牌|密钥|token|password|passwd|pwd|secret|api[_ -]?key|bearer|cookie)\s*[:：=]\s*`?'
                r'([^\s`，,;；)）」]+)', re.I)
SKIP_PREFIX = ('/', '~', 'http', '$', '<', '见', '库', '「', 'secret', 'SHA256:', '（')
SKIP_SUFFIX = ('.md', '.py', '.json', '.txt', '.env', '.sh', '.toml', '.pem', '.key', '.pub')


def strong(v):
    return bool(re.search(r'[a-z]', v) and re.search(r'[A-Z]', v) and re.search(r'\d', v))


def candidates(line):
    out = []
    for m in KW.finditer(line):
        v = m.group(2)
        if (len(v) >= 6 and v.isascii() and '<' not in v and not v.startswith(SKIP_PREFIX)
                and not v.endswith(SKIP_SUFFIX)):
            out.append(v)
    for m in re.finditer(r'`([^`\s]{16,})`', line):
        v = m.group(1)
        if strong(v) and not v.startswith(SKIP_PREFIX) and '\\' not in v:
            out.append(v)
    for m in re.finditer(r'(?<![\w/.\\:#-])([A-Za-z0-9_+=-]{24,})(?![\w/.\\-])', line):
        if strong(m.group(1)):
            out.append(m.group(1))
    return list(dict.fromkeys(out))


def vault_hashes(items):
    """库里所有值和条目名的 sha256：值对上算已入库，写条目名（如「令牌：<条目名>」）算引用，都不报。"""
    hs = set()
    for i in items:
        if i.get('name'):
            hs.add(hashlib.sha256(i['name'].encode()).hexdigest())
        vals = [(i.get('login') or {}).get('password'), (i.get('login') or {}).get('username')]
        vals += [f.get('value') for f in i.get('fields') or []]
        for v in vals:
            if v:
                hs.add(hashlib.sha256(v.encode()).hexdigest())
    return hs


def scan(paths, hashes):
    """→ [(文件, 行号, 个数)]：该行有几个疑似值不在库里。"""
    hits = []
    for p in paths:
        try:
            lines = open(p, encoding='utf-8', errors='replace').read().splitlines()
        except OSError:
            continue
        for n, line in enumerate(lines, 1):
            miss = [v for v in set(candidates(line)) if hashlib.sha256(v.encode()).hexdigest() not in hashes]
            if miss:
                hits.append((p, n, len(miss)))
    return hits


def run(bw, paths):
    bw.sync()
    hits = scan(paths, vault_hashes(bw.items()))
    for p, n, k in hits:
        print('疑似值没入库  %s:%d（%d 处）' % (p, n, k))
    print('合计：%d 行有疑似值没入库（共查 %d 个文件）' % (len(hits), len(paths)))
    if hits:
        sys.exit(V.EXIT_DRIFT)
