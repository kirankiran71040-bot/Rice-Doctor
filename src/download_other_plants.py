import random
import time
from pathlib import Path
from io import BytesIO

import requests
from PIL import Image

PROJECT_DIR = Path(__file__).resolve().parent.parent

OUTPUT_DIR = (
    PROJECT_DIR / "data" / "rice_validation" / "other_plants"
)

BASE_URL = (
    "https://api.github.com/repos/"
    "spMohanty/PlantVillage-Dataset/contents/raw/color"
)

PLANT_CLASSES = [
    "Apple___healthy",
    "Apple___Apple_scab",
    "Blueberry___healthy",
    "Cherry_(including_sour)___healthy",
    "Corn_(maize)___healthy",
    "Corn_(maize)___Common_rust_",
    "Corn_(maize)___Northern_Leaf_Blight",
    "Grape___healthy",
    "Grape___Black_rot",
    "Orange___Haunglongbing_(Citrus_greening)",
    "Peach___healthy",
    "Pepper,_bell___healthy",
    "Potato___healthy",
    "Potato___Early_blight",
    "Raspberry___healthy",
    "Soybean___healthy",
    "Squash___Powdery_mildew",
    "Strawberry___healthy",
    "Tomato___healthy",
    "Tomato___Early_blight"
]

IMAGES_PER_CLASS = 100

random.seed(42)

session = requests.Session()


def download_images():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    total_downloaded = 0
    total_existing = 0

    for index, plant in enumerate(PLANT_CLASSES, 1):

        print(f"\n[{index}/{len(PLANT_CLASSES)}] {plant}")

        folder = OUTPUT_DIR / plant
        folder.mkdir(parents=True, exist_ok=True)

        try:
            response = session.get(
                f"{BASE_URL}/{plant}",
                timeout=30
            )
            response.raise_for_status()

            files = [
                item for item in response.json()
                if item["type"] == "file"
                and item["name"].lower().endswith(
                    (".jpg", ".jpeg", ".png")
                )
                and item.get("download_url")
            ]

            random.shuffle(files)

        except requests.RequestException as error:
            print("Dataset access failed:", error)
            continue

        completed = 0

        for item in files:
            if completed >= IMAGES_PER_CLASS:
                break

            destination = folder / item["name"]

            if destination.exists():
                try:
                    with Image.open(destination) as image:
                        image.verify()
                    completed += 1
                    total_existing += 1
                except Exception:
                    print("Skipping invalid existing file.")
                continue

            try:
                image_response = session.get(
                    item["download_url"],
                    timeout=30
                )
                image_response.raise_for_status()

                content = image_response.content

                with Image.open(BytesIO(content)) as image:
                    image.verify()

                with destination.open("xb") as output:
                    output.write(content)

                completed += 1
                total_downloaded += 1

                if completed % 10 == 0:
                    print(
                        f"Progress: {completed}/"
                        f"{IMAGES_PER_CLASS}"
                    )

                time.sleep(0.2)

            except Exception as error:
                print("Image skipped:", type(error).__name__)

        print(f"Completed: {completed} images")

    print("\n" + "=" * 50)
    print("OTHER PLANT DATASET DOWNLOAD FINISHED")
    print("=" * 50)
    print("New images:", total_downloaded)
    print("Existing images:", total_existing)
    print("Total valid images:", total_downloaded + total_existing)
    print("Saved location:", OUTPUT_DIR)


if __name__ == "__main__":
    download_images()