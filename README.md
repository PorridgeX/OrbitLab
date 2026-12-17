# Orbit Lab · 本地谱面与输入实验台

Orbit Lab 是本地 Simai 谱面播放器和模拟输入实验环境，支持自动演示、手动判定、回放和 Python 训练接口。

## 在 iPad 上使用电脑曲库

让电脑和 iPad 连接同一可信局域网。在电脑上双击 **OrbitLab-iPad.cmd**，用 iPad 相机扫描窗口中的二维码，在 Safari 中打开。保留服务窗口，关闭它会停止共享。电脑地址不变时可以复用原链接。

- iPad 从电脑的 `charts` 曲库选歌，按需载入音乐和曲绘。电脑负责解析谱面与判定，iPad 负责渲染、播放声音和发送触控。新增歌曲后在曲库点刷新。
- 支持自动、手动、全屏和防误触锁。锁定时会拦截游玩区触控，手动游玩请使用全屏按钮。设备横竖屏布局跟随浏览器可用空间。
- 同时使用一个播放页面。iPad 端设置和最近打开的曲目单独保存在电脑的 `.ipad` 文件夹。浏览器不能调用电脑的文件选择框。
- 服务仅监听所选内网地址的 TCP 8765 端口，使用 HTTP 和 WebSocket。请勿将带访问密钥的链接或二维码公开。要更换密钥，关闭服务后删除 `.ipad/access.key` 再启动。
- 无法连接时请检查是否选择了正确的网卡、两台设备能否互访，以及 Windows 是否允许播放器接收入站连接。

## 在 Windows 上运行

需要 Python 3.12 和 Edge 或 Chrome。克隆后直接双击 **OrbitLab.cmd**：首次运行会自动创建 `.venv` 并安装依赖（只需联网一次），之后完全离线。

```powershell
git clone https://github.com/PorridgeX/OrbitLab.git
cd OrbitLab
.\OrbitLab.cmd
```

也可以手动建环境，效果相同：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\OrbitLab.cmd
```

OrbitChart 的 12 个渲染依赖（`research/oc`）已随仓库提交，不需要单独下载。`.\.venv\Scripts\python.exe fetch_renderer.py` 仍可用于校验这些文件与 `player/modules.json` 中的 SHA-256，缺失或损坏时会从固定提交重新下载。

双击启动器进入首页。按 **Enter** 进入曲库，**F2** 导入谱面。「最近打开」保存最近 12 张谱面，每页 3 张，同一首的不同难度单独记录。点卡片打开对应难度。切换到「随机推荐」可换一组曲目。没有外部谱面时可选内置练习谱 Pulse Circuit。将谱面文件拖到启动器上会直接打开该谱面。

在播放页按 **Enter** 开始或暂停，**Tab** 切换自动与手动，**F11** 切换全屏。点击左上角的 Orbit Lab 返回首页。最近选曲记录单独保存在本机的 `player-recent.json`，其中包括外部文件路径。历史和索引都已排除在 Git 提交范围之外。

仓库只附带练习谱和示例回放。个人曲库、设置、皮肤和采样留在本机。没有自定义素材时使用矢量音符、矢量特效和合成打击音。开场预备拍需要单独提供 `sfx/count-in-rim.wav`。素材路径见下文和[音效文件表](sfx/README.md)。

## 谱面文件（不随仓库分发）

谱面体积太大，不入版本库，`charts/` 下的内容已在 `.gitignore` 中排除。克隆后请自行把谱面放进 `charts/`，每首歌一个子目录：

```text
charts/
└── <曲名>/
    ├── maidata.txt      # 主谱，必需
    ├── track.flac       # 配乐，可选（FLAC、OGG、MP3、WAV 等）
    ├── bg.png           # 背景图，可选
    └── extra-charts/    # 旧版本追加难度，可选
