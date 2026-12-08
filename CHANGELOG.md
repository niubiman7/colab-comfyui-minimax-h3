# Changelog

All notable changes to `colab-comfyui-minimax-h3` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
