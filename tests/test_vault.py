#!/usr/bin/env python3
"""secret 命名与匹配的离线测试（不连密码库）：python3 tests/test_vault.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'vault'))
import vaultlib as V  # noqa: E402
from secret_write import gen_password  # noqa: E402


def item(name, user='', uri=''):
    return {'id': name, 'name': name, 'login': {'username': user, 'uris': [{'uri': uri}] if uri else []}}


ITEMS = [
    item('通用/test.invalid/alice@x.invalid', 'alice@x.invalid', 'https://test.invalid'),
    item('通用/test.invalid/bob@x.invalid', 'bob@x.invalid', 'https://test.invalid'),
    item('老条目 GitHub', 'someone', 'https://github.com/login'),
    item('项目甲/only.invalid/carol', 'carol', 'https://only.invalid'),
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

print('vault 离线测试：%s' % ('失败 %d 项' % fails if fails else '全部通过'))
sys.exit(1 if fails else 0)
