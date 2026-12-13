"""vault_api —— 通过本机常驻的 `bw serve`（服务 aiw-vault-api，只绑 127.0.0.1）读写密码库。

依据：用户 2026-12-05 15:17 北京问查库慢、有没有 API；15:41 北京批「工作流查这些采用 API，一开始就获取到 API」。
bw CLI 每次调用都要起一次 Node、读一遍本地库，约 3 秒；常驻服务已解锁，一次请求只要几十毫秒。
本模块提供和 vaultlib.Bw 一样的方法（items、get_item、create、edit_item、jlist、sync、totp、附件、
target_collection），secret 各子命令不用改就能走 API；连不上时 vaultlib.open_bw 自动退回 CLI。
不含任何地址以外的配置，也不打印值。

常用端点（Vault Management API，响应都是 {"success":…, "data":…}）：
  GET  /status                                  解锁状态、上次同步 lastSync
  GET  /list/object/items?search=<词>            条目列表（含值，只给要用的程序看）
  GET  /object/item/<id>   /object/password/<id>   /object/totp/<id>
  GET  /object/attachment/<附件id>?itemid=<条目id> 附件原文件（二进制）
  POST /object/item   PUT /object/item/<id>   POST /object/folder   POST /attachment?itemid=<id>（multipart file）
  POST /sync                                    立即从服务器同步
"""
import json, os, sys, tempfile, time, uuid
import urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

import vaultlib as V

API_URL = os.environ.get('SECRET_API_URL', 'http://127.0.0.1:8087').rstrip('/')
TIMEOUT = float(os.environ.get('SECRET_API_TIMEOUT', '30'))
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 本机地址不走代理环境变量


class ApiError(V.VaultError):
    pass


def _req(method, path, body=None, raw=None, ctype=None, timeout=TIMEOUT, binary=False):
    data, headers = None, {}
    if body is not None:
        data, headers['Content-Type'] = json.dumps(body).encode(), 'application/json'
    elif raw is not None:
        data, headers['Content-Type'] = raw, ctype
    rq = urllib.request.Request(API_URL + path, data=data, method=method, headers=headers)
    try:
        with OPENER.open(rq, timeout=timeout) as r:
            out = r.read()
    except urllib.error.HTTPError as e:
        msg = ''
        try:
            msg = json.loads(e.read() or b'{}').get('message') or ''
        except ValueError:
            pass
        raise ApiError('API %s %s 失败：HTTP %d %s' % (method, path.split('?')[0], e.code, msg[:160]))
    except (urllib.error.URLError, OSError) as e:
        raise ApiError('API 连不上（%s）' % type(e).__name__)
    if binary:
        return out
    try:
        j = json.loads(out or b'{}')
    except ValueError:
        raise ApiError('API %s 返回的不是 JSON' % path.split('?')[0])
    if j.get('success') is False:
        raise ApiError('API %s 失败：%s' % (path.split('?')[0], (j.get('message') or '')[:160]))
    return j.get('data')


def status(timeout=2):
    """→ status 模板（status、lastSync、serverUrl…）；连不上抛 ApiError。"""
    return (_req('GET', '/status', timeout=timeout) or {}).get('template') or {}


def sync_age(st):
    """lastSync 距今秒数；没同步过返回很大的数。"""
    ls = st.get('lastSync')
    if not ls:
        return 10 ** 9
    try:
        t = datetime.strptime(ls[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)
    except ValueError:
        return 10 ** 9
    return time.time() - t.timestamp()


def connect():
    """→ (ApiBw, '') 或 (None, 原因)。"""
    try:
        st = status()
    except ApiError as e:
        return None, str(e)
    if st.get('status') != 'unlocked':
        return None, '服务在跑但状态是 %s' % st.get('status')
    return ApiBw(st), ''


class ApiBw:
    """与 vaultlib.Bw 同名同义的方法，背后是 HTTP 请求。"""
    via = 'api'

    def __init__(self, st=None):
        self.st = st or status()

    def sync(self, force=False):
        if force or sync_age(self.st) >= V.SYNC_EVERY:
            _req('POST', '/sync', timeout=120)
            self.st = dict(self.st, lastSync=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'))

    def jlist(self, what, *extra):
        q = ''
        if extra:  # 兼容 bw list <what> --search x 这类写法
            pairs = [(extra[k].lstrip('-'), extra[k + 1]) for k in range(0, len(extra) - 1, 2)]
            q = '?' + urllib.parse.urlencode(pairs)
        return (_req('GET', '/list/object/%s%s' % (what, q)) or {}).get('data') or []

    def items(self):
        return self.jlist('items')

    def get_item(self, item_id):
        return _req('GET', '/object/item/' + item_id)

    def create(self, kind, obj):
        return _req('POST', '/object/' + kind, body=obj)

    def edit_item(self, item_id, obj):
        return _req('PUT', '/object/item/' + item_id, body=obj)

    def totp(self, item_id):
        return ((_req('GET', '/object/totp/' + item_id) or {}).get('data') or '').strip()

    def get_attachment(self, item_id, att_id, out):
        if os.name == 'nt' and sys.version_info < (3, 13):
            raise V.VaultError('此平台无法保证私有临时目录', V.EXIT_NOPLACE)
        data = _req('GET', '/object/attachment/%s?itemid=%s' % (att_id, item_id), binary=True, timeout=120)
        # Private sibling, then same-volume replacement: never inherit an existing file's broader access.
        with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(out))) as tmp:
            fresh = os.path.join(tmp, 'attachment')
            fd = os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(data)
            os.replace(fresh, out)

    def add_attachment(self, item_id, path):
        b = uuid.uuid4().hex
        name = os.path.basename(path).replace('"', '_')
        with open(path, 'rb') as f:
            content = f.read()
        raw = (('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\n'
                'Content-Type: application/octet-stream\r\n\r\n' % (b, name)).encode('utf-8')
               + content + ('\r\n--%s--\r\n' % b).encode())
        _req('POST', '/attachment?itemid=' + item_id, raw=raw, ctype='multipart/form-data; boundary=' + b,
             timeout=120)

    def target_collection(self):
        for c in self.jlist('collections'):
            if c.get('name') == V.COLLECTION:
                return c['organizationId'], c['id']
        return None

    def run(self, *args, **kw):
        raise V.VaultError('API 模式不支持直接调 bw %s（请用 SECRET_NO_API=1 走 CLI）' % (args[:1] or ('',))[0])

