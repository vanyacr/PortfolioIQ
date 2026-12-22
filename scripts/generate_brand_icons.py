"""Render the SVG mark's geometry into PWA icon sizes."""

from pathlib import Path

from PIL import Image, ImageDraw

PUBLIC = Path(__file__).resolve().parents[1] / "apps" / "web" / "public"


def render(size):
    scale = size / 64
    image = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((scale, scale, size - scale, size - scale), radius=17 * scale, fill="#D8E8DC")
    accent = "#2D5A3C"
    for x, top in [(17, 32), (27, 24), (37, 28), (47, 17)]:
        draw.rounded_rectangle(((x - 2.5) * scale, (top - 2.5) * scale,
                                (x + 2.5) * scale, 45.5 * scale), radius=2.5 * scale, fill=accent)
    draw.line([(x * scale, y * scale) for x, y in [(17, 24), (27, 16), (37, 20), (47, 11)]],
              fill="#759680", width=round(2.5 * scale), joint="curve")
    return image


if __name__ == "__main__":
    PUBLIC.mkdir(parents=True, exist_ok=True)
    for size in (192, 512):
        render(size * 4).resize((size, size), Image.Resampling.LANCZOS).save(PUBLIC / f"app-icon-{size}.png", optimize=True)
