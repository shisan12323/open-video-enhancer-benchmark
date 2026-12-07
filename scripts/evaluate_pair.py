#!/usr/bin/env python3
"""
Reproducible video enhancement pair evaluator (FFprobe + FFmpeg SSIM/PSNR/Luma).

Compares a degraded source video against an enhanced output video, scaling the
source with bicubic interpolation to match the enhanced canvas when measuring
cross-resolution structural similarity and peak signal-to-noise ratio.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from inspect_video import analyze_signal_metrics, probe_video


def measure_pair(source: Path, enhanced: Path) -> dict[str, Any]:
    src_meta = probe_video(source)
    enh_meta = probe_video(enhanced)
    src_sig = analyze_signal_metrics(source)
    enh_sig = analyze_signal_metrics(enhanced)

    target_w = enh_meta["width"]
    target_h = enh_meta["height"]

    # Compare enhanced vs bicubic-upscaled source on identical canvas
    filter_complex = (
        f"[0:v]scale={target_w}:{target_h}:flags=bicubic,setpts=PTS-STARTPTS[src];"
        f"[1:v]setpts=PTS-STARTPTS[enh];"
        f"[enh][src]ssim=stats_file=-;"
        f"[enh][src]psnr=stats_file=-"
    )
    # Run SSIM and PSNR cleanly in separate filter graphs so both summary lines always emit
    ssim_cmd = [
        "ffmpeg",
        "-v",
        "info",
        "-i",
        str(source),
        "-i",
        str(enhanced),
        "-lavfi",
        f"[0:v]scale={target_w}:{target_h}:flags=bicubic,setpts=PTS-STARTPTS[src];[1:v]setpts=PTS-STARTPTS[enh];[enh][src]ssim",
        "-f",
        "null",
        "-",
    ]
    ssim_proc = subprocess.run(ssim_cmd, capture_output=True, text=True)
    ssim_match = re.search(r"All:([0-9.]+)", ssim_proc.stderr)
    ssim_vs_source = round(float(ssim_match.group(1)), 4) if ssim_match else None

    psnr_cmd = [
        "ffmpeg",
        "-v",
        "info",
        "-i",
        str(source),
        "-i",
        str(enhanced),
        "-lavfi",
        f"[0:v]scale={target_w}:{target_h}:flags=bicubic,setpts=PTS-STARTPTS[src];[1:v]setpts=PTS-STARTPTS[enh];[enh][src]psnr",
        "-f",
        "null",
        "-",
    ]
    psnr_proc = subprocess.run(psnr_cmd, capture_output=True, text=True)
    psnr_match = re.search(r"average:([0-9.]+|inf)", psnr_proc.stderr)
    psnr_vs_source = (
        round(float(psnr_match.group(1)), 2)
        if psnr_match and psnr_match.group(1) != "inf"
        else None
    )

    luma_delta = None
    if src_sig["mean_luma_yavg"] is not None and enh_sig["mean_luma_yavg"] is not None:
        luma_delta = round(enh_sig["mean_luma_yavg"] - src_sig["mean_luma_yavg"], 1)

    contrast_delta = None
    if src_sig["luma_contrast_span"] is not None and enh_sig["luma_contrast_span"] is not None:
        contrast_delta = round(
            enh_sig["luma_contrast_span"] - src_sig["luma_contrast_span"], 1
        )

    scale_factor = round(enh_meta["width"] / max(1, src_meta["width"]), 2)

    return {
        "source": src_meta,
        "enhanced": enh_meta,
        "source_signal": src_sig,
        "enhanced_signal": enh_sig,
        "comparison": {
            "upscale_factor_x": scale_factor,
            "bitrate_ratio": round(
                enh_meta["bitrate_kbps"] / max(0.1, src_meta["bitrate_kbps"]), 2
            ),
            "size_ratio": round(
                enh_meta["size_bytes"] / max(1, src_meta["size_bytes"]), 2
            ),
            "luma_yavg_delta": luma_delta,
            "contrast_span_delta": contrast_delta,
            "ssim_enhanced_vs_bicubic_source": ssim_vs_source,
            "psnr_db_enhanced_vs_bicubic_source": psnr_vs_source,
        },
    }


def evaluate_suite(clips_dir: Path) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for src in sorted(clips_dir.glob("*-source.mp4")):
        enh = src.with_name(src.name.replace("-source.mp4", "-enhanced.mp4"))
        if enh.is_file():
            entry = measure_pair(src, enh)
            entry["clip_id"] = src.name.replace("-source.mp4", "")
            results.append(entry)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate a source/enhanced video pair or the full bundled benchmark suite."
    )
    parser.add_argument("--source", type=Path, help="Path to source video")
    parser.add_argument("--enhanced", type=Path, help="Path to enhanced video")
    parser.add_argument(
        "--suite",
        type=Path,
        help="Directory containing *-source.mp4 and *-enhanced.mp4 benchmark pairs",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args(argv)

    if args.suite:
        report = evaluate_suite(args.suite)
        if args.json:
            print(json.dumps(report, indent=2))
            return 0
        print("| Clip | Source | Enhanced | Scale | Luma Δ | Contrast Δ | SSIM vs Bicubic | PSNR (dB) |")
        print("| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |")
        for r in report:
            s = r["source"]
            e = r["enhanced"]
            c = r["comparison"]
            print(
                f"| `{r['clip_id']}` | {s['resolution']} ({s['bitrate_kbps']} kbps) | "
                f"{e['resolution']} ({e['bitrate_kbps']} kbps) | {c['upscale_factor_x']}x | "
                f"{c['luma_yavg_delta']:+.1f} | {c['contrast_span_delta']:+.1f} | "
                f"{c['ssim_enhanced_vs_bicubic_source']} | {c['psnr_db_enhanced_vs_bicubic_source']} |"
            )
        return 0

    if not args.source or not args.enhanced:
        parser.error("Provide either --suite <dir> or both --source and --enhanced.")

    res = measure_pair(args.source, args.enhanced)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
