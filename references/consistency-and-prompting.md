# 跨镜头角色一致性导演法则与 MiniMax-H3 提示词规范

本参考手册用于确保多镜头、多幕、含形态进化与新道具登场的长剧情短片在 MiniMax-H3 中实现 **100% 人物/配饰/场景连戏不走样**。

---

## 一、锚点资产制备与防污染铁律

### 1. 主角基准定妆图（`<Picture 1>` / `<Picture 2>`）
- **去字去多视角**：用户提供的三视图常带有 `FRONT / SIDE / BACK` 底部文字和三个角度并排。必须先无损裁出**单人正面完整全身图**（留适当干净纯色边距，零文字零水印），否则 `Ref2VA` 会在视频里凭空刷出多个分身或漂浮乱码英文字母。
- **材质与风格显式声明**：在提示词中用简洁精准的视觉词锚定画风与材质（例如 3D 盲盒哑光漆面、光泽食物材质、赛璐璐手绘、写实电影等），保证不同镜头之间光影风格统一。

### 2. 角色新形态 / 进化 / 换装 / 战损锁定
- **绝不靠纯文字硬编新形态**：当剧情出现“绝境进化 / 换装 / 铠甲升级”时，若只给旧形态图 + 文字描述新形态，H3 极易在相邻镜头里把新形态画成完全不同的脸或弄丢原有标志配饰。
- **标准做法**：
  1. 使用图像生成/局部编辑工具以**原角色单人正面图**为底图做**局部定点编辑**（明文要求像素级保留五官风格、脸框、比例、固定随身配饰与纯色背景，仅替换需要进化的部位，如头饰、发光纹路、眼神/眉毛）；
  2. 用智能体的**图像查看工具**肉眼逐项验收（包括眉毛、眼睛、小配饰、材质）无误后保存为 `charA_evolved_ref.png`；
  3. 变身过程镜头同时传 `charA_before_anchor.png`（起点）+ `charA_evolved_ref.png`（终点），使过渡严丝合缝；变身完成后的全部镜头均直接传 `charA_evolved_ref.png`。

### 3. 场景锚点与道具锚点的“防污染”两条死线
实战中反复验证出的两大高频穿帮源及根治法：

| 穿帮现象 | 根本原因 | 根治做法 |
| :--- | :--- | :--- |
| **新形态角色在镜头末尾突然变回旧形态** | 传入的历史场景图（如第 1/2 幕截取的大场景锚点）里包含了**旧形态角色**，采样后期被参考注意力拉回旧造型 | 角色进化/换装后，**立刻淘汰含旧形态角色的历史场景图**；改用仅含新形态或不含角色的干净场景图 |
| **双人全景对峙正中央凭空冒出“背景巨人/法相虚影”** | 把“单人正中大特写帧”（如主角站画面正中举武器）直接传给“双人左右对称全景镜”，模型试图把参考图原位保留在中心 | **武器/道具只裁取纯局部特写图**（不含人物全身居中构图），或直接从已通过的双人对称镜头中截取双人连戏帧作下一镜起点 |

### 4. 纯远景空镜与近景主角分流
- **纯高空俯拍 / 宏大世界观空镜（无主角近景正脸）**：不要把两位主角的大头正面肖像硬塞给 `Ref2VA`（会导致大头肖像半透明糊在远景正中央）。改用 **`FL2VA`（文生/首尾帧音视频 + 8 步 `v1.0` Turbo LoRA）** 生成纯宏大空镜（对应脚本中的 `submit_fl2v()`），或仅传纯场景参考图。
- **中景 / 近景 / 动作交互 / 特写**：全部使用 **`Ref2VA` + 4 步 `v0.1` Turbo LoRA + `simple` 调度器**（对应 `submit_r2v()`）。

---

## 二、180° 轴线与连戏调度

1. **锁定左右站位与朝向**：整部打斗/对话短片固定 `角色 A 始终居左朝右、角色 B 始终居右朝左`，在每一镜的 `retention_analysis` 与 `detailed_description` 中显式写出位置与朝向，防止观众跳轴迷失。
2. **滚雪球式连戏帧**：
   - 第 N 镜结尾若有重要状态变化（战损沾污、护盾碎裂、武器出鞘、碰撞强光定格），验收通过后立即用 `extract_continuity_frame()` 抽该镜末尾帧（如 `n = total_frames - 4`）存为下镜的 `<Picture 1>` 或 `<Picture 3>`；
   - 这样相邻两镜之间的光影、地面伤痕、服装污渍与站位可以实现影院级无缝硬切。

---

## 三、MiniMax-H3 六段式全参考英文通用模板

MiniMax-H3 全参考模式严格要求 **6 个英文顶层段落** 按固定顺序排列；仅 `<d>[Chinese] 精确台词</d>` 内部与白名单可见文字保留中文，其余全部使用英文（避免混杂中英导致理解漂移）。

