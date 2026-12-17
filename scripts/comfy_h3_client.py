"""
ComfyUI MiniMax-H3 通用制片提交、轮询质检与连戏锚点提取工具（运行于云端 GPU 环境）

黄金参数已固化：
- Ref2VA：1280x736、res_multistep + simple + 4 步 Turbo LoRA（BasicScheduler.model 连 UNETLoader）
- FL2VA：支持纯文生音视频 / 首尾帧音视频空镜（8 步 v1.0 Turbo LoRA，自动探测 ComfyUI 节点签名）
- 帧长网格：严格 17k + 5（24 fps：5s=124, 7s=175, 8s=192, 8.7s=209）
- 多图动态键名：ref_images.ref_image_0 / ref_image_1 / ref_image_2 ...

支持环境变量：
    COLAB_H3_ROOT=/content            工作根目录
    COMFY_PORT=8188                   ComfyUI 本地端口
    COMFY_BASE=http://127.0.0.1:8188  ComfyUI 完整服务地址
    H3_PROFILE=auto                   硬件分档（auto/l4/a100_40g/a100_hq）；auto 自动按 h3_profile.json 及本地已安装权重优先匹配
"""
import json
import os
import re
import subprocess
import time
import urllib.request

WORK_ROOT = os.path.realpath(os.environ.get("COLAB_H3_ROOT", "/content"))
COMFY_PORT = os.environ.get("COMFY_PORT", "8188")
COMFY_BASE = os.environ.get("COMFY_BASE", f"http://127.0.0.1:{COMFY_PORT}").rstrip("/")
COMFY_DIR = os.path.join(WORK_ROOT, "ComfyUI")
COMFY_OUT = os.path.join(COMFY_DIR, "output")
COMFY_IN = os.path.join(COMFY_DIR, "input")
COMFY_MODELS = os.path.join(COMFY_DIR, "models")
LAST_PID_FILE = os.path.join(WORK_ROOT, "last_pid.txt")
COMFY_LOG_FILE = os.path.join(WORK_ROOT, "comfyui.log")
PROFILE_META_FILE = os.path.join(WORK_ROOT, "h3_profile.json")

_PROFILE_DEFAULTS = {
    "l4": {
        "ref2va_unet": "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
        "fl2va_unet": "minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        "text_encoder": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
        "video_vae": "minimax_h3_video_vae_int8_convrot.safetensors",
        "audio_vae": "minimax_h3_audio_vae_fp32.safetensors",
        "ref2v_lora": "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
        "fl2v_lora": "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
    },
    "a100_40g": {
        "ref2va_unet": "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
        "fl2va_unet": "minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        "text_encoder": "qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
        "video_vae": "minimax_h3_video_vae_fp16.safetensors",
        "audio_vae": "minimax_h3_audio_vae_fp32.safetensors",
        "ref2v_lora": "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
        "fl2v_lora": "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
    },
    "a100_hq": {
        "ref2va_unet": "minimax_h3_ref2va_pruned_bf16.safetensors",
        "fl2va_unet": "minimax_h3_fl2va_pruned_bf16.safetensors",
        "text_encoder": "qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
        "video_vae": "minimax_h3_video_vae_fp16.safetensors",
        "audio_vae": "minimax_h3_audio_vae_fp32.safetensors",
        "ref2v_lora": "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
        "fl2v_lora": "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
    },
}


