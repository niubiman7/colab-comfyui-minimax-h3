---
name: colab-comfyui-minimax-h3
description: >-
  通过 Google Colab MCP（或任意云端 GPU 环境）远程操控 L4/A100 GPU，端到端部署 ComfyUI、MiniMax-H3 音视频生成模型（Ref2VA/FL2VA）、硬件显存自适配三档模型（L4 兼容低配档、A100-40G 黄金高配速跑档、A100-80G 满血 BF16 档）、带 Token 鉴权的高速双向文件传输桥与 realesr-general-x4v3 真 2K 超分流水线的标准化制片技能。支持本地零 GPU 参考视频量化拆解（切镜/光流变速曲线/音频抽空）与分层外挂导演技法记忆库（按需检索、跨平台复用、错题迭代）、低额度云端声明式批跑（高推理仅 2–3 轮、单集总额度直降 75%–90%）、装机/开拍/拆片三段式解耦、轻量子智能体总览质检、零乱码 2K 中文字幕与实体立牌矢量贴印、-16 LUFS 响度均衡交付与算力安全释放。适用于任何支持 Agent Skills 的客户端（Antigravity、Claude Code、Cursor、Codex、Gemini CLI）。
---

# Colab + ComfyUI + MiniMax-H3 自动化制片技能 (v2.2)

本技能固化「**参考片量化拆解与导演技法入库（可选）➔ 装机/开拍解耦建桥 ➔ L4/A100 云端一键部署（0 本机流量）➔ 锚点锁定与外挂技法检索写分镜 ➔ 原生 720p 云端声明式批跑与连戏抽帧 ➔ 单张紧凑总览图 + 轻量子智能体质检与错题沉淀 ➔ GPU 真 2K 超分与零乱码字幕/立牌贴印 ➔ 鉴权高速回传校验落盘 ➔ 释放算力**」的端到端制片 SOP，适用于任意原创角色、任意题材（打斗变速、爱情情感文戏、悬疑、商业短片）的多镜头音视频生产。

> 详细参考文档（按需读取，切勿一次性全量灌入上下文）：
> - 跨镜头一致性导演手册与 H3 六段式通用提示词模板：[references/consistency-and-prompting.md](./references/consistency-and-prompting.md)
> - GPU 选型矩阵、常见报错与避坑速查表：[references/troubleshooting.md](./references/troubleshooting.md)
> - 外挂导演技法记忆库路由索引（**写分镜前先读此索引，再按需加载 1–2 张卡片**）：[memory/index.json](./memory/index.json)
> - 云端部署、拆片量化、批跑与超分脚本：[scripts/analyze_video.py](./scripts/analyze_video.py)、[scripts/colab_bootstrap.py](./scripts/colab_bootstrap.py)、[scripts/comfy_h3_client.py](./scripts/comfy_h3_client.py)、[scripts/batch_produce.py](./scripts/batch_produce.py)、[scripts/upscale_2k_master.py](./scripts/upscale_2k_master.py)、[scripts/overlay_tracked_plaque_2k.py](./scripts/overlay_tracked_plaque_2k.py)
> - 三段式解耦模板与清单示例：[examples/prompt_c_study_ref.example.md](./examples/prompt_c_study_ref.example.md)、[examples/prompt_a_bootstrap.example.md](./examples/prompt_a_bootstrap.example.md)、[examples/prompt_b_produce.example.md](./examples/prompt_b_produce.example.md)、[examples/shots.example.json](./examples/shots.example.json)、[examples/colab_state.example.json](./examples/colab_state.example.json)

---

## 一、v2.0 升级作用与设计理念（为什么这样设计）

针对「单靠大模型盲猜打斗变速/顿帧效果差、写多集又怕上下文与额度失控」的核心痛点，v2.0 采用 **“本地轻量量化 + 分层文本外挂记忆 + 三段对话解耦”** 架构：

