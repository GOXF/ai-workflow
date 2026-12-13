#!/usr/bin/env python3
"""只读 MCP 服务：把本仓库的工作流规则发布给 AI 工具，永远读仓库当前文件（不留副本）。

两种读法，内容相同：
  1. Skills 扩展（skills/list、skills/get、resources/read）：Claude、Claude Code 等自动发现、按需加载。
  2. 普通工具 list_rules / get_rule / fingerprint：给不支持 Skills 扩展的工具（如 Hark 的 mcpcall）。
另有只读工具 ref_search：搜参考资料库 references/items/（仓库公开内容，见 bin/reflib.py）。

只发下面 RULES 里列的公开文件；不提供写入、执行命令的工具。
依赖：fastmcp>=4.2（pip install "fastmcp>=4.2,<5"）。

用法：
  python3 bin/mcp-rules.py                        本地 stdio（Claude Code：claude mcp add aiw -- python3 <仓库>/bin/mcp-rules.py）
  python3 bin/mcp-rules.py --http 127.0.0.1 8765   HTTP（/mcp）；设环境变量 AIW_MCP_TOKEN 则要求 Bearer 令牌
  python3 bin/mcp-rules.py --check                 自检：列出各规则与指纹后退出
环境变量 AIW_ROOT 指定仓库目录，默认本脚本上一级。
"""
import hashlib
import os
import sys

ROOT = os.environ.get('AIW_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 技能名（小写、连字符）: (仓库内文件, 什么时候用)
RULES = {
    'global-rules': ('GLOBAL-RULES.md', '用户的通用规则：沟通、额度与交接、安全、写代码、PR、仓库记忆。任何 AI 工具在任何项目开工前都先读并遵守。'),
    'onboarding': ('onboarding.md', '任何 AI 工具第一次接手任何项目时的接入步骤：登录服务器、选项目、取钥匙、机器通道、各工具小节。'),
    'workflow': ('WORKFLOW.md', '多个 AI 和协作者如何分工、认领、交接、合并、处理教训的工作流程总览。'),
    'standard': ('STANDARD.md', '项目标准结构：新建项目或给已有仓库补 AGENTS.md、handoff/ 时照这个做。'),
    'skills-guide': ('skills.md', '代码项目该用哪些技能、从哪里来、什么时候用。'),
    'lessons': ('lessons/README.md', '教训收件箱规则：遇到被纠正、修三次未好、文档没写到的意外时怎么记、何时处理（满 3 条即处理）、怎么升格。'),
    'reply-template': ('templates/reply.md', '给用户汇报进度、完工、请示时的回复模板。'),
}


def _read(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        return f.read()


def fp(data):
    """指纹：sha256 前 12 位，与 sha256sum <文件> | cut -c1-12 一致。"""
    return hashlib.sha256(data).hexdigest()[:12]


def available():
    return {n: v for n, v in RULES.items() if os.path.isfile(os.path.join(ROOT, v[0]))}


def skill_files(name):
    rel, desc = RULES[name]
    body = _read(rel)
    head = ('---\nname: %s\ndescription: %s\n---\n\n' % (name, desc)).encode()
    note = ('<!-- 来源：GOXF/ai-workflow %s，指纹 %s -->\n\n' % (rel, fp(body))).encode()
    return {'SKILL.md': head + note + body}


# 接上 MCP 时，不少平台会把 instructions 和工具描述自动放进 AI 上下文，相当于开会话的提醒（近似钩子）。
START_HINT = ('GOXF/ai-workflow 工作流规则，只读，永远是仓库最新版。'
              '每个新对话开工第一件事：调 fingerprint，和你存的规则副本指纹比；'
              '没有副本或指纹不同，就调 get_rule 取 global-rules 全文，整份覆盖副本并记下新指纹；'
              '同一对话里开 PR 前、合并前各再比一次。选型或借鉴新东西前先调 ref_search。')


def build():
    from fastmcp import FastMCP, Skill
    from fastmcp.skills.provider import SkillCatalogProvider

    class RuleSkills(SkillCatalogProvider):
        async def load_skills(self):
            return [Skill.from_files(skill_files(n)) for n in sorted(available())]

    auth = None
    token = os.environ.get('AIW_MCP_TOKEN')
    if token:
        from fastmcp.server.auth.providers.jwt import StaticTokenVerifier
        auth = StaticTokenVerifier(tokens={token: {'client_id': 'aiw', 'sub': 'aiw', 'scopes': []}})

    mcp = FastMCP('ai-workflow 规则', auth=auth, providers=[RuleSkills([])],
                  instructions=START_HINT)

    @mcp.tool
    def list_rules() -> list[dict]:
        """列出所有规则：名字、仓库文件、指纹、什么时候用。"""
        return [{'name': n, 'file': rel, 'fingerprint': fp(_read(rel)), 'use': d}
                for n, (rel, d) in sorted(available().items())]

    @mcp.tool
    def get_rule(name: str) -> dict:
        """按名字取规则全文（如 global-rules），附指纹。没有副本或 fingerprint 显示过期时调，取回后整份覆盖副本。"""
        if name not in available():
            raise ValueError('没有这条规则：%s；可选 %s' % (name, ', '.join(sorted(available()))))
        data = _read(RULES[name][0])
        return {'name': name, 'file': RULES[name][0], 'fingerprint': fp(data), 'text': data.decode('utf-8')}

    @mcp.tool
    def fingerprint() -> dict:
        """各规则当前指纹，用来核对本地副本是否过期。每个新对话开工先调这个；与副本不同就 get_rule 重取。
        total 是规则总指纹（含 CI.md、docs/ 等全部规则文档，与 audit.py --fp 一致，2026-12-13 加）：变了而 get_rule 取不到的那份，请用户或有服务器通道的 AI 转述。"""
        sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
        import rulefp
        d = {n: fp(_read(rel)) for n, (rel, _) in sorted(available().items())}
        d['total'] = rulefp.total(rulefp.each(ROOT))
        return d

    @mcp.tool
    def ref_search(query: str = '', tag: str = '', limit: int = 10) -> list[dict]:
        """搜参考资料库（看过的项目、文章、工具）：关键词按标题/标签/摘要/正文打分排序，tag 按标签过滤，limit 最多 50。
        开工前（尤其选型、借鉴新东西前）先搜一次。只返回仓库公开文件 references/items/ 的内容；全文看返回的 file。"""
        sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
        import reflib
        reflib.ITEMS = os.path.join(ROOT, 'references', 'items')
        return reflib.search(query, tag, limit)

    return mcp


def main(a):
    if '--check' in a:
        for n, (rel, _) in sorted(available().items()):
            print('%-15s %-20s %s' % (n, rel, fp(_read(rel))))
        missing = sorted(set(RULES) - set(available()))
        if missing:
            print('缺文件：', ', '.join(missing)); return 1
        return 0
    mcp = build()
    if '--http' in a:
        i = a.index('--http')
        host = a[i + 1] if len(a) > i + 1 else '127.0.0.1'
        port = int(a[i + 2]) if len(a) > i + 2 else 8765
        mcp.run(transport='http', host=host, port=port)
    else:
        mcp.run()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
