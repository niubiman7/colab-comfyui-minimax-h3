# Changelog

All notable changes to `colab-comfyui-minimax-h3` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.2.0] - 2026-12-17

### Summary
聚焦 **MiniMax-H3 云端部署与推理流程升级**：将 `H3_PROFILE=auto` GPU 显存自适配体系由双档升级为**三档（L4 / A100-40G / A100-80G）**，为 Colab / 云端 A100-40G 新增专属 **`a100_40g` 黄金高配速跑档**，在不触发 40G OOM 的前提下将文本编码器与视频 VAE 提升至与 80G 满血档同级（原生 INT8 32B + FP16 Video VAE）；本版本不涉及记忆库改动。

### Added
- **A100-40G 黄金高配速跑档（`scripts/colab_bootstrap.py` / `scripts/comfy_h3_client.py`）**：
  - `MODEL_PROFILES` 与 `_PROFILE_DEFAULTS` 新增 `a100_40g` 档位（`minimax_h3_ref2va_pruned_int8_convrot` DiT 常驻 HBM2 零 offload + 原生 INT8 `qwen3vl_32b_minimax_h3_int8_convrot` + 无量化 `minimax_h3_video_vae_fp16` + `audio_vae_fp32`）；
  - `resolve_h3_profile()` 更新为三档自动判定：`VRAM >= 70000 MiB` → `a100_hq`、`35000 <= VRAM < 70000 MiB` → `a100_40g`、`< 35000 MiB` → `l4`，支持通过 `H3_PROFILE=a100_40g` / `40g` / `a100-40g` 显式覆盖；
  - `resolve_active_models()` 同步支持 `a100_40g` 的环境变量、`h3_profile.json` 读取与磁盘权重自动匹配识别。

### Changed & Fixed
- **空目录与缺失权重回退加固（`scripts/comfy_h3_client.py`）**：修复当 `H3_PROFILE=a100_40g` 且本地/云端模型目录尚未落盘权重时错误回退为 `a100_hq`（`pruned_bf16`）的边界问题，改为按 `a100_40g -> l4 -> a100_hq` 安全兜底并最终返回 `a40_name`。
- **H3 部署与推理文档同步（`SKILL.md` / `README.md` / `references/troubleshooting.md` / `examples/prompt_a_bootstrap.example.md`）**：升级至 `v2.2.0` 三档硬件选型矩阵（含 A100-40G 实测峰值 VRAM `~36.9/40 GiB`、热缓存 `124f r2v` `85–100s` 数据）与装机示例参数。

## [2.1.0] - 2026-12-17

### Summary
新增 **GPU 显存自适配双档模型体系（`H3_PROFILE=auto`）** 与 **脱敏泛化版外挂导演记忆库大扩充**：支持在 A100-80G 上自动启用满血 `pruned_bf16` + 原生 INT8 文本编码器 + `FP16` 视频 VAE（L4 与 A100-40G 保持安全低配兼容档零 OOM），并纳入 2D/3D 五大打斗流派档案、10 维度三平台短语词典与 14 条高频翻车错题规范。

### Added
- **硬件显存自适配双档模型（`scripts/colab_bootstrap.py` / `scripts/comfy_h3_client.py`）**：
  - 新增 `H3_PROFILE=auto`（可手动指定 `l4` 或 `a100_hq`）与 `COMFY_EXTRA_ARGS`：当检测到 GPU 显存 `>= 70000 MiB`（A100-80G）时，自动拉取满血无量化 **`pruned_bf16`** DiT + 原生 INT8 **`qwen3vl_32b_minimax_h3_int8_convrot`** + **`minimax_h3_video_vae_fp16`** 消除暗部及光滑表面量化色带；L4（23 GiB）与 A100-40G（40 GiB）自动走 `l4` 兼容档防止 OOM；
  - 若在 A100-80G 上显式设 `H3_PROFILE=l4` 追求极致生成速度，自动为 ComfyUI 追加 `--highvram` 实现全模型常驻显存；
  - 装机完成后落盘 `{WORK_ROOT}/h3_profile.json` 元数据；`comfy_h3_client.py` 新增 `resolve_active_models()` 按环境变量 > `h3_profile.json` > 磁盘实际权重自动匹配并在缺少高配权重时无缝回退至 `l4` 兼容权重。
