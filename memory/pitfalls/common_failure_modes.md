# 跨平台高频翻车错题本（Pitfalls）

> 版本：v0.3 | 更新：2026-12-16 | 用法：遇到同类翻车时，每次仅修改对应的**单一根因变量**

---

### 1. 写了 `speed ramp` / `fast paced fight`，成片却匀速慢吞吞或像在“摸鱼”
- **根因**：缺乏同一镜头内的速度参照物与反差起止点；模型只取了平均动作速率。
- **修法**：改用「低速蓄力动作 → 突进动词 → 0.6s 顿帧停顿 → 声场抽空（vacuum hush）」四拍对比写法；必要时把“起手蓄力”与“撞击爆发”拆成两个独立短镜硬切。

### 2. 打斗或挥砍时武器突然消失、断成两截或变成黏连色块
- **根因**：单镜同时写了多段挥舞（如“先左劈再回旋踢再飞身下砸”），且 4 步蒸馏/快采下模型无法追踪高速细长物体。
- **修法**：
  1. 单镜严格限制 **1 次单一轨迹挥砍**（明确起点、弧线方向、落点）；
  2. 显式强调武器形态锚定：`keeping the solid metal blade continuously visible and structurally intact from hilt to tip`；
  3. 仅依赖 `Ref2VA` 仍易丢武器时，把武器单独裁成干净局部参考图（`<Picture 3>`）绑进多图参考。

### 3. 角色五官/衣服在后半秒融化、变形或长出第三条手臂
- **根因**：5–7 秒内安排了超过 3 个大动作，或 `basic_scheduler` / 步数不足以收敛极端重叠姿态，或把正中大特写帧硬喂给双人全景。
- **修法**：删减次要手部修饰动作；在动作收尾留出 1 秒左右的 `settles into a firm stance` 缓冲收招；检查并剔除构图冲突的参考帧。

### 4. 双人打斗打着打着左右位置互换（跳轴）或融合成一个人
- **根因**：提示词未锁定左右方位与朝向，或参考图输入顺序与描述左右不一致。
- **修法**：在 H3 的 `retention_analysis` / `detailed_description`（或 Veo 的 `[Subject]`）首句写死：`Character A on screen-left facing right; Character B on screen-right facing left, maintaining clear spatial separation`。

### 5. 无台词动作镜中，角色突然自言自语张嘴乱动
- **根因**：提示词中出现了带引号的内心戏、感叹词、或写了 `shouts internally` / `grunts furiously` 被音频头误判为说话。
- **修法**：删除任何引号心理活动；改为客观面部动作（`clenches jaw tightly`, `narrows eyes`）；显式写明 `keeping lips firmly closed throughout with zero spoken dialogue`。

### 6. 在 MiniMax H3 / Veo 3.1 正文中堆砌 `worst quality, ugly, no blur, negative prompt:`
- **根因**：沿用了早期图生图（SD/SDXL）的负面词堆砌习惯；现代视频 DiT/LLM 文本编码器会重点注意并反而激活负面关键词，或把元标签当画面文字。
- **修法**：**严禁写入 SD 式负面词串**；改为正向描述期望画面，需要排除特定元素时仅在语义结尾用精准的客观排除短语（如 `strictly NO on-screen text or subtitles`、`a clean empty stone courtyard with zero bystanders`）。

### 7. 模仿写实国术近身拆招时，双人手臂粘连融合、手指畸形或招式糊成一团（2026-12-15）
- **根因**：直接照搬手绘动画的「5 秒一镜到底近身推手缠斗」塞进单条 AI 镜头，高频近身肢体重叠超出视频 DiT 空间解耦上限。
- **修法**：拆解为三类短镜硬切——①中全景保持双人 1–1.5 身位清晰间距建立站位；②极近特写只拍「单次手腕拨挡」或「单脚搓地转体」；③中景拍「单次借力卸飞落地」，绝不让四条手臂在同一镜内连续缠绕超过 1.5 秒。

### 8. 模仿国风水墨高燃打斗时，试图让 AI 单镜自动“极速多连切 + 黑白闪 + 极端广角畸变”导致断刀崩图（2026-12-15）
- **根因**：AI 无法在单次连续采样中同时稳定维持 0.25s 级多机位跳切、极端鱼眼肢体拉伸与细长兵器结构完整。
- **修法**：将高频闪切解耦为「单一轨迹挥砍弧光镜 + 独立微距木屑/火星破坏镜 + 独立 3 秒超慢升格碎刃定格镜」分别稳定生成，最后由本地剪辑/`ffmpeg` 完成 `0.25–0.4s` 踩点快切并插入 `1–2 帧` 高反差黑白冲击闪帧（Impact Frame）。

### 9. Q 版两头身潮玩打贴身肉搏时，小短手被 AI 拉成面条长臂或两个大头帽粘连融化（2026-12-15）
- **根因**：两头身潮玩手臂短于头帽半径，物理上无法完成拳脚接触；强写近身搏斗会迫使模型拉伸骨骼破坏比例。
- **修法**：彻底取消拳脚接触；改用「①武器延长力臂（双短剑/重锤保持 1.5–2 身位中心拼刀爆火星）」「②全身元素旋风/半屏宽刃剑气拖尾」「③正反打隔离的粘稠流体与射线远程对攻」。

