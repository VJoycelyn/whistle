"""Record the six scenes of the demo video.

Each scene is recorded as its own clip so the narration can be cut against it.
Clips are intentionally longer than the narration; the ffmpeg step trims each
one to the length of its voice-over.

Usage: python scripts/record_demo.py [base_url]
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(os.environ.get("WHISTLE_CLIP_OUT", "docs/video/clips"))
SCALE = int(os.environ.get("WHISTLE_CLIP_SCALE", "1"))
VIEW = os.environ.get("WHISTLE_CLIP_VIEW", "1280x720")
VW, VH = (int(x) for x in VIEW.split("x"))
ZOOM = os.environ.get("WHISTLE_CLIP_ZOOM", "1")

CURSOR_JS = """
(() => {
  const dot = document.createElement('div');
  dot.id = '__cursor';
  Object.assign(dot.style, {
    position: 'fixed', left: '640px', top: '360px', width: '16px', height: '16px',
    borderRadius: '50%', background: 'rgba(245,165,36,0.9)',
    border: '2px solid rgba(255,255,255,0.85)', boxShadow: '0 0 18px rgba(245,165,36,0.55)',
    transform: 'translate(-50%,-50%)', pointerEvents: 'none', zIndex: 9999,
    transition: 'left 0.12s linear, top 0.12s linear'
  });
  document.documentElement.appendChild(dot);
  window.addEventListener('mousemove', (e) => {
    dot.style.left = e.clientX + 'px';
    dot.style.top = e.clientY + 'px';
  }, true);
})();
"""


def hold(page: Page, seconds: float, drift: bool = True) -> None:
    """Keep the frame alive: tiny pointer drift so nothing looks frozen."""
    end = time.time() + seconds
    i = 0
    while time.time() < end:
        if drift:
            i += 1
            page.mouse.move(640 + 40 * ((i % 6) - 3), 420 + 18 * ((i % 4) - 2))
        page.wait_for_timeout(700)


def scene_problem(page: Page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector(".card")
    hold(page, 1.2)
    page.mouse.move(560, 900, steps=18)
    page.locator('.card:has-text("Pricing page") button[data-act="detail"]').click()
    page.wait_for_selector("#modal-body table.data")
    hold(page, 24)


def scene_overview(page: Page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector(".card")
    page.mouse.move(700, 120, steps=14)
    hold(page, 4)
    page.mouse.wheel(0, 260)
    hold(page, 5)
    page.mouse.wheel(0, -260)
    hold(page, 16)


def scene_srm(page: Page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector(".card")
    page.locator('.card:has-text("Pricing page") button[data-act="detail"]').click()
    page.wait_for_selector("#modal-body table.data")
    hold(page, 2)
    page.mouse.move(520, 660, steps=16)  # traffic split block
    hold(page, 26)


def scene_guardrail(page: Page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector(".card")
    page.locator('.card:has-text("Search ranking") button[data-act="detail"]').click()
    page.wait_for_selector("#modal-body table.data")
    hold(page, 2)
    page.mouse.move(520, 700, steps=16)
    hold(page, 24)


def scene_ship(page: Page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector(".card")
    page.locator('.card:has-text("PayPal button") button[data-act="detail"]').click()
    page.wait_for_selector("#modal-body table.data")
    page.mouse.move(560, 300, steps=12)
    hold(page, 8)
    page.on("dialog", lambda d: d.accept())
    page.locator('[data-modal-act="ship"]').click()
    page.wait_for_timeout(1500)
    hold(page, 18)


def scene_close(page: Page) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector(".card")
    page.mouse.move(640, 300, steps=12)
    hold(page, 3)
    page.mouse.wheel(0, 220)
    hold(page, 8)
    page.mouse.wheel(0, -400)
    hold(page, 10)


SCENES = [
    ("scene1", scene_problem),
    ("scene2", scene_overview),
    ("scene3", scene_srm),
    ("scene4", scene_guardrail),
    ("scene5", scene_ship),
    ("scene6", scene_close),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, fn in SCENES:
            ctx = browser.new_context(
                viewport={"width": VW, "height": VH},
                record_video_dir=str(OUT),
                record_video_size={"width": VW * SCALE, "height": VH * SCALE},
                device_scale_factor=SCALE,
            )
            ctx.add_init_script(CURSOR_JS)
            page = ctx.new_page()
            if ZOOM != "1":
                page.add_init_script(
                    "document.addEventListener('DOMContentLoaded',()=>{"
                    f"document.documentElement.style.zoom='{ZOOM}';}});"
                )
            fn(page)
            path = page.video.path()
            ctx.close()
            target = OUT / f"{name}.webm"
            Path(path).replace(target)
            print("recorded", target, flush=True)
        browser.close()


if __name__ == "__main__":
    main()
