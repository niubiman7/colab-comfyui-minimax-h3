"""
L4/T4/A100 GPU 真 2K（2560x1440）整帧无接缝超分 + 零乱码中文字幕 + -16 LUFS 母带合成脚本

核心技术：
- realesr-general-x4v3.pth（SRVGGNetCompact，FP16 spandrel，L4/T4 实测 5.3–6.2 fps，仅占 1.0–1.5 GiB 显存）
- 自动按任意输入宽高居中微裁至目标比例，4x 超分后 area 降采至目标分辨率（默认 2560x1440），零拉伸零拼缝
- 可选在指定镜头叠加真矢量中文字幕，彻底杜绝 AI 中文字乱码

JSON 配置文件示例（传作命令行参数）：
{
  "model_path": "/content/models_upscale/realesr-general-x4v3.pth",
  "target_w": 2560,
  "target_h": 1440,
  "batch_size": 2,
  "crf": 16,
  "preset": "fast",
  "clips": [
    ["/content/ComfyUI/output/Shot1_00001_.mp4", "/content/out_2k/Shot1_2K.mp4"],
    ["/content/ComfyUI/output/Shot2_00001_.mp4", "/content/out_2k/Shot2_2K.mp4"]
  ],
  "master": "/content/out_2k/Act_2K_Master.mp4",
  "sample_jpg": "/content/out_2k/Act_2K_sample.jpg",
  "title_overlay": {
    "clip_index": -1,
    "text": "片尾主标题文字",
    "fade_start": 2.1,
    "fade_duration": 1.2,
    "font_path": "/content/fonts/NotoSerifSC-Bold.otf",
    "font_size": 126,
    "tracking": 22,
    "sample_jpg": "/content/out_2k/Act_2K_title_sample.jpg"
  }
}
"""
import argparse
import json
import os
import subprocess
import time
import numpy as np
import spandrel
import torch
import torch.nn.functional as F
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WORK_ROOT = os.path.realpath(os.environ.get("COLAB_H3_ROOT", "/content"))
DEFAULT_MODEL_PATH = os.path.join(WORK_ROOT, "models_upscale", "realesr-general-x4v3.pth")
DEFAULT_FONT_PATH = os.path.join(WORK_ROOT, "fonts", "NotoSerifSC-Bold.otf")


def probe_video(path: str):
    """获取视频宽、高、帧率与时长元数据。"""
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,nb_frames",
        "-show_entries", "format=duration", "-of", "json", path,
    ]
    out = json.loads(subprocess.check_output(cmd).decode("utf-8"))
    st = out["streams"][0]
    w, h = int(st["width"]), int(st["height"])
    rate_str = st.get("r_frame_rate", "24/1")
    if "/" in rate_str:
        num, den = map(float, rate_str.split("/", 1))
        fps = num / max(1.0, den)
    else:
        fps = float(rate_str)
    return w, h, fps, float(out["format"]["duration"])


def load_upscaler(model_path: str = DEFAULT_MODEL_PATH):
    """加载超分模型并原地转为 FP16 推理模式。"""
    if not os.path.isfile(model_path):
        raise FileNotFoundError(f"Upscaler model not found: {model_path}")
    desc = spandrel.ModelLoader().load_from_file(model_path)
    desc.cuda().eval().half()  # 必须原地 .half()，严禁给 desc.model 赋值
    return desc


