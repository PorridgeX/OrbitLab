# 判定分析与实现边界

参考 [TeamMajdata/MajdataPlay 的固定提交](https://github.com/TeamMajdata/MajdataPlay/tree/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b)。本次是静态源码分析，未运行 Unity 原工程做逐帧差分，也没有测量街机硬件。文中的规则描述限于该版本的常规非 Classic 分支。下方链接可定位到原文件。Orbit Lab 的运行代码为独立 Python 实现。

## 从谱面到输入

[NoteLoader](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteLoader.cs#L319) 将同一时点的对象按类型分配，建立索引，给同刻 TOUCH 连接相邻区域。[SensorArea](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/IO/Base/Enums/SensorArea.cs) 枚举 33 个逻辑触区。A 与 B 同向，D 与 E 在相邻编号之间，C 居中。另有八个外键。输入有两种含义，按下事件可被消费，持续状态每次更新都能读取。长按和滑条需要持续状态，点按需要从松开到按下的边沿。

[NoteManager](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteControllers/NoteManager.cs#L304) 可按输入时间戳换算音乐时间，也能回退到当前帧。桌面还可选择将外键映射到 A 区。[TapDrop](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/TapDrop.cs#L311) 先检查窗口和队首，再尝试按钮和触区事件。Orbit Lab 按毫秒单调推进，每次完整输入求新增集合，K 和 A 分开，K 不自动代触摸，A 可以打同位外键音符。每个新边沿只分配给一个可用对象。同位竞争选择最早进入窗口者，和上游各类队列的调度顺序可能有差异。渲染帧率不会改变事先指定的动作时间。

上游移动触控会对位置做[圆形采样](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/IO/InputManager/MobileTouchPanelHelper.cs#L35)。鼠标和 Python 的 locate 优先按 OrbitChart sensors.js 的判定区多边形命中，中心两半合并为 C。区间空隙或没有该依赖时用极坐标扇区和半径阈值划分，A1 中轴在正上方顺时针 22.5°，D1 在正上方。单点只命中一个区，半径输入在中心与两圈各 16 点采样，多个手指取并集。几何边界属于实验模型，不能用于校准实机。

## 判定窗

[MajEnv](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Misc/Base/MajEnv.cs#L58) 定义 F = 1000/60 毫秒。[NoteDrop](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/NoteDrop.cs#L181) 定义普通窗口，[TouchDrop](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/TouchDrop.cs#L435) 单独处理过早。以下偏差为实际输入减目标时间。每行从左到右匹配第一个包含边界的上限，单位为毫秒。

| 对象 | CP | P2 | P3 | G1 | G2 | G3 | GOOD |
|---|---:|---:|---:|---:|---:|---:|---:|
| TAP 和 HOLD 头，取绝对值 | 1F | 2F | 50 | 4F | 5F | 100 | 150 |
| TOUCH 和 TOUCH HOLD 头，带符号 | −150 至 +150 | 175 | 200 | 13F | 14F | 250 | 300 |
| SLIDE 完成，取绝对值 | W/3 | 2W/3 | W | 21F | 25F | 29F | 完成但超出前述窗口 |

例如提前 120 ms 触发 TAP 得 GOOD，触发 TOUCH 得 CP。提前 160 ms 的按下不会被缓存，保持到目标也无法补打。过晚则记 MISS。普通 EX 的头在有效窗口内提升到 CP。P2、P3 汇总为 PERFECT，G1 至 G3 汇总为 GREAT，偏差正负另保存在 delta。

### 触摸组

[NoteLoader 的邻接关系](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteLoader.cs#L193) 和[分组过程](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteLoader.cs#L849) 指向连通分量。比如 B1、B2、B3 可以经 B2 相连，A1 与 A2 不直接相连。[TouchGroup](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/Misc/Notes/Touch/TouchGroup.cs) 的比例严格大于一半后，尚未触发的对象可继承组判定。三中二有效，二中一无效。本地以跨过阈值的那次判定补齐剩余对象，按稳定的输入顺序处理。混合 TOUCH HOLD 组的持续判定采用同组长按多数近似。

### 长按

[HoldDrop](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/HoldDrop.cs#L139) 和 [TouchHoldDrop](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/TouchHoldDrop.cs#L151) 分离头部与身体。普通 HOLD 忽略前 100 ms、后 200 ms，TOUCH HOLD 忽略前 250 ms、后 200 ms。有效区间为空时只看头。中段短暂掉触有约两帧容错，超过后回计整段。Orbit Lab 对相邻动作间隔做连续时间积分，覆盖率为 1 减累计有效松手时间除以中段长度。与逐帧累计相比，边界会存在差异。

[NoteLongDrop 的尾判定](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/NoteLongDrop.cs#L72) 将头和覆盖率组合。以下给出本地使用的对应关系。

| 覆盖率 | 头 CP | 头 P2 / P3 | 头 GREAT 或 GOOD | 头 MISS |
|---|---|---|---|---|
| 100% | CP | 不变 | G1 | GOOD |
| 67% 至不足 100% | P2 | 不变 | G1 | GOOD |
| 33% 至不足 67% | G2 | G1 | G1 | GOOD |
| 5% 至不足 33% | GOOD | GOOD | GOOD | GOOD |
| 不足 5% | GOOD | GOOD | GOOD | MISS |

### 滑条

[SlideArea](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/Misc/Notes/Slide/SlideArea.cs#L290) 跟踪区域是否曾亮起、之后是否熄灭。[SlideBase](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/SlideBase.cs#L292) 检查当前与下一检查点，中间点通常需要进入再离开，点亮下一点也能推进。终点只要进入。允许跳区时可预看下一点，无法靠单点点击对面直接完成长路径。多分支要全部完成。[SingleSlideBase](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/SingleSlideBase.cs#L141) 的独立滑条可从头时刻前 50 ms 开始检查。超时为轨迹末尾后 600 ms，最长未完成队列只剩一格时给迟 GOOD，否则 MISS。

[SlideDrop](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/SlideDrop.cs#L228) 和 [SlideTables](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/Utils/SlideTables.cs#L265) 给出目标位置。设轨迹启动时刻 S、持续时长 L、尾段比例 c，则目标 J = S + (1−c)L。末区提前进入，所以用 J 而非视觉末尾计算偏差。[时间窗](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/SlideBase.cs#L374) 取 W = 14F + min(cL/4, 22F)。窗口先判 PERFECT 再判 GREAT。1-5[4:2] 在 BPM 120、头时刻 0 时，S 为 500 ms，L 为 1000 ms，路径 A1 → B1 → C → B5 → A5，c 为 0.152，J 为 1348 ms。头部另算一个 TAP。

本地用旋转、镜像和路径组合生成分区，用竖线表示可选区。屏幕指示点和策略用的 marks 在各段内按检查点均分时间，中间分区不依此判早晚。V 折线、长串联、部分曲线的比例、可跳过规则及多路调度均有简化。无显式分段时长的连滑按检查点数分摊。旧版仍按检查点插值。

桌面播放器按轨迹时间连续移动星星头。轨迹箭头按 OrbitChart 的 `arrow_segments` 分组，自动播放使用 `judge_sequence` 和 `pad_enter_time` 确定各区间的起止时刻，在每个区间的时间中点整组清除箭头。首区从滑行启动算起，末区以滑行结束为边界。最后一组箭头消失后，星星头继续移动到终点。连滑接点按跨段的共用区间计算中点，Wi-Fi 取三路最晚到达的时刻作为各区间边界。手动和回放使用判定引擎各路已通过的检查点数。缺少几何数据的近似路径按相邻分区中心之间的中点划界。清除时机只影响显示，不改变判定窗。

### 星头旋转

[NoteLoader.UpdateStarRotateSpeed](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteLoader.cs#L1190-L1202) 在滑轨建立后覆盖 CreateStar 的初始转速。[TapDrop](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/TapDrop.cs#L234-L239) 按时间增量旋转。对普通滑轨，[ExtendSlideDrop](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteBehaviours/ExtendSlideDrop.cs#L102) 把可见箭头数加一作为长度 L。扇形 [Wi-Fi](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteLoader.cs#L1143-L1160) 用固定值 20。[同头多分支](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/NoteLoader.cs#L2439-L2447) 取谱面第一条关联滑轨。T 为整条轨迹滑行秒数，不含星头击打到出发之间的等待。

顺时针角速度约为 min(1080, 9.25697628 × L ÷ T) 度/秒。以 1-5 为例，滑行 1 秒约转 0.514 圈/秒，滑行 0.5 秒约转 1.029 圈/秒。流速设置只改变出现在屏幕上的时间，无须为快慢流速重新计算角速度。

Orbit Lab 在解析时为每个星头保存角速度，窗口和 CanvasPixels 在 View.prepare 后覆盖 spin。旧版 pygame 使用同一速度并翻转角度符号。角度沿用 OrbitChart 的判定时刻基准，部分复杂连滑接缝的箭头数量按 Classic 布局估算。这里处理的是向外接近判定线的星头，沿轨道移动的引导星仍跟随轨道切线。旋转不参与判定或回放指纹计算。

## 计分和训练建议

[ObjectCounter](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/ObjectCounter.cs#L1471) 的普通基础分依次为 TAP / TOUCH 500、两类 HOLD 1000、SLIDE 1500。完美类取 100%，GREAT 取 80%，GOOD 取 50%，MISS 为 0。BREAK 改用 2500 分分母，按上表 CP 至 MISS 顺序基础分为 2500、2500、2500、2000、1500、1250、1000、0，额外分为 100、75、50、40、40、40、30、0。本地达成率为 100 × 已得基础分 / 全谱基础分，加上已得额外分 / 全谱额外分。没有 BREAK 时附加项为零。

窗口中央读数可切换为连击数或达成率。[ObjectCounter.UpdateAccRate](https://github.com/TeamMajdata/MajdataPlay/blob/6d25b0b2f13987bea4e2ce6fc6172880ff687c4b/Assets/Scripts/Scenes/Game/ObjectCounter.cs#L656-L679) 的 `Achievement_101` 采用「全谱分母减已失分」，未判定的音符仍按满分计入：100 × (全谱基础分 − 已失基础分) / 全谱基础分 + (全谱额外分 − 已失额外分) / 全谱额外分。该读数在开局等于满判定上限，有 BREAK 时 101%，否则 100%，只在失分时下降，全部判定后与达成率相同。它对应 `Env.remaining`，经判定数据包的 `remaining` 字段送到播放器；和本地达成率一样，这里不采用 MajdataPlay 的向下取整。

先用固定回放验环境，再把动作换成策略输出。规则策略可直接读取 marks，适合测试数据链路。视觉训练时仅供给 CanvasPixels.capture 或旧版 Pixels.capture 的画面。比较步长时应区分两种实验，固定时间戳回放应该一致，重新采样策略的交互时机会随步长变化。本地测试覆盖解析、窗口边界、漏按、触区组、断触、滑条、分数、时间步长、窗口输入和离屏渲染。没有拿上游实测判定记录作标定。
