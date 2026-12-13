#!/usr/bin/env python3
"""Capture Go Well's real weekly award scorecards for the Discord publisher."""
import os
import subprocess
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
OUT = Path(os.environ.get("POTW_SCREENSHOT_DIR", "/tmp/potw-scorecards"))
PORT = int(os.environ.get("POTW_SITE_PORT", "8765"))

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(PORT), "--directory", str(SITE)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1000, "height": 900}, device_scale_factor=1)
            page.goto(f"http://127.0.0.1:{PORT}/?competition=county-championship&season=2026", wait_until="networkidle")
            page.wait_for_selector("#batter-award.is-clickable", timeout=30000)
            page.add_style_tag(content="""
                #scorecard-close { display:none !important; }
                .scorecard-dialog { width: 900px !important; max-width: 900px !important;
                    max-height: none !important; margin: 0 !important; position: static !important;
                    overflow: visible !important; box-shadow:none !important; border:0 !important; }
                .scorecard-shell { max-height:none !important; overflow:visible !important; padding:30px !important; }
            """)
            cards = [
                ("division-1-batter", "#batter-award"),
                ("division-1-bowler", "#bowler-award"),
                ("division-2-batter", "#div2-batter-award"),
                ("division-2-bowler", "#div2-bowler-award"),
            ]
            for filename, selector in cards:
                card = page.locator(selector)
                if not card.get_attribute("aria-label"):
                    raise RuntimeError(f"Go Well award card {selector} is not available/clickable.")
                card.click()
                page.locator("#scorecard-dialog[open]").wait_for()
                page.locator("#scorecard-content .scorecard-innings").first.wait_for(timeout=15000)
                shell = page.locator("#scorecard-dialog .scorecard-shell")
                shell.screenshot(path=str(OUT / f"{filename}.png"), animations="disabled")
                page.locator("#scorecard-close").evaluate("(el) => el.closest('dialog').close()")
            browser.close()
        print("Captured four Go Well scorecards: " + ", ".join(p.name for p in sorted(OUT.glob("*.png"))))
    finally:
        server.terminate()
        server.wait(timeout=5)

if __name__ == "__main__":
    main()