- **外挂导演技法记忆库扩充（通用脱敏版 `memory/`）**：
  - 新增 `memory/patterns/combat_style_archetypes.md`（2D 现代平涂赛璐璐写实国术拆招流 vs 国风泼墨粗线条高武元素爆发流）与 `memory/patterns/combat_3d_toy_and_vfx.md`（3D Q 版潮玩短肢体旋风流、高光泽粘稠流体弹幕流与 3D 零肉搏冷兵器拼刀拉距流）；
  - 升级 `memory/patterns/combat_speed_ramp.md`、`memory/patterns/camera_and_lighting.md`（增补寸劲波峰、断崖 3–4s 升格+视静音爆、后期黑白冲击闪帧、正反打流体隔离及 30°–60° 安全环绕角规范）；
  - 升级 `memory/pitfalls/common_failure_modes.md` 至 14 条错题（纳入 `Ref2VA+FL2VA` 10 秒双联无缝接力、无嘴面屏锁死、帽饰大小惯性分级防吞脸、`Ref2VA` 前景挡位破居中惯性、高饱和透明容器/光束防串色及 2K 多帧复检）；
  - 升级 `memory/templates/platform_snippets.json` 至 10 大维度（覆写 `minimax_h3` / `google_flow_veo3` / `seedance2_5` 原生合规词组）并更新 `memory/index.json`（v2.1）。

### Changed
- **批跑轮询提速（`scripts/batch_produce.py`）**：默认 `--poll-interval` 从 `10s` 缩短为 `3s`，进一步减少单镜完成后的等待空耗。
- **文档与忽略清单同步升级**：同步更新 `SKILL.md`（v2.1）、`README.md`、`references/troubleshooting.md`、`examples/prompt_a_bootstrap.example.md` 中的双档硬件矩阵与部署参数说明；`.gitignore` 补充排除运行时元数据 `h3_profile.json`。

## [2.0.0] - 2026-12-09

### Summary
正式融合**本地零 GPU 参考视频量化拆解引擎**与**分层外挂导演技法记忆库（Single Source of Truth）**，在保留低额度云端直拉与声明式批跑架构的基础上，将制片能力扩展至“拆片学习 ➔ 跨平台技法沉淀（MiniMax H3 / Google Flow / Seedance）➔ 按需检索写分镜 ➔ 翻车错题迭代”完整闭环，同时涵盖打斗变速、爱情情感文戏等全题材导演支持。

### Added
- **本地参考视频量化拆解引擎（`scripts/analyze_video.py`）**：
  - 零 GPU 依赖（仅 `OpenCV` + `ffmpeg` + `Pillow`，2–10 秒跑完高光片段）：自动计算切镜（含低通模糊防高速纹理误报）、Farneback 光流运动强度曲线（识别爆发加速区 `BURST` 与顿帧/升格谷 `HIT-STOP`）及音频 50ms RMS 包络（识别爆点与静音抽空区 `VACUUM`）；
  - 输出紧凑 `metrics.json`、双轨可视化曲线图 `motion_curve.png` 与事件对齐 `keyframe_strip.jpg`（自动控体积与自适应竖屏不压扁），并支持基于 `SHA256` 与起止区间的 `--registry` 去重台账。
- **分层轻量化外挂导演记忆库（`memory/`）**：
  - `memory/index.json`（仅 ~2 KB 路由索引，按标签按需加载 1–2 张卡片，严禁全量读取）与 `memory/analyzed_videos.json`；
  - 预置跨题材基础卡片：`memory/patterns/combat_speed_ramp.md`（打斗变速四拍模型与声场抽空牵引）、`memory/patterns/camera_and_lighting.md`（运镜联动与 180° 轴线光影）、`memory/patterns/emotion_and_dialogue.md`（爱情/情感文戏微表情三步递进与台词留白）；
  - 预置跨平台错题本与词典：`memory/pitfalls/common_failure_modes.md` 与 `memory/templates/platform_snippets.json`（覆盖 `minimax_h3` / `google_flow_veo3` / `seedance2_5` 五维原生短语）。
- **独立拆片学习模板（`examples/prompt_c_study_ref.example.md`）**：
  - 固化「拆片（模板 C）/ 装机（模板 A）/ 批跑开拍（模板 B）」三段会话隔离，拆片图不带入后续拍片对话。

### Changed
- **架构设计说明与 Token 成本透明化（`SKILL.md` / `README.md`）**：
  - 详述为何拒绝将 40–60 GiB 基础大模型塞入 Google Drive、为何采用本地 CPU 量化 + 分层索引按需加载，并附上各场景真实文件体积与 Token 开销说明；
  - 升级 SOP：增加前置可选「阶段 0：参考视频拆解学习与技法入库」，并在阶段 4 写 `shots.json` 前按需检索 `memory/index.json`、在阶段 5 质检返工时补充错题入库闭环；
  - 同步更新 `examples/prompt_b_produce.example.md` 的读档边界与错题沉淀流程。
