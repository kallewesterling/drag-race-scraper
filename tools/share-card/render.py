"""Render the share card (web/og.png, 1200x630) from card.html with Playwright.

    uv run --with playwright python tools/share-card/render.py

(needs a Chromium for Playwright: `uv run --with playwright playwright install chromium`).
The card has no numbers, so it doesn't go stale, and no photos, which would need credits.
"""

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE.parent.parent / "web" / "og.png"


async def main() -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await (await browser.new_context(viewport={"width": 1200, "height": 630})).new_page()
        await page.goto((HERE / "card.html").as_uri())
        await page.wait_for_timeout(800)   # the font
        await page.screenshot(path=str(OUT))
        await browser.close()
    print(f"wrote {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