### 10. 3D 兵器战大环绕镜头断枪弯曲，或同框塞入过多彩色特效与密集杂兵导致画面脏糊（2026-12-15）
- **根因**：AI 单镜难以维持 360° 剧烈环绕下细长武器的刚体几何，且 3 种以上高饱和特效叠加或 20+ 精细杂兵同框会超出像素细节预算。
- **修法**：单镜环绕角限 `30°–60°` 并选用粗短轮廓明确的兵器；全镜严控 **2 种高对比主色（一冷一暖）**；杂兵潮镜头前景只留 3–5 只清晰主体，后排以浅景深虚化 + 浓稠流体/碎屑飞溅自然遮挡。

### 11. 连续多段 5 秒 `Ref2VA` 硬拼时，每 5 秒动作瞬移重启卡顿、特效乱变且无嘴角色长出嘴巴（2026-12-15）
- **根因**：①`Ref2VA` 仅做语义参考而不像素级锁定上镜末帧，用它续接超 5 秒的同一招必然出现 1–2 秒呆滞重启、道具位置跳变；②每镜随意编造不同视觉特效母题导致视觉割裂；③写了 `angry / shouts` 却未英文强锁无嘴面屏。
- **修法**：①超 5 秒连续动作必须拆为 **10 秒双联无缝镜**：「前 5s (`124f`) `Ref2VA` 抽第 `122` 帧 (`continuity_extract`) ➔ 后 5s (`124f`) 切 **`FL2VA`（`ENABLE_FL2VA=1`，`first_image=前段第122帧`）**，提示词首句写明 `Continuing seamlessly at full momentum from the exact mid-motion pose of the first frame`，合片时裁去前段末 2 帧与后段首帧消除顿点」；②全集锁死 **2–3 种固定视觉特效母题**，禁临时造新特效；③无嘴角色每镜英文强锁 `completely smooth face screen with ONLY two vertical pill-shaped LED eyes, strictly NO mouth, NO lips, NO jaw`。

### 12. 角色多层帽饰/头饰解体悬浮动作后用纯 `fl2v` 盲落，导致整顶帽子下沉吞没整张脸；以及小惯性打斗误写全帽飞起显得夸张（2026-12-16）
- **根因**：①日常打斗突进也写了头饰/帽饰分层飞起再砸落，导致动作夸张；②将起飞悬浮状态的尾帧直接喂给纯 `fl2v`（无原画定妆图锚定脸与头饰的高度比例），模型按“向下掉落合体”指令用力过猛，导致帽饰一路下陷覆盖整张面部与电子眼。
- **修法（大小惯性分级 + 回落强制 `r2v` 定妆锁）**：
  1. **日常/短距打斗突进（小惯性）**：严禁整顶帽饰脱头飞起；仅允许顶部多层配饰保持附着于额头上缘，产生极轻微（约 1 厘米内）弹性微错缝微颤后瞬间回正；
  2. **大幅跃落/大滑铲/高压闪避等大惯性名场面**：才允许受控悬浮错层（全程禁止遮挡面部与耳罩），且**回落合体/反击段严禁单用无参考图的纯 `fl2v` 盲落**，必须切 **`r2v` 重新绑定主角原画定妆图（`<Picture 1>`）** 并在正反两段双写 `strictly seated high atop forehead hairline—strictly NEVER sinking low onto or covering the smooth faceplate, round earpods, or glowing LED eyes`。

### 13. `Ref2VA` 输入纯正面居中角色图时，写了“站在右三分之一”仍被强拉回画面正中或偏左（2026-12-16）
- **根因**：`Ref2VA` 强依赖 `<Picture 1>` 的构图先验（人物居中占画面 ~70%），单靠右侧方位词无法抗衡“人物居中+构图拉近切脚”的默认倾向。
- **修法**：
  1. **前景物理挡位占左半屏**：显式让大件虚化前景物或立柱从顶到底占满画面左半边（如 `left half of frame is physically occupied top-to-bottom by an out-of-focus dark steel cargo pillar`），从第 0 帧起在物理空间上把角色“挤”进右三分之一窗口；
  2. **广角缩放与地砖余量锁**：广角全身镜明确写 `scaled compactly to ~55% of frame height with at least 25% empty bare floor visible below both boots`，杜绝半身顶边切脚。

### 14. 发光透明容器变黄、纯冰蓝光束穿过暖色门体变红橙，以及 720p 粗图漏看的 2K 额头条纹伪影（2026-12-16）
- **根因**：①提示词前段写强暖橙反射光或琥珀高光，会将“深红透明玻璃容器”在 `fl2v` 后半程同化成黄色发光球；②纯冰蓝激光穿过带橙焰/暖灯的铁门时，火花描述不纯会把光束中途染成红橙；③4 格 720p 批跑缩略图看不出光滑面罩额头的细微纵向栅格重影，经 4× 超真 2K 后会被放大。
- **修法**：①深红透明容器镜头删除 `warm orange reflections`，写死 `neutral crisp contrast keeping deep ruby-crimson crystal glass transparent red throughout—never turning yellow`；②激光破门禁写 `fireball/explosive orange sparks`，写死方向（`from outer-right toward screen-left`）与纯冰蓝电弧火花；③真 2K 封装完成后，务必对核心人物近景与高能特效镜加抽真 2K 多帧对照图交 Flash 验收。