```

仓库只附带内置练习谱 `charts/Pulse.txt`（Pulse Circuit），克隆后可以直接试跑。谱面放好后再点「刷新曲库」建立索引，索引 `library-index.json` 同样保存在本机，不提交。

## 曲库与配乐

点右下角「曲库」或按 **Ctrl+F**。首次打开会扫描 `charts/<曲名>/maidata.txt` 并保存到 `library-index.json`。之后启动直接读取本地索引。新增、修改或删除歌曲后，点击曲库右上角的「刷新曲库」更新索引，搜索与筛选条件会保留。F2 打开的外部文件仅在本次会话中加入曲库，但可以通过「最近打开」再次访问。

- 曲名下并排显示曲目作者姓名和带「谱师」标记的制谱人姓名。同一首有多位谱师时，彩色难度名标出各自的谱面，缺少署名时显示「未标注」。
- 可搜索曲名、作者、谱师、版本、文件夹名和音频格式。用空格组合多个关键词，支持大小写、全半角和日语平假名与片假名匹配。
- 默认显示 MASTER、Re:MASTER 中等级为 12+ 及以上的谱面。「EXPERT 及以下」和「12 及以下」可以分别展开，选择「全部展开」可查看整个曲库。「宴」可单独选择。
- 筛选菜单按难度和等级降序排列。谱面定数的小数部分从 .6 起归入加号等级，例如 13.5 归入 13，13.6 和 13.7 归入 13+。右侧难度按钮直接显示原始定数。定数为整数时补一位小数，如 14.0。加号等级保留原标记。
- 「全部版本」读取曲库主谱的 `&version=`，按发行顺序从新到旧排列。同一版本的不同写法会合并为 PRiSM PLUS、BUDDiES、DX PLUS、DX 等统一名称，原字段仍可搜索。未填写版本的曲目归入「未标注版本」。也可以在排序菜单选择「版本从新到旧」。
- 可同时选择版本、难度和等级，例如 GreeN PLUS、MASTER 与 13+。右侧按钮直接打开对应谱面，点击曲名默认选第一个匹配的难度，当前曲目优先保留已选难度。搜索框内按 Enter 或 ↓ 将焦点移到第一条结果，用 ↑ ↓ 浏览，再按 Enter 打开所选曲目。Esc 关闭曲库。
- 默认按等级降序排列，也可按曲名、最近添加或等级升序排列。等级排序取每首歌匹配到的最高等级。选歌后，上一首和下一首会跟着筛选及排序走。「重置筛选」清空搜索并恢复默认折叠状态。
- 主播放器按 FLAC、OGG、MP3、WAV、Opus、OGA、M4A、AAC、WebM 顺序查找配乐，具体编码由本机浏览器解码。优先找 `track` 文件，其次匹配谱面文件名、曲目目录名。若 `maidata.txt` 所在目录只有一个受支持的音频文件，其他文件名也能识别。建议使用 `track.flac` 等标准名称。缺少配乐时曲库标记「无音轨」，仍可用击打音效练习。

每首主谱保存在歌曲目录的 `maidata.txt` 中。若旧版本有主谱没有的难度，播放器同时读取 `extra-charts/maidata.txt` 和该子目录中的原配乐。两边都有的难度以主谱为准。

## 音符皮肤

将可用的「经典」素材放入 `skins/经典`。音符皮肤固定使用经典贴图，不再在设置中提供切换；素材缺失时回退到 OrbitChart 原绘。两套样式共用判定分区、时序、星头转速和击中特效。默认的 CanvasPixels 取帧同样使用经典贴图。带 EX 标记的音符会显示一层与音符同色的光晕：TAP 粉色、同时押黄色、BREAK 橙色、星头蓝色。

## 命中特效

命中特效固定使用 Visual Maimai，不再在设置中提供切换；素材未能载入时回退到 OrbitChart 原绘。

两种样式下，普通 TAP 和星星头命中时散开金色空心六边形，绝赞命中时显示空心五角星；滑轨结束时不在终点播放命中特效。命中处保留一个中心轮廓，四个大小不同的轮廓向外弹出，再沿各自的弧线回拢。五个轮廓同时放大，接近中心时逐渐模糊、淡出。HOLD 按住时只在音符头部上方绘制扩散光圈，成功尾判后再按普通或绝赞显示对应图形。手动模式松开时光圈消失，重新按住后恢复。

Visual Maimai 模式使用本机提供的贴图、动画曲线和粒子参数，资源保存在 `skins/经典/effects`，运行时不依赖 Unity。命中特效按键位朝外旋转。普通 TOUCH 命中时短暂闪出黄光，星芒随机沿原方向或额外旋转 22.5° 排列。每个音符在暂停、跳转和重播时都保持相同的方向。触摸长按时，中心点变黄，金色光圈从音符上方向外扩散。进度框从正上方顺时针绘制，只显示已完成的部分。带 f 的触摸音符在命中时播放烟花，触摸长按在结束时播放。命中时间由原判定逻辑提供。「设置 → 画面 → 判定文字」默认关闭，开启后显示击打位置的判定等级和 FAST、LATE 提示。此开关对命中特效生效，不影响中央读数或成绩统计。粒子运动在 Canvas 中按谱面时间近似计算，同一谱面重播时使用固定的随机序列。

## 圆盘预览

桌面入口使用 [OrbitChart 播放器模块](https://github.com/yukari-zhou/OrbitChart/tree/be39fdcce3e72888ae7a94fcf34ece2ca09b30b2/outputs/OrbitChart/ui)。本地 player/render.js 基于 View.render 适配贴图皮肤，保留 ClassicMotion、ClassicTouch 和滑轨几何模块，Orbit Lab 适配选曲、控制栏和输入。自动演示时星星头沿滑轨连续移动，到达每个判定分区的中点时整组清除该区箭头。右侧统计由模拟输入计算。手动和回放则按实际触摸进度清除。

窗口优先用系统 Edge，备选 Chrome。仅在本机 127.0.0.1 的随机端口临时提供页面和 WebSocket，关闭窗口几秒后服务退出。无需公网。谱面文件或文件夹可拖到 OrbitLab.cmd 上。旧版窗口保留为 `python play.py --legacy`，`--snapshot` 仍用旧版截图。

- **F11** 切换全屏。全屏隐藏上下工具栏，按 Esc 返回窗口。**F1** 显示键位表。右上角 **设置** 可调节流速、大小、星头旋转、曲绘亮度、显示达成率、中央显示、判定分区、区号、键位提示和击打音效。关闭显示达成率后，右侧/顶部的达成率读数隐藏。中央显示可选关闭、连击数、从 0% 递增的达成率或从 101% 递减的达成率。关闭时仍保留成绩统计与命中特效。递减模式把尚未判定的音符按满分计入，只在失分时下降，有 BREAK 的谱面从 101% 起步、没有时从 100% 起步，结算时与右侧达成率相同。设置和音量自动保存到 `player-settings.json`，可在设置中恢复默认。手动游玩时打开设置会暂停。星头转速随滑轨的长度与滑行时长变化，采用 MajdataPlay 的转速公式。
- 默认 Note 流速为 8.00，Touch 流速为 7.50。拖动音符流速滑杆，或按 **− / +** 按 0.25 档调整。Touch 流速、音符大小可以单独调整。流速只影响显示，不改变音频或判定窗。
- 播放器会读取谱面同目录下的 bg.png、bg.jpg、cover.jpg、jacket.png 或同名 PNG。拖动亮度滑杆可以调暗或完全隐藏曲绘。默认亮度 15%。无图时使用暗色背景。

## 声音与同步

**开场预备拍**默认开启，可在「设置 → 声音与同步」中单独关闭。开关旁显示当前谱面的预备拍数，读取 `&clock_count`，缺省或无效时为 4，设为 0 时不响。播放器根据谱面 BPM 和流速，在第一个音符出现前用相同的军鼓采样打拍。前奏太短时会提前开始打拍，音乐与谱面的相对时间保持不变。暂停后继续只播剩下的拍子。音量跟随 Note 总音量和全局静音。

点击「Note 音量」展开总音量和分项调节。收起时仍显示当前总音量。

桌面播放器用 Web Audio 的输出时间戳推进谱面，浏览器无法提供时间戳时采用输出延迟估计。自动模式提前安排打击音。手动和回放按实际命中事件发声。滑行音在星星出发时独立触发，所有模式都能听到。下方音量条控制音乐，M 控制全局静音。

**Note 总音量**和下方十项音效均可调至 0% 至 150%，分项按总音量的比例生效。点音符名称开关该类声音，亮紫色为开启，暗色为空心指示灯。关闭时保留滑杆的数值。点旁边的 ▶ 按该类音量试听，试听会打开打击音并解除播放器静音，不改变分项开关。分项设置随设置文件保存。普通 TAP、普通星头和 HOLD 头尾共用「TAP / HOLD 判定音」（`judge_classic.wav`）。「TAP 正解音」和「HOLD 正解音」分别控制两类音符的正解音（`answer_classic.wav`）。EX 和绝赞的专属判定音由各自的分项控制。星头敲击归 TAP、EX 或 BREAK，轨道滑行归 SLIDE 或绝赞滑轨，烟花可单独控制。

桌面播放器用单独的 Edge 或 Chrome 用户目录启动，优先选择高性能 GPU。打开设置可在「画面」下查看浏览器报告的渲染设备。此项不改变日常浏览器或系统的默认显卡设置。

播放器的分项混音改编自 [OrbitChart 的音效调度及混音代码](https://github.com/yukari-zhou/OrbitChart/blob/be39fdcce3e72888ae7a94fcf34ece2ca09b30b2/outputs/OrbitChart/ui/hitsounds.js)。当前固定使用 OrbitChart 经典方案（不再在设置中提供切换），使用 12 个 WAV，Majdata 采样仍保留在 `sfx` 目录中。普通滑轨从起滑时刻发声，绝赞滑轨结尾在经典方案中叠加判定音和欢呼声。内置滑行音随滑行时长变化，本地 WAV 按原速播放。可按[文件名对照表](sfx/README.md)替换部分或全部音色。

- **音押偏移 A** 调整谱面和自动打击音相对音乐的时间。正值让谱面更晚，负值让谱面更早。听到音乐偏慢时先用自动演示试 +10 ms，再按 5 ms 微调。
- **目押偏移 B** 只移动手动判定中心。经常 LATE 时调大，经常 FAST 时调小。回放记录已经校正的动作时间，重新播放不重复套用 B。
- 两项默认均为 0 ms，范围为 −300 至 +300 ms。可直接输入数值或用旁边的加减按钮逐毫秒微调。先调 A 再调 B。设置对本机曲库全局生效，原始谱面和判定窗宽度保持不变。
- 设置自动写入项目根目录的 `player-settings.json`。设置面板底部显示保存状态，「保存并关闭」会等到写入成功后再关闭。面板下方的**恢复默认设置**会同时恢复音量、偏移和画面选项。宽屏自动在两侧展示曲目信息和成绩，按 F1 可用键位提示替换左栏。

## 游玩

- 音量滑条下方可将音乐和谱面调至 **0.50× 到 2.00×**，步长 0.05×。点击倍速数字恢复 1×。倍速会自动保存。音乐音高跟随倍速变化，Note 和 Touch 仍按设置的流速接近判定点。
- 底部 **−0.5s / +0.5s** 按谱面时间微调。手动练习后退时保留目标时刻及之前的输入，丢弃其后的输入。前进跳过的音符按未击打处理。
- 自动模式下按 **空格** 播放或暂停。点按 **← / →** 后退或前进 5 秒，长按以 3× 快退或快进，松手恢复原倍速和播放状态。手动模式保留空格作为中心触区。

- **F2** 选择 UTF-8 的 maidata.txt 或纯 Simai 文本。默认选择编号最大的非空难度，手动和回放模式用 **← →** 切换难度。可用自己有权使用的音频，放在谱面同目录，识别顺序见上方「曲库与配乐」。未找到时只有击打提示音，**M** 静音。
- **Enter** 开始、暂停、继续或结算后重玩，**Home** 从头开始，**.** 暂停并走 1/60 秒，**Esc** 退出全屏。切换模式会重置当前成绩，播放中切换会从头播放。自动和回放时点击或拖动底部时间轴可跳转。切换到其他窗口或最小化时继续播放和判定。手动模式失焦会释放所有按键，未打的音符会按规则判为 MISS。暂停保留当前位置，停止会归零并清空本轮成绩。底部上一首和下一首可连续切歌。命令行加 `--manual` 可直接进入手动模式。
- **F4** 在 replays 保存 JSON，**F3** 读取当前谱面同一难度、同一跳区模式的回放。中途保存仅包含此前的动作，续播到末尾时会维持最后一个输入状态。回放按动作重新判定，文件里的旧成绩仅供对比。
- 数字 1 在右上，顺时针至左上 8。粉色圆环到外圈白点时点按，长条按住至尾部到达。金色为同时押，橙色为 BREAK。触摸花瓣向内聚拢时点击对应区域，沿箭头跟随星形划动。滑条头和轨迹可分别计分。右侧负值为提前，正值为延后，达成率按全谱分母累计。

| 通道 | 从 1 到 8 的键位 | 用途 |
|---|---|---|
| K | 数字行 1 至 8 | 独立外键，只打 TAP、HOLD 和滑条头 |
| A | J K L ; A S D F | 外圈触区，也能打同编号外键音符 |
| B | U I O P Q W E R | 内圈触区 |
| C | 空格 | 中心 |
| D / E | Shift 加 A 排 / B 排 | 错开半格的触区 |

鼠标按住拖动即可划过触区，判定圆外的窄环代表 K。多指同时动作可用键盘或程序接口。单鼠标无法独立覆盖三支扇形滑条。桌面键鼠按浏览器事件到达时间处理，精确重现实验请用时间戳输入。

## 快速实验

在项目根目录打开 PowerShell 执行以下命令。命令行和算法接口只用标准库，新窗口依赖 websockets、Edge 和本地 OrbitChart 模块。保留 pygame-ce 供旧窗口和轻量取帧使用。

```powershell
.\.venv\Scripts\python.exe simulate.py --out replays\demo.json
.\.venv\Scripts\python.exe simulate.py --empty
.\.venv\Scripts\python.exe simulate.py --replay replays\demo.json
.\.venv\Scripts\python.exe agent_example.py --hz 120 --out replays\policy.json
.\.venv\Scripts\python.exe play.py --replay replays\policy.json
.\.venv\Scripts\python.exe -m unittest -v
```

三个入口都可在脚本名后追加谱面路径，再用 `--level 1` 指定难度。可用 `simulate.py --strict` 禁止跳区，或用 `--actions inputs.json` 输入按时间排序的完整状态，格式如 `[[800,["K1"]],[835,[]],[1300,["A8"]],[1340,[]]]`。时间为相对音轨起点的毫秒，可为负数。允许同一时刻先松再按。缺席于下一快照的键即松开。窗口默认允许跳区。

## 接模型

```python
from orbit.chart import read
from orbit.engine import Env
from orbit.zones import ACTIONS, fingers
from agent_example import policy

