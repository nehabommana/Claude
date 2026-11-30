"""Render text overlays to transparent images with Pillow.

Done with Pillow rather than MoviePy's TextClip so rendering does not depend on
ImageMagick. Needs Pillow (``pip install -e ".[render]"``); imported lazily by
the renderer so the core stays dependency-free.
"""

from __future__ import annotations

import os

# Candidate font files per style. The first that exists on the system wins;
# otherwise we fall back to Pillow's bundled default font.
_FONT_CANDIDATES = {
    "serif": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/Library/Fonts/Georgia.ttf",
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "C:/Windows/Fonts/georgia.ttf",
    ],
    "script": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
        "/Library/Fonts/Brush Script.ttf",
        "/System/Library/Fonts/Supplemental/SnellRoundhand.ttc",
        "C:/Windows/Fonts/segoesc.ttf",
    ],
    "sans": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ],
}


def _load_font(style: str, size: int):
    from PIL import ImageFont

    for path in _FONT_CANDIDATES.get(style, _FONT_CANDIDATES["sans"]):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default()


def render_text_image(text: str, style: str, frame_w: int, frame_h: int):
    """Render ``text`` to a transparent RGBA PIL image sized to the text plus a
    soft drop shadow for legibility over illustration."""
    from PIL import Image, ImageDraw

    size = max(24, int(frame_h * 0.045))  # scale type to the frame height
    font = _load_font(style, size)

    pad = int(size * 0.5)
    shadow = max(2, size // 16)

    # Measure.
    probe = Image.new("RGBA", (10, 10))
    d = ImageDraw.Draw(probe)
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]

    img = Image.new("RGBA", (tw + pad * 2 + shadow, th + pad * 2 + shadow), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    ox, oy = pad - bbox[0], pad - bbox[1]

    draw.text((ox + shadow, oy + shadow), text, font=font, fill=(0, 0, 0, 150))  # shadow
    draw.text((ox, oy), text, font=font, fill=(250, 248, 242, 255))  # warm off-white
    return img
