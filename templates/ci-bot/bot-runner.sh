#!/usr/bin/env bash
# GOXF CI · bot 云电脑领单客户端（tier-b）。在 bot 自己的 Linux 沙箱里：
#   实测规格 → 向领单口 POST /claim 领一张一次性 JIT 配置 → 起 ephemeral runner 接 1 个 job → 跑完 runner 自动注销 → 清理。
# 领单口只发「job 名含 bot-ok」的 job（无密钥、不部署、不发版）；GitHub 令牌永远不离开领单口。
#
# 用法：
#   bot-runner.sh --probe                 只实测并打印规格 JSON（第一次接入先跑这个，把结果报给用户）
#   bot-runner.sh [--jobs N] [--wait S]   领单并跑，最多 N 个 job（默认 1）；没活时最多再等 S 秒（每 15 秒问一次）
#   bot-runner.sh --background [...]      同上但放后台（单条命令有时长上限的沙箱用），日志与结果见 --status
#   bot-runner.sh --status                看后台那次的进度/结果
#   bot-runner.sh --stop                  停掉后台 runner（会话快结束时）
#   bot-runner.sh --jit-file F            不领单，直接用文件里的 JIT 配置（调试 / 由别的通道领到的），用后删除该文件
# 环境变量（都不会被打印）：
#   GOXF_CLAIM_URL   领单口基址（…/ci-claim/v1）    GOXF_BOT_KEY 或 GOXF_BOT_KEY_FILE   领单码
#   GOXF_BOT_NAME    本 bot 名字（如 hark-a、grok、dot、codex）
#   GOXF_SESSION_LEFT_MIN  本会话还能活多少分钟（默认 60；<20 不领单）
#   GOXF_JOB_TIMEOUT_MIN   单个 job 最长等多久（默认 50）
#   GOXF_IDLE_S      runner 起来后空等多少秒没接到 job 就停（默认 90）
#   GOXF_BOT_TOOLS   额外声明的能力，逗号分隔（领单口按「job 需求 ⊆ 本机能力」挑单；手动运行指定 bot_label 实测时填那个标签）
#   GOXF_HOME        工作目录（默认 ~/.goxf-runner；runner 包缓存在这里，job 目录跑完即删）
# 退出码：0 有 job 且全部成功 / 10 没活（no_job 等）/ 11 job 失败 / 12 领单口或网络错误 / 13 runner 起不来 / 2 用法错
set -uo pipefail
HOME_DIR=${GOXF_HOME:-$HOME/.goxf-runner}
STATE=$HOME_DIR/state; mkdir -p "$STATE" "$HOME_DIR/dist"; chmod 700 "$HOME_DIR"
NAME=${GOXF_BOT_NAME:-bot}
LEFT=${GOXF_SESSION_LEFT_MIN:-60}
JOB_TIMEOUT=$(( ${GOXF_JOB_TIMEOUT_MIN:-50} * 60 ))
MAXJOBS=1; MODE=run; JITFILE=""; WAIT=0
log() { echo "[$(TZ=Asia/Shanghai date '+%m-%d %H:%M:%S') 北京] $*" | tee -a "$STATE/log.txt" >&2; }

probe() {   # 打印规格 JSON（与领单口 /claim 请求体同格式）
  python3 - "$NAME" "$LEFT" <<'PY'
import json, os, platform, shutil, subprocess, sys, time
name, left = sys.argv[1], int(sys.argv[2])
arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine().lower(), platform.machine())
mem = 0
try:
    for l in open("/proc/meminfo"):
        if l.startswith("MemAvailable"): mem = round(int(l.split()[1]) / 1048576, 1)
except OSError: pass
home = os.environ.get("GOXF_HOME") or os.path.expanduser("~/.goxf-runner")
disk = round(shutil.disk_usage(home if os.path.isdir(home) else "/tmp").free / 1e9, 1)
t = time.time(); s = 0
for i in range(6_000_000): s += i * i
sc = round(time.time() - t, 2)
tools = [x for x in ("node", "npm", "pnpm", "python3", "git", "cargo", "go", "docker", "dotnet", "java") if shutil.which(x)]
tools += [x.strip() for x in os.environ.get("GOXF_BOT_TOOLS", "").split(",") if x.strip()]   # 额外能力/专用标签（如实测用的 hark-e2e）
try:
    code = subprocess.run(["curl", "-sI", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "8", "https://github.com"],
                          capture_output=True, text=True).stdout.strip()
except Exception: code = "?"
print(json.dumps({"bot": name, "os": "linux", "arch": arch, "cores": os.cpu_count(), "mem_gb": mem, "disk_gb": disk,
                  "single_core_s": sc, "session_left_min": left, "tools": tools, "light_only": False,
                  "github_https": code, "can_background": True}, ensure_ascii=False))
PY
}

key() { if [ -n "${GOXF_BOT_KEY:-}" ]; then printf '%s' "$GOXF_BOT_KEY"; elif [ -n "${GOXF_BOT_KEY_FILE:-}" ]; then tr -d '\n' < "$GOXF_BOT_KEY_FILE"; fi; }

