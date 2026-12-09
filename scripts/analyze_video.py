#!/usr/bin/env python3
"""
Local video quantitative analyzer for AI video prompting study.

Outputs:
1. metrics.json       - Shots, cuts, optical-flow bursts/hit-stops, audio peaks/drops.
2. motion_curve.png   - Visual motion intensity + audio RMS envelope chart (ASCII labels).
3. keyframe_strip.jpg - Event-aligned keyframe contact sheet for multimodal inspection.
"""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def compute_sha256_12(video_path: Path) -> str:
    h = hashlib.sha256()
    with open(video_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()[:12]


def parse_fps(rate_str: str) -> float:
    if not rate_str:
        return 24.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        return float(num) / max(1.0, float(den))
    return float(rate_str)


def probe_video_meta(video_path: Path) -> dict:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "stream=index,codec_type,width,height,r_frame_rate,nb_frames,duration",
        "-show_entries", "format=duration,size",
        "-of", "json",
        str(video_path),
    ]
    data = json.loads(subprocess.check_output(cmd, text=True, encoding="utf-8", errors="replace"))
    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v_stream:
        raise RuntimeError(f"No video stream found in: {video_path}")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    dur = float(fmt.get("duration") or v_stream.get("duration") or 0.0)
    return {
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "fps": round(parse_fps(v_stream.get("r_frame_rate", "24/1")), 3),
        "duration_s": round(dur, 3),
        "size_bytes": int(fmt.get("size") or video_path.stat().st_size),
        "has_audio": has_audio,
    }