def resolve_active_models() -> dict:
    """按 H3_PROFILE 环境变量 > h3_profile.json > 磁盘已安装文件自动解析实际模型文件名（零断链回退）。"""
    env_prof = os.environ.get("H3_PROFILE", "").strip().lower()
    if env_prof in ("a100", "hq", "a100_hq", "high"):
        preferred = "a100_hq"
    elif env_prof in ("a100_40g", "40g", "a100-40g"):
        preferred = "a100_40g"
    elif env_prof in ("l4", "low", "compat"):
        preferred = "l4"
    elif os.path.isfile(PROFILE_META_FILE):
        try:
            with open(PROFILE_META_FILE, "r", encoding="utf-8") as mf:
                meta = json.load(mf)
            raw_meta_prof = meta.get("profile", "auto")
            preferred = raw_meta_prof if raw_meta_prof in _PROFILE_DEFAULTS else "auto"
        except Exception:
            preferred = "auto"
    else:
        preferred = "auto"

    def _pick(subdir: str, key: str) -> str:
        hq_name = _PROFILE_DEFAULTS["a100_hq"][key]
        a40_name = _PROFILE_DEFAULTS["a100_40g"][key]
        l4_name = _PROFILE_DEFAULTS["l4"][key]
        hq_exists = os.path.exists(os.path.join(COMFY_MODELS, subdir, hq_name))
        a40_exists = os.path.exists(os.path.join(COMFY_MODELS, subdir, a40_name))
        l4_exists = os.path.exists(os.path.join(COMFY_MODELS, subdir, l4_name))
        if preferred == "l4":
            if l4_exists:
                return l4_name
            if a40_exists:
                return a40_name
            if hq_exists:
                return hq_name
            return l4_name
        if preferred == "a100_40g":
            if a40_exists:
                return a40_name
            if l4_exists:
                return l4_name
            if hq_exists:
                return hq_name
            return a40_name
        # a100_hq 或 auto：按磁盘已安装的最高配权重优先命中，无缝兜底回退
        if hq_exists:
            return hq_name
        if a40_exists:
            return a40_name
        return l4_name

    resolved = {
        "ref2va_unet": _pick("diffusion_models", "ref2va_unet"),
        "fl2va_unet": _pick("diffusion_models", "fl2va_unet"),
        "text_encoder": _pick("text_encoders", "text_encoder"),
        "video_vae": _pick("vae", "video_vae"),
        "audio_vae": _pick("vae", "audio_vae"),
        "ref2v_lora": _pick("loras", "ref2v_lora"),
        "fl2v_lora": _pick("loras", "fl2v_lora"),
    }
    if resolved["ref2va_unet"] == _PROFILE_DEFAULTS["a100_hq"]["ref2va_unet"]:
        resolved["profile"] = "a100_hq"
    elif (
        resolved["text_encoder"] == _PROFILE_DEFAULTS["a100_40g"]["text_encoder"]
        or resolved["video_vae"] == _PROFILE_DEFAULTS["a100_40g"]["video_vae"]
    ):
        resolved["profile"] = "a100_40g"
    else:
        resolved["profile"] = "l4"
    return resolved


def valid_h3_length(seconds: float, fps: int = 24) -> int:
    """将目标秒数向上对齐至 MiniMax-H3 官方 17k+5 帧长网格。"""
    raw = max(5, round(seconds * fps))
    return raw + (5 - (raw % 17)) % 17


def _queue_workflow(wf: dict, summary: str) -> str:
    """向 ComfyUI 提交工作流 JSON 并持久化记录 prompt_id。"""
    req = urllib.request.Request(
        f"{COMFY_BASE}/prompt",
        data=json.dumps({"prompt": wf}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    res = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    pid = res["prompt_id"]
    os.makedirs(WORK_ROOT, exist_ok=True)
    with open(LAST_PID_FILE, "w", encoding="utf-8") as f:
        f.write(pid)
    print(f"QUEUED {summary} -> prompt_id={pid}")
    return pid


def _build_base_h3_workflow(
    unet_name: str,
    lora_name: str,
    prefix: str,
    seed: int,
    steps: int,
    text_encoder_name: str = None,
    video_vae_name: str = None,
    audio_vae_name: str = None,
) -> dict:
    """构建符合 MiniMax-H3 调度规则（BasicScheduler 连 UNETLoader）的基础采样骨架。"""
    active = resolve_active_models()
    video_vae_name = video_vae_name or active["video_vae"]
    audio_vae_name = audio_vae_name or active["audio_vae"]
    text_encoder_name = text_encoder_name or active["text_encoder"]
    return {
        "119": {"class_type": "VAELoader", "inputs": {"vae_name": video_vae_name}},
        "120": {"class_type": "VAELoader", "inputs": {"vae_name": audio_vae_name}},
        "127": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": unet_name, "weight_dtype": "default"},
        },
        "128": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": text_encoder_name, "type": "minimax", "device": "default"},
        },
        "145": {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": ["127", 0],
                "lora_name": lora_name,
                "strength_model": 1.0,
            },
        },
        "123": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
        # 关键红线：BasicScheduler.model 必须连接 UNETLoader（LoRA 之前），且 scheduler="simple"
        "124": {
            "class_type": "BasicScheduler",
            "inputs": {"model": ["127", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0},
        },
        "129": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "126": {"class_type": "BasicGuider", "inputs": {"model": ["145", 0], "conditioning": ["136", 0]}},
        "125": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {
                "noise": ["129", 0],
                "guider": ["126", 0],
                "sampler": ["123", 0],
                "sigmas": ["124", 0],
                "latent_image": ["136", 1],
            },
        },
        "122": {"class_type": "VAEDecode", "inputs": {"samples": ["125", 0], "vae": ["119", 0]}},
        "121": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["125", 0], "vae": ["120", 0]}},
        "130": {"class_type": "CreateVideo", "inputs": {"images": ["122", 0], "audio": ["121", 0], "fps": 24}},
        "92": {
            "class_type": "SaveVideo",
            "inputs": {"video": ["130", 0], "filename_prefix": prefix, "format": "mp4", "codec": "h264"},
        },
    }


