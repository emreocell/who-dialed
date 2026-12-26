"""Draw the README pictures into docs/images. All but flow-*.webp are photographs of the built site.

    python site/build.py data reasons images.toml public
    uv run --no-project --with playwright --with pillow python tools/readme/draw.py public

Uses the installed Chrome or Edge (`--channel msedge`), so no browser download is needed.
"""

import argparse
import io
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "docs" / "images"
COMPOSE = """services:
  photos-ml:
    image: ghcr.io/immich-app/immich-machine-learning:v3.3.5
  search:
    image: qdrant/qdrant:latest
  cache:
    image: redis:8
"""
PLAIN = "html { scrollbar-gutter: auto; scrollbar-width: none; } html, body { background: none; } .bar, .skip { display: none !important; }"
BANNER = """html { scrollbar-gutter: auto; scrollbar-width: none; } html, body { background: none; }
  .bar { inset: 2.6rem auto auto 4rem; padding: 0; background: none; box-shadow: none; backdrop-filter: none; font-size: 1.4rem; }
  .name::before { width: 2.6rem; height: 2.6rem; }
  .bar :not(.name), .do, .wire button { display: none !important; }
  .scene.room { height: 640px; min-height: 0; margin: 0; border-radius: %dpx; }
  .scene h1 { padding-top: 182px; font-size: 84px; }
  .scene .in > p { max-width: 30rem; font-size: 23px; }
  .wire { font-size: 17px; bottom: 2.6rem; }"""


def framed(image, scheme, radius=36):
    """Round corners and a thin edge, so that a picture of the page stands apart from the README around it."""
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, image.width - 1, image.height - 1), radius, fill=255)
    image = image.convert("RGBA")
    ImageDraw.Draw(image).rounded_rectangle((1, 1, image.width - 2, image.height - 2), radius, outline="#d5e0d9" if scheme == "light" else "#2a3a32", width=3)
    image.putalpha(ImageChops.multiply(image.getchannel("A"), mask))
    return image


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("site", type=Path, help="folder with the built site")
    parser.add_argument("--channel", default="chrome", help="installed browser to draw with: chrome or msedge")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    def save(image, name):
        # GitHub takes the social card as JPEG or PNG only.
        image.convert("RGB").save(OUT / name, quality=90) if name.endswith(".jpg") else image.save(OUT / name, quality=88, method=6)
        print(name, image.size)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=args.channel)

        def show(path, scheme="dark", scale=2, width=1280, height=800, style=PLAIN):
            page = browser.new_page(color_scheme=scheme, device_scale_factor=scale, reduced_motion="reduce", viewport={"width": width, "height": height})
            page.goto(path.resolve().as_uri())
            page.add_style_tag(content=style)
            page.evaluate("document.fonts.ready")
            return page

        def part(page, top, height, left=0, width=None):
            clip = {"x": left, "y": top, "width": width or page.viewport_size["width"] - 2 * left, "height": height}
            return Image.open(io.BytesIO(page.screenshot(full_page=True, clip=clip)))

        def top(page, selector):
            return page.locator(selector).first.bounding_box()["y"]

        home = args.site / "index.html"
        for name, scale, radius in (("banner.webp", 2, 28), ("social.jpg", 1, 0)):
            page = show(home, scale=scale, style=BANNER % radius)
            save(Image.open(io.BytesIO(page.locator("#scene").screenshot(omit_background=True))), name)

        # Four pictures of one size for the table of features.
        page = show(home, width=960)
        save(framed(part(page, top(page, ".printer") - 24, 640), "dark"), "bill.webp")
        page = show(home, width=1060)
        board = page.locator(".switchboard").bounding_box()
        save(framed(part(page, board["y"] - 12, 700, 5), "dark"), "board.webp")
        for scheme in ("light", "dark"):
            page = show(args.site / "stack.html", scheme, width=960)
            page.locator("textarea").evaluate("(box, lines) => box.rows = lines", COMPOSE.count("\n") + 1)
            page.fill("textarea", COMPOSE)
            page.click("main button")
            page.locator("#stack").wait_for()
            page.locator("main h1").click()
            page.add_style_tag(content="body { background: var(--paper) !important; }")
            save(framed(part(page, top(page, "#stack label") - 24, 640), scheme), f"stack-{scheme}.webp")
            page = show(home, scheme, width=960)
            page.add_style_tag(content="body { background: var(--paper) !important; }")
            save(framed(part(page, top(page, "#filter") - 24, 640), scheme), f"directory-{scheme}.webp")
            page = show(home, scheme, width=1280)
            save(Image.open(io.BytesIO(page.locator(".chart").screenshot(omit_background=True))), f"timeline-{scheme}.webp")
            page = show(HERE / "flow.html", scheme, style="html { background: none; }")
            save(Image.open(io.BytesIO(page.locator("section").screenshot(omit_background=True))), f"flow-{scheme}.webp")
        browser.close()


if __name__ == "__main__":
    main()
