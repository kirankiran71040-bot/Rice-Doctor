from pathlib import Path
import hashlib
import random

import pandas as pd
from PIL import Image


PROJECT_DIR = Path(__file__).resolve().parent.parent

ORIGINAL_SPLITS = PROJECT_DIR / "data" / "splits"

DATASET_DIR = PROJECT_DIR / "data" / "rice_validation"

OUTPUT_DIR = DATASET_DIR / "splits"

SEED = 42

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".webp"
}

seen_hashes = set()

splits = {
    "train": [],
    "validation": [],
    "test": []
}


def get_image_hash(path):
    with Image.open(path) as image:
        rgb = image.convert("RGB")

        digest = hashlib.sha256()
        digest.update(str(rgb.size).encode())
        digest.update(rgb.tobytes())

        return digest.hexdigest()


def add_image(path, label, split):
    image_hash = get_image_hash(path)

    if image_hash in seen_hashes:
        return False

    seen_hashes.add(image_hash)

    splits[split].append({
        "filepath": str(path.resolve()),
        "label": label
    })

    return True


def prepare_rice_images():
    print("\nPreparing rice leaf images...")

    # Preserve existing held-out splits.
    for split in ["test", "validation", "train"]:

        csv_file = ORIGINAL_SPLITS / f"{split}.csv"
        dataframe = pd.read_csv(csv_file)

        added = 0

        for filepath in dataframe["filepath"]:
            path = Path(filepath)

            if add_image(path, "rice_leaf", split):
                added += 1

        print(f"{split}: {added} rice images")


def prepare_other_images(folder_name, label):
    print(f"\nPreparing {label} images...")

    source_dir = DATASET_DIR / folder_name

    if not source_dir.is_dir():
        raise FileNotFoundError(source_dir)

    rng = random.Random(SEED)

    for category in sorted(source_dir.iterdir()):

        if not category.is_dir():
            continue

        images = sorted(
            path for path in category.rglob("*")
            if path.is_file()
            and path.suffix.lower() in IMAGE_EXTENSIONS
        )

        if not images:
            continue

        rng.shuffle(images)

        total = len(images)

        test_count = max(1, round(total * 0.15))
        validation_count = max(1, round(total * 0.15))

        added = 0

        for index, path in enumerate(images):

            if index < test_count:
                split = "test"

            elif index < test_count + validation_count:
                split = "validation"

            else:
                split = "train"

            if add_image(path, label, split):
                added += 1

        print(f"{category.name}: {added} images")


def save_splits():

    print("\n" + "=" * 55)
    print("RICE DOCTOR - IMAGE VALIDATION DATASET")
    print("=" * 55)

    expected_labels = {
        "rice_leaf",
        "other_plant",
        "non_plant"
    }

    frames = {}

    for split, records in splits.items():

        dataframe = pd.DataFrame(records)

        if set(dataframe["label"]) != expected_labels:
            raise ValueError(
                f"Missing category in {split}"
            )

        dataframe = dataframe.sample(
            frac=1,
            random_state=SEED
        ).reset_index(drop=True)

        frames[split] = dataframe

    train_paths = set(frames["train"]["filepath"])
    val_paths = set(frames["validation"]["filepath"])
    test_paths = set(frames["test"]["filepath"])

    assert train_paths.isdisjoint(val_paths)
    assert train_paths.isdisjoint(test_paths)
    assert val_paths.isdisjoint(test_paths)

    if len(seen_hashes) != 10686:
        raise ValueError(
            f"Expected 10686 unique images, "
            f"found {len(seen_hashes)}. "
            "No CSV files saved."
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for split in frames:
        if (OUTPUT_DIR / f"{split}.csv").exists():
            raise FileExistsError(
                "Validation CSV already exists. "
                "Existing files will not be overwritten."
            )

    for split, dataframe in frames.items():

        output_file = OUTPUT_DIR / f"{split}.csv"

        dataframe.to_csv(
            output_file,
            index=False,
            mode="x"
        )

        print(f"\n{split.upper()} DATASET")
        print("-" * 35)
        print(dataframe["label"].value_counts())
        print(f"Total: {len(dataframe)}")

    print("\n" + "=" * 55)
    print("DATASET PREPARATION COMPLETED")
    print("=" * 55)

    print(f"Unique images: {len(seen_hashes)}")
    print("Number of classes: 3")
    print("Exact duplicate images excluded.")
    print("Original dataset unchanged.")
    print(f"Saved location: {OUTPUT_DIR}")


if __name__ == "__main__":

    prepare_rice_images()

    prepare_other_images(
        "other_plants",
        "other_plant"
    )

    prepare_other_images(
        "non_plant",
        "non_plant"
    )

    save_splits()