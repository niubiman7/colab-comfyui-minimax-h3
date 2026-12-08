#!/usr/bin/env python3
"""
ComfyUI MiniMax-H3 云端声明式批跑引擎（运行于云端 GPU 环境）

核心能力：
1. 读取声明式分镜清单 shots.json，按顺序在云端后台自动提交 Ref2VA / FL2VA 任务并在本地轮询 /history；
2. 每镜自动执行 ffprobe（分辨率/帧数/时长）与 ffmpeg volumedetect（音频防削波/NaN）体检；
3. 支持在单镜完成后立刻抽取连戏锚点帧写入 ComfyUI/input/，供后续镜头或下一集无缝接力；
4. 全部完成后自动拼接 1 张紧凑总览质检图（N 行 × 4 帧带镜号角标，默认 ≤ 700 KB）并原子更新精简 status.json；
5. 支持 --only 3,5 --seed-offset 100 精准重拍指定镜头并自动重拼总览图，无需整集重跑。

典型用法（云端后台启动，避免 MCP 180 秒超时）：
    python scripts/batch_produce.py \
      --shots /content/shots.json \
      --status /content/batch_status.json \
      --overview /content/batch_overview.jpg

支持环境变量（与 comfy_h3_client.py 保持一致）：
    COLAB_H3_ROOT=/content            工作根目录
    COMFY_PORT=8188                   ComfyUI 本地端口
    COMFY_BASE=http://127.0.0.1:8188  ComfyUI 完整服务地址
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import comfy_h3_client as h3  # noqa: E402

WORK_ROOT = Path(h3.WORK_ROOT)
COMFY_BASE = h3.COMFY_BASE
COMFY_OUT = Path(h3.COMFY_OUT)
COMFY_IN = Path(h3.COMFY_IN)


def log(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def http_get_json(url: str, timeout: int = 15) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_manifest(shots_path: Path, cli_prefix: str = "") -> tuple:
    """加载分镜清单：兼容纯数组 [...] 或对象 {"project", "defaults", "shots"} 两种格式。"""
    raw = json.loads(shots_path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        project = cli_prefix or shots_path.stem
        defaults = {}
        shots = raw
    elif isinstance(raw, dict) and isinstance(raw.get("shots"), list):
        project = cli_prefix or str(raw.get("project") or shots_path.stem)
        defaults = raw.get("defaults") if isinstance(raw.get("defaults"), dict) else {}
        shots = raw["shots"]
    else:
        raise ValueError("shots.json 必须是镜头数组 [...]，或包含 'shots' 数组的对象。")

    if not shots:
        raise ValueError("shots.json 中没有可执行的镜头条目。")

    normalized = []
    seen_ids = set()
    for idx, item in enumerate(shots, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {idx} 个镜头条目必须是 JSON 对象。")
        merged = {**defaults, **item}
        sid = str(merged.get("id") or f"shot_{idx:02d}").strip()
        if sid in seen_ids:
            raise ValueError(f"存在重复的镜头 id: {sid}")
        seen_ids.add(sid)

        mode = str(merged.get("mode", "r2v")).strip().lower()
        if mode not in ("r2v", "fl2v"):
            raise ValueError(f"镜头 {sid} 的 mode={mode!r} 无效，仅支持 'r2v' 或 'fl2v'。")

        prompt = str(merged.get("prompt") or "").strip()
        if not prompt:
            raise ValueError(f"镜头 {sid} 缺少 prompt 字段。")

        length = int(merged.get("length", 124))
        if (length - 5) % 17 != 0:
            raise ValueError(
                f"镜头 {sid} 的 length={length} 不满足 MiniMax-H3 17k+5 网格（如 124/175/192/209）。"
            )

        merged["id"] = sid
        merged["mode"] = mode
        merged["prompt"] = prompt
        merged["length"] = length
        merged["width"] = int(merged.get("width", 1280))
        merged["height"] = int(merged.get("height", 736))
        merged["seed"] = int(merged.get("seed", 20260000 + idx))
        normalized.append(merged)

    safe_project = re.sub(r"[^A-Za-z0-9_-]+", "_", project).strip("_") or "batch"
    return safe_project, normalized


def submit_shot(project: str, shot: dict, seed: int) -> tuple:
    mode = shot["mode"]
    sid_safe = re.sub(r"[^A-Za-z0-9_-]+", "_", shot["id"]).strip("_")
    prefix = f"{project}_{sid_safe}_s{seed}"
    width = shot["width"]
    height = shot["height"]
    length = shot["length"]
    prompt = shot["prompt"]

    if mode == "r2v":
        refs = list(shot.get("refs") or [])
        steps = int(shot.get("steps", 4))
        ref_image_size = str(shot.get("ref_image_size", "match"))
        pid = h3.submit_r2v(
            prefix=prefix,
            prompt_text=prompt,
            ref_filenames=refs,
            width=width,
            height=height,
            length=length,
            seed=seed,
            steps=steps,
            ref_image_size=ref_image_size,
        )
    else:
        steps = int(shot.get("steps", 8))
        pid = h3.submit_fl2v(
            prefix=prefix,
            prompt_text=prompt,
            first_image=shot.get("first_image"),
            last_image=shot.get("last_image"),
            width=width,
            height=height,
            length=length,
            seed=seed,
            steps=steps,
            node_class=shot.get("node_class"),
        )
    return str(pid), prefix


def poll_history(pid: str, timeout_s: int = 1200, poll_interval: int = 10) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            hist = http_get_json(f"{COMFY_BASE}/history/{pid}", timeout=15)
            if pid in hist:
                entry = hist[pid]
                status = entry.get("status", {})
                status_str = status.get("status_str", "")
                if status_str == "error":
                    err_detail = ""
                    for msg in status.get("messages", []):
                        if isinstance(msg, list) and len(msg) >= 2 and msg[0] == "execution_error":
                            err_detail = f"{msg[1].get('node_type')}: {str(msg[1].get('exception_message', ''))[:400]}"
                            break
                    raise RuntimeError(f"ComfyUI execution error for {pid}: {err_detail or status}")
                if status.get("completed", False) or entry.get("outputs"):
                    return entry
        except RuntimeError:
            raise
        except Exception as exc:
            log(f"Poll warning for {pid}: {exc}")
        time.sleep(max(2, poll_interval))
    raise TimeoutError(f"Timeout waiting for prompt_id={pid} after {timeout_s}s")


def find_video_from_history(entry: dict, prefix: str, since_ts: float) -> Path:
    outputs = entry.get("outputs", {})
    for node_out in outputs.values():
        if not isinstance(node_out, dict):
            continue
        for key in ("videos", "gifs", "images"):
            items = node_out.get(key)
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                fname = item.get("filename", "")
                if fname.lower().endswith((".mp4", ".webm", ".mkv", ".mov")):
                    sub = item.get("subfolder", "")
                    candidate = COMFY_OUT / sub / fname if sub else COMFY_OUT / fname
                    if candidate.exists():
                        return candidate

    mp4s = [p for p in COMFY_OUT.rglob("*.mp4") if p.stat().st_mtime >= since_ts - 2]
    mp4s.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for p in mp4s:
        if prefix in p.name:
            return p
    if mp4s:
        return mp4s[0]
    raise FileNotFoundError(f"Could not locate output video for prefix={prefix} under {COMFY_OUT}")


def probe_video(video_path: Path) -> dict:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-count_frames",
        "-show_entries", "stream=width,height,nb_read_frames,nb_frames,r_frame_rate,duration",
        "-show_entries", "format=duration,size",
        "-of", "json",
        str(video_path),
    ]
    data = json.loads(subprocess.check_output(cmd, text=True))
    stream = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    frames = stream.get("nb_read_frames") or stream.get("nb_frames") or 0
    dur = float(stream.get("duration") or fmt.get("duration") or 0.0)
    return {
        "width": int(stream.get("width") or 0),
        "height": int(stream.get("height") or 0),
        "frames": int(frames) if str(frames).isdigit() else 0,
        "fps": stream.get("r_frame_rate", ""),
        "duration": round(dur, 3),
        "size_bytes": int(fmt.get("size") or video_path.stat().st_size),
    }


def detect_volume(video_path: Path) -> dict:
    cmd = [
        "ffmpeg", "-hide_banner", "-i", str(video_path),
        "-af", "volumedetect", "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    stderr = proc.stderr or ""
    mean_m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", stderr)
    max_m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", stderr)
    return {
        "mean_volume_db": float(mean_m.group(1)) if mean_m else None,
        "max_volume_db": float(max_m.group(1)) if max_m else None,
    }


def extract_continuity_frames(video_path: Path, cont_cfg, total_frames: int) -> list:
    """支持单个对象或对象列表的连戏锚点抽帧，输出至 ComfyUI/input/。"""
    if not cont_cfg:
        return []
    items = cont_cfg if isinstance(cont_cfg, list) else [cont_cfg]
    extracted = []
    COMFY_IN.mkdir(parents=True, exist_ok=True)
    for item in items:
        if not isinstance(item, dict) or not item.get("filename"):
            continue
        frame_idx = int(item.get("frame", max(0, total_frames - 8) if total_frames > 0 else 115))
        safe_idx = max(0, min(frame_idx, max(0, total_frames - 1))) if total_frames > 0 else max(0, frame_idx)
        fname = Path(item["filename"]).name
        dest_path = COMFY_IN / fname
        vf = f"select=eq(n\\,{safe_idx})"
        if item.get("width") and item.get("height"):
            vf += f",scale={int(item['width'])}:{int(item['height'])}:flags=lanczos"
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video_path),
            "-vf", vf,
            "-frames:v", "1",
            str(dest_path),
        ]
        subprocess.check_call(cmd)
        log(f"Extracted continuity frame #{safe_idx} -> {dest_path}")
        extracted.append({"filename": fname, "path": str(dest_path), "frame": safe_idx})
    return extracted


def _shot_input_images(shot: dict) -> list:
    """提取单条镜头依赖的输入参考图 / 首尾帧基名列表。"""
    if shot.get("mode") == "r2v":
        raw_items = shot.get("refs") or []
    else:
        raw_items = [shot.get("first_image"), shot.get("last_image")]
    names = []
    for item in raw_items:
        if item:
            name = Path(str(item)).name.strip()
            if name:
                names.append(name)
    return names


def _shot_continuity_outputs(shot: dict) -> list:
    """解析单条镜头配置产出的连戏锚点文件名列表。"""
    cont_cfg = shot.get("continuity_extract")
    if not cont_cfg:
        return []
    items = cont_cfg if isinstance(cont_cfg, list) else [cont_cfg]
    names = []
    for item in items:
        if isinstance(item, dict) and item.get("filename"):
            name = Path(str(item["filename"])).name.strip()
            if name:
                names.append(name)
    return names


def _extract_thumb(video_path: Path, ts: float, cell_w: int, tmp_dir: Path, tag: str):
    from PIL import Image

    tmp_jpg = tmp_dir / f"{tag}.jpg"

    def _run_ffmpeg(seek_ts: float) -> None:
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{seek_ts:.3f}",
            "-i", str(video_path),
            "-frames:v", "1",
            "-vf", f"scale={cell_w}:-2:flags=lanczos",
            "-q:v", "3",
            str(tmp_jpg),
        ]
        subprocess.check_call(cmd)

    try:
        _run_ffmpeg(ts)
    except subprocess.CalledProcessError:
        if ts > 0.0:
            _run_ffmpeg(0.0)
        else:
            raise
    with Image.open(tmp_jpg) as im:
        return im.convert("RGB")


def build_overview(shots: list, status_map: dict, out_path: Path, max_kb: int = 700) -> int:
    """将全集所有镜头拼成 1 张 N 行 × 4 帧紧凑总览图，并自动压至 <= max_kb。"""
    from PIL import Image, ImageDraw

    ratios = (0.04, 0.35, 0.68, 0.95)
    cell_w = 480
    aspect = 736.0 / 1280.0
    for shot in shots:
        probe = (status_map.get(shot["id"], {}) or {}).get("ffprobe") or {}
        pw = int(probe.get("width") or 0)
        ph = int(probe.get("height") or 0)
        if pw > 0 and ph > 0:
            aspect = ph / pw
            break
    cell_h = max(120, int(round(cell_w * aspect)) // 2 * 2)
    rows = len(shots)
    canvas = Image.new("RGB", (cell_w * 4, cell_h * rows), (18, 18, 22))
    draw = ImageDraw.Draw(canvas)

    with tempfile.TemporaryDirectory(prefix="h3_ov_") as tmp:
        tmp_dir = Path(tmp)
        for r_idx, shot in enumerate(shots):
            sid = shot["id"]
            info = status_map.get(sid, {})
            vpath_str = info.get("video_path")
            dur = float((info.get("ffprobe") or {}).get("duration") or 5.0)
            if not vpath_str or not Path(vpath_str).exists():
                draw.rectangle([0, r_idx * cell_h, cell_w * 4, (r_idx + 1) * cell_h], fill=(48, 20, 20))
                draw.text((14, r_idx * cell_h + 14), f"{sid} ({info.get('status', 'missing')})", fill=(255, 140, 140))
                continue
            vpath = Path(vpath_str)
            for c_idx, ratio in enumerate(ratios):
                ts = max(0.0, min(max(0.0, dur - 0.08), dur * ratio))
                try:
                    frame = _extract_thumb(vpath, ts, cell_w, tmp_dir, f"r{r_idx}_c{c_idx}")
                    fw, fh = frame.size
                    if fw > 0 and fh > 0:
                        scale_fit = min(cell_w / fw, cell_h / fh)
                        nw = max(1, int(round(fw * scale_fit)))
                        nh = max(1, int(round(fh * scale_fit)))
                        if (nw, nh) != (fw, fh):
                            frame = frame.resize((nw, nh), Image.LANCZOS)
                    px = c_idx * cell_w + (cell_w - frame.width) // 2
                    py = r_idx * cell_h + (cell_h - frame.height) // 2
                    canvas.paste(frame, (px, py))
                except Exception as exc:
                    log(f"Overview frame error {sid}@{ratio}: {exc}")

            bx, by = 6, r_idx * cell_h + 6
            badge_w = max(68, len(sid) * 9 + 18)
            draw.rectangle([bx, by, bx + badge_w, by + 22], fill=(0, 0, 0))
            draw.text((bx + 7, by + 5), sid, fill=(255, 255, 0))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    max_bytes = max(32, max_kb) * 1024
    img_to_save = canvas
    for scale in (1.0, 0.85, 0.72):
        if scale < 1.0:
            img_to_save = canvas.resize(
                (max(320, int(canvas.width * scale)), max(180, int(canvas.height * scale))),
                Image.LANCZOS,
            )
        for q in (86, 80, 74, 68, 60):
            img_to_save.save(out_path, format="JPEG", quality=q, optimize=True)
            sz = out_path.stat().st_size
            if sz <= max_bytes:
                log(f"Saved overview {out_path} ({sz} bytes, scale={scale}, q={q})")
                return sz
    sz = out_path.stat().st_size
    log(f"Saved overview {out_path} ({sz} bytes, min quality)")
    return sz


def parse_only_filter(only_arg: str, shots: list) -> set:
    if not only_arg:
        return {s["id"] for s in shots}
    tokens = [t.strip() for t in only_arg.split(",") if t.strip()]
    if not tokens:
        return {s["id"] for s in shots}
    id_set = {s["id"] for s in shots}
    idx_map = {str(idx): s["id"] for idx, s in enumerate(shots, start=1)}
    selected = set()
    unmatched = []
    for tok in tokens:
        if tok in id_set:
            selected.add(tok)
        elif tok in idx_map:
            selected.add(idx_map[tok])
        else:
            unmatched.append(tok)
    if unmatched:
        raise SystemExit(
            f"--only={only_arg!r} 包含无法匹配的镜头标识 {unmatched}；"
            f"可用 id: {[s['id'] for s in shots]}，可用序号: 1..{len(shots)}"
        )
    return selected


def save_status(status_path: Path, payload: dict) -> None:
    status_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = status_path.with_suffix(status_path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, status_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="ComfyUI MiniMax-H3 cloud batch producer")
    parser.add_argument("--shots", required=True, help="Path to declarative shots.json")
    parser.add_argument("--status", default=str(WORK_ROOT / "batch_status.json"), help="Output status JSON path")
    parser.add_argument("--overview", default=str(WORK_ROOT / "batch_overview.jpg"), help="Output overview JPEG path")
    parser.add_argument("--prefix", default="", help="Override output filename prefix (defaults to project/stem)")
    parser.add_argument("--only", default="", help="Comma-separated 1-based indices or shot IDs to run/retake")
    parser.add_argument("--seed-offset", type=int, default=0, help="Integer offset added to each targeted shot seed")
    parser.add_argument("--poll-interval", type=int, default=10, help="ComfyUI /history poll interval in seconds")
    parser.add_argument("--shot-timeout", type=int, default=1200, help="Max wait per shot in seconds")
    parser.add_argument("--overview-max-kb", type=int, default=700, help="Target max size of overview sheet in KB")
    parser.add_argument("--dry-run", action="store_true", help="Validate shots.json and print execution plan only")
    args = parser.parse_args()

    shots_path = Path(args.shots)
    project, shots = load_manifest(shots_path, cli_prefix=args.prefix)
    target_ids = parse_only_filter(args.only, shots)
    if not target_ids:
        raise SystemExit(f"--only={args.only!r} 未匹配到任何镜头，可选 id: {[s['id'] for s in shots]}")

    if args.dry_run:
        plan = [
            {
                "id": s["id"],
                "mode": s["mode"],
                "seed": s["seed"] + args.seed_offset,
                "size": f"{s['width']}x{s['height']}",
                "length": s["length"],
                "refs": s.get("refs", []) if s["mode"] == "r2v" else [s.get("first_image"), s.get("last_image")],
                "inputs": _shot_input_images(s),
                "continuity_extract": s.get("continuity_extract"),
            }
            for s in shots
            if s["id"] in target_ids
        ]
        print(json.dumps({"project": project, "dry_run": True, "targets": plan}, ensure_ascii=False, indent=2))
        return

    current_ids = {s["id"] for s in shots}
    status_path = Path(args.status)
    state = {"project": project, "shots": {}, "continuity_frames": []}
    if status_path.exists():
        loaded = json.loads(status_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and (loaded.get("project") == project or bool(args.only)):
            shots_map = loaded.get("shots") if isinstance(loaded.get("shots"), dict) else {}
            cont_frames = loaded.get("continuity_frames") if isinstance(loaded.get("continuity_frames"), list) else []
            state = loaded
            state["shots"] = {k: v for k, v in shots_map.items() if k in current_ids}
            state["continuity_frames"] = cont_frames

    state["project"] = project
    state["all_done"] = False
    state["total_count"] = len(shots)
    state["started_at"] = datetime.now().isoformat(timespec="seconds")
    state["only"] = args.only
    state["seed_offset"] = args.seed_offset
    state["done_count"] = sum(
        1 for k, v in state["shots"].items() if k in current_ids and v.get("status") == "done"
    )
    state["error_count"] = sum(
        1 for k, v in state["shots"].items() if k in current_ids and v.get("status") == "error"
    )
    save_status(status_path, state)

    log(f"Starting batch '{project}' | targets={sorted(target_ids)} | seed_offset={args.seed_offset}")
    failed_anchors = {}

    for shot in shots:
        sid = shot["id"]
        if sid not in target_ids:
            continue
        seed = shot["seed"] + args.seed_offset
        t_start = time.time()
        state["shots"][sid] = {
            "status": "running",
            "mode": shot["mode"],
            "seed": seed,
            "started_at": datetime.now().isoformat(timespec="seconds"),
        }
        save_status(status_path, state)

        try:
            for fn in _shot_input_images(shot):
                if fn in failed_anchors:
                    raise RuntimeError(
                        f"上游镜头 {failed_anchors[fn]} 失败，已拦截依赖连戏帧 {fn!r} 的镜头 {sid}，防止误用旧文件或连锁污染"
                    )
                expected_path = COMFY_IN / fn
                if not expected_path.is_file():
                    raise FileNotFoundError(
                        f"ComfyUI/input 缺少输入参考图 {fn!r}（预期路径：{expected_path}）"
                    )

            pid, prefix = submit_shot(project, shot, seed)
            log(f"[{sid}] Submitted ({shot['mode']}) prompt_id={pid}, seed={seed}")
            entry = poll_history(pid, timeout_s=args.shot_timeout, poll_interval=args.poll_interval)
            vpath = find_video_from_history(entry, prefix, t_start)
            probe = probe_video(vpath)
            vol = detect_volume(vpath)
            elapsed = round(time.time() - t_start, 1)

            cont_list = extract_continuity_frames(vpath, shot.get("continuity_extract"), probe.get("frames", 0))
            for c_item in cont_list:
                if c_item["filename"] not in state["continuity_frames"]:
                    state["continuity_frames"].append(c_item["filename"])

            state["shots"][sid] = {
                "status": "done",
                "mode": shot["mode"],
                "seed": seed,
                "prompt_id": pid,
                "video_path": str(vpath),
                "ffprobe": probe,
                "volumedetect": vol,
                "continuity_frame": cont_list[0]["path"] if len(cont_list) == 1 else ([c["path"] for c in cont_list] or None),
                "elapsed_s": elapsed,
            }
            log(
                f"[{sid}] DONE in {elapsed}s | {probe['width']}x{probe['height']} "
                f"{probe['frames']}f {probe['duration']}s | vol={vol}"
            )
        except Exception as exc:
            for out_fn in _shot_continuity_outputs(shot):
                failed_anchors[out_fn] = sid
            state["shots"][sid] = {
                "status": "error",
                "mode": shot["mode"],
                "seed": seed,
                "error": repr(exc),
                "elapsed_s": round(time.time() - t_start, 1),
            }
            log(f"[{sid}] ERROR: {exc!r}")

        state["done_count"] = sum(
            1 for k, v in state["shots"].items() if k in current_ids and v.get("status") == "done"
        )
        state["error_count"] = sum(
            1 for k, v in state["shots"].items() if k in current_ids and v.get("status") == "error"
        )
        save_status(status_path, state)

    ov_path = Path(args.overview)
    try:
        ov_size = build_overview(shots, state["shots"], ov_path, max_kb=args.overview_max_kb)
        state["overview_path"] = str(ov_path)
        state["overview_size"] = ov_size
    except Exception as exc:
        state["overview_error"] = repr(exc)
        log(f"Overview error: {exc!r}")

    state["done_count"] = sum(
        1 for k, v in state["shots"].items() if k in current_ids and v.get("status") == "done"
    )
    state["error_count"] = sum(
        1 for k, v in state["shots"].items() if k in current_ids and v.get("status") == "error"
    )
    state["all_done"] = True
    state["finished_at"] = datetime.now().isoformat(timespec="seconds")
    save_status(status_path, state)
    log(f"Batch '{project}' finished (done={state['done_count']}/{len(shots)}, errors={state['error_count']}).")


if __name__ == "__main__":
    main()
