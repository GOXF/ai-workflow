#!/usr/bin/env python3
"""PR 改了 WORKFLOW.md / onboarding.md / CI.md / docs/ / templates/ 却没改 GLOBAL-RULES.md，且正文没写「不影响老 AI」就失败。
已接入的老 AI 只对 GLOBAL-RULES 指纹，规则文件里的新步骤不在 GLOBAL-RULES 留指向就没人发现（2026-12-05 加）。
CI.md、docs/、templates/ 也盯（2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批）。
用法：oldai-check.py <基线提交>，PR 正文从环境变量 PR_BODY 读。"""
import os, subprocess, sys

WATCH = ('WORKFLOW.md', 'onboarding.md', 'CI.md')
WATCH_DIRS = ('docs/', 'templates/')
MARK = '不影响老AI'


def check(files, body):
    hit = [f for f in files if f in WATCH or f.startswith(WATCH_DIRS)]
    if not hit or 'GLOBAL-RULES.md' in files:
        return True, '✔ 老 AI 指向检查通过'
    if MARK in (body or '').replace(' ', '').replace('\u3000', ''):
        return True, '✔ 改了 %s，PR 正文已写「不影响老 AI」' % ', '.join(hit)
    return False, ('✖ 改了 %s 却没改 GLOBAL-RULES.md：老 AI 只对 GLOBAL-RULES 指纹，看不到新步骤。'
                   '新增老 AI 也要做的步骤，同一个 PR 在 GLOBAL-RULES 加一句指向；确实不影响老 AI，'
                   'PR 正文写「不影响老 AI」后重跑（见 AGENTS.md 红线）' % ', '.join(hit))


if __name__ == '__main__':
    fs = subprocess.run(['git', 'diff', '--name-only', sys.argv[1] + '...HEAD'],
                        capture_output=True, text=True).stdout.split()
    ok, msg = check(fs, os.environ.get('PR_BODY', ''))
    print(msg)
    sys.exit(0 if ok else 1)