def submit_r2v(
    prefix: str,
    prompt_text: str,
    ref_filenames: list,
    width: int = 1280,
    height: int = 736,
    length: int = 175,
    seed: int = 20260001,
    steps: int = 4,
    ref_image_size: str = "match",
) -> str:
    """异步提交一条 MiniMax-H3 Ref2VA 音视频生成任务至 ComfyUI 队列。"""
    assert (length - 5) % 17 == 0, f"length={length} 必须满足 17k+5（例如 124/175/192/209）"
    active = resolve_active_models()
    wf = _build_base_h3_workflow(
        unet_name=active["ref2va_unet"],
        lora_name=active["ref2v_lora"],
        prefix=prefix,
        seed=seed,
        steps=steps,
        text_encoder_name=active["text_encoder"],
        video_vae_name=active["video_vae"],
        audio_vae_name=active["audio_vae"],
    )
    wf["136"] = {
        "class_type": "MiniMaxH3ReferenceToVideo",
        "inputs": {
            "clip": ["128", 0],
            "vae": ["119", 0],
            "audio_vae": ["120", 0],
            "prompt": prompt_text,
            "width": width,
            "height": height,
            "length": length,
            "ref_image_size": ref_image_size,
        },
    }
    for i, fn in enumerate(ref_filenames):
        nid = str(200 + i)
        wf[nid] = {"class_type": "LoadImage", "inputs": {"image": fn}}
        wf["136"]["inputs"][f"ref_images.ref_image_{i}"] = [nid, 0]

    return _queue_workflow(wf, f"Ref2VA {prefix} ({width}x{height}, {length}f, refs={len(ref_filenames)})")


# 本地 FL2VA 节点的官方类名（ComfyUI 内置 comfy_extras MiniMax-H3 节点）
LOCAL_FL2V_NODE = "MiniMaxH3ImageToVideo"
# 云端付费 API 节点的典型特征（例如 ComfyCloudMiniMaxH3FirstLastFrameToVideoNode、
# MiniMaxH3ImageToVideoNode），它们不吃本地 CLIP/VAE、不输出 LATENT，绝不能接入本地采样骨架
_CLOUD_NODE_MARKERS = ("comfycloud", "cloud", "hailuo", "api")


def _node_input_spec(node_meta: dict) -> dict:
    spec = {}
    for group in ("required", "optional"):
        spec.update(node_meta.get("input", {}).get(group, {}) or {})
    return spec


def _is_local_h3_cond_node(name: str, node_meta: dict) -> bool:
    """判定是否为可接入本地采样骨架的 MiniMax-H3 条件节点：
    必须吃本地 CLIP + VAE，并输出 LATENT；排除一切云端 API 节点。"""
    low = name.lower()
    if any(m in low for m in _CLOUD_NODE_MARKERS) or low.endswith("node"):
        return False
    if node_meta.get("api_node") or node_meta.get("is_api_node"):
        return False
    required = node_meta.get("input", {}).get("required", {}) or {}
    outputs = [str(o).upper() for o in (node_meta.get("output") or [])]
    return "clip" in required and "vae" in required and "LATENT" in outputs