1. **本地 CPU 量化 + 双图精析（0 GPU 依赖，2–10 秒出图）**：
   - 大模型直接看原视频很难抓准毫秒级的加速峰、顿帧停顿与声场抽空时刻。先由本机 `scripts/analyze_video.py`（纯 CPU `OpenCV` + `ffmpeg`，仅占 ~200–400 MB 内存）算出精准切镜、`BURST`/`HIT-STOP` 变速区间与音频 `VACUUM` 抽空区间，再渲染 `motion_curve.png` + `keyframe_strip.jpg` 两张浓缩图供多模态精析，省下 80%+ 视觉 Token 并大幅提升拆解精度。
2. **分层索引 `memory/index.json` + 按题材拆小卡片（增效不胀上下文）**：
   - 严禁把所有规则塞进单一大文件。`index.json` 仅 ~2 KB，日常写分镜只读索引 + 命中的 1–2 张专题卡片（打斗变速 / 爱情情感文戏 / 运镜光影 / 错题本，每张约 2–4 KB），单次增量仅 **~2,000–3,500 Token 且全程 0 图片常驻**，同时同一套记忆库可同步服务 MiniMax H3、Google Flow 与 Seedance。
3. **拒绝把 40–60 GiB 基础大模型塞进 Google Drive**：
   - 不采用“每次挂载网盘读几十 G 模型”的重型方案，坚持云端机房直连 HuggingFace 高速拉取（2.5–3.5 分钟，0 本机/网盘空间占用）+ 鉴权文件桥回传；仅把几十 KB 的纯文本导演记忆库（及未来用户微调的小体积专属 LoRA）做本地持久化与跨端同步。
4. **「拆片学习 / 独立装机 / 低额度开拍」三段解耦**：
   - 用独立会话（模板 C）拆完片、沉淀纯文本规律后即刻关闭；拍片会话（模板 B）永不携带拆片图片与装机日志，守住低额度底线。

---

## 二、全局铁律（执行前必读）

1. **硬件红线（严禁用 T4 跑 H3 DiT）**：
   - MiniMax-H3（50 层 DiT）官方仅支持 `[bfloat16, float32]`，必须使用原生支持硬件 `bfloat16` 且显存 ≥ 22 GiB 的 **NVIDIA L4（推荐，性价比特优）或 A100**，并保持 50 GiB 左右系统内存。
   - **硬件自适配三档模型（`H3_PROFILE=auto`，v2.2 升级）**：
     - **L4 兼容低配档（`l4`，VRAM < 35 GiB 自动触发）**：`pruned_int8_convrot` DiT（19.53 GiB）+ `qwen3vl_32b_nvfp4_awq`（14.61 GiB）+ `video_vae_int8_convrot`（2.62 GiB），峰值显存 ~22.2/23 GiB，零 OOM 稳跑；
     - **A100-40G 黄金高配速跑档（`a100_40g`，35 GiB ≤ VRAM < 70 GiB 自动触发）**：`pruned_int8_convrot` DiT（19.53 GiB，整网常驻 HBM2 零 offload 且调用 Ampere 原生 INT8 Tensor Core 极速推理）+ `qwen3vl_32b_int8_convrot`（25.28 GiB，原生 INT8 硬件加速且控场/遵循度对齐 80G 满血档）+ `video_vae_fp16`（4.85 GiB，无量化 FP16 消除暗部色带）+ `audio_vae_fp32`，单阶段峰值 ~29.3/40.0 GiB 零浪费；
     - **A100-80G 满血高配档（`a100_hq`，VRAM ≥ 70 GiB 自动触发）**：自动切换原生满血 **`pruned_bf16` DiT**（37.46 GiB，零 INT8 量化误差）+ **`qwen3vl_32b_int8_convrot`**（25.28 GiB）+ **`video_vae_fp16`**（4.85 GiB）+ `audio_vae_fp32`；仍沿用 4 步/8 步 Turbo LoRA（`pruned_bf16` 100% 兼容，无须卸 LoRA 将耗时暴涨 5×），磁盘总占用 ~109 GiB；`comfy_h3_client.py` 自动匹配云端已装权重并无缝回退。
     - 可通过环境变量 `H3_PROFILE=l4`、`a100_40g` 或 `a100_hq` 手动覆盖自动分档；若在 A100-80G 上手动选 `H3_PROFILE=l4` 追求极致速度，装机脚本还会自动为 ComfyUI 追加 `--highvram` 将全模型 58 GiB 常驻显存。
   - **T4（15 GiB，Turing）** 无硬件 `bf16`：强开 `fp16` 会数值溢出全屏 NaN 炸毁音视频；回退 `fp32` 则极慢且 `720p` 直接 OOM。T4 **仅可用于纯 2K 超分任务**（部署时设置 `SKIP_H3_MODELS=1`，实测约 5–6 fps）。
