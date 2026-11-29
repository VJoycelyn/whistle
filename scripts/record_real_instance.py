"""Record the opening segment: a real self-hosted Flagsmith, checked live.

Unlike the six demo scenes (which drive Whistle's own dashboard), this segment
is evidence from the running stack: the containers that are up, the real
``whistle doctor`` output against a self-hosted instance, and the live verdict
computed from events that instance ingested.

The text is not invented: ``podman ps``, ``whistle doctor`` and ``whistle
status`` are captured to /tmp/ps.txt, /tmp/doctor.txt and /tmp/status.txt by the
caller, and rendered here verbatim.

Usage: python scripts/record_real_instance.py
Writes docs/video/clips/real1.webm and real2.webm
"""
from __future__ import annotations

import html
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

OUT = Path(os.environ.get("WHISTLE_CLIP_OUT", "docs/video/clips"))
SCALE = int(os.environ.get("WHISTLE_CLIP_SCALE", "1"))
VIEW = os.environ.get("WHISTLE_CLIP_VIEW", "1280x720")
VW, VH = (int(x) for x in VIEW.split("x"))
ZOOM = os.environ.get("WHISTLE_CLIP_ZOOM", "1")
OUT.mkdir(parents=True, exist_ok=True)

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><style>
  html,body {{ margin:0; height:100%; background:#080d18; }}
  body {{ font-family:"DejaVu Sans Mono", ui-monospace, monospace; color:#dbe6f5;
          display:flex; align-items:center; justify-content:center; }}
  .term {{ width:1080px; background:#0d1524; border:1px solid #1d2b40; border-radius:14px;
           box-shadow:0 24px 60px rgba(0,0,0,.55); overflow:hidden; }}
  .bar {{ display:flex; gap:8px; align-items:center; padding:12px 16px; background:#111c2e;
          border-bottom:1px solid #1d2b40; }}
  .dot {{ width:11px; height:11px; border-radius:50%; }}
  .title {{ margin-left:10px; font-size:13px; color:#8ba0bd; letter-spacing:.04em; }}
  .body {{ padding:22px 26px 30px; font-size:16px; line-height:1.62; min-height:330px; }}
  .line {{ opacity:0; transform:translateY(3px); transition:opacity .16s ease, transform .16s ease; white-space:pre-wrap; }}
  .line.on {{ opacity:1; transform:none; }}
  .cmd {{ color:#e8eef8; }}
  .prompt {{ color:#f5a524; }}
  .ok {{ color:#4ade80; }}
  .dim {{ color:#8ba0bd; }}
  .good {{ color:#4ade80; }}
  .caret {{ display:inline-block; width:9px; height:17px; background:#f5a524; vertical-align:-3px;
            animation:blink 1s steps(1) infinite; }}
  @keyframes blink {{ 50% {{ opacity:0; }} }}
</style></head><body>
<div class="term">
  <div class="bar">
    <span class="dot" style="background:#ff5f57"></span>
    <span class="dot" style="background:#febc2e"></span>
    <span class="dot" style="background:#28c840"></span>
    <span class="title">{title}</span>
  </div>
  <div class="body" id="body"></div>
</div>
<script>
const lines = {lines};
const body = document.getElementById('body');
function add(markup, cls) {{
  const d = document.createElement('div');
  d.className = 'line ' + cls;
  d.innerHTML = markup;
  body.appendChild(d);
  requestAnimationFrame(() => d.classList.add('on'));
}}
let i = 0;
function step() {{
  if (i >= lines.length) {{
    const c = document.createElement('div');
    c.className = 'line on';
    c.innerHTML = '<span class="caret"></span>';
    body.appendChild(c);
    return;
  }}
  const l = lines[i++];
  add(l.text, l.cls);
  setTimeout(step, l.delay);
}}
setTimeout(step, 500);
</script></body></html>
"""


def esc(text: str) -> str:
    return html.escape(text)


def read(path: str) -> list[str]:
    return Path(path).read_text().splitlines()


def doctor_lines() -> list[dict]:
    lines: list[dict] = [
        {"text": '<span class="prompt">$</span> <span class="cmd">podman ps --format "{{.Names}}  {{.Image}}"</span>',
         "cls": "cmd", "delay": 950},
    ]
    for row in read("/tmp/ps.txt"):
        name, _, image = row.partition("\t")
        lines.append({"text": f'<span class="dim">{esc(name):<12}</span>{esc(image)}', "cls": "", "delay": 240})
    lines.append({"text": '<span class="prompt">$</span> <span class="cmd">whistle doctor</span>', "cls": "cmd", "delay": 1200})
    for row in read("/tmp/doctor.txt")[1:]:
        row = row.rstrip()
        if "\u2713" in row:
            label = row.split("\u2713", 1)[1]
            name, _, detail = label.partition("  ")
            lines.append({
                "text": f'  <span class="ok">\u2713</span> <span class="cmd">{esc(name.strip()):<26}</span><span class="dim">{esc(detail.strip())}</span>',
                "cls": "", "delay": 300,
            })
        else:
            lines.append({"text": esc(row), "cls": "", "delay": 240})
    return lines


def status_lines() -> list[dict]:
    lines: list[dict] = [
        {"text": '<span class="prompt">$</span> <span class="cmd">whistle status</span>', "cls": "cmd", "delay": 900},
    ]
    for row in read("/tmp/status.txt"):
        cls = ""
        text = esc(row)
        if "ready_to_ship" in row:
            text = text.replace("ready_to_ship", '<span class="good">ready_to_ship</span>')
        if row.strip().startswith("\u00b7"):
            text = f'<span class="dim">{text}</span>'
        lines.append({"text": text, "cls": cls, "delay": 260})
    return lines


def main() -> None:
    scenes = [
        ("real1", "whistle \u2014 self-hosted Flagsmith", doctor_lines()),
        ("real2", "whistle \u2014 live verdict", status_lines()),
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        for name, title, lines in scenes:
            ctx = browser.new_context(
                viewport={"width": VW, "height": VH},
                record_video_dir=str(OUT),
                record_video_size={"width": VW * SCALE, "height": VH * SCALE},
                device_scale_factor=SCALE,
            )
            page: Page = ctx.new_page()
            page.set_content(PAGE.format(title=esc(title), lines=json.dumps(lines)))
            if ZOOM != "1":
                page.evaluate(f"document.documentElement.style.zoom='{ZOOM}'")
            page.wait_for_timeout(16000)
            video = page.video
            ctx.close()
            target = OUT / f"{name}.webm"
            Path(video.path()).replace(target)
            print("wrote", target)
        browser.close()


if __name__ == "__main__":
    sys.exit(main())