def detect_volume_range(video_path: Path, t_start: float, t_end: float) -> dict:
    dur = max(0.05, t_end - t_start)
    cmd = [
        "ffmpeg", "-hide_banner",
        "-ss", f"{t_start:.3f}",
        "-t", f"{dur:.3f}",
        "-i", str(video_path),
        "-af", "volumedetect",
        "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    stderr = proc.stderr or ""
    mean_m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", stderr)
    max_m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", stderr)
    return {
        "mean_volume_db": float(mean_m.group(1)) if mean_m else None,
        "max_volume_db": float(max_m.group(1)) if max_m else None,
    }


def check_registry(registry_path: Path, sha256_12: str, t_start: float, req_end: float | None, total_dur: float):
    if not registry_path or not registry_path.is_file():
        return None
    try:
        reg = json.loads(registry_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    entries = reg.get("videos") if isinstance(reg, dict) else reg
    if not isinstance(entries, list):
        return None

    target_end = min(total_dur, req_end) if req_end is not None else total_dur
    for item in entries:
        if not isinstance(item, dict) or item.get("sha256_12") != sha256_12:
            continue
        rng = item.get("range") or {}
        e_start = float(rng.get("start_s", item.get("start_s", 0.0)))
        e_end_raw = rng.get("end_s", item.get("end_s"))
        e_end = total_dur if e_end_raw is None else float(e_end_raw)
        if e_start <= t_start + 0.05 and e_end >= target_end - 0.05:
            return item
    return None


def analyze_visual_motion(video_path: Path, t_start: float, t_end: float, sample_fps: float, src_fps: float) -> dict:
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV failed to open video: {video_path}")

    if t_start > 0.05:
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t_start - 0.05) * 1000.0)

    step = 1.0 / max(1.0, sample_fps)
    next_t = t_start
    sampled_times = []
    raw_motions = []
    hist_dists = []
    mads = []
    cut_flags = []
    cuts = []

    prev_gray = None
    prev_blur_gray = None
    prev_hist = None
    prev_t = None
    last_cut_t = -1e9
    frame_idx = 0

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            pos_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
            t_cur = (pos_msec / 1000.0) if pos_msec and pos_msec > 0 else (frame_idx / max(1.0, src_fps))
            frame_idx += 1

            if t_cur < next_t - 1e-4:
                continue
            if t_cur > t_end + 0.04:
                break

            while next_t <= t_cur + 1e-4:
                next_t += step

            h, w = frame.shape[:2]
            scale_w = 320
            scale_h = max(32, int(round(h * (scale_w / max(1, w)))) // 2 * 2)
            small = cv2.resize(frame, (scale_w, scale_h), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            # Low-pass blur for cut detection only, avoiding false cuts on fast moving textures
            blur_bgr = cv2.GaussianBlur(small, (9, 9), 0)
            blur_gray = cv2.cvtColor(blur_bgr, cv2.COLOR_BGR2GRAY)
            hsv = cv2.cvtColor(blur_bgr, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
            cv2.normalize(hist, hist)

            if prev_gray is not None:
                h_dist = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
                mad = float(np.mean(np.abs(blur_gray.astype(np.float32) - prev_blur_gray.astype(np.float32))))
                is_cut = (
                    h_dist > 0.35 or (h_dist > 0.18 and mad > 35.0) or mad > 55.0
                ) and (t_cur - last_cut_t >= 0.25)

                flow = cv2.calcOpticalFlowFarneback(
                    prev_gray, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0
                )
                mag = np.hypot(flow[..., 0], flow[..., 1])
                dt = max(1e-3, t_cur - prev_t)
                motion_p75 = float(np.percentile(mag, 75)) * (step / dt)

                sampled_times.append(round(t_cur, 3))
                raw_motions.append(motion_p75)
                hist_dists.append(round(h_dist, 3))
                mads.append(round(mad, 2))
                cut_flags.append(is_cut)

                if is_cut:
                    last_cut_t = t_cur
                    cuts.append({
                        "t": round(t_cur, 3),
                        "hist_dist": round(h_dist, 3),
                        "mad": round(mad, 2),
                    })

            prev_gray = gray
            prev_blur_gray = blur_gray
            prev_hist = hist
            prev_t = t_cur
    finally:
        cap.release()

    if not raw_motions:
        return {
            "times": [],
            "motions": [],
            "cuts": [],
            "shots": [{"shot_id": "S1", "start_s": round(t_start, 3), "end_s": round(t_end, 3), "duration_s": round(t_end - t_start, 3)}],
            "bursts": [],
            "hit_stops": [],
            "stats": {"median": 0.0, "std": 0.0, "max": 0.0},
        }

    # Replace cross-cut spike values with nearest non-cut neighbor to prevent false speed bursts
    cleaned = list(raw_motions)
    n = len(cleaned)
    for i in range(n):
        if cut_flags[i]:
            neighbors = []
            if i - 1 >= 0 and not cut_flags[i - 1]:
                neighbors.append(raw_motions[i - 1])
            if i + 1 < n and not cut_flags[i + 1]:
                neighbors.append(raw_motions[i + 1])
            cleaned[i] = float(np.median(neighbors)) if neighbors else 0.0

    # Light 3-point smoothing within each shot boundary
    smoothed = list(cleaned)
    for i in range(n):
        if cut_flags[i]:
            continue
        vals = [cleaned[i]]
        weights = [0.5]
        if i - 1 >= 0 and not cut_flags[i - 1]:
            vals.append(cleaned[i - 1])
            weights.append(0.25)
        if i + 1 < n and not cut_flags[i + 1]:
            vals.append(cleaned[i + 1])
            weights.append(0.25)
        smoothed[i] = float(sum(v * w for v, w in zip(vals, weights)) / sum(weights))

    arr = np.array(smoothed, dtype=np.float32)
    med = float(np.median(arr))
    std = float(np.std(arr))
    max_m = float(np.max(arr))

    # Build shots
    cut_times = [c["t"] for c in cuts]
    boundaries = [round(t_start, 3)] + cut_times + [round(t_end, 3)]
    shots = []
    for idx in range(len(boundaries) - 1):
        s0, s1 = boundaries[idx], boundaries[idx + 1]
        if s1 - s0 >= 0.05:
            shots.append({
                "shot_id": f"S{len(shots) + 1}",
                "start_s": round(s0, 3),
                "end_s": round(s1, 3),
                "duration_s": round(s1 - s0, 3),
            })

    def _same_shot(t1: float, t2: float) -> bool:
        for ct in cut_times:
            if t1 < ct <= t2:
                return False
        return True

    def _collect_segments(mask_indices: list[int], max_gap_s: float) -> list[tuple[int, int]]:
        if not mask_indices:
            return []
        groups = []
        g_start = mask_indices[0]
        g_prev = mask_indices[0]
        for idx in mask_indices[1:]:
            gap = sampled_times[idx] - sampled_times[g_prev]
            if gap <= max_gap_s + 1e-4 and _same_shot(sampled_times[g_prev], sampled_times[idx]):
                g_prev = idx
            else:
                groups.append((g_start, g_prev))
                g_start = idx
                g_prev = idx
        groups.append((g_start, g_prev))
        return groups

    # Burst detection
    burst_thresh = max(med * 1.6, med + 1.0 * std, 2.5)
    burst_idx = [i for i, v in enumerate(smoothed) if v >= burst_thresh and not cut_flags[i]]
    bursts = []
    for i0, i1 in _collect_segments(burst_idx, max_gap_s=0.15):
        seg_vals = smoothed[i0 : i1 + 1]
        local_peak = max(range(len(seg_vals)), key=lambda k: seg_vals[k])
        pk_i = i0 + local_peak
        s_t = max(t_start, sampled_times[i0] - 0.5 * step)
        e_t = min(t_end, sampled_times[i1] + 0.5 * step)
        bursts.append({
            "start_s": round(s_t, 3),
            "end_s": round(e_t, 3),
            "duration_s": round(e_t - s_t, 3),
            "peak_t": sampled_times[pk_i],
            "peak_motion": round(smoothed[pk_i], 3),
        })

    # Hit-stop / slow-motion valley detection
    hit_stops = []
    if max_m >= 1.5:
        hit_thresh = min(max(med * 0.35, 0.3), 0.9)
        hit_idx = [i for i, v in enumerate(smoothed) if v <= hit_thresh and not cut_flags[i]]
        for i0, i1 in _collect_segments(hit_idx, max_gap_s=0.12):
            s_t = max(t_start, sampled_times[i0] - 0.5 * step)
            e_t = min(t_end, sampled_times[i1] + 0.5 * step)
            dur_seg = e_t - s_t
            if dur_seg >= 0.16:
                seg_vals = smoothed[i0 : i1 + 1]
                hit_stops.append({
                    "start_s": round(s_t, 3),
                    "end_s": round(e_t, 3),
                    "duration_s": round(dur_seg, 3),
                    "mid_t": round(0.5 * (s_t + e_t), 3),
                    "min_motion": round(min(seg_vals), 3),
                })

    return {
        "times": sampled_times,
        "motions": [round(v, 3) for v in smoothed],
        "cuts": cuts,
        "shots": shots,
        "bursts": bursts,
        "hit_stops": hit_stops,
        "stats": {
            "median": round(med, 3),
            "std": round(std, 3),
            "max": round(max_m, 3),
            "burst_threshold": round(burst_thresh, 3),
        },
    }


def analyze_audio_envelope(video_path: Path, t_start: float, t_end: float, has_audio: bool) -> dict:
    import numpy as np

    if not has_audio:
        return {"times": [], "rms_norm": [], "audio_peaks": [], "audio_drops": []}

    dur = max(0.05, t_end - t_start)
    sr = 8000
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{t_start:.3f}",
        "-t", f"{dur:.3f}",
        "-i", str(video_path),
        "-vn", "-ac", "1", "-ar", str(sr),
        "-f", "s16le", "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=False)
    raw = proc.stdout or b""
    if len(raw) < 4:
        return {"times": [], "rms_norm": [], "audio_peaks": [], "audio_drops": []}

    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    win = int(sr * 0.05)  # 50 ms window
    n_wins = len(samples) // win
    if n_wins < 2:
        return {"times": [], "rms_norm": [], "audio_peaks": [], "audio_drops": []}

    reshaped = samples[: n_wins * win].reshape(n_wins, win)
    rms = np.sqrt(np.mean(reshaped * reshaped, axis=1))
    ref_peak = float(np.max(rms))
    if ref_peak <= 1e-6:
        return {"times": [], "rms_norm": [], "audio_peaks": [], "audio_drops": []}

    norm = rms / ref_peak
    times = [round(t_start + (i + 0.5) * 0.05, 3) for i in range(n_wins)]
    med_norm = float(np.median(norm))

    # Peaks
    peak_thresh = max(0.65, med_norm * 2.2)
    peaks = []
    for i in range(n_wins):
        v = float(norm[i])
        if v < peak_thresh:
            continue
        left = float(norm[i - 1]) if i > 0 else 0.0
        right = float(norm[i + 1]) if i + 1 < n_wins else 0.0
        if v >= left and v >= right:
            t_pk = times[i]
            if not peaks or t_pk - peaks[-1]["t"] >= 0.25:
                peaks.append({"t": t_pk, "norm_rms": round(v, 3)})
            elif v > peaks[-1]["norm_rms"]:
                peaks[-1] = {"t": t_pk, "norm_rms": round(v, 3)}

    # Audio drops (vacuum silence right after high energy)
    drops = []
    i = 0
    lookback_wins = 12  # 0.6s
    while i < n_wins:
        if norm[i] <= 0.10:
            j = i
            while j + 1 < n_wins and norm[j + 1] <= 0.10:
                j += 1
            dur_drop = (j - i + 1) * 0.05
            if dur_drop >= 0.15:
                pre_start = max(0, i - lookback_wins)
                pre_slice = norm[pre_start:i]
                pre_peak = float(np.max(pre_slice)) if len(pre_slice) > 0 else 0.0
                if pre_peak >= 0.45:
                    drops.append({
                        "start_s": round(t_start + i * 0.05, 3),
                        "end_s": round(t_start + (j + 1) * 0.05, 3),
                        "duration_s": round(dur_drop, 3),
                        "pre_peak_norm": round(pre_peak, 3),
                        "min_norm": round(float(np.min(norm[i : j + 1])), 4),
                    })
            i = j + 1
        else:
            i += 1

    return {
        "times": times,
        "rms_norm": [round(float(x), 4) for x in norm],
        "audio_peaks": peaks,
        "audio_drops": drops,
    }


def _ascii_safe(text: str) -> str:
    cleaned = "".join(ch if 32 <= ord(ch) < 127 else "_" for ch in text)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned or "video"


def render_motion_curve(
    out_png: Path,
    video_name: str,
    meta: dict,
    t_start: float,
    t_end: float,
    vis: dict,
    aud: dict,
) -> None:
    from PIL import Image, ImageDraw

    W, H = 1200, 540
    bg = (16, 18, 24, 255)
    base = Image.new("RGBA", (W, H), bg)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(base)
    ov_draw = ImageDraw.Draw(overlay)

    pad_l, pad_r = 72, 30
    plot_w = W - pad_l - pad_r
    top_y0, top_y1 = 68, 286
    bot_y0, bot_y1 = 318, 506
    span_t = max(0.1, t_end - t_start)

    def t_to_x(t: float) -> int:
        ratio = max(0.0, min(1.0, (t - t_start) / span_t))
        return int(round(pad_l + ratio * plot_w))

    # Header bar
    draw.rectangle([0, 0, W, 58], fill=(24, 28, 38, 255))
    draw.line([(0, 58), (W, 58)], fill=(55, 62, 80, 255), width=1)
    safe_name = _ascii_safe(video_name)[:48]
    hdr1 = (
        f"VIDEO: {safe_name}  |  {meta['width']}x{meta['height']} @ {meta['fps']}fps  |  "
        f"Range: {t_start:.2f}s - {t_end:.2f}s ({span_t:.2f}s)"
    )
    hdr2 = (
        f"Cuts: {len(vis['cuts'])}  |  Shots: {len(vis['shots'])}  |  "
        f"Bursts: {len(vis['bursts'])}  |  Hit-Stops: {len(vis['hit_stops'])}  |  "
        f"Audio Peaks: {len(aud['audio_peaks'])}  |  Audio Drops: {len(aud['audio_drops'])}"
    )
    draw.text((18, 10), hdr1, fill=(235, 240, 250, 255))
    draw.text((18, 32), hdr2, fill=(160, 210, 255, 255))

    # Plot frames & horizontal grid
    for y0, y1, title in (
        (top_y0, top_y1, "VISUAL MOTION INTENSITY (Optical Flow p75)"),
        (bot_y0, bot_y1, "AUDIO RMS ENVELOPE (Normalized)"),
    ):
        draw.rectangle([pad_l, y0, pad_l + plot_w, y1], fill=(22, 25, 33, 255), outline=(65, 72, 92, 255))
        draw.text((pad_l + 8, y0 - 15), title, fill=(195, 205, 220, 255))
        for frac in (0.25, 0.5, 0.75):
            gy = int(round(y1 - frac * (y1 - y0)))
            draw.line([(pad_l, gy), (pad_l + plot_w, gy)], fill=(38, 43, 56, 255), width=1)

    # Shaded regions on overlay
    for b in vis["bursts"]:
        x0, x1 = t_to_x(b["start_s"]), max(t_to_x(b["end_s"]), t_to_x(b["start_s"]) + 4)
        ov_draw.rectangle([x0, top_y0 + 1, x1, top_y1 - 1], fill=(255, 140, 30, 65))
        draw.text((x0 + 2, top_y0 + 4), "BURST", fill=(255, 185, 80, 255))

    for hs in vis["hit_stops"]:
        x0, x1 = t_to_x(hs["start_s"]), max(t_to_x(hs["end_s"]), t_to_x(hs["start_s"]) + 4)
        ov_draw.rectangle([x0, top_y0 + 1, x1, top_y1 - 1], fill=(40, 210, 230, 60))
        draw.text((x0 + 2, top_y0 + 18), "HIT-STOP", fill=(110, 235, 245, 255))

    for dr in aud["audio_drops"]:
        x0, x1 = t_to_x(dr["start_s"]), max(t_to_x(dr["end_s"]), t_to_x(dr["start_s"]) + 4)
        ov_draw.rectangle([x0, bot_y0 + 1, x1, bot_y1 - 1], fill=(210, 70, 220, 60))
        draw.text((x0 + 2, bot_y0 + 6), "VACUUM", fill=(240, 150, 255, 255))

    base = Image.alpha_composite(base, overlay)
    draw = ImageDraw.Draw(base)

    # Visual motion curve
    m_vals = vis["motions"]
    m_times = vis["times"]
    m_max = max(3.0, max(m_vals) * 1.1) if m_vals else 5.0
    draw.text((14, top_y0 - 4), f"{m_max:.1f}", fill=(140, 150, 170, 255))
    draw.text((14, (top_y0 + top_y1) // 2 - 6), f"{m_max * 0.5:.1f}", fill=(140, 150, 170, 255))
    draw.text((14, top_y1 - 10), "0.0", fill=(140, 150, 170, 255))

    if len(m_times) >= 2:
        pts = [
            (t_to_x(t), int(round(top_y1 - min(1.0, max(0.0, v / m_max)) * (top_y1 - top_y0 - 8) - 4)))
            for t, v in zip(m_times, m_vals)
        ]
        draw.line(pts, fill=(90, 230, 170, 255), width=2)

    # Audio envelope curve
    a_vals = aud["rms_norm"]
    a_times = aud["times"]
    draw.text((14, bot_y0 - 4), "1.0", fill=(140, 150, 170, 255))
    draw.text((14, (bot_y0 + bot_y1) // 2 - 6), "0.5", fill=(140, 150, 170, 255))
    draw.text((14, bot_y1 - 10), "0.0", fill=(140, 150, 170, 255))

    if len(a_times) >= 2:
        pts_a = [
            (t_to_x(t), int(round(bot_y1 - min(1.0, max(0.0, v)) * (bot_y1 - bot_y0 - 8) - 4)))
            for t, v in zip(a_times, a_vals)
        ]
        draw.line(pts_a, fill=(255, 200, 75, 255), width=2)
        for pk in aud["audio_peaks"]:
            px = t_to_x(pk["t"])
            py = int(round(bot_y1 - min(1.0, max(0.0, pk["norm_rms"])) * (bot_y1 - bot_y0 - 8) - 4))
            draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(255, 95, 95, 255))
    else:
        draw.text((pad_l + plot_w // 2 - 60, (bot_y0 + bot_y1) // 2 - 6), "NO AUDIO STREAM", fill=(130, 135, 150, 255))

    # Cuts (dashed red vertical lines across both charts)
    for idx, c in enumerate(vis["cuts"], start=1):
        cx = t_to_x(c["t"])
        for yy in range(top_y0, bot_y1, 10):
            draw.line([(cx, yy), (cx, min(bot_y1, yy + 5))], fill=(255, 85, 85, 255), width=2)
        draw.text((min(W - 85, cx + 4), top_y0 + 34), f"CUT{idx} {c['t']:.2f}s", fill=(255, 120, 120, 255))

    # Bottom time ticks
    tick_step = 0.5 if span_t <= 6.0 else (1.0 if span_t <= 15.0 else 2.0)
    tick_t = math.ceil(t_start / tick_step) * tick_step
    while tick_t <= t_end + 1e-4:
        tx = t_to_x(tick_t)
        draw.line([(tx, bot_y1), (tx, bot_y1 + 5)], fill=(150, 160, 180, 255), width=1)
        draw.text((max(pad_l, min(W - 45, tx - 14)), bot_y1 + 8), f"{tick_t:.1f}s", fill=(175, 185, 205, 255))
        tick_t += tick_step

    out_png.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_png, format="PNG")


def select_keyframes(t_start: float, t_end: float, vis: dict, aud: dict, max_frames: int) -> list[dict]:
    priority_order = {"BURST": 3, "HIT-STOP": 3, "VACUUM": 2, "CUT": 2, "END": 1, "NORM": 0}
    candidates = []

    for b in vis["bursts"]:
        candidates.append({"t": b["peak_t"], "tag": "BURST"})
    for hs in vis["hit_stops"]:
        candidates.append({"t": hs["mid_t"], "tag": "HIT-STOP"})
    for dr in aud["audio_drops"]:
        candidates.append({"t": round(0.5 * (dr["start_s"] + dr["end_s"]), 3), "tag": "VACUUM"})
    for sh in vis["shots"]:
        in_t = min(sh["end_s"], sh["start_s"] + 0.08)
        out_t = max(sh["start_s"], sh["end_s"] - 0.08)
        candidates.append({"t": round(in_t, 3), "tag": "CUT"})
        candidates.append({"t": round(out_t, 3), "tag": "END"})

    # Deduplicate nearby points (< 0.15s), keeping highest priority tag
    candidates.sort(key=lambda x: x["t"])
    merged = []
    for item in candidates:
        t_val = max(t_start, min(max(t_start, t_end - 0.04), item["t"]))
        if merged and abs(t_val - merged[-1]["t"]) < 0.15:
            if priority_order[item["tag"]] > priority_order[merged[-1]["tag"]]:
                merged[-1]["tag"] = item["tag"]
        else:
            merged.append({"t": round(t_val, 3), "tag": item["tag"]})

    # Trim if exceeding max_frames while keeping highest-priority events
    if len(merged) > max_frames:
        indexed = sorted(
            enumerate(merged),
            key=lambda kv: (priority_order[kv[1]["tag"]], -kv[0]),
            reverse=True,
        )[:max_frames]
        kept_indices = sorted(k for k, _ in indexed)
        merged = [merged[k] for k in kept_indices]

    # Fill remaining slots uniformly
    span = max(0.1, t_end - t_start)
    if len(merged) < max_frames:
        grid_n = max_frames * 2
        for k in range(grid_n):
            if len(merged) >= max_frames:
                break
            cand_t = round(t_start + (k + 0.5) * (span / grid_n), 3)
            cand_t = min(max(t_start, t_end - 0.04), cand_t)
            if all(abs(cand_t - m["t"]) >= 0.15 for m in merged):
                merged.append({"t": cand_t, "tag": "NORM"})

    merged.sort(key=lambda x: x["t"])

    # Assign shot_id
    for idx, item in enumerate(merged, start=1):
        sid = "S1"
        for sh in vis["shots"]:
            if sh["start_s"] - 1e-3 <= item["t"] <= sh["end_s"] + 1e-3:
                sid = sh["shot_id"]
                break
        item["index"] = idx
        item["shot_id"] = sid
    return merged[:max_frames]


def _grab_frame_rgb(video_path: Path, ts: float, cell_w: int, tmp_dir: Path, idx: int):
    from PIL import Image

    tmp_jpg = tmp_dir / f"kf_{idx:03d}.jpg"

    def _run(seek_s: float) -> None:
        subprocess.check_call([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{seek_s:.3f}",
            "-i", str(video_path),
            "-frames:v", "1",
            "-vf", f"scale={cell_w}:-2:flags=lanczos",
            "-q:v", "3",
            str(tmp_jpg),
        ])

    try:
        _run(ts)
    except subprocess.CalledProcessError:
        if ts > 0.0:
            _run(0.0)
        else:
            raise
    with Image.open(tmp_jpg) as im:
        return im.convert("RGB")


def render_keyframe_strip(
    out_jpg: Path,
    video_path: Path,
    meta: dict,
    keyframes: list[dict],
    max_kb: int = 800,
) -> int:
    from PIL import Image, ImageDraw

    if not keyframes:
        raise RuntimeError("No keyframes selected for strip.")

    cols = 4
    rows = max(1, math.ceil(len(keyframes) / cols))
    cell_w = 400
    vw = max(1, int(meta.get("width") or 1280))
    vh = max(1, int(meta.get("height") or 720))
    cell_h = max(160, int(round(cell_w * (vh / vw))) // 2 * 2)

    canvas = Image.new("RGB", (cols * cell_w, rows * cell_h), (18, 18, 22))
    draw = ImageDraw.Draw(canvas)

    with tempfile.TemporaryDirectory(prefix="vrs_kf_") as tmp:
        tmp_dir = Path(tmp)
        for i, kf in enumerate(keyframes):
            r = i // cols
            c = i % cols
            x0, y0 = c * cell_w, r * cell_h
            try:
                im = _grab_frame_rgb(video_path, kf["t"], cell_w, tmp_dir, i)
                fw, fh = im.size
                scale_fit = min(cell_w / max(1, fw), cell_h / max(1, fh))
                nw = max(1, int(round(fw * scale_fit)))
                nh = max(1, int(round(fh * scale_fit)))
                if (nw, nh) != (fw, fh):
                    im = im.resize((nw, nh), Image.LANCZOS)
                px = x0 + (cell_w - nw) // 2
                py = y0 + (cell_h - nh) // 2
                canvas.paste(im, (px, py))
            except Exception as exc:
                draw.rectangle([x0, y0, x0 + cell_w, y0 + cell_h], fill=(50, 20, 20))
                draw.text((x0 + 10, y0 + 28), f"ERR: {_ascii_safe(str(exc))[:36]}", fill=(255, 160, 160))

            label = f"#{kf['index']:02d} {kf['shot_id']} {kf['t']:05.2f}s [{kf['tag']}]"
            badge_w = min(cell_w - 8, len(label) * 7 + 14)
            draw.rectangle([x0 + 4, y0 + 4, x0 + 4 + badge_w, y0 + 22], fill=(0, 0, 0))
            draw.text((x0 + 9, y0 + 7), label, fill=(255, 240, 80))

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    max_bytes = max(64, max_kb) * 1024
    img_to_save = canvas
    for scale in (1.0, 0.85):
        if scale < 1.0:
            img_to_save = canvas.resize(
                (max(320, int(canvas.width * scale)), max(180, int(canvas.height * scale))),
                Image.LANCZOS,
            )
        for q in (86, 80, 72, 64):
            img_to_save.save(out_jpg, format="JPEG", quality=q, optimize=True)
            sz = out_jpg.stat().st_size
            if sz <= max_bytes:
                return sz
    return out_jpg.stat().st_size


def downsample_series(times: list, values: list, max_pts: int = 120) -> dict:
    if len(times) <= max_pts:
        return {"t": times, "v": values}
    step = len(times) / max_pts
    idxs = [min(len(times) - 1, int(i * step)) for i in range(max_pts)]
    return {"t": [times[i] for i in idxs], "v": [values[i] for i in idxs]}


def default_out_dir(video_path: Path, sha256_12: str) -> Path:
    safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", video_path.stem).strip("_") or "ref"
    folder_name = f"{safe_stem}_{sha256_12[:8]}"
    if video_path.parent.name.lower() == "inbox":
        base = video_path.parent.parent / "_analysis"
    else:
        base = video_path.parent / "_analysis"
    return base / folder_name


def main() -> None:
    parser = argparse.ArgumentParser(description="Quantitatively dissect a reference video for prompt engineering.")
    parser.add_argument("--video", required=True, help="Path to input video file")
    parser.add_argument("--out-dir", default="", help="Output directory for analysis artifacts")
    parser.add_argument("--start", type=float, default=0.0, help="Segment start in seconds")
    parser.add_argument("--end", type=float, default=None, help="Segment end in seconds (default: full video)")
    parser.add_argument("--sample-fps", type=float, default=12.0, help="Frame sampling FPS for motion/cut analysis")
    parser.add_argument("--max-frames", type=int, default=16, help="Max keyframes in contact strip")
    parser.add_argument("--overview-max-kb", type=int, default=800, help="Max JPEG size of keyframe_strip.jpg in KB")
    parser.add_argument("--registry", default="", help="Path to analyzed_videos.json for deduplication check")
    parser.add_argument("--force", action="store_true", help="Force re-analysis even if present in registry")
    args = parser.parse_args()

    video_path = Path(args.video).resolve()
    if not video_path.is_file():
        raise SystemExit(f"Video file not found: {video_path}")

    sha12 = compute_sha256_12(video_path)
    meta = probe_video_meta(video_path)
    total_dur = meta["duration_s"]
    t_start = max(0.0, float(args.start))
    t_end = min(total_dur, float(args.end)) if args.end is not None else total_dur
    if t_end <= t_start + 0.05:
        raise SystemExit(f"Invalid time range [{t_start}, {t_end}] for video duration {total_dur}s")

    if args.registry and not args.force:
        hit = check_registry(Path(args.registry), sha12, t_start, args.end, total_dur)
        if hit is not None:
            print(json.dumps({
                "status": "already_analyzed",
                "sha256_12": sha12,
                "video": str(video_path),
                "existing": hit,
            }, ensure_ascii=False))
            return

    out_dir = Path(args.out_dir).resolve() if args.out_dir else default_out_dir(video_path, sha12)
    out_dir.mkdir(parents=True, exist_ok=True)

    vol = detect_volume_range(video_path, t_start, t_end) if meta["has_audio"] else {"mean_volume_db": None, "max_volume_db": None}
    vis = analyze_visual_motion(video_path, t_start, t_end, sample_fps=args.sample_fps, src_fps=meta["fps"])
    aud = analyze_audio_envelope(video_path, t_start, t_end, has_audio=meta["has_audio"])

    curve_path = out_dir / "motion_curve.png"
    render_motion_curve(curve_path, video_path.name, meta, t_start, t_end, vis, aud)

    keyframes = select_keyframes(t_start, t_end, vis, aud, max_frames=max(4, args.max_frames))
    strip_path = out_dir / "keyframe_strip.jpg"
    strip_bytes = render_keyframe_strip(strip_path, video_path, meta, keyframes, max_kb=args.overview_max_kb)

    metrics = {
        "status": "analyzed",
        "sha256_12": sha12,
        "video": {
            "filename": video_path.name,
            "path": str(video_path),
            **meta,
        },
        "range": {
            "start_s": round(t_start, 3),
            "end_s": round(t_end, 3),
            "analyzed_duration_s": round(t_end - t_start, 3),
        },
        "volume": vol,
        "cuts": vis["cuts"],
        "shots": vis["shots"],
        "bursts": vis["bursts"],
        "hit_stops": vis["hit_stops"],
        "motion_stats": vis["stats"],
        "audio_peaks": aud["audio_peaks"],
        "audio_drops": aud["audio_drops"],
        "selected_keyframes": keyframes,
        "curves_summary": {
            "motion": downsample_series(vis["times"], vis["motions"], 120),
            "audio_rms_norm": downsample_series(aud["times"], aud["rms_norm"], 120),
        },
        "artifacts": {
            "out_dir": str(out_dir),
            "motion_curve_png": str(curve_path),
            "keyframe_strip_jpg": str(strip_path),
            "keyframe_strip_bytes": strip_bytes,
        },
    }
    metrics_path = out_dir / "metrics.json"
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "status": "analyzed",
        "sha256_12": sha12,
        "out_dir": str(out_dir),
        "metrics_json": str(metrics_path),
        "motion_curve_png": str(curve_path),
        "keyframe_strip_jpg": str(strip_path),
        "keyframe_strip_bytes": strip_bytes,
        "cuts_count": len(vis["cuts"]),
        "shots_count": len(vis["shots"]),
        "bursts_count": len(vis["bursts"]),
        "hit_stops_count": len(vis["hit_stops"]),
        "audio_peaks_count": len(aud["audio_peaks"]),
        "audio_drops_count": len(aud["audio_drops"]),
    }
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
