# 爱情、情感与文戏表演节奏底座

> 版本：v0.1 | 更新：2026-12-09 | 来源：多平台情感文戏与视听语言基线沉淀

---

## 一、为什么文戏比打斗更容易“显假”？

AI 生成情感文戏最容易出现「面无表情像木头人」「眨眼/嘴型乱抽搐」「刚说完台词就秒切导致情绪没落下来」。破解核心在于：**把抽象情绪翻译成“视线轨迹 + 呼吸节律 + 景别光影递进 + 台词前后留白”**。

---

## 二、微表情三步递进法（3-Beat Micro-Acting）

在 5–8 秒单镜中，只安排 **1 次清晰的情绪拐点**，按以下三步串联，严禁情绪瞬间剧烈跳跃：

1. **第 1 拍 · 压抑与视线回避（0.0–1.5s）**
   - 动作：眼神先垂落或微偏离对方视线，指尖轻攥衣角/杯壁、肩颈微沉，做一次克制的深吸气。
   - 描写词：`lowers gaze hesitantly`, `fingers tighten subtly on her sleeve`, `draws a quiet restrained breath`。
2. **第 2 拍 · 抬眼对视与情绪松动（1.5–3.5s）**
   - 动作：视线缓缓抬起定格在对方眼睛上，嘴唇微启又轻抿（欲言又止），或呼吸带动轻微肩部起伏。
   - 描写词：`slowly lifts eyes to meet their gaze`, `lips part slightly as if about to speak then softly press together`, `subtle trembling in the lower lashes`。
3. **第 3 拍 · 眼底微光 / 情绪停留（3.5–5.5s+）**
   - 动作：**保留 2–4 秒充分的情绪定格与微反应余韵**，允许水光在眼眶聚拢或嘴角浮出极克制的苦笑/暖意，切忌刚有反应立刻硬切。
   - 描写词：`a faint sheen of tears gathers along the lower eyelid without spilling`, `holds a lingering quiet gaze for two full seconds`。

---

## 三、景别递进与心理光影锚点

- **景别推进法**：用极慢的推镜替代大幅晃动——`imperceptibly slow push-in from medium close-up to an intimate close-up`，配合 `shallow depth of field` 将背景虚化成柔和光斑（`creamy bokeh`），迫使模型把算力集中到眉眼微动。
- **冷暖/逆光情绪锚点**：
  - **暧昧/重逢**：`warm golden-hour rim light catching stray hairs`, `soft diffused key light wrapping the cheek`。
  - **误解/离别**：`cool blue window overcast side-light carving half the face in gentle shadow`。

---

## 四、台词气口、留白沉默与音乐牵引

情感爆发点往往不在说话时，而在**开口前与说完后的沉默**：

1. **气口与停顿留白**：台词前后留出 1–2 秒纯呼吸声或环境音（如雨声、时钟滴答、风吹树叶），提示词中显式写出停顿。
2. **无声情绪镜严禁开口**：非说话镜必须写明 `keeping lips softly closed throughout with zero spoken dialogue`，用眼神、呼吸与手部微动作传递情绪。
3. **配乐渐入**：在情绪抬眼的瞬间让 `non_diegetic_music` 从孤单的单音钢琴/大提琴缓慢推入，避免一开场就满编交响乐轰炸。

---

## 五、三平台语法适配与文戏拆解方法

| 平台 | 情感文戏首选策略 | 拆片方法（针对参考片） |
| :--- | :--- | :--- |
| **MiniMax H3** (`Ref2VA` / `I2VA`) | 用 `subject_definitions` + `retention_analysis` 锁死眉眼与发丝，台词严格放入 `<d>[Chinese] ...</d>` 并注明 `softly, with a slight vocal tremor`；非发言角色严禁分配 `(S1)` | 先跑 `analyze_video.py` 测出**每镜精确停留时长、切镜节拍与语音前后静音区间**；若原片仅有轻微微表情（光流值很低），建议截取 5–15 秒高光片段直接多模态看视频精析眼神与台词气口 |
| **Google Flow** (`Veo 3.1` / `Omni`) | 用 `[Cinematography]` 锁定浅景深慢推镜，在 `[Action]` 中按先后顺序列出微表情变化；台词后显式写 `pauses silently for two seconds as ambient rain continues` | 同上，可把 Omni 的 `[0-2s]`、`[2-5s]`、`[5-8s]` 直接对应三步微表情时间点 |
| **Seedance 2.5** | 可用分段描述精准安排眼神回避 → 抬眼 → 开口说话 → 收尾沉默的节奏 | 直接用时间段对齐实测切镜时长 |
