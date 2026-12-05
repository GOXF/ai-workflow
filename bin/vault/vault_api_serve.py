#!/usr/bin/env python3
"""vault-api —— 常驻服务 aiw-vault-api 的启动、看门与状态（服务器上，root）。

  vault-api serve    用 AI 账号登录/解锁（独立的 bw 数据目录，不和 secret 的 CLI 退路抢文件），
                     然后 exec `bw serve --hostname 127.0.0.1 --port <端口>`。systemd 的 ExecStart 用它。
  vault-api watch    看门（定时器每 5 分钟跑）：连不上 → 重启服务；锁了 → 重启服务（重新解锁）；
                     然后 POST /sync。只打印状态一行。
  vault-api status   给体检用：服务是否在跑、监听地址是否只有本机、解锁状态、上次同步距今多少秒（JSON）。

依据：用户 2026-12-05 15:41 北京批「服务器密码库查询改用 API 提速；工作流里 AI 查密码一律走 API」。
只绑 127.0.0.1：不进 Caddy、ufw 不放行；别的机器经 SSH 端口转发用（bin/vault/vault-tunnel）。
凭据只在本进程和子进程环境里：exec bw serve 前去掉 BW_PASSWORD、BW_EMAIL，只留会话 BW_SESSION。
"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
SERVICE = 'aiw-vault-api'
PORT = os.environ.get('VAULT_API_PORT', '8087')
os.environ.setdefault('SECRET_APPDATA', '/root/.config/bw-ai-api')
os.environ.setdefault('SECRET_API_URL', 'http://127.0.0.1:' + PORT)
import vaultlib as V  # noqa: E402  要在设好 SECRET_APPDATA 之后导入
import vault_api as A  # noqa: E402


def serve():
    for i in range(30):  # 开机时 Vaultwarden 容器可能还没起来：最多等约 5 分钟
        try:
            bw = V.Bw()
            break
        except V.VaultError as e:
            print('vault-api：解锁失败（%s），10 秒后重试' % str(e)[:120], file=sys.stderr, flush=True)
            time.sleep(10)
    else:
        sys.exit(V.EXIT_BW)
    env = {k: v for k, v in bw.env.items() if k not in ('BW_PASSWORD', 'BW_EMAIL')}
    try:
        bw.run('sync')
    except V.VaultError as e:
        print('vault-api：首次同步失败（%s），先启动服务' % str(e)[:120], file=sys.stderr, flush=True)
    print('vault-api：已解锁，监听 127.0.0.1:%s' % PORT, flush=True)
    os.execvpe('bw', ['bw', 'serve', '--hostname', '127.0.0.1', '--port', PORT], env)


def active_seconds():
    """服务已连续运行多少秒；没在跑返回 -1。"""
    r = subprocess.run(['systemctl', 'show', SERVICE, '-p', 'ActiveState', '-p', 'ActiveEnterTimestampMonotonic'],
                       capture_output=True, text=True)
    kv = dict(l.split('=', 1) for l in r.stdout.splitlines() if '=' in l)
    if kv.get('ActiveState') != 'active':
        return -1
    with open('/proc/uptime') as f:
        up = float(f.read().split()[0])
    return up - int(kv.get('ActiveEnterTimestampMonotonic') or 0) / 1e6


def restart(why):
    print('vault-api watch：%s，重启服务' % why, flush=True)
    subprocess.run(['systemctl', 'restart', SERVICE])
    sys.exit(0)


def watch():
    try:
        st = A.status(timeout=10)
    except A.ApiError as e:
        if 0 <= active_seconds() < 90:
            print('vault-api watch：服务刚启动，还没就绪（%s）' % e, flush=True)
            return
        restart(str(e))
    if st.get('status') != 'unlocked':
        restart('状态是 %s' % st.get('status'))
    t0 = time.time()
    A._req('POST', '/sync', timeout=120)
    print('vault-api watch：已同步（%.1f 秒）' % (time.time() - t0), flush=True)


def listen_addrs():
    r = subprocess.run(['ss', '-Hltn', 'sport = :%s' % PORT], capture_output=True, text=True)
    return sorted({l.split()[3] for l in r.stdout.splitlines() if len(l.split()) > 3})


def status():
    out = {'service': SERVICE, 'port': int(PORT), 'active_seconds': round(active_seconds()),
           'listen': listen_addrs()}
    out['local_only'] = bool(out['listen']) and all(a.startswith('127.0.0.1:') for a in out['listen'])
    try:
        st = A.status(timeout=5)
        out['status'] = st.get('status')
        out['sync_age_seconds'] = round(A.sync_age(st))
    except A.ApiError as e:
        out['status'], out['error'] = 'unreachable', str(e)
    print(json.dumps(out, ensure_ascii=False))
    ok = out['local_only'] and out.get('status') == 'unlocked'
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    {'serve': serve, 'watch': watch, 'status': status}.get(cmd, lambda: (print(__doc__.strip()), sys.exit(1)))()
