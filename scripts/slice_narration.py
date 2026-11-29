"""Cut a single read-through into the eight narration segments the video needs.

The recording is one continuous take: "Hi." at the front, the eight passages in
order, then "Thank you." at the end. Cutting by hand at guessed timestamps would
either clip a consonant or leave a breath in front of the line, so the
boundaries below were read off a transcript with word timings and then nudged to
the nearest silence. Each cut keeps a 40 ms handle and fades over 30 ms, which is
short enough to be inaudible but long enough to avoid a click at the seam.

Usage:
    python scripts/slice_narration.py /path/to/recording.m4a docs/video/v5
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# (name, start, end) in seconds, from the transcript, snapped to the silences
# detected at -32 dB. The "Hi." and "Thank you." that bracket the take are
# deliberately outside the first and last boundary.
CUTS = [
    ("real1", 0.92, 11.26),
    ("real2", 11.26, 21.48),
    ("seg1", 21.48, 38.25),
    ("seg2", 38.25, 54.42),
    ("seg3", 54.42, 75.76),
    ("seg4", 75.76, 90.20),
    ("seg5", 90.20, 104.58),
    ("seg6", 104.58, 119.50),
]

HANDLE = 0.04
FADE = 0.03


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    source = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)

    for name, start, end in CUTS:
        # keep a small handle on both sides so a word never loses its onset
        a = max(0.0, start - HANDLE)
        b = end + HANDLE
        target = out_dir / f"{name}.wav"
        subprocess.run(
            [
                "ffmpeg", "-nostdin", "-v", "error", "-y",
                "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(source),
                "-af", (
                    f"afade=t=in:st=0:d={FADE},"
                    f"areverse,afade=t=in:st=0:d={FADE},areverse"
                ),
                "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(target),
            ],
            check=True,
        )
        length = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(target)],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        print(f"{name:6s} {a:7.2f} -> {b:7.2f}  {float(length):6.2f}s  {target}")


if __name__ == "__main__":
    main()
