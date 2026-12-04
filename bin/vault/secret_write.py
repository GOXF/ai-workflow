"""secret new / rotate：先存进密码库、读回确认，才算完成；绝不覆盖已有条目。"""
import os, secrets, string, sys
import vaultlib as V

SYMBOLS = '-_.!@#%^*+='
ALPHABET = string.ascii_letters + string.digits + SYMBOLS


def gen_password(n):
    if not 12 <= n <= 128:
        raise V.VaultError('--len 只能在 12 到 128 之间', V.EXIT_USAGE)
    while True:
        pw = ''.join(secrets.choice(ALPHABET) for _ in range(n))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw)
                and any(c.isdigit() for c in pw) and any(c in SYMBOLS for c in pw)):
            return pw


def _test_personal(site):
    """只有 .invalid 测试域名、且显式打开 SECRET_TEST_PERSONAL=1，才允许写进 AI 账号自己的库（实测用）。"""
    return os.environ.get('SECRET_TEST_PERSONAL') == '1' and V.norm_site(site).endswith('.invalid')


NO_PLACE = ('没有找到可写集合「%s」，没写任何东西。需要密码库所有者在网页后台：建组织 → 建集合「%s」→ '
            '邀请 AI 账号并给这个集合「可编辑」→ 在成员列表里「确认」它。见服务器私密说明 projects/Vaultwarden.md。')


def _folder_id(bw, project):
    for f in bw.jlist('folders'):
        if f.get('name') == project:
            return f['id']
    return bw.create('folder', {'name': project})['id']


def _out(name, pw, print_pw, verb):
    if print_pw:
        print('%s：%s' % (verb, name), file=sys.stderr)
        sys.stdout.write(pw)
        if sys.stdout.isatty():
            sys.stdout.write('\n')
    else:
        print('%s：%s（已读回确认；取密码：secret "%s"）' % (verb, name, name))


def cmd_new(bw, site, account, project, length, note, by, print_pw):
    site_n = V.norm_site(site)
    if '.' not in site_n or not account.strip():
        raise V.VaultError('网站要写域名（如 example.com），账号不能为空', V.EXIT_USAGE)
    if '/' in project or not project.strip():
        raise V.VaultError('项目名不能为空、不能带 /', V.EXIT_USAGE)
    bw.sync(force=True)
    name = V.make_name(project, site_n, account)
    dup = V.find_conflicts(bw.items(), project, site_n, account)
    if dup:
        lines = '\n'.join('  ' + V.describe(i) for i in dup)
        raise V.VaultError('已存在，不覆盖（改密码用 secret rotate <条目名>）：\n' + lines, V.EXIT_EXISTS)
    tgt = bw.target_collection()
    if tgt is None and not _test_personal(site_n):
        raise V.VaultError(NO_PLACE % (V.COLLECTION, V.COLLECTION), V.EXIT_NOPLACE)
    pw = gen_password(length)
    item = {
        'organizationId': tgt[0] if tgt else None,
        'collectionIds': [tgt[1]] if tgt else [],
        'folderId': _folder_id(bw, project),
        'type': 1, 'name': name, 'favorite': False, 'reprompt': 0, 'fields': [],
        'notes': '建：%s；日期：%s；用途：%s' % (by, V.beijing_now(), note or '（未写）'),
        'login': {'uris': [{'match': None, 'uri': 'https://' + site_n}],
                  'username': account.strip(), 'password': pw, 'totp': None},
    }
    created = bw.create('item', item)
    bw.sync(force=True)
    back = bw.get_item(created['id'])
    if (back.get('login') or {}).get('password') != pw or back.get('name') != name:
        raise V.VaultError('写入后读回不一致：%s（id %s）。不要拿它去网站提交。' % (name, created['id'][:8]), V.EXIT_VERIFY)
    _out(name, pw, print_pw, '已存')


def cmd_rotate(bw, name, length, note, by, print_pw):
    bw.sync(force=True)
    hits = [i for i in bw.items() if i.get('name') == name]
    if not hits:
        raise V.VaultError('没有叫「%s」的条目（rotate 只认完整条目名，见 secret list）' % name, V.EXIT_NOTFOUND)
    if len(hits) > 1:
        raise V.VaultError('有 %d 条同名，不知道改哪条，没改。' % len(hits), V.EXIT_AMBIGUOUS)
    it = hits[0]
    tgt = bw.target_collection()
    in_target = tgt is not None and tgt[1] in (it.get('collectionIds') or [])
    personal_test = not it.get('organizationId') and _test_personal((V.parse_name(name) or ('', ''))[1])
    if not (in_target or personal_test):
        raise V.VaultError('只能改「%s」集合里的条目，这条不在里面，没改。' % V.COLLECTION, V.EXIT_NOPLACE)
    full = bw.get_item(it['id'])
    old = (full.get('login') or {}).get('password')
    pw = gen_password(length)
    full['login']['password'] = pw
    full['notes'] = (full.get('notes') or '') + '\n改密：%s；日期：%s；原因：%s' % (by, V.beijing_now(), note or '（未写）')
    bw.edit_item(it['id'], full)
    bw.sync(force=True)
    back = bw.get_item(it['id'])
    hist = [h.get('password') for h in back.get('passwordHistory') or []]
    if (back.get('login') or {}).get('password') != pw:
        raise V.VaultError('改后读回不一致：%s。不要拿新密码去网站提交。' % name, V.EXIT_VERIFY)
    if old and old not in hist:
        raise V.VaultError('新密码已存，但旧密码没进历史：%s。去网页后台核对后再提交。' % name, V.EXIT_VERIFY)
    _out(name, pw, print_pw, '已改（旧值在密码历史里）')
