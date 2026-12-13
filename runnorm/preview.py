"""Render only the pinned console template in memory, using the public example variables."""
import json
from pathlib import Path
import re
import runpy
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from datetime import datetime, timezone, timedelta
from zipfile import ZipFile

from .store import digest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "baseline"))
from inventory import CONSOLE, snapshot


INPUTS = ("console/src/gen.py", "console/src/template.html", "console/render.py",
          "console/vars.example.json", "console/src/wfgen.py")
PIN = "e85cba78212fe88495c5f88bc2c65a545a6ab0983ba9fdee9aa81fa80743e104"


def original(today=None):
    packed = ROOT / "baseline" / "preview.zip"
    with TemporaryDirectory() as folder, (ZipFile(packed) if packed.exists() else snapshot(CONSOLE)) as archive:
        if digest({name: digest(archive.read(name)) for name in INPUTS}) != PIN:
            raise ValueError("unrecognized console inputs")
        root = Path(folder)
        for path in INPUTS:
            archive.extract(path, root)
        source = root / "console/src"
        render = runpy.run_path(str(root / "console/render.py"))["render"]
        var = json.loads((root / "console/vars.example.json").read_bytes())
        template = render((source / "template.html").read_bytes().decode(), var)
        wf = runpy.run_path(str(source / "wfgen.py"))
        runtime = root / "demo"
        runtime.mkdir()
        upcoming = dict(unit="demo", kind="一次性", name="合成复核", freq="2026-01-04 10:00")
        expiry = dict(name="示例资源", type="域名", price="—", due="2026-03-01T10:00")
        for name, value in {"ops-tasks.json": [], "daily.json": [dict(time="09:00", title="合成日程")],
                            "expiry.json": [expiry], "reminders.json": {"items": [upcoming], "elsewhere": []}}.items():
            (runtime / name).write_text(json.dumps(value), encoding="utf-8")
        generator = source / "gen.py"
        if today is not None:
            from .today import adapt_generator
            generator.write_bytes(adapt_generator(generator.read_bytes().decode()).encode())
        ns = runpy.run_path(str(generator))["board"].__globals__
        if today is not None:
            from .today import join_items
            ns["runnorm_items"] = lambda items, stamp: join_items(items, today, stamp, ns["AUTO"])
        stamp = datetime(2026, 1, 3, 9, 30, tzinfo=timezone(timedelta(hours=8)))
        ns.update(D=str(runtime), OPS=str(runtime), now=lambda: stamp)
        with patch.dict(sys.modules, ghmark=SimpleNamespace(mark=lambda items: None)), patch.object(sys, "path", sys.path[:]):
            table, resources = ns["expiry"]()
            tasks = ns["tasks"](resources)
            board = ns["board"]()
        slots = {"tasks": tasks, "expiry": table, "wfrules": wf["workflow"](ROOT / "WORKFLOW.md"),
                 "wfci": wf["ci"](ROOT / "CI.md"), "wf_last": "本地快照", "when": "未发布测试版本",
                 "board": '<script id="board-data" type="application/json">'
                          + json.dumps(board, ensure_ascii=False).replace("</", "<\\/") + "</script>"}
        return re.sub(r"<!--A:(\w+)-->", lambda m: slots.get(m[1], ""), template)
