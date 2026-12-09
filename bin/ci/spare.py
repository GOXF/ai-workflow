"""备用编译机（2026-12-09 加，依据：用户 2026-12-09 15:12 北京「可以」，计划见 douyin-console 的 PR 正文）。

项目登记的开发机之外，再登记一台常驻的备用编译机（例如生产机），只在开发机顶不上时接门槛任务：
• 私密配置 /data/ci/config.json 的 dev_runners.<仓库> 里写 "spare": "<备用机标签>" 才启用，不写行为不变。
• 备用机平时只带自己的标签，不带开发机标签，所以接不到排给开发机的任务。
• 需要时（开发机在线但忙、或不在线，且有排给开发机的任务排队满 WAIT 秒），调度给备用机加上开发机标签，
  它一次接一个；不需要时马上去掉标签（正在跑的任务不受影响，跑完不再接新的）。
• 备用机离线（部署期间它自己停服务、或机器关着）时不加标签；开发机离线的改派照旧交给服务器。
  备用机在线时开发机离线不再改派服务器，免得两边都起编译机、服务器那台空等。
本文件只做判断和改标签，不注册、不起编译机。"""

WAIT = 90   # 排给开发机的任务至少排队这么久才动用备用机：开发机刚跑完一个、马上会接下一个时不抢


def spare_label(dev_runners, repo):
    v = dev_runners.get(repo)
    return v.get("spare") if isinstance(v, dict) else None


def split_runners(runners, dev_label, spare):
    """GitHub 编译机列表分成开发机（带开发机标签、不带备用标签）和备用机（带备用标签）。"""
    names = lambda r: [l["name"] for l in r["labels"]]
    devs = [r for r in runners if dev_label in names(r) and (not spare or spare not in names(r))]
    spares = [r for r in runners if spare and spare in names(r)]
    return devs, spares


def want(dev, spare_online, queued_ages, wait=WAIT):
    """要不要让备用机接开发机的任务。dev：{"online","busy","unknown"}；queued_ages：排给开发机的任务各排了几秒。"""
    if not spare_online or dev.get("unknown") or not queued_ages:
        return False
    if max(queued_ages) < wait:
        return False
    return (not dev.get("online")) or bool(dev.get("busy"))


class Spare:
    def __init__(self, api, owner, log):
        self.api, self.owner, self.log = api, owner, log
        self.state = {}   # 仓库 -> 写进 status.json 的备用机状态

    def step(self, repo, dev_label, spare, spares, dev, queued_ages):
        """按判断给备用机加/去开发机标签。spares：split_runners 分出的备用机。"""
        on = [r for r in spares if r["status"] == "online"]
        w = want(dev, bool(on), queued_ages)
        st = {"label": spare, "online": bool(on), "busy": any(r["busy"] for r in on),
              "want": w, "queued": len(queued_ages)}
        for r in spares:
            has = dev_label in [l["name"] for l in r["labels"]]
            path = f"/repos/{self.owner}/{repo}/actions/runners/{r['id']}/labels"
            try:
                if w and r["status"] == "online" and not has:
                    self.api("POST", path, {"labels": [dev_label]}); has = True
                    self.log("备用机接单", repo, r["name"], "开发机" + ("不在线" if not dev.get("online") else "忙"),
                             f"排队 {len(queued_ages)} 个")   # 只记日志：每天可能多次，不进提醒入口
                elif not w and has:
                    self.api("DELETE", f"{path}/{dev_label}"); has = False
                    self.log("备用机停接", repo, r["name"])
            except Exception as e:
                self.log("改备用机标签失败", repo, r["name"], repr(e))
            st["has_dev_label"] = st.get("has_dev_label", False) or has
        self.state[repo] = st
        return st
