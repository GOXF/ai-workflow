"""W01: 只读本地固定 Git 对象，不读取运行目录，也不自动拉取缺失对象。"""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import argparse
import ast
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
HISTORY = "bf64b6d216c692589a9e2654bbc04d86c0e0b6b7"
MAIN = "5105476911c6166bff01db7066a531f992cbd373"
CONSOLE = "758939ca01371352e909cb831f6454374388dd7b"


def snapshot(commit):
    if commit not in (HISTORY, MAIN, CONSOLE):
        raise ValueError("只回放登记过的提交")
    if not __debug__:
        raise SystemExit("回放依赖断言，请勿用 -O")
    result = subprocess.run(
        ["git", "--no-replace-objects", "-c", "core.autocrlf=false",
         "archive", "--format=zip", commit], cwd=HERE.parent, capture_output=True,
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""))
    if result.returncode:
        raise SystemExit(f"需要本地 Git 对象 {commit}：{result.stderr.decode(errors='replace')}")
    return ZipFile(BytesIO(result.stdout))


def language(path, data):
    if path.endswith(".woff2"):
        return "binary"
    if data.startswith(b"#!"):
        return "Python" if b"python" in data.splitlines()[0] else "Shell"
    return {".py": "Python", ".rs": "Rust", ".md": "Markdown", ".html": "HTML",
            ".yml": "YAML", ".ps1": "PowerShell", ".sh": "Shell", ".json": "JSON",
            ".service": "systemd", ".timer": "systemd"}.get(Path(path).suffix, "other")


def owner(path):
    # 责任是后续核验包，不是删除授权。未找到调用者也保留入口。
    for prefix, package in (
        ("tests/", "W01"), (".github/", "W02"), ("bin/ci/bridgerun", "W15"),
        ("bin/ci/walkcheck", "W02"), ("bin/ci/prwatch", "W02"), ("bin/ci/reap", "W15"), ("bin/ci/stuck", "W16"), ("bin/ci/", "W14"),
        ("bin/vault/", "W12"), ("bin/key", "W12"), ("bin/bridge/", "W13"),
        ("bin/shell-mcp/", "W13"), ("bin/hark/", "W13"), ("bin/merge", "W02"),
        ("bin/pick", "W14"), ("bin/machines-idle", "W14"), ("bin/forksync", "W04"),
        ("bin/oldai", "W04"), ("bin/ops-pull", "W04"), ("bin/claim", "W07"), ("bin/audit", "W05"),
        ("bin/ref", "W10"), ("references/", "W10"), ("lessons/", "W20"),
        ("bin/lesson", "W20"), ("handoff/", "W08"), ("console/render", "W12"),
        ("console/vars", "W12"), ("console/src/gen.", "W09"),
        ("console/src/template", "W09"), ("console/src/refresh", "W08"),
        ("console/src/watch", "W04"), ("console/src/wfgen", "W06"),
        ("console/src/flowgen", "W06"), ("console/src/cistat", "W14"),
        ("console/src/reflect", "W19"), ("console/src/task_", "W07"),
        ("console/src/expiry", "W07"), ("console/src/ghmark", "W10"),
        ("console/src/todo_close", "W10"), ("console/systemd/", "W24"),
        ("console/", "W22"),
    ):
        if path.startswith(prefix):
            return package
    return "W03"