2. **0 本机流量云端拉取**：
   - 39–109 GiB 模型权重（L4 档约 39–60 GiB；A100-40G 档约 52–73 GiB；A100-80G 满血档约 72–109 GiB）始终由云端 GPU 机房直连 HuggingFace（开启 `HF_XET_HIGH_PERFORMANCE=1`，约 2.5–3.5 分钟拉完，0 本机宽带消耗），避免占用用户网盘或本地中转。
3. **非阻塞长任务防 MCP 超时与 WebSocket 断连**：
   - `colab-mcp` 等远程单元格工具单次上限约 180 秒。所有装机、批跑采样、批量 2K 超分均须采用 **后台独立会话进程（`start_new_session=True`）+ 单次定时唤醒查询精简状态文件**，严禁在单元格内死等或高频轮询。
   - **严禁向 Colab Cell `stdout` 打印高清/2K base64 图片或整份 `/object_info` JSON**：大图输出会打爆 Colab WebSocket 导致 MCP 断连；所有图片、视频与大文件一律经鉴权文件桥 `curl` 拉取。
4. **低额度批跑与上下文瘦身铁律（多镜头/连续剧首选）**：
   - **装机与开拍解耦**：生产多集内容时，推荐先用独立装机对话落盘 `colab_state.json`，再为每集新开干净对话跳过装机直奔制片（参考 `examples/prompt_a_bootstrap.example.md` 与 `examples/prompt_b_produce.example.md`）。
   - **云端声明式批跑优先**：3 镜及以上的短片/剧集严禁逐镜循环「改 Cell → 跑 → 等 3 分钟 → 醒来 → 看图」微操；应一次性写完 `shots.json`，交由 `scripts/batch_produce.py` 在云端后台无人值守跑完全部镜头、自动抽连戏帧并拼成 **1 张总览质检图**（默认 ≤ 700 KB，单格 480px 清晰拼图，保留五官/口型/小字可辨度，可通过 `--overview-max-kb` 调整），将操作流程压缩至高推理 2–3 轮、整集总交互从 ~80+ 轮压至约 15–20 轮。
   - **模型分档协同**：高推理模型仅用于编写全集分镜提示词 JSON；装机、批跑调度、2K 超分与回传等机械步骤推荐切换至轻量/标准档模型。
5. **必须先肉眼质检、再超分交付（主对话零图片污染）**：
   - 严禁盲信 `status=done` 直接合片。单镜调试可抽 2×2 拼图验收；**批跑多镜时，优先将单张总览质检图（默认 ≤ 700 KB，单格 480px；视觉 Token 按像素瓦片计费而非文件字节数）委托给一次性轻量（Flash）只读子智能体**，按结构化质检清单审图并仅返回逐镜 `PASS/FAIL` 文字结论，避免高清图片常驻主对话上下文导致 Prompt Cache 失效后的高额重算。
6. **成本、流水线零空转与停机守则**：
   - **跨幕/跨集零空转并行**：本机大视频回传下载、`flash` 只读子智能体审图、以及本机 `ffmpeg` 无损合流/`ffprobe` 校验期间，云端 GPU 处于完全空闲状态。只要下一幕（或下一集）的前置锚点与 `shots.json` 已经就位、不依赖当前正在复核的产物，**应立即并行提交云端下一幕批跑任务，再同步等待本机合流/回传与质检**，彻底榨干计费算力、消除空窗。
   - **停机释放**：全部交付物逐字节校验落盘本机后，主动提醒用户当前 GPU 运行时仍在计费；用户确认停机时立即执行 `from google.colab import runtime; runtime.unassign()`（或关闭云端实例）释放算力。

