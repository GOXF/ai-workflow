#!/usr/bin/env python3
"""服务器命令 MCP（aiw-shell-mcp）：网址本身就是长效钥匙，用法同开发机桥。

工具：run_command（以 root 跑 bash）、read_file、write_file。
只绑 127.0.0.1，经 Caddy 转发；服务本身只认 /shell/<钥匙>/mcp 这一个路径，其余一律 404，
所以本机其他账号直连端口也拿不到 root 权限。钥匙从文件读，不进命令行、不进日志。
每次调用写一行日志（北京时间、工具、命令前 200 字或文件路径；不记文件内容、不记钥匙）。

用法：
  python3 aiw-shell-mcp.py --http 127.0.0.1 8796   正式运行（systemd：aiw-shell-mcp）
  python3 aiw-shell-mcp.py --selftest              离线自检截断与日志格式后退出
环境变量：
  AIW_SHELL_KEY_FILE  钥匙文件，默认 /root/keys/aiw-shell-mcp-key.txt
  AIW_SHELL_CWD       run_command 的工作目录，默认 /root
  AIW_SHELL_LOG       日志文件，默认 /var/log/aiw-shell-mcp.log
  AIW_SHELL_HOSTS     允许的 Host 头（逗号分隔），默认不限制（端口只绑本机，靠路径钥匙把关）
依赖：fastmcp>=4.2,<5。说明见 docs/shell-mcp.md。
"""
import asyncio
import base64
import datetime
import os
import signal
import sys

KEY_FILE = os.environ.get('AIW_SHELL_KEY_FILE', '/root/keys/aiw-shell-mcp-key.txt')
CWD = os.environ.get('AIW_SHELL_CWD', '/root')
LOG_FILE = os.environ.get('AIW_SHELL_LOG', '/var/log/aiw-shell-mcp.log')
DEFAULT_TIMEOUT, MAX_TIMEOUT = 120, 600
OUT_LIMIT = 100_000          # stdout、stderr 各最多返回这么多字符
READ_DEFAULT, READ_MAX = 200_000, 5_000_000
BJ = datetime.timezone(datetime.timedelta(hours=8))


def now_bj():
    return datetime.datetime.now(BJ).strftime('%Y-%m-%d %H:%M:%S') + ' 北京'


def log_line(tool, detail):
    """一行日志：时间、工具、摘要（前 200 字，换行转义）。写失败不影响调用。"""
    detail = (detail or '').replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r')
    if len(detail) > 200:
        detail = detail[:200] + '…'
    line = '%s\t%s\t%s\n' % (now_bj(), tool, detail)
    try:
        fd = os.open(LOG_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, 'a', encoding='utf-8') as f:
            f.write(line)
    except OSError:
        pass
    return line


def clip(data: bytes, limit=OUT_LIMIT):
    """解码并截断，返回 (文本, 说明或 None)。"""
    text = data.decode('utf-8', errors='replace')
    if len(text) <= limit:
        return text, None
    total = ('至少 %d 字节' if len(data) >= limit * 4 else '共 %d 字节') % len(data)
    return text[:limit], '已截断：%s，只返回前 %d 字符；要看全文请重定向到文件后用 read_file 分段读' % (total, limit)


def clamp_timeout(t):
    try:
        t = int(t)
    except (TypeError, ValueError):
        t = DEFAULT_TIMEOUT
    return max(1, min(t, MAX_TIMEOUT))


async def run_bash(command, timeout):
    proc = await asyncio.create_subprocess_exec(
        '/bin/bash', '-c', command, cwd=CWD, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True)
    out, err = bytearray(), bytearray()

    async def pump(stream, buf):
        # 边读边存：超时被杀时也能返回已经输出的部分；超过上限后只计数不再存
        while True:
            chunk = await stream.read(65536)
            if not chunk:
                return
            if len(buf) < OUT_LIMIT * 4 + 8:
                buf.extend(chunk)

    readers = asyncio.gather(pump(proc.stdout, out), pump(proc.stderr, err), proc.wait())
    timed_out = False
    try:
        await asyncio.wait_for(asyncio.shield(readers), timeout)
    except asyncio.TimeoutError:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            await asyncio.wait_for(readers, 5)
        except asyncio.TimeoutError:
            pass
    out, err = bytes(out), bytes(err)
    res = {'exit_code': proc.returncode, 'timed_out': timed_out}
    res['stdout'], n1 = clip(out)
    res['stderr'], n2 = clip(err)
    notes = [n for n in (('stdout ' + n1) if n1 else None, ('stderr ' + n2) if n2 else None) if n]
    if timed_out:
        notes.insert(0, '超时 %d 秒，已结束整个进程组' % timeout)
    if notes:
        res['note'] = '；'.join(notes)
    return res


