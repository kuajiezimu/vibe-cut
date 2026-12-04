"""vibe-cut: Broadcast-grade BGM + Vocal sidechain mixing with intro trimming.

Skips soft drumless BGM intros (--bgm-start), carves a -3dB vocal clarity
pocket at 2.4kHz, applies smooth sidechain ducking under speech, and muxes
cleanly with a video stream (-c:v copy).

Usage:
    python scripts/mix_audio.py video.mp4 voice.wav bgm.mp3 output.mp4 --bgm-start 12.0 --bgm-vol 0.30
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


def probe_duration(ffmpeg: str, path: Path) -> float:
    stderr = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True).stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", stderr)
    if not m:
        raise RuntimeError(f"Could not read duration from {path}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def mix(
    video: Path,
    voice: Path,
    bgm: Path,
    output: Path,
    sfx: Path | None = None,
    bgm_start: float = 0.0,
    bgm_vol: float = 0.30,
) -> None:
    ffmpeg = get_ffmpeg()
    dur = probe_duration(ffmpeg, voice)
    fade_out_st = max(0.5, dur - 2.2)

    inputs = ["-i", str(video), "-i", str(voice), "-i", str(bgm)]
    if sfx:
        inputs += ["-i", str(sfx)]

    fc = (
        f"[1:a]volume=1.02,asplit=2[vo][sc];"
        f"[2:a]atrim=start={bgm_start:.2f},asetpts=PTS-STARTPTS,aloop=loop=3:size=4800000,atrim=0:{dur:.2f},"
        f"equalizer=f=2400:t=q:w=1.2:g=-3.0,volume={bgm_vol:.2f},"
        f"afade=t=in:st=0:d=0.18,afade=t=out:st={fade_out_st:.2f}:d=2.2[bg];"
        f"[bg][sc]sidechaincompress=threshold=0.09:ratio=2.1:attack=20:release=200[bgd];"
    )
    if sfx:
        fc += f"[3:a]atrim=0:{dur:.2f},volume=0.88[sf];[vo][bgd][sf]amix=inputs=3:duration=first:normalize=0,alimiter=limit=0.95[a]"
    else:
        fc += "[vo][bgd]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]"

    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error", *inputs,
            "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
            str(output),
        ],
        check=True,
    )
    print(f"Mixed final video ({dur:.2f}s) -> {output}")


def main() -> None:
    p = argparse.ArgumentParser(description="Mix vocal + trimmed-intro BGM with sidechain ducking.")
    p.add_argument("video", type=Path)
    p.add_argument("voice", type=Path)
    p.add_argument("bgm", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--sfx", type=Path, default=None, help="Optional pre-mixed SFX track WAV")
    p.add_argument("--bgm-start", type=float, default=0.0, help="Seconds to skip soft BGM intro")
    p.add_argument("--bgm-vol", type=float, default=0.30, help="BGM base volume before ducking")
    args = p.parse_args()
    mix(args.video, args.voice, args.bgm, args.output, args.sfx, args.bgm_start, args.bgm_vol)


if __name__ == "__main__":
    main()