---

## 三、端到端执行 SOP（含可选参考学习前置）

### 阶段 0（前置可选）：参考视频拆解学习与技法入库
当用户提供了高光参考视频（打斗变速、爱情情感文戏、运镜转场等）或希望复盘某段翻车成片时，**优先单独开一条对话执行（模板 C）**：
1. 先运行本机量化拆解脚本（0 GPU 依赖，传入 `memory/analyzed_videos.json` 自动去重）：
   ```bash
   python scripts/analyze_video.py --video "<VIDEO_PATH>" --start 0 --end 12 --registry memory/analyzed_videos.json
   ```
2. 读取产物 `metrics.json`，并用图像查看工具查看 `motion_curve.png` 与 `keyframe_strip.jpg`（若是微表情极慢的情感文戏且片段 ≤ 15s，可辅助直读原视频片段捕捉眼神与气口细节）。
3. 从节奏变速（四拍反差 / 微表情三步递进）、切镜景别、运镜联动、声场抽空与跨平台拆分边界（哪些靠提示词、哪些靠首尾帧拆双镜或后期 `ffmpeg` 补刀）汇报发现；经用户确认后**增量追加**至 `memory/patterns/*.md` 或 `memory/pitfalls/*.md`（单卡保持 `< 150` 行，禁止覆盖历史规则），同步更新 `memory/templates/platform_snippets.json`、`memory/index.json` 与 `memory/analyzed_videos.json`。

### 阶段 1：建立云端连接与硬件核验（或读取交接状态探活）
- **若为接力开拍（已有本地 `colab_state.json`）**：直接用本机 `curl` 探测 `GET <bridge_url>/x/health`（无需打开 Cell）。返回 `{"ok": true}` 即可跳过阶段 3 直接开拍；若返回 `No interface is running` 或连接失败，说明云端运行时已被回收，应提醒用户重新运行独立装机流程。
- **若为首次连接 / 新建运行时**：
  1. 调用 `open_colab_browser_connection`，提醒用户在弹出的浏览器窗口点击 **允许（Allow）**（60 秒授权窗口）。
  2. 在 Cell 0 写入硬件检测代码（先不运行，避免默认分配无用 CPU），请用户在 Colab 顶部菜单切换运行时：**代码执行程序 → 更改运行时类型 → 选择 `L4 GPU`（或 `A100`）→ 保存**。
  3. 用户确认切好后运行 Cell 0，核验 `nvidia-smi`（L4/A100、VRAM ≥ 22 GiB）、`free -h`（RAM ≥ 50 GiB）与 `df -h /content`（可用磁盘 ≥ 100 GiB）。*(非 Colab 平台如 RunPod/AutoDL 可通过环境变量 `COLAB_H3_ROOT=/workspace` 指定根目录。)*

### 阶段 2：准备干净的跨镜头一致性锚点素材
在开拍前，将所有本地参考素材规范化落盘至项目目录 `assets/`（详见 [references/consistency-and-prompting.md](./references/consistency-and-prompting.md)）：
1. **单人纯底正面定妆图**：从用户三视图中无损裁出**单人正面完整无文字无裁边** PNG（严禁把带 `FRONT/SIDE/BACK` 文字的多视角拼图整张喂给 `Ref2VA`）。
2. **新形态 / 变身 / 换装 / 战损定妆图**：先基于原角色单人正面图做**局部定点生图精修**（严格锁定五官结构、体型比例、固定配饰不变，仅改目标部位）并肉眼验收后再进入视频生成。
3. **分幕 / 分集目录隔离**：本地预先建立 `assets/`、`outputs_ep01/`、`outputs_ep02/` 等目录，各集独立交付校验。