def _resolve_fl2v_node(node_class: str = None) -> tuple:
    """查询运行中 ComfyUI /object_info 自动识别本地 FL2VA 节点类及其输入签名。

    优先级：显式 node_class > 官方本地节点 MiniMaxH3ImageToVideo > 其他满足
    「本地 CLIP+VAE 输入 / LATENT 输出」且非云端 API 的 MiniMax-H3 节点。
    """
    info = json.loads(urllib.request.urlopen(f"{COMFY_BASE}/object_info", timeout=30).read().decode("utf-8"))
    if node_class:
        if node_class not in info:
            raise RuntimeError(f"ComfyUI 中不存在指定节点类: {node_class}")
        return node_class, info[node_class]

    if LOCAL_FL2V_NODE in info:
        return LOCAL_FL2V_NODE, info[LOCAL_FL2V_NODE]

    candidates = [
        k for k, meta in info.items()
        if "minimaxh3" in k.lower()
        and "reference" not in k.lower()
        and _is_local_h3_cond_node(k, meta)
    ]

    def _score(name: str):
        spec = _node_input_spec(info[name])
        low = name.lower()
        return (
            0 if ("first_frame" in spec or "first_image" in spec) else 1,
            0 if ("imagetovideo" in low or "firstlast" in low or "fl2v" in low) else 1,
            name,
        )

    candidates.sort(key=_score)
    if not candidates:
        cloud_like = [k for k in info if "minimaxh3" in k.lower() and "reference" not in k.lower()]
        raise RuntimeError(
            "ComfyUI 未检测到本地 MiniMax-H3 FL2VA 节点（需要 MiniMaxH3ImageToVideo，"
            "请升级 ComfyUI 至支持 MiniMax-H3 的版本）。"
            f"仅发现以下节点（多为云端付费 API，不可用于本地采样）: {cloud_like}"
        )
    chosen = candidates[0]
    return chosen, info[chosen]


def submit_fl2v(
    prefix: str,
    prompt_text: str,
    first_image: str = None,
    last_image: str = None,
    width: int = 1280,
    height: int = 736,
    length: int = 175,
    seed: int = 20260001,
    steps: int = 8,
    node_class: str = None,
) -> str:
    """
    异步提交一条 MiniMax-H3 FL2VA（文生/首尾帧音视频，8 步 Turbo LoRA）任务至 ComfyUI 队列。
    需预先在 bootstrap 时设置 ENABLE_FL2VA=1 下载对应权重与 LoRA。
    """
    assert (length - 5) % 17 == 0, f"length={length} 必须满足 17k+5（例如 124/175/192/209）"
    chosen_cls, node_meta = _resolve_fl2v_node(node_class)
    active = resolve_active_models()
    wf = _build_base_h3_workflow(
        unet_name=active["fl2va_unet"],
        lora_name=active["fl2v_lora"],
        prefix=prefix,
        seed=seed,
        steps=steps,
        text_encoder_name=active["text_encoder"],
        video_vae_name=active["video_vae"],
        audio_vae_name=active["audio_vae"],
    )
    inputs_spec = _node_input_spec(node_meta)

    node_inputs = {
        "clip": ["128", 0],
        "vae": ["119", 0],
        "prompt": prompt_text,
        "width": width,
        "height": height,
        "length": length,
    }
    # 本地 MiniMaxH3ImageToVideo 不接受 audio_vae（音频由采样骨架中的 VAEDecodeAudio 解码），
    # 仅在节点签名声明了该输入时才接入，避免 ComfyUI 返回 HTTP 400
    if "audio_vae" in inputs_spec:
        node_inputs["audio_vae"] = ["120", 0]

    if first_image:
        key = next((k for k in ("first_frame", "first_image", "start_image", "image") if k in inputs_spec), None)
        if key is None:
            raise RuntimeError(f"{chosen_cls} 不支持首帧输入，可用输入: {sorted(inputs_spec)}")
        wf["200"] = {"class_type": "LoadImage", "inputs": {"image": first_image}}
        node_inputs[key] = ["200", 0]
    if last_image:
        key = next((k for k in ("last_frame", "last_image", "end_image") if k in inputs_spec), None)
        if key is None:
            raise RuntimeError(f"{chosen_cls} 不支持尾帧输入，可用输入: {sorted(inputs_spec)}")
        wf["201"] = {"class_type": "LoadImage", "inputs": {"image": last_image}}
        node_inputs[key] = ["201", 0]

    # 丢弃节点签名中不存在的键（兜底防止 400），但保留必需的连线
    node_inputs = {k: v for k, v in node_inputs.items() if k in inputs_spec}

    wf["136"] = {"class_type": chosen_cls, "inputs": node_inputs}
    return _queue_workflow(wf, f"FL2VA({chosen_cls}) {prefix} ({width}x{height}, {length}f, steps={steps})")


def _parse_fps(rate_str: str) -> float:
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        return float(num) / max(1.0, float(den))
    return float(rate_str or 24.0)


