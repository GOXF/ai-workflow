"""脚本私密配置的统一读取（2026-12-29 加）：令牌、IP、域名、钥匙与密码文件路径不写进仓库里的脚本，
运行时按优先级取：环境变量 GOXF_<段>_<键>（大写，- 换成 _）> 私密配置文件 > 调用方给的默认值。
私密配置文件：环境变量 GOXF_PRIVCONF 指的 JSON；不设就读 $AIW_OPS/projects/scripts-private.json
（AIW_OPS 默认 /root/ops；projects/ 已在 .gitignore，不会进仓库）。格式见 bin/privconf.example.json：
{"<段>": {"<键>": 值, ...}, ...}。值可以是字符串、数字、对象。缺值又没默认值时报错并说明去哪补。"""
import json, os

_MISSING = object()
_cache = {}


def path():
    p = os.environ.get("GOXF_PRIVCONF")
    if p:
        return p
    return os.path.join(os.environ.get("AIW_OPS", "/root/ops"), "projects", "scripts-private.json")


def _load():
    p = path()
    if p not in _cache:
        try:
            with open(p, encoding="utf-8") as f:
                _cache[p] = json.load(f)
        except FileNotFoundError:
            _cache[p] = {}
    return _cache[p]


def get(section, key, default=_MISSING):
    env = ("GOXF_%s_%s" % (section, key)).upper().replace("-", "_")
    if env in os.environ:
        v = os.environ[env]
        if v[:1] in "{[":
            try:
                return json.loads(v)
            except ValueError:
                pass
        return v
    sec = _load().get(section) or {}
    if key in sec:
        return sec[key]
    if default is not _MISSING:
        return default
    raise SystemExit("缺私密配置 %s.%s：设环境变量 %s，或写进 %s（格式见 bin/privconf.example.json）" % (section, key, env, path()))


def read_file(section, key, default=_MISSING):
    """配置里给的是文件路径（钥匙、令牌文件），返回去掉首尾空白的文件内容，不打印。"""
    with open(get(section, key, default), encoding="utf-8") as f:
        return f.read().strip()
