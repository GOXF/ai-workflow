#!/usr/bin/env python3
"""私密目录可配置（2026-12-10）：设 AIW_OPS 时各脚本默认路径跟着走；不设时仍是 /root/ops。"""
import os, sys, subprocess, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = r'''
import sys, importlib.util, os
sys.path.insert(0, os.path.join(%r, "bin")); sys.path.insert(0, os.path.join(%r, "bin", "ci"))
def load(n, p):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
b = os.path.join(%r, "bin")
print(load("la", b + "/lesson-add.py").DEFAULT)
print(load("st", b + "/ci/settings.py").__dict__.get("DEFAULTS", {}).get("alerts", "") if hasattr(load("st", b + "/ci/settings.py"), "DEFAULTS") else "")
''' % (ROOT, ROOT, ROOT)
def run(env):
    e = dict(os.environ); e.pop("AIW_OPS", None); e.pop("SECRET_CATALOG", None); e.pop("LESSONS_FILE", None); e.update(env)
    return subprocess.run([sys.executable, "-c", CODE], capture_output=True, text=True, env=e, cwd=ROOT).stdout.split("\n")
fails = 0
a = run({})
if a[0] != "/root/ops/LESSONS.md" or a[1] != "/root/ops/ALERTS.md": print("✖ 默认路径变了", a); fails += 1
t = tempfile.mkdtemp()
b = run({"AIW_OPS": t})
if b[0] != os.path.join(t, "LESSONS.md") or b[1] != os.path.join(t, "ALERTS.md"): print("✖ AIW_OPS 没生效", b); fails += 1
print("✔ test_ops_path 通过" if not fails else "✖ test_ops_path %d 项失败" % fails); sys.exit(1 if fails else 0)