### 阶段 3：云端一键部署（ComfyUI + H3 + 鉴权文件桥 + 2K 引擎）
1. 将本技能 `scripts/` 目录部署到云端（如 `/content/h3_skill/scripts/`），以后台独立进程运行 [scripts/colab_bootstrap.py](./scripts/colab_bootstrap.py)（`start_new_session=True`），支持环境变量：
   - `H3_PROFILE=auto`：默认自动按 GPU 显存分档（VRAM ≥ 70 GiB 走 `a100_hq` 满血 BF16 档；35–70 GiB 走 `a100_40g` 黄金高配速跑档；< 35 GiB 走 `l4` 兼容档），也可显式设为 `l4`、`a100_40g` 或 `a100_hq`；
   - `ENABLE_FL2VA=1`：额外拉取 `FL2VA` 与 8 步 LoRA（纯远景空镜 / 首尾帧过渡；多集连拍建议开启）；
   - `SKIP_H3_MODELS=1`：跳过 H3 权重与 ComfyUI 启动（适用于 T4 纯 2K 超分任务）；
   - `FETCH_CJK_FONT=1`：默认开启，自动拉取思源宋体加粗供真 2K 中文字幕叠加；
   - `COMFY_PORT` / `BRIDGE_PORT` / `BRIDGE_TOKEN` / `COMFY_EXTRA_ARGS`：可选覆盖默认端口（`8188`/`7861`）、随机鉴权令牌与 ComfyUI 启动参数。
2. 预计 **2.5～3.5 分钟**（开启 `ENABLE_FL2VA=1` 约 **5～8 分钟**）完成装机与 `gradio.live` 双向高速文件桥启动（默认生成随机令牌存入 `{WORK_ROOT}/gradio_bridge_token.txt` 并开启 `WORK_ROOT` 路径沙箱）。仅设 **1 次** 定时唤醒，确认日志末尾输出 `BOOTSTRAP_COMPLETE ... | BRIDGE=<URL> | TOKEN_FILE=<PATH>` 后在 Cell 内读取令牌。
3. 通过本机 `curl`（Windows PowerShell 使用 `curl.exe`）携带 `X-Bridge-Token` 将定妆锚点图批量上传至 `{WORK_ROOT}/ComfyUI/input/`：
   ```bash
   # macOS / Linux（Windows PowerShell 请把 curl 换为 curl.exe）
   curl -fsS -H "X-Bridge-Token: <BRIDGE_TOKEN>" \
     -F "dest=/content/ComfyUI/input/<name>.png" \
     -F "file=@./assets/<name>.png" \
     "<BRIDGE_URL>/x/upload"
   ```
4. **写入状态交接文件（推荐）**：将 `bridge_url`、`bridge_token`、GPU 信息与已上传素材列表落盘至项目本地 `colab_state.json`（参考 [examples/colab_state.example.json](./examples/colab_state.example.json)，切勿提交 Git），供后续多集新对话无缝接力。

### 阶段 4：原生 720p 云端声明式批跑与连戏锚点滚动锁死
将 [scripts/comfy_h3_client.py](./scripts/comfy_h3_client.py) 与 [scripts/batch_produce.py](./scripts/batch_produce.py) 载入云端，严格遵守 L4 实测黄金参数：

| 参数项 | L4 实测黄金配置 | 关键说明 |
| :--- | :--- | :--- |
| **原生分辨率** | `1280×736`（16:9 近 720p） | 峰值 VRAM ~22.2/23 GiB，不 OOM 且细节拉满 |
| **参考图缩放** | `ref_image_size="match"` | 兼顾高一致性与采样速度 |
| **帧数网格（24 fps）** | 严格遵循 `17k + 5` | 5s=`124` 帧、7s=`175` 帧、8s=`192` 帧、8.7s=`209` 帧 |
| **采样器与调度** | `res_multistep` + `simple` + `4` 步（FL2VA 为 `8` 步） | **严禁 `beta`**（与蒸馏 LoRA 冲突致过曝发糊）；**`BasicScheduler.model` 必须连在 LoRA 之前的 `UNETLoader`** |
| **本地 FL2VA 节点** | `MiniMaxH3ImageToVideo` | `comfy_h3_client.py` v1.1 已自动屏蔽 `ComfyCloud*` 等云端付费 API 节点并按签名动态传参 |
| **动态多图键名** | `ref_images.ref_image_0` / `_1` / `_2` | 严格对应提示词中 `<Picture 1>` / `<Picture 2>` / `<Picture 3>` |
| **L4 预估单镜耗时** | 124f≈3.5分；175f≈6分；192f≈7分；209f≈8分 | 首镜含冷启动多约 1.5 分钟（6 镜 124f 全集实测 ~25 分钟） |

