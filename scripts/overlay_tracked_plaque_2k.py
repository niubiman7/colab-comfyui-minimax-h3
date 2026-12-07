"""
真 2K（2560x1440）场景实体立牌/展示牌逐帧平滑跟踪与矢量清晰文字贴印工具（通用版）

适用场景：
- AI 视频中前景/桌面带有需要清晰展示品牌名、英文/中文标识的实体展示牌、立牌或商品标牌。
- 彻底杜绝 AI 原生生字经 4x 超分后产生镂空重影、毛边杂乱或错拼的问题。

标准四步用法：
1. 生成 720p 原片时在提示词中要求前景立牌保持纯白无字（completely blank matte-white rectangular plaque）。
2. 先用 upscale_2k_master.py 将原片整帧超分至真 2K（2560x1440）。
3. 运行本脚本：
   - 阶段 A（track）：Sobel 梯度逐帧跟踪立牌四边 (x1, y1, x2, y2)，避开中心潜在涂鸦仅以左右干净边段计算恒定物理宽高比 AR，中值滤波 + 4 阶多项式平滑消除抖动，并输出 3x2 绿框调试图供肉眼校验。
   - 阶段 B（render）：加载经 ImageFont.truetype() 实测校验的真矢量 TTF/OTF 字体（默认 jsDelivr CDN 拉取 Poppins-Bold.ttf），构建带暖白桌面光影渐变、亚光微粒、3D 圆角倒角微高光、底投影与清晰矢量文字的高清 RGBA 立牌图层，按每帧边界 Lanczos 等比缩放并匹配前段浅景深微柔化编码输出真 2K 成片。

CLI 示例：
    python overlay_tracked_plaque_2k.py \
        --input /content/out_2k/Shot3_raw_2K.mp4 \
        --output /content/out_2k/Shot3_2K.mp4 \
        --text "YOUR BRAND" \
        --roi "0.29,0.58,0.68,0.97" \
        --init-frame 120
"""
import argparse
import os
import subprocess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def _default_font_dir() -> str:
    """优先使用 COLAB_H3_ROOT/fonts（若目录存在），否则回退用户级缓存目录以便本机离线运行。"""
    work_root = os.environ.get("COLAB_H3_ROOT", "/content").strip() or "/content"
    if os.path.isdir(work_root):
        return os.path.join(work_root, "fonts")
    return os.path.join(os.path.expanduser("~"), ".cache", "colab_h3_fonts")


def parse_roi(roi_str: str, ref_w: int = 640, ref_h: int = 360) -> tuple:
    """
    解析初始跟踪搜索框（支持 640x360 像素坐标如 '185,210,435,350' 或 0~1 归一化比例如 '0.29,0.58,0.68,0.97'）。
    返回 (x1, y1, x2, y2) 整数像素元组。
    """
    parts = [float(x.strip()) for x in roi_str.split(",")]
    if len(parts) != 4:
        raise ValueError(f"--roi 必须包含 4 个逗号分隔数值，当前为: {roi_str!r}")
    if all(0.0 <= v <= 1.0 for v in parts):
        x1 = int(round(parts[0] * ref_w))
        y1 = int(round(parts[1] * ref_h))
        x2 = int(round(parts[2] * ref_w))
        y2 = int(round(parts[3] * ref_h))
    else:
        x1, y1, x2, y2 = [int(round(v)) for v in parts]

    x1 = max(0, min(ref_w - 40, x1))
    y1 = max(0, min(ref_h - 40, y1))
    x2 = max(x1 + 40, min(ref_w, x2))
    y2 = max(y1 + 40, min(ref_h, y2))
    return (x1, y1, x2, y2)


