#!/usr/bin/env python3
"""secret 命名与匹配的离线测试（不连密码库）：python3 tests/test_vault.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'vault'))
import vaultlib as V  # noqa: E402
from secret_write import gen_password  # noqa: E402
from secret_manifest import apply_get, GetError  # noqa: E402


def item(name, user='', uri=''):
    return {'id': name, 'name': name, 'login': {'username': user, 'uris': [{'uri': uri}] if uri else []}}


ITEMS = [
    item('通用/test.invalid/alice@x.invalid', 'alice@x.invalid', 'https://test.invalid'),
    item('通用/test.invalid/bob@x.invalid', 'bob@x.invalid', 'https://test.invalid'),
    item('老条目 GitHub', 'someone', 'https://github.com/login'),
    item('项目甲/only.invalid/carol', 'carol', 'https://only.invalid'),
    item('服务器/frps/token', 'token', '192.0.2.1:7000'),
]
fails = 0


def check(cond, what):
    global fails
    print(('✔ ' if cond else '✖ ') + what)
    fails += 0 if cond else 1


check(V.norm_site('HTTPS://www.Example.com:8443/a?b') == 'example.com', 'norm_site 去协议、www、端口、路径')
check(V.make_name('通用', 'https://www.example.com/x', ' a@b.c ') == '通用/example.com/a@b.c', 'make_name 按「项目/网站/账号」')
check(V.parse_name('通用/test.invalid/a/b') == ('通用', 'test.invalid', 'a/b'), 'parse_name 账号可带 /')
check(V.parse_name('老条目 GitHub') is None, 'parse_name 老条目返回 None')

it, c = V.resolve(ITEMS, 'test.invalid')
check(it is None and len(c) == 2, '只给网站、两个账号 → 列两个候选，不取第一个')
it, c = V.resolve(ITEMS, 'https://test.invalid/login', 'BOB@x.invalid')
check(it is not None and it['name'].endswith('bob@x.invalid'), '网站 + --user 精确取（大小写不敏感）')
it, c = V.resolve(ITEMS, 'test.invalid', 'nobody')
check(it is None and not c, '账号不存在 → 找不到，不退回模糊匹配')
it, c = V.resolve(ITEMS, '通用/test.invalid/alice@x.invalid')
check(it is not None and it['login']['username'] == 'alice@x.invalid', '完整条目名精确取')
it, c = V.resolve(ITEMS, 'github.com')
check(it is not None and it['name'] == '老条目 GitHub', '老条目按 uri 主机取')
it, c = V.resolve(ITEMS, '老条目')
check(it is not None, '老用法：名字片段唯一时照取')
it, c = V.resolve(ITEMS, 'only.invalid')
check(it is not None and it['name'].startswith('项目甲/'), '网站只有一个账号时直接取')

check(len(V.find_conflicts(ITEMS, '通用', 'test.invalid', 'alice@x.invalid')) == 1, '同名 → 冲突')
check(len(V.find_conflicts(ITEMS, '别的项目', 'www.test.invalid', 'Alice@x.invalid')) == 1, '别的项目下同网站同账号 → 也算冲突')
check(not V.find_conflicts(ITEMS, '通用', 'test.invalid', 'dave@x.invalid'), '同网站新账号 → 不冲突')

pw = gen_password(24)
check(len(pw) == 24 and any(ch.isdigit() for ch in pw) and any(ch.isupper() for ch in pw), 'gen_password 长度与字符类')
check(all(len(set(gen_password(16) for _ in range(50))) == 50 for _ in [0]), 'gen_password 不重复')
try:
    gen_password(8)
    check(False, '--len 太短要报错')
except V.VaultError as e:
    check(e.code == V.EXIT_USAGE, '--len 太短报用法错误')
check('密码' not in V.describe(ITEMS[0]) and V.describe(ITEMS[2]).count('|') == 2, 'describe 只给名字/账号/主机')

# 服务名条目（录服务器密钥用）与清单取值
check(V.parse_name('服务器/frps/token') == ('服务器', 'frps', 'token'), 'parse_name 认服务名')
it, c = V.resolve(ITEMS, 'frps', 'token')
check(it is not None and it['name'] == '服务器/frps/token', '服务名 + --user 精确取')
check(V.resolve(ITEMS, 'frps')[0] is not None, '服务名只有一个条目时直接取')
T = 'A=1\n# B=x\nB = "bee"\nauth.token = "tok"\n'
check(apply_get('env:B', '', T) == 'bee' and apply_get('toml:auth.token', '', T) == 'tok', '取值 env/toml，跳过注释')
check(apply_get('line:2', '', 'h:1\nuser\npw\n') == 'user', '取值 line:N')
check(apply_get('json:/in[1]/users[0]/pw', '', '{"in":[{},{"users":[{"pw":"p1"}]}]}') == 'p1', '取值 json 路径')
check(apply_get('json:/in[tag=b]/pw', '', '{"in":[{"tag":"a","pw":1},{"tag":"b","pw":"p2"}]}') == 'p2', '取值 json 按 [tag=] 挑')
check(apply_get('bearer:2', '', 'a "Bearer x1"\nb Bearer x2\n') == 'x2', '取值 bearer:N')
check(apply_get('env:U|split:::1', '', 'U=me:p:w\n') == 'p:w', '取值串联 split 只切第一个分隔符')
for bad, txt in (('env:NONE', 'A=1'), ('line:9', 'a'), ('json:/x', '{}'), ('nope:1', 'a')):
    try:
        apply_get(bad, '', txt)
        check(False, '取不到要报错：' + bad)
    except GetError as e:
        check(True, '取不到报错：' + bad)

# 2026-12-05 加：sqlite 取值、密钥文件附件清单、私密说明疑似值检查
import json, sqlite3, tempfile  # noqa: E402
import secret_files as F  # noqa: E402
import secret_mdcheck as D  # noqa: E402
with tempfile.TemporaryDirectory() as d:
    db = os.path.join(d, 't.db')
    con = sqlite3.connect(db)
    con.execute('create table s(k text, v text)')
    con.execute("insert into s values('secret','sv'),('cfg','{\"c\":[{\"id\":\"u1\"}]}')")
    con.commit()
    con.close()
    check(apply_get("sqlite:select v from s where k='secret'", db) == 'sv', '取值 sqlite 只读取第一列')
    check(apply_get("sqlite:select v from s where k='cfg'|json:/c[0]/id", db) == 'u1', '取值 sqlite 再串 json')
    try:
        apply_get("sqlite:select v from s where k='none'", db)
        check(False, 'sqlite 没取到要报错')
    except GetError:
        check(True, 'sqlite 没取到报错')
    kf = os.path.join(d, 'k.pem')
    open(kf, 'w').write('x\n')
    check('sha256 前 12 位' in F.file_meta(kf) and 'x\n' not in F.file_meta(kf), 'file_meta 只给路径权限大小指纹')
e1 = {'name': '服务器/ssh/a', 'kind': 'ssh', 'src': '/k/a', 'attach': ['/k/a.pub']}
check(F.attach_paths(e1) == ['/k/a', '/k/a.pub'], 'ssh 条目 src 自己排第一个附件')
check(F.attach_paths({'name': 'x/y/z', 'src': '/e.env'}) == [], 'login 条目不写 attach 就没附件')
check(F.value_same({'kind': 'ssh'}, {'sshKey': {'privateKey': 'K\n'}}, 'K\n', None), 'ssh 比对私钥原文')
check(not F.value_same({}, {'login': {'password': 'a', 'username': 'u'}}, 'a', 'v'), 'login 用户名不同算不一致')
FAKE = 'Ab3' + 'x' * 22
check(D.candidates('- 密码：' + FAKE) == [FAKE], 'mdcheck：关键词后的值算疑似')
check(D.candidates('- 令牌 /root/keys/a.txt；密码：见密码库条目 服务器/x/y') == [], 'mdcheck：路径和「见…」引用不算')
check(D.candidates('指纹 SHA256:' + FAKE) == [], 'mdcheck：SHA256 指纹不算')
check(D.candidates('AI 取密码：服务器上运行 secret；Cookie: sid=<令牌>。') == [], 'mdcheck：带中文、占位符的不算')
check(D.candidates('裸串 ' + FAKE + ' 结束') == [FAKE], 'mdcheck：24 位以上大小写数字裸串算疑似')
import hashlib  # noqa: E402
with tempfile.TemporaryDirectory() as d:
    md = os.path.join(d, 'a.md')
    open(md, 'w').write('x\n密码：%s\n' % FAKE)
    check(D.scan([md], set()) == [(md, 2, 1)], 'mdcheck：库里没有就报 文件:行')
    check(D.scan([md], {hashlib.sha256(FAKE.encode()).hexdigest()}) == [], 'mdcheck：库里有同值就不报')
    ref = 'GitHub/github.com/GitHub-2026-11-29'
    open(md, 'w').write('- GitHub 令牌：%s\n' % ref)
    check(D.scan([md], D.vault_hashes([{'name': ref}])) == [], 'mdcheck：写条目名算引用，不报')

print('vault 离线测试：%s' % ('失败 %d 项' % fails if fails else '全部通过'))
sys.exit(1 if fails else 0)
