#!/usr/bin/env python3
"""规则类改动合并前要有「五种身份走查」（docs/rule-walkthrough.md，2026-12-11 加，依据：用户 2026-12-11 01:39、01:55 北京）。
PR 改到规则类文件（本仓库和用了这套工作流的项目仓库都算），正文须有「## 走查」一节，五种身份各一行。
merge-check 对 GOXF 所有仓库调用；本仓库 CI（oldai 工作流）也跑。用法：walkcheck.py <基线提交>，PR 正文读环境变量 PR_BODY。"""
import os, re, subprocess, sys

RULE_NAMES = ('GLOBAL-RULES.md', 'onboarding.md', 'WORKFLOW.md', 'STANDARD.md', 'CI.md', 'AGENTS.md',
              'CLAUDE.md', 'GEMINI.md', '.cursorrules', 'copilot-instructions.md')
RULE_PREFIX = ('templates/OPENING', 'templates/reply.md', 'skills/', '.cursor/rules/', '.claude/')
# 五种身份：每种在「走查」节里至少一行出现对应关键词
PERSONAS = (('有服务器 MCP', ('MCP',)), ('能 SSH', ('SSH 直连', '能 SSH')), ('SSH 被代理堵', ('代理',)),
            ('只有浏览器', ('浏览器',)), ('只能聊天', ('聊天',)))
SKIP = '不涉及走查'


def rule_files(files):
    return [f for f in files if os.path.basename(f) in RULE_NAMES or f.startswith(RULE_PREFIX)]


def section(body):
    m = re.search(r'^#{2,3}\s*走查[^\n]*\n(.*?)(?=^#{1,3}\s|\Z)', body or '', re.M | re.S)
    return m.group(1) if m else None


def check(files, body):
    hit = rule_files(files)
    if not hit:
        return True, '✔ 没改规则类文件，不用走查'
    if any(l.strip().startswith(SKIP) for l in (body or '').splitlines()):
        return True, '✔ 改了 %s，正文写了「%s」（须附原因）' % (', '.join(hit), SKIP)
    sec = section(body)
    if sec is None:
        return False, ('✖ 改了规则类文件 %s，PR 正文没有「## 走查」一节：按 docs/rule-walkthrough.md 让 AI 扮演五种身份'
                       '（有服务器 MCP、能 SSH、SSH 被代理堵、只有浏览器、只能聊天）各走一遍，每种写一行' % ', '.join(hit))
    lines = [l for l in sec.splitlines() if l.strip()]
    miss = [n for n, keys in PERSONAS if not any(k in l for l in lines for k in keys)]
    if miss:
        return False, '✖「## 走查」缺这些身份：%s（见 docs/rule-walkthrough.md）' % '、'.join(miss)
    return True, '✔ 规则类改动已写五种身份走查'


if __name__ == '__main__':
    fs = subprocess.run(['git', 'diff', '--name-only', sys.argv[1] + '...HEAD'],
                        capture_output=True, text=True).stdout.split()
    ok, msg = check(fs, os.environ.get('PR_BODY', ''))
    print(msg)
    sys.exit(0 if ok else 1)
