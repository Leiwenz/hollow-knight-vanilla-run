# 空洞骑士一代 · 原版成就实战记录

Steam 版 [Hollow Knight](https://store.steampowered.com/app/367520/)，应用编号 `367520`，版本 `1.5.12620`。目标为 [Steam 全部 63 项成就](https://steamcommunity.com/achievements/367520?l=schinese)。

[查看 63 项中英成就清单](docs/achievements.md)

**[下载实战连续版 · 8 分 57.4 秒](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/hollow-knight-continuous.mp4)** · [22 个章节与原片对照](docs/continuous.md)

31 段实机录像按时间合为一条，含跑图、战斗和获取能力的过程。已剪去暂停及菜单，保持原速、无声。部分路程当时没有录到，画面会有跳转。

这批原片没有录制声音。后续录像已改用[游戏进程录音与发布核验流程](docs/recording.md)，历史录像保持原样。

[第一辑 · 3 分 42 秒](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/part-01-highlights.mp4) · [第二辑 · 3 分 35 秒](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/part-02-highlights.mp4) · [章节和剪辑说明](docs/highlights.md)

[无声实战录像](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/tag/run-20270101) · [实战截图与经过](docs/run.md) · [手柄记录](records/progress.md) · [守卫往返明细](records/guard-trips.md) · [控制器说明与源码](controller/README.md)

第一轮钢魂在苍绿之径结束。第二轮使用同一槽位的经典模式，钢铁之心仍需钢魂通关。详见[实战记录](docs/run.md)。

## 最新进度

**59 / 63，本次新增 1 项。** 北京时间 2027 年 1 月 1 日 04:11，第 4 槽在苍绿之径用骨钉击飞左特的头壳。Steam 客户端记录新增「忽略 · Neglect」，待处理标记为零。

[看击飞头壳的 14 秒录像](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/12-neglect.mp4) · [取得螳螂爪](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/09-mantis-claw.mp4)

| 出刀前 | 出刀后 |
| --- | --- |
| ![左特的头壳](screenshots/197-zote-shell.jpg) | ![骨钉击飞头壳](screenshots/198-neglect.jpg) |

<!-- current -->
**已保存退出 · 北京时间 06:48**。第 4 槽为经典模式，最后休息点在水晶山峰下层。已磨钉一次、[开通城市仓库站](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/28-station.mp4)、收集第一轮 [2/3 团火焰](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/27-flame-two.mp4)。[矿区最后一次攀登](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/29-crystal-ascent.mp4)到达上层激光区，尚未取得水晶之心。

本次通过 Unity Doorstop 临时加载自写的 [KnightPad 虚拟手柄](controller/README.md)，由程序根据画面和只读状态按键。已撤下临时文件，退出后复核 1,785 个官方文件均匹配，前 3 槽校验无变化。

[取得梦之钉](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/19-dream-nail.mp4) · [点燃灯炉](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/21-summoning.mp4) · [苍绿之径收焰](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/23-grimmkin.mp4) · [首次磨钉](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/25-first-sharpening.mp4)
<!-- end-current -->

## 起点

北京时间 2027 年 1 月 1 日，启动前与游戏收到 Steam 统计后的两次本机记录均为 **58 / 63**，待提交的变更为零。已有 58 项不计作本次成果。已从空白的第 4 槽开始，保留前 3 槽及其历史文件。

| 起点缺少的成就 | 进度或目标 |
| --- | --- |
| 忽略 · Neglect | **已解锁**，取得螳螂爪后回去敲击左特的头壳 |
| 幸福的夫妇 · Happy Couple | 锻成纯粹骨钉后放过钉子匠，在席奥的小屋与他交谈 |
| 驱逐 · Banishment | 击败团长后帮助布鲁姆破坏灯炉 |
| 快速完成 · Speed Completion | 游戏计时少于 20 小时并以至少 100% 的完成度通关 |
| 钢铁之心 · Steel Heart | 钢魂模式至少 100% 完成度通关 |

## 过程与核验

- [启动前统计](records/baseline.json)和[最近统计](records/latest.json)仅记录客户端可复查的状态。成就依靠游戏自身判定。
- [文件清单核验](records/vanilla.json)显示官方 1,785 个文件的大小和 SHA-1 均匹配。目录中另有 108 个清单外文件，含旧模组残留。文件核验无法证明历史存档来源或运行时加载情况。
- 本次由程序操作角色，公开控制器的边界、输入和实战结果。禁用修改存档、修改角色或敌人能力、跳转场景、解锁指令、回滚钢魂死亡等做法。未经核实的路线只列为计划。
- 游戏截图只展示本次操作。仓库不收录存档、Steam 账户标识、原始客户端日志、游戏安装文件或第三方插件二进制。

| 原版启动 | 选档确认 |
| --- | --- |
| ![一代主界面](screenshots/001-title.png) | ![第 4 槽为空](screenshots/002-slots.png) |

## 本地复查

在 Windows 安装 Python 3.11 及以上版本后，以下命令从本机缓存读取结果。输出不含账号或历史解锁时间。

```powershell
python -B -X utf8 tools/snapshot.py
python -B -m unittest discover -s tools
python -B tools/verify_vanilla.py --steamapps "<SteamLibrary>/steamapps" --depotcache "<Steam>/depotcache"
```

游戏名称及截图相关权利归 Team Cherry 等各自权利人所有。
