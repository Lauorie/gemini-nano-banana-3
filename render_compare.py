"""Render the SVGs with cairosvg and stack each one under its source image (for eyeballing only)."""
from __future__ import annotations

import argparse
import logging
import re
from pathlib import Path

import cairosvg
from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)
WIDTH = 1400
LABEL = 26
# cairosvg draws garbled glyphs when text-rendering is set; browsers render the raw SVG fine.
TEXT_RENDERING = re.compile(r'\s*text-rendering\s*(=\s*"[^"]*"|:\s*[^;}"]+;?)')


def fit(image: Image.Image) -> Image.Image:
    """Scale an image to the sheet width."""
    return image.resize((WIDTH, round(image.height * WIDTH / image.width)), Image.LANCZOS)


def render(svg: Path, target: Path, cjk_font: str) -> None:
    """Rasterise one SVG. The SVG file itself is never modified."""
    text = TEXT_RENDERING.sub("", svg.read_text(encoding="utf-8"))
    if cjk_font:
        text = text.replace("Noto Sans SC", cjk_font)  # the model asks for a web font by this name
    cairosvg.svg2png(bytestring=text.encode(), write_to=str(target), output_width=WIDTH)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src", type=Path, help="directory with the source images")
    parser.add_argument("out", type=Path, help="output directory of image_to_svg.py")
    parser.add_argument("--cjk-font", default="Noto Sans CJK SC", help="locally installed CJK font")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for sub in ("render", "compare"):
        (args.out / sub).mkdir(exist_ok=True)
    sources = {p.stem: p for p in args.src.iterdir() if p.is_file()}
    for svg in sorted((args.out / "svg").glob("*.svg")):
        target = args.out / "render" / f"{svg.stem}.png"
        try:
            render(svg, target, args.cjk_font)
        except Exception as error:  # noqa: BLE001 - report any renderer failure per file
            logger.info("%s RENDER FAILED %r", svg.stem, error)
            continue
        if svg.stem not in sources:
            continue
        source = fit(Image.open(sources[svg.stem]).convert("RGB"))
        drawn = fit(Image.open(target).convert("RGBA"))
        flat = Image.new("RGB", drawn.size, "white")
        flat.paste(drawn, mask=drawn.split()[3])
        sheet = Image.new("RGB", (WIDTH, source.height + flat.height + 2 * LABEL), "white")
        draw = ImageDraw.Draw(sheet)
        draw.text((6, 6), f"{svg.stem} SOURCE", fill="black")
        sheet.paste(source, (0, LABEL))
        draw.text((6, source.height + LABEL + 6), f"{svg.stem} SVG", fill="black")
        sheet.paste(flat, (0, source.height + 2 * LABEL))
        sheet.save(args.out / "compare" / f"{svg.stem}.png")
        logger.info("%s ok", svg.stem)


if __name__ == "__main__":
    main()
