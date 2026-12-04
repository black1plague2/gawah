"""Regenerate deterministic synthetic dials with Pillow (development tool only)."""
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent


def dial(reading):
    image = Image.new("RGB", (600, 600), "#eeeeea")
    draw = ImageDraw.Draw(image)
    draw.ellipse((24, 24, 576, 576), fill="white", outline="#252525", width=12)
    font = ImageFont.load_default(size=25)
    for value in range(0, 301, 10):
        angle = math.radians(135 + value * 0.9)
        major = value % 30 == 0
        start = 223 if major else 235
        draw.line((300 + start * math.cos(angle), 300 + start * math.sin(angle),
                   300 + 253 * math.cos(angle), 300 + 253 * math.sin(angle)),
                  fill="black", width=5 if major else 2)
        if major:
            draw.text((300 + 191 * math.cos(angle), 300 + 191 * math.sin(angle)),
                      str(value), fill="black", font=font, anchor="mm")
    draw.text((300, 355), "TEMPERATURE", fill="black", font=font, anchor="mm")
    draw.text((300, 392), "deg C", fill="black", font=font, anchor="mm")
    if reading is not None:
        angle = math.radians(135 + reading * 0.9)
        draw.line((300, 300, 300 + 221 * math.cos(angle), 300 + 221 * math.sin(angle)),
                  fill="#b00020", width=8)
        draw.ellipse((285, 285, 315, 315), fill="#333333")
    return image


def main():
    cases = [
        ("dial_000.png", 0, True),
        ("dial_165.png", 165, True),
        ("dial_300.png", 300, True),
        ("dial_blurred.png", None, False),
        ("dial_no_needle.png", None, False),
        ("dial_rotated_210.png", 210, True),
    ]
    for name, reading, legible in cases:
        image = dial(165 if "blurred" in name else reading)
        if "blurred" in name:
            image = image.filter(ImageFilter.GaussianBlur(30))
        if "rotated" in name:
            image = image.rotate(37, resample=Image.Resampling.BICUBIC, fillcolor="#eeeeea")
        image.save(ROOT / name)
    manifest = [{"file": name, "reading": reading, "legible": legible,
                 "unit": "C", "scale_min": 0, "scale_max": 300}
                for name, reading, legible in cases]
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
