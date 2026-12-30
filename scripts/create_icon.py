
from pathlib import Path

from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"
OUTPUT_PATH = ASSETS_DIR / "app.ico"


def create_icon():
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    size = 512

    image = Image.new(
        "RGBA",
        (size, size),
        (43, 45, 66, 255),
    )

    draw = ImageDraw.Draw(image)

    # Main document shape
    document = [
        (125, 65),
        (310, 65),
        (390, 145),
        (390, 440),
        (125, 440),
    ]

    draw.polygon(
        document,
        fill=(237, 242, 244, 255),
    )

    # Folded page corner
    draw.polygon(
        [
            (310, 65),
            (310, 145),
            (390, 145),
        ],
        fill=(141, 153, 174, 255),
    )

    # PDF label bar
    draw.rounded_rectangle(
        (155, 215, 355, 290),
        radius=15,
        fill=(217, 4, 41, 255),
    )

    # Document lines
    for y in (335, 370, 405):
        draw.rounded_rectangle(
            (165, y, 345, y + 10),
            radius=5,
            fill=(43, 45, 66, 255),
        )

    image.save(
        OUTPUT_PATH,
        format="ICO",
        sizes=[
            (16, 16),
            (24, 24),
            (32, 32),
            (48, 48),
            (64, 64),
            (128, 128),
            (256, 256),
        ],
    )

    print(f"Icon created: {OUTPUT_PATH}")


if __name__ == "__main__":
    create_icon()
