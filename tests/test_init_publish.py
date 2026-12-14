"""bin/init-publish.py：同一段初始化步骤同时发布成 /init 纯文本和技能 aiw-init（2026-12-11）。"""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BODY = "这是我（GOXF）一个人的项目。\n0. 先自检\n5. 汇报完等我说需求。"


class T(unittest.TestCase):
    def run_pub(self, local):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = tmp.name
        Path(d, "local.md").write_text(local, encoding="utf-8")
        env = dict(os.environ, AIW_OPS=d, AIW_INIT_OUT=os.path.join(d, "out/init.txt"),
                   AIW_SKILL_OUT=os.path.join(d, "out/skills/aiw-init/SKILL.md"))
        r = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', os.path.join(ROOT, "bin/init-publish.py")],
                           env=env, capture_output=True, encoding='utf-8')
        return d, r

    def test_both_published_same_body(self):
        d, r = self.run_pub("前言\n" + BODY + "\n后记")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sum(line.startswith("已发布 ") for line in r.stdout.splitlines()), 2)
        init = Path(d, "out/init.txt").read_text(encoding="utf-8")
        skill = Path(d, "out/skills/aiw-init/SKILL.md").read_text(encoding="utf-8")
        self.assertIn(BODY, init)
        self.assertTrue(skill.startswith("---\nname: aiw-init\n"))
        self.assertIn("description:", skill.split("---")[1])
        self.assertIn(BODY, skill)
        self.assertNotIn("后记", skill)

    def test_credential_blocks(self):
        d, r = self.run_pub(BODY.replace("先自检", "token=abc"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("疑似凭据", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(d, "out/skills/aiw-init/SKILL.md")))


if __name__ == "__main__":
    unittest.main()
