"""Sample frames from the demo video into one contact sheet for review."""
import subprocess
import sys
from pathlib import Path

from PIL import Image

VIDEO = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/video/whistle-demo.mp4")
STAMPS = [2, 14, 30, 48, 66, 82, 92]

frames = []
for t in STAMPS:
    out = Path(f"/tmp/frame_{t}.png")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(VIDEO), "-frames:v", "1", "-y", str(out)],
        check=True,
    )
    frames.append(out)

w, h = 640, 360
cols = 2
rows = (len(frames) + cols - 1) // cols
sheet = Image.new("RGB", (w * cols, h * rows), (12, 14, 15))
for i, path in enumerate(frames):
    sheet.paste(Image.open(path).resize((w, h)), ((i % cols) * w, (i // cols) * h))
sheet.save("/tmp/contact.png")
print("wrote /tmp/contact.png", len(frames))
