"""
Colab / 云端 GPU 一键后台部署脚本（0 本机流量，支持 L4/A100 推理与 T4 纯 2K 超分）

用法：在云端 Jupyter / Colab 单元格中写入并以后台独立会话启动（避免 MCP 180s 超时）：
    subprocess.Popen([sys.executable, "/content/bootstrap.py"],
                     stdout=open("/content/bootstrap.log", "w"),
                     stderr=subprocess.STDOUT, start_new_session=True)

常用环境变量（均带通用默认值，可适配 Colab / RunPod / AutoDL / Kaggle）：
    COLAB_H3_ROOT= /content          工作根目录（默认 /content）
    COMFY_PORT=8188                  ComfyUI 监听端口（仅绑定 127.0.0.1）
    BRIDGE_PORT=7861                 Gradio 双向文件桥本地监听端口
    ENABLE_FL2VA=0                   设为 1 时额外拉取 FL2VA + 8步 LoRA（纯远景空镜）
    SKIP_H3_MODELS=0                 设为 1 时跳过 H3 权重与 ComfyUI（适合 T4 纯 2K 超分）
    H3_PROFILE=auto                  硬件模型分档：auto（>=70GiB->a100_hq | 35-70GiB->a100_40g | <35GiB->l4）| l4 | a100_40g | a100_hq
    COMFY_EXTRA_ARGS=""              可选透传给 ComfyUI main.py 的额外参数（如 --highvram）
    FETCH_CJK_FONT=1                 设为 1 时自动拉取思源宋体加粗用于真 2K 中文字幕
    BRIDGE_TOKEN=<auto>              文件桥鉴权令牌；未设置时自动随机生成并存入 gradio_bridge_token.txt
"""
import json
import os
import secrets
import shlex
import subprocess
import sys
import time
import urllib.request

os.environ["HF_XET_HIGH_PERFORMANCE"] = "1"

WORK_ROOT = os.path.realpath(os.environ.get("COLAB_H3_ROOT", "/content"))
COMFY_PORT = int(os.environ.get("COMFY_PORT", "8188"))
BRIDGE_PORT = int(os.environ.get("BRIDGE_PORT", "7861"))
ENABLE_FL2VA = os.environ.get("ENABLE_FL2VA", "0") == "1"
SKIP_H3_MODELS = os.environ.get("SKIP_H3_MODELS", "0") == "1"
FETCH_CJK_FONT = os.environ.get("FETCH_CJK_FONT", "1") == "1"
H3_PROFILE_RAW = os.environ.get("H3_PROFILE", "auto").strip().lower()
COMFY_EXTRA_ARGS = os.environ.get("COMFY_EXTRA_ARGS", "").strip()
BRIDGE_TOKEN = os.environ.get("BRIDGE_TOKEN") or secrets.token_urlsafe(24)

MODEL_PROFILES = {
    "l4": {
        "label": "L4 兼容低配档（INT8剪枝DiT + NVFP4文本编码器 + INT8视频VAE）",
        "ref2va_unet": "diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors",
        "fl2va_unet": "diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        "text_encoder": "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
        "video_vae": "vae/minimax_h3_video_vae_int8_convrot.safetensors",
        "audio_vae": "vae/minimax_h3_audio_vae_fp32.safetensors",
        "ref2v_lora": "loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
        "fl2v_lora": "loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
    },
    "a100_40g": {
        "label": "A100-40G 黄金高配速跑档（INT8常驻DiT + 原生INT8 32B文本编码器 + FP16视频VAE）",
        "ref2va_unet": "diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors",
        "fl2va_unet": "diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        "text_encoder": "text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
        "video_vae": "vae/minimax_h3_video_vae_fp16.safetensors",
        "audio_vae": "vae/minimax_h3_audio_vae_fp32.safetensors",
        "ref2v_lora": "loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
        "fl2v_lora": "loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
    },
    "a100_hq": {
        "label": "A100-80G 满血高配档（BF16无量化DiT + 原生INT8文本编码器 + FP16视频VAE）",
        "ref2va_unet": "diffusion_models/minimax_h3_ref2va_pruned_bf16.safetensors",
        "fl2va_unet": "diffusion_models/minimax_h3_fl2va_pruned_bf16.safetensors",
        "text_encoder": "text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
        "video_vae": "vae/minimax_h3_video_vae_fp16.safetensors",
        "audio_vae": "vae/minimax_h3_audio_vae_fp32.safetensors",
        "ref2v_lora": "loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
        "fl2v_lora": "loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
    },
}


def detect_gpu_vram_mib() -> int:
    """读取首张 GPU 总显存（MiB），检测失败时返回 0。"""
    raw = subprocess.getoutput(
        "nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits"
    ).strip()
    first = raw.splitlines()[0].strip() if raw else ""
    try:
        return int(float(first))
    except ValueError:
        return 0


