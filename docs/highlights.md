# 第 4 槽实战选段 · 第一辑

[下载 MP4](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/part-01-highlights.mp4)　960 × 540，20 帧每秒，3 分 41.95 秒，15 个章节，无声。

按时间顺序剪自第 4 槽经典模式的 [15 段原始录像](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/tag/run-20270101)。保留游戏原速，剪去大部分暂停和等待。素材各自独立录制，未覆盖的间隔可对照[手柄记录](../records/progress.md)。中间能看到两次没能落到平台的尝试。

| 起点 | 内容 |
| --- | --- |
| 00:00 | 长老巴德尔 |
| 00:15 | 苍绿之径 |
| 00:29 | 第一次路过左特 |
| 00:43 | 大黄蜂首战，分三章 |
| 01:54 | 连续下劈紫菇、跳过酸池 |
| 02:03 | 拿到螳螂爪，沿左侧井壁向上跳 |
| 02:24 | 三次反弹，尝试落台与冲刺 |
| **02:30** | **回到苍绿之径，击飞左特的头壳** |
| 02:34 | 格鲁兹之母战斗，分两章 |
| 02:58 | 从鹿角站出发，击败守卫收取 45 吉欧，回站坐椅 |

[原始片段清单](../records/highlights.json)列出文件名、SHA-256、原始帧数和保留区间。区间从第 0 帧起算，包含起点，不含终点。安装 FFmpeg 和 Python 3.11 或更高版本，将 01 到 15 的原始 MP4 文件放在项目下的 `clips` 目录即可复现剪辑。

```powershell
python -B -X utf8 tools/highlights.py ".\clips" ".\part-01.mp4"
```

本次成片共 4,439 帧，SHA-256 为 `bf1722ffbf26c17e8edbef6f98453fbb19fb33e9f58463be2f8e6d55adb111a4`。不同编码器版本的输出哈希可能不同。

## 第二辑　从水晶山峰到泪水之城

[下载第二辑 MP4](https://github.com/Leiwenz/hollow-knight-vanilla-run/releases/download/run-20270101/part-02-highlights.mp4)　960 × 540，20 帧每秒，3 分 34.90 秒，10 个章节，无声。取自编号 16 到 25 的游戏窗口录像。各段保留正常速度，剪去部分等待。暗室中的受伤和复位、战斗中的失误也保留在片中。梦境一段保留完整 54 秒。

| 起点 | 内容 |
| --- | --- |
| 00:00.00 | 矿井攀爬 |
| 00:24.05 | 水晶猎手 |
| 00:37.05 | 梦境 35 跳 |
| 01:31.05 | 取得梦之钉 |
| 01:52.50 | 唤醒遗体 |
| 02:07.45 | 灯炉点燃 |
| 02:18.10 | 格林亲族的突进 |
| 02:36.70 | 第一团火焰 |
| 02:51.70 | 城市纹章 |
| 03:14.25 | 首次磨钉 |

[第二辑剪辑清单和逐段校验值](../records/highlights-02.json)。将原片放入 clips 目录，运行 `python tools/highlights.py --part 2 clips part-02-highlights.mp4` 即可重剪。

第二辑共 4,298 帧，SHA-256 为 `a28e46a4d75a88a6f4b90385bf479c9576ac0928ee7e61320c9117a58788ae78`。
