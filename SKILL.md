---
name: colab-comfyui-minimax-h3
description: >-
  通过 Google Colab MCP（或任意云端 GPU 环境）远程操控 L4/A100 GPU，端到端部署 ComfyUI、MiniMax-H3 音视频生成模型（Ref2VA/FL2VA）、带 Token 鉴权的高速双向文件传输桥与 realesr-general-x4v3 真 2K 超分流水线的标准化制片技能。涵盖角色/新形态/道具/场景跨镜头一致性控制、逐镜抽帧肉眼质检、零乱码 2K 中文字幕与实体立牌矢量贴印、-16 LUFS 响度均衡交付与算力安全释放。适用于任何支持 Agent Skills 的客户端（Antigravity、Claude Code、Cursor、Codex、Gemini CLI）。
---

# Colab + ComfyUI + MiniMax-H3 自动化制片技能

本技能固化「**云端 GPU 建桥 ➔ L4/A100 云端一键部署（0 本机流量）➔ 锚点锁定角色与场景一致性 ➔ 原生 720p 逐镜生成与抽帧肉眼质检 ➔ GPU 真 2K 超分与零乱码字幕/立牌贴印 ➔ 鉴权高速回传校验落盘 ➔ 释放算力**」的端到端制片 SOP，适用于任意原创角色、任意题材的多镜头音视频短片生产。

> 详细参考文档（按需读取）：
> - 跨镜头一致性导演手册与 H3 六段式通用提示词模板：[references/consistency-and-prompting.md](./references/consistency-and-prompting.md)
> - GPU 选型矩阵、常见报错与避坑速查表：[references/troubleshooting.md](./references/troubleshooting.md)
> - 云端部署与推理脚本模板：[scripts/colab_bootstrap.py](./scripts/colab_bootstrap.py)、[scripts/comfy_h3_client.py](./scripts/comfy_h3_client.py)、[scripts/upscale_2k_master.py](./scripts/upscale_2k_master.py)、[scripts/overlay_tracked_plaque_2k.py](./scripts/overlay_tracked_plaque_2k.py)

---

## 一、全局铁律（执行前必读）

1. **硬件红线（严禁用 T4 跑 H3 DiT）**：
   - MiniMax-H3（50 层 DiT）官方仅支持 `[bfloat16, float32]`，必须使用原生支持硬件 `bfloat16` 且显存 ≥ 22 GiB 的 **NVIDIA L4（推荐，性价比特优）或 A100**，并保持 50 GiB 左右系统内存。
   - **T4（15 GiB，Turing）** 无硬件 `bf16`：强开 `fp16` 会数值溢出全屏 NaN 炸毁音视频；回退 `fp32` 则极慢且 `720p` 直接 OOM。T4 **仅可用于纯 2K 超分任务**（部署时设置 `SKIP_H3_MODELS=1`，实测约 5–6 fps）。
2. **0 本机流量云端拉取**：
   - 39 GiB 模型权重始终由云端 GPU 机房直连 HuggingFace（开启 `HF_XET_HIGH_PERFORMANCE=1`，约 2.5 分钟拉完，0 本机宽带消耗），避免占用用户网盘或本地中转。
3. **非阻塞长任务防 MCP 超时**：
   - `colab-mcp` 等远程单元格工具通常有约 180 秒单次超时上限。所有装机、ComfyUI 采样、批量 2K 超分均须采用**后台独立会话进程（`start_new_session=True`）或异步入队 `/prompt` + 定时唤醒查询日志（如 `schedule` 或异步等待后轮询 `/history/{pid}`）**，严禁在单元格内死等。
4. **必须先肉眼质检、再超分交付**：
   - 每生成完一镜，必须抽取 2×2 关键帧拼图拉回本地并调用当前智能体的**图像查看工具**（如 `read_file` / 多模态看图工具）亲自肉眼审核（外观一致、无漂移、无重影、轴线正确、动作完整），严禁盲信成功状态码直接合片。
