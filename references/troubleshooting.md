# 硬件矩阵、报错根因与避坑速查表

以下全部结论均来自云端 GPU（Google Colab L4/T4/A100）实测与排障沉淀，执行任务遇到异常时按表秒级定位。

---

## 一、云端 GPU 选型与实测性能矩阵

| GPU 型号 | 显存 / 推荐内存 | 原生 `bf16` | MiniMax-H3 `Ref2VA` (`1280×736`, 4 步) | `realesr-general-x4v3` 2K 超分 | 适用结论 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **NVIDIA L4** | `23 GiB` / `52 GiB` | 支持（Ada `sm_89`） | **黄金性价比（自动走 `H3_PROFILE=l4` 兼容档）**：`pruned_int8_convrot` + `nvfp4_awq` + `vae_int8`；124f≈3.5分、175f≈6分（峰值 VRAM 22.2 GiB，零 OOM） | **`5.3–5.6 fps`**（占 1.5 GiB，`batch_size=2`） | **日常性价比主力** |
| **NVIDIA A100-80G** | `80 GiB` / `167 GiB` | 支持（Ampere `sm_80`） | **画质满血首选（自动走 `H3_PROFILE=a100_hq` 高配档）**：`pruned_bf16`（37.46G 无量化 DiT）+ `qwen3vl_32b_int8_convrot`（25.28G 原生 INT8，告别 `nvfp4` 模拟）+ `video_vae_fp16`（4.85G 消色带）；若显式设 `H3_PROFILE=l4` 则自动加 `--highvram` 极速跑（124f `r2v` 实测 ~1.5 分） | **`10–12+ fps`**（`batch_size=4~8`） | **80G 连拍画质首选** |
| **NVIDIA A100-40G** | `40 GiB` / `83 GiB` | 支持（Ampere `sm_80`） | **40G 黄金高配速跑档（自动走 `H3_PROFILE=a100_40g`）**：`pruned_int8_convrot` DiT（19.53G 常驻 HBM2 零 offload）+ `qwen3vl_32b_int8_convrot`（25.28G 原生 INT8）+ `video_vae_fp16`（4.85G 消色带）；实测峰值 VRAM ~36.9/40 GiB、热缓存 `124f r2v` 仅 **85–100s（~1.5 分/镜）** | **`10–12+ fps`**（`batch_size=8`） | **40G 速度画质最优解** |
| **Tesla T4（高 RAM）** | `15 GiB` / `50 GiB` | **不支持**（Turing `sm_75`） | **禁止用于 H3 生成**：官方硬编码 `[bf16, fp32]`；强开 `fp16` 会数值溢出全屏 NaN 致音频 `avcodec_send_frame() returned 22`；回退 `fp32` 仅 `8.1 TFLOPS` 且显存翻倍，720p 直接 OOM、单镜耗时 30–50 分钟 | **`5.0–6.2 fps`**（占 1.0 GiB，4 镜约 2.5 分钟） | **仅用于纯 2K 超分升级**（配合 `SKIP_H3_MODELS=1`），切勿用于 H3 视频生成 |

---

## 二、高频踩坑与秒级修复速查

### 1. 画面严重过曝发糊 / 色彩崩坏
- **现象**：4 步 Turbo LoRA 生成的画面发白过曝、轮廓糊成一团。
- **根因**：使用了 `scheduler="beta"`（与 4 步蒸馏 `v0.1` LoRA 的时间步分布不匹配），或 `BasicScheduler.model` 错误连到了 `LoraLoaderModelOnly` 之后。
- **修复**：`KSamplerSelect` 必须为 `res_multistep`，`BasicScheduler` 必须为 `scheduler="simple", steps=4, denoise=1.0`（FL2VA 为 `steps=8`），且 `BasicScheduler.model` 直接连到 `UNETLoader`（LoRA 之前）。

### 2. HuggingFace 下载报 404
- **现象 A**：下载 `split_files/diffusion_models/minimax_h3_...` 返回 404。
  - **修复**：`Comfy-Org/MiniMax-H3` 仓库直接是顶层目录 `diffusion_models/...`、`text_encoders/...`、`vae/...`、`loras/...`，**没有 `split_files/` 前缀**。
- **现象 B**：下载 `minimax_h3_fl2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors` 返回 404。
  - **修复**：4 步 FL2V LoRA 文件名含 `_768p_`，而 **8 步 FL2V LoRA 不含 `_768p_`**（精确名：`loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors`）。

