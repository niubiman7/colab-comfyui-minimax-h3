# Colab + ComfyUI + MiniMax-H3 自动化 AI 视频制片技能 (`colab-comfyui-minimax-h3`)

![Version](https://img.shields.io/badge/Version-v2.2.0-brightgreen.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Agent Skills](https://img.shields.io/badge/Agent_Skills-Compatible-blue.svg)
![Model](https://img.shields.io/badge/Model-MiniMax--H3-orange.svg)
![GPU](https://img.shields.io/badge/GPU-Colab_L4_%2F_A100-purple.svg)

> **一句话简介**：面向 **AI 编程智能体（Agent Skills）** 与云端 GPU 的全题材低额度 2K 音视频制片流水线：内置**本地 0 GPU 参考视频量化拆解引擎 + 分层外挂导演技法记忆库**（同步赋能 MiniMax-H3 / Google Flow / Seedance）、云端声明式批跑引擎、鉴权高速文件桥、轻量子智能体质检与 GPU 真 2K 超分。
>
> *A low-quota, end-to-end Agent Skill for automated AI audio-video production on Google Colab / cloud GPUs — featuring a zero-GPU local reference video analyzer (cut/optical-flow speed-ramp/audio vacuum detection), a tiered external director memory bank (reusable across MiniMax-H3, Google Flow, and Seedance), declarative cloud batch production, token-authenticated file bridge, and real 2K upscaling.*

### 装好后怎么用（30 秒上手）

1. 按下方「快速安装指南」克隆本仓库到你的智能体技能目录，并在全局 `mcp_config.json` 配置 `colab-mcp`；
2. 准备好角色参考图（建议无字单人正视图 / 三视图）；
3. 三种启动模式按需搭配：
   - **拆片进化模式（v2.0 新增）**：投喂任意高光参考视频（打斗变速 / 爱情情感文戏 / 运镜转场），使用 [examples/prompt_c_study_ref.example.md](./examples/prompt_c_study_ref.example.md) 单开对话跑本地量化并增量沉淀规则至 `memory/`；
   - **多集低额度批跑模式（推荐，单集额度消耗直降 75%–90%）**：使用 [examples/prompt_a_bootstrap.example.md](./examples/prompt_a_bootstrap.example.md) 独立装机落盘 `colab_state.json`，再为每集新开对话使用 [examples/prompt_b_produce.example.md](./examples/prompt_b_produce.example.md) 按需查记忆库出分镜并云端批跑；
   - **单短片快速模式**：直接对 AI 智能体发送指令：
     > “帮我连接 Colab L4 部署 MiniMax-H3，用参考图制作一段 2K 宣传短片并回传”

---

## 核心亮点

- **本地参考视频量化拆解 + 全题材导演记忆库（v2.0 新增）**：内置零 GPU 依赖的 [scripts/analyze_video.py](./scripts/analyze_video.py)（基于 `OpenCV` + `ffmpeg`，普通轻薄本 2–10 秒跑完），精准算出硬切点、光流爆发峰/顿帧谷与音频静音抽空，输出 `motion_curve.png` + `keyframe_strip.jpg` 供 AI 提炼规则并增量存入 `memory/`（覆盖打斗变速、爱情情感文戏、运镜光影与错题本，采用 `SHA256` 去重防重复解析）。
- **单一真相源 · 跨平台协同（v2.0 新增）**：记忆库与短语词典同时内置 **MiniMax H3 / Google Flow (Veo 3.1 & Omni) / Seedance 2.5** 原生合规写法，联动提示词技能后，喂一次参考片即可全平台共用审美与避坑经验。
- **低额度云端批跑引擎（v1.1+）**：通过声明式 `shots.json` + [scripts/batch_produce.py](./scripts/batch_produce.py) 在云端后台无人值守跑完全集分镜、自动抽连戏帧并拼成 1 张清晰总览质检图（默认 `<= 700 KB`，单格 480px），配合一次性轻量子智能体审图与 `--only` 精准重拍，将单集 6 镜 30s 成片的大模型交互从 ~80+ 次压至约 15–20 轮（高推理仅 2–3 轮，单集额度消耗直降 75%–90%）。
- **三段式会话解耦（v2.0）**：拆片学习（模板 C）、独立装机（模板 A）与单集批跑（模板 B）彻底解耦，确保拆片大图、60 GiB 装机日志与历史高清图均不污染日常拍片上下文。
- **硬件显存自适配三档模型（v2.2 升级）**：支持 `H3_PROFILE=auto` 按 GPU 显存自动分档——**L4（`< 35 GiB`）** 走 `l4` 兼容低配档；**A100-40G（`35–70 GiB`）** 自动启用专属 **`a100_40g` 黄金高配速跑档**（`pruned_int8_convrot` DiT 常驻 HBM2 零 offload + 原生 INT8 `qwen3vl_32b_int8_convrot` + 无量化 `video_vae_fp16`，实测 124f 热缓存仅 `~85–100s`）；**A100-80G（`≥ 70 GiB`）** 自动启用 **`a100_hq` 满血 BF16 档**（无量化 `pruned_bf16` DiT + 原生 INT8 32B + `video_vae_fp16`）；在 A100-80G 上手动指定 `H3_PROFILE=l4` 时还会自动追加 `--highvram` 实现全模型常驻显存极速跑。
- **0 本机宽带消耗一键部署**：云端机房直连 HuggingFace（`HF_XET_HIGH_PERFORMANCE=1`），约 2.5–3.5 分钟完成 ComfyUI、MiniMax-H3 与 `realesr-general-x4v3` 2K 超分引擎部署，拒绝占用个人网盘。
- **鉴权高速双向传输桥**：内置基于 `gradio.live` + FastAPI 的高速传输桥（`0.6–4.6 MB/s`），默认生成随机 `X-Bridge-Token` 鉴权并强制 `WORK_ROOT` 路径沙箱防穿越。
- **跨镜头 100% 连戏与真 2K 零乱码交付**：固化三视图无字裁切、局部定点换装、180° 轴线锁定、FP16 `realesr-general-x4v3` 真 2K 超分（L4 实测 `5.4 fps`）、思源宋体加粗字幕与 **OpenCV Sobel 逐帧平滑跟踪矢量立牌贴印**。

---

## 为什么这样设计？（v2.0 架构哲学、核心作用与 Token 成本账本）

### 1. 解决什么核心问题？
- **大模型直接看视频抓不准毫秒级变速**：直接提问很难定量识别“第 `1.85s` 骤然加速、第 `2.50s` 停顿 `0.6s` 顿帧且声场抽空”。先用本地 `OpenCV` + `ffmpeg` 算出双轨曲线与事件关键帧，再交由 AI 提炼规则，把“玄学感觉”拆成可复现的物理四拍与声音反差。
- **抽象词在视频模型中无效**：单纯写 `speed ramp` 往往产出匀速模糊画面；`memory/` 将其拆解为“低速蓄力 → 单一轨迹急加速 → 顿帧/升格悬停 → `sudden vacuum hush` 声场牵引 → 合理拆双镜/后期 `ffmpeg` 补刀”的可执行范式，并针对 **爱情/情感文戏** 沉淀了“微表情三步递进 + 景别/光影 + 台词留白”专项卡片。

### 2. 为什么坚持三大架构取舍？
- **为什么不把 40–60 GiB H3 模型塞进 Google Drive？**：免费网盘装不下几十 GiB 权重，FUSE 挂载读取慢且易断连；坚持云端直拉 HuggingFace（0 本机/网盘占用），只把几十 KB 的纯文本导演记忆库留在本地与 GitHub/技能同步包中。
- **为什么拆片用独立轻量脚本（0 GPU 要求）？**：`analyze_video.py` 不在本地跑任何神经网络，仅将视频缩放至 `320px` 在 CPU 上计算光流和音频 RMS，普通轻薄办公本（~200–400 MB 内存）2–10 秒即可出图；大文件 `.mp4` 留在本地被 `.gitignore` 屏蔽，不进云端同步包。
- **为什么做分层索引而不是单一大文档？**：如果每次写词都把几十个视频规律全塞进上下文，Token 费和注意力分散会立刻爆炸。`memory/index.json` 仅 ~2 KB，每次写分镜只读索引 + 命中的 1–2 张卡片，越学越强但开销恒定。

### 3. 上下文与 Token 开销实测透明账本
- **日常非视频或简单镜头**：`+0 Token`（不读取任何记忆库文件）。
- **日常拍片写打斗/情感分镜（读 `index.json` + 1–2 张卡片）**：增量仅约 **2,000–3,500 Token（全程 0 图片、0 脚本源码进上下文）**；只要帮你少重拍 1 条崩坏镜头，省下的对话轮次与 GPU 算力远高于查阅成本。
- **低频拆片学习新参考视频（独立开模板 C）**：仅看 2 张浓缩图（`motion_curve.png` + `keyframe_strip.jpg`）与 `metrics.json`，比逐帧塞原图省 **80%+ 视觉 Token**，且拆完关闭会话即清空，**绝不污染后续拍片对话**。

---

## 端到端三段式流水线

```text
[会话 0（可选）：独立拆片学习 — 模板 C，仅需拆片时开启]
  参考视频 (.mp4) -> scripts/analyze_video.py（0 GPU，数秒出双轨曲线+关键帧条）
                 -> AI 精析提炼规律 -> 增量写入 memory/（patterns / pitfalls / snippets）
                 │
                 ▼  (纯文本轻量经验跨会话复用，拆片大图不进拍片会话)
[会话 A：独立装机 — 模板 A（轻量/标准档）]
  1. Colab MCP 建桥 & L4/A100 核验
  2. scripts/colab_bootstrap.py 云端后台装机（直拉 HuggingFace）+ 鉴权文件桥
  3. 上传无字单人正视锚点图 -> 落盘本地 colab_state.json
                 │
                 ▼  (一次装机，多集复用)
[会话 B：单集开拍 — 模板 B（高推理检索记忆写 shots.json -> 切轻量档批跑交付）]
  4. GET /x/health 探活 -> 按需读 memory/index.json + 1~2 张卡片 -> 输出 shots.json
  5. scripts/batch_produce.py 云端无人值守批跑（含自动连戏抽帧 + 体积/音量体检）
  6. 下载单张总览图 (<=700 KB) -> 一次性轻量子智能体 5 项清单质检（FAIL 用 --only 重拍并沉淀错题）
  7. /free 清显存 -> scripts/upscale_2k_master.py 真 2K 超分 + -16 LUFS 合体
      └─ (可选) scripts/overlay_tracked_plaque_2k.py 逐帧跟踪清晰立牌贴印
  8. X-Bridge-Token 校验回传本机 -> runtime.unassign() 释放算力
```

---

## 云端 GPU 实测选型矩阵

| GPU 型号 | 显存 / 系统内存 | 原生 `bf16` | MiniMax-H3 `Ref2VA` (`1280×736`, 4 步) | `realesr-general-x4v3` 真 2K 超分 | 推荐用途 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **NVIDIA L4** | `23 GiB` / `52 GiB` | ✅ | **日常性价比主力（自动走 `H3_PROFILE=l4` 兼容档）**：`pruned_int8_convrot` + `nvfp4_awq` + `vae_int8`；5s≈3.5分、7s≈6分（峰值 22.2 GiB，零 OOM） | **`5.3–5.6 fps`**（占 1.5 GiB） | 日常性价比主力 |
| **NVIDIA A100-40G** | `40 GiB` / `83 GiB` | ✅ | **40G 黄金高配速跑档（自动走 `H3_PROFILE=a100_40g`）**：`pruned_int8_convrot` DiT（常驻 HBM2 零 offload）+ `qwen3vl_32b_int8_convrot`（原生 INT8）+ `video_vae_fp16`（消色带）；实测峰值 ~36.9/40 GiB、热缓存 124f 仅 **85–100s（~1.5 分/镜）** | **`10–12+ fps`**（`batch_size=8`） | 40G 兼顾速度与控场首选 |
| **NVIDIA A100-80G** | `80 GiB` / `167 GiB` | ✅ | **画质满血首选（自动走 `H3_PROFILE=a100_hq` 高配档）**：`pruned_bf16` + `qwen3vl_32b_int8_convrot` + `video_vae_fp16`；若显式设 `H3_PROFILE=l4` 则自动加 `--highvram` 极速跑（124f `r2v` 实测 ~1.5 分） | **`10–12+ fps`**（`batch_size=4~8`） | 80G 满血画质/连拍首选 |
| **Tesla T4** | `15 GiB` / `50 GiB` | ❌ | **禁止跑 H3**（无硬件 `bf16`，强开 `fp16` 会全屏 NaN，`fp32` 会 OOM） | **`5.0–6.2 fps`**（占 1.0 GiB） | 设 `SKIP_H3_MODELS=1` 专跑 2K 超分 |

---

## 快速安装指南

### 第一步：安装 Skill 到你的 AI 智能体

将本仓库克隆（或下载解压）到对应智能体的全局或项目技能目录（文件夹名为 `colab-comfyui-minimax-h3`）：

| 智能体客户端 | 全局技能目录路径 |
| :--- | :--- |
| **Antigravity** | `~/.gemini/config/skills/colab-comfyui-minimax-h3` *(Windows: `%USERPROFILE%\.gemini\config\skills\colab-comfyui-minimax-h3`)* |
| **Claude Code** | `~/.claude/skills/colab-comfyui-minimax-h3` |
| **Cursor** | `~/.cursor/skills/colab-comfyui-minimax-h3` |
| **Codex** | `~/.codex/skills/colab-comfyui-minimax-h3` |
| **Gemini CLI** | `~/.gemini/skills/colab-comfyui-minimax-h3` |

示例（macOS / Linux）：

```bash
git clone https://github.com/niubiman7/colab-comfyui-minimax-h3.git ~/.gemini/config/skills/colab-comfyui-minimax-h3
```

Windows (PowerShell)：

```powershell
git clone https://github.com/niubiman7/colab-comfyui-minimax-h3.git "$env:USERPROFILE\.gemini\config\skills\colab-comfyui-minimax-h3"
```

### 第二步：安装并配置 `colab-mcp`（用于操控 Google Colab）

前置依赖：`git`、`uv`（[安装指南](https://docs.astral.sh/uv/getting-started/installation/)）以及已登录 Google 账号的 Chrome 浏览器。

```bash
uv tool install git+https://github.com/googlecolab/colab-mcp
```

参考 [examples/mcp_config.example.json](./examples/mcp_config.example.json) 将 `colab-mcp` 添加到你智能体的**全局** `mcp_config.json`（或 `.mcp.json`）：
> **注意**：不要把 `colab-mcp` 嵌套在带长命名空间前缀的插件级 `mcp_config.json` 中，否则拼接后的工具名可能超过 64 字符上限而被客户端隐藏。

- **Windows**：将模板中的 `<YOUR_USERNAME>` 替换为你的系统用户名（如已把 Chrome 安装在默认路径，模板内的启动命令会自动注入 Chrome PATH；若需指定特定 Chrome Profile，详见 [references/troubleshooting.md](./references/troubleshooting.md)）。
- **macOS / Linux**：直接使用 `uvx` 或 `~/.local/share/uv/tools/colab-mcp/bin/colab-mcp` 作为 `command`，无需 `args` 引导脚本：
  ```json
  {
    "mcpServers": {
      "colab-mcp": {
        "command": "/Users/<YOUR_USERNAME>/.local/share/uv/tools/colab-mcp/bin/colab-mcp",
        "args": []
      }
    }
  }
  ```

---

## 仓库目录结构

```text
colab-comfyui-minimax-h3/
├── SKILL.md                               # 核心标准化制片技能入口（v2.2 含三档硬件适配、拆片学习与批跑 SOP）
├── README.md                              # 开源项目说明、设计理念与多端安装手册
├── CHANGELOG.md                           # 版本更新日志
├── LICENSE                                # MIT 开源协议
├── .gitignore                             # 媒体、参考视频、状态、缓存与密钥排除规则
├── memory/                                # 【v2.0+】分层轻量外挂导演技法记忆库（全题材可扩展）
│   ├── index.json                         # 轻量路由索引（先读索引再按需加载 1–2 张卡片）
│   ├── analyzed_videos.json               # 已拆解视频 SHA256 与区间去重台账（默认空模板）
│   ├── patterns/                          # 可复用导演规律卡片
│   │   ├── combat_style_archetypes.md     # 2D 写实国术拆招 vs 国风泼墨元素爆发流派档案
│   │   ├── combat_3d_toy_and_vfx.md       # 3D 潮玩短肢体、粘稠流体弹幕与零肉搏兵器战档案
│   │   ├── combat_speed_ramp.md           # 打斗变速四拍模型、视静音爆与流体/潮玩节奏
│   │   ├── camera_and_lighting.md         # 运镜联动、180° 轴线、兵器交点构图与光影锚点
│   │   └── emotion_and_dialogue.md        # 爱情/情感文戏微表情递进与台词留白
│   ├── pitfalls/                          # 跨平台高频翻车错题本
│   │   └── common_failure_modes.md        # 14 条跨平台高频翻车单变量修法对照表
│   └── templates/
│       └── platform_snippets.json         # H3 / Google Flow / Seedance 十维原生合规短语词典
├── references/
│   ├── consistency-and-prompting.md       # 跨镜头角色一致性法则 & H3 六段式英文模板
│   └── troubleshooting.md                 # GPU 矩阵与 13 大高频踩坑秒级排查表
├── scripts/
│   ├── analyze_video.py                   # 【v2.0 新增】本地 0 GPU 视频量化拆解（切镜/光流变速/音频包络）
│   ├── colab_bootstrap.py                 # 云端一键后台装机 + 鉴权文件桥（支持 T4 超分模式）
│   ├── comfy_h3_client.py                 # ComfyUI Ref2VA / FL2VA 异步提交、抽帧质检与清显存
│   ├── batch_produce.py                   # 云端声明式批跑引擎（无人值守顺序提交、抽帧、总览拼图与单镜重拍）
│   ├── upscale_2k_master.py               # GPU 真 2K 整帧超分 + 零乱码中文字幕 + -16 LUFS 母带
│   └── overlay_tracked_plaque_2k.py       # 2K 场景实体立牌 Sobel 逐帧平滑跟踪与矢量文字贴印
└── examples/
    ├── shots.example.json                 # 声明式分镜批跑清单模板
    ├── colab_state.example.json           # 装机/开拍两段式状态交接文件模板
    ├── prompt_a_bootstrap.example.md      # 会话 A（独立装机对话）提示词模板
    ├── prompt_b_produce.example.md        # 会话 B（低额度批跑开拍对话）提示词模板
    ├── prompt_c_study_ref.example.md      # 【v2.0 新增】会话 0（独立拆片学习对话）提示词模板
    ├── upscale_config.example.json        # 2K 超分配置模板
    └── mcp_config.example.json            # colab-mcp 配置模板
```

---

## 典型独立脚本用法

### 1. 云端自定义环境变量部署
```bash
# 例：默认自动三档分档（L4 走 l4 兼容档；A100-40G 走 a100_40g 黄金速跑档；A100-80G 走 a100_hq 满血档）
H3_PROFILE=auto ENABLE_FL2VA=1 python scripts/colab_bootstrap.py

# 例：显式指定 A100-40G 黄金高配速跑档
H3_PROFILE=a100_40g ENABLE_FL2VA=1 python scripts/colab_bootstrap.py

# 例：在 A100-80G 上强制指定 L4 兼容极速档（自动附加 --highvram 全模型常驻显存）
H3_PROFILE=l4 ENABLE_FL2VA=1 python scripts/colab_bootstrap.py

# 例：在 RunPod (/workspace) 部署并启用 FL2VA 空镜模型
COLAB_H3_ROOT=/workspace ENABLE_FL2VA=1 python scripts/colab_bootstrap.py

# 例：在 Colab T4 上跳过视频模型，仅部署 2K 超分与鉴权文件桥
SKIP_H3_MODELS=1 python scripts/colab_bootstrap.py
```

### 2. 云端声明式批跑与精准单镜重拍（v1.1）
```bash
# 离线校验分镜清单格式与 17k+5 帧长
python scripts/batch_produce.py --shots /content/shots.json --dry-run

# 全集无人值守批跑（自动轮询、体检、连戏抽帧并输出 <=700 KB 清晰总览质检图）
python scripts/batch_produce.py \
  --shots /content/shots.json \
  --status /content/batch_status.json \
  --overview /content/batch_overview.jpg

# 仅对质检未通过的第 3、5 镜换种子重拍并自动重拼总览图
python scripts/batch_produce.py \
  --shots /content/shots.json \
  --status /content/batch_status.json \
  --overview /content/batch_overview.jpg \
  --only 3,5 --seed-offset 100
```

### 3. 鉴权文件桥上传与下载
部署完成后，从日志读取 `BRIDGE` 地址及 `{WORK_ROOT}/gradio_bridge_token.txt` 中的令牌：
```bash
# 探活（接力开拍前 1 秒检测运行时是否仍在线）
curl -fsS "https://xxxx.gradio.live/x/health"

# 上传锚点图（Windows PowerShell 请使用 curl.exe）
curl -fsS -H "X-Bridge-Token: <TOKEN>" \
  -F "dest=/content/ComfyUI/input/char_front.png" \
  -F "file=@./assets/char_front.png" \
  "https://xxxx.gradio.live/x/upload"

# 下载成片
curl -fsS -L -C - --max-time 300 \
  -H "X-Bridge-Token: <TOKEN>" \
  -o "master_tmp.mp4" \
  "https://xxxx.gradio.live/x/dl?path=/content/out_2k/Act1_2K_Master.mp4"
```

### 4. 2K 场景立牌逐帧跟踪与清晰文字贴印
```bash
python scripts/overlay_tracked_plaque_2k.py \
  --input /content/out_2k/Shot3_raw_2K.mp4 \
  --output /content/out_2k/Shot3_2K.mp4 \
  --text "YOUR BRAND" \
  --roi "0.29,0.58,0.68,0.97" \
  --text-color "#261913" \
  --bg-color "#F9F6F1" \
  --debug-track /content/out_2k/track_debug.jpg \
  --sample /content/out_2k/sample_2k.jpg
```

### 5. 本地参考视频量化拆解与去重（v2.0，0 GPU 依赖）
仅需本地安装 `ffmpeg`、`opencv-python-headless`、`numpy`、`pillow`（推荐 `uv run --no-project --with ...` 隔离执行，不污染全局环境）：
```bash
# 拆解高光片段（如 12.0s–22.0s），输出双轨运动曲线与智能关键帧时间条并检查去重台账
uv run --no-project --with opencv-python-headless --with numpy --with pillow python -B \
  scripts/analyze_video.py \
  --video ./video_refs/inbox/fight_demo.mp4 \
  --start 12.0 --end 22.0 \
  --registry ./memory/analyzed_videos.json
```

---

## 安全与计费提醒

1. **公网传输桥安全**：`colab_bootstrap.py` 启动的 `*.gradio.live` 仅用于临时高速传输，已强制开启 `X-Bridge-Token` 恒定时间校验与 `WORK_ROOT` 路径越界拦截；请勿将 `gradio_bridge_token.txt` 或含令牌的本地 `colab_state.json` 公开分享或提交至版本库。
2. **第三方模型与依赖**：使用前请自行遵守 [ComfyUI](https://github.com/comfyanonymous/ComfyUI)、[MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3)、[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) 与 Google Colab 服务条款。
3. **算力释放**：云端任务全部回传并校验完毕后，请务必调用 `runtime.unassign()` 或手动断开 GPU 运行时，避免闲置产生额外计算单元消耗。

---

## 更新日志

详见 [CHANGELOG.md](./CHANGELOG.md)。

## License

[MIT License](./LICENSE)
