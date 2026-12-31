from pathlib import Path
from collections import defaultdict
import hashlib

import pandas as pd
from PIL import Image


PROJECT_DIR = Path(__file__).resolve().parent.parent

SPLITS_DIR = PROJECT_DIR / "data" / "splits"

VALIDATION_DIR = PROJECT_DIR / "data" / "rice_validation"

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".webp"
}


def collect_rice_images():
    records = []

    for split in ["train", "validation", "test"]:
        csv_path = SPLITS_DIR / f"{split}.csv"
        dataframe = pd.read_csv(csv_path)

        for filepath in dataframe["filepath"]:
            records.append((Path(filepath), split))

    return records


def collect_other_images(folder):
    if not folder.exists():
        raise FileNotFoundError(f"Missing folder: {folder}")

    return [
        (path, "unassigned")
        for path in sorted(folder.rglob("*"))
        if path.is_file()
        and path.suffix.lower() in IMAGE_EXTENSIONS
    ]


def verify_dataset():
    datasets = {
        "Rice Leaf": collect_rice_images(),

        "Other Plants": collect_other_images(
            VALIDATION_DIR / "other_plants"
        ),

        "Non Plant": collect_other_images(
            VALIDATION_DIR / "non_plant"
        )
    }

    hashes = defaultdict(list)

    total_images = 0
    total_valid = 0
    total_corrupted = 0
    total_missing = 0

    print("=" * 55)
    print("RICE DOCTOR - VALIDATION DATASET VERIFICATION")
    print("=" * 55)

    for category, records in datasets.items():

        print(f"\nChecking: {category}")
        print(f"Total images: {len(records)}")

        valid = 0
        corrupted = 0
        missing = 0

        for index, (path, split) in enumerate(records, 1):

            if not path.is_file():
                print(f"Missing: {path}")
                missing += 1
                continue

            try:
                with Image.open(path) as image:
                    image.verify()

                with Image.open(path) as image:
                    rgb = image.convert("RGB")
                    rgb.load()

                    digest = hashlib.sha256()
                    digest.update(str(rgb.size).encode())
                    digest.update(rgb.tobytes())

                    image_hash = digest.hexdigest()

                hashes[image_hash].append(
                    (category, split, path)
                )

                valid += 1

            except Exception as error:
                corrupted += 1
                print(f"Unreadable: {path}")
                print(f"Reason: {error}")

            if index % 500 == 0:
                print(f"Checked: {index}/{len(records)}")

        print(f"Valid images: {valid}")
        print(f"Corrupted images: {corrupted}")
        print(f"Missing images: {missing}")

        total_images += len(records)
        total_valid += valid
        total_corrupted += corrupted
        total_missing += missing

    duplicate_groups = [
        group for group in hashes.values()
        if len(group) > 1
    ]

    duplicate_count = sum(
        len(group) - 1 for group in duplicate_groups
    )

    cross_category = sum(
        len({item[0] for item in group}) > 1
        for group in duplicate_groups
    )

    cross_split = sum(
        len({
            item[1] for item in group
            if item[1] != "unassigned"
        }) > 1
        for group in duplicate_groups
    )

    print("\n" + "=" * 55)
    print("FINAL DATASET VERIFICATION REPORT")
    print("=" * 55)

    print(f"Total images: {total_images}")
    print(f"Valid images: {total_valid}")
    print(f"Corrupted images: {total_corrupted}")
    print(f"Missing images: {total_missing}")
    print(f"Duplicate images: {duplicate_count}")
    print(f"Unique valid images: {len(hashes)}")
    print(f"Cross-category duplicate groups: {cross_category}")
    print(f"Cross-split duplicate groups: {cross_split}")

    print("=" * 55)
    print("Verification completed successfully.")
    print("No original files were modified or deleted.")


if __name__ == "__main__":
    verify_dataset()