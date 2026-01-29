from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw

BASE_DIR = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = BASE_DIR / "app" / "static" / "sample_template.png"
EXCEL_PATH = BASE_DIR / "sample.xlsx"


def generate_template() -> None:
    width, height = 1600, 1200
    img = Image.new("RGB", (width, height), (250, 250, 250))
    draw = ImageDraw.Draw(img)
    draw.rectangle([60, 60, width - 60, height - 60], outline=(40, 40, 40), width=4)
    draw.rectangle([120, 220, width - 120, height - 220], outline=(200, 200, 200), width=2)
    draw.text((140, 140), "Certificate of Completion", fill=(30, 30, 30))
    draw.text((140, 300), "NAME", fill=(80, 80, 80))
    draw.text((140, 420), "USN", fill=(80, 80, 80))
    draw.text((140, 540), "DATE", fill=(80, 80, 80))
    TEMPLATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(TEMPLATE_PATH, format="PNG")


def generate_excel() -> None:
    df = pd.DataFrame(
        [
            {"NAME": "Avery Patel", "USN": "BCM-1001", "DATE": "2026-01-15"},
            {"NAME": "Jordan Lee", "USN": "BCM-1002", "DATE": "2026-01-15"},
            {"NAME": "Riley Chen", "USN": "BCM-1003", "DATE": "2026-01-15"},
        ]
    )
    df.to_excel(EXCEL_PATH, index=False)


if __name__ == "__main__":
    generate_template()
    generate_excel()
    print(f"Wrote {TEMPLATE_PATH}")
    print(f"Wrote {EXCEL_PATH}")
