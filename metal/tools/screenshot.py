"""Render a console log as a terminal-styled PNG 'screenshot' (Day 0-14).

Every day of the H-series ends with a witnessed artifact: the boot log,
rendered exactly as the operator saw it. Zero dependencies beyond Pillow;
Consolas from the Windows font directory (falls back to the bitmap font).
"""
import sys
import os

from PIL import Image, ImageDraw, ImageFont

BG = (12, 12, 20)
FG = (208, 208, 208)
ACCENT = (120, 220, 120)
DIM = (120, 120, 140)
HEADER_BG = (24, 24, 38)
BORDER = (60, 60, 90)
PASS = (120, 255, 120)
FAIL = (255, 110, 110)


def render(log_path: str, out_path: str, title: str) -> None:
    with open(log_path, "rb") as f:
        text = f.read().decode("utf-8", errors="replace")
    lines = text.rstrip("\n").split("\n")
    font_path = os.path.join(os.environ.get("WINDIR", "C:\\Windows"),
                             "Fonts", "consola.ttf")
    if os.path.exists(font_path):
        font = ImageFont.truetype(font_path, 15)
        title_font = ImageFont.truetype(font_path, 13)
    else:
        font = ImageFont.load_default()
        title_font = font
    pad = 14
    line_h = 21
    header_h = 34
    width = max((font.getlength(l) for l in lines), default=0)
    width = max(int(width) + pad * 2 + 20, 780)
    height = header_h + pad + line_h * len(lines) + pad
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, header_h], fill=HEADER_BG)
    d.text((pad, 9), title, font=title_font, fill=DIM)
    y = header_h + pad - 4
    for line in lines:
        color = FG
        stripped = line.strip()
        if "PASS" in stripped or "chain OK" in stripped:
            color = PASS
        elif "FAIL" in stripped or "PANIC" in stripped or "denied" in stripped.lower():
            color = FAIL
        elif stripped.startswith(("harnessOS", "BOOT", "genesis", "DAY")):
            color = ACCENT
        elif stripped.startswith(("loaded", "entry", "boot", "resume")):
            color = DIM
        d.text((pad, y), line, font=font, fill=color)
        y += line_h
    d.rectangle([0, 0, width - 1, height - 1], outline=BORDER, width=1)
    d.rectangle([0, header_h, width, header_h], outline=BORDER, width=1)
    img.save(out_path)
    print(f"screenshot: {out_path} ({width}x{height})")


if __name__ == "__main__":
    render(sys.argv[1], sys.argv[2], sys.argv[3])
