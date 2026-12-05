"""secret manifest import|check <清单.json>：把服务器上服务在读的令牌/密码录进密码库，或体检两边是否一致。

清单只写「去哪个文件取、录成什么条目」，不含任何值（放服务器私密目录，不进仓库）：
{
  "entries": [
    {"name": "服务器/frps/token", "uri": "<服务器地址>:7000", "src": "/etc/frp/token", "get": "raw",
     "user_get": "", "note": "frpc 连 frps 的认证令牌"}
  ],
  "skip": [{"src": "/root/keys/xxx.pem", "why": "SSH 私钥，用户定是否进库"}]
}
get / user_get 取值写法（可用 | 串起来，左边结果交给右边）：
  raw · line:N（第 N 行，从 1 数）· env:KEY（KEY=VAL 文件）· toml:KEY（key = "v" 行）
  json:/a/b[0]/c 或 json:/inbounds[tag=in-1]/users[0]/uuid（按字段挑，不怕顺序变）· bearer:N（文件里第 N 个「Bearer xxx」）· docker-env:容器:KEY（src 写 docker:容器）
  split:分隔符:序号（只在第一个分隔符处切成两段时，序号 0/1）
只打印条目名、状态、计数，绝不打印值。
"""
import json, re, subprocess, sys
import vaultlib as V


class GetError(Exception):
    pass


def _read(src):
    try:
        with open(src, encoding='utf-8') as f:
            return f.read()
    except OSError as e:
        raise GetError('读不了（%s）' % type(e).__name__)


def _json_path(obj, path):
    for part in re.findall(r'[^/\[\]]+|\[[^\]]+\]', path):
        try:
            if part.startswith('[') and '=' in part:   # [tag=xxx]：按字段值挑列表里的一项，不怕顺序变
                k, v = part[1:-1].split('=', 1)
                hits = [x for x in obj if isinstance(x, dict) and str(x.get(k)) == v]
                if len(hits) != 1:
                    raise GetError('json 里 %s 匹配 %d 项' % (part, len(hits)))
                obj = hits[0]
            else:
                obj = obj[int(part[1:-1])] if part.startswith('[') else obj[part]
        except (KeyError, IndexError, TypeError, ValueError):
            raise GetError('json 路径不存在')
    return obj if isinstance(obj, str) else json.dumps(obj)


def _kv(text, key, sep):
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('#') or sep not in s:
            continue
        k, v = s.split(sep, 1)
        if k.strip() == key:
            return v.strip().strip('"').strip("'")
    raise GetError('没有字段')


def apply_get(spec, src, text=None):
    """按 spec 取值。text 给出时不读文件（离线测试用）。出错只报类型，不带原文。"""
    val = None
    for step in (spec or 'raw').split('|'):
        op, _, arg = step.partition(':')
        if op == 'docker-env':
            cname, _, key = arg.partition(':')
            r = subprocess.run(['docker', 'inspect', cname, '--format', '{{json .Config.Env}}'],
                               capture_output=True, text=True)
            if r.returncode != 0:
                raise GetError('docker inspect 失败')
            env = dict(e.split('=', 1) for e in json.loads(r.stdout) if '=' in e)
            if key not in env:
                raise GetError('容器没有这个变量')
            val = env[key]
            continue
        if op == 'split':
            sep, _, idx = arg.rpartition(':')
            if val is None or sep not in val:
                raise GetError('split 找不到分隔符')
            val = val.split(sep, 1)[int(idx)]
            continue
        body = val if val is not None else (text if text is not None else _read(src))
        if op == 'raw':
            val = body.strip()
        elif op == 'line':
            lines = body.splitlines()
            n = int(arg)
            if not 1 <= n <= len(lines):
                raise GetError('没有第 %d 行' % n)
            val = lines[n - 1].strip()
        elif op == 'env':
            val = _kv(body, arg, '=')
        elif op == 'toml':
            val = _kv(body, arg, '=')
        elif op == 'json':
            try:
                val = _json_path(json.loads(body), arg)
            except ValueError:
                raise GetError('不是合法 json')
        elif op == 'bearer':
            hits = re.findall(r'Bearer\s+([^\s"\']+)', body)
            n = int(arg or 1)
            if len(hits) < n:
                raise GetError('没有第 %d 个 Bearer' % n)
            val = hits[n - 1]
        else:
            raise GetError('不认识的取值写法 %s' % op)
    if not val:
        raise GetError('取到空值')
    return val


def load(path):
    try:
        with open(path, encoding='utf-8') as f:
            m = json.load(f)
    except (OSError, ValueError) as e:
        raise V.VaultError('读不了清单 %s（%s）' % (path, type(e).__name__), V.EXIT_USAGE)
    for e in m.get('entries', []):
        if not V.parse_name(e.get('name')) or not e.get('src'):
            raise V.VaultError('清单条目缺 name（项目/服务/用途）或 src：%s' % e.get('name'), V.EXIT_USAGE)
    return m


def state(items, e):
    """→ (状态, 条目)：一致 / 不一致 / 库里没有 / 同名多条 / 取不到:原因。"""
    try:
        val = apply_get(e.get('get'), e['src'])
        user = apply_get(e['user_get'], e['src']) if e.get('user_get') else None
    except GetError as err:
        return '取不到：%s' % err, None, None, None
    hits = [i for i in items if i.get('name') == e['name']]
    if len(hits) > 1:
        return '同名多条', None, val, user
    if not hits:
        return '库里没有', None, val, user
    login = hits[0].get('login') or {}
    same = login.get('password') == val and (user is None or login.get('username') == user)
    return ('一致' if same else '不一致'), hits[0], val, user


def run(bw, mode, path, by):
    import secret_write as W
    m = load(path)
    bw.sync(force=True)
    items = bw.items()
    counts = {}
    for e in m.get('entries', []):
        st, _, val, user = state(items, e)
        if mode == 'import' and st == '库里没有':
            proj, site, acct = V.parse_name(e['name'])
            try:
                W.store(bw, proj, site, acct, val, W.import_notes(by, e.get('note'), e['src']),
                        e.get('uri') or None, user)
                st = '已录（读回一致）'
            except V.VaultError as err:
                st = '没录：%s' % str(err).splitlines()[0][:80]
        counts[st.split('：')[0]] = counts.get(st.split('：')[0], 0) + 1
        print('%s  %s' % (st, e['name']))
    for s in m.get('skip', []):
        print('不录  %s（%s）' % (s.get('src'), s.get('why')))
    print('合计：' + '，'.join('%s %d' % kv for kv in sorted(counts.items())) + '，不录 %d' % len(m.get('skip', [])))
    bad = sum(v for k, v in counts.items() if k not in ('一致', '已录（读回一致）'))
    if bad:
        sys.exit(V.EXIT_DRIFT)


def covered_srcs(path):
    """体检用：清单里登记过的来源文件（录了的 + 写明不录的）。"""
    m = load(path)
    return {e['src'] for e in m.get('entries', [])} | {s.get('src') for s in m.get('skip', [])}