**推荐批跑执行步骤（替代逐镜微操）**：
1. **按需检索外挂技法库（零全量读取）**：写分镜前先读 [memory/index.json](./memory/index.json)，仅按本集题材（如打斗变速 / 爱情情感文戏 / 运镜 / 错题）加载最相关的 1–2 张卡片与 `memory/templates/platform_snippets.json` 对应段落，将其动作节奏与声场抽空技巧融入提示词（严禁在 H3 正文写入 SD 风格负面词）。
2. 一次性编写全集分镜清单 `shots.json`（参考 [examples/shots.example.json](./examples/shots.example.json)），可先用 `python batch_produce.py --shots shots.json --dry-run` 校验格式与 `17k+5` 帧长。
3. 通过文件桥将 `shots.json` 上传至 `/content/`，在 1 个 Cell 中后台启动：
   ```python
   import subprocess, sys
   subprocess.Popen(
       [sys.executable, "/content/h3_skill/scripts/batch_produce.py",
        "--shots", "/content/shots.json",
        "--status", "/content/batch_status.json",
        "--overview", "/content/batch_overview.jpg"],
       stdout=open("/content/batch.log", "w"),
       stderr=subprocess.STDOUT,
       start_new_session=True,
   )
   ```
4. 按预估总耗时（如 6 镜 124f ≈ 22–25 分钟）只设 **1 次** 定时唤醒；唤醒后用 `curl` 仅拉取精简的 `batch_status.json`（约 3–4 KB）查看进度与 `ffprobe`/`volumedetect` 指标。
5. *(单镜临时调试场景仍可直接调用 `comfy_h3_client.py` 中的 `submit_r2v()` / `submit_fl2v()` / `inspect_latest_shot()` / `extract_continuity_frame()`。)*

**连戏锚点滚动提取规则**：
- 在 `shots.json` 中为出现**新宏大场景、角色战损态、新召唤武器/道具、关键对峙定格**的镜头配置 `"continuity_extract": {"frame": 115, "filename": "ep01_anchor.png"}`，批跑引擎会在该镜完成后自动抽帧写入 `ComfyUI/input/`，供下一镜或下一集直接引用。
- **跨集优先与级联保护**：建议将 `continuity_extract` 优先用于跨集锚点接力（本集验收后再给下集用）；集内强依赖链若上游报错，批跑引擎会自动级联拦截下游镜防止误用旧图或连锁失败；若上游完成但画质崩坏，重拍时需将上游及依赖它的下游镜一并传入 `--only` 重拍。
- **防污染铁律**：进化/换装后的镜头**严禁继续传入含旧形态角色的历史场景图**；也不要把“单人正中大特写帧”直接喂给“双人远景对称站位镜”（易在画面中央复制出背景巨人虚影）。

### 阶段 5：紧凑总览图 + 轻量子智能体质检闭环
1. 批跑完成后，先检查 `batch_status.json` 确认每镜 `1280×736`、帧数完整、`volumedetect` `mean_volume` 处于正常范围（约 `-22 ~ -10 dB`，非 `0.0 dB` 削波/NaN）。
2. 通过文件桥下载单张总览拼图 `batch_overview.jpg`（N 行 × 4 帧，默认 ≤ 700 KB，单格 480px 清晰拼图，保留五官/口型/小字可辨度，可通过 `--overview-max-kb` 调整；注：多模态视觉 Token 按像素瓦片计费而非文件字节数）到本地。
3. **委托一次性轻量子智能体看图（推荐）**：主对话不直接加载图片，而是调用轻量（Flash）只读子智能体读取总览图，对照每镜 `desc` 逐项核查并返回文字结论（`PASS / FAIL + 一句理由`）：
   - [ ] 角色五官、头饰、配色、固定配饰与定妆图一致；
   - [ ] 180° 轴线站位左右未互换；
   - [ ] 画面无文字/字幕/水印；
   - [ ] 无肢体畸形、过曝发糊、背景叠影巨人、穿模或黑屏；
   - [ ] 无台词镜主角闭口，动作与运镜符合该镜描述。