env = Env(read("charts/Pulse.txt", level=2), record=False)
obs = env.reset()
while not env.done:
    action = policy(obs)
    obs, reward, done, judgments = env.step(action, dt=1000 / 120)
print(env.achievement, env.counts)
```

- `ACTIONS` 的顺序为 A1…A8、B1…B8、C、D1…D8、E1…E8、K1…K8。41 位二值向量可用 `{z for z, bit in zip(ACTIONS, bits) if bit}` 转为动作。也可传 `fingers([(0,0,.05),(.30,-.74,.08)])` 的结果，用归一化圆盘上的多指坐标和可选半径生成触区并集。圆心为原点，向右、向下为正，触屏半径为 1。
- `step` 在当前时刻应用全部动作并维持 dt 毫秒，返回观测、达成率增量、终止标记、本步判定列表。稀疏奖励不额外惩罚空按。做拟人训练时建议另加手指数、移动距离、按压次数等约束，防止全区乱按。无窗口且不需要回放时用 record=False。该接口为普通 Python 四元组，未依赖 Gymnasium。
- `advance(t, held)` 先按上一状态积分至绝对时间 t，再替换按压集合。省略 held 会维持原状态，空集合表示全松。返回新判定。不要把相对步长当作绝对时间。结果包含音符 id、判定时刻、头部或终点偏差、长按覆盖率、基础分和额外分。MISS 没有输入偏差时为 None。
- 结构观测包含当前 ms、held、combo、achievement 和未来 1400 ms 内或仍活跃的 notes。每个对象包含类型、区域、相对头尾时间、头部判定索引、BREAK / EX、滑条分支 path、各分支游标 cursor、相对启动时间 start、目标 target 和建议经过时间 marks。竖线连接同一检查点的可选区。除 ms 外这些时间均为距离当前时刻的毫秒。可用 env.observe(horizon=800) 缩短视野。
- [agent_example.py](agent_example.py) 是读取上述提示的规则策略，未训练模型。纯视觉实验可在循环外创建 `from orbit.pixels import Pixels` 和 `camera = Pixels(256)`，循环内用 `camera.capture(env)` 取得 RGB 行优先字节，形状为 (256,256,3)。只向策略传图像，避免泄漏结构化谱面和真值。
- 读取 [MECHANICS.md](MECHANICS.md) 了解时间窗、源码位置、计分及近似项。MajdataPlay 来源只用于机制分析。OrbitChart 依赖固定在 `research/oc`（上游提交 `be39fdc`，12 个文件），随仓库一起分发，其中 `svg/` 子目录为 MIT 许可。

### 用播放器取视觉观测

视觉取帧和浏览器测试需要系统 Edge，可用 `.\.venv\Scripts\python.exe -m pip install playwright==1.66.0` 安装可选依赖。CanvasPixels 复用无头 Edge，返回同一套 OrbitChart 音符和特效的 RGB 字节，去掉控制栏和侧边成绩。传入 chart_path 可加载曲绘。使用 with 确保释放浏览器。取帧不推进 Env，重置后自动清除上次判定。旧 Pixels 仍用 pygame，两种画面不要混作同一种训练观测。

~~~python
from orbit.canvas_pixels import CanvasPixels
from orbit.chart import read
from orbit.engine import Env

path = "charts/Pulse.txt"
env = Env(read(path, level=2), record=False)
with CanvasPixels(256, chart_path=path) as camera:
    env.advance(800, {"K1"})
    env.advance(840)
    rgb = camera.capture(env)
    assert len(rgb) == 256 * 256 * 3
~~~

## 谱面范围

可读取 &title、&first、&inote_N、BPM、拍分、空格拍、同押、紧凑数字、普通 HOLD / TOUCH / TOUCH HOLD、BREAK / EX、无头轨迹、星号分支和常见串联。支持直线、圆弧、v、V、p、q、pp、qq、s、z、w 的分区路径。时长支持 [4:1]、[150#4:1]、[0.5##1.2] 等常用写法。窗口优先使用 OrbitChart 原始轨迹，找不到时才按检查点插值并提示。只实现 Simai 子集，无 Classic、特殊判定模组、地雷、扩展自定义轨迹、串联 w 或视频。解析错误会提示难度和格号。未对所有真实谱库做兼容验证。
