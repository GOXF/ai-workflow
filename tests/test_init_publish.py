"""bin/init-publish.py：同一段初始化步骤同时发布成 /init 纯文本和技能 aiw-init（2026-12-11）。"""
import os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BODY = "这是我（GOXF）一个人的项目。\n0. 先自检\n5. 汇报完等我说需求。"


class T(unittest.TestCase):
    def run_pub(self, local):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "local.md"), "w", encoding="utf-8").write(local)
        env = dict(os.environ, AIW_OPS=d, AIW_INIT_OUT=os.path.join(d, "out/init.txt"),
                   AIW_SKILL_OUT=os.path.join(d, "out/skills/aiw-init/SKILL.md"))
        r = subprocess.run([sys.executable, os.path.join(ROOT, "bin/init-publish.py")],
                           env=env, capture_output=True, text=True)
        return d, r

    def test_both_published_same_body(self):
        d, r = self.run_pub("前言\n" + BODY + "\n后记")
        self.assertEqual(r.returncode, 0, r.stderr)
        init = open(os.path.join(d, "out/init.txt"), encoding="utf-8").read()
        skill = open(os.path.join(d, "out/skills/aiw-init/SKILL.md"), encoding="utf-8").read()
        self.assertIn(BODY, init)
        self.assertTrue(skill.startswith("---\nname: aiw-init\n"))
        self.assertIn("description:", skill.split("---")[1])
        self.assertIn(BODY, skill)
        self.assertNotIn("后记", skill)

    def test_credential_blocks(self):
        d, r = self.run_pub(BODY.replace("先自检", "token=abc"))
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(d, "out/skills/aiw-init/SKILL.md")))


if __name__ == "__main__":
    unittest.main()
