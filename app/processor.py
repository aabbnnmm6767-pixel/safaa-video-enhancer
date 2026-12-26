"""Core video inspection and FFmpeg enhancement engine for Safaa (صفاء)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Callable, Optional


@dataclass
class VideoInfo:
    width: int
    height: int
    fps: float
    duration: float
    size_bytes: int
    codec: str
    has_audio: bool
    rotation: int = 0

    @property
    def display_width(self) -> int:
        return self.height if abs(self.rotation) in (90, 270) else self.width

    @property
    def display_height(self) -> int:
        return self.width if abs(self.rotation) in (90, 270) else self.height

    def to_dict(self) -> dict:
        data = asdict(self)
        data["display_width"] = self.display_width
        data["display_height"] = self.display_height
        return data


@dataclass
class EnhanceOptions:
    resolution: str = "1080p"  # original, 720p, 1080p, 1440p, 2160p
    fps: str = "60"  # original, 30, 60
    interpolation: str = "fast"  # fast (blend), smooth (optical flow mci)
    sharpen: int = 45  # 0..100
    denoise: int = 25  # 0..100
    color_boost: int = 20  # 0..100
    codec: str = "h264"  # h264, hevc
    quality_crf: int = 18  # 16 (highest) .. 26 (smaller)


TARGET_SHORT_SIDE = {
    "720p": 720,
    "1080p": 1080,
    "1440p": 1440,
    "2160p": 2160,
}


def _parse_fps(rate_str: str) -> float:
    if not rate_str or rate_str == "0/0":
        return 30.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            den_f = float(den)
            return round(float(num) / den_f, 2) if den_f else 30.0
        except ValueError:
            return 30.0
    try:
        return round(float(rate_str), 2)
    except ValueError:
        return 30.0


def probe_video(path: Path) -> VideoInfo:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)

    video_stream = None
    has_audio = False
    for stream in data.get("streams", []):
        ctype = stream.get("codec_type")
        if ctype == "video" and video_stream is None:
            video_stream = stream
        elif ctype == "audio":
            has_audio = True

    if video_stream is None:
        raise ValueError("لم يتم العثور على مسار فيديو صالح داخل الملف.")

    rotation = 0
    tags = video_stream.get("tags") or {}
    if "rotate" in tags:
        try:
            rotation = int(tags["rotate"])
        except ValueError:
            rotation = 0
    for side in video_stream.get("side_data_list") or []:
        if "rotation" in side:
            try:
                rotation = int(side["rotation"])
            except (ValueError, TypeError):
                pass

    fmt = data.get("format") or {}
    duration = float(fmt.get("duration") or video_stream.get("duration") or 0.0)
    size_bytes = int(fmt.get("size") or path.stat().st_size)

    return VideoInfo(
        width=int(video_stream.get("width", 0)),
        height=int(video_stream.get("height", 0)),
        fps=_parse_fps(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate") or "30/1"),
        duration=max(duration, 0.0),
        size_bytes=size_bytes,
        codec=str(video_stream.get("codec_name", "unknown")),
        has_audio=has_audio,
        rotation=rotation,
    )


def _compute_target_dims(info: VideoInfo, resolution: str) -> Optional[tuple[int, int]]:
    if resolution == "original" or resolution not in TARGET_SHORT_SIDE:
        return None
    target_short = TARGET_SHORT_SIDE[resolution]
    w, h = info.display_width, info.display_height
    if w <= 0 or h <= 0:
        return None

    # Keep orientation (vertical iPhone video stays vertical, horizontal stays horizontal)
    if w >= h:
        scale_factor = target_short / h
        new_h = target_short
        new_w = int(round(w * scale_factor))
    else:
        scale_factor = target_short / w
        new_w = target_short
        new_h = int(round(h * scale_factor))

    # Ensure even dimensions required by H.264 / HEVC yuv420p
    new_w = max(2, new_w - (new_w % 2))
    new_h = max(2, new_h - (new_h % 2))
    return (new_w, new_h)


def build_filtergraph(info: VideoInfo, opts: EnhanceOptions) -> list[str]:
    filters: list[str] = []

    # 1. Denoise before upscaling so compression noise is not amplified
    if opts.denoise > 0:
        strength = opts.denoise / 100.0
        luma = round(0.8 + strength * 4.2, 2)
        chroma = round(0.6 + strength * 3.0, 2)
        temporal = round(1.5 + strength * 5.0, 2)
        filters.append(f"hqdn3d={luma}:{chroma}:{temporal}:{temporal * 0.75:.2f}")

    # 2. High-quality Lanczos upscaling (preserving orientation and aspect ratio)
    dims = _compute_target_dims(info, opts.resolution)
    if dims is not None:
        tw, th = dims
        filters.append(f"scale={tw}:{th}:flags=lanczos+accurate_rnd+full_chroma_int")

    # 3. Smart sharpening (unsharp mask tuned to avoid harsh halos)
    if opts.sharpen > 0:
        amount = round((opts.sharpen / 100.0) * 1.45, 2)
        filters.append(f"unsharp=5:5:{amount}:5:5:0.0")

    # 4. Subtle contrast, saturation, and brightness lift
    if opts.color_boost > 0:
        c = opts.color_boost / 100.0
        contrast = round(1.0 + c * 0.14, 3)
        saturation = round(1.0 + c * 0.22, 3)
        gamma = round(1.0 + c * 0.04, 3)
        filters.append(f"eq=contrast={contrast}:saturation={saturation}:gamma={gamma}")

    # 5. Frame rate boost (interpolation)
    if opts.fps in ("30", "60"):
        target_fps = int(opts.fps)
        if abs(info.fps - target_fps) > 1.5 or target_fps > info.fps:
            if opts.interpolation == "smooth":
                # Optical flow motion-compensated interpolation
                filters.append(
                    f"minterpolate=fps={target_fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
                )
            else:
                # Fast frame blending (good balance of speed & smoothness)
                filters.append(f"minterpolate=fps={target_fps}:mi_mode=blend")

    # 6. iPhone-safe pixel format
    filters.append("format=yuv420p")
    return filters


def extract_preview_frame(video_path: Path, out_image: Path, timestamp: float = 0.5) -> bool:
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{max(0.0, timestamp):.2f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(out_image),
    ]
    res = subprocess.run(cmd, capture_output=True)
    return res.returncode == 0 and out_image.exists()


def enhance_video(
    input_path: Path,
    output_path: Path,
    opts: EnhanceOptions,
    on_progress: Optional[Callable[[float, str], None]] = None,
) -> VideoInfo:
    info = probe_video(input_path)
    filters = build_filtergraph(info, opts)
    vf_arg = ",".join(filters)

    codec_args: list[str]
    if opts.codec == "hevc":
        codec_args = [
            "-c:v",
            "libx265",
            "-preset",
            "medium",
            "-crf",
            str(max(14, min(28, opts.quality_crf + 2))),
            "-tag:v",
            "hvc1",  # Required for native playback on iPhone / Safari
        ]
    else:
        codec_args = [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            str(max(14, min(28, opts.quality_crf))),
            "-profile:v",
            "high",
            "-level:v",
            "4.2",
        ]

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-progress",
        "pipe:1",
        "-nostats",
        "-i",
        str(input_path),
        "-vf",
        vf_arg,
        *codec_args,
        "-movflags",
        "+faststart",
    ]

    if info.has_audio:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]
    else:
        cmd += ["-an"]

    cmd.append(str(output_path))

    if on_progress:
        on_progress(2.0, "جاري تجهيز الفلاتر وبدء المعالجة...")

    duration_us = max(int(info.duration * 1_000_000), 1)
    start_ts = time.time()

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    last_pct = 2.0
    assert proc.stdout is not None
    for raw_line in proc.stdout:
        line = raw_line.strip()
        if line.startswith("out_time_us="):
            val = line.split("=", 1)[1].strip()
            if val.isdigit():
                out_us = int(val)
                pct = min(96.0, max(last_pct, (out_us / duration_us) * 94.0 + 2.0))
                last_pct = pct
                elapsed = int(time.time() - start_ts)
                if on_progress:
                    on_progress(round(pct, 1), f"جاري التحسين... ({elapsed}ث)")
        elif line == "progress=end":
            break

    stderr_out = proc.stderr.read() if proc.stderr else ""
    ret = proc.wait()

    if ret != 0 or not output_path.exists():
        msg = stderr_out.strip() or f"فشلت عملية المعالجة (رمز الخطأ {ret})."
        raise RuntimeError(msg)

    if on_progress:
        on_progress(98.0, "جاري تجهيز معاينة قبل وبعد...")

    return probe_video(output_path)
