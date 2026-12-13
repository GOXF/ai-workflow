#!/usr/bin/env python3
"""vault_api（本机 API 客户端）与 secret catalog（目录）的离线测试：python3 tests/test_vault_api.py
起一个假的 bw serve（127.0.0.1 随机端口），只用 .invalid 测试数据，不连真密码库。"""
import json, os, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'bin', 'vault'))

FAKE_PW = 'Zx9-fake-Passw0rd-for-test'
PK = 'PRIVATE ' + 'KEY'  # 拆开写，免得隐私检查把假私钥当真的
ITEMS = [
    {'id': 'i1', 'name': '通用/a.invalid/alice', 'type': 1, 'folderId': 'f1',
     'notes': '建：Hark/test；日期：2026-12-05 15:00 北京；用途：测试登录',
     'login': {'username': 'alice', 'password': FAKE_PW, 'totp': 'JBSWY3DPEHPK3PXP',
               'uris': [{'uri': 'https://a.invalid'}]}},
    {'id': 'i2', 'name': '服务器/frps/token', 'type': 1, 'folderId': 'f2',
     'notes': '录入：Hark/test；日期：2026-12-05 14:00 北京；用途：frp 令牌；来源：/root/keys/x.toml（原文件是服务运行副本）',
     'login': {'username': '', 'password': 'AnotherFakeValue123', 'uris': [{'uri': 'tcp://192.0.2.1:7000'}]},
     'attachments': [{'id': 'a1', 'fileName': 'x.toml'}]},
    {'id': 'i3', 'name': '服务器/ssh/key', 'type': 5, 'folderId': 'f2', 'notes': '随手写的说明 没有固定格式',
     'sshKey': {'privateKey': '-----BEGIN OPENSSH %s-----\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmUfaketestline\n-----END OPENSSH %s-----' % (PK, PK)}},
]
FOLDERS = [{'id': 'f1', 'name': '通用'}, {'id': 'f2', 'name': '服务器'}]
calls = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, data, raw=None):
        body = raw if raw is not None else json.dumps({'success': True, 'data': data}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        calls.append(('GET', self.path))
        p = self.path.split('?')[0]
        if p == '/status':
            self.send({'object': 'template', 'template': {'status': 'unlocked', 'lastSync': '2000-01-01T00:00:00.000Z'}})
        elif p == '/list/object/items':
            self.send({'object': 'list', 'data': ITEMS})
        elif p == '/list/object/folders':
            self.send({'object': 'list', 'data': FOLDERS})
        elif p == '/list/object/collections':
            self.send({'object': 'list', 'data': [{'name': 'AI 新建', 'organizationId': 'o1', 'id': 'c1'}]})
        elif p.startswith('/object/item/'):
            self.send(next(i for i in ITEMS if i['id'] == p.rsplit('/', 1)[1]))
        elif p.startswith('/object/totp/'):
            self.send({'object': 'string', 'data': '123456'})
        elif p.startswith('/object/attachment/'):
            self.send(None, raw=b'file-bytes')
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(json.dumps({'success': False, 'message': 'Not found.'}).encode())

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n)
        calls.append(('POST', self.path, body[:200]))
        if self.path.startswith('/object/item'):
            self.send(dict(json.loads(body), id='new1'))
        else:
            self.send({'object': 'message'})


srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ['SECRET_API_URL'] = 'http://127.0.0.1:%d' % srv.server_port
import vaultlib as V  # noqa: E402
import vault_api as A  # noqa: E402
import secret_catalog as C  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    print(('✔ ' if cond else '✖ ') + what)
    fails += 0 if cond else 1


api, why = A.connect()
check(api is not None and why == '', 'connect：假服务已解锁 → 用 API')
check(V.open_bw().via == 'api', 'open_bw 优先走 API')
check(len(api.items()) == 3 and api.get_item('i2')['name'] == '服务器/frps/token', 'items / get_item')
check(api.totp('i1') == '123456', 'totp')
check(api.target_collection() == ('o1', 'c1'), 'target_collection 找到「AI 新建」')
api.sync()
check(any(c[:2] == ('POST', '/sync') for c in calls), 'lastSync 很旧 → 读取前自动 POST /sync')
d = tempfile.mkdtemp()
path = os.path.join(d, 'f')
# Also replace a pre-existing, non-private test file without preserving its broad permissions.
open(path, 'wb').write(b'old')
os.chmod(path, 0o644)
if os.name == 'nt' and sys.version_info < (3, 13):
    try:
        api.get_attachment('i2', 'att', path)
        check(False, '无私有目录保证时应拒绝')
    except V.VaultError as e:
        check(e.code == V.EXIT_NOPLACE and open(path, 'rb').read() == b'old', '拒绝且保留旧文件')