5. **成本与停机守则**：
   - 全部交付物逐字节校验落盘本机后，主动提醒用户当前 GPU 运行时状态；用户确认停机时立即执行 `from google.colab import runtime; runtime.unassign()`（或关闭云端实例）释放算力停止扣费。

---

## 二、七阶段端到端执行 SOP

### 阶段 1：建立云端连接与硬件核验
1. 若使用 Colab MCP，调用 `open_colab_browser_connection`，提醒用户在弹出的浏览器窗口点击 **允许（Allow）**（60 秒授权窗口）。
2. 在 Cell 0 写入硬件检测代码（先不运行，避免默认分配无用 CPU），请用户在 Colab 顶部菜单切换运行时：**代码执行程序 → 更改运行时类型 → 选择 `L4 GPU`（或 `A100`）→ 保存**。
3. 用户确认切好后运行 Cell 0，核验 `nvidia-smi`（确认 L4/A100、VRAM ≥ 22 GiB）、`free -h`（RAM ≥ 50 GiB）与 `df -h /content`（可用磁盘 ≥ 100 GiB）。*(非 Colab 平台如 RunPod/AutoDL 可通过环境变量 `COLAB_H3_ROOT=/workspace` 指定自定义根目录。)*

### 阶段 2：准备干净的跨镜头一致性锚点素材
在开拍前，先将所有本地参考素材规范化落盘至项目目录 `assets/`（具体方法见 [references/consistency-and-prompting.md](./references/consistency-and-prompting.md)）：
1. **单人纯底正面定妆图**：从用户三视图中无损裁出**单人正面完整无文字无裁边** PNG（严禁把带 `FRONT/SIDE/BACK` 文字的多视角拼图整张喂给 `Ref2VA`）。
2. **新形态 / 变身 / 换装 / 战损定妆图**：凡涉及主角形态变化，先基于原角色单人正面图做**局部定点生图精修**（严格锁定五官结构、体型比例、固定配饰不变，仅改目标部位）并用图像查看工具肉眼验收后再进入视频生成。
3. **分幕目录隔离**：本地预先建立 `assets/`、`outputs_act1/`、`outputs_act2/` 等分幕目录，各幕先独立交付，全部验收完毕后再在本地 10 秒无损合体。

### 阶段 3：云端一键部署（ComfyUI + H3 + 鉴权文件桥 + 2K 引擎）
1. 将 [scripts/colab_bootstrap.py](./scripts/colab_bootstrap.py) 写入云端工作目录（默认 `/content/bootstrap.py`，可通过 `COLAB_H3_ROOT` 自定义）并以后台独立进程运行（`start_new_session=True`），支持以下可选环境变量：
   - `ENABLE_FL2VA=1`：额外拉取 `FL2VA` 与 8 步 LoRA（适用于纯远景空镜 / 首尾帧过渡）；
   - `SKIP_H3_MODELS=1`：跳过 39 GiB H3 权重与 ComfyUI 启动（适用于 T4 纯 2K 超分任务）；
   - `FETCH_CJK_FONT=1`：默认开启，自动拉取思源宋体加粗供真 2K 中文字幕叠加；
   - `COMFY_PORT` / `BRIDGE_PORT` / `BRIDGE_TOKEN`：可选覆盖默认端口（`8188`/`7861`）与随机鉴权令牌。
2. 预计 **2.5～3.5 分钟** 完成装机、2K 引擎与 `gradio.live` 双向高速文件桥启动（端口 `7861`，默认生成随机 `BRIDGE_TOKEN` 写入 `{WORK_ROOT}/gradio_bridge_token.txt` 并限制仅允许访问 `WORK_ROOT` 内路径）。等待并确认日志输出 `BOOTSTRAP_COMPLETE ... | BRIDGE=<URL> | TOKEN_FILE=<PATH>`，读取该令牌。
3. 通过本机 `curl`（Windows PowerShell 请使用 `curl.exe`）携带 `X-Bridge-Token` 请求头将定妆锚点图批量秒传至云端 `{WORK_ROOT}/ComfyUI/input/`：
   ```bash
   # macOS / Linux（Windows PowerShell 请把 curl 换为 curl.exe）
   curl -fsS -H "X-Bridge-Token: <BRIDGE_TOKEN>" \
     -F "dest=/content/ComfyUI/input/<name>.png" \
     -F "file=@./assets/<name>.png" \
     "<BRIDGE_URL>/x/upload"
   ```

