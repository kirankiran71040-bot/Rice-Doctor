
from pathlib import Path
import argparse

import numpy as np
import tensorflow as tf
from PIL import Image
from tensorflow.keras.applications.mobilenet_v2 import preprocess_input


PROJECT_DIR = Path(__file__).resolve().parent.parent

MODEL_PATH = (
    PROJECT_DIR
    / "models"
    / "mobilenetv2"
    / "best_model.keras"
)

IMAGE_SIZE = (160, 160)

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


def load_image(image_path):
    image_path = Path(image_path)

    if not image_path.is_file():
        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    with Image.open(image_path) as img:
        img = img.convert("RGB")
        img = img.resize(IMAGE_SIZE)
        image = np.asarray(img, dtype=np.float32)

    image = preprocess_input(image)
    return np.expand_dims(image, axis=0)


def predict_disease(image_path):
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(
            f"Trained model not found: {MODEL_PATH}"
        )

    print("Loading Rice Doctor AI model...")

    model = tf.keras.models.load_model(MODEL_PATH)

    image = load_image(image_path)

    probabilities = model.predict(image, verbose=0)[0]

    predicted_index = int(np.argmax(probabilities))

    disease = CLASS_NAMES[predicted_index]
    confidence = float(probabilities[predicted_index]) * 100

    print("\n========== RICE DOCTOR RESULT ==========")
    print(f"Image: {Path(image_path).name}")
    print(f"Predicted disease: {disease}")
    print(f"Confidence: {confidence:.2f}%")

    print("\nTop 3 predictions:")

    top_indices = np.argsort(probabilities)[::-1][:3]

    for index in top_indices:
        print(
            f"{CLASS_NAMES[index]}: "
            f"{probabilities[index] * 100:.2f}%"
        )

    print("========================================")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Rice Doctor rice-leaf disease prediction"
    )

    parser.add_argument(
        "image",
        type=str,
        help="Path to a rice-leaf image"
    )

    args = parser.parse_args()

    predict_disease(args.image)