def resolve_h3_profile() -> tuple[str, dict]:
    """根据环境变量 H3_PROFILE 与 GPU 显存自动决策使用 l4 / a100_40g / a100_hq 档位。"""
    req = H3_PROFILE_RAW
    if req in ("a100", "hq", "a100_hq", "high"):
        return "a100_hq", MODEL_PROFILES["a100_hq"]
    if req in ("a100_40g", "40g", "a100-40g"):
        return "a100_40g", MODEL_PROFILES["a100_40g"]
    if req in ("l4", "low", "compat"):
        return "l4", MODEL_PROFILES["l4"]
    vram_mib = detect_gpu_vram_mib()
    # >=70GiB (A100-80G): 满血 BF16；35-70GiB (A100-40G): INT8常驻DiT + 原生INT8 32B + FP16 VAE；<35GiB (L4): 兼容低配档
    if vram_mib >= 70000:
        return "a100_hq", MODEL_PROFILES["a100_hq"]
    if vram_mib >= 35000:
        return "a100_40g", MODEL_PROFILES["a100_40g"]
    return "l4", MODEL_PROFILES["l4"]


def check_gpu_compatibility():
    """检测云端 GPU 类型；若在 T4 上未开启 SKIP_H3_MODELS 则输出醒目硬件告警。"""
    gpu_info = subprocess.getoutput(
        "nvidia-smi --query-gpu=name,memory.total --format=csv,noheader"
    ).strip()
    print(f"[GPU] Detected: {gpu_info}", flush=True)
    if "T4" in gpu_info.upper() and not SKIP_H3_MODELS:
        print(
            "\n" + "!" * 72 + "\n"
            "[WARNING] 检测到 Tesla T4（无硬件 bfloat16，显存 15 GiB）。\n"
            "  MiniMax-H3 官方仅支持 [bfloat16, float32]，在 T4 上运行会全屏 NaN 或 OOM。\n"
            "  - 若需生成视频：请切换运行时为 L4 (>=22 GiB) 或 A100 GPU。\n"
            "  - 若仅需用 T4 跑 2K 超分：请设置环境变量 SKIP_H3_MODELS=1。\n"
            + "!" * 72 + "\n",
            flush=True,
        )


def download_with_fallback(urls: list, dst_path: str, min_bytes: int, reject_html: bool = True):
    """使用 curl -fsSL 从多个候选源下载文件，防止 404 HTML 页静默落盘。"""
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    for url in urls:
        tmp = dst_path + ".tmp"
        if os.path.exists(tmp):
            os.remove(tmp)
        res = subprocess.run(["curl", "-fsSL", "-o", tmp, url], check=False)
        if res.returncode != 0 or not os.path.exists(tmp):
            continue
        size = os.path.getsize(tmp)
        if size < min_bytes:
            os.remove(tmp)
            continue
        if reject_html:
            with open(tmp, "rb") as f:
                head = f.read(128).lstrip().lower()
            if head.startswith(b"<!doctype") or head.startswith(b"<html"):
                os.remove(tmp)
                continue
        os.replace(tmp, dst_path)
        return
    raise RuntimeError(f"Failed to download valid artifact for {dst_path} from {urls}")


def write_bridge_token(token_file: str, token: str):
    """以 0o600 权限安全写入文件桥随机鉴权令牌。"""
    fd = os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(token)
    try:
        os.chmod(token_file, 0o600)
    except OSError:
        pass


