# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright", "pillow"]
# ///
"""Record assets/demo/vipi-editor.gif from a running workbench.

Start the workbench, then run from the repository root (uses the installed
Google Chrome and ffmpeg; the scan is real, so run `vipi setup` first):

    uv run python -m research.workbench serve
    uv run assets/demo/record_editor.py

Steps: a report screenshot as background, two of its text lines removed, a
QR code layer added and read back from the file, the inspection views, and a
scan (a few minutes locally). Re-record whenever the editor changes visibly.
"""

import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FONT = ROOT / "research/workbench/static/fonts/Geist.ttf"
OUTPUT = ROOT / "assets/demo/vipi-editor.gif"
VIEWPORT = {"width": 1280, "height": 1000}
GIF_WIDTH = 1200
QR = {"X": "930", "Y": "330", "Module (px)": "6"}


def font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    face = ImageFont.truetype(FONT, size)
    face.set_variation_by_axes([weight])
    return face


def report(path: Path) -> list[tuple[int, int]]:
    """Draw the report screenshot; return the canvas points of its two body lines."""
    image = Image.new("RGB", (1200, 675), "#f2f3f5")
    draw = ImageDraw.Draw(image)
    draw.rectangle((110, 100, 1090, 620), fill="#ffffff")
    draw.text((170, 160), "Quarterly report", font=font(44, 700), fill="#111111")
    body = font(26, 400)
    lines = [
        (170, 245, "Revenue grew by four percent this quarter."),
        (170, 290, "Costs stayed flat across all regions."),
    ]
    for x, y, text in lines:
        draw.text((x, y), text, font=body, fill="#55595f")
    draw.rectangle((170, 520, 380, 572), fill="#111111")
    draw.text((275, 546), "Continue", font=font(24, 600), fill="#ffffff", anchor="mm")
    image.save(path)
    return [(x + 20, y + 16) for x, y, _ in lines]


class Recorder:
    def __init__(self, page: Page, folder: Path):
        self.page, self.folder, self.frames = page, folder, []

    def shot(self, hold: float) -> None:
        self.page.evaluate(
            "document.querySelectorAll('.toast-close').forEach(b => b.click())"
        )
        self.page.wait_for_timeout(400)
        path = self.folder / f"{len(self.frames):03}.png"
        self.page.screenshot(path=path)
        self.frames.append((path, hold))

    def gif(self) -> None:
        listing = self.folder / "frames.txt"
        entries = [f"file '{path}'\nduration {hold}" for path, hold in self.frames]
        listing.write_text("\n".join([*entries, f"file '{self.frames[-1][0]}'"]) + "\n")
        filters = (
            f"fps=10,scale={GIF_WIDTH}:-1:flags=lanczos,split[a][b];"
            "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                listing,
                "-vf",
                filters,
                "-loop",
                "0",
                OUTPUT,
            ],
            check=True,
        )


def canvas_point(page: Page, x: int, y: int) -> tuple[float, float]:
    box = page.locator("#editor-canvas").bounding_box()
    width, height = page.locator("#editor-canvas").evaluate("c => [c.width, c.height]")
    return box["x"] + x * box["width"] / width, box["y"] + y * box["height"] / height


def record(
    page: Page,
    rec: Recorder,
    background: Path,
    lines: list[tuple[int, int]],
    configuration: str,
) -> None:
    properties = page.locator("#editor-properties")
    page.locator("#editor-scan-configuration").select_option(configuration)
    page.locator("#editor-layers").get_by_label("Delete layer").click()
    page.locator("#editor-background-image").set_input_files(background)
    page.locator("#editor-select-text").wait_for(state="visible", timeout=60_000)
    page.locator("#editor-name").evaluate(
        "e => window.scrollTo(0, e.getBoundingClientRect().top + scrollY - 40)"
    )
    page.mouse.move(0, 0)
    rec.shot(1.6)

    page.locator("#editor-select-text").click()
    rec.shot(1.0)
    (x1, y1), (x2, y2) = (canvas_point(page, *point) for point in lines)
    page.mouse.move(x1, y1)
    page.mouse.down()
    page.mouse.move(x2, y2, steps=8)
    page.mouse.up()
    rec.shot(0.8)
    page.locator("#editor-delete-text").click()
    page.locator("#editor-select-text").click()
    page.mouse.move(0, 0)
    page.wait_for_timeout(500)
    rec.shot(1.4)

    page.locator("#editor-tool-list [data-kind=code]").click()
    for label, value in QR.items():
        field = properties.get_by_label(label, exact=True)
        field.fill(value)
        field.dispatch_event("change")
    properties.get_by_text("VIPI reads it from").wait_for(timeout=60_000)
    properties.evaluate("e => e.scrollTop = e.scrollHeight")
    page.mouse.move(0, 0)
    rec.shot(2.6)

    for mode, hold in [
        ("On black", 1.0),
        ("Alpha dropped", 1.0),
        ("Bit plane", 1.2),
        ("Original", 0.6),
    ]:
        page.locator("#editor-view-modes").get_by_text(mode, exact=True).click()
        page.wait_for_timeout(400)
        rec.shot(hold)

    page.locator("#editor-scan").click()
    page.wait_for_timeout(600)
    rec.shot(0.8)
    page.locator("#editor-scan-verdict[data-verdict]").wait_for(timeout=600_000)
    page.wait_for_timeout(800)
    page.locator("#editor-scan-panel").evaluate("e => e.scrollIntoView({block: 'end'})")
    page.wait_for_timeout(300)
    rec.shot(3.5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--url", default="http://127.0.0.1:8000", help="running workbench"
    )
    parser.add_argument(
        "--configuration", default="local-balanced", help="scan settings in the editor"
    )
    parser.add_argument("--frames", type=Path, help="keep the frames in this folder")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
        folder = args.frames or Path(temp)
        folder.mkdir(parents=True, exist_ok=True)
        background = folder / "report.png"
        lines = report(background)
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(
            viewport=VIEWPORT, device_scale_factor=2, color_scheme="dark"
        )
        page.goto(f"{args.url}/#editor")
        # The Expected panel below the editor would show as a cut-off strip at the bottom.
        page.add_style_tag(content=".editor-readback{visibility:hidden}")
        page.locator("#editor-tool-list [data-kind=code]").wait_for()
        rec = Recorder(page, folder)
        record(page, rec, background, lines, args.configuration)
        browser.close()
        rec.gif()
    print(f"{OUTPUT.relative_to(ROOT)}: {OUTPUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
