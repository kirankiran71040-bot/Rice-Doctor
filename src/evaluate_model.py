
from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf

from PIL import Image
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)
from tensorflow.keras.applications.mobilenet_v2 import preprocess_input

PROJECT_DIR = Path(__file__).resolve().parent.parent

MODEL_PATH = PROJECT_DIR / "models" / "mobilenetv2" / "best_model.keras"
TEST_CSV = PROJECT_DIR / "data" / "splits" / "test.csv"

IMAGE_SIZE = (160, 160)
BATCH_SIZE = 16

CLASS_NAMES = [
    "Healthy",
    "bacterial_leaf_blight",
    "brown_spot",
    "leaf_blast",
    "leaf_scald",
    "narrow_brown_spot",
    "neck_blast",
    "rice_hispa",
    "sheath_blight",
    "tungro",
]


def load_image(path):
    with Image.open(path) as img:
        img = img.convert("RGB")
        img = img.resize(IMAGE_SIZE)

        image = np.asarray(img, dtype=np.float32)

    return preprocess_input(image)


def main():
    print("Loading best model...")
    model = tf.keras.models.load_model(MODEL_PATH)

    df = pd.read_csv(TEST_CSV)

    print("Test images:", len(df))

    label_to_index = {
        name: index for index, name in enumerate(CLASS_NAMES)
    }

    unknown_labels = set(df["label"]) - set(CLASS_NAMES)

    if unknown_labels:
        raise ValueError(f"Unknown labels: {unknown_labels}")

    y_true = df["label"].map(label_to_index).to_numpy()

    predictions = []

    print("Predicting test images...")

    for start in range(0, len(df), BATCH_SIZE):
        batch_paths = df["filepath"].iloc[
            start:start + BATCH_SIZE
        ]

        batch_images = np.stack([
            load_image(path) for path in batch_paths
        ])

        batch_predictions = model.predict(
            batch_images,
            verbose=0
        )

        predictions.extend(batch_predictions)

        print(
            f"Processed {min(start + BATCH_SIZE, len(df))}"
            f"/{len(df)} images"
        )

    probabilities = np.asarray(predictions)
    y_pred = np.argmax(probabilities, axis=1)

    accuracy = accuracy_score(y_true, y_pred)

    print("\n========== TEST RESULTS ==========")
    print(f"Test accuracy: {accuracy * 100:.2f}%")

    print("\n========== CLASSIFICATION REPORT ==========")

    report = classification_report(
        y_true,
        y_pred,
        labels=list(range(len(CLASS_NAMES))),
        target_names=CLASS_NAMES,
        zero_division=0
    )

    print(report)

    reports_dir = PROJECT_DIR / "reports"
    reports_dir.mkdir(exist_ok=True)

    (reports_dir / "test_classification_report.txt").write_text(
        f"Test accuracy: {accuracy * 100:.2f}%\n\n{report}",
        encoding="utf-8"
    )

    cm = confusion_matrix(
        y_true,
        y_pred,
        labels=list(range(len(CLASS_NAMES)))
    )

    pd.DataFrame(
        cm,
        index=CLASS_NAMES,
        columns=CLASS_NAMES
    ).to_csv(reports_dir / "test_confusion_matrix.csv")

    results = df.copy()
    results["predicted_label"] = [
        CLASS_NAMES[index] for index in y_pred
    ]
    results["confidence"] = np.max(probabilities, axis=1)
    results["correct"] = y_true == y_pred

    results.to_csv(
        reports_dir / "test_predictions.csv",
        index=False
    )

    print("\nEvaluation files saved in reports/")
    print("Evaluation completed successfully.")


if __name__ == "__main__":
    main()
