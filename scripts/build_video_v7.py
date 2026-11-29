"""Cut 7 — the 1920x1080 upload master, narrated in the author's own voice.

Two corrections over build_video_v6.py, both about the picture matching the
words:

1. Captions are rendered with Pillow instead of ffmpeg's drawtext. drawtext
   treats "%" as the start of an expansion, and escaping it as "\\%" produces
   "Stray % near ..." and then draws *nothing at all* — not a mangled caption,
   no caption. Two scenes ("A 100% winner sitting on a 38/62 split" and
   "Winner to 100%, losers to 0, same flag") had therefore been captionless
   since the 720p cut, which is exactly backwards: those are the two lines a
   muted viewer most needs. Rendering the text to a PNG sidesteps the escaping
   problem entirely and gives one typographic path for every caption.

2. A clip can be given a seek offset. In the shipping scene the click that
   ends the experiment happens 9.5 s into the recording, but the narration says
   "it ships" about two seconds in, so the picture used to show a button being
   pressed eleven seconds after the words. Seeking 7.5 s puts the click under
   the sentence.

Usage: python scripts/build_video_v7.py
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

VIDEO = Path("docs/video")
CLIPS = VIDEO / "clips_hd"
VOICE = VIDEO / "v5"
BUILD = VIDEO / "build_v8"
CAPS = BUILD / "caps"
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
    ("READS", "experiments, results and exposures, then recomputes the statistics"),
    ("WRITES", "pause, complete and the rollout itself, through documented endpoints"),
    ("ACTS", "kill switches and rollout percentages, with a reason"),
    ("REFUSES", "to ship a split that fails the chi-square test"),
]

# Clip start offsets, in seconds. Only the shipping scene needs one: see the
# module docstring.
SEEKS = {5: 7.5}

CAPTION_SIZE = int(26 * S)
CAPTION_X = 66
CAPTION_BOTTOM_PAD = 138
BOX_PAD = 24


def run(args: list[str]) -> None:
    subprocess.run(args, check=True)


def escape(text: str) -> str:
    """Escape for drawtext. Only used by the title, usage and end cards, none of
    which contain a percent sign; captions go through Pillow instead."""
    return (
        text.replace("\\", r"\\")
        .replace(":", r"\:")
        .replace("'", r"\'")
    )


def caption_png(text: str, out: Path) -> Path:
    """Render one caption to a transparent 1920x1080 PNG."""
    font = ImageFont.truetype(FONT, CAPTION_SIZE)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    left, top, right, bottom = probe.textbbox((0, 0), text, font=font)
    tw, th = right - left, bottom - top

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    y_top = H - CAPTION_BOTTOM_PAD
    draw.rectangle(
        [CAPTION_X - BOX_PAD, y_top - BOX_PAD,
         CAPTION_X + tw + BOX_PAD, y_top + th + BOX_PAD],
        fill=(8, 13, 24, 199),
    )
    draw.text((CAPTION_X - left, y_top - top), text, font=font, fill=(255, 255, 255, 255))
    img.save(out)
    return out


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
        f"x=(w-text_w)/2:y={int(96 * S)}:fontsize={int(40 * S)}:fontcolor=white",
        f"drawtext=fontfile={FONT_REG}:text='{escape('the Management API, in both directions')}':"
        f"x=(w-text_w)/2:y={int(160 * S)}:fontsize={int(24 * S)}:fontcolor={DIM}",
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


def build_clip(clip: Path, audio: Path, caption: Path, out: Path, seek: float = 0.0) -> None:
    length = audio_duration(audio) + 1.3
    seek_args = ["-ss", f"{seek:.2f}"] if seek else []
    run([
        "ffmpeg", "-y", *seek_args, "-i", str(clip), "-i", str(audio),
        "-loop", "1", "-i", str(caption),
        "-filter_complex",
        (
            f"[0:v]tpad=stop_mode=clone:stop_duration=8,fps=30,scale={W}:{H}:flags=lanczos,"
            "fade=t=in:st=0:d=0.35[base];"
            "[base][2:v]overlay=0:0:shortest=1[v];"
            "[1:a]adelay=500|500,apad=pad_dur=1.2,volume=1.0[a]"
        ),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", f"{length:.2f}", str(out),
    ])


def main() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    CAPS.mkdir(parents=True, exist_ok=True)

    title = BUILD / "title.mp4"
    card(title, 4, [
        ("Whistle", "white", 64, "(h-text_h)/2-40"),
        ("the experiment referee for self-hosted Flagsmith", AMBER, 24, "(h-text_h)/2+44"),
    ])

    parts = [title]
    for i in (1, 2):
        part = BUILD / f"real{i}.mp4"
        cap = caption_png(REAL_CAPTIONS[i - 1], CAPS / f"real{i}.png")
        build_clip(CLIPS / f"real{i}.webm", VOICE / f"real{i}.wav", cap, part)
        parts.append(part)
        print("built", part, flush=True)

    for i in range(1, 7):
        part = BUILD / f"part{i}.mp4"
        cap = caption_png(CAPTIONS[i - 1], CAPS / f"part{i}.png")
        build_clip(CLIPS / f"scene{i}.webm", VOICE / f"seg{i}.wav", cap, part,
                   seek=SEEKS.get(i, 0.0))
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
