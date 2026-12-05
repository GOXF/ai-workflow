#!/usr/bin/env python3
"""常驻预算与引用检查离线测试：python3 tests/test_rules_check.py"""
import importlib.util, os, tempfile
spec = importlib.util.spec_from_file_location('rc', os.path.join(os.path.dirname(__file__), '..', 'bin', 'rules-check.py'))
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)


def repo(files):
    d = tempfile.mkdtemp()
    for name, text in files.items():
        p = os.path.join(d, name); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w', encoding='utf-8').write(text)
    return d


base = {'GLOBAL-RULES.md': '合并用 /root/ops/bin/merge.py；系统的 /usr/local/bin/secret 不算仓库路径',
        'AGENTS.md': '跑 bin/ref 搜', 'onboarding.md': '', 'WORKFLOW.md': '写代码前用 ponytail',
        'bin/merge.py': '', 'bin/ref': '', 'bin/reflib.py': '',
        'bin/internal-scripts.txt': '# 说明\nbin/reflib.py  # ref 的库\n',
        'skills.md': '| 名字 | 来源 | 说明 |\n| ponytail | x | 精简 |\n'}
errs, _ = rc.check(repo(base)); assert errs == [], errs                      # 1 现状通过
e, _ = rc.check(repo(dict(base, **{'GLOBAL-RULES.md': '字' * 4001})))        # 2 超 12000 字节
assert any('常驻上限' in x for x in e), e
e, _ = rc.check(repo(dict(base, **{'AGENTS.md': '跑 bin/ref 和 bin/gone.py'})))  # 3 提到不存在的路径
assert any('bin/gone.py' in x for x in e), e
e, _ = rc.check(repo(dict(base, **{'bin/new-tool.py': ''})))                  # 4 新脚本没人提
assert any('bin/new-tool.py' in x for x in e), e
e, _ = rc.check(repo(dict(base, **{'bin/new-tool.py': '', 'WORKFLOW.md': '用 ponytail；跑 new-tool 检查'})))
assert e == [], e                                                              # 5 按去扩展名的名字点名也算
e, _ = rc.check(repo(dict(base, **{'skills.md': base['skills.md'] + '| oil-ui（备用） | y | z |\n'})))
assert any('oil-ui' in x for x in e), e                                        # 6 技能没被点名
e, _ = rc.check(repo(dict(base, **{'bin/internal-scripts.txt': 'bin/reflib.py\nbin/old.py # 已删\n'})))
assert any('bin/old.py' in x for x in e), e                                    # 7 白名单里的死条目
e, _ = rc.check(repo(dict(base, **{'AGENTS.md': '跑 refs 搜', 'bin/ref': ''})))  # 8 词边界：refs 不算点名 ref
assert any(x.startswith('bin/ref ') for x in e), e
print('✔ rules-check 离线测试 8 项通过')
