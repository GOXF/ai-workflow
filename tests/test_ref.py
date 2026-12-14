#!/usr/bin/env python3
"""参考资料库离线测试：python3 tests/test_ref.py（不联网）。"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'bin'))
import reflib as R  # noqa: E402

ITEM = '''---
title: %s
url: https://example.com/%s
type: 项目
license: MIT
seen: %s
tags: [%s]
status: 借鉴
snapshot:
---

## 摘要
- %s

## 借鉴了
- 某点 → WORKFLOW.md

## 没借鉴
- 别的：太重
'''


def mk(d, slug, title, seen, tags, summ):
    with open(os.path.join(d, slug + '.md'), 'w', encoding='utf-8') as f:
        f.write(ITEM % (title, slug, seen, tags, summ))


def main():
    fails = 0

    def ok(cond, msg):
        nonlocal fails
        print(('✔ ' if cond else '✖ ') + msg)
        fails += 0 if cond else 1

    with tempfile.TemporaryDirectory() as t:
        items = os.path.join(t, 'items'); os.makedirs(items)
        readme = os.path.join(t, 'README.md')
        open(readme, 'w').write('# 参考\n\n' + R.BEGIN + '\n' + R.END + '\n')
        mk(items, 'alpha-memory', 'Alpha 记忆系统', '2026-12-01', '记忆, 经验', '分层记忆')
        mk(items, 'beta-notes', 'Beta 笔记', '2026-12-03', '笔记', '提到记忆一次')
        mk(items, 'gamma-ci', 'Gamma CI', '2026-11-30', 'ci', '编译')
        its = R.load(items)
        ok(len(its) == 3 and its[0]['tags'] == ['记忆', '经验'], '读条目与标签')
        probs = R.check(its, readme)
        ok(any('索引' in p for p in probs), '索引过期会报')
        R.write_index(its, readme)
        ok(R.check(its, readme) == [], '生成索引后 check 通过')
        hits = R.search('记忆', items=its)
        ok([h['slug'] for h in hits] == ['alpha-memory', 'beta-notes'], '标题命中排在摘要命中前：%s' % [h['slug'] for h in hits])
        ok(R.search('记忆 编译', items=its) == [], '多个词要都命中')
        ok([h['slug'] for h in R.search('', 'CI', items=its)] == ['gamma-ci'], '按标签过滤不分大小写')
        ok(len(R.search('', items=its, limit=2)) == 2 and R.search('', items=its)[0]['slug'] == 'beta-notes', '无关键词按日期倒序、limit 生效')
        ok(set(R.search('alpha', items=its)[0]) >= {'slug', 'title', 'url', 'summary', 'file', 'score'}, '对外字段齐全')
        # 坏条目
        with open(os.path.join(items, 'Bad_Name.md'), 'w') as f:
            f.write('---\ntitle: x\ntype: 视频\nseen: 昨天\ntags: []\nstatus: 在用\nfoo: 1\n---\n\n## 摘要\n- 1\n- 2\n- 3\n- 4\n')
        probs = R.check(R.load(items), readme)
        for key in ('短名', '缺 url', 'type 只能', 'status 只能', 'seen 写', '不认识的字段', '缺「## 借鉴了」', '摘要最多三行', '索引'):
            ok(any(key in p for p in probs), '坏条目报「%s」' % key)
        os.remove(os.path.join(items, 'Bad_Name.md'))
        # 模板：填好后能过 check
        open(os.path.join(items, 'delta.md'), 'w').write(R.template('delta', 'Delta', 'https://example.com/d', '文章', '测试，工具'))
        its = R.load(items)
        d = [i for i in its if i['slug'] == 'delta'][0]
        ok(d['tags'] == ['测试', '工具'] and d['type'] == '文章' and d['seen'] == R.today(), '模板字段')
        R.write_index(its, readme)
        ok(R.check(its, readme) == [], '模板生成的条目能过 check')
    # ref new 防呆：当前目录或目标仓库根在 /root/ops 里就拒绝
    ok('走 PR' in R.ops_guard('/root/ops', '/home/me/clone'), 'ref new：当前目录是 /root/ops 拒绝')
    ok('走 PR' in R.ops_guard('/root/ops/references', '/home/me/clone'), 'ref new：当前目录在 /root/ops 下拒绝')
    ok('走 PR' in R.ops_guard('/home/me/clone', '/root/ops'), 'ref new：目标仓库根是 /root/ops 拒绝')
    ok(R.ops_guard('/home/me/clone', '/home/me/clone') == '', 'ref new：自己的克隆放行')
    ok(R.ops_guard('/root/ops-wt/x', '/root/ops-wt/x') == '', 'ref new：/root/ops-wt 这类相邻目录不误拦')
    with tempfile.TemporaryDirectory() as t:
        root = os.path.join(t, 'private')
        inside = os.path.join(root, 'nested')
        os.makedirs(inside)
        ok('走 PR' in R.ops_guard(inside, t, ops=root), '自定义私密目录含原生分隔符也拒绝')
        ok(not R.ops_guard(root+'-copy', t, ops=root), '自定义相邻目录允许')
        if os.name == 'nt':
            ok('走 PR' in R.ops_guard(t, inside.upper(), ops=root), 'Windows 路径大小写归一')
    ref = [sys.executable, '-I', '-B', '-X', 'utf8', os.path.join(HERE, '..', 'bin', 'ref')]
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'references', 'items'))
        env = dict(os.environ, AIW_ROOT=t)
        r = subprocess.run(ref + ['new', 'x-test', '--no-snapshot'],
                           capture_output=True, encoding='utf-8', env=env, cwd=t)
        ok(r.returncode == 0 and '已生成' in r.stdout and
           os.path.exists(os.path.join(t, 'references', 'items', 'x-test.md')), 'ref new：克隆里正常生成')
    # snapshot：server: 放行、别的协议拒；health 在服务器上查文件
    with tempfile.TemporaryDirectory() as t:
        items = os.path.join(t, 'items'); os.makedirs(items)
        mk(items, 'a', 'A', '2026-12-07', 'x', 's')
        mk(items, 'b', 'B', '2026-12-07', 'x', 's')
        for slug, snap in (('a', 'server:snap/a.md'), ('b', 'ftp://x')):
            f = os.path.join(items, slug + '.md')
            txt = open(f, encoding='utf-8').read().replace('snapshot:\n', 'snapshot: %s\n' % snap)
            open(f, 'w', encoding='utf-8').write(txt)
        probs = R.check(R.load(items), os.path.join(t, 'README.md'))
        ok(not any('a.md：snapshot' in p for p in probs), 'snapshot：server: 放行')
        ok(any('b.md：snapshot' in p for p in probs), 'snapshot：ftp:// 拒绝')
        os.makedirs(os.path.join(t, 'ops'))
        os.environ['AIW_OPS'] = os.path.join(t, 'ops')
        w = R.health(R.load(items), max_links=0)
        ok(any('快照文件不在' in x and 'a' in x for x in w), 'health：server: 文件不在就报')
        os.makedirs(os.path.join(t, 'ops', 'snap')); open(os.path.join(t, 'ops', 'snap', 'a.md'), 'w').write('x')
        ok(not any('快照文件不在' in x for x in R.health(R.load(items), max_links=0)), 'health：server: 文件在就不报')
        del os.environ['AIW_OPS']
    # 仓库里的真实条目
    r = subprocess.run(ref + ['check'], capture_output=True, encoding='utf-8')
    ok(r.returncode == 0, '仓库 ref check：' + r.stdout.strip().splitlines()[-1])
    print('合计失败 %d' % fails)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