def parse_hex_color(color_str: str, alpha: int = None) -> tuple:
    """解析 '#RRGGBB' 或 'R,G,B' 颜色字符串，返回 RGB 或 RGBA 元组。"""
    s = color_str.strip()
    if s.startswith("#"):
        s = s[1:]
        if len(s) != 6:
            raise ValueError(f"无效十六进制颜色值: {color_str!r}")
        rgb = (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    else:
        nums = [int(v.strip()) for v in s.split(",")]
        if len(nums) not in (3, 4):
            raise ValueError(f"无效 RGB 颜色值: {color_str!r}")
        rgb = tuple(max(0, min(255, c)) for c in nums[:3])
        if alpha is None and len(nums) == 4:
            alpha = max(0, min(255, nums[3]))
    return rgb if alpha is None else (rgb[0], rgb[1], rgb[2], alpha)


def pick_valid_font(preferred_path: str = None, font_dir: str = None) -> str:
    """下载并实测校验可用矢量 TTF/OTF 字体，规避 GitHub raw 404 HTML 陷阱。"""
    fdir = font_dir or _default_font_dir()
    os.makedirs(fdir, exist_ok=True)
    cdn_urls = {
        os.path.join(fdir, "Poppins-Bold.ttf"): "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/poppins/Poppins-Bold.ttf",
        os.path.join(fdir, "Fredoka-SemiBold.ttf"): "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/fredoka/static/Fredoka-SemiBold.ttf",
    }
    for p, u in cdn_urls.items():
        valid = False
        if os.path.exists(p) and os.path.getsize(p) > 20000:
            try:
                ImageFont.truetype(p, 48)
                valid = True
            except Exception:
                pass
        if not valid:
            subprocess.run(["curl", "-fsSL", "-o", p, u], check=False)

    candidates = []
    if preferred_path:
        candidates.append(preferred_path)
    candidates.extend([
        os.path.join(fdir, "Poppins-Bold.ttf"),
        os.path.join(fdir, "Fredoka-SemiBold.ttf"),
        os.path.join(fdir, "NotoSerifSC-Bold.otf"),
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ])
    for p in candidates:
        if p and os.path.exists(p):
            try:
                ImageFont.truetype(p, 48)
                print(f"SELECTED FONT: {p} ({os.path.getsize(p)} bytes)")
                return p
            except Exception:
                pass
    raise RuntimeError("No valid TrueType/OpenType font found")


def track_plaque_2k(
    video_path: str,
    init_frame: int = 120,
    init_search_640=(185, 210, 435, 350),
    expand_px: float = 4.0,
    ar_y_ratio_range=(0.35, 0.62),
    default_ar: float = 2.02,
    debug_out: str = None,
):
    """在 2K 视频上逐帧检测前景矩形立牌四边，结合恒定物理 AR 平滑拟合输出每帧 [x1, y1, x2, y2]。"""
    cap = cv2.VideoCapture(video_path)
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames_small = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(cv2.resize(fr, (640, 360), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        frames_small.append(g)
    N = len(frames_small)
    if N == 0:
        cap.release()
        raise RuntimeError(f"无法读取视频帧或视频为空: {video_path}")
    init_frame = max(0, min(init_frame, N - 1))

    sx1_min, sy1_min, sx2_max, sy2_max = init_search_640
    g0 = frames_small[init_frame]
    gx0 = np.abs(cv2.Sobel(g0, cv2.CV_32F, 1, 0, ksize=3))
    gy0 = np.abs(cv2.Sobel(g0, cv2.CV_32F, 0, 1, ksize=3))

    box_w0 = max(40, sx2_max - sx1_min)
    box_h0 = max(40, sy2_max - sy1_min)
    x_inner_pad = max(8, int(box_w0 * 0.16))
    y_band = min(45, max(12, int(box_h0 * 0.35)))
    x_band = min(45, max(12, int(box_w0 * 0.20)))

    y1_0 = sy1_min + int(np.argmax(gy0[sy1_min:sy1_min + y_band, sx1_min + x_inner_pad:sx2_max - x_inner_pad].mean(axis=1)))
    y2_0 = (sy2_max - y_band) + int(np.argmax(gy0[sy2_max - y_band:sy2_max, sx1_min + x_inner_pad:sx2_max - x_inner_pad].mean(axis=1)))
    yv_lo = min(345, y1_0 + 8)
    yv_hi = min(358, max(yv_lo + 10, y2_0 - 8))
    x1_0 = sx1_min + int(np.argmax(gx0[yv_lo:yv_hi, sx1_min:sx1_min + x_band].mean(axis=0)))
    x2_0 = (sx2_max - x_band) + int(np.argmax(gx0[yv_lo:yv_hi, sx2_max - x_band:sx2_max].mean(axis=0)))

    def step_track(g, prev):
        gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3))
        gy = np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))
        x1p, y1p, x2p, y2p = prev
        cur_w = max(30.0, x2p - x1p)
        xa = max(4, int(x1p + cur_w * 0.12))
        xb = min(636, max(xa + 8, int(x2p - cur_w * 0.12)))

        # 动态垂直搜索窗，取消写死画面像素上下界
        ya_s = max(4, int(y1p - 14))
        yb_s = min(356, max(ya_s + 4, int(y1p + 14)))
        y1 = ya_s + int(np.argmax(gy[ya_s:yb_s, xa:xb].mean(axis=1)))

        yv1 = min(350, y1 + 8)
        yv2 = min(356, max(yv1 + 10, int(y2p) - 8))

        # 动态水平搜索窗，适配画面左中右任意位置立牌
        xa1 = max(2, int(x1p - 14))
        xb1 = min(int(x2p - 20), max(xa1 + 4, int(x1p + 14)))
        x1 = xa1 + int(np.argmax(gx[yv1:yv2, xa1:xb1].mean(axis=0)))

        xa2 = max(int(x1 + 20), int(x2p - 14))
        xb2 = min(638, max(xa2 + 4, int(x2p + 14)))
        x2 = xa2 + int(np.argmax(gx[yv1:yv2, xa2:xb2].mean(axis=0)))
        return [x1, y1, x2, y2p]

    boxes = [None] * N
    boxes[init_frame] = [x1_0, y1_0, x2_0, y2_0]
    for i in range(init_frame + 1, N):
        boxes[i] = step_track(frames_small[i], boxes[i - 1])
    for i in range(init_frame - 1, -1, -1):
        boxes[i] = step_track(frames_small[i], boxes[i + 1])

    boxes = np.array(boxes, dtype=np.float64)
    t = np.arange(N, dtype=np.float64)

    def smooth_poly(arr, deg=4, med_k=7):
        med = np.array([np.median(arr[max(0, i - med_k):min(N, i + med_k + 1)]) for i in range(N)])
        eff_deg = min(deg, max(0, N - 1))
        return np.polyval(np.polyfit(t, med, eff_deg), t)

    sx = W / 640.0
    sy = H / 360.0
    tx1 = smooth_poly(boxes[:, 0]) * sx
    ty1 = smooth_poly(boxes[:, 1]) * sy
    tx2 = smooth_poly(boxes[:, 2]) * sx

    # 避开中间潜在 AI 涂鸦区，仅取后半段立牌左右干净边段计算精确恒定物理宽高比 AR
    ars = []
    start_ar = max(0, int(N * 0.55))
    ar_lo, ar_hi = ar_y_ratio_range
    for idx in range(start_ar, max(start_ar + 1, N - 1)):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, fr = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY).astype(np.float32)
        gy = np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))
        x1 = max(0, int(round(tx1[idx])))
        y1 = max(0, int(round(ty1[idx])))
        x2 = min(W, int(round(tx2[idx])))
        pw = max(60, x2 - x1)
        y_lo = int(y1 + pw * ar_lo)
        y_hi = min(H - 12, int(y1 + pw * ar_hi))
        if y_hi <= y_lo + 4:
            continue
        side_margin = max(8, int(pw * 0.04))
        side_span = max(24, int(pw * 0.24))
        lx1, lx2 = min(x2 - 4, x1 + side_margin), min(x2 - 2, x1 + side_margin + side_span)
        rx1, rx2 = max(x1 + 2, x2 - side_margin - side_span), max(x1 + 4, x2 - side_margin)
        if lx2 <= lx1 or rx2 <= rx1:
            continue
        left_s = gy[y_lo:y_hi, lx1:lx2]
        right_s = gy[y_lo:y_hi, rx1:rx2]
        prof = (left_s.mean(axis=1) + right_s.mean(axis=1)) * 0.5
        y2 = y_lo + int(np.argmax(prof))
        ars.append(pw / max(1.0, (y2 - y1)))

    AR = float(np.median(ars)) if ars else float(default_ar)
    ty2 = ty1 + (tx2 - tx1) / AR
    track = np.stack([tx1 - expand_px, ty1 - expand_px, tx2 + expand_px, ty2 + expand_px], axis=1)

    if debug_out:
        os.makedirs(os.path.dirname(os.path.abspath(debug_out)), exist_ok=True)
        check_idxs = [min(N - 1, max(0, int(N * p))) for p in (0.03, 0.20, 0.37, 0.55, 0.77, 0.95)]
        tiles = []
        for idx in check_idxs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, fr = cap.read()
            if not ok:
                continue
            x1, y1, x2, y2 = [int(round(v)) for v in track[idx]]
            cv2.rectangle(fr, (x1, y1), (x2, min(H - 1, y2)), (0, 255, 0), 6)
            cv2.putText(fr, f"f={idx} AR={AR:.2f}", (30, 80), cv2.FONT_HERSHEY_SIMPLEX, 2.0, (0, 255, 0), 5)
            tiles.append(cv2.resize(fr, (640, 360)))
        if len(tiles) == 6:
            grid = np.vstack([np.hstack(tiles[:3]), np.hstack(tiles[3:])])
            cv2.imwrite(debug_out, grid, [cv2.IMWRITE_JPEG_QUALITY, 90])

    cap.release()
    print(f"Tracked {N} frames | calibrated AR={AR:.4f}")
    return track, AR