### 阶段 4：逐镜原生 720p 生成与连戏锚点滚动锁死
将 [scripts/comfy_h3_client.py](./scripts/comfy_h3_client.py) 载入云端，严格按黄金参数调用 `submit_r2v()`（或纯远景/首尾帧调用 `submit_fl2v()`）异步提交并轮询：

| 参数项 | L4 实测黄金配置 | 关键说明 |
| :--- | :--- | :--- |
| **原生分辨率** | `1280×736`（16:9 近 720p） | 峰值 VRAM ~22.2/23 GiB，不 OOM 且细节拉满 |
| **参考图缩放** | `ref_image_size="match"` | 兼顾高一致性与采样速度 |
| **帧数网格（24 fps）** | 严格遵循 `17k + 5` | 5s=`124` 帧、7s=`175` 帧、8s=`192` 帧、8.7s=`209` 帧 |
| **采样器与调度** | `res_multistep` + `simple` + `4` 步（FL2VA 为 `8` 步） | **严禁 `beta`**（与蒸馏 LoRA 冲突致过曝发糊）；**`BasicScheduler.model` 必须连在 LoRA 之前的 `UNETLoader`** |
| **动态多图键名** | `ref_images.ref_image_0` / `_1` / `_2` | 严格对应提示词中 `<Picture 1>` / `<Picture 2>` / `<Picture 3>` |
| **L4 预估单镜耗时** | 124f≈3.5分；175f≈6分；192f≈7分；209f≈8分 | 首镜含冷启动多约 1.5 分钟 |

**连戏锚点滚动提取规则**：
- 每当出现**新宏大场景、角色战损态、新召唤武器/道具、关键对峙/定格画面**且质检通过后，立刻用 `extract_continuity_frame()` 抽取最清晰的一帧存为新的连戏锚点图（并同步备份一份回本机 `assets/`），作为下一镜的参考锚点。
- **防污染铁律**：进化/换装后的镜头**严禁继续传入含旧形态角色的历史场景图**；也不要把“单人正中大特写帧”直接喂给“双人远景对称站位镜”（易在画面中央复制出背景巨人虚影），应只裁出局部道具图或双人远景帧。

### 阶段 5：强制抽帧肉眼质检闭环（每镜必做）
1. 每镜渲染完成后，立刻在云端运行 `inspect_latest_shot()`：
   - 打印 `ffprobe`（确认 `1280×736`、帧数、时长）与 `volumedetect`（确认 `mean_volume` 正常在 `-20 ~ -10 dB`，非 `0.0 dB` 削波/NaN 溢出）；
   - 按 `4% / 35% / 68% / 95%` 进度抽取 4 帧拼成 `2×2` 质检图 `latest_sheet.jpg`。
2. 通过文件桥携带 `X-Bridge-Token` 下载质检拼图到本地并调用智能体的**图像查看工具亲自肉眼审核**：
   - [ ] 角色五官、头饰、配色、固定配饰与定妆图 100% 一致；
   - [ ] 180° 轴线站位左右未互换；
   - [ ] 无台词/画外音镜主角全程闭口；
   - [ ] 画面无过曝发糊、无背景叠影巨人、无尾部形态漂移。
3. **异常处置优先级**：
   - 若仅最后 0.5–1 秒出现漂移且前段画面与音效完整 → 抽查尾部帧边界后用 `ffmpeg` 无损截断定稿；
   - 若构图/外观有硬伤 → 仅改动单一根因变量（剔除污染锚点图 / 调整提示词 / 换 seed）重拍该镜。

