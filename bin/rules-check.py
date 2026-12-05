#!/usr/bin/env python3
"""常驻预算 + 引用检查（2026-12-05 加，依据：用户 2026-12-05 21:37 北京，借鉴 Harness²）。
1 预算：GLOBAL-RULES.md 是每个 AI 每次都读的常驻文字，字节数不得超过 ALWAYS_ON_MAX。
2 引用：入口文件里提到的 bin/ 路径必须存在；bin/ 下给 AI 用的脚本、skills.md 列的技能，
  至少要在一个入口文件被点名（没人提的脚本、技能等于没有，AI 不会去用）。
  内部辅助脚本写进 bin/internal-scripts.txt 白名单（一行一个，# 后写为什么不用点名）。
用法：python3 bin/rules-check.py [仓库根目录]；失败退出码 1。"""
import os, re, sys

ALWAYS_ON_MAX = 12000
ENTRY = ('GLOBAL-RULES.md', 'AGENTS.md', 'onboarding.md', 'WORKFLOW.md')
SKIP_DIRS = ('__pycache__', 'systemd')
SKIP_NAMES = ('README.md', 'internal-scripts.txt')
# bin/ 路径：行内的 bin/…，或 /root/ops/bin/…；/usr/local/bin/ 之类系统路径不算
PATH_RE = re.compile(r'(?:(?<=/root/ops/)|(?<![\w/.\-]))bin/[\w.\-/]*[\w]')


def read(root, name):
    p = os.path.join(root, name)
    return open(p, encoding='utf-8').read() if os.path.exists(p) else ''


def mentioned_paths(text):
    return sorted(set(PATH_RE.findall(text)))


def scripts(root):
    out = []
    for d, dirs, files in os.walk(os.path.join(root, 'bin')):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            if f in SKIP_NAMES or f.endswith('.pyc'):
                continue
            out.append(os.path.relpath(os.path.join(d, f), root).replace(os.sep, '/'))
    return sorted(out)


def whitelist(root):
    w = {}
    for line in read(root, 'bin/internal-scripts.txt').splitlines():
        s = line.split('#', 1)
        if s[0].strip():
            w[s[0].strip()] = (s[1].strip() if len(s) > 1 else '')
    return w


def skills(root):
    names = []
    for line in read(root, 'skills.md').splitlines():
        c = [x.strip() for x in line.strip().strip('|').split('|')]
        if len(c) >= 3 and line.startswith('|') and c[0] != '名字':
            names.append(re.sub(r'（.*?）', '', c[0]).strip())
    return names


def named(name, text):
    # 按词边界找：「ref」不能被「refs」「reflib」顶替
    return re.search(r'(?<![\w\-])' + re.escape(name) + r'(?![\w\-])', text) is not None


def check(root):
    errs, notes = [], []
    size = len(read(root, 'GLOBAL-RULES.md').encode('utf-8'))
    if size > ALWAYS_ON_MAX:
        errs.append('GLOBAL-RULES.md %d 字节，超过常驻上限 %d：加常驻文字要删或挪走等量文字（见 AGENTS.md 红线「常驻预算」）'
                    % (size, ALWAYS_ON_MAX))
    else:
        notes.append('GLOBAL-RULES.md %d / %d 字节' % (size, ALWAYS_ON_MAX))
    texts = {n: read(root, n) for n in ENTRY}
    for n, t in texts.items():
        for p in mentioned_paths(t):
            if not os.path.exists(os.path.join(root, p)):
                errs.append('%s 提到 %s，仓库里没有这个文件' % (n, p))
    alltext = '\n'.join(texts.values())
    wl = whitelist(root)
    for p in wl:
        if not os.path.exists(os.path.join(root, p)):
            errs.append('bin/internal-scripts.txt 白名单里的 %s 已不存在，删掉那一行' % p)
    for p in scripts(root):
        if p in wl:
            continue
        base = os.path.basename(p); stem = os.path.splitext(base)[0]
        if p in alltext or named(base, alltext) or named(stem, alltext):
            continue
        errs.append('%s 没在任何入口文件（%s）被提到：给 AI 用的就在入口写一句，内部辅助的写进 bin/internal-scripts.txt 并说明'
                    % (p, '、'.join(ENTRY)))
    for s in skills(root):
        if not named(s, alltext):
            errs.append('skills.md 列的技能 %s 没在任何入口文件被点名' % s)
    return errs, notes


if __name__ == '__main__':
    errs, notes = check(sys.argv[1] if len(sys.argv) > 1 else '.')
    for m in notes:
        print('✔ ' + m)
    for m in errs:
        print('✖ ' + m)
    if not errs:
        print('✔ 常驻预算与引用检查通过')
    sys.exit(1 if errs else 0)
