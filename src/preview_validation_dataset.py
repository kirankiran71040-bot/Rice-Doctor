from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageOps


PROJECT_DIR = Path(__file__).resolve().parent.parent

CSV_PATH = (
    PROJECT_DIR / "data" / "rice_validation"
    / "splits" / "train.csv"
)

CLASSES = [
    "rice_leaf",
    "other_plant",
    "non_plant"
]

TITLES = [
    "RICE LEAVES",
    "OTHER PLANTS",
    "NON-PLANT OBJECTS"
]

IMAGES_PER_CLASS = 8
IMAGE_SIZE = 150
GAP = 10
HEADER = 35

df = pd.read_csv(CSV_PATH)

width = IMAGES_PER_CLASS * (IMAGE_SIZE + GAP) + GAP
height = len(CLASSES) * (IMAGE_SIZE + HEADER + GAP) + GAP

canvas = Image.new("RGB", (width, height), "white")
draw = ImageDraw.Draw(canvas)

for row, category in enumerate(CLASSES):

    samples = df[df["label"] == category].sample(
        n=IMAGES_PER_CLASS,
        random_state=42
    )

    y = GAP + row * (IMAGE_SIZE + HEADER + GAP)

    draw.text(
        (GAP, y),
        TITLES[row],
        fill="black"
    )

    for column, filepath in enumerate(samples["filepath"]):

        with Image.open(filepath) as source:
            image = ImageOps.pad(
                source.convert("RGB"),
                (IMAGE_SIZE, IMAGE_SIZE),
                color="white"
            )

        x = GAP + column * (IMAGE_SIZE + GAP)

        canvas.paste(image, (x, y + HEADER))

canvas.show()

print("Dataset preview generated successfully.")
print("Displaying 24 sample images.")