4. **精准单镜重拍**：若仅第 `k` 镜未通过，无需重跑全集，直接用 `--only` 换种重拍并自动重拼总览图：
   ```bash
   python /content/h3_skill/scripts/batch_produce.py \
     --shots /content/shots.json \
     --status /content/batch_status.json \
     --overview /content/batch_overview.jpg \
     --only 3,5 --seed-offset 100
   ```
   若仅尾部 0.5–1 秒出现轻微漂移且前段完整，可直接用 `ffmpeg` 无损截断定稿。
5. **错题本闭环迭代（可选）**：若实拍中发现了具有共性的新翻车根因（如武器丢失、变速退化为匀速），定案后将「现象 → 根因 → 单变量修法」增量记入 `memory/pitfalls/common_failure_modes.md` 并更新 `memory/index.json`。

### 阶段 6：释放显存 ➔ GPU 真 2K 超分 ➔ 零乱码字幕与立牌贴印
全部镜头质检 `PASS` 后，在一个后台进程内依次完成清显存与 2K 超分合体（设 1 次定时唤醒）：
1. 调用 `free_comfy_vram()` 向 `POST http://127.0.0.1:{COMFY_PORT}/free` 瞬时清空 ~19 GiB 显存（无需关闭 ComfyUI）。
2. 运行 [scripts/upscale_2k_master.py](./scripts/upscale_2k_master.py)（参考配置 [examples/upscale_config.example.json](./examples/upscale_config.example.json)）：
   - 自动居中微裁至目标 16:9 比例（如 `1280×736` 上下各裁 8px 至 `1280×720`）；
   - **`realesr-general-x4v3.pth`（FP16 `spandrel`，整帧无接缝，L4 实测 ~5.4 fps，仅占 1.5 GiB 显存）** 4× 超分 → `F.interpolate(..., size=(1440, 2560), mode="area")` 精准下采为 **真 2K `2560×1440`** → `libx264 CRF 16` + 48kHz 192k AAC 立体声；
   - **清晰字体铁律**：严禁让 AI 在 720p 原生生成小字再超分（会产生镂空重影）。片尾/标题中文字幕由 `upscale_2k_master.py` 使用思源宋体加粗矢量叠加；随镜头移动的实体立牌文字先生成纯白无字立牌超至 2K，再用 [scripts/overlay_tracked_plaque_2k.py](./scripts/overlay_tracked_plaque_2k.py) 逐帧 Sobel 跟踪贴印。
   - 统一 `loudnorm=I=-16:TP=-1.5:LRA=11` 响度均衡后无损 `concat` 封装 2K 主成片。

### 阶段 7：高速逐字节校验回传、状态更新与算力释放
1. **鉴权高速回传**：本机使用 `curl`（Windows PowerShell 使用 `curl.exe -sS -L -C - --max-time 300`）携带 `X-Bridge-Token` 断点续传下载，直接对照云端打印的精确字节数校验（FastAPI `@app.get("/x/dl")` 不响应 `HEAD`；Windows 下先存纯 ASCII 临时文件名再重命名为中文文件名）：
   ```bash
   curl -fsS -L -C - --max-time 300 \
     -H "X-Bridge-Token: <BRIDGE_TOKEN>" \
     -o "master_tmp.mp4" \
     "<BRIDGE_URL>/x/dl?path=/content/out_2k/Act_2K_Master.mp4"
   ```
2. **更新交接状态 & 全幕合体**：若本集为下集抽取了连戏锚点帧，将其文件名同步写入本地 `colab_state.json` 的 `continuity_frames`。全部分幕审完后在本机 `ffmpeg -f concat -safe 0 -i list.txt -c copy` 10 秒无损合体。
3. **释放云端算力**：主动告知用户交付完成且 GPU 仍在计费；用户确认停机后立即执行 `from google.colab import runtime; runtime.unassign()`（或终止云端实例）彻底停止扣费。
