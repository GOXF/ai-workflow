"""所有编译任务谁空谁接：任务「需要什么」、机器「能给什么」（2026-12-13 加，计划 docs/plans/any-free-machine.md）。
依据：用户 2026-12-13 14:29 北京「我要求的是所有任务都只有（谁空谁接），不止 linux 或者 windows。其他的也是这个规则。
他们的区分无非就是什么机器能跑他们」；14:32「按推荐，批了」（含开发机任务按 Windows 算）。

任务需求 needs(标签)：
- 忽略 self-hosted、goxf-any、light、ci-pick（调度用的标记，不是需求）；
- linux / windows / macos / x64 / arm64 原样当需求（大小写归一，aarch64→arm64、x86_64/amd64→x64）；
- 机器标签按映射转需求：goxf-server→{linux}、goxf-a1→{linux}、goxf-win→{windows}，私密配置 dev_runners 里登记的
  开发机标签→{windows}；私密配置 "label_needs": {"<标签>": ["linux", "x64"]} 可覆盖或新增；
- 其他不认识的标签原样当需求（docker、rust-xwin 这类工具标签），机器没声明就不接。
机器能力：本机 = 设定 caps（默认 linux + 本机架构 + 本机标签）+ 私密配置 "caps": {"<本机标签>": ["docker", ...]}；
桥上的 Windows 机器 = {windows, x64} + 登记的开发机标签 + 它自己 "caps" + 私密配置 caps[机器名]。
can_run(需求, 能力) = 需求 ⊆ 能力。"""
import calendar, time

IGNORE = {"self-hosted", "goxf-any", "light", "ci-pick"}
POOL = "goxf-any"            # 新写法的公共池标记：runs-on: [self-hosted, goxf-any, linux]
ALIAS = {"aarch64": "arm64", "x86_64": "x64", "amd64": "x64"}
DEFAULT_LABEL_NEEDS = {"goxf-server": ["linux"], "goxf-a1": ["linux"], "goxf-win": ["windows"]}
DEFAULT_CAPS = {"goxf-server": ["linux", "x64"], "goxf-a1": ["linux", "arm64"]}   # 主服务器看别台能力用（只用于「没人能跑」的提醒）
BRIDGE_CAPS = {"windows", "x64"}


def norm(label):
    n = str(label).strip().lower()
    return ALIAS.get(n, n)


def _set(v):
    return {norm(x) for x in ([v] if isinstance(v, str) else (v or [])) if str(x).strip()}


def dev_labels(cfg):
    """私密配置 dev_runners 里登记的开发机标签（{"<仓库>": {"label": ..}} 或 {"<仓库>": "<标签>"}）。"""
    out = []
    for v in ((cfg or {}).get("dev_runners") or {}).values():
        lab = v.get("label") if isinstance(v, dict) else v
        if lab: out.append(norm(lab))
    return out


def label_map(cfg=None):
    """机器标签 -> 需求集合。顺序：默认 < 开发机标签（windows）< 私密配置 label_needs。"""
    cfg = cfg or {}
    m = {norm(k): _set(v) for k, v in DEFAULT_LABEL_NEEDS.items()}
    for lab in dev_labels(cfg): m[lab] = {"windows"}
    for k, v in (cfg.get("label_needs") or {}).items(): m[norm(k)] = _set(v)
    return m


def needs(labels, cfg=None, lmap=None):
    lmap = label_map(cfg) if lmap is None else lmap
    out = set()
    for l in labels or []:
        n = norm(l)
        if n in IGNORE: continue
        out |= lmap.get(n, {n})
    return out


def can_run(need, caps):
    return set(need) <= set(caps)


def self_hosted(labels):
    return any(norm(l) == "self-hosted" for l in labels or [])


def own_caps(s, cfg=None):
    """本机能力：设定 caps（没写就 linux + 架构 + 本机标签）+ 私密配置 caps[本机标签]。"""
    base = s.get("caps") or ["linux", s.get("arch", "x64"), s.get("label", "")]
    return _set(base) | _set(((cfg or {}).get("caps") or {}).get(s.get("label"), []))


def bridge_caps(name, m, cfg=None):
    cfg = cfg or {}
    return set(BRIDGE_CAPS) | set(dev_labels(cfg)) | _set((m or {}).get("caps")) | _set((cfg.get("caps") or {}).get(name, []))


def pool_caps(s, cfg=None, bridges=None):
    """所有已知编译机的能力（主服务器用来判断「谁都跑不了」才提醒）：本机、别台、私密配置 caps 里的、桥机器、开发机。"""
    cfg = cfg or {}
    out = [own_caps(s, cfg)]
    extra = cfg.get("caps") or {}
    for lab in set(s.get("peer_labels") or ()) | set(DEFAULT_CAPS) | set(extra):
        if norm(lab) in (norm(s.get("label", "")), POOL): continue
        out.append(_set(DEFAULT_CAPS.get(lab, [])) | _set(extra.get(lab, [])) | {norm(lab)})
    for name, m in (bridges or {}).items(): out.append(bridge_caps(name, m, cfg))
    for lab in dev_labels(cfg): out.append({"windows", "x64", lab})
    return out


def anyone(need, pool):
    return any(can_run(need, c) for c in pool)


def age(created_at, now=None):
    """排队了多少秒（GitHub 的 created_at，UTC）。"""
    try: t = calendar.timegm(time.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, ValueError): return 0
    return (time.time() if now is None else now) - t


def claimable(labels, mine, lmap, waited, delay):
    """非本机标签的任务本机该不该接：自托管、需求 ⊆ 本机能力、排队超过 delay 秒。"""
    return self_hosted(labels) and can_run(needs(labels, lmap=lmap), mine) and waited > delay
