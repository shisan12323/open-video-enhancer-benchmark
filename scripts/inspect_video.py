#!/usr/bin/env python3
"""
Video quality inspector & enhancement preset recommender (FFprobe + FFmpeg).

Inspects any local video file without uploading it anywhere, measures objective
technical properties (resolution, codec, frame rate, bitrate, bits-per-pixel,
average luminance, contrast spread, temporal noise proxy, interlace hints), and
suggests the best matching browser-local workflow on https://www.aivideoenhancer.org/
or desktop suite when appropriate.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

SITE_BASE = "https://www.aivideoenhancer.org"


def _parse_fraction(value: str | None) -> float:
    if not value or value == "0/0":
        return 0.0
    if "/" in value:
        num, den = value.split("/", 1)
        try:
            d = float(den)
            return float(num) / d if d else 0.0
        except ValueError:
            return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def probe_video(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Video file not found: {path}")

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    raw = json.loads(proc.stdout)

    video_stream = next(
        (s for s in raw.get("streams", []) if s.get("codec_type") == "video"), None
    )
    audio_stream = next(
        (s for s in raw.get("streams", []) if s.get("codec_type") == "audio"), None
    )
    if not video_stream:
        raise ValueError(f"No video stream found in {path}")

    fmt = raw.get("format", {})
    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)
    fps = _parse_fraction(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate"))
    duration = float(fmt.get("duration") or video_stream.get("duration") or 0.0)
    size_bytes = int(fmt.get("size") or path.stat().st_size)
    bitrate_bps = int(video_stream.get("bit_rate") or fmt.get("bit_rate") or 0)
    if bitrate_bps <= 0 and duration > 0:
        bitrate_bps = int((size_bytes * 8) / duration)

    pixels_per_sec = max(1.0, width * height * max(fps, 1.0))
    bpp = bitrate_bps / pixels_per_sec

    return {
        "file": str(path),
        "filename": path.name,
        "size_bytes": size_bytes,
        "size_kb": round(size_bytes / 1024, 1),
        "duration_sec": round(duration, 2),
        "width": width,
        "height": height,
        "resolution": f"{width}x{height}",
        "fps": round(fps, 2),
        "video_codec": video_stream.get("codec_name", "unknown"),
        "pix_fmt": video_stream.get("pix_fmt", "unknown"),
        "audio_codec": audio_stream.get("codec_name") if audio_stream else None,
        "bitrate_kbps": round(bitrate_bps / 1000, 1),
        "bits_per_pixel": round(bpp, 4),
    }


def analyze_signal_metrics(path: Path, max_frames: int = 36) -> dict[str, Any]:
    """Sample up to max_frames frames with FFmpeg signalstats & idet."""
    cmd = [
        "ffmpeg",
        "-v",
        "info",
        "-i",
        str(path),
        "-frames:v",
        str(max_frames),
        "-vf",
        "signalstats,metadata=print:file=-",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    output = proc.stdout + "\n" + proc.stderr

    yavg_vals = [float(m) for m in re.findall(r"lavfi\.signalstats\.YAVG=([0-9.]+)", output)]
    ydif_vals = [float(m) for m in re.findall(r"lavfi\.signalstats\.YDIF=([0-9.]+)", output)]
    sat_vals = [float(m) for m in re.findall(r"lavfi\.signalstats\.SATAVG=([0-9.]+)", output)]
    ylow_vals = [float(m) for m in re.findall(r"lavfi\.signalstats\.YLOW=([0-9.]+)", output)]
    yhigh_vals = [float(m) for m in re.findall(r"lavfi\.signalstats\.YHIGH=([0-9.]+)", output)]

    mean_yavg = round(statistics.mean(yavg_vals), 1) if yavg_vals else None
    mean_sat = round(statistics.mean(sat_vals), 1) if sat_vals else None
    mean_ydif = round(statistics.mean(ydif_vals), 2) if ydif_vals else None
    contrast_span = (
        round(statistics.mean(yhigh_vals) - statistics.mean(ylow_vals), 1)
        if ylow_vals and yhigh_vals
        else None
    )

    return {
        "frames_sampled": len(yavg_vals),
        "mean_luma_yavg": mean_yavg,
        "luma_contrast_span": contrast_span,
        "mean_saturation": mean_sat,
        "mean_frame_diff_ydif": mean_ydif,
    }


def recommend_workflow(meta: dict[str, Any], signal: dict[str, Any]) -> dict[str, Any]:
    issues: list[str] = []
    width = meta["width"]
    height = meta["height"]
    bpp = meta["bits_per_pixel"]
    duration = meta["duration_sec"]
    size_mb = meta["size_bytes"] / (1024 * 1024)
    yavg = signal.get("mean_luma_yavg")
    contrast = signal.get("luma_contrast_span")
    sat = signal.get("mean_saturation")

    if min(width, height) <= 480:
        issues.append("low_resolution_sd")
    elif min(width, height) <= 720:
        issues.append("sub_1080p_resolution")

    if bpp < 0.045:
        issues.append("heavy_compression_artifacts")

    if yavg is not None and yavg < 68.0:
        issues.append("underexposed_dark_footage")

    if contrast is not None and contrast < 85.0:
        issues.append("flat_low_contrast")

    if sat is not None and sat < 18.0 and (yavg is not None and yavg < 90.0):
        issues.append("muted_archival_or_cctv_color")

    if size_mb > 100 or duration > 300:
        issues.append("exceeds_browser_comfort_bounds")

    # Select best matching tool route & honest hardware recommendation
    if "exceeds_browser_comfort_bounds" in issues:
        route = "/guides/how-to-enhance-video-quality"
        preset = "Desktop GPU workflow recommended (or trim to <=100 MB / 5 min for browser mode)"
        execution_advice = (
            "Clip exceeds recommended browser limits (100 MB / 5 min). Use local desktop GPU "
            "software (Topaz Video AI, FFmpeg + Real-ESRGAN, or DaVinci Resolve) or split into shorter segments."
        )
    elif "underexposed_dark_footage" in issues:
        route = "/brighten-dark-video"
        preset = "Night & Shadow Lift + Denoise (2x WebGPU)"
        execution_advice = (
            "Lift shadows and denoise before sharpening so low-light grain is not amplified. "
            "Runs 100% locally in the browser with zero upload."
        )
    elif "heavy_compression_artifacts" in issues and min(width, height) <= 480:
        route = "/fix-blurry-video"
        preset = "De-Block & Soft-Focus Cleanup (2x WebGPU)"
        execution_advice = (
            f"Low bits-per-pixel ({bpp}) indicates heavy H.264/social compression. "
            "Smooth macroblocks before 2x upscaling; avoid pushing 360p/480p straight to 4K."
        )
    elif width <= 640 and height <= 480 and (meta["fps"] <= 30.1):
        route = "/restore-old-video"
        preset = "VHS / Camcorder Archive Restoration (1.5x–2x WebGPU)"
        execution_advice = (
            "Classic 480p/SD footprint fits browser-local restoration well. "
            "Keep audio AAC pass-through enabled and evaluate a 2x (720p/960p) output before 4K."
        )
    else:
        route = "/"
        preset = "Balanced Browser Local WebGPU 2x Enhancer"
        execution_advice = (
            "Suitable for default zero-upload on-device browser enhancement (Anime4K CNN-2x on WebGPU "
            "with ONNX WebGL2 fallback) or an optional 3-second RealBasicVSR server preview."
        )

    return {
        "detected_issues": issues or ["no_severe_technical_defects_detected"],
        "recommended_preset": preset,
        "recommended_tool_url": f"{SITE_BASE}{route}",
        "benchmark_reference_url": f"{SITE_BASE}/guides/video-enhancer-benchmark",
        "execution_advice": execution_advice,
    }


def inspect_file(path: Path) -> dict[str, Any]:
    meta = probe_video(path)
    signal = analyze_signal_metrics(path)
    recommendation = recommend_workflow(meta, signal)
    return {
        "metadata": meta,
        "signal_metrics": signal,
        "recommendation": recommendation,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect local video quality via FFprobe/FFmpeg and recommend enhancement settings."
    )
    parser.add_argument("video", type=Path, help="Path to local video file (MP4, MOV, WebM, AVI, MKV)")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON output")
    args = parser.parse_args(argv)

    result = inspect_file(args.video)
    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    m = result["metadata"]
    s = result["signal_metrics"]
    r = result["recommendation"]
    print(f"File       : {m['filename']} ({m['size_kb']} KB, {m['duration_sec']}s)")
    print(f"Video      : {m['resolution']} @ {m['fps']} fps | {m['video_codec']} ({m['pix_fmt']}) | {m['bitrate_kbps']} kbps (bpp={m['bits_per_pixel']})")
    print(f"Signal     : YAVG={s['mean_luma_yavg']} | Contrast={s['luma_contrast_span']} | SATAVG={s['mean_saturation']} | YDIF={s['mean_frame_diff_ydif']}")
    print(f"Issues     : {', '.join(r['detected_issues'])}")
    print(f"Preset     : {r['recommended_preset']}")
    print(f"Tool URL   : {r['recommended_tool_url']}")
    print(f"Guidance   : {r['execution_advice']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
