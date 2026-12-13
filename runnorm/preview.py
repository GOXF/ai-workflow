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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "baseline"))
from inventory import CONSOLE, snapshot


def original(today=None):
    with TemporaryDirectory() as folder, snapshot(CONSOLE) as archive:
        root = Path(folder)
        for path in ("console/src/gen.py", "console/src/template.html", "console/render.py",
                     "console/vars.example.json", "console/src/wfgen.py"):
            archive.extract(path, root)
        source = root / "console/src"
        render = runpy.run_path(str(root / "console/render.py"))["render"]
        var = json.loads((root / "console/vars.example.json").read_bytes())
        template = render((source / "template.html").read_bytes().decode(), var)
        wf = runpy.run_path(str(source / "wfgen.py"))
        runtime = root / "demo"
        runtime.mkdir()
        for name, value in {"ops-tasks.json": [], "daily.json": [],
                            "reminders.json": {"items": [], "elsewhere": []}}.items():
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
            tasks = ns["tasks"]([])
            board = ns["board"]()
        slots = {"tasks": tasks, "wfrules": wf["workflow"](ROOT / "WORKFLOW.md"),
                 "wfci": wf["ci"](ROOT / "CI.md"), "wf_last": "本地快照", "when": "未发布测试版本",
                 "board": '<script id="board-data" type="application/json">'
                          + json.dumps(board, ensure_ascii=False).replace("</", "<\\/") + "</script>"}
        return re.sub(r"<!--A:(\w+)-->", lambda m: slots.get(m[1], ""), template)
