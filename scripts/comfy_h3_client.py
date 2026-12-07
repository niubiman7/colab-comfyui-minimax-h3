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
LAST_PID_FILE = os.path.join(WORK_ROOT, "last_pid.txt")
COMFY_LOG_FILE = os.path.join(WORK_ROOT, "comfyui.log")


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
) -> dict:
    """构建符合 MiniMax-H3 调度规则（BasicScheduler 连 UNETLoader）的基础采样骨架。"""
    return {
        "119": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_video_vae_int8_convrot.safetensors"}},
        "120": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}},
        "127": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": unet_name, "weight_dtype": "default"},
        },
        "128": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "type": "minimax", "device": "default"},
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
    wf = _build_base_h3_workflow(
        unet_name="minimax_h3_ref2va_pruned_int8_convrot.safetensors",
        lora_name="minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
        prefix=prefix,
        seed=seed,
        steps=steps,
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


def _resolve_fl2v_node(node_class: str = None) -> tuple:
    """查询运行中 ComfyUI /object_info 自动识别 FL2VA 节点类及其输入键名。"""
    info = json.loads(urllib.request.urlopen(f"{COMFY_BASE}/object_info", timeout=15).read().decode("utf-8"))
    if node_class and node_class in info:
        return node_class, info[node_class]

    candidates = [
        k for k in info.keys()
        if "minimaxh3" in k.lower() and "reference" not in k.lower()
    ]
    preferred_order = sorted(
        candidates,
        key=lambda name: (
            0 if "firstlast" in name.lower() or "fl2v" in name.lower() else 1,
            name,
        ),
    )
    if not preferred_order:
        raise RuntimeError(
            "ComfyUI 未检测到 MiniMax-H3 FL2VA 节点（请确认 ComfyUI 已启动且版本支持 MiniMax-H3 FL2VA）。"
        )
    chosen = preferred_order[0]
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
    wf = _build_base_h3_workflow(
        unet_name="minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        lora_name="minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
        prefix=prefix,
        seed=seed,
        steps=steps,
    )
    inputs_spec = {}
    for group in ("required", "optional"):
        inputs_spec.update(node_meta.get("input", {}).get(group, {}))

    node_inputs = {
        "clip": ["128", 0],
        "vae": ["119", 0],
        "audio_vae": ["120", 0],
        "prompt": prompt_text,
        "width": width,
        "height": height,
        "length": length,
    }
    if first_image:
        wf["200"] = {"class_type": "LoadImage", "inputs": {"image": first_image}}
        for k in ("first_image", "start_image", "image"):
            if k in inputs_spec:
                node_inputs[k] = ["200", 0]
                break
    if last_image:
        wf["201"] = {"class_type": "LoadImage", "inputs": {"image": last_image}}
        for k in ("last_image", "end_image"):
            if k in inputs_spec:
                node_inputs[k] = ["201", 0]
                break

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