claim() {   # 领单：成功时把响应存 $STATE/claim.json（600），JIT 另存 $STATE/jit（600）；返回 0 有活 / 10 没活 / 12 出错
  [ -n "${GOXF_CLAIM_URL:-}" ] || { log "没设 GOXF_CLAIM_URL"; return 12; }
  [ -n "$(key)" ] || { log "没有领单码（GOXF_BOT_KEY / GOXF_BOT_KEY_FILE）"; return 12; }
  [ "$LEFT" -ge 20 ] || { log "会话剩 ${LEFT} 分钟 <20，不领单"; return 10; }
  local body resp code
  body=$(probe) || return 12
  umask 077
  resp=$(curl -sS --max-time 30 -w '\n%{http_code}' -X POST "$GOXF_CLAIM_URL/claim" \
    -H "Authorization: Bearer $(key)" -H 'Content-Type: application/json' -d "$body") || { log "领单口连不上"; return 12; }
  code=${resp##*$'\n'}; resp=${resp%$'\n'*}
  case $code in
    200) ;;
    401) log "领单码无效（401）"; return 12;;
    429) log "领单太频繁（429），稍后再试"; return 10;;
    *) log "领单口返回 $code"; return 12;;
  esac
  printf '%s' "$resp" | python3 -c '
import json, sys
st = sys.argv[1]; d = json.loads(sys.stdin.read() or "{}")
if not d.get("ok"):
    print("没活：", d.get("reason"), file=sys.stderr); sys.exit(10)
open(st + "/jit", "w").write(d.pop("jit_config")); d["jit_config"] = "(已另存，不打印)"
json.dump(d, open(st + "/claim.json", "w"), ensure_ascii=False)
print("领到：", d["repo"], d.get("job_name"), d["job_id"], file=sys.stderr)
' "$STATE" || return $?
}

fetch_runner() {   # $1=url $2=version → 输出解压好的 dist 目录
  local url=$1 ver=$2 d="$HOME_DIR/dist/$2" tgz want got
  if [ ! -x "$d/run.sh" ]; then
    tgz="$HOME_DIR/dist/${url##*/}"
    curl -fsSL --max-time 300 -o "$tgz" "$url" || { log "runner 包下载失败"; return 13; }
    want=$(curl -fsS --max-time 15 "https://api.github.com/repos/actions/runner/releases/tags/v$ver" 2>/dev/null |
      python3 -c "import json,sys;n=sys.argv[1];print(next((a.get('digest') or '' for a in json.load(sys.stdin)['assets'] if a['name']==n),''))" "${url##*/}" 2>/dev/null)
    got="sha256:$(sha256sum "$tgz" | cut -d' ' -f1)"
    if [ -n "$want" ] && [ "$want" != "$got" ]; then log "runner 包校验不符，拒绝运行"; rm -f "$tgz"; return 13; fi
    [ -n "$want" ] || log "没取到官方校验值（GitHub API 限流？），只信任 HTTPS 下载"
    mkdir -p "$d" && tar xzf "$tgz" -C "$d" && rm -f "$tgz" || return 13
  fi
  echo "$d"
}

RUNNER_PID=""; WORK=""
cleanup() {
  if [ -n "$RUNNER_PID" ] && kill -0 "$RUNNER_PID" 2>/dev/null; then
    log "结束 runner（pid $RUNNER_PID）"; kill -INT "$RUNNER_PID" 2>/dev/null; sleep 3
    pkill -TERM -P "$RUNNER_PID" 2>/dev/null; kill -TERM "$RUNNER_PID" 2>/dev/null
  fi
  rm -f "$STATE/jit"
  [ -n "$WORK" ] && rm -rf "$WORK"
  RUNNER_PID=""; WORK=""
}
trap 'cleanup' EXIT
trap 'cleanup; exit 130' INT TERM

