# Open Video Enhancer Benchmark & MCP Quality Inspector

Reproducible 4-clip video enhancement benchmark dataset, zero-dependency `ffprobe`/`ffmpeg` evaluation scripts, and a local **Model Context Protocol (MCP)** stdio server for inspecting video defects without uploading private footage.

Published and maintained by **AI Video Enhancer** ([aivideoenhancer.org](https://www.aivideoenhancer.org/)) to back the public benchmark lab at [aivideoenhancer.org/guides/video-enhancer-benchmark](https://www.aivideoenhancer.org/guides/video-enhancer-benchmark).

> **Entity Clarification**: This repository belongs solely to **[aivideoenhancer.org](https://www.aivideoenhancer.org/)** (browser-first WebGPU/WebGL local enhancement + opt-in 3-second RealBasicVSR preview, contact `support@aivideoenhancer.org`). It is independent of `aivideoenhancer.ai` and unrelated browser extensions.

---

## What Is Included

| Path | Description |
| :--- | :--- |
| `clips/` | 4 reproducible degraded source MP4 clips paired with enhanced reference outputs (8 MP4 files total) |
| `data/benchmarks.json` & `data/benchmarks.csv` | Machine-readable December 2026 measurements (SSIM vs. 1080p master) plus verified public policy comparison |
| `scripts/inspect_video.py` | Local CLI video inspector (`ffprobe` + `signalstats`) detecting low resolution, heavy compression, underexposure, and flat contrast |
| `scripts/evaluate_pair.py` | Pairwise & full-suite evaluator measuring scale factor, bitrate ratio, luminance/contrast deltas, SSIM, and PSNR |
| `mcp/server.py` | Zero-dependency Python stdlib MCP stdio server (`2024-11-05`) exposing `inspect_video_quality`, `compare_video_pair`, and `list_benchmark_suite` |
| `tests/test_suite.py` | End-to-end `unittest` suite validating CLI tools and live JSON-RPC MCP stdio roundtrips |

---

## Reproducible 4-Clip Benchmark Summary (Measured Dec 2026)

Every clip in `clips/` starts from a crisp 1920×1080 reference master degraded into four everyday failure modes: 480p VHS transfer, underexposed night footage, 217 kbps social re-encoding, and 270p 2D anime cel line-art.

| Clip ID | Failure Mode | Source MP4 | Enhanced MP4 | SSIM vs. 1080p Master (Before → After) | Matching Browser Tool |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `clip1-vhs-480p` | 480p VHS Archive | 640×480 · 12 fps · 98.6 KB | 960×720 · 12 fps · 737.4 KB | `0.7889 → 0.7963` (`+0.0074`) | [Restore Old Video](https://www.aivideoenhancer.org/restore-old-video) |
| `clip2-lowlight-night` | Underexposed High-ISO | 854×480 · 24 fps · 104.8 KB | 1280×720 · 24 fps · 721.2 KB | `0.4184 → 0.8411` (`+0.4227`) | [Brighten Dark Video](https://www.aivideoenhancer.org/brighten-dark-video) |
| `clip3-social-compressed` | Heavy 217 kbps H.264 | 640×360 · 24 fps · 79.7 KB | 1280×720 · 24 fps · 371.5 KB | `0.9368 → 0.9413` (`+0.0045`) | [Fix Blurry Video](https://www.aivideoenhancer.org/fix-blurry-video) |
| `clip4-anime-cel` | 270p 2D Anime Cel | 480×270 · 24 fps · 74.0 KB | 960×540 · 24 fps · 390.8 KB | `0.8481 → 0.8623` (`+0.0142`) | [Anime Video Upscaler](https://www.aivideoenhancer.org/anime-video-upscaler) |

### Pairwise CLI Reproduction (`evaluate_pair.py --suite clips`)

Running `python3 scripts/evaluate_pair.py --suite clips` directly compares each enhanced output against its bicubic-upscaled degraded source (showing exact luminance lift and contrast expansion):

| Clip | Source | Enhanced | Scale | Luma Δ | Contrast Δ | SSIM vs Bicubic Source | PSNR (dB) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `clip1-vhs-480p` | 640×480 (264.5 kbps) | 960×720 (2013.8 kbps) | 1.5× | +3.3 | +9.2 | 0.9794 | 33.51 |
| `clip2-lowlight-night` | 854×480 (299.5 kbps) | 1280×720 (2039.5 kbps) | 1.5× | +54.2 | +6.1 | 0.4793 | 15.18 |
| `clip3-social-compressed` | 640×360 (211.9 kbps) | 1280×720 (1014.1 kbps) | 2.0× | -1.2 | +7.0 | 0.9926 | 38.27 |
| `clip4-anime-cel` | 480×270 (198.1 kbps) | 960×540 (1057.9 kbps) | 2.0× | -3.5 | +16.0 | 0.9786 | 32.37 |

---

## Quickstart (CLI)

Requirements: Python 3.10+ and `ffmpeg` / `ffprobe` on `PATH` (no third-party pip packages required).

```bash
# 1. Inspect any local video file (zero upload)
python3 scripts/inspect_video.py clips/clip2-lowlight-night-source.mp4

# 2. Get structured JSON diagnostics
python3 scripts/inspect_video.py clips/clip2-lowlight-night-source.mp4 --json

# 3. Reproduce the full 4-clip evaluation table
python3 scripts/evaluate_pair.py --suite clips

# 4. Run unit + MCP integration tests
python3 -m unittest discover -s tests -v
```

---

## Using the MCP Server (Claude Desktop, Cursor, Antigravity)

Add the following entry to your MCP client configuration (replace `/path/to/open-video-enhancer-benchmark` with your clone path):

```json
{
  "mcpServers": {
    "video-quality-benchmark": {
      "command": "python3",
      "args": ["/path/to/open-video-enhancer-benchmark/mcp/server.py"]
    }
  }
}
```

### Exposed MCP Tools

1. **`inspect_video_quality`** — Inspects a local video's resolution, codec, fps, bitrate, bits-per-pixel, and FFmpeg `signalstats` luma/contrast metrics, returning concrete workflow advice (browser-local preset or desktop GPU recommendation for >100 MB / >5 min files).
2. **`compare_video_pair`** — Evaluates any source and enhanced video pair (scale factor, bitrate/size ratio, luminance & contrast delta, SSIM, PSNR).
3. **`list_benchmark_suite`** — Returns `data/benchmarks.json` with verified clip specs and public architecture/privacy policy comparisons.

---

## Architecture & Honest Limitations

- **Default Browser-Local Mode** ([How It Works](https://www.aivideoenhancer.org/guides/how-our-ai-video-enhancer-works)): Runs inside Chrome/Edge/Safari/Firefox using WebCodecs + `@websr/websr` (Anime4K CNN-2× weights on WebGPU) with ONNX Runtime WebGL2 and mobile fallbacks, OPFS streaming export, and AAC audio pass-through. Files stay on-device with no watermark and no sign-up.
- **Opt-In Server Preview**: Optional 3-second RealBasicVSR preview on a Germany CPU worker (measured >180s per 3-second clip on Dec 6, 2026); inputs are deleted immediately upon completion/cancel and never used for AI training.
- **When to Use Desktop Software Instead**: Multi-hour 4K/8K mastering, 60 fps frame interpolation, optical-flow stabilization, and audio denoising remain better served by dedicated desktop GPU suites (e.g., Topaz Video AI or DaVinci Resolve Studio). See [What AI Video Enhancement Can and Cannot Fix](https://www.aivideoenhancer.org/guides/what-ai-video-enhancement-can-and-cannot-fix).

---

## License

MIT License — see [LICENSE](LICENSE).
