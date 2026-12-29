#!/usr/bin/env python3
"""每日自建服务备份 → 开发机备份目录\\<日期>（2026-12-08 Hark 加，用户 2026-12-08 14:59 北京批）。
内容：Vaultwarden 数据目录（sqlite 在线备份 + rsa_key/attachments）。
包用 openssl aes-256-cbc pbkdf2 加密，口令在密码库（条目名读私密配置 selfhost-backup.pass_entry / pass_user）。
目录、域名、令牌文件都读私密配置 selfhost-backup.*（见 bin/privconf.py；2026-12-29 从脚本里拆出）。
解密：openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in X.tgz.enc -out X.tgz
本机留 7 天，开发机留 30 天；开发机笔记目录下 备份记录.md 每天追加一行。"""
import base64, datetime, os, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import privconf
C = lambda k: privconf.get('selfhost-backup', k)
sys.path.insert(0, C('devbridge_dir')); from devbridge import Bridge
VW = C('vaultwarden_dir'); DST = C('dst_dir'); NOTE = C('note_dir')
ps_q = lambda x: x.replace("'", "''")
BJ = datetime.timezone(datetime.timedelta(hours=8)); now = datetime.datetime.now(BJ)
D = now.strftime('%Y%m%d'); ROOT = C('local_root'); W = f'{ROOT}/{D}'
def sh(c, **k): return subprocess.run(c, shell=True, check=True, **k)
os.makedirs(W, exist_ok=True); os.chmod(ROOT, 0o700)
# Vaultwarden
tmp = f'{W}/vw'; os.makedirs(tmp, exist_ok=True)
sh(f"sqlite3 {VW}/db.sqlite3 \".backup '{tmp}/db.sqlite3'\"")
sh(f"sqlite3 {tmp}/db.sqlite3 'PRAGMA integrity_check' | grep -qx ok")
sh(f"tar -C {VW} --exclude='./db.sqlite3*' --exclude=./icon_cache --exclude=./tmp -cf {tmp}/files.tar .")
sh(f"tar -C {tmp} -czf {W}/vaultwarden.tgz db.sqlite3 files.tar"); shutil.rmtree(tmp)
pw = subprocess.run(['secret', C('pass_entry'), '--user', C('pass_user'), 'password'], capture_output=True, text=True).stdout.strip()
assert pw, 'no pass'
files = []
for n in ['vaultwarden.tgz']:
    sh(f"openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:BKP -in {W}/{n} -out {W}/{n}.enc", env={**os.environ, 'BKP': pw})
    sh(f"openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BKP -in {W}/{n}.enc | tar -tzf - >/dev/null", env={**os.environ, 'BKP': pw})
    os.remove(f'{W}/{n}'); files.append(f'{n}.enc')
sums = subprocess.run(f"cd {W} && sha256sum *.enc", shell=True, capture_output=True, text=True).stdout
open(f'{W}/SHA256SUMS', 'w').write(sums); files.append('SHA256SUMS')
# 推到开发机：先写共享夹 .scratch，再移到 开发机备份目录\<日期>
b = Bridge(); CH = 18 * 1024 * 1024; pushed = []
for n in files:
    data = open(f'{W}/{n}', 'rb').read()
    parts = [data[i:i + CH] for i in range(0, len(data), CH)] or [b'']
    for i, p in enumerate(parts):
        nm = n if len(parts) == 1 else f'{n}.part{i:02d}'
        b.call('write_file_base64', path=f'.scratch/selfhost-backup/{D}/{nm}', base64=base64.b64encode(p).decode())
        pushed.append(nm)
size = sum(os.path.getsize(f'{W}/{n}') for n in files)
line = f"- {now:%Y-%m-%d %H:%M} 北京 · vaultwarden · {size/1024:.0f} KB · {DST}\\{D}"
ps = (
 "$ErrorActionPreference='Stop';"
 "$src=Join-Path (Get-Location) '.scratch\\selfhost-backup\\" + D + "';"
 "$dst='" + ps_q(DST) + "\\" + D + "';New-Item -ItemType Directory -Force -Path $dst|Out-Null;"
 "$sz=(Get-ChildItem $src | Measure-Object -Property Length -Sum).Sum;Get-ChildItem $src | Move-Item -Destination $dst -Force;Remove-Item $src -Force;"
 "Get-ChildItem '" + ps_q(DST) + "' -Directory | Where-Object { $_.Name -match '^\\d{8}$' -and $_.Name -lt (Get-Date).AddDays(-30).ToString('yyyyMMdd') } | Remove-Item -Recurse -Force;"
 "$o='" + ps_q(NOTE) + "';New-Item -ItemType Directory -Force -Path $o|Out-Null;$f=Join-Path $o '备份记录.md';"
 "if(-not (Test-Path $f)){Set-Content -Path $f -Encoding utf8 -Value \"# 自建服务备份记录`n`n每天北京 04:00 由 LLY 推送；包为 openssl 加密，口令在密码库（条目见服务器私密配置）。`n解密：openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in X.tgz.enc -out X.tgz`n\"};"
 "Add-Content -Path $f -Encoding utf8 -Value '" + line.replace("'", "''") + "';"
 "$sz")
out = b.call('run_command', command=ps, timeout_sec=300)
if 'exit_code: 0' not in out: raise RuntimeError('移动失败: ' + out[:300])
remote = out.strip().splitlines()[-1].strip()
local = sum(os.path.getsize(f'{W}/{n}') for n in files)
if str(local) != remote: raise RuntimeError(f'大小不符 本机 {local} 开发机 {remote}')
# 本机留 7 天
for d in sorted(os.listdir(ROOT)):
    if d.isdigit() and d < (now - datetime.timedelta(days=7)).strftime('%Y%m%d'): shutil.rmtree(f'{ROOT}/{d}')
print('ok', D, local, 'bytes', pushed)
# 成功后推 Uptime Kuma（监控「自建备份」，超 25 小时没推送即告警）
try:
    tk = privconf.read_file('selfhost-backup', 'kuma_token_file')
    urllib_req = __import__('urllib.request', fromlist=['urlopen'])
    urllib_req.urlopen(C('kuma_push_url') % (tk, local), timeout=20).read()
except Exception as e:
    print('kuma push 失败', type(e).__name__)
