#!/usr/bin/env python3
"""secret manifest 条目名放宽的离线测试（不连密码库）：python3 tests/test_manifest_names.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'vault'))
import vaultlib as V  # noqa: E402
import secret_manifest as M  # noqa: E402
import secret_write as W  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    print(('✔ ' if cond else '✖ ') + what)
    fails += 0 if cond else 1


def load_with(names):
    d = tempfile.mkdtemp()
    p = os.path.join(d, 'm.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump({'entries': [{'name': n, 'src': '/nonexistent'} for n in names]}, f, ensure_ascii=False)
    return M.load(p)


NAMES = ['SSH/测试机 · 甲/root', 'SSH/测试 CN2 Mini/root', 'MCP/某地 Cloud X1',
         'MCP/某地 Cloud X1/直连', '服务器/frps/token', 'SSH/Test Host 280G/root']
try:
    m = load_with(NAMES)
    check([e['name'] for e in m['entries']] == NAMES, 'load 认空格、「·」、两段、三段，名字原样不转小写')
except V.VaultError as e:
    check(False, 'load 不该报错：%s' % e)
for bad in ['', '   ', None]:
    try:
        load_with([bad])
        check(False, 'load 空名 %r 应报错' % (bad,))
    except V.VaultError:
        check(True, 'load 空名 %r 报错' % (bad,))


class FakeBW:
    def __init__(self, items=()):
        self._items = list(items)
        self.created = []

    def items(self):
        return self._items

    def target_collection(self):
        return ('org', 'col')

    def jlist(self, what):
        return [{'id': 'f1', 'name': 'MCP'}]

    def create(self, kind, obj):
        obj = dict(obj, id='id%d' % len(self._items))
        self._items.append(obj)
        self.created.append(obj)
        return obj

    def sync(self, force=False):
        pass

    def get_item(self, iid):
        return [i for i in self._items if i['id'] == iid][0]


bw = FakeBW()
n = W.store_exact(bw, 'MCP/某地 Cloud X1/直连', 'MCP', 'v', 'note', None, None)
it = bw.created[0]
check(n == 'MCP/某地 Cloud X1/直连' and it['name'] == n, 'store_exact 名字原样（含空格、不转小写）')
check(it['folderId'] == 'f1' and it['login']['username'] == '直连', 'store_exact 文件夹取第一段、用户名默认取最后一段')
try:
    W.store_exact(bw, 'MCP/某地 Cloud X1/直连', 'MCP', 'v2', 'note')
    check(False, 'store_exact 同名应拒绝')
except V.VaultError:
    check(True, 'store_exact 同名不覆盖')
check(V.parse_name('服务器/frps/token') == ('服务器', 'frps', 'token'), '老格式 parse_name 不变')
sys.exit(1 if fails else 0)
