#!/usr/bin/env python3
"""老 AI 指向检查离线测试：python3 tests/test_oldai_check.py"""
import importlib.util, os
spec = importlib.util.spec_from_file_location('oc', os.path.join(os.path.dirname(__file__), '..', 'bin', 'oldai-check.py'))
oc = importlib.util.module_from_spec(spec); spec.loader.exec_module(oc)
assert oc.check(['README.md'], '')[0]
assert not oc.check(['WORKFLOW.md'], '')[0]
assert not oc.check(['onboarding.md', 'CHANGELOG.md'], '负责：Hark')[0]
assert oc.check(['WORKFLOW.md', 'GLOBAL-RULES.md'], '')[0]
assert not oc.check(['onboarding.md'], '说明：不影响 老 AI，只改错字')[0]
assert not oc.check(['WORKFLOW.md'], '不影响老AI')[0]
# CI.md、docs/、templates/ 也盯（2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批）
assert not oc.check(['CI.md'], '')[0]
assert not oc.check(['docs/vault.md'], '')[0]
assert not oc.check(['templates/OPENING.md'], '')[0]
assert oc.check(['docs/vault.md', 'GLOBAL-RULES.md'], '')[0]
assert not oc.check(['templates/reply.md'], '不影响老 AI')[0]
assert oc.check(['lessons/archive.md', 'references/items/x.md'], '')[0]
for name in ('skills.md', 'lessons/README.md', 'STANDARD.md', 'AGENTS.md'):
    assert not oc.check([name], '不影响老 AI：仅改文字')[0]
    assert oc.check([name, 'GLOBAL-RULES.md'], '')[0]
print('✔ oldai-check U06 通过')