def build_matte_plaque_rgba(
    text: str,
    ar: float,
    font_path: str,
    base_w: int = 1200,
    pad: int = 40,
    text_rgba=(38, 25, 19, 248),
    bg_rgb=(249, 246, 241),
    text_width_ratio: float = 0.78,
):
    """构建带受光渐变、亚光微粒、3D 圆角倒角微高光、底部软投影与清晰矢量文字的高清立牌图层。"""
    bw = base_w
    bh = int(round(bw / ar))
    cw, ch = bw + pad * 2, bh + pad * 2
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    r = max(16, int(bh * 0.052))
    shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [pad + 2, pad + 10, pad + bw - 2, pad + bh + 12], radius=r, fill=(28, 18, 12, 95)
    )
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(14)))

    grad = np.zeros((bh, bw, 4), dtype=np.uint8)
    y_t = np.linspace(0.0, 1.0, bh)[:, None]
    x_t = np.linspace(-1.0, 1.0, bw)[None, :]
    v_fade = 1.0 - 0.055 * y_t - 0.018 * (x_t ** 2)
    grad[:, :, 0] = np.clip(bg_rgb[0] * v_fade, 0, 255).astype(np.uint8)
    grad[:, :, 1] = np.clip(bg_rgb[1] * v_fade, 0, 255).astype(np.uint8)
    grad[:, :, 2] = np.clip(bg_rgb[2] * v_fade, 0, 255).astype(np.uint8)
    grad[:, :, 3] = 255
    rng = np.random.default_rng(42)
    grad[:, :, :3] = np.clip(grad[:, :, :3].astype(np.float32) + rng.normal(0, 1.1, (bh, bw, 1)), 0, 255).astype(np.uint8)
    body = Image.fromarray(grad)

    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw - 1, bh - 1], radius=r, fill=255)
    body.putalpha(mask)

    bevel = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bevel)
    bd.rounded_rectangle([2, 2, bw - 3, bh - 3], radius=max(4, r - 2), outline=(255, 255, 255, 200), width=4)
    bd.rounded_rectangle([6, 6, bw - 7, bh - 7], radius=max(4, r - 5), outline=(212, 204, 196, 85), width=2)
    body = Image.alpha_composite(body, bevel)

    target_tw = int(bw * text_width_ratio)
    best_fs = 100
    for fs in range(40, 420, 2):
        fnt = ImageFont.truetype(font_path, fs)
        bb = fnt.getbbox(text)
        if bb[2] - bb[0] >= target_tw:
            best_fs = fs
            break
    font = ImageFont.truetype(font_path, best_fs)
    bb = font.getbbox(text)
    tx = (bw - (bb[2] - bb[0])) // 2 - bb[0]
    ty = (bh - (bb[3] - bb[1])) // 2 - bb[1]

    txt_layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(txt_layer).text((tx, ty), text, font=font, fill=text_rgba)
    body = Image.alpha_composite(body, txt_layer)
    body.putalpha(mask)
    canvas.alpha_composite(body, dest=(pad, pad))
    return canvas, pad / bw