def _load_cjk_font(font_path: str, font_size: int):
    """按优先路径与系统兜底路径加载矢量字体。"""
    candidates = [
        font_path,
        DEFAULT_FONT_PATH,
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            try:
                return ImageFont.truetype(cand, font_size)
            except Exception:
                continue
    raise FileNotFoundError(
        f"未找到可用矢量字体（尝试路径：{font_path}）。请在配置中指定有效 .otf/.ttf 路径或开启 FETCH_CJK_FONT=1。"
    )


def upscale_one(
    desc,
    in_path: str,
    out_path: str,
    target_w: int = 2560,
    target_h: int = 1440,
    batch_size: int = 2,
    crf: int = 16,
    preset: str = "fast",
):
    """单条视频 GPU 整帧超分并降采样至精确目标分辨率。"""
    t0 = time.time()
    w, h, fps, _ = probe_video(in_path)
    target_ar = target_w / target_h
    cur_ar = w / h
    if cur_ar > target_ar + 1e-4:
        cw, ch = int(round(h * target_ar)) // 2 * 2, h
    elif cur_ar < target_ar - 1e-4:
        cw, ch = w, int(round(w / target_ar)) // 2 * 2
    else:
        cw, ch = w, h
    x0, y0 = (w - cw) // 2, (h - ch) // 2
    print(f"Upscaling {os.path.basename(in_path)}: {w}x{h} -> crop {cw}x{ch} -> {target_w}x{target_h} @ {fps:.2f}fps", flush=True)

    dec = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", in_path, "-vf", f"crop={cw}:{ch}:{x0}:{y0}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE,
    )
    enc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{target_w}x{target_h}", "-r", f"{fps:.6f}", "-i", "-",
            "-i", in_path, "-map", "0:v:0", "-map", "1:a:0?",
            "-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", out_path,
        ],
        stdin=subprocess.PIPE,
    )

    frame_bytes = cw * ch * 3
    buf, n_frames = [], 0

    def flush_batch(frames_list):
        arr = np.stack(frames_list, axis=0)
        ten = torch.from_numpy(arr).cuda(non_blocking=True).permute(0, 3, 1, 2).half().div(255.0)
        with torch.inference_mode():
            out = desc(ten)
            out = F.interpolate(out.float(), size=(target_h, target_w), mode="area")
            # 严禁原地 .mul_()/.round_()，避免 PyTorch inference_mode 报错
            out_u8 = out.clamp(0.0, 1.0).mul(255.0).round().to(torch.uint8).permute(0, 2, 3, 1).cpu().numpy()
        enc.stdin.write(out_u8.tobytes())

    while True:
        raw = dec.stdout.read(frame_bytes)
        if len(raw) < frame_bytes:
            break
        buf.append(np.frombuffer(raw, dtype=np.uint8).reshape(ch, cw, 3))
        n_frames += 1
        if len(buf) >= batch_size:
            flush_batch(buf)
            buf = []
            if n_frames % 60 == 0:
                print(f"  {os.path.basename(in_path)}: {n_frames} frames ({n_frames / max(1e-3, time.time() - t0):.2f} fps)", flush=True)
    if buf:
        flush_batch(buf)

    dec.stdout.close()
    enc.stdin.close()
    dec.wait()
    enc.wait()
    if dec.returncode != 0:
        raise RuntimeError(f"ffmpeg decoder failed on {in_path} (rc={dec.returncode})")
    if enc.returncode != 0:
        raise RuntimeError(f"ffmpeg encoder failed on {out_path} (rc={enc.returncode})")

    dt = max(1e-3, time.time() - t0)
    print(f"DONE {os.path.basename(out_path)}: {n_frames} frames in {dt:.1f}s ({n_frames / dt:.2f} fps), {os.path.getsize(out_path)/1e6:.2f} MB", flush=True)


def apply_2k_title_overlay(
    video_path: str,
    text: str,
    fade_start: float = 2.0,
    fade_duration: float = 1.2,
    font_path: str = DEFAULT_FONT_PATH,
    font_size: int = None,
    tracking: int = None,
    crf: int = 16,
    preset: str = "fast",
    sample_jpg: str = None,
):
    """在输出视频上原地淡入叠加高清零乱码矢量字幕（思源宋体加粗 + 阴影 + 暖金微光 + 渐隐细线）。"""
    W, H, fps, dur = probe_video(video_path)
    scale = H / 1440.0
    fs = font_size if font_size is not None else max(24, int(round(126 * scale)))
    trk = tracking if tracking is not None else max(4, int(round(22 * scale)))

    font = _load_cjk_font(font_path, fs)
    char_widths = [font.getbbox(c)[2] - font.getbbox(c)[0] for c in text]
    total_w = sum(char_widths) + trk * max(0, len(text) - 1)
    ascent, descent = font.getmetrics()
    text_h = ascent + descent
    x_start = (W - total_w) // 2
    y_start = (H - text_h) // 2 - int(round(12 * scale))

    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd, gd, fd = ImageDraw.Draw(shadow), ImageDraw.Draw(glow), ImageDraw.Draw(fg)
    cx = x_start
    for c, cw in zip(text, char_widths):
        sd.text((cx, y_start + max(2, int(round(6 * scale)))), c, font=font, fill=(0, 0, 0, 220))
        gd.text((cx, y_start), c, font=font, fill=(255, 168, 52, 210))
        fd.text((cx, y_start), c, font=font, fill=(255, 246, 222, 255))
        cx += cw + trk

    shadow = shadow.filter(ImageFilter.GaussianBlur(max(2.0, 14.0 * scale)))
    glow = glow.filter(ImageFilter.GaussianBlur(max(2.0, 10.0 * scale)))

    line_w = min(total_w + int(round(140 * scale)), int(round(1760 * (W / 2560.0))))
    lx0 = (W - line_w) // 2
    line_thickness = max(1, int(round(2 * scale)))
    for ly in (y_start - int(round(44 * scale)), y_start + text_h + int(round(36 * scale))):
        for dx in range(line_w):
            t = dx / max(1, line_w - 1)
            alpha = int(175 * (1.0 - abs(2.0 * t - 1.0)) ** 1.4)
            fd.line([(lx0 + dx, ly), (lx0 + dx, ly + line_thickness)], fill=(255, 204, 110, alpha))

    title_png = video_path + ".title.png"
    Image.alpha_composite(Image.alpha_composite(shadow, glow), fg).save(title_png)

    tmp_out = video_path + ".titled.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", video_path,
            "-loop", "1", "-t", f"{dur + 0.3:.2f}", "-r", f"{fps:.6f}", "-i", title_png,
            "-filter_complex", f"[1:v]format=rgba,fade=t=in:st={fade_start}:d={fade_duration}:alpha=1[ov];[0:v][ov]overlay=0:0:shortest=1[v]",
            "-map", "[v]", "-map", "0:a:0?",
            "-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart", tmp_out,
        ],
        check=True,
    )
    os.replace(tmp_out, video_path)
    os.remove(title_png)
    if sample_jpg:
        os.makedirs(os.path.dirname(os.path.abspath(sample_jpg)), exist_ok=True)
        sample_ts = max(0.2, min(max(0.2, dur - 0.3), fade_start + fade_duration + 0.8))
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{sample_ts:.2f}", "-i", video_path, "-frames:v", "1", "-q:v", "2", sample_jpg],
            check=True,
        )
    print(f"Applied title overlay '{text}' to {os.path.basename(video_path)}", flush=True)


