"""清单里的密钥文件：原文件作条目附件进密码库，读回逐个比对 sha256（2026-12-05 加）。

依据：用户 2026-12-05 15:08 北京要求「服务器里所有账号、密码、密钥，连同密钥文件，都放进 Vaultwarden 密码库；
用户自己通过密码库网页就能直接看到和使用」。
清单条目可写：
  kind: "ssh"   SSH 私钥 → Vaultwarden「SSH 密钥」类型（网页里私钥、公钥、指纹都能直接复制），原文件另作附件
  kind: "file"  其他密钥文件（TLS 私钥、API 私钥等）→ 安全笔记，原文件作附件
  attach: [路径, ...]  再附上的文件（如证书链；login 条目也能附，比如把凭据文件原样附上）
src 就是要录的那个文件；notes 写原路径、权限、大小、sha256 前 12 位（指纹不是机密）。
只打印条目名和状态，绝不打印值；附件下载到内存盘里只有 root 能读的临时目录，比完即删。
"""
import hashlib, os, shutil, subprocess, tempfile
import vaultlib as V

KINDS = ('login', 'ssh', 'file')


def sha256_file(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def attach_paths(e):
    """这条要带的附件：ssh / file 类型的 src 本身排第一，再加 attach 里的。"""
    paths = list(e.get('attach') or [])
    if e.get('kind') in ('ssh', 'file') and e['src'] not in paths:
        paths.insert(0, e['src'])
    return paths


def file_meta(path):
    st = os.stat(path)
    if os.name != 'posix':
        return '%s（权限及属主未核，%d 字节，sha256 前 12 位 %s）' % (path, st.st_size, sha256_file(path)[:12])
    import grp, pwd
    try:
        owner = '%s:%s' % (pwd.getpwuid(st.st_uid).pw_name, grp.getgrgid(st.st_gid).gr_name)
    except KeyError:
        owner = '%d:%d' % (st.st_uid, st.st_gid)
    return '%s（权限 %o，%s，%d 字节，sha256 前 12 位 %s）' % (
        path, st.st_mode & 0o777, owner, st.st_size, sha256_file(path)[:12])


def ssh_public(path):
    """→ (公钥一行, 指纹)。有口令的私钥读不出公钥时报错，不提示输入。"""
    r = subprocess.run(['ssh-keygen', '-y', '-P', '', '-f', path], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise V.VaultError('ssh-keygen 读不出 %s 的公钥（可能有口令）' % path, V.EXIT_USAGE)
    pub = r.stdout.strip()
    f = subprocess.run(['ssh-keygen', '-lf', '-'], input=pub + '\n', capture_output=True, text=True)
    parts = f.stdout.split()
    return pub, (parts[1] if len(parts) > 1 else '')


def file_notes(base, e):
    """在通用 notes 后面加：每个附件的原路径与权限、SSH 指纹、取用方法。"""
    lines = [base, '原文件（附件，原样上传）：']
    lines += ['- ' + file_meta(p) for p in attach_paths(e)]
    if e.get('kind') == 'ssh':
        lines.append('SSH 指纹：%s' % ssh_public(e['src'])[1])
    lines.append('取用：网页「GOXF 服务器」→「AI 新建」打开本条下载附件；服务器上 secret "%s" attachment <文件名> <输出路径>'
                 % e['name'])
    return '\n'.join(lines)


def build_item(bw, e, notes, folder_id):
    """ssh / file 类型的新条目（不含附件，附件建好条目后再传）。"""
    tgt = bw.target_collection()
    if tgt is None:
        raise V.VaultError('没有可写集合「%s」，没写。' % V.COLLECTION, V.EXIT_NOPLACE)
    item = {'organizationId': tgt[0], 'collectionIds': [tgt[1]], 'folderId': folder_id,
            'name': e['name'], 'notes': notes, 'favorite': False, 'reprompt': 0, 'fields': []}
    if e['kind'] == 'ssh':
        pub, fp = ssh_public(e['src'])
        with open(e['src'], encoding='utf-8') as f:
            item.update(type=5, sshKey={'privateKey': f.read(), 'publicKey': pub, 'keyFingerprint': fp})
    else:
        item.update(type=2, secureNote={'type': 0})
    return item


def add_attachments(bw, item_id, paths):
    for p in paths:
        bw.add_attachment(item_id, p)


def check_attachments(bw, item, paths):
    """→ (是否一致, 说明)。逐个下载到临时目录比 sha256，比完删。"""
    have = {}
    for a in item.get('attachments') or []:
        have.setdefault(a.get('fileName'), []).append(a)
    tmp = tempfile.mkdtemp(prefix='secret-', dir='/dev/shm' if os.path.isdir('/dev/shm') else None)
    try:
        for p in paths:
            name = os.path.basename(p)
            if name not in have:
                return False, '缺附件 %s' % name
            if len(have[name]) > 1:
                return False, '附件 %s 有 %d 个同名' % (name, len(have[name]))
            out = os.path.join(tmp, 'a')
            bw.get_attachment(item['id'], have[name][0]['id'], out)
            same = sha256_file(out) == sha256_file(p)
            os.remove(out)
            if not same:
                return False, '附件 %s 的 sha256 和原文件不同' % name
        return True, '附件 %d 个 sha256 一致' % len(paths)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def value_same(e, hit, val, user):
    """条目本身（不含附件）和原文件是否一致。"""
    kind = e.get('kind') or 'login'
    if kind == 'ssh':
        return ((hit.get('sshKey') or {}).get('privateKey') or '') == val
    if kind == 'file':
        return hit.get('type') == 2
    login = hit.get('login') or {}
    return login.get('password') == val and (user is None or login.get('username') == user)


def store_file_entry(bw, e, notes, folder_id):
    """建 ssh / file 条目并上传附件，读回确认；返回条目 id。"""
    created = bw.create('item', build_item(bw, e, notes, folder_id))
    add_attachments(bw, created['id'], attach_paths(e))
    bw.sync(force=True)
    back = bw.get_item(created['id'])
    if back.get('name') != e['name']:
        raise V.VaultError('写入后读回名字不一致：%s' % e['name'], V.EXIT_VERIFY)
    return created['id']