def render_tracked_plaque(
    in_2k: str,
    out_2k: str,
    text: str,
    font_path: str = None,
    font_dir: str = None,
    init_frame: int = 120,
    init_search_640=(185, 210, 435, 350),
    expand_px: float = 4.0,
    ar_y_ratio_range=(0.35, 0.62),
    default_ar: float = 2.02,
    dof_fade_frames: int = 35,
    text_rgba=(38, 25, 19, 248),
    bg_rgb=(249, 246, 241),
    text_width_ratio: float = 0.78,
    debug_track_jpg: str = None,
    final_sheet_jpg: str = None,
    final_sample_jpg: str = None,
):
    fp = pick_valid_font(font_path, font_dir=font_dir)
    track, ar = track_plaque_2k(
        in_2k,
        init_frame=init_frame,
        init_search_640=init_search_640,
        expand_px=expand_px,
        ar_y_ratio_range=ar_y_ratio_range,
        default_ar=default_ar,
        debug_out=debug_track_jpg,
    )
    plaque_master, pad_ratio = build_matte_plaque_rgba(
        text=text,
        ar=ar,
        font_path=fp,
        text_rgba=text_rgba,
        bg_rgb=bg_rgb,
        text_width_ratio=text_width_ratio,
    )

    cap = cv2.VideoCapture(in_2k)
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    N = len(track)

    os.makedirs(os.path.dirname(os.path.abspath(out_2k)), exist_ok=True)
    enc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", f"{fps:.6f}", "-i", "-",
            "-i", in_2k, "-map", "0:v:0", "-map", "1:a:0?",
            "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart", out_2k,
        ],
        stdin=subprocess.PIPE,
    )

    for i in range(N):
        ok, fr = cap.read()
        if not ok:
            break
        x1, y1, x2, y2 = track[i]
        pw, ph = max(20.0, x2 - x1), max(20.0, y2 - y1)
        ppad = pw * pad_ratio
        ox1, oy1 = int(round(x1 - ppad)), int(round(y1 - ppad))
        ow, oh = int(round(pw + 2 * ppad)), int(round(ph + 2 * ppad))

        ov = plaque_master.resize((ow, oh), Image.Resampling.LANCZOS)
        if dof_fade_frames > 0 and i < dof_fade_frames:
            blur_r = 0.8 * (1.0 - i / float(dof_fade_frames))
            if blur_r > 0.15:
                ov = ov.filter(ImageFilter.GaussianBlur(blur_r))

        ov_np = np.array(ov)
        cx1, cy1 = max(0, ox1), max(0, oy1)
        cx2, cy2 = min(W, ox1 + ow), min(H, oy1 + oh)
        if cx2 > cx1 and cy2 > cy1:
            sx1, sy1 = cx1 - ox1, cy1 - oy1
            sub = ov_np[sy1:sy1 + (cy2 - cy1), sx1:sx1 + (cx2 - cx1)]
            alpha = sub[:, :, 3:4].astype(np.float32) / 255.0
            fg = sub[:, :, [2, 1, 0]].astype(np.float32)
            bg = fr[cy1:cy2, cx1:cx2].astype(np.float32)
            fr[cy1:cy2, cx1:cx2] = np.clip(fg * alpha + bg * (1.0 - alpha), 0, 255).astype(np.uint8)
        enc.stdin.write(fr.tobytes())

    cap.release()
    enc.stdin.close()
    enc.wait()
    if enc.returncode != 0:
        raise RuntimeError(f"ffmpeg encoder failed on {out_2k} (rc={enc.returncode})")
    print(f"DONE {out_2k}: {os.path.getsize(out_2k)/1e6:.2f} MB")

    if final_sheet_jpg:
        os.makedirs(os.path.dirname(os.path.abspath(final_sheet_jpg)), exist_ok=True)
        idxs = [min(N - 1, max(0, int(N * p))) for p in (0.03, 0.20, 0.37, 0.55, 0.77, 0.95)]
        expr = "+".join(f"eq(n,{k})" for k in idxs)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", out_2k,
            "-vf", f"select='{expr}',scale=640:-1,tile=3x2",
            "-frames:v", "1", "-q:v", "2", final_sheet_jpg,
        ], check=True)
    if final_sample_jpg:
        os.makedirs(os.path.dirname(os.path.abspath(final_sample_jpg)), exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", out_2k,
            "-vf", f"select='eq(n,{min(init_frame, max(0, N - 1))})'",
            "-frames:v", "1", "-q:v", "2", final_sample_jpg,
        ], check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="2K 视频实体立牌逐帧跟踪与清晰矢量文字贴印工具")
    ap.add_argument("--input", required=True, help="输入 2K 视频路径")
    ap.add_argument("--output", required=True, help="输出 2K 视频路径")
    ap.add_argument("--text", required=True, help="立牌印制文字（例如品牌名或英文标题）")
    ap.add_argument("--font", default=None, help="自定义矢量 TTF/OTF 字体路径")
    ap.add_argument("--font-dir", default=None, help="字体下载与缓存目录")
    ap.add_argument("--init-frame", type=int, default=120, help="立牌完全入画且清晰的参考帧索引")
    ap.add_argument("--roi", default="185,210,435,350", help="640x360 像素框或 0~1 比例框 'x1,y1,x2,y2'")
    ap.add_argument("--expand-px", type=float, default=4.0, help="立牌外扩覆盖像素（默认 4.0）")
    ap.add_argument("--ar-range", default="0.35,0.62", help="底边采样 y_offset/width 比例范围 'lo,hi'")
    ap.add_argument("--default-ar", type=float, default=2.02, help="未检出有效底边时的兜底宽高比")
    ap.add_argument("--dof-fade-frames", type=int, default=35, help="前段浅景深微柔化过渡帧数")
    ap.add_argument("--text-color", default="#261913", help="文字颜色 '#RRGGBB' 或 'R,G,B'")
    ap.add_argument("--bg-color", default="#F9F6F1", help="哑光立牌底色 '#RRGGBB' 或 'R,G,B'")
    ap.add_argument("--text-width-ratio", type=float, default=0.78, help="文字占立牌宽度比例 (默认 0.78)")
    ap.add_argument("--debug-track", default=None, help="绿框跟踪调试图输出路径 (.jpg)")
    ap.add_argument("--sheet", default=None, help="成片 3x2 质检拼图输出路径 (.jpg)")
    ap.add_argument("--sample", default=None, help="单帧终检高清样张输出路径 (.jpg)")
    args = ap.parse_args()

    ar_parts = [float(v.strip()) for v in args.ar_range.split(",")]
    if len(ar_parts) != 2:
        raise ValueError(f"--ar-range 必须包含两个逗号分隔浮点数，当前为: {args.ar_range!r}")

    render_tracked_plaque(
        in_2k=args.input,
        out_2k=args.output,
        text=args.text,
        font_path=args.font,
        font_dir=args.font_dir,
        init_frame=args.init_frame,
        init_search_640=parse_roi(args.roi),
        expand_px=args.expand_px,
        ar_y_ratio_range=(ar_parts[0], ar_parts[1]),
        default_ar=args.default_ar,
        dof_fade_frames=args.dof_fade_frames,
        text_rgba=parse_hex_color(args.text_color, alpha=248),
        bg_rgb=parse_hex_color(args.bg_color),
        text_width_ratio=args.text_width_ratio,
        debug_track_jpg=args.debug_track,
        final_sheet_jpg=args.sheet,
        final_sample_jpg=args.sample,
    )
