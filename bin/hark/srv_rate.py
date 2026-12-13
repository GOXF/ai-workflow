# 本机限速：srv、srvput 每开一次 SSH 连接前调 wait()。服务器 ufw 限制同一 IP 30 秒内不超过 6 次，
# 这里按 30 秒内最多 5 次排队（留 1 次余量），超了就睡到最早那次过期；多进程并发用文件锁排队。
import fcntl, os, sys, time
LOG = '/workspace/.ssh/srv-conn'
WIN, MAX = 30, 5
def wait():
    with open(LOG, 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)  # 并行的 srv 在这里排队，拿到锁的才去算和记
        while True:
            f.seek(0); now = time.time()
            ts = [float(x) for x in f.read().split() if x.strip() and now - float(x) < WIN]
            if len(ts) < MAX: break
            d = WIN - (now - min(ts)) + 0.5
            sys.stderr.write(f'srv: 30 秒内已连 {len(ts)} 次，本机限速等 {d:.0f} 秒（防触发服务器封禁）\n')
            time.sleep(d)
        ts.append(time.time()); f.seek(0); f.truncate(); f.write('\n'.join(f'{t:.3f}' for t in ts))