```text
subject_definitions:
<Subject 1> is [Character A name/role] from <Picture 1>, [concise invariant visual traits: art style, body proportions, signature colors, headgear/hair, fixed accessories, clothing/armor].
<Subject 2> is [Character B name/role] from <Picture 2>, [concise invariant visual traits; explicitly forbid reverted traits if evolved, e.g., strictly NO old-form trait].
<Subject 3> is [the recurring environment / weapon / continuity state] established in <Picture 3>, [key landmarks, lighting, mood].

summary:
[reference generation] One concise paragraph stating the exact narrative beat connecting <Subject 1>, <Subject 2>, and <Subject 3> from start to end of the clip.

retention_analysis:
<Subject 1>: fully_preserved — Positioned on the left facing right; preserve 100% of appearance from <Picture 1>. [State if lips remain completely closed when silent or during voiceover.]
<Subject 2>: fully_preserved — Positioned on the right facing left; preserve 100% of appearance from <Picture 2>. [State vocal/non-vocal status.]
<Subject 3>: fully_preserved — Preserve the consistent lighting, architectural scale, atmosphere, and rendering medium established by <Picture 3>.

detailed_description:
[1-2 sentences establishing global visual style, rendering medium, texture shaders, and cinematic lighting.]
[Shot 1] [Initial framing, camera movement, subject positions.] <Subject 1> (S1) [observable expression/action] and speaks in a [vocal timbre/emotion] voice: <d>[Chinese] 精确台词原文。</d> [Chronological physical actions, visual effects, reactions, and ending beat/freeze-frame matching the clip duration.] [If no speech or off-screen voiceover: explicitly state on-screen characters' mouths remain completely closed.] [If final title will be overlaid in 2K post: explicitly state strictly NO on-screen text, letters, logos, or subtitles.]

overall_soundscape:
One continuous paragraph of 1-4 English sentences describing ambience, physical action foley, impact/energy SFX, and silence/cutoff timing. Do not repeat spoken dialogue here.

non_diegetic_music:
1-3 English sentences describing instrumentation, tempo, dynamic build, and climax hit or abrupt silence. Write N/A if no BGM is wanted.
```

### 关键书写纪律
1. **发言人 ID 绑定**：仅为真正发声的角色分配 `(S1)`、`(S2)`；沉默角色不分配 ID，并明确写 `keeping his/her lips completely closed`。
2. **画外音旁白**：必须写 `speaks in an off-screen voiceover: <d>[Chinese] 精确旁白。</d>`，且紧接其后声明画面内所有人物嘴巴完全闭合不动。
3. **无台词纯动作镜**：不要写人物内心独白或带引号的心理话语，避免 H3 把心理描写误读成开口说话；在 `overall_soundscape` 结尾补一句 `and zero speech`。
4. **动作密度匹配时长**：7–8 秒内最多安排 **1 个核心起手动作 + 1 个高潮结果 + 1 个反应/定格**，切勿塞进 4～5 个复杂动作导致跳帧或变形。
5. **中英文文字清晰零重影铁律（片尾字幕 + 场景实体立牌）**：
   - **片尾/标题字幕**：提示词一律声明 `strictly NO on-screen text or subtitles`，留出干净暗幕/构图空间，交由真 2K 后期脚本用 **思源宋体加粗** 矢量叠加。
   - **场景内品牌展示牌 / 实体立牌 / 商品标牌**：严禁依赖 AI 原生在 720p 画面上直接生字（即便拼写正确，经 4× 超分后也易把灰边抗锯齿放大成镂空重影或杂乱涂鸦）。标准做法是提示词声明 `a completely blank, solid clean matte-white rectangular tabletop display plaque with strictly NO text, NO letters, NO logos`；待超分至 **真 2K（`2560×1440`）** 后，使用 `scripts/overlay_tracked_plaque_2k.py` 对立牌四边做逐帧平滑跟踪与恒定物理宽高比 `AR` 拟合，覆写自带受光渐变、3D 圆角倒角微高光与底部软投影的哑光立牌，并居中印制真 2K 矢量粗体字（如 `Poppins-Bold.ttf`），彻底实现商业印刷级零重影清晰度。
6. **官方真实周边 / 商品三图联参替换法**：
   - 用户提供实物三视图或工程刀模制版图时，严禁直接整张喂入：毛绒三视图须无损裁出纯白底单正面；带刀模红线/棋盘网格/质检表格的亚克力制版图须先提取单正面并用图像编辑工具清除辅助线与网格，生成纯白底透明材质成品定妆图；随后分绑 `<Picture 1>`（主角）、`<Picture 2>`（商品 A 道具）、`<Picture 3>`（商品 B 道具）三图联参喂给 `Ref2VA`，可实现 1:1 像素级实物周边还原。
