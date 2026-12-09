# 打斗变速、爆发加速与顿帧（Hit-stop）技法底座

> 版本：v0.1 | 更新：2026-12-09 | 来源：实拍诊断与多平台特性基线沉淀

---

## 一、为什么 AI 提示词写“speed ramp”经常失效？

模型对抽象剪辑术语（如单纯写 `speed ramp`、`epic dynamic fight`）容易输出全程均匀快放或糊成一团的残影。必须用**可观测的物理速度对比 + 摄影机配合 + 声场反差**来逼出真实变速感。

---

## 二、打斗变速四拍黄金模型（Beat Sheet）

在 5–7 秒单镜内，最多承载 **1 轮完整四拍交锋**，严禁堆砌 3 招以上：

1. **第 1 拍 · 蓄力定势（0.0–1.5s，低速压迫）**
   - 动作：沉肩压低重心、膝盖微屈、武器横握贴身、斗篷与发丝轻微滞后飘起。
   - 速度词：`measured deliberate wind-up`, `coiled tension`, `slowly shifts weight backward`。
2. **第 2 拍 · 爆发突进（1.5–2.8s，极速急加速）**
   - 动作：**只写起手位置到落点的单一干净弧线**（忌连环多刀），明确主体四肢与武器保持实体清晰度。
   - 速度词：`suddenly erupts forward in an explosive dash`, `lightning-fast single downward slash`, `crisp motion trail without losing blade geometry`。
3. **第 3 拍 · 碰撞顿帧 / 升格特写（2.8–3.8s，骤停滞空）**
   - 动作：碰撞接触点爆开一圈星火/气浪后，角色姿态瞬间冻结 0.5–0.8 秒（或进入 120fps 极端微慢动作），飞溅碎片悬停在半空。
   - 速度词：`brief 0.6-second impact freeze-frame (hit-stop) upon collision`, `suspended sparks and dust motes drifting in ultra-slow motion`。
4. **第 4 拍 · 卸力弹开回常速（3.8–5.0s，收招定格）**
   - 动作：受击方借力滑退落地划出两道尘烟，攻方落定收势、衣摆自然回垂，稳住结尾连戏帧。

---

## 三、音画抽空牵引法（最有效逼出变速的隐藏开关）

MiniMax H3 与 Veo 3.1 均为原生音画联合生成，**音频包络的骤停与爆发会反向强牵引画面产生速度对比**：

- **突进前**：`quiet tense inhale and crisp boot-scrape on stone`
- **爆发/撞击瞬间**：`sharp metallic whip-crack followed by a thunderous shockwave impact`
- **顿帧/慢放刹那（核心技巧）**：`audio abruptly drops into a sudden vacuum hush with a muffled sub-bass heartbeat for half a second`
- **弹开恢复**：`shattering debris and sharp wind-rush snap back to normal speed`

---

## 四、三平台语法适配与单镜拆镜原则

| 平台 | 变速表达首选写法 | 最易踩坑点与对策 |
| :--- | :--- | :--- |
| **MiniMax H3** (`Ref2VA` / `FL2VA`) | 用四拍物理动词衔接 + `overall_soundscape` 同步写 `abrupt vacuum hush`；跨招式建议用 `FL2VA` 首尾帧硬对齐起止势 | 7s/175f 最多 1 轮交锋；4 步 Turbo LoRA 对高频多段旋转极易崩手脚，**复杂三连击必须拆成 2–3 条 5s 短镜硬切** |
| **Google Flow** (`Veo 3.1` / `Omni`) | 在单一流畅动作句中用时间推进连词（`starts in a coiled slow crouch, then snaps instantaneously into..., freezing momentarily at impact`）+ `SFX:` 声场反差 | 避免空泛写 `fast chaotic fight`；复杂变招优先用 Flow「首尾帧」定死起手图与撞击结束图 |
| **Seedance 2.5** | 可用结构化多时段 `TIMELINE:`（例如 `0-1.5s` 蓄力、`1.5-2.5s` 爆发、`2.5-3.5s` 顿帧特写）精准卡节奏 | 每段只放 1 个核心物理变化，防止时间段塞太满导致动作被跳过 |

---

## 五、两条实战兜底原则（不要硬靠提示词死磕）

1. **双镜拆拍优于单镜硬塞**：把「蓄力起手 → 爆发冲刺」放在 Mirror/Shot A，把「极近距离撞击顿帧 → 震退拉远」放在 Shot B（用 Shot A 末帧或精修撞击图作首帧），成片率翻倍且天然自带电影剪辑张力。
2. **后期 `ffmpeg` 曲线变速补刀**：AI 原生视频帧率平稳时，保留清晰的物理起手与撞击帧，后期在本地用 `ffmpeg` 对冲刺中段做 `2.0x` 抽帧加速 + 碰撞帧定格 `0.25s`（`tpad` 或帧重复），比反复抽卡重生成省 80% 算力。
