# 自定义音效

开场预备拍单独使用 `count-in-rim.wav`，长度 160 毫秒，48 kHz 16 位立体声。每一拍共用同一段音频。

可选的 OrbitChart 音效包对应提交 `be39fdcce3e72888ae7a94fcf34ece2ca09b30b2` 的 `ui/hitsounds.js` 调用下列 12 个文件。在设置的「音效方案」中选择 Majdata 可启用另外 9 个 WAV。两套方案共用触摸长按上升音和烟花音。

星头按自身标记播放普通、EX 或绝赞敲击音。滑轨单独读取轨道的绝赞标记，在星星出发时播放滑行音。普通滑轨无额外尾音，绝赞滑轨完成时，经典方案叠加两层尾音，Majdata 方案播放单独的短欢呼。触摸长按按谱面时长播放上升音，带 f 标记时在结束处播放烟花音。

把自己的 WAV 放在这个目录，重新启动 Orbit Lab。设置页会显示检测到的文件数量，首次播放或试听后会显示实际加载数量。可单独替换任意音色，Majdata 缺失的音色用经典方案补齐，经典音色缺失时才使用内置合成音色。

## 经典方案

| 触发时机 | 文件名 |
| --- | --- |
| 普通滑轨开始滑行 | `slide_classic.wav` |
| 绝赞滑轨开始滑行 | `break_slide_start_classic.wav` |
| 绝赞滑轨完成判定 | `break_slide_judge_classic.wav` |
| 绝赞滑轨完成欢呼 | `break_slide_cheer_classic.wav` |
| 正解音 | `answer_classic.wav` |
| 普通判定 | `judge_classic.wav` |
| EX 判定 | `judge_ex_classic.wav` |
| 绝赞判定 | `break_judge_classic.wav` |
| 绝赞欢呼 | `break_cheer_classic.wav` |
| 触摸 | `touch_classic.wav` |
| 触摸长按上升音 | `touch_Hold_riser.wav` |
| 烟花 | `touch_hanabi.wav` |

星头敲击和滑轨起滑分开发声。同一时刻多条普通滑轨只播放一次滑行音。滑行 WAV 按文件原速播放，触摸长按上升音按长按时长拉伸。


## Majdata 方案

| 触发时机 | 文件名 |
| --- | --- |
| 正解音 | `answer.wav` |
| TAP、普通星头、HOLD 的普通判定 | `tap_perfect.wav` |
| EX 判定 | `tap_ex.wav` |
| 触摸 | `touch.wav` |
| 普通滑轨起滑 | `slide.wav` |
| 绝赞判定 | `break_tap.wav` |
| 绝赞欢呼 | `break.wav` |
| 绝赞滑轨起滑 | `slide_break_start.wav` |
| 绝赞滑轨完成 | `break_slide.wav` |

上述文件按本地包实际内容映射，沿用 OrbitChart 的音符时序和音量。普通绝赞的判定和欢呼会叠加，绝赞滑轨的短欢呼单独播放。
