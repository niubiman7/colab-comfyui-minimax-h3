# 模板 A：独立装机对话（推荐全程使用轻量 / 标准档模型）

> **适用场景**：新开启一台 Google Colab L4/A100 运行时（或旧运行时被回收后重装）。将装机与开拍解耦，避免 60 GiB 模型下载日志与排障记录污染后续多集制片上下文。
> **使用方法**：先在 Colab 切好 L4/A100 GPU，再新开一条干净对话，把下方虚线内内容复制发送（替换 `<项目目录>` 与 `<锚点图清单>`）。

---

用 `colab-comfyui-minimax-h3` 技能在 Google Colab L4/A100 上完成云端制片环境装机。本对话**只负责装机与状态落盘**，不写分镜提示词、不生成视频。目标：≤ 10 次调用完成。

## 一、最小读档边界
仅读取 `SKILL.md`（装机相关章节），禁止读取剧本、总纲、`references/`（除非装机报错）或 ComfyUI `/object_info`。

## 二、执行步骤
1. **连接与硬件核验（1 个 Cell）**：
   - 调用 `open_colab_browser_connection` 建立连接。
   - 用 1 个 Cell 一次性检查：GPU 型号与显存、`/content/ComfyUI` 是否存在、`127.0.0.1:8188/system_stats` 与文件桥 `/x/health` 是否存活。
   - 若 GPU 非 L4/A100，立即停止并告知我；若 ComfyUI 与文件桥均已存活，直接跳至步骤 4。
2. **后台装机（1 个 Cell，严禁阻塞）**：
   - 优先使用 1 行命令在云端拉取或更新仓库（避免将 5 个脚本源码写入 Cell 消耗额度）：
     `git clone --depth 1 https://github.com/niubiman7/colab-comfyui-minimax-h3.git /content/h3_skill`（若 `/content/h3_skill` 已存在则改为 `git -C /content/h3_skill pull --ff-only`）。
   - 设置 `H3_PROFILE=auto`（默认按显存自动三档分档：L4 <35 GiB 走 `l4` 兼容档；A100-40G 35–70 GiB 走 `a100_40g` 黄金高配速跑档；A100-80G ≥70 GiB 走 `a100_hq` 满血 BF16 档）、`ENABLE_FL2VA=1`（多集连拍建议开启；如全片纯 Ref2VA 可设为 `0`）与 `FETCH_CJK_FONT=1`，通过 `subprocess.Popen(..., start_new_session=True)` 后台运行 `/content/h3_skill/scripts/colab_bootstrap.py`，日志写入 `/content/bootstrap.log`。
   - 仅设 **1 次** 定时唤醒（约 12–15 分钟），中途不要轮询。
3. **装机校验（1 个 Cell）**：
   - 仅打印 `/content/bootstrap.log` 末尾 30 行，核验 `8188` 端口与文件桥存活状态；未完成则再设 1 次唤醒。
4. **上传定妆锚点图**：
   - 在 Cell 中读取 `/content/gradio_bridge_url.txt` 与 `/content/gradio_bridge_token.txt`（令牌文件禁止经 `/x/dl` 远程读取）。
   - 用 `curl`（Windows PowerShell 用 `curl.exe`）通过 `/x/upload` 将 `<项目目录>/assets/` 下的无字单人正视图上传至 `/content/ComfyUI/input/`，并在云端 `ls` 核验。
5. **写入交接状态文件并结束**：
   - 在 `<项目目录>/colab_state.json` 写入交接状态（格式参考 `examples/colab_state.example.json`），切勿提交该文件至 Git。
   - 中文简短汇报「装机完成」、GPU 型号与 `bridge_url`，并提醒我 GPU 已开始计费、尽快新开对话使用模板 B 开拍。