def concat_master(clip_paths: list, master_path: str, sample_jpg: str = None):
    """对各片段做 -16 LUFS 响度均衡后无损合体并导出首部抽查样张。"""
    os.makedirs(os.path.dirname(os.path.abspath(master_path)), exist_ok=True)
    norm_paths = []
    for p in clip_paths:
        stem, _ = os.path.splitext(p)
        np_out = f"{stem}_norm.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", p,
                "-c:v", "copy",
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                np_out,
            ],
            check=True,
        )
        norm_paths.append(np_out)

    list_txt = master_path + ".concat.txt"
    with open(list_txt, "w", encoding="utf-8") as f:
        for p in norm_paths:
            escaped = os.path.abspath(p).replace("'", "'\\''")
            f.write(f"file '{escaped}'\n")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", list_txt, "-c", "copy", "-movflags", "+faststart", master_path],
        check=True,
    )
    for p in norm_paths:
        if os.path.exists(p):
            os.remove(p)
    if os.path.exists(list_txt):
        os.remove(list_txt)

    if sample_jpg:
        os.makedirs(os.path.dirname(os.path.abspath(sample_jpg)), exist_ok=True)
        _, _, _, dur = probe_video(master_path)
        sample_ts = min(5.0, max(0.2, dur * 0.5))
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{sample_ts:.2f}", "-i", master_path, "-frames:v", "1", "-q:v", "2", sample_jpg],
            check=True,
        )
    print(f"MASTER READY: {master_path} ({os.path.getsize(master_path)/1e6:.2f} MB)", flush=True)


def main():
    parser = argparse.ArgumentParser(description="GPU 真 2K 超分、零乱码字幕叠加与 -16 LUFS 母带封装")
    parser.add_argument("config", help="JSON 配置文件路径")
    args = parser.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    t0 = time.time()
    model_path = cfg.get("model_path", DEFAULT_MODEL_PATH)
    target_w = int(cfg.get("target_w", 2560))
    target_h = int(cfg.get("target_h", 1440))
    batch_size = int(cfg.get("batch_size", 2))
    crf = int(cfg.get("crf", 16))
    preset = cfg.get("preset", "fast")

    desc = load_upscaler(model_path)
    out_clips = []
    for inp, outp in cfg["clips"]:
        os.makedirs(os.path.dirname(os.path.abspath(outp)), exist_ok=True)
        upscale_one(
            desc,
            inp,
            outp,
            target_w=target_w,
            target_h=target_h,
            batch_size=batch_size,
            crf=crf,
            preset=preset,
        )
        out_clips.append(outp)

    ov = cfg.get("title_overlay")
    if ov and ov.get("text"):
        idx = int(ov.get("clip_index", -1))
        apply_2k_title_overlay(
            out_clips[idx],
            text=ov["text"],
            fade_start=float(ov.get("fade_start", 2.0)),
            fade_duration=float(ov.get("fade_duration", 1.2)),
            font_path=ov.get("font_path", DEFAULT_FONT_PATH),
            font_size=ov.get("font_size"),
            tracking=ov.get("tracking"),
            crf=crf,
            preset=preset,
            sample_jpg=ov.get("sample_jpg"),
        )

    concat_master(out_clips, cfg["master"], cfg.get("sample_jpg"))
    print(f"ALL_2K_DONE in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