### 3. `MiniMaxH3ReferenceToVideo` 多图参考不生效或报节点校验错
- **根因**：误写了 `image0` / `ref_image0` 等旧版键名。
- **修复**：ComfyUI v0.47+ 使用 `COMFY_AUTOGROW_V3` 模板，精确键名为 `ref_images.ref_image_0`、`ref_images.ref_image_1`、`ref_images.ref_image_2`（最多 0..8）。

### 4. `colab-mcp` 单元格执行报 3 分钟超时或初次 60 秒授权超时后永久断开
- **超时保护**：`colab-mcp` 单次 `run_code_cell` 上限 180 秒。耗时的 `pip install`、模型下载、批跑渲染与批量超分必须用 `subprocess.Popen(..., start_new_session=True)` 放后台，再定时唤醒轮询精简 `status.json` 或日志末尾。若万一触发 180 秒超时，先调用 `get_cells(includeOutputs=true)` 检查单元格是否其实已在云端跑完。
- **60 秒授权超时自愈**：若本机 `colab-mcp` 在 60 秒授权窗口超时后出现后续秒点允许却立刻断开，需检查 `colab_mcp/session.py` 中等待逻辑是否用 `asyncio.shield(self._start_task)` 保护（防止超时取消销毁后台代理任务），或升级 `colab-mcp` 并重启 MCP 连接。

### 5. GPU 2K 超分极慢或 `spandrel` 报错
- **报错 1**：`AttributeError: property 'model' of 'ImageModelDescriptor' object has no setter`
  - **修复**：调用 `desc.cuda().eval().half()` 原地转半精度，不要给 `desc.model` 重新赋值。
- **报错 2**：`RuntimeError: Inplace update to inference tensor outside InferenceMode is not allowed`
  - **修复**：后处理张量使用非原地 `.clamp(0.0, 1.0).mul(255.0).round()`，严禁 `.mul_()` / `.round_()`。
- **速度陷阱**：重型 23 层 `RealESRGAN_x4plus.pth` 在 L4 上跑 720p 仅 `0.29 fps`（4 镜要 42 分钟）。**必须改用 `realesr-general-x4v3.pth`（`SRVGGNetCompact`）**，整帧 `batch_size=2` 无拼缝实测 **`5.4 fps`**（提速 **18.5 倍**，4 镜仅需 2.5 分钟且锐度极高）。

### 6. 云端 2K 大视频（70–160 MB）回传本机极慢或中文名乱码
- **隧道限速**：部分免费隧道整体限速约 `100 KB/s`（多线程并发还会互相抢带宽超时）。**推荐使用 `gradio.live` 隧道**（端口 `7861` 挂载 FastAPI `/x/upload` 与 `/x/dl`），实测稳态 `0.6–4.6 MB/s`。
- **`HEAD` 请求陷阱**：FastAPI `@app.get("/x/dl")` 默认不响应 `HEAD`（`curl -sI` 返回 405）。下载校验应直接对照云端 `os.path.getsize()` 打印的精确字节数，配合 `curl -fsS -L -C - --max-time 300` 断点续传。
- **跨平台命令行与中文路径提示**：
  - **macOS / Linux**：直接使用系统 `curl` 下载即可；
  - **Windows 提示**：PowerShell 中内置 `curl` 是 `Invoke-WebRequest` 别名，**务必显式调用 `curl.exe`**；同时先下载为纯 ASCII 临时文件名（如 `master_tmp.mp4`），精确核对字节数一致后再重命名为中文文件名。若 PowerShell 中直接调用 `python` 命中 Microsoft Store 占位符，可改用系统完整路径 Python 或纯 PowerShell 原生命令 + `curl.exe`。

### 7. 场景实体立牌/品牌字母发糊、镂空重影或字迹杂乱
- **现象**：AI 在 720p 视频立牌上生成的英文/中文小字肉眼看虽拼写正确，但经 `realesr-general-x4v3` 4× 超分后，边缘灰阶过渡被超分网络锐化成黑灰镂空重影、锯齿或杂乱涂鸦。
- **修复**：改为「**纯白无字立牌生成 ➔ 先超真 2K ➔ OpenCV 逐帧平滑跟踪立牌四边 ➔ 真 2K 矢量贴印**」（使用 `scripts/overlay_tracked_plaque_2k.py`）。若立牌位于画面非正中区域，通过 `--roi`（如 `"0.29,0.58,0.68,0.97"`）指定初始框；若中间偶发 AI 自生涂鸦，可通过 `--ar-range` 微调左右干净边段采样区间。

