# 跨平台高频翻车错题本（Pitfalls）

> 版本：v0.1 | 更新：2026-12-09 | 用法：遇到同类翻车时，每次仅修改对应的**单一根因变量**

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
