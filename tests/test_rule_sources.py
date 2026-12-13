"""R1/U06/U07：模拟项目副本，离线验唯一正本、旧接口、冲突、锚点及还原。"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "baseline"))
import rules_preview as preview
import rulecatalog as c
import rulefp

os.environ["AIW_ROOT"] = str(ROOT)
spec = importlib.util.spec_from_file_location("mcp_rules", ROOT / "bin/mcp-rules.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def refused(f, *args, **kwargs):
    try:
        f(*args, **kwargs)
    except (ValueError, OSError):
        return
    raise AssertionError("未拒绝：" + f.__name__)


c.validate()
assert len(c.RULES) == len(c.BY_PATH) == len(m.available()) == len(rulefp.each(ROOT)) == 27
assert set(c.LEGACY) <= m.available().keys()
for name, (path, _) in c.RULES.items():
    rule = m.read_rule(name)
    assert m.read_rule(path) == rule
    assert rule["text"].encode() == (ROOT / path).read_bytes()
    assert rule["fingerprint"] == rulefp.fp_file(ROOT / path)
    assert c.impacts(path) == (True, True)
for path in ("../GLOBAL-RULES.md", "local.md", "runtime/auth.json", "docs/plans/scheduler.md"):
    refused(m.read_rule, path)
refused(c.validate, sources=c.SOURCES + (c.SOURCES[0],))
refused(c.validate, requirements=c.REQUIREMENTS + (("R.ci", "workflow", ()),))
refused(c.validate, requirements=(("R.missing", "page.workflow", ()),))
refused(c.validate, relations=c.RELATIONS + (("global-rules", "覆盖", "agents"),))
refused(c.validate, relations=(("workflow", "替代", "missing"),))
print("R1/U06 OK: 27 sources, old names, no duplicate/dangling/cyclic authority")

with TemporaryDirectory() as tmp:
    d = Path(tmp)
    source, custom = d / "current", d / "project"
    for name in c.BY_PATH:
        dst = source / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dst)
    shutil.copytree(source, custom)
    initial = rulefp.applicable(source)
    assert initial == rulefp.applicable(ROOT)
    secret = source / "local.md"
    secret.write_text("synthetic", encoding="utf-8")
    assert initial == rulefp.applicable(source)
    extra = source / "docs/new-unregistered.md"
    extra.write_text("demo", encoding="utf-8")
    refused(rulefp.applicable, source)
    extra.unlink()
    for name in ("skills.md", "lessons/README.md"):
        p = source / name
        p.write_bytes(p.read_bytes() + b"\nchange\n")
        version = rulefp.applicable(source)
        assert version != initial
        initial = version
    f = "templates/OPENING.md"
    local = (custom / f).read_bytes() + b"\nproject-only\n"
    (custom / f).write_bytes(local)
    (source / f).write_bytes((source / f).read_bytes() + b"\nupstream-only\n")
    anchor = source / "docs/diagrams.md"
    b = anchor.read_bytes()
    anchor.write_bytes(b + b"\n[local](memory.md#missing-anchor)\n")
    refused(preview.check_links, source)
    anchor.write_bytes(b + b'\n<a id="old-id"></a>\n[local](#old-id)\n')
    preview.check_links(source)
    out = d / "review"
    version, rows = preview.preview(ROOT, source, custom, out)
    assert len(rows) == 27 and version == rulefp.applicable(source)
    assert (out / "legacy" / f).read_bytes() == (custom / f).read_bytes() == local
    diff = (out / "review" / (f + ".diff")).read_text(encoding="utf-8")
    assert "upstream-only" in diff and "project-only" in diff
    assert (out / "legacy/skills.md").read_bytes() == (source / "skills.md").read_bytes()
    refused(preview.preview, ROOT, source, custom, out)
    refused(preview.preview, ROOT, source, custom, custom / "unsafe")
    drift = out / "legacy/lessons/README.md"
    changed = drift.read_bytes()
    drift.write_bytes(b"human edit")
    refused(preview.restore, out)
    assert (out / "legacy/skills.md").read_bytes() == (source / "skills.md").read_bytes()
    drift.write_bytes(changed)
    preview.restore(out)
    assert all((out / "legacy" / p).read_bytes() == (custom / p).read_bytes() for p in c.BY_PATH)
    assert (out / "review" / (f + ".diff")).exists()
    anchor.write_bytes(b"no original headings")
    refused(preview.preview, ROOT, source, custom, d / "lost")
    if os.name == "posix":
        link = source / "skills.md"
        link.unlink()
        link.symlink_to(secret)
        refused(rulefp.applicable, source)
        m.ROOT = str(source)
        assert "skills-guide" not in m.available()
        refused(m.read_rule, "skills-guide")
print("U07 OK: custom kept, diff visible, anchors checked, restore preflight and byte equality")


# 在没有网络和 SDK 的环境里实际执行工具注册和回调，不模拟工具自身的结果。
import asyncio
from types import SimpleNamespace
from unittest.mock import patch

class Registry:
    def __init__(self, *args, providers, **kwargs):
        self.provider, self.tools = providers[0], {}

    def tool(self, f):
        self.tools[f.__name__] = f
        return f

sdk = SimpleNamespace(FastMCP=Registry, Skill=SimpleNamespace(from_files=lambda files: files))
with patch.dict(sys.modules, {"fastmcp": sdk, "fastmcp.skills.provider": SimpleNamespace(SkillCatalogProvider=list)}),         patch.dict(os.environ, {"AIW_MCP_TOKEN": ""}):
    m.ROOT = str(ROOT)
    app = m.build()
    values = app.tools["fingerprint"]()
    assert values["total"] == rulefp.total(rulefp.each(ROOT))
    assert values["applicable"] == rulefp.applicable(ROOT)
    assert len(app.tools["list_rules"]()) == 27
    assert len(asyncio.run(app.provider.load_skills())) == 7
    for key, (path, _) in c.RULES.items():
        assert app.tools["get_rule"](path)["fingerprint"] == values[key]
    refused(app.tools["get_rule"], "../local.md")
print("MCP callbacks OK: legacy 7, readable 27, old and applicable fingerprints")

# A managed endpoint can have a different working tree, or none at all.
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
sys.path.insert(0, str(ROOT))
from runnorm.releases import Releases
from runnorm.store import open_store

with TemporaryDirectory() as tmp:
    ledger = Path(tmp) / "release.db"
    with closing(open_store(ledger)) as db, patch.dict(os.environ, AIW_RULE_LEDGER=str(ledger), AIW_RULE_ENDPOINT="desk"):
        rules = Releases(db)
        rules.register("desk", "demo")
        rules.publish(ROOT, 1)
        rules.sync("desk", 1)
        rows = rules.get(1)["entries"]
        expected = {name:row["sha256"][:12] for name, row in rows.items()}
        total = rulefp.total([(p, expected[c.BY_PATH[p.replace(os.sep, "/")]]) for p in rulefp.rule_files(ROOT)])
        m.ROOT = str(Path(tmp) / "no-local-rules")
        managed = app.tools["fingerprint"]()
        assert managed == dict(expected, total=total, seq=1, applicable=values["applicable"])
        assert managed["global-rules"] != values["global-rules"]
        rules.disable_rule("lessons")
        visible = app.tools["fingerprint"]()
        assert "lessons" not in visible and visible["total"] != total
        assert len(asyncio.run(app.provider.load_skills())) == 6
        with redirect_stdout(StringIO()) as out:
            assert m.main(["--check"]) == 0
        lines = out.getvalue().splitlines()
        assert {s.split()[0]:s.split()[-1] for s in lines[:-1]} == {k:v for k,v in expected.items() if k != "lessons"}
        assert lines[-1] == "applicable " + values["applicable"]
        for key in rows:
            rules.disable_rule(key)
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            assert m.main(["--check"]) != 0 and not out.getvalue() and "没有可读规则" in err.getvalue()
            rules.revoke("desk")
            assert m.main(["--check"]) != 0 and not out.getvalue() and "无法读取" in err.getvalue()
        refused(app.tools["fingerprint"])
print("W03/W04: managed check and total use delivered bytes, omitted disabled rules, revoked denied")