def inspect(commit, folder):
    with snapshot(commit) as archive:
        archive.extractall(folder)
        files = {p: archive.read(p) for p in archive.namelist() if not p.endswith("/")}
    rules = runpy.run_path(str(folder / "bin/rulefp.py"))
    pairs = rules["each"](str(folder))
    posix = [(p.replace("\\", "/"), h) for p, h in pairs]
    paths, lines, jobs = {}, Counter(), {}
    names = Counter(Path(p).name for p in files)
    words = {p: set(re.findall(rb"[A-Za-z0-9_.-]+", body))
             for p, body in files.items() if not p.endswith(".woff2")}
    for path, data in files.items():
        lang = language(path, data)
        count = 0 if lang == "binary" else len(data.decode().splitlines())
        lines[lang] += count
        paths[path] = dict(sha256=sha256(data).hexdigest(), language=lang, lines=count,
                           owner=owner(path))
        if lang == "Python":
            for node in ast.walk(ast.parse(data, filename=path)):
                if isinstance(node, ast.Import):
                    modules = [item.name for item in node.names]
                elif isinstance(node, ast.ImportFrom):
                    modules = [node.module or ""]
                else:
                    continue
                for module in modules:
                    filename = module.split(".")[-1] + ".py"
                    if names[filename] == 1:
                        words[path].add(filename.encode())
        if path.startswith(".github/workflows/"):
            # shortcut: 三份固定工作流的单行 run；改成矩阵或多行时重新核验。
            jobs[path] = re.findall(r"(?m)^\s*run: (.+)$", data.decode())
    # 文件名、静态 import 仅是线索；同名文件只认完整相对路径。
    for path, row in paths.items():
        if path.startswith(("bin/", "console/", "tests/")):
            name = Path(path).name
            row["mentions"] = [p for p, tokens in words.items() if p != path and (
                name.encode() in tokens if names[name] == 1 else path.encode() in files[p])]
    ci = {p: re.findall(r"\bpython3 (tests/test_\w+\.py)\b", "\n".join(cmds))
          for p, cmds in jobs.items()}
    called = {name for group in ci.values() for name in group}
    tests = {p for p in paths if re.fullmatch(r"tests/test_\w+\.py", p)}
    assert called <= tests
    summary = dict(commit=commit, files=len(paths), markdown=sum(p.endswith(".md") for p in paths),
                   tests=len(tests), ci_unique=len(called), ci_missing=sorted(tests - called),
                   rule_files=len(pairs), native=rules["total"](pairs),
                   canonical=rules["total"](posix), physical_lines=dict(lines))
    return dict(summary=summary, paths=paths, rules=posix, ci=ci, commands=jobs)


def delta(before, after):
    a, b = before["paths"], after["paths"]
    return dict(added=sorted(b.keys() - a.keys()), removed=sorted(a.keys() - b.keys()),
                changed=sorted(p for p in a.keys() & b.keys() if a[p]["sha256"] != b[p]["sha256"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", action="store_true", help="输出完整逐路径证据")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        reports = [inspect(c, Path(tmp) / c) for c in (HISTORY, MAIN, CONSOLE)]
    for report, counts in zip(reports, [(184, 78, 31), (184, 78, 31), (221, 79, 32)]):
        s = report["summary"]
        assert (s["files"], s["markdown"], s["tests"]) == counts
        assert s["rule_files"] == 27 and s["canonical"] == "21ddecd35798"
        assert s["ci_unique"] == 31
    a, b, c = reports
    assert delta(a, b) == dict(added=[], removed=[], changed=[
        "CHANGELOG.md", "bin/ci/bridgerun.py", "tests/test_bridgerun.py"])
    diff = delta(b, c)
    assert len(diff["added"]) == 37 and not diff["removed"] and diff["changed"] == ["CHANGELOG.md"]
    assert {"bin/audit.py", "bin/mcp-rules.py"} <= set(c["paths"]["bin/rulefp.py"]["mentions"])
    assert "console/systemd/task-remind.service" in c["paths"]["console/src/task_remind.py"]["mentions"]
    assert c["summary"]["ci_missing"] == ["tests/test_console.py"]
    assert sorted(map(len, c["ci"].values())) == [1, 2, 29]
    added_code = Counter()
    for path in ("main.rs", "inventory.py", "replay.py", "bench.py"):
        data = (HERE / path).read_bytes()
        added_code[language(path, data)] += len(data.splitlines())
    result = dict(snapshots=reports if args.paths else [r["summary"] for r in reports],
                  history_to_main=delta(a, b), main_to_console=diff, w01_code_lines=dict(added_code))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
