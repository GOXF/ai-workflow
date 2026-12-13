#!/usr/bin/env python3
"""依统一目录判定旧端影响。说明文字不能替代可核实的 GLOBAL-RULES.md 更新。"""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rulecatalog


def check(files, body):
    hit = [f for f in files if rulecatalog.impacts(f)[0]]
    if not hit or 'GLOBAL-RULES.md' in files:
        return True, '✔ 老 AI 指向检查通过'
    return False, ('✖ 改了 %s 却没更新 GLOBAL-RULES.md，旧端无法发现。'
                   '补充适用指向；不接受正文自述豁免。' % ', '.join(hit))


if __name__ == '__main__':
    fs = subprocess.run(['git', 'diff', '--no-renames', '--name-only', '-z', sys.argv[1] + '...HEAD', '--'],
                        capture_output=True, check=True).stdout.decode('utf-8').rstrip('\0').split('\0')
    ok, msg = check(fs, os.environ.get('PR_BODY', ''))
    print(msg)
    sys.exit(0 if ok else 1)
