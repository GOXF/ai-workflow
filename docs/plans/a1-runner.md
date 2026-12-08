# 计划：东京 A1（ARM）接入编译工作流（2026-12-08 北京）

依据：主对话 2026-12-08 派发；用户 2026-12-08 10:08 北京「升级配置不需要你干。你千万别碰这块」。

## 目标
- 东京 A1（aarch64）当第二台一次性编译机，标签 goxf-a1（light 规则同 goxf-server），接 Linux 能做的私有库任务，分担主服务器。
- 调度程序 bin/ci/dispatch.py 的标签、并发、重任务数、私密配置路径改为可配（环境变量 / 配置文件），默认值与现在完全一致；编译机程序按机器架构下载 linux-x64 / linux-arm64。
- 重任务数、内存上限按当前硬件算（核数-1、内存留 6G），以后升配不用改代码。

## 不做什么
- 不碰 Oracle 控制台、实例规格、核数、内存、磁盘，不重启实例；不停 keepalive.service。
- 不动主服务器 goxf-ci 的配置和正在跑的任务；主服务器只在合并后、空闲时才重启生效（留给主对话）。
- 不改各项目仓库；适合改标签的 job 只转进服务器各项目「待办（体检转来）」。

## 验收
- 离线测试：tests/test_dispatch.py 通过（含默认值不变、ARM 架构选 arm64、环境变量覆盖）。
- 东京 goxf-ci 服务在跑，资源限制生效。
- 临时私有测试仓库：[self-hosted, goxf-a1] 跑 Rust→Windows exe（cargo xwin）、pnpm build、light 任务各一次全绿；同仓库 goxf-server 任务主服务器照常接走、绿。测完删仓库。
- 东京登录钥匙录进密码库，audit 不再报「没录进清单」。

## 风险
- ARM 上 cargo-xwin / .NET 交叉发布可能有坑：实测为准，做不了的写进「不能接」。
- 两台都轮询 GitHub：API 用量翻倍（每分钟一轮，余量足够）。
- 同一任务两台都注册：标签分开（goxf-server / goxf-a1）避免。

## 回滚
- 东京：systemctl disable --now goxf-ci；卸载脚本 /root/ci-uninstall.sh（东京上）。
- 任务标签 goxf-a1 改回 goxf-server。
- 调度改动默认值不变；要撤就 revert 本 PR。
