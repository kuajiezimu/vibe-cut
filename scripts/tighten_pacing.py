"""vibe-cut: Natural fast-paced silence tightening for spoken-word audio.

Trims dead air (>0.22s below -34dB) while keeping ~0.17s natural breath
between phrases, then applies gentle tempo + broadcast vocal polish.

Usage:
    python scripts/tighten_pacing.py input.mp3 output.wav --tempo 1.15 --keep-pad 0.085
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


def tighten_audio(
    in_path: Path,
    out_path: Path,
    noise_db: str = "-34dB",
    min_silence: float = 0.22,
    keep_pad: float = 0.085,
    tempo: float = 1.15,
) -> float:
    ffmpeg = get_ffmpeg()
    dur = probe_duration(ffmpeg, in_path)

    det = subprocess.run(
        [ffmpeg, "-i", str(in_path), "-af", f"silencedetect=noise={noise_db}:d={min_silence}", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", det)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", det)]
    silences = [(s, ends[i] if i < len(ends) else dur) for i, s in enumerate(starts)]

    keeps: list[tuple[float, float]] = []
    cur = 0.0
    for s, e in silences:
        seg_end = min(dur, s + keep_pad)
        if seg_end > cur + 0.03:
            keeps.append((cur, seg_end))
        cur = max(cur, e - keep_pad)
    if dur > cur + 0.03:
        keeps.append((cur, dur))
    if not keeps:
        keeps = [(0.0, dur)]

    parts = [f"[0:a]atrim=start={a:.4f}:end={b:.4f},asetpts=PTS-STARTPTS[s{i}]" for i, (a, b) in enumerate(keeps)]
    labels = "".join(f"[s{i}]" for i in range(len(keeps)))
    fc = (
        ";".join(parts)
        + f";{labels}concat=n={len(keeps)}:v=0:a=1,"
        + f"atempo={tempo:.3f},highpass=f=75,equalizer=f=3200:t=q:w=1.1:g=2.0,"
        + "acompressor=threshold=-18dB:ratio=2.2:attack=12:release=140,"
        + "loudnorm=I=-15.5:TP=-1.2:LRA=8[out]"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-i", str(in_path), "-filter_complex", fc, "-map", "[out]", "-ar", "48000", "-ac", "2", str(out_path)],
        check=True,
    )
    new_dur = probe_duration(ffmpeg, out_path)
    print(f"Tightened: {dur:.2f}s -> {new_dur:.2f}s (saved to {out_path})")
    return new_dur


def main() -> None:
    p = argparse.ArgumentParser(description="Trim awkward pauses while preserving natural breaths.")
    p.add_argument("input", type=Path, help="Input voice audio or video file")
    p.add_argument("output", type=Path, help="Output tightened WAV path")
    p.add_argument("--tempo", type=float, default=1.15, help="Gentle speed factor (default: 1.15)")
    p.add_argument("--keep-pad", type=float, default=0.085, help="Seconds kept on each side of silence (~2x = breath)")
    p.add_argument("--noise-db", default="-34dB", help="Silence threshold (default: -34dB)")
    p.add_argument("--min-silence", type=float, default=0.22, help="Min silence duration to trim (default: 0.22s)")
    args = p.parse_args()
    tighten_audio(args.input, args.output, args.noise_db, args.min_silence, args.keep_pad, args.tempo)


if __name__ == "__main__":
    main()
