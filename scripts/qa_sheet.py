"""vibe-cut: Automated Visual QA contact sheet + Audio Loudness checker.

Generates a 4x3 contact sheet across the full video duration and prints
stream specs + FFmpeg volumedetect loudness metrics.

Usage:
    python scripts/qa_sheet.py final.mp4 qa_contact_sheet.jpg
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
from pathlib import Path


def get_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg  # type: ignore
    return imageio_ffmpeg.get_ffmpeg_exe()


def run_qa(video: Path, out_jpg: Path) -> None:
    ffmpeg = get_ffmpeg()
    p = subprocess.run([ffmpeg, "-i", str(video), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
    dur = 0.0
    print(f"=== QA Report: {video.name} ({video.stat().st_size / 1024 / 1024:.2f} MB) ===")
    for line in p.stderr.splitlines():
        if any(k in line for k in ("Duration:", "Stream #", "mean_volume", "max_volume")):
            print(" ", line.strip())
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", line)
        if m:
            dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))

    step = max(1.0, dur / 12.0)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-i", str(video), "-vf", f"fps=1/{step:.2f},scale=640:-2,tile=4x3", "-frames:v", "1", str(out_jpg)],
        check=True,
    )
    print(f"Saved 12-panel QA contact sheet -> {out_jpg}")


def main() -> None:
    p = argparse.ArgumentParser(description="Generate 12-panel visual QA contact sheet + loudness report.")
    p.add_argument("video", type=Path)
    p.add_argument("output_jpg", type=Path)
    args = p.parse_args()
    run_qa(args.video, args.output_jpg)


if __name__ == "__main__":
    main()
