"""Cut 6 — the 1920x1080 upload master.

Same structure as build_video_v3.py, at 1080p, from clips re-captured at
device_scale_factor=2 (docs/video/clips_hd). The 720p clips were captured at
1x, so upscaling them would only have blurred the text; capturing the same
1280x720 CSS layout at 2x and downscaling to 1080p keeps the UI crisp.

Typography is scaled 1.5x from the 720p cut so the captions and cards keep
their proportions.

Usage: python scripts/build_video_v4.py
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

VIDEO = Path("docs/video")
CLIPS = VIDEO / "clips_hd"
VOICE = VIDEO / "v3"
BUILD = VIDEO / "build_v5"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BG = "0x080d18"
AMBER = "0xf5a524"
DIM = "0x8fa0bd"

W, H = 1920, 1080
S = 1.5  # scale from the 720p typography

CAPTIONS = [
    "A 100% winner sitting on a 38/62 split",
    "A referee for self-hosted Flagsmith",
    "Chi-square against the configured split",
    "Guardrail breach - paused through the API",
    "Winner to 100%, losers to 0, same flag",
    "Flagsmith says who is ahead. Whistle says if you may believe it.",
]

REAL_CAPTIONS = [
    "Real self-hosted Flagsmith: containers up, warehouse connected, doctor green",
    "Live verdict computed from 2,188 exposures on that instance",
]

USAGE = [
    ("READS", "every running experiment through the Management API"),
    ("WRITES", "exposures and conversions, per identity, per environment"),
    ("ACTS", "kill switches and rollout percentages, with a reason"),
    ("REFUSES", "to ship a split that fails the chi-square test"),
]


def run(args: list[str]) -> None:
    subprocess.run(args, check=True)


def escape(text: str) -> str:
    return (
        text.replace("\\", r"\\")
        .replace(":", r"\:")
        .replace("'", r"\'")
        .replace("%", r"\%")
    )


def caption_filter(text: str) -> str:
    return (
        f"drawtext=fontfile={FONT}:text='{escape(text)}':x=66:y=h-138:fontsize={int(26 * S)}:"
        "fontcolor=white:box=1:boxcolor=0x080d18@0.78:boxborderw=24"
    )


def card(out: Path, seconds: int, lines: list[tuple[str, str, int, str]]) -> None:
    """lines: (text, colour, size, y-expression)."""
    filters = []
    for text, colour, size, ypos in lines:
        filters.append(
            f"drawtext=fontfile={FONT}:text='{escape(text)}':x=(w-text_w)/2:y={ypos}:"
            f"fontsize={int(size * S)}:fontcolor={colour}"
        )
    chain = ",".join(filters)
    run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={BG}:s={W}x{H}:d={seconds}:r=30",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-filter_complex",
        f"[0:v]{chain},fade=t=in:st=0:d=0.6,fade=t=out:st={seconds - 0.6}:d=0.6[v]",
        "-map", "[v]", "-map", "1:a", "-t", str(seconds),
        "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(out),
    ])


def usage_card(out: Path, seconds: int) -> None:
    filters = [
        f"drawtext=fontfile={FONT}:text='{escape('How Whistle uses Flagsmith')}':"
        f"x={int(110 * S)}:y={int(118 * S)}:fontsize={int(40 * S)}:fontcolor=white",
        f"drawtext=fontfile={FONT_REG}:text='{escape('the Management API, in both directions')}':"
        f"x={int(110 * S)}:y={int(176 * S)}:fontsize={int(22 * S)}:fontcolor={AMBER}",
    ]
    top = int(250 * S)
    for i, (verb, detail) in enumerate(USAGE):
        y = top + i * int(92 * S)
        filters.append(
            f"drawtext=fontfile={FONT}:text='{escape(verb)}':x={int(110 * S)}:y={y}:"
            f"fontsize={int(28 * S)}:fontcolor={AMBER}"
        )
        filters.append(
            f"drawtext=fontfile={FONT_REG}:text='{escape(detail)}':x={int(110 * S)}:y={y + int(38 * S)}:"
            f"fontsize={int(24 * S)}:fontcolor={DIM}"
        )
    chain = ",".join(filters)
    run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={BG}:s={W}x{H}:d={seconds}:r=30",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-filter_complex",
        f"[0:v]{chain},fade=t=in:st=0:d=0.6,fade=t=out:st={seconds - 0.6}:d=0.6[v]",
        "-map", "[v]", "-map", "1:a", "-t", str(seconds),
        "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(out),
    ])


def audio_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(out.stdout.strip())


def build_clip(clip: Path, audio: Path, caption: str, out: Path) -> None:
    length = audio_duration(audio) + 1.3
    run([
        "ffmpeg", "-y", "-i", str(clip), "-i", str(audio),
        "-filter_complex",
        (
            f"[0:v]tpad=stop_mode=clone:stop_duration=8,fps=30,scale={W}:{H}:flags=lanczos,"
            f"{caption_filter(caption)},fade=t=in:st=0:d=0.35[v];"
            "[1:a]adelay=500|500,apad=pad_dur=1.2,volume=1.0[a]"
        ),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", f"{length:.2f}", str(out),
    ])


def main() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)

    title = BUILD / "title.mp4"
    card(title, 4, [
        ("Whistle", "white", 64, "(h-text_h)/2-40"),
        ("the experiment referee for self-hosted Flagsmith", AMBER, 24, "(h-text_h)/2+44"),
    ])

    parts = [title]
    for i in (1, 2):
        part = BUILD / f"real{i}.mp4"
        build_clip(CLIPS / f"real{i}.webm", VOICE / f"real{i}.wav", REAL_CAPTIONS[i - 1], part)
        parts.append(part)
        print("built", part, flush=True)

    for i in range(1, 7):
        part = BUILD / f"part{i}.mp4"
        build_clip(CLIPS / f"scene{i}.webm", VOICE / f"seg{i}.wav", CAPTIONS[i - 1], part)
        parts.append(part)
        print("built", part, flush=True)

    usage = BUILD / "usage.mp4"
    usage_card(usage, 9)
    parts.append(usage)

    end = BUILD / "end.mp4"
    card(end, 7, [
        ("github.com/VJoycelyn/whistle", "white", 34, "(h-text_h)/2-72"),
        ("live demo: whistle-mwlkf4ok.manus.space", AMBER, 24, "(h-text_h)/2-14"),
        ("MIT - docker compose up - Track 03", DIM, 22, "(h-text_h)/2+36"),
    ])
    parts.append(end)

    listing = BUILD / "concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    final = VIDEO / "whistle-demo.mp4"
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
        "-af", "pan=stereo|c0=c0|c1=c0,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-pix_fmt", "yuv420p",
        "-profile:v", "high", "-level", "4.2", "-g", "60",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", str(final),
    ])
    print("wrote", final)

    upload = Path("/home/ubuntu/upload")
    upload.mkdir(parents=True, exist_ok=True)
    shutil.copy2(final, upload / "whistle-demo.mp4")
    print("copied to", upload / "whistle-demo.mp4")


if __name__ == "__main__":
    main()
