"""Unit tests for the uploader's image generator."""

import io

from PIL import Image

from uploader.drawing import render_image


def test_render_produces_png() -> None:
    """Output starts with the PNG magic bytes and decodes at the right size."""
    payload = render_image(64, 48, seed=7)
    assert payload.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(payload)) as image:
        assert image.size == (64, 48)


def test_render_is_seed_deterministic() -> None:
    """Same seed gives identical bytes, a different seed changes them."""
    assert render_image(64, 64, seed=1) == render_image(64, 64, seed=1)
    assert render_image(64, 64, seed=1) != render_image(64, 64, seed=2)
