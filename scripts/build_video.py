"""Assemble the demo video: title card, six narrated scenes, burned-in captions.

Usage: python scripts/build_video.py
Output: docs/video/whistle-demo.mp4
"""

from __future__ import annotations

import subprocess
from pathlib import Path

VIDEO = Path("docs/video")
CLIPS = VIDEO / "clips"
BUILD = VIDEO / "build"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

CAPTIONS = [
    "Sample ratio mismatch - the split is broken",
    "Self-hosted referee for Flagsmith experiments",
    "Chi-square test against your configured split",
    "Guardrail breach - paused through the API",
    "Winner at 100 percent - losers at zero",
    "Flagsmith says who is ahead. Whistle says if you can believe it.",
]


def run(args: list[str]) -> None:
    subprocess.run(args, check=True)


def caption_filter(text: str) -> str:
    safe = text.replace(":", r"\:").replace("'", r"\'").replace("%", r"\%")
    return (
        f"drawtext=fontfile={FONT}:text='{safe}':x=44:y=h-92:fontsize=26:fontcolor=white:"
        "box=1:boxcolor=0x080d18@0.78:boxborderw=16"
    )


def build_title(out: Path) -> None:
    text = "Whistle - the experiment referee for Flagsmith"
    draw = (
        f"drawtext=fontfile={FONT}:text='{text}':x=(w-text_w)/2:y=(h-text_h)/2-10:"
        "fontsize=40:fontcolor=white"
    )
    sub = (
        "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:"
        "text='Every experiment needs a referee':x=(w-text_w)/2:y=(h-text_h)/2+46:"
        "fontsize=22:fontcolor=0xf5a524"
    )
    run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x080d18:s=1280x720:d=4:r=30",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-filter_complex", f"[0:v]{draw},{sub},fade=t=in:st=0:d=0.6,fade=t=out:st=3.4:d=0.6[v]",
        "-map", "[v]", "-map", "1:a", "-t", "4",
        "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-shortest", str(out),
    ])


def audio_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(out.stdout.strip())


def build_scene(index: int, out: Path) -> None:
    clip = CLIPS / f"scene{index}.webm"
    audio = VIDEO / f"seg{index}.wav"
    cap = caption_filter(CAPTIONS[index - 1])
    length = audio_duration(audio) + 1.3  # 0.5s lead-in, 0.8s tail
    run([
        "ffmpeg", "-y", "-i", str(clip), "-i", str(audio),
        "-filter_complex",
        (
            f"[0:v]tpad=stop_mode=clone:stop_duration=6,fps=30,scale=1280:720,{cap},"
            "fade=t=in:st=0:d=0.35[v];"
            "[1:a]adelay=500|500,apad=pad_dur=1.2,volume=1.0[a]"
        ),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-t", f"{length:.2f}", str(out),
    ])


def main() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    title = BUILD / "title.mp4"
    build_title(title)
    parts = [title]
    for i in range(1, 7):
        part = BUILD / f"part{i}.mp4"
        build_scene(i, part)
        parts.append(part)
        print("built", part, flush=True)

    listing = BUILD / "concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    final = VIDEO / "whistle-demo.mp4"
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
        "-af", "pan=stereo|c0=c0|c1=c0,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(final),
    ])
    print("wrote", final)


if __name__ == "__main__":
    main()
