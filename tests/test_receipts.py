"""W06 | real endpoint reads, process reload and independent readback in a temp directory."""
from contextlib import closing
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from runnorm.console import load_and_verify, receipts, overlay
from runnorm.preview import original
from runnorm.store import open_store
from runnorm.releases import Releases
from runnorm.work import Work
from test_release_sync import HISTORY, history, rejected


def preview(tmp):
    with closing(open_store(tmp / "state.db")) as db:
        return exercise(tmp, db)


def exercise(tmp, db):
    epoch = 1767402000
    rules = Releases(db)
    work = Work(rules)

    def loader(files):
        return json.loads(subprocess.run([sys.executable, "-I", "-B", "-c",
            "import sys,json,hashlib; data=json.load(sys.stdin.buffer); "
            "assert '每 30 分钟' in data['workflow'];"
            "print(json.dumps({k:hashlib.sha256(v.encode()).hexdigest() for k,v in data.items()}))"],
            input=json.dumps(files).encode(), capture_output=True, check=True).stdout)

    history(HISTORY[0], tmp / "old")
    history(HISTORY[1], tmp / "new")
    rules.publish(tmp / "old", 1)
    for name, mode in (("在线端", "managed"), ("恢复端", "offline"), ("聊天端", "chat"),
                       ("故障端", "managed"), ("未连接", "offline"), ("待加载", "managed")):
        rules.register(name, "示例", mode)
        rules.assign(name, "T-170", ["workflow"], "running")
    rules.register("another-project", "separate")
    rules.sync("恢复端", epoch + 100)
    token = work.start("示例", "T-170", "聊天端", "review", epoch + 100)
    old = work.current("示例", "T-170")
    rules.publish(tmp / "new", 2)
    rules.sweep(epoch + 200, "push")
    assert load_and_verify(rules, "在线端", epoch + 201, loader)
    assert not load_and_verify(rules, "故障端", epoch + 201, lambda _: (_ for _ in ()).throw(OSError()))
    names = ["未登记"]
    initial = receipts(rules, "示例", names)
    assert len(initial) == 7 and any(r["reason"] == "待补齐" for r in initial)
    rules.sync("恢复端", epoch + 203, "resume")
    assert load_and_verify(rules, "恢复端", epoch + 204, loader)
    result = work.check("示例", "T-170", "review", token, old, epoch + 205)
    assert not result["ok"]
    assert work.check("示例", "T-170", "review", token, result["required"], epoch + 206)["ok"]
    rows = receipts(rules, "示例", names)
    assert [r["reason"] for r in rows].count("验证通过") == 2
    assert {"未登记", "未发布到服务", "已登记 · 无回执", "封闭端 · 加载未知", "已送达 · 加载未知"} <= {r["reason"] for r in rows}
    assert not any(r["endpoint"] == "another-project" for r in rows)
    template = original()
    assert overlay(template) == template
    html = overlay(template, sync=rows)
    assert html.count('id="rn-sync"') == 1
    for tab in ("flow", "rules", "live", "ci"):
        assert f'class="wtab" data-p="{tab}"' in html
    assert "未发布到服务" in html and "another-project" not in html and "复核交付 1/1" in html
    assert receipts(rules, "示例", names) == rows
    # A failed reload invalidates even a previous success for the same revision.
    def status():
        return next(row["reason"] for row in receipts(rules, "示例", names) if row["endpoint"] == "在线端")
    rules.acknowledge("在线端", 2, "loaded", epoch + 207, error=True)
    assert status() == "未发布到服务"
    rejected(rules.acknowledge, "在线端", 2, "verified", epoch + 207)
    rules.acknowledge("在线端", 2, "loaded", epoch + 208)
    assert status() == "已加载 · 待验证"
    rules.acknowledge("在线端", 2, "verified", epoch + 209)
    assert status() == "验证通过"
    rules.acknowledge("在线端", 2, "verified", epoch + 210, error=True)
    assert status() == "验证失败"
    rules.acknowledge("在线端", 2, "loaded", epoch + 211)
    assert status() == "已加载 · 待验证"
    danger = overlay(template, sync=[dict(rows[0], endpoint="<script>invalid</script>")])
    assert "&lt;script&gt;invalid" in danger and "<script>invalid</script>" not in danger
    print("U08/U10: online + offline verified, chat reviewed with load unknown; 4 original tabs, 7 rows")
    return html, rows


if __name__ == "__main__":
    with TemporaryDirectory() as d:
        preview(Path(d))
