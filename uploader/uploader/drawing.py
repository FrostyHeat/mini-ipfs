"""Procedural image generation for the uploader service."""

import io
import random

from PIL import Image, ImageDraw


def render_image(width: int, height: int, seed: int) -> bytes:
    """Draw random shapes on a dark canvas and encode it as PNG.

    Args:
        width: Canvas width in pixels.
        height: Canvas height in pixels.
        seed: RNG seed; the same seed reproduces the same image.

    Returns:
        PNG file bytes.
    """
    rng = random.Random(seed)
    image = Image.new("RGB", (width, height), (16, 18, 26))
    draw = ImageDraw.Draw(image)
    for _ in range(60):
        x0, y0 = rng.randint(0, width - 1), rng.randint(0, height - 1)
        x1, y1 = rng.randint(x0, width - 1), rng.randint(y0, height - 1)
        color = (rng.randint(30, 255), rng.randint(30, 255), rng.randint(30, 255))
        if rng.random() < 0.5:
            draw.ellipse((x0, y0, x1, y1), fill=color)
        else:
            draw.rectangle((x0, y0, x1, y1), outline=color, width=3)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
