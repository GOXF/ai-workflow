#!/usr/bin/env python3
"""老 AI 指向检查离线测试：python3 tests/test_oldai_check.py"""
import importlib.util, os
spec = importlib.util.spec_from_file_location('oc', os.path.join(os.path.dirname(__file__), '..', 'bin', 'oldai-check.py'))
oc = importlib.util.module_from_spec(spec); spec.loader.exec_module(oc)
assert oc.check(['README.md'], '')[0]
assert not oc.check(['WORKFLOW.md'], '')[0]
assert not oc.check(['onboarding.md', 'CHANGELOG.md'], '负责：Hark')[0]
assert oc.check(['WORKFLOW.md', 'GLOBAL-RULES.md'], '')[0]
assert oc.check(['onboarding.md'], '说明：不影响 老 AI，只改错字')[0]
assert oc.check(['WORKFLOW.md'], '不影响老AI')[0]
print('✔ oldai-check 离线测试 6 项通过')