- **`.gitignore` 排除加固**：新增 `video_refs/` 与 `_analysis/`，避免本地大体积参考视频及分析图误入仓库。

## [1.1.0] - 2026-12-08

### Summary
聚焦**低额度大规模制片**与**多集连续生产稳定性**：新增云端声明式批跑引擎、装机/开拍两段式状态交接协议以及一次性轻量子智能体质检闭环，将单集（6 镜 30s 真 2K 成片）的大模型交互从 ~80+ 次压至约 15–20 轮（高推理模型仅需 2–3 轮，单集总额度直降 75%–90%），并修复新版 ComfyUI 下 FL2VA 节点误选云端 API 节点报 `HTTP 400` 的关键缺陷。

### Added
- **云端声明式批跑引擎（`scripts/batch_produce.py`）**：
  - 读取 `shots.json` 在云端后台顺序提交 `Ref2VA`/`FL2VA`、本地轮询 `/history`、自动执行 `ffprobe` 与 `volumedetect` 体检、自动抽取跨镜/跨集连戏帧；
  - 全部完成后自动拼接 1 张默认 `≤ 700 KB` 的清晰总览质检图（N 行 × 4 帧，单格 480px，自适应镜头宽高比防压扁）并原子写入精简 `status.json`；
  - 支持 `--only <ids>`（精确 `id` 与 1-based 序号双模式严格校验，杜绝模糊尾号误命中）与 `--seed-offset <n>` 精准单镜重拍并自动重拼总览图，支持 `--dry-run` 离线校验分镜清单；
  - 内置 `status.json` 跨集项目隔离与同批次上游连戏失败级联拦截（前置校验 `ComfyUI/input/` 参考图存在性，防止误用残留旧图）。
- **装机 / 开拍两段式解耦模板与状态协议（`examples/`）**：
  - 新增 `examples/colab_state.example.json`、`examples/shots.example.json`、`examples/prompt_a_bootstrap.example.md` 与 `examples/prompt_b_produce.example.md`；
  - 支持「一次装机、多集新对话接力开拍」，每集开拍先通过 `GET /x/health` 一键探活。
- **轻量子智能体质检规范**：在 `SKILL.md` 固化「单张总览图 + 一次性轻量（Flash）只读子智能体 5 项清单审图」流程，主对话零高清图片常驻。

### Changed
- **低额度制片铁律与模型分档策略（`SKILL.md` / `README.md`）**：
  - 明确高推理模型写全集分镜提示词、轻量/标准档模型执行装机/批跑/超分回传的分档协作模式；
  - 明确单集最小读档边界与禁止拉取整份 `/object_info` / 大段日志的上下文瘦身规范。
- **故障排查速查表升级（`references/troubleshooting.md`）**：
  - 新增第 10–13 条排障方案：FL2VA 云端 API 节点冲突、Colab Cell 打印 base64 大图导致 WebSocket 断连、插件内嵌 MCP 命名超 64 字符上限、Windows 多 Chrome Profile 定向授权。
- **`.gitignore` 安全加固**：补充排除 `colab_state.json` 与 `*_status.json`，防止含 `bridge_token` 的运行时状态误入版本库。

### Fixed
- **修复 `scripts/comfy_h3_client.py` 中 `submit_fl2v()` 误命中云端付费 API 节点导致 `HTTP 400`**：
  - `_resolve_fl2v_node()` 现优先绑定官方本地节点 `MiniMaxH3ImageToVideo`，并通过本地输入输出签名（必需 `clip`/`vae` 输入 + `LATENT` 输出）及云端节点黑名单彻底排除 `ComfyCloud*`、`*Node`、`api_node` 等云端 API 节点；
  - `submit_fl2v()` 改为按节点实际输入签名动态传入 `audio_vae` 与首尾帧键（优先 `first_frame`/`last_frame`，兼容 `first_image`/`last_image`），并剔除未声明键。

## [1.0.0] - 2026-12-07

### Added
- 初始开源版本发布：包含 7 阶段端到端制片 SOP（`SKILL.md`）、跨镜头一致性手册（`references/consistency-and-prompting.md`）、GPU 选型与 9 大排障速查（`references/troubleshooting.md`）、云端一键部署与 Token 鉴权文件桥（`scripts/colab_bootstrap.py`）、ComfyUI MiniMax-H3 客户端（`scripts/comfy_h3_client.py`）、FP16 `realesr-general-x4v3` 真 2K 超分与 `-16 LUFS` 交付（`scripts/upscale_2k_master.py`）以及 Sobel 逐帧跟踪 2K 矢量立牌贴印（`scripts/overlay_tracked_plaque_2k.py`）。
