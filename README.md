# Colab + ComfyUI + MiniMax-H3 自动化 AI 视频制片技能 (`colab-comfyui-minimax-h3`)

![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Agent Skills](https://img.shields.io/badge/Agent_Skills-Compatible-blue.svg)
![Model](https://img.shields.io/badge/Model-MiniMax--H3-orange.svg)
![GPU](https://img.shields.io/badge/GPU-Colab_L4_%2F_A100-purple.svg)

> **一句话简介**：面向 **AI 编程智能体（Agent Skills）** 与云端 GPU（Google Colab / RunPod / AutoDL）的端到端 2K 音视频制片流水线，内置鉴权高速文件桥、跨镜头连戏控制、GPU 真 2K 超分与矢量立牌跟踪贴印。
>
> *An end-to-end Agent Skill for automated AI audio-video production on Google Colab / cloud GPUs with ComfyUI & MiniMax-H3 — featuring a token-authenticated Gradio file bridge, multi-shot character consistency, real 2K upscaling, and Sobel-tracked vector text overlay.*

### 装好后怎么用（30 秒上手）

1. 按下方「快速安装指南」克隆本仓库到你的智能体技能目录，并配置 `colab-mcp`；
2. 准备好角色参考图（建议无字单人正视图 / 三视图）；
3. 直接对 AI 智能体发送类似指令，即可自动跑完装机、生片、抽帧质检、真 2K 超分与算力释放全流程：
   > “帮我连接 Colab L4 部署 MiniMax-H3，用参考图制作一段 2K 宣传短片并回传”

---

一个面向 **AI 编程智能体（Agent Skills）** 与云端 GPU 的端到端音视频自动化制片方案。通过 **Google Colab MCP**（或任意云端 Linux GPU 如 RunPod / AutoDL / Kaggle），实现 **0 本机流量装机、跨镜头人物/道具连戏控制、逐镜肉眼抽帧质检、GPU 真 2K（`2560×1440`）无接缝超分、矢量防重影标题与立牌文字贴印、`-16 LUFS` 响度均衡交付与算力安全释放**。

---

## 核心亮点

- **0 本机宽带消耗一键部署**：云端机房直连 HuggingFace（`HF_XET_HIGH_PERFORMANCE=1`），约 2.5–3.5 分钟完成 ComfyUI、MiniMax-H3（`Ref2VA` 4 步 Turbo + 可选 `FL2VA` 8 步空镜）与 `realesr-general-x4v3` 2K 超分引擎部署。
- **鉴权高速双向传输桥**：内置基于 `gradio.live` + FastAPI 的高速传输桥（`0.6–4.6 MB/s`），默认生成随机 `X-Bridge-Token` 鉴权并强制 `WORK_ROOT` 路径沙箱防穿越。
- **跨镜头 100% 连戏导演体系**：固化三视图无字裁切、进化/战损局部锁定、防历史帧污染、180° 轴线锁定、实物周边三图联参替换与六段式英文通用提示词模板。
- **真 2K 无损超分与零乱码文字**：摒弃 23 层慢速模型，采用 FP16 `realesr-general-x4v3` 整帧超分（L4 实测 `5.4 fps`）；并提供思源宋体加粗片尾字幕合成与 **OpenCV Sobel 逐帧平滑跟踪矢量立牌贴印**，彻底告别 4× 超分导致的文字镂空重影。
- **多 Agent & 跨平台兼容**：遵循标准 Agent Skill 规范，支持 **Antigravity / Claude Code / Cursor / Codex / Gemini CLI**，并可通过环境变量（`COLAB_H3_ROOT`、`COMFY_PORT`、`SKIP_H3_MODELS` 等）一键切换云平台。

---

## 端到端制片流水线

```text
[1. Colab MCP 建桥 & L4/A100 核验]
               │
               ▼
[2. 锚点素材准备（无字单人正视图 / 局部形态锁定）]
               │
               ▼
[3. scripts/colab_bootstrap.py 云端后台装机 + 鉴权文件桥]
               │
               ▼
[4. scripts/comfy_h3_client.py 720p 逐镜生成 + 滚动连戏锚点]
               │
               ▼
[5. 2×2 抽帧拼图回传 -> 智能体/人工肉眼验收闭环]
               │
               ▼
[6. /free 清显存 -> scripts/upscale_2k_master.py 真 2K 超分 + -16 LUFS 合体]
    └─ (可选) scripts/overlay_tracked_plaque_2k.py 逐帧跟踪清晰立牌贴印
               │
               ▼
[7. X-Bridge-Token 校验回传本机 -> runtime.unassign() 释放算力]
```

---

## 云端 GPU 实测选型矩阵

| GPU 型号 | 显存 / 系统内存 | 原生 `bf16` | MiniMax-H3 `Ref2VA` (`1280×736`, 4 步) | `realesr-general-x4v3` 真 2K 超分 | 推荐用途 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **NVIDIA L4** | `23 GiB` / `52 GiB` | ✅ | **主力首选**：5s≈3.5分、7s≈6分、8s≈7分（峰值 22.2 GiB，零 OOM） | **`5.3–5.6 fps`**（占 1.5 GiB） | 全流程主力生产 |
| **NVIDIA A100** | `40/80 GiB` / `83 GiB` | ✅ | 极快（约 2.5–3.5 分/镜，支持更长帧数） | `>10 fps` | 高速生产 / 预算充足 |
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

参考 [examples/mcp_config.example.json](./examples/mcp_config.example.json) 将 `colab-mcp` 添加到你智能体的 `mcp_config.json`（或 `.mcp.json`）：
- **Windows**：将模板中的 `<YOUR_USERNAME>` 替换为你的系统用户名（如已把 Chrome 安装在默认路径，模板内的启动命令会自动注入 Chrome PATH）。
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
├── SKILL.md                               # 核心 7 阶段标准化制片技能入口
├── README.md                              # 开源项目说明与多端安装手册
├── LICENSE                                # MIT 开源协议
├── .gitignore                             # 媒体、缓存与密钥排除规则
├── references/
│   ├── consistency-and-prompting.md       # 跨镜头角色一致性法则 & H3 六段式英文模板
│   └── troubleshooting.md                 # GPU 矩阵与 9 大高频踩坑秒级排查表
├── scripts/
│   ├── colab_bootstrap.py                 # 云端一键后台装机 + 鉴权文件桥（支持 T4 超分模式）
│   ├── comfy_h3_client.py                 # ComfyUI Ref2VA / FL2VA 异步提交、抽帧质检与清显存
│   ├── upscale_2k_master.py               # GPU 真 2K 整帧超分 + 零乱码中文字幕 + -16 LUFS 母带
│   └── overlay_tracked_plaque_2k.py       # 2K 场景实体立牌 Sobel 逐帧平滑跟踪与矢量文字贴印
└── examples/
    ├── upscale_config.example.json        # 2K 超分配置模板
    └── mcp_config.example.json            # colab-mcp 配置模板
```

---

## 典型独立脚本用法

### 1. 云端自定义环境变量部署
```bash
# 例：在 RunPod (/workspace) 部署并启用 FL2VA 空镜模型
COLAB_H3_ROOT=/workspace ENABLE_FL2VA=1 python scripts/colab_bootstrap.py

# 例：在 Colab T4 上跳过 39 GiB 视频模型，仅部署 2K 超分与鉴权文件桥
SKIP_H3_MODELS=1 python scripts/colab_bootstrap.py
```

### 2. 鉴权文件桥上传与下载
部署完成后，从日志读取 `BRIDGE` 地址及 `{WORK_ROOT}/gradio_bridge_token.txt` 中的令牌：
```bash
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

### 3. 2K 场景立牌逐帧跟踪与清晰文字贴印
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

---

## 安全与计费提醒

1. **公网传输桥安全**：`colab_bootstrap.py` 启动的 `*.gradio.live` 仅用于临时高速传输，已强制开启 `X-Bridge-Token` 恒定时间校验与 `WORK_ROOT` 路径越界拦截；请勿将 `gradio_bridge_token.txt` 公开分享或提交至版本库。
2. **第三方模型与依赖**：使用前请自行遵守 [ComfyUI](https://github.com/comfyanonymous/ComfyUI)、[MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3)、[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) 与 Google Colab 服务条款。
3. **算力释放**：云端任务全部回传并校验完毕后，请务必调用 `runtime.unassign()` 或手动断开 GPU 运行时，避免闲置产生额外计算单元消耗。

---

## License

[MIT License](./LICENSE)