### 8. 云端下载字体报 `PIL OSError: unknown file format`
- **根因**：部分 `github.com/google/fonts/raw/main/...` 静态路径变更后会返回 HTML 404 网页，被非 `-f` 参数的 `curl` 静默存成 `.ttf` 文件导致 FreeType 无法解析。
- **修复**：统一使用 `curl -fsSL` 并优先经 `cdn.jsdelivr.net/gh/google/fonts@main/...`（如 `ofl/poppins/Poppins-Bold.ttf`）下载，代码内调用 `ImageFont.truetype()` 实测验证后再入列。

### 9. 文件桥返回 `401 Unauthorized` 或 `403 Forbidden`
- **根因**：`colab_bootstrap.py` 为公网 `*.gradio.live` 文件桥强制启用了 **随机 Token 鉴权** 与 **`WORK_ROOT` 路径沙箱**，防止任意公网扫描读写。
- **修复**：
  - **`401 Unauthorized`**：从云端 `{WORK_ROOT}/gradio_bridge_token.txt` 读取令牌，在请求中附带请求头 `-H "X-Bridge-Token: <TOKEN>"`（或查询参数 `?token=<TOKEN>`）。
  - **`403 Forbidden`**：检查上传的 `dest` 或下载的 `path` 是否位于 `WORK_ROOT`（默认 `/content`）目录树之内；注意 `gradio_bridge_token.txt` 本身禁止通过 `/x/dl` 远程下载。

### 10. `submit_fl2v()` 提交报 `HTTP 400: Bad Request`
- **根因**：新版 ComfyUI 同时内置了云端付费 API 节点（如 `ComfyCloudMiniMaxH3FirstLastFrameToVideoNode`、`MiniMaxH3ImageToVideoNode`）与本地推理节点 `MiniMaxH3ImageToVideo`。旧版按类名模糊匹配会误选中云端节点，且传入了本地节点不声明的 `audio_vae` 字段。
- **修复**：升级至 `v1.1.0` 及以上的 `scripts/comfy_h3_client.py`（已内置 `LOCAL_FL2V_NODE = "MiniMaxH3ImageToVideo"`、云端 API 节点过滤以及按 `/object_info` 输入签名动态传参）。若云端存在旧版副本，用新版文件覆盖 `/content/h3_skill/scripts/comfy_h3_client.py` 即可。

### 11. Colab Cell 执行超时并伴随 MCP 断连（`Unknown tool: get_cells`）
- **根因**：在 Colab Cell 内将 2K 样张或高清图片编码为 base64 打印到 `stdout`，单条输出达数 MB，直接打爆 Colab WebSocket 输出通道导致浏览器会话断连。
- **修复**：严禁在 Cell 输出流打印高清图或整份 `/object_info` JSON；所有视频、2K 样张与总览质检图（≤ 200 KB）一律先落盘到 `/content/`，再由本机 `curl` 经鉴权文件桥拉取。

### 12. 将 `colab-mcp` 放入插件级配置后工具列表为空
- **根因**：部分客户端（如 Antigravity）会给插件内嵌的 MCP 服务器名拼接插件命名空间前缀（例如 `colab-comfyui-minimax-h3_colab-mcp`），导致工具全名（如 `..._open_colab_browser_connection`）超过 64 字符上限而被自动忽略。
- **修复**：将 `colab-mcp` 直接注册在智能体的**全局** `mcp_config.json`（而不是插件子目录内），保持短服务器名 `colab-mcp`。

### 13. Windows 多 Chrome 配置文件下授权弹错浏览器/错账号
- **现象**：调用 `open_colab_browser_connection` 时弹出未登录目标 Google 账号的默认浏览器或错误 Chrome Profile。
- **修复**：在 Chrome 用户目录的 `Local State` 文件中查出目标 Google 账号对应的 Profile 目录名（如 `Profile 2`），在 `mcp_config.json` 的启动命令中拦截 `webbrowser.open` / `open_new` / `open_new_tab`，定向调用 `chrome.exe --profile-directory=<ProfileName> <url>` 即可每次精准打开目标账号授权页。