### 阶段 6：释放显存 ➔ GPU 真 2K 超分 ➔ 零乱码字幕与立牌贴印
每拍完一整幕（约 4 镜），立刻执行一次独立 2K 超分与落盘，保障阶段成果安全落袋：
1. 调用 `free_comfy_vram()` 向 `POST http://127.0.0.1:{COMFY_PORT}/free` 瞬时清空 ~19 GiB 显存（无需关闭 ComfyUI）。
2. 将 [scripts/upscale_2k_master.py](./scripts/upscale_2k_master.py) 与配置文件载入云端后台运行（`batch_size=2`，参考模板见仓库 `examples/upscale_config.example.json`）：
   - 对任意输入尺寸自动居中微裁至严格目标比例（默认 16:9，如 `1280×736` 裁 8px 上下至 `1280×720`；`864×480` 裁 6px 左右至 `852×480`）；
   - 用 **`realesr-general-x4v3.pth`（FP16 `spandrel`，整帧无接缝，L4 实测 ~5.4 fps，仅占 1.5 GiB 显存）** 做 4× 超分 → `F.interpolate(..., size=(1440, 2560), mode="area")` 精准下采为 **真 2K `2560×1440`** → `libx264 CRF 16` + 48kHz 192k AAC 立体声；
   - **如本幕含片尾/标题中文字幕或场景内品牌展示立牌文字（清晰字体铁律）**：
     - **严禁让 AI 原生生成清晰小字后再做超分**（原灰边经 `realesr-general-x4v3` 4× 超分会被放大成镂空重影或涂鸦杂乱）；
     - **片尾/标题字幕**：让 H3 输出干净无字暗幕，再由 `upscale_2k_master.py` 用 **思源宋体加粗 `NotoSerifSC-Bold.otf` + PIL RGBA 阴影/烫金微光图层 + `ffmpeg overlay` 淡入** 合成真 2K 零乱码矢量字幕；
     - **场景内随镜头运镜移动/缩放的实体展示牌/品牌立牌文字**：先在提示词中要求纯白无字平整立牌并超分至真 2K，再运行 [scripts/overlay_tracked_plaque_2k.py](./scripts/overlay_tracked_plaque_2k.py)（支持 `--roi` 归一化或像素框、`--text-color`/`--bg-color`/`--ar-range` 等自定义参数），通过 OpenCV Sobel 梯度逐帧平滑锁定立牌矩形边界、覆盖带受光渐变与 3D 倒角微高光的哑光立牌并印制真 2K 矢量粗体字，输出绿框调试图与 2K 样张肉眼终检。
   - 所有分镜统一做 `loudnorm=I=-16:TP=-1.5:LRA=11` 响度均衡后无损 `concat` 封装本幕独立 2K 主成片，并导出 2K 单帧样张供图像查看工具肉眼验收。

### 阶段 7：高速逐字节校验回传、全幕合体与算力释放
1. **鉴权高速回传**：本机使用 `curl`（Windows PowerShell 请使用 `curl.exe -sS -L -C - --max-time 300`）携带 `X-Bridge-Token` 通过 `gradio.live` 通道下载（注意 FastAPI `@app.get("/x/dl")` 不支持 `HEAD`，应直接以云端打印的精确字节数做严格比对校验；Windows 下先下载至纯 ASCII 临时文件名再重命名为中文文件名，避开控制台编码问题）：
   ```bash
   curl -fsS -L -C - --max-time 300 \
     -H "X-Bridge-Token: <BRIDGE_TOKEN>" \
     -o "master_tmp.mp4" \
     "<BRIDGE_URL>/x/dl?path=/content/out_2k/Act_2K_Master.mp4"
   ```
2. **全幕总合体（全部幕审完后）**：本机用 `ffmpeg -f concat -safe 0 -i list.txt -c copy` 10 秒即可将各幕 2K 母带无损合体为完整大电影（0 云端 GPU 算力消耗）。
3. **释放云端算力**：征得用户同意停机后，在 Colab 执行 `from google.colab import runtime; runtime.unassign()`（或终止对应云端 GPU 实例）并确认通道下线，彻底停止扣费。
