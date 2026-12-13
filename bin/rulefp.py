#!/usr/bin/env python3
"""规则总指纹：audit.py --fp 与规则服务 fingerprint 共用（2026-12-13 加）。
总指纹 = 下列文件「路径 指纹」逐行拼起来再取 sha256 前 12 位；任何一份规则或文档变了，总指纹就变。"""
import glob, hashlib, os

RULE_FILES = ['GLOBAL-RULES.md', 'onboarding.md', 'WORKFLOW.md', 'STANDARD.md', 'CI.md', 'skills.md',
              'AGENTS.md', 'lessons/README.md', 'templates/reply.md']
GLOBS = ('templates/OPENING*.md', 'docs/*.md')   # docs/plans/ 是计划，不算规则


def fp_file(path):
    try:
        with open(path, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]
    except OSError:
        return '缺失'


def rule_files(root):
    fs = [f for f in RULE_FILES if os.path.isfile(os.path.join(root, f))]
    for pat in GLOBS:
        fs += sorted(os.path.relpath(f, root) for f in glob.glob(os.path.join(root, pat)))
    return fs


def each(root):
    return [(f, fp_file(os.path.join(root, f))) for f in rule_files(root)]


def total(pairs):
    return hashlib.sha256(''.join('%s %s\n' % x for x in pairs).encode()).hexdigest()[:12]
