#!/usr/bin/env python3
"""把 /root/ops/local.md 里填好的初始化步骤发布成只读纯文本，供 https://<规则服务域名>/init 访问；
同一段再加上 templates/OPENING-SKILL-HEAD.md 的头部，发布成技能 aiw-init（<规则服务域名>/skills/aiw-init/SKILL.md），
用户只发一行「装这个技能」即可（2026-12-11 加，借鉴 Tencent/teamai-cli，用户 12:05 北京「要」）。

只取 local.md 中从「这是我（GOXF）」到「5. 汇报完等我说需求。」这一段（不含密码、钥匙）。
内容没变就不写。服务器 cron 每 5 分钟跑一次；改完 local.md 也可手动跑。2026-12-09 建（用户 15:42 北京「可以」）。
"""
import os, sys
SRC = os.path.join(os.environ.get("AIW_OPS", "/root/ops"), "local.md")
DST = os.environ.get("AIW_INIT_OUT", "/var/www/aiw-init/init.txt")
SKILL_DST = os.environ.get("AIW_SKILL_OUT", "/var/www/aiw-init/skills/aiw-init/SKILL.md")
HEAD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "OPENING-SKILL-HEAD.md")
START, END = "这是我（GOXF）", "5. 汇报完等我说需求。"

def main():
    s = open(SRC, encoding="utf-8").read()
    i = s.find(START); j = s.find(END, i)
    if i < 0 or j < 0:
        sys.exit("local.md 里找不到初始化步骤段落的开头或结尾，未发布")
    text = "初始化步骤（AI 开工前按顺序做）\n\n" + s[i:j + len(END)] + "\n"
    for bad in ("BEGIN OPENSSH", "PRIVATE KEY", "password=", "token="):
        if bad in text:
            sys.exit(f"段落里出现疑似凭据（{bad}），未发布")
    head = open(HEAD, encoding="utf-8").read().rstrip("\n")
    skill = head + "\n\n# 初始化步骤\n\n" + s[i:j + len(END)] + "\n"
    write(DST, text)
    write(SKILL_DST, skill)


def write(dst, text):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst) and open(dst, encoding="utf-8").read() == text:
        return
    tmp = dst + ".tmp"
    open(tmp, "w", encoding="utf-8").write(text)
    os.chmod(tmp, 0o644); os.replace(tmp, dst)
    print("已发布", dst)

if __name__ == "__main__":
    main()
