# 打斗变速、爆发加速与顿帧（Hit-stop）技法底座

> 版本：v0.2 | 更新：2026-12-15 | 来源：实拍诊断 + 标杆打斗参考片量化拆解增量沉淀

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

1. **双镜拆拍优于单镜硬塞**：把「蓄力起手 → 爆发冲刺」放在 Shot A，把「极近距离撞击顿帧 → 震退拉远」放在 Shot B（用 Shot A 末帧或精修撞击图作首帧），成片率翻倍且天然自带电影剪辑张力。
2. **后期 `ffmpeg` 曲线变速补刀**：AI 原生视频帧率平稳时，保留清晰的物理起手与撞击帧，后期在本地用 `ffmpeg` 对冲刺中段做 `2.0x` 抽帧加速 + 碰撞帧定格 `0.25s`（`tpad` 或帧重复），比反复抽卡重生成省 80% 算力。

---

## 六、参考片量化拆解沉淀的三种进阶变速范式（2026-12-15）

> 详细流派画风、优缺点与适用场景见 `patterns/combat_style_archetypes.md` 与 `patterns/combat_3d_toy_and_vfx.md`。

1. **写实近身格斗「寸劲波峰 + 局部微观锚点」变速法**：
   - 不靠大段慢放，而是以 `1.4–2.0s` 节奏在「中低速粘手试探（光流 ~2–4）」与「0.2–0.5s 寸劲抖爆发（光流 8–12）」间频繁切换，穿插 `0.3–0.8s` 的**脚部搓地/手腕缠丝/抛接小物特写**制造节奏顿挫，并用高空俯拍或斜线分屏提供 `1.0–2.0s` 喘息定格。
2. **高武超能爆发「高能连爆 ➔ 断崖超慢升格 + 视静音爆」绝杀法**：
   - 连续 1.5–2.0s 的高频爆发斩击集群（光流 12–15）后，**垂直断崖跌入 3.0–4.0s 极慢升格定格**（光流骤降 >90% 至 `~0.88`，仅留碎刃、火星与发丝极缓漂移）；
   - **反向声场开关（视静音爆）**：除了经典的「顿帧抽空静音（vacuum hush）」，终结技长升格也可用「画面极慢近乎冻结 + 鼓点/重低音持续轰鸣推升」制造史诗压迫感；
   - **后期冲击闪帧补刀**：极速斩击交锋前后的 `1–2 帧纯黑白高反差冲击帧（Impact Frame）` 严禁硬靠 AI 单镜抽卡，直接由后期剪辑/`ffmpeg` 抽取碰撞帧做高反差二值化插入，稳出作画级打击感。
3. **3D 潮玩「连珠炮短打 + 0.5s 呆滞定格」与「流体大招蓄力顿帧」范式**：
   - **潮玩喜剧/团战节奏**：以 `0.5–0.8s` 短镜高频交替「旋风/宽剑气爆发 ➔ 玩具翻滚弹飞 ➔ `0.5–1.0s` 静态眼神/分屏吐槽顿点」，兼顾高燃与密集笑点；
   - **3D 粘稠流体与重锤砸地节拍**：出招前先给 **`0.33–0.75s` 清晰蓄力定格**（音频压低/抽空），砸地或开火刹那同步爆出 `0.3s` 中心强光 + 高响度音效峰值，再切 `1.0s` 高光浓稠液花飞溅，爽感清脆不晕眼；
   - **兵器拼刀一击即退节拍**：`0.8–1.2s` 兵器交点爆火星 ➔ 立刻滑步/腾空拉距换镜重置站位，严禁原地站桩连砍。
