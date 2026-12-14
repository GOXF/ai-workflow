"""A14/A15：经真实 CLI 解析和校验，到进程内模拟写边界为止。"""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("mg", Path(__file__).resolve().parents[1] / "bin/merge.py")
mg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mg)
REPO, HEAD, BASE = "GOXF/ai-workflow", "a"*40, "b"*40
PERMIT = dict(action="merge", repo=REPO, pr=9, sha=HEAD, base="main", base_sha=BASE,
              method="squash", expires=4102444800)


def scenario(flags=(), change=None, grant=None):
    writes, reads = [], []
    pr_runs = f'/repos/{REPO}/actions/runs?head_sha={HEAD}&event=pull_request&per_page=100&page=1'
    def github(method, path, body=None):
        if method != "GET":
            writes.append((method, path, body))
            return {"merged": change != "unconfirmed"}
        reads.append(path)
        if path.endswith("/pulls/9"):
            changed = change == "head-changed" and reads.count(path) > 1
            late = reads.count(pr_runs) == 2
            return dict(number=9, state="open", draft=change == "draft" or (change == "late-draft" and late),
                        mergeable=True, changed_files=2 if change in ("short-files", "duplicate-files") else 1,
                        title="修主线", body="用户同意带红合并：demo", user=dict(type="Bot", login="demo[bot]"),
                        head=dict(sha="f"*40 if changed else HEAD),
                        base=dict(sha=BASE, ref="main", repo=dict(full_name=REPO)))
        if "/files?" in path:
            row = dict(filename="test.txt", status="modified")
            return [row, row] if change == "duplicate-files" else [row]
        if "/branches/" in path: return {"commit": {"sha": "c"*40 if change == "base-changed" else BASE}}
        assert "/actions/runs?head_sha=" in path
        pr = HEAD in path
        names = ["check", "owner", "oldai"] if pr else ["check"]
        if change == "missing" and pr: names.pop()
        if change == "no-base" and not pr: names.clear()
        rows = []
        for n, name in enumerate(names, 1):
            run = dict(name=name, path=f".github/workflows/{name}.yml", status="completed", id=n,
                       conclusion="success", run_attempt=1, run_number=5, head_sha=HEAD if pr else BASE,
                       event="pull_request" if pr else "push", head_branch="main",
                       pull_requests=[dict(number=9, head=dict(sha=HEAD), base=dict(sha=BASE))])
            if pr:
                if change == "old-sha": run["head_sha"] = "c"*40
                if change == "rebased": run["pull_requests"][0]["base"]["sha"] = "f"*40
                if change == "late-red" and reads.count(path) > 1: run["conclusion"] = "failure"
                if change == "wrong-pr": run["pull_requests"][0]["number"] = 8
                if change == "spoof": run["path"] = ".github/workflows/other.yml"
                if change == "event": run["event"] = "push"
                if change == "pending": run["status"] = "in_progress"
                if change in ("skipped", "neutral", "failure"): run["conclusion"] = change
                if change == "red-retry": run.update(run_attempt=2, conclusion="failure")
                if change in ("unknown-link", "other-base", "older-red") and n == 1:
                    extra = dict(run, id=99, run_number=4 if change == "older-red" else 6, conclusion="failure")
                    if change == "unknown-link": extra["pull_requests"] = []
                    if change == "other-base":
                        extra["pull_requests"] = [dict(number=9, head=dict(sha=HEAD), base=dict(sha="f"*40))]
                    rows.append(extra)
            elif change == "base-red": run["conclusion"] = "failure"
            elif change == "unknown-branch":
                rows.append(dict(run, id=91, run_number=7, head_branch=None, conclusion="failure"))
            rows.append(run)
        if change == "no-count": return {"workflow_runs": rows}
        if change == "duplicate-runs": rows.append(rows[0])
        short = change == "short-main" and not pr or change == "short-recheck" and pr and reads.count(path) > 1
        return {"workflow_runs": rows, "total_count": len(rows) + int(short)}

    def trusted(ticket):
        if ticket == "fence-receipt" and change != "no-fence":
            return dict(PERMIT, action="isolate_deployment", method=(grant or {}).get("method","squash"), base_sha="e"*40 if change == "stale-fence" else BASE)
        if ticket != "receipt": raise OSError
        return dict(PERMIT, **(grant or {}))

    original_fp = mg.fp_ok
    def fingerprint(value):
        if change == "late-fp" and reads.count(pr_runs) > 1:
            return False, "changed"
        return original_fp(value)

    args = ["merge.py", REPO, "9", "--fp", mg.rules_fp(), "--reread", *flags]
    with (patch.object(mg, "api", github), patch.object(mg.guardstate, "trusted", trusted),
          patch.object(mg, "rules_last_change", return_value=(1, "test")), patch.object(mg, "fp_ok", fingerprint),
          patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()),
          contextlib.redirect_stderr(io.StringIO())):
        try: mg.main()
        except SystemExit as e: return e.code, writes
    return 0, writes


ok = ["--approval", "receipt"]
for phrase in ("好", "合并 #9", "不要合并", "已授权合并", "用户同意带红合并：demo"):
    assert not mg.auth_ok(phrase)[0]
    assert scenario(["--auth", phrase]) == (4, [])
for field, value in (("repo", "O/other"), ("pr", 10), ("action", "delete"), ("method", "merge"),
                     ("base", "dev"), ("base_sha", "d"*40), ("sha", "a"*39 + "f"),
                     ("expires", 1), ("revoked", True), ("condition", "later"), ("approved", False)):
    assert scenario(ok, grant={field: value}) == (4, []), field
assert scenario(["--approval", "../token"]) == (4, [])
assert scenario(ok + ["--allow-red"]) == (4, [])
assert scenario(ok + ["--train", "group"]) == (4, [])
assert scenario(["--dry-run"]) == (0, [])
assert scenario(["--dry-run"], change="base-changed") == (1, [])
assert scenario(ok, change="older-red") == scenario(ok)
assert scenario(ok, change="late-fp") == (3, [])
assert scenario(ok + ["--method", "rebase"]) == (2, [])
for bad in ("no-fence", "stale-fence"):
    assert scenario(ok, change=bad) == (4, [])
for bad in ("rebased", "late-red", "old-sha", "wrong-pr", "event", "draft", "missing", "no-base", "base-red", "red-retry",
            "pending", "skipped", "neutral", "failure", "spoof", "head-changed", "base-changed", "late-draft",
            "short-files", "duplicate-files", "no-count", "short-main", "short-recheck", "duplicate-runs",
            "unknown-link", "other-base", "unknown-branch"):
    assert scenario(ok, change=bad) == (1, []), bad
for method in ("squash", "merge"):
    code, writes = scenario(ok + ["--method", method], grant={"method": method})
    assert code == 0 and writes == [("PUT", f"/repos/{REPO}/pulls/9/merge", {"merge_method": method, "sha": HEAD})]
code, writes = scenario(ok, change="unconfirmed")
assert code == 1 and len(writes) == 1
print("A14/A15 OK: scoped fresh approval, exact SHA + workflows, one confirmed mock write only")
