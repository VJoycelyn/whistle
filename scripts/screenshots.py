"""Capture the screenshots used in the README and the demo video.

Usage: python scripts/screenshots.py [base_url] [out_dir]
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/screenshots")


def _clip_to(page, selector: str, pad_bottom: int = 0, max_height: int | None = None) -> dict:
    """Clip a shot from the top of the page down to the end of ``selector``."""
    width = page.viewport_size["width"]
    box = page.locator(selector).first.bounding_box()
    if box is None:  # pragma: no cover - defensive
        return {"x": 0, "y": 0, "width": width, "height": 900}
    height = box["y"] + box["height"] + pad_bottom
    if max_height is not None:
        height = min(height, max_height)
    return {"x": 0, "y": 0, "width": width, "height": round(height)}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_selector(".card", timeout=15000)
        page.screenshot(path=str(OUT / "dashboard.png"), full_page=True)

        # Detail view of the conclusive experiment.
        page.locator('.card:has-text("PayPal button at checkout") button[data-act="detail"]').click()
        page.wait_for_selector("#modal-body table.data", timeout=15000)
        page.set_viewport_size({"width": 1440, "height": 1320})
        page.add_style_tag(content=".modal-card{max-height:none} .modal{align-items:start; padding:40px 24px}")
        page.wait_for_timeout(700)
        page.screenshot(path=str(OUT / "experiment-detail.png"))
        page.keyboard.press("Escape")
        page.set_viewport_size({"width": 1440, "height": 1000})

        # How it works.
        page.click('.tab[data-tab="how"]')
        page.wait_for_timeout(400)
        page.screenshot(
            path=str(OUT / "how-it-works.png"),
            clip=_clip_to(page, "#panel-how", pad_bottom=48),
        )

        # Mobile: a tall phone viewport showing the header, KPIs and the first card.
        mobile = browser.new_page(viewport={"width": 390, "height": 1180}, device_scale_factor=3)
        mobile.goto(BASE, wait_until="networkidle")
        mobile.wait_for_selector(".card", timeout=15000)
        mobile.wait_for_timeout(300)
        mobile.screenshot(path=str(OUT / "dashboard-mobile.png"))

        browser.close()
    print(f"wrote screenshots to {OUT.resolve()}")


if __name__ == "__main__":
    main()
