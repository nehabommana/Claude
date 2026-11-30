"""Generate placeholder layer art so the pipeline can be previewed end-to-end
before real image generation (Phase 4) exists.

Each illustrated layer becomes a transparent PNG at the path the keyframer
expects (``<assets_dir>/<scene>/<layer>.png``): backgrounds fill the frame with
a soft vertical gradient; other roles are labelled shapes sized smaller than
the frame so parallax, pull-backs and prop motion are clearly visible when
rendered. This is a *free, local* step — it needs only Pillow.
"""

from __future__ import annotations

import colorsys
import os

from ..models import LayerRole, SceneType, Storyboard
from ..paths import DEFAULT_POSES_DIR, resolve_layer_asset

# Palette anchors matching the described look: flat sky-blue base, warm earthy
# tones for street/foreground, distinct character fills.
_ROLE_RGB = {
    LayerRole.BACKGROUND: (126, 178, 222),  # sky blue
    LayerRole.MIDGROUND: (196, 150, 108),   # warm earth
    LayerRole.FOREGROUND: (150, 104, 74),   # darker earth
    LayerRole.PROP: (230, 214, 190),        # light prop
    LayerRole.CHARACTER: (214, 158, 74),    # warm character accent
}


def _tint(rgb: tuple[int, int, int], layer_id: str) -> tuple[int, int, int]:
    """Nudge hue deterministically by layer id so sibling layers differ."""
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    h = (h + (hash(layer_id) % 40 - 20) / 360.0) % 1.0
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return int(r * 255), int(g * 255), int(b * 255)


def generate_placeholder_assets(
    sb: Storyboard,
    assets_dir: str = "out/assets",
    poses_dir: str = DEFAULT_POSES_DIR,
) -> list[str]:
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:  # pragma: no cover - env dependent
        raise ImportError(
            'Placeholder generation needs Pillow. Install with: pip install -e ".[render]"'
        ) from exc

    W, H = sb.project.width, sb.project.height
    written: list[str] = []

    for scene in sb.scenes:
        if scene.type != SceneType.ILLUSTRATED:
            continue

        for layer in scene.layers:
            # Write to the same path the renderer will read (so character poses
            # land under the poses dir, backgrounds under the assets dir).
            path = resolve_layer_asset(layer, scene.id, assets_dir, poses_dir)
            os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)

            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            base = _ROLE_RGB.get(layer.role, (160, 160, 160))
            color = _tint(base, layer.id)

            if layer.role == LayerRole.BACKGROUND:
                _vertical_gradient(img, color, _darken(color, 0.65))
                draw = ImageDraw.Draw(img)
            elif layer.role == LayerRole.CHARACTER:
                _draw_character(draw, W, H, color)
            else:
                # A rounded shape occupying a role-dependent band of the frame.
                frac = {LayerRole.MIDGROUND: 0.55, LayerRole.FOREGROUND: 0.75}.get(layer.role, 0.4)
                bw, bh = int(W * 0.8), int(H * frac)
                x0 = (W - bw) // 2
                y0 = H - bh - int(H * 0.08)
                draw.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=28,
                                       fill=color + (235,))

            _label(draw, W, H, f"{scene.id}\n{layer.id}\n[{layer.role.value}]")

            img.save(path)
            written.append(path)

    return written


def _darken(rgb, f):
    return tuple(int(c * f) for c in rgb)


def _vertical_gradient(img, top, bottom):
    W, H = img.size
    px = img.load()
    for y in range(H):
        u = y / max(1, H - 1)
        r = int(top[0] + (bottom[0] - top[0]) * u)
        g = int(top[1] + (bottom[1] - top[1]) * u)
        b = int(top[2] + (bottom[2] - top[2]) * u)
        for x in range(W):
            px[x, y] = (r, g, b, 255)


def _draw_character(draw, W, H, color):
    cx = W // 2
    head_r = int(W * 0.09)
    head_cy = int(H * 0.42)
    draw.ellipse([cx - head_r, head_cy - head_r, cx + head_r, head_cy + head_r],
                 fill=color + (255,))
    bw, bh = int(W * 0.30), int(H * 0.34)
    x0 = cx - bw // 2
    y0 = head_cy + head_r - int(head_r * 0.2)
    draw.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=40, fill=color + (255,))


def _label(draw, W, H, text):
    try:
        from PIL import ImageFont
        font = ImageFont.truetype("DejaVuSans.ttf", max(18, W // 28))
    except Exception:
        from PIL import ImageFont
        font = ImageFont.load_default()
    draw.multiline_text((W // 2, H // 2), text, fill=(20, 20, 20, 220),
                        font=font, anchor="mm", align="center", spacing=6)
