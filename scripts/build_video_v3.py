"""Final upload master: title, live-instance proof, six scenes, usage card, end card.

Cut 5. Same clips as build_video_v2.py, with three changes:

1. A "how it uses Flagsmith" card before the end card. The judges' first
   criterion is use of Flagsmith, and the narration only implies it, so the
   card states the four verbs plainly. Silent, like the title and end cards.
2. The end card carries the repo, the live demo site and the track, so a judge
   who pauses at the end has everything in one frame.
3. Narration re-recorded as one consistent voice (docs/video/v3) because the
   previous take said the layout was "8.6% better" while the card on screen
   shows 12.20% against 14.41%. The spoken numbers now match the pixels.

Usage: python scripts/build_video_v3.py
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

VIDEO = Path("docs/video")
CLIPS = VIDEO / "clips"
VOICE = VIDEO / "v3"
BUILD = VIDEO / "build_v4"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BG = "0x080d18"
AMBER = "0xf5a524"
DIM = "0x8fa0bd"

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

# (verb, detail) rows for the usage card.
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
        f"drawtext=fontfile={FONT}:text='{escape(text)}':x=44:y=h-92:fontsize=26:"
        "fontcolor=white:box=1:boxcolor=0x080d18@0.78:boxborderw=16"
    )


def card(out: Path, seconds: int, lines: list[tuple[str, str, int, str]]) -> None:
    """lines: (text, colour, size, y-expression)."""
    filters = []
    for text, colour, size, ypos in lines:
        filters.append(
            f"drawtext=fontfile={FONT}:text='{escape(text)}':x=(w-text_w)/2:y={ypos}:"
            f"fontsize={size}:fontcolor={colour}"
        )
    chain = ",".join(filters)
    run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={BG}:s=1280x720:d={seconds}:r=30",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-filter_complex",
        f"[0:v]{chain},fade=t=in:st=0:d=0.6,fade=t=out:st={seconds - 0.6}:d=0.6[v]",
        "-map", "[v]", "-map", "1:a", "-t", str(seconds),
        "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(out),
    ])


def usage_card(out: Path, seconds: int) -> None:
    """Left-aligned table: a verb in amber, its object in grey."""
    filters = [
        f"drawtext=fontfile={FONT}:text='{escape('How Whistle uses Flagsmith')}':"
        f"x=110:y=118:fontsize=40:fontcolor=white",
        f"drawtext=fontfile={FONT_REG}:text='{escape('the Management API, in both directions')}':"
        f"x=110:y=176:fontsize=22:fontcolor={AMBER}",
    ]
    top = 250
    for i, (verb, detail) in enumerate(USAGE):
        y = top + i * 92
        filters.append(
            f"drawtext=fontfile={FONT}:text='{escape(verb)}':x=110:y={y}:"
            f"fontsize=28:fontcolor={AMBER}"
        )
        filters.append(
            f"drawtext=fontfile={FONT_REG}:text='{escape(detail)}':x=110:y={y + 38}:"
            f"fontsize=24:fontcolor={DIM}"
        )
    chain = ",".join(filters)
    run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={BG}:s=1280x720:d={seconds}:r=30",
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
            f"[0:v]tpad=stop_mode=clone:stop_duration=8,fps=30,scale=1280:720,"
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
        "-profile:v", "high", "-level", "4.0", "-g", "60",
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