else:
    api.get_attachment('i2', V.attachment_id(api.get_item('i2'), 'x.toml'), path)
    check(open(path, 'rb').read() == b'file-bytes', '合成附件读回')
    if os.name == 'nt':
        import subprocess
        ps = os.path.join(os.environ['SystemRoot'], 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
        verify = """
$ErrorActionPreference = 'Stop'
$sid = [System.Security.Principal.SecurityIdentifier]
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$acl = [System.IO.File]::GetAccessControl($env:TEST_FILE)
if ($acl.GetOwner($sid).Value -ne $me) {exit 1}
$mine = $false
foreach ($r in $acl.GetAccessRules($true,$true,$sid)) {
    if ($r.AccessControlType -ne 'Allow') {continue}
    $who = $r.IdentityReference.Value
    if ($who -in @($me,'S-1-3-4')) {$mine=$true}
    elseif ($who -notin @('S-1-5-18','S-1-5-32-544')) {exit 2}
}
if (-not $mine) {exit 3}
"""
        result = subprocess.run([ps, '-NoProfile', '-NonInteractive', '-Command', verify],
                                env=dict(os.environ, TEST_FILE=path), timeout=30)
        check(result.returncode == 0, 'Windows 附件权限：仅所有者与系统管理主体')
    else:
        check(os.stat(path).st_mode & 0o777 == 0o600, '附件下载，文件权限 600')
open(d + '/up.txt', 'w').write('hello')
api.add_attachment('i1', d + '/up.txt')
check(any(c[1] == '/attachment?itemid=i1' and b'filename="up.txt"' in c[2] for c in calls if c[0] == 'POST'), '附件上传 multipart')
check(api.create('item', {'name': 'n'})['id'] == 'new1', 'create 走 POST /object/item')
try:
    A._req('GET', '/nope')
    check(False, '404 要报错')
except V.VaultError as e:
    check('HTTP 404' in str(e), '404 → VaultError，带状态码')
try:
    V.attachment_id(ITEMS[1], 'missing.txt')
    check(False, '缺附件要报错')
except V.VaultError as e:
    check(e.code == V.EXIT_NOTFOUND, '附件名不存在 → 退出码 2')

# 连不上 → 退回 CLI 前给原因
os.environ['SECRET_API_URL'] = 'http://127.0.0.1:9'
import importlib  # noqa: E402
importlib.reload(A)
a2, why2 = A.connect()
check(a2 is None and '连不上' in why2, '连不上时 connect 给出原因（open_bw 据此退回 CLI）')

# 目录
nf = C.note_fields(ITEMS[1]['notes'])
check(nf == {'日期': '2026-12-05 14:00 北京', '用途': 'frp 令牌', '来源': '/root/keys/x.toml'}, 'notes 只取 用途/来源/日期')
check(C.note_fields(ITEMS[2]['notes']) == {}, '没有固定格式的 notes 什么都不取')
text = C.render(ITEMS, {f['id']: f['name'] for f in FOLDERS}, '2026-12-05 15:50 北京')
check('## 服务器（2）' in text and '## 通用（1）' in text, '按文件夹分组并计数')
check('| 通用/a.invalid/alice | 登录 | https://a.invalid | 有 | 测试登录 |' in text, '一行：名字、类型、uri、用户名有/无、用途')
check('alice |' not in text.replace('通用/a.invalid/alice |', ''), '用户名本身不出现（只写有/无）')
check('x.toml' in text and 'SSH 密钥' in text, '附件文件名、SSH 密钥类型')
check(C.leaks(text, ITEMS) == 0, '正常目录自扫 0 处')
check(C.leaks(text + '\n备注 ' + FAKE_PW, ITEMS) >= 1, '目录里混进密码值 → 自扫命中')
check(C.leaks(text + '\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmUfaketestline', ITEMS) >= 1, '混进私钥行 → 命中')
check(C.body(text) == C.body(text.replace('15:50', '16:10')), '--check 比对忽略生成时间')
check(C.body(text.rstrip() + '\n') == C.body(text), '--check：写出的文件（结尾换行）与刚生成的一致，不误报过期')
srv.shutdown()
print('合计失败 %d' % fails)
sys.exit(1 if fails else 0)
