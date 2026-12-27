#!/usr/bin/env python3
"""一次性钥匙下载链接（2026-12-09 加，依据：用户 2026-12-09 00:55 北京「按推荐来，这个方式很可以」）。

给只能经 WebSSH 等慢通道接入、工具又不肯把私钥显示出来的 AI 用：
在服务器跑本命令，打印一条 curl；AI 在自己那边跑这条 curl，把钥匙存成文件，全程不显示内容。

  python3 /root/ops/bin/keylink.py [--file 路径] [--ttl 秒] [--name 存成的文件名]

链接完整发出一次后失效（传到一半断了不算，可在有效期内重下），或到时（默认 300 秒）自动失效；猜错路径超过 20 次也立即失效。
只绑 127.0.0.1，由 Caddy 站点 <钥匙链接域名>（见服务器 local.md）转发进来。
"""
import argparse
import hashlib
import http.server
import os
import secrets
import sys
import threading

PORT = int(os.environ.get("KEYLINK_PORT", "8099"))
HOST_FILE = os.path.join(os.environ.get("AIW_OPS", "/root/ops"), "keylink-host")  # 一行：钥匙链接域名（私密，不进仓库）
# 默认发本机唯一的服务器登录钥匙（每台一把、所有 AI 共用，2026-12-27 改，取代共用的 shared-ssh-ed25519）；
# 路径写在私密文件 keylink-keyfile 一行（不进仓库），没有时用 /root/keys/ssh-server-root。
KEY_FILE_CONF = os.path.join(os.environ.get("AIW_OPS", "/root/ops"), "keylink-keyfile")
try:
    DEFAULT_FILE = open(KEY_FILE_CONF).read().strip() or "/root/keys/ssh-server-root"
except OSError:
    DEFAULT_FILE = "/root/keys/ssh-server-root"
DEFAULT_NAME = "aiw-server-root"


def main():
    ap = argparse.ArgumentParser(description="一次性钥匙下载链接")
    ap.add_argument("--file", default=DEFAULT_FILE)
    ap.add_argument("--ttl", type=int, default=300)
    ap.add_argument("--name", default=None, help="对方存成的文件名，默认同原文件名")
    a = ap.parse_args()

    try:
        data = open(a.file, "rb").read()
        host = open(HOST_FILE).read().strip()
    except OSError as e:
        print(f"✖ 读不到文件：{e.filename}", file=sys.stderr, flush=True)
        return 2
    token = secrets.token_urlsafe(24)
    name = a.name or (DEFAULT_NAME if a.file == DEFAULT_FILE else os.path.basename(a.file))
    state = {"done": False, "miss": 0}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/" + token and not state["done"]:
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(data)
                    self.wfile.flush()
                except OSError:  # 传到一半断了：不作废，对方可在有效期内重下
                    print("… 一次下载中断，链接仍有效，可重试", flush=True)
                    return
                state["done"] = True
                print("✔ 已完整发出一次，链接失效", flush=True)
            else:
                state["miss"] += 1
                self.send_response(404)
                self.end_headers()
                if state["miss"] >= 20:
                    state["done"] = True
                    print("✖ 错误请求超过 20 次，链接作废", flush=True)

        def log_message(self, *args):  # 不把路径（含令牌）写进日志
            pass

    try:
        srv = http.server.HTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        print(f"✖ 端口 {PORT} 被占用（可能已有一个链接在等），稍后再试", file=sys.stderr, flush=True)
        return 3
    srv.timeout = 1
    stop = threading.Timer(a.ttl, lambda: state.update(done=True))
    stop.start()
    print(f"链接 {a.ttl} 秒内有效、只能下载一次。在你那边跑（不要显示文件内容）：", flush=True)
    h = hashlib.sha256(data).hexdigest()
    print(f"mkdir -p ~/.ssh && curl -fsS --retry 3 -o ~/.ssh/{name} https://{host}/{token} && echo '{h}  '$HOME/.ssh/{name} | sha256sum -c --quiet && chmod 600 ~/.ssh/{name} && echo 已存", flush=True)
    print("没拿到或核对失败：在这里重跑本命令换新链接即可（钥匙一直在服务器上，不会丢）。", flush=True)
    try:
        while not state["done"]:
            srv.handle_request()
    except KeyboardInterrupt:
        pass
    finally:
        stop.cancel()
        srv.server_close()
    print("链接已关闭", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