def main():
    t0 = time.time()
    os.makedirs(WORK_ROOT, exist_ok=True)
    os.makedirs(os.path.join(WORK_ROOT, "models_upscale"), exist_ok=True)
    os.makedirs(os.path.join(WORK_ROOT, "fonts"), exist_ok=True)
    os.makedirs(os.path.join(WORK_ROOT, "out_2k"), exist_ok=True)

    check_gpu_compatibility()

    comfy_dir = os.path.join(WORK_ROOT, "ComfyUI")
    if not SKIP_H3_MODELS:
        print("[1/5] Cloning ComfyUI...", flush=True)
        if not os.path.exists(comfy_dir):
            subprocess.run(
                ["git", "clone", "--depth", "1", "https://github.com/comfyanonymous/ComfyUI.git", comfy_dir],
                check=True,
            )
    else:
        print("[1/5] SKIP_H3_MODELS=1: skipping ComfyUI clone.", flush=True)

    print("[2/5] Installing Python dependencies...", flush=True)
    pip_pkgs = [
        sys.executable, "-m", "pip", "install", "-q",
        "huggingface_hub", "hf_xet", "spandrel", "gradio", "python-multipart",
    ]
    req_txt = os.path.join(comfy_dir, "requirements.txt")
    if not SKIP_H3_MODELS and os.path.isfile(req_txt):
        pip_pkgs.extend(["-r", req_txt])
    subprocess.run(pip_pkgs, check=True)
    print(f"  deps done at {time.time() - t0:.1f}s", flush=True)

    print("[3/5] Downloading upscaler/font & starting secured Gradio file bridge...", flush=True)
    esr_path = os.path.join(WORK_ROOT, "models_upscale", "realesr-general-x4v3.pth")
    if not os.path.exists(esr_path) or os.path.getsize(esr_path) < 1_000_000:
        download_with_fallback(
            [
                "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth",
            ],
            esr_path,
            min_bytes=1_000_000,
            reject_html=True,
        )

    if FETCH_CJK_FONT:
        font_path = os.path.join(WORK_ROOT, "fonts", "NotoSerifSC-Bold.otf")
        if not os.path.exists(font_path) or os.path.getsize(font_path) < 1_000_000:
            download_with_fallback(
                [
                    "https://cdn.jsdelivr.net/gh/googlefonts/noto-cjk@main/Serif/OTF/SimplifiedChinese/NotoSerifCJKsc-Bold.otf",
                    "https://github.com/googlefonts/noto-cjk/raw/main/Serif/OTF/SimplifiedChinese/NotoSerifCJKsc-Bold.otf",
                ],
                font_path,
                min_bytes=1_000_000,
                reject_html=True,
            )

    token_file = os.path.join(WORK_ROOT, "gradio_bridge_token.txt")
    bridge_url_file = os.path.join(WORK_ROOT, "gradio_bridge_url.txt")
    bridge_script = os.path.join(WORK_ROOT, "file_bridge.py")
    bridge_log = os.path.join(WORK_ROOT, "file_bridge.log")
    write_bridge_token(token_file, BRIDGE_TOKEN)

    bridge_code = f'''
import hmac
import os
import time
import gradio as gr
from fastapi import File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

WORK_ROOT = os.path.realpath({WORK_ROOT!r})
TOKEN_FILE = os.path.realpath({token_file!r})
BRIDGE_PORT = {BRIDGE_PORT}

with open(TOKEN_FILE, "r", encoding="utf-8") as tf:
    BRIDGE_TOKEN = tf.read().strip()


def _verify_token(x_bridge_token: str | None, token: str | None):
    supplied = x_bridge_token or token or ""
    if not BRIDGE_TOKEN or not hmac.compare_digest(supplied, BRIDGE_TOKEN):
        raise HTTPException(status_code=401, detail="Unauthorized: invalid or missing X-Bridge-Token")


def _safe_path(raw_path: str) -> str:
    candidate = raw_path if os.path.isabs(raw_path) else os.path.join(WORK_ROOT, raw_path)
    real = os.path.realpath(candidate)
    if not (real == WORK_ROOT or real.startswith(WORK_ROOT + os.sep)):
        raise HTTPException(status_code=403, detail="Forbidden: path escapes WORK_ROOT")
    if real == TOKEN_FILE:
        raise HTTPException(status_code=403, detail="Forbidden: token file cannot be accessed remotely")
    return real


with gr.Blocks() as demo:
    gr.Markdown("Colab High-Speed File Bridge (Token Protected)")

app, local_url, share_url = demo.launch(
    server_name="127.0.0.1",
    server_port=BRIDGE_PORT,
    share=True,
    prevent_thread_lock=True,
    quiet=True,
)


@app.get("/x/health")
def health():
    return {{"ok": True, "auth_required": True}}


@app.post("/x/upload")
async def upload(
    dest: str = Form(...),
    file: UploadFile = File(...),
    x_bridge_token: str | None = Header(default=None),
    token: str | None = Query(default=None),
):
    _verify_token(x_bridge_token, token)
    safe_dest = _safe_path(dest)
    os.makedirs(os.path.dirname(safe_dest), exist_ok=True)
    with open(safe_dest, "wb") as f:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
    return {{"ok": True, "dest": safe_dest, "size": os.path.getsize(safe_dest)}}


@app.get("/x/dl")
def download(
    path: str,
    x_bridge_token: str | None = Header(default=None),
    token: str | None = Query(default=None),
):
    _verify_token(x_bridge_token, token)
    safe_src = _safe_path(path)
    if not os.path.isfile(safe_src):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(safe_src, filename=os.path.basename(safe_src))


with open({bridge_url_file!r}, "w", encoding="utf-8") as f:
    f.write(share_url or "")

while True:
    time.sleep(60)
'''
    with open(bridge_script, "w", encoding="utf-8") as f:
        f.write(bridge_code)
    subprocess.run(["pkill", "-f", bridge_script], stderr=subprocess.DEVNULL)
    subprocess.Popen(
        [sys.executable, bridge_script],
        stdout=open(bridge_log, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    if not SKIP_H3_MODELS:
        profile_name, prof = resolve_h3_profile()
        print(f"[4/5] Downloading MiniMax-H3 models [profile={profile_name}: {prof['label']}]...", flush=True)
        from huggingface_hub import hf_hub_download

        repo = "Comfy-Org/MiniMax-H3"
        model_base = os.path.join(comfy_dir, "models")
        hf_cache = os.path.join(WORK_ROOT, "hf_cache")
        files = [
            (prof["ref2va_unet"], f"{model_base}/diffusion_models"),
            (prof["video_vae"], f"{model_base}/vae"),
            (prof["audio_vae"], f"{model_base}/vae"),
            (prof["ref2v_lora"], f"{model_base}/loras"),
            (prof["text_encoder"], f"{model_base}/text_encoders"),
        ]
        if ENABLE_FL2VA:
            files.extend([
                (prof["fl2va_unet"], f"{model_base}/diffusion_models"),
                (prof["fl2v_lora"], f"{model_base}/loras"),
            ])

        for rel, out_dir in files:
            os.makedirs(out_dir, exist_ok=True)
            fname = os.path.basename(rel)
            dst = os.path.join(out_dir, fname)
            ts = time.time()
            p = hf_hub_download(repo_id=repo, filename=rel, local_dir=hf_cache)
            if os.path.islink(dst) or os.path.exists(dst):
                os.remove(dst)
            os.symlink(os.path.abspath(p), dst)
            print(f"  DONE {fname} ({os.path.getsize(dst) / 1024**3:.2f} GiB) in {time.time() - ts:.1f}s", flush=True)

        profile_meta_path = os.path.join(WORK_ROOT, "h3_profile.json")
        profile_meta = {
            "profile": profile_name,
            "label": prof["label"],
            "vram_mib": detect_gpu_vram_mib(),
            "enable_fl2va": ENABLE_FL2VA,
            "models": {
                "ref2va_unet": os.path.basename(prof["ref2va_unet"]),
                "fl2va_unet": os.path.basename(prof["fl2va_unet"]),
                "text_encoder": os.path.basename(prof["text_encoder"]),
                "video_vae": os.path.basename(prof["video_vae"]),
                "audio_vae": os.path.basename(prof["audio_vae"]),
                "ref2v_lora": os.path.basename(prof["ref2v_lora"]),
                "fl2v_lora": os.path.basename(prof["fl2v_lora"]),
            },
        }
        with open(profile_meta_path, "w", encoding="utf-8") as pf:
            json.dump(profile_meta, pf, ensure_ascii=False, indent=2)

        print(f"[5/5] Launching ComfyUI (native bf16, profile={profile_name})...", flush=True)
        comfy_main = os.path.join(comfy_dir, "main.py")
        comfy_log = os.path.join(WORK_ROOT, "comfyui.log")
        subprocess.run(["pkill", "-f", comfy_main], stderr=subprocess.DEVNULL)
        time.sleep(1)
        comfy_cmd = [sys.executable, comfy_main, "--listen", "127.0.0.1", "--port", str(COMFY_PORT)]
        if COMFY_EXTRA_ARGS:
            comfy_cmd.extend(shlex.split(COMFY_EXTRA_ARGS))
        elif profile_name == "l4" and detect_gpu_vram_mib() >= 70000:
            # 若用户在 A100-80G 上手动指定 l4 极速低配档，58G 全模型可直接常驻显存
            comfy_cmd.append("--highvram")
        subprocess.Popen(
            comfy_cmd,
            cwd=comfy_dir,
            stdout=open(comfy_log, "w", encoding="utf-8"),
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        for _ in range(60):
            try:
                if urllib.request.urlopen(f"http://127.0.0.1:{COMFY_PORT}/system_stats", timeout=2).status == 200:
                    break
            except Exception:
                time.sleep(1)
    else:
        print("[4/5] & [5/5] SKIP_H3_MODELS=1: skipped H3 model download & ComfyUI launch.", flush=True)

    b_url = ""
    for _ in range(30):
        if os.path.exists(bridge_url_file):
            with open(bridge_url_file, "r", encoding="utf-8") as bf:
                u = bf.read().strip()
            if u.startswith("http"):
                b_url = u
                break
        time.sleep(1)

    print(
        f"BOOTSTRAP_COMPLETE in {time.time() - t0:.1f}s | "
        f"WORK_ROOT={WORK_ROOT} | BRIDGE={b_url} | TOKEN_FILE={token_file}",
        flush=True,
    )


if __name__ == "__main__":
    main()
