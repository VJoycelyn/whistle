"""Assemble the submission cut: title, six narrated scenes, end card.

Same pipeline as build_video.py, but with narration that names Flagsmith
explicitly, captions that state the evidence, and a closing card with the
repository URL. Usage: python scripts/build_video_v2.py
"""
from __future__ import annotations

import subprocess
from pathlib import Path

VIDEO = Path("docs/video")
CLIPS = VIDEO / "clips"
VOICE = VIDEO / "v2"
BUILD = VIDEO / "build_v2"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

CAPTIONS = [
    "A 100% winner sitting on a 38/62 split",
    "A referee for self-hosted Flagsmith",
    "Chi-square against the configured split",
    "Guardrail breach - paused through the API",
    "Winner to 100%, losers to 0, same flag",
    "Flagsmith says who is ahead. Whistle says if you may believe it.",
]

# The opening two scenes are recorded from a live self-hosted instance
# (scripts/record_real_instance.py), not from the demo fixtures.
REAL_CAPTIONS = [
    "Real self-hosted Flagsmith: containers up, warehouse connected, doctor green",
    "Live verdict computed from 2,188 exposures on that instance",
]


def run(args: list[str]) -> None:
    subprocess.run(args, check=True)


def escape(text: str) -> str:
    return text.replace(":", r"\:").replace("'", r"\'").replace("%", r"\%")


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
        "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x080d18:s=1280x720:d={seconds}:r=30",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-filter_complex",
        f"[0:v]{chain},fade=t=in:st=0:d=0.6,fade=t=out:st={seconds - 0.6}:d=0.6[v]",
        "-map", "[v]", "-map", "1:a", "-t", str(seconds),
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
    audio = VOICE / f"seg{index}.wav"
    cap = caption_filter(CAPTIONS[index - 1])
    length = audio_duration(audio) + 1.3
    run([
        "ffmpeg", "-y", "-i", str(clip), "-i", str(audio),
        "-filter_complex",
        (
            f"[0:v]tpad=stop_mode=clone:stop_duration=8,fps=30,scale=1280:720,{cap},"
            "fade=t=in:st=0:d=0.35[v];"
            "[1:a]adelay=500|500,apad=pad_dur=1.2,volume=1.0[a]"
        ),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-t", f"{length:.2f}", str(out),
    ])


def build_real(index: int, out: Path) -> None:
    """Same treatment as build_scene, for the live self-hosted clips."""
    clip = CLIPS / f"real{index}.webm"
    audio = VOICE / f"real{index}.wav"
    cap = caption_filter(REAL_CAPTIONS[index - 1])
    length = audio_duration(audio) + 1.3
    run([
        "ffmpeg", "-y", "-i", str(clip), "-i", str(audio),
        "-filter_complex",
        (
            f"[0:v]tpad=stop_mode=clone:stop_duration=8,fps=30,scale=1280:720,{cap},"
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
    card(title, 4, [
        ("Whistle", "white", 64, "(h-text_h)/2-40"),
        ("the experiment referee for self-hosted Flagsmith", "0xf5a524", 24, "(h-text_h)/2+44"),
    ])

    parts = [title]
    for i in (1, 2):
        part = BUILD / f"real{i}.mp4"
        build_real(i, part)
        parts.append(part)
        print("built", part, flush=True)
    for i in range(1, 7):
        part = BUILD / f"part{i}.mp4"
        build_scene(i, part)
        parts.append(part)
        print("built", part, flush=True)

    end = BUILD / "end.mp4"
    card(end, 6, [
        ("github.com/VJoycelyn/whistle", "white", 34, "(h-text_h)/2-30"),
        ("MIT - docker compose up - Track 03", "0xf5a524", 22, "(h-text_h)/2+34"),
    ])
    parts.append(end)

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