run_one() {   # 用 $STATE/jit 起 runner，等它接 1 个 job 并结束；返回 0 成功 / 11 失败 / 13 起不来
  local info url ver dist out res ttl t0 started=""
  info=$(cat "$STATE/claim.json" 2>/dev/null || echo '{}')
  url=$(python3 -c "import json,sys;print(json.loads(sys.argv[1]).get('runner_url',''))" "$info")
  ver=$(python3 -c "import json,sys;print(json.loads(sys.argv[1]).get('runner_version',''))" "$info")
  ttl=$(python3 -c "import json,sys;print(int(json.loads(sys.argv[1]).get('claim_ttl_s',600)))" "$info")
  # 空等越久，越可能接到之后才进队的别的 job（标签 ⊆ 就会派过来）：领到的 job 通常几秒内就派到，空等超过 GOXF_IDLE_S（默认 90）就停
  [ "${GOXF_IDLE_S:-90}" -lt "$ttl" ] && ttl=${GOXF_IDLE_S:-90}
  if [ -z "$url" ]; then   # --jit-file 模式：按本机架构取最新版
    local a; a=$(uname -m); case $a in x86_64|amd64) a=x64;; aarch64|arm64) a=arm64;; esac
    ver=${GOXF_RUNNER_VERSION:-$(curl -fsS --max-time 15 https://api.github.com/repos/actions/runner/releases/latest | python3 -c 'import json,sys;print(json.load(sys.stdin)["tag_name"].lstrip("v"))')}
    url="https://github.com/actions/runner/releases/download/v$ver/actions-runner-linux-$a-$ver.tar.gz"
  fi
  dist=$(fetch_runner "$url" "$ver") || return 13
  WORK=$(mktemp -d "$HOME_DIR/job.XXXXXX"); cp -a "$dist/." "$WORK/"
  out="$STATE/runner.out"; : > "$out"
  [ "$(id -u)" = 0 ] && export RUNNER_ALLOW_RUNASROOT=1
  [ -d "$HOME/.cargo/bin" ] && export PATH="$HOME/.cargo/bin:$PATH"   # 本机装过 rustup 的，job 里直接能用
  ( cd "$WORK" && exec ./run.sh --jitconfig "$(cat "$STATE/jit")" ) >> "$out" 2>&1 &
  RUNNER_PID=$!
  sleep 2; rm -f "$STATE/jit"   # 配置已交给 runner，本地不留
  log "runner 已起（pid $RUNNER_PID），${ttl}s 内等 job"
  t0=$(date +%s)
  while kill -0 "$RUNNER_PID" 2>/dev/null; do
    if [ -z "$started" ] && grep -q "Running job:" "$out"; then started=$(date +%s); log "开始：$(grep -m1 'Running job:' "$out" | sed 's/.*Running job: //')"; fi
    if [ -z "$started" ] && [ $(( $(date +%s) - t0 )) -gt "$ttl" ]; then log "${ttl}s 没接到 job，放弃（领单口会把 job 放回池子）"; cleanup; return 10; fi
    if [ -n "$started" ] && [ $(( $(date +%s) - started )) -gt "$JOB_TIMEOUT" ]; then log "job 超过 $((JOB_TIMEOUT/60)) 分钟，结束"; cleanup; return 11; fi
    sleep 3
  done
  wait "$RUNNER_PID" 2>/dev/null; RUNNER_PID=""
  res=$(grep -o 'completed with result: [A-Za-z]*' "$out" | tail -1 | awk '{print $NF}')
  grep -q "Connected to GitHub" "$out" || { log "runner 没连上 GitHub：$(tail -3 "$out" | tr '\n' ' ')"; cleanup; return 13; }
  log "job 结束：${res:-未知}"
  python3 - "$STATE" "${res:-unknown}" "$(grep -m1 'Running job:' "$out" | sed 's/.*Running job: //')" <<'PY'
import json, os, sys, time
st, res, job = sys.argv[1:]
c = {}
try: c = json.load(open(st + "/claim.json"))
except Exception: pass
r = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "repo": c.get("repo"), "job_id": c.get("job_id"), "run_id": c.get("run_id"),
     "claimed_job": c.get("job_name"), "ran_job": job, "runner": c.get("runner_name"), "result": res}
open(st + "/results.jsonl", "a").write(json.dumps(r, ensure_ascii=False) + "\n")
if c.get("job_name") and job and c["job_name"] != job:
    print("注意：实际接到的 job 与领到的不同（见 docs/ci-bot-runner.md 安全一节），请报告", file=sys.stderr)
PY
  cleanup
  [ "$res" = Succeeded ] && return 0 || return 11
}

case ${1:-} in
  --probe) probe; exit $?;;
  --status) cat "$STATE/results.jsonl" 2>/dev/null; tail -5 "$STATE/log.txt" 2>/dev/null; exit 0;;
  --stop) pkill -f "$HOME_DIR/job\." 2>/dev/null; pkill -f "bot-runner.sh --fg" 2>/dev/null; log "已停止"; exit 0;;
  --background) shift; nohup setsid "$0" --fg "$@" > "$STATE/bg.out" 2>&1 < /dev/null & echo "后台 pid $!；进度：$0 --status"; exit 0;;
  --fg) shift;;
esac
while [ $# -gt 0 ]; do case $1 in
  --jobs) MAXJOBS=$2; shift;; --jit-file) JITFILE=$2; shift;; --wait) WAIT=$2; shift;;
  *) echo "未知参数 $1（见脚本头）" >&2; exit 2;; esac; shift; done

if [ -n "$JITFILE" ]; then
  umask 077; mv "$JITFILE" "$STATE/jit" && rm -f "$STATE/claim.json"
  run_one; exit $?
fi
rc=10; n=0; DEADLINE=$(( $(date +%s) + WAIT ))
while [ "$n" -lt "$MAXJOBS" ]; do
  claim; c=$?
  if [ $c = 10 ] && [ "$(date +%s)" -lt "$DEADLINE" ]; then sleep 15; continue; fi   # --wait：没活时每 15 秒再问
  [ $c = 0 ] || { [ $n = 0 ] && rc=$c; break; }
  run_one; r=$?; n=$((n + 1))
  [ $r = 0 ] && { [ $rc = 10 ] && rc=0; } || rc=$r
  LEFT=$(( LEFT - 10 ))   # 粗略扣掉用掉的会话时间
done
log "本次领了 $n 个 job，退出码 $rc"; exit $rc