def inspect_latest_shot(pid: str = None, sheet_out: str = None, poll_sec: int = 20):
    """查询任务状态；若完成则输出 ffprobe/音量元数据并抽取 2x2 关键帧质检拼图。"""
    if sheet_out is None:
        sheet_out = os.path.join(COMFY_OUT, "latest_sheet.jpg")
    if pid is None:
        if not os.path.isfile(LAST_PID_FILE):
            raise FileNotFoundError(f"未传入 pid 且未找到记录文件: {LAST_PID_FILE}")
        with open(LAST_PID_FILE, "r", encoding="utf-8") as f:
            pid = f.read().strip()

    for _ in range(max(1, poll_sec // 2)):
        h = json.loads(urllib.request.urlopen(f"{COMFY_BASE}/history/{pid}", timeout=15).read().decode("utf-8"))
        if pid in h:
            st = h[pid]["status"]
            print("STATUS:", st["status_str"], "completed=", st["completed"])
            if st["status_str"] == "error":
                for m in st.get("messages", []):
                    if m[0] == "execution_error":
                        print("ERROR:", m[1].get("node_type"), m[1].get("exception_message", "")[:500])
                return None
            for _, o in h[pid].get("outputs", {}).items():
                for k in ("images", "videos"):
                    for it in o.get(k, []):
                        fp = os.path.join(COMFY_OUT, it.get("subfolder", ""), it["filename"])
                        probe = json.loads(
                            subprocess.check_output([
                                "ffprobe", "-v", "error", "-select_streams", "v:0",
                                "-show_entries", "stream=width,height,nb_frames,r_frame_rate,bit_rate",
                                "-show_entries", "format=duration", "-of", "json", fp,
                            ]).decode("utf-8")
                        )
                        stream = probe["streams"][0]
                        dur = float(probe["format"]["duration"])
                        fps = _parse_fps(stream.get("r_frame_rate", "24/1"))
                        nb_raw = stream.get("nb_frames")
                        nf = int(nb_raw) if (nb_raw and str(nb_raw).isdigit()) else max(1, int(round(dur * fps)))
                        print(f"FILE: {fp} ({os.path.getsize(fp)/1e6:.2f} MB) | {stream['width']}x{stream['height']}, {nf}f, {dur:.2f}s")

                        vol_res = subprocess.run(
                            ["ffmpeg", "-i", fp, "-af", "volumedetect", "-f", "null", "-"],
                            capture_output=True,
                            text=True,
                            encoding="utf-8",
                            errors="replace",
                            check=False,
                        )
                        for line in re.findall(r"(?:mean_volume|max_volume):.*", vol_res.stderr):
                            print(" ", line.strip())

                        f1 = min(nf - 1, max(1, int(nf * 0.04)))
                        f2 = min(nf - 1, max(0, int(nf * 0.35)))
                        f3 = min(nf - 1, max(0, int(nf * 0.68)))
                        f4 = max(0, min(nf - 1, max(nf - 5, int(nf * 0.95))))
                        os.makedirs(os.path.dirname(sheet_out), exist_ok=True)
                        subprocess.run([
                            "ffmpeg", "-y", "-v", "error", "-i", fp,
                            "-vf", f"select='eq(n,{f1})+eq(n,{f2})+eq(n,{f3})+eq(n,{f4})',scale=640:-1,tile=2x2",
                            "-frames:v", "1", "-q:v", "3", sheet_out,
                        ], check=True)
                        print("SHEET:", sheet_out, os.path.getsize(sheet_out))
                        return fp
        time.sleep(2)

    print("STILL RUNNING:")
    print(subprocess.getoutput("nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader"))
    if os.path.isfile(COMFY_LOG_FILE):
        with open(COMFY_LOG_FILE, "r", encoding="utf-8", errors="replace") as lf:
            print(lf.read()[-600:].replace("\r", "\n"))
    return None


def extract_continuity_frame(video_path: str, frame_idx: int, out_input_name: str) -> str:
    """从已质检通过的视频中无损抽取指定帧存入 ComfyUI/input/ 作为后续镜头连戏锚点。"""
    os.makedirs(COMFY_IN, exist_ok=True)
    dst = os.path.join(COMFY_IN, out_input_name)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", video_path,
        "-vf", f"select='eq(n,{frame_idx})'", "-frames:v", "1", dst,
    ], check=True)
    print(f"Saved continuity anchor: {dst} ({os.path.getsize(dst)} bytes)")
    return dst


def free_comfy_vram():
    """在执行 GPU 2K 超分前调用，瞬时清空 ComfyUI 显存占用（不关闭 ComfyUI 服务）。"""
    req = urllib.request.Request(
        f"{COMFY_BASE}/free",
        data=json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    urllib.request.urlopen(req, timeout=15)
    time.sleep(2)
    print("After /free GPU:", subprocess.getoutput("nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader"))
