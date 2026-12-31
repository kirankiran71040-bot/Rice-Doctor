
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parent.parent

DATASET_DIR = (
    PROJECT_DIR
    / "A Rice Leaf Disease Image Dataset for Multi-Class"
    / "A Rice Leaf Disease Image Dataset for Multi-Class"
)

OUTPUT_DIR = PROJECT_DIR / "data" / "splits"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

RANDOM_SEED = 42

TRAIN_RATIO = 0.70
VALIDATION_RATIO = 0.15
TEST_RATIO = 0.15


# --------------------------------------------------
# COLLECT IMAGE PATHS AND LABELS
# --------------------------------------------------

def collect_images():
    records = []

    if not DATASET_DIR.exists():
        raise FileNotFoundError(
            f"Dataset directory not found: {DATASET_DIR}"
        )

    class_dirs = sorted(
        folder for folder in DATASET_DIR.iterdir()
        if folder.is_dir()
    )

    if len(class_dirs) != 10:
        raise ValueError(
            f"Expected 10 classes, but found {len(class_dirs)}."
        )

    for class_dir in class_dirs:
        image_files = sorted(
            path for path in class_dir.rglob("*")
            if path.is_file()
            and path.suffix.lower() in IMAGE_EXTENSIONS
        )

        if not image_files:
            raise ValueError(
                f"No images found in class: {class_dir.name}"
            )

        for image_path in image_files:
            records.append({
                "filepath": str(image_path.resolve()),
                "label": class_dir.name
            })

        print(
            f"{class_dir.name}: {len(image_files)} images"
        )

    return pd.DataFrame(records)


# --------------------------------------------------
# CREATE STRATIFIED TRAIN / VALIDATION / TEST SPLITS
# --------------------------------------------------

def create_splits(df):

    train_df, temporary_df = train_test_split(
        df,
        test_size=VALIDATION_RATIO + TEST_RATIO,
        random_state=RANDOM_SEED,
        stratify=df["label"]
    )

    validation_df, test_df = train_test_split(
        temporary_df,
        test_size=0.50,
        random_state=RANDOM_SEED,
        stratify=temporary_df["label"]
    )

    return train_df, validation_df, test_df


# --------------------------------------------------
# VERIFY AND SAVE SPLITS
# --------------------------------------------------

def save_and_verify_splits(
    train_df,
    validation_df,
    test_df,
    original_df
):

    splits = {
        "train": train_df,
        "validation": validation_df,
        "test": test_df
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for split_name, split_df in splits.items():

        output_file = OUTPUT_DIR / f"{split_name}.csv"

        split_df = split_df.sample(
            frac=1,
            random_state=RANDOM_SEED
        ).reset_index(drop=True)

        split_df.to_csv(output_file, index=False)

        print(
            f"\n{split_name}: "
            f"{len(split_df)} images"
        )

        print(
            split_df["label"].value_counts().sort_index()
        )

    # Verify no image appears in multiple splits.
    train_paths = set(train_df["filepath"])
    validation_paths = set(validation_df["filepath"])
    test_paths = set(test_df["filepath"])

    assert train_paths.isdisjoint(validation_paths)
    assert train_paths.isdisjoint(test_paths)
    assert validation_paths.isdisjoint(test_paths)

    assert (
        len(train_df) + len(validation_df) + len(test_df)
        == len(original_df)
    )

    expected_classes = set(original_df["label"].unique())

    for split_name, split_df in splits.items():
        assert set(split_df["label"].unique()) == expected_classes, (
            f"Missing classes in {split_name}"
        )

    print("\nAll split verification checks passed.")
    print(f"Total images: {len(original_df)}")
    print(f"CSV files saved in: {OUTPUT_DIR}")


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    print("=" * 60)
    print("RICE LEAF DISEASE DATASET PREPARATION")
    print("=" * 60)

    df = collect_images()

    print("\nTotal images collected:", len(df))
    print("Total classes:", df["label"].nunique())

    train_df, validation_df, test_df = create_splits(df)

    save_and_verify_splits(
        train_df,
        validation_df,
        test_df,
        df
    )


if __name__ == "__main__":
    main()