def load_key():
    with open(KEY_FILE, encoding='utf-8') as f:
        key = f.read().strip()
    if len(key) < 32 or not all(c.isalnum() or c in '-_' for c in key):
        raise SystemExit('钥匙文件格式不对（应为 url-safe、至少 32 字符）：%s' % KEY_FILE)
    return key


def build():
    from fastmcp import FastMCP

    mcp = FastMCP('服务器命令', instructions='在本服务器以 root 跑命令、读写文件。网址即钥匙，勿外传。')

    @mcp.tool
    async def run_command(command: str, timeout: int = DEFAULT_TIMEOUT) -> dict:
        """以 root 跑一条 bash 命令（工作目录默认 /root）。timeout 秒，默认 120，上限 600。
        返回 exit_code、stdout、stderr、timed_out；输出各超过 10 万字符会截断并在 note 说明。"""
        log_line('run_command', command)
        return await run_bash(command, clamp_timeout(timeout))

    @mcp.tool
    def read_file(path: str, offset: int = 0, max_bytes: int = READ_DEFAULT, encoding: str = 'text') -> dict:
        """读文件。offset 起始字节；max_bytes 默认 20 万、上限 500 万；encoding 为 text（UTF-8）或 base64。"""
        log_line('read_file', path)
        max_bytes = max(1, min(int(max_bytes), READ_MAX))
        size = os.path.getsize(path)
        with open(path, 'rb') as f:
            f.seek(max(0, int(offset)))
            data = f.read(max_bytes)
        res = {'path': path, 'size': size, 'offset': offset, 'bytes': len(data),
               'truncated': offset + len(data) < size}
        res['content'] = base64.b64encode(data).decode() if encoding == 'base64' else data.decode('utf-8', 'replace')
        return res

    @mcp.tool
    def write_file(path: str, content: str, mode: str = 'overwrite', encoding: str = 'text',
                   make_dirs: bool = False) -> dict:
        """写文件。mode 为 overwrite 或 append；encoding 为 text（UTF-8）或 base64；make_dirs 自动建上级目录。"""
        log_line('write_file', '%s %s' % (mode, path))
        data = base64.b64decode(content) if encoding == 'base64' else content.encode('utf-8')
        if make_dirs:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, 'ab' if mode == 'append' else 'wb') as f:
            f.write(data)
        return {'path': path, 'bytes_written': len(data), 'size': os.path.getsize(path)}

    return mcp


def selftest():
    import tempfile
    global LOG_FILE
    t, n = clip(b'x' * (OUT_LIMIT + 5))
    assert len(t) == OUT_LIMIT and '已截断' in n
    assert clip(b'ok') == ('ok', None)
    assert clamp_timeout(None) == 120 and clamp_timeout(9999) == 600 and clamp_timeout(0) == 1
    with tempfile.TemporaryDirectory() as d:
        LOG_FILE = os.path.join(d, 'x.log')
        line = log_line('run_command', 'echo a\n' + 'y' * 300)
        assert line.count('\n') == 1 and '\\n' in line and line.rstrip().endswith('…')
        assert oct(os.stat(LOG_FILE).st_mode & 0o777) == '0o600'
    r = asyncio.run(run_bash('echo hi; echo err >&2; exit 3', 5))
    assert r['exit_code'] == 3 and r['stdout'] == 'hi\n' and r['stderr'] == 'err\n'
    r = asyncio.run(run_bash('echo part; sleep 5', 1))
    assert r['timed_out'] and '超时' in r['note'] and r['stdout'] == 'part\n'
    print('自检通过')


def main(a):
    if '--selftest' in a:
        return selftest()
    if '--http' not in a:
        sys.exit(__doc__)
    i = a.index('--http')
    host, port = a[i + 1], int(a[i + 2])
    key = load_key()
    hosts = [h.strip() for h in os.environ.get('AIW_SHELL_HOSTS', '').split(',') if h.strip()]
    kw = {'allowed_hosts': hosts + [host, 'localhost']} if hosts else {'host_origin_protection': False}
    import uvicorn
    app = build().http_app(path='/shell/%s/mcp' % key, stateless_http=True, json_response=True, **kw)
    print('aiw-shell-mcp 启动：%s:%d，路径 /shell/<钥匙>/mcp，日志 %s' % (host, port, LOG_FILE), flush=True)
    # 不用 mcp.run：它的启动横幅和 uvicorn 访问日志都会打出含钥匙的路径
    uvicorn.run(app, host=host, port=port, access_log=False, log_level='warning', timeout_graceful_shutdown=2)

if __name__ == '__main__':
    main(sys.argv[1:])
