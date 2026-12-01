#!/usr/bin/env python3
"""PR 改了规则或脚本却没记 CHANGELOG.md 就报错。用法：changelog-check.py <基线提交>"""
import subprocess, sys
base = sys.argv[1]
fs = subprocess.run(['git', 'diff', '--name-only', base + '...HEAD'], capture_output=True, text=True).stdout.split()
need = [f for f in fs if f.endswith(('.md', '.py')) and not f.startswith(('handoff/', 'lessons/archive')) and f != 'CHANGELOG.md']
if need and 'CHANGELOG.md' not in fs:
    print('✖ 改了 %s，但没在 CHANGELOG.md 记一行' % ', '.join(need)); sys.exit(1)
print('✔ CHANGELOG 检查通过')
