from pathlib import Path
from io import BytesIO
import time

import pandas as pd
import requests
from PIL import Image


PROJECT_DIR = Path(__file__).resolve().parent.parent

OUTPUT_DIR = (
    PROJECT_DIR / "data" / "rice_validation" / "non_plant"
)

LABEL_URL = (
    "https://storage.googleapis.com/openimages/v5/"
    "class-descriptions-boxable.csv"
)

BOX_URL = (
    "https://storage.googleapis.com/openimages/v5/"
    "test-annotations-bbox.csv"
)

IMAGE_URL = (
    "https://open-images-dataset.s3.amazonaws.com/test/"
)

OBJECT_CLASSES = [
    "Human hand",
    "Human face",
    "Mobile phone",
    "Laptop",
    "Computer keyboard",
    "Book",
    "Pen",
    "Pencil",
    "Bottle",
    "Cup",
    "Chair",
    "Table",
    "Car",
    "Bicycle",
    "Motorcycle",
    "Dog",
    "Cat",
    "Footwear",
    "Clock",
    "Backpack",
    "Toy",
    "Spoon",
    "Scissors",
    "Remote control",
    "Computer mouse"
]

EXCLUDE_CLASSES = [
    "Plant",
    "Tree",
    "Flower",
    "Houseplant",
    "Vegetable",
    "Fruit"
]

IMAGES_PER_CLASS = 100
RANDOM_SEED = 42

session = requests.Session()


def download_non_plants():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading object categories...")

    labels = pd.read_csv(
        LABEL_URL,
        header=None,
        names=["LabelName", "DisplayName"]
    )

    print("Loading image annotations...")

    boxes = pd.read_csv(
        BOX_URL,
        usecols=[
            "ImageID",
            "LabelName",
            "XMin",
            "XMax",
            "YMin",
            "YMax"
        ]
    )

    excluded_labels = labels[
        labels["DisplayName"].isin(EXCLUDE_CLASSES)
    ]["LabelName"]

    excluded_images = set(
        boxes[
            boxes["LabelName"].isin(excluded_labels)
        ]["ImageID"]
    )

    boxes = boxes[
        ~boxes["ImageID"].isin(excluded_images)
    ].copy()

    boxes["area"] = (
        (boxes["XMax"] - boxes["XMin"])
        * (boxes["YMax"] - boxes["YMin"])
    )

    boxes = boxes[boxes["area"] >= 0.05]

    total = 0
    used_images = {
        path.stem for path in OUTPUT_DIR.rglob("*.jpg")
    }

    for index, category in enumerate(OBJECT_CLASSES, 1):

        print(
            f"\n[{index}/{len(OBJECT_CLASSES)}] "
            f"{category}"
        )

        matches = labels[
            labels["DisplayName"] == category
        ]

        if matches.empty:
            print("Category unavailable. Skipping.")
            continue

        label_id = matches.iloc[0]["LabelName"]

        candidates = boxes[
            boxes["LabelName"] == label_id
        ].drop_duplicates("ImageID")

        candidates = candidates.sample(
            frac=1,
            random_state=RANDOM_SEED
        )

        folder = OUTPUT_DIR / category.replace(" ", "_")
        folder.mkdir(parents=True, exist_ok=True)

        completed = len(list(folder.glob("*.jpg")))

        for image_id in candidates["ImageID"]:

            if completed >= IMAGES_PER_CLASS:
                break

            if image_id in used_images:
                continue

            destination = folder / f"{image_id}.jpg"

            try:
                response = session.get(
                    f"{IMAGE_URL}{image_id}.jpg",
                    timeout=30
                )

                response.raise_for_status()

                with Image.open(
                    BytesIO(response.content)
                ) as source:

                    image = source.convert("RGB")
                    image.thumbnail((512, 512))

                    buffer = BytesIO()
                    image.save(
                        buffer,
                        format="JPEG",
                        quality=92
                    )

                with destination.open("xb") as output:
                    output.write(buffer.getvalue())

                used_images.add(image_id)
                completed += 1

                if completed % 10 == 0:
                    print(
                        f"Progress: {completed}/"
                        f"{IMAGES_PER_CLASS}"
                    )

                time.sleep(0.2)

            except Exception as error:
                print("Image skipped:", type(error).__name__)

        total += completed
        print(f"Completed: {completed} images")

    print("\n" + "=" * 50)
    print("NON-PLANT DATASET DOWNLOAD FINISHED")
    print("=" * 50)
    print("Total images:", total)
    print("Saved location:", OUTPUT_DIR)


if __name__ == "__main__":
    download_non_plants()