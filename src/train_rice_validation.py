import os
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import json
import hashlib
import random
from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers
from PIL import Image


# ============================================================
# RICE DOCTOR - RICE LEAF VALIDATION MODEL
# ============================================================

PROJECT_DIR = Path(__file__).resolve().parent.parent

SPLIT_DIR = (
    PROJECT_DIR / "data" / "rice_validation" / "splits"
)

MODEL_DIR = PROJECT_DIR / "models" / "rice_validation"

CACHE_DIR = MODEL_DIR / "feature_cache"

LOG_DIR = PROJECT_DIR / "logs" / "rice_validation"

IMAGE_SIZE = (160, 160)
BATCH_SIZE = 8
EPOCHS = 15
CPU_THREADS = 2
RANDOM_SEED = 42

CLASS_NAMES = [
    "rice_leaf",
    "other_plant",
    "non_plant"
]

CLASS_TO_INDEX = {
    name: index
    for index, name in enumerate(CLASS_NAMES)
}

NUM_CLASSES = len(CLASS_NAMES)

BEST_MODEL = MODEL_DIR / "best_validation_model.keras"

STATE_FILE = MODEL_DIR / "training_state.json"


# ============================================================
# SYSTEM CONFIGURATION
# ============================================================

random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)
tf.random.set_seed(RANDOM_SEED)

tf.config.threading.set_intra_op_parallelism_threads(
    CPU_THREADS
)

tf.config.threading.set_inter_op_parallelism_threads(
    CPU_THREADS
)


# ============================================================
# LOAD DATASET
# ============================================================

def load_split(name):

    csv_path = SPLIT_DIR / f"{name}.csv"

    if not csv_path.exists():
        raise FileNotFoundError(csv_path)

    df = pd.read_csv(csv_path)

    if set(df["label"]) != set(CLASS_NAMES):
        raise ValueError("Invalid dataset classes.")

    for filepath in df["filepath"]:
        if not Path(filepath).is_file():
            raise FileNotFoundError(filepath)

    return df


# ============================================================
# IMAGE PREPROCESSING
# ============================================================

def preprocess_image(filepath):

    with Image.open(filepath) as image:

        image = image.convert("RGB")

        image = image.resize(
            IMAGE_SIZE,
            Image.Resampling.BILINEAR
        )

        image_array = np.asarray(
            image,
            dtype=np.float32
        )

    return keras.applications.mobilenet_v2.preprocess_input(
        image_array
    )


# ============================================================
# MOBILENETV2 FEATURE EXTRACTOR
# ============================================================

def build_feature_extractor():

    print("\nLoading MobileNetV2 ImageNet weights...")

    base_model = keras.applications.MobileNetV2(
        input_shape=(160, 160, 3),
        include_top=False,
        weights="imagenet",
        pooling="avg"
    )

    base_model.trainable = False

    return base_model


# ============================================================
# FEATURE EXTRACTION AND RECOVERY
# ============================================================

def extract_features(df, split_name, extractor):

    print(f"\nPreparing {split_name} features...")

    fingerprint = hashlib.sha256()

    fingerprint.update(
        b"mobilenetv2_imagenet_160_bilinear_v1"
    )

    for filepath in df["filepath"]:

        path = Path(filepath)
        stat = path.stat()

        fingerprint.update(
            f"{filepath}|{stat.st_size}|"
            f"{stat.st_mtime_ns}\n".encode("utf-8")
        )

    cache_folder = (
        CACHE_DIR
        / split_name
        / fingerprint.hexdigest()[:16]
    )

    cache_folder.mkdir(parents=True, exist_ok=True)

    all_features = []

    total_images = len(df)

    for start in range(0, total_images, BATCH_SIZE):

        end = min(start + BATCH_SIZE, total_images)

        cache_file = cache_folder / f"batch_{start}.npy"

        if cache_file.exists():

            features = np.load(
                cache_file,
                allow_pickle=False
            )

        else:

            batch_paths = df["filepath"].iloc[start:end]

            images = np.stack([
                preprocess_image(filepath)
                for filepath in batch_paths
            ])

            features = extractor(
                images,
                training=False
            ).numpy()

            temporary_file = cache_folder / (
                f"batch_{start}.tmp.npy"
            )

            np.save(temporary_file, features)

            os.replace(temporary_file, cache_file)

        if features.shape != (end - start, 1280):
            raise ValueError(
                f"Invalid cached features: {cache_file}"
            )

        all_features.append(features)

        if end % 200 == 0 or end == total_images:

            print(
                f"{split_name}: "
                f"{end}/{total_images} images processed"
            )

    feature_array = np.concatenate(
        all_features,
        axis=0
    )

    labels = np.array(
        [CLASS_TO_INDEX[label] for label in df["label"]],
        dtype=np.int32
    )

    return feature_array, labels


# ============================================================
# CLASSIFICATION MODEL
# ============================================================

def build_classifier():

    inputs = keras.Input(
        shape=(1280,),
        name="image_features"
    )

    x = layers.Dropout(0.30)(inputs)

    x = layers.Dense(
        128,
        activation="relu"
    )(x)

    x = layers.Dropout(0.30)(x)

    outputs = layers.Dense(
        NUM_CLASSES,
        activation="softmax",
        name="validation_prediction"
    )(x)

    model = keras.Model(
        inputs,
        outputs,
        name="RiceValidationClassifier"
    )

    model.compile(
        optimizer=keras.optimizers.Adam(
            learning_rate=0.001
        ),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"]
    )

    return model


# ============================================================
# AUTOMATIC CHECKPOINT AND RECOVERY
# ============================================================

class ValidationCheckpoint(keras.callbacks.Callback):

    def __init__(self, best_loss):

        super().__init__()

        self.best_loss = best_loss

    def on_epoch_end(self, epoch, logs=None):

        logs = logs or {}

        completed = epoch + 1

        val_loss = float(logs["val_loss"])
        val_accuracy = float(logs["val_accuracy"])

        checkpoint = (
            MODEL_DIR / f"classifier_epoch_{completed}.keras"
        )

        temporary = (
            MODEL_DIR / f"classifier_epoch_{completed}.tmp.keras"
        )

        self.model.save(temporary)

        os.replace(temporary, checkpoint)

        if val_loss < self.best_loss:

            self.best_loss = val_loss

            temp_best = MODEL_DIR / "best_classifier.tmp.keras"

            self.model.save(temp_best)

            os.replace(
                temp_best,
                MODEL_DIR / "best_classifier.keras"
            )

            print(
                "\nNew best classifier saved."
            )

        state = {
            "completed_epochs": completed,
            "best_val_loss": self.best_loss,
            "last_val_accuracy": val_accuracy
        }

        temp_state = MODEL_DIR / "training_state.tmp"

        with open(temp_state, "w", encoding="utf-8") as file:
            json.dump(state, file, indent=4)

        os.replace(temp_state, STATE_FILE)

        print(f"\nCheckpoint saved: Epoch {completed}")


# ============================================================
# EXPORT COMPLETE VALIDATION MODEL
# ============================================================

def export_model(extractor):

    classifier = keras.models.load_model(
        MODEL_DIR / "best_classifier.keras",
        compile=False
    )

    inputs = keras.Input(
        shape=(160, 160, 3),
        name="input_image"
    )

    features = extractor(inputs, training=False)

    outputs = classifier(features, training=False)

    final_model = keras.Model(
        inputs,
        outputs,
        name="RiceDoctor_ImageValidator"
    )

    temporary = MODEL_DIR / "validation.tmp.keras"

    final_model.save(temporary)

    os.replace(temporary, BEST_MODEL)

    with open(
        MODEL_DIR / "class_names.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(CLASS_NAMES, file, indent=4)

    print("\nComplete validation model saved.")
    print(BEST_MODEL)


# ============================================================
# MAIN TRAINING
# ============================================================

def main():

    print("=" * 60)
    print("RICE DOCTOR - IMAGE VALIDATION TRAINING")
    print("=" * 60)

    print("TensorFlow:", tf.__version__)
    print("Image size:", IMAGE_SIZE)
    print("Batch size:", BATCH_SIZE)
    print("CPU threads:", CPU_THREADS)
    print("Maximum epochs:", EPOCHS)
    print("Classes:", CLASS_NAMES)

    for directory in [MODEL_DIR, CACHE_DIR, LOG_DIR]:
        directory.mkdir(parents=True, exist_ok=True)

    if BEST_MODEL.exists():

        print("\nA completed validation model already exists.")
        print("Existing model preserved.")
        return

    train_df = load_split("train")
    validation_df = load_split("validation")

    print("\nTraining images:", len(train_df))
    print("Validation images:", len(validation_df))

    extractor = build_feature_extractor()

    train_x, train_y = extract_features(
        train_df,
        "Training",
        extractor
    )

    val_x, val_y = extract_features(
        validation_df,
        "Validation",
        extractor
    )

    print("\nFeature extraction completed.")

    counts = np.bincount(
        train_y,
        minlength=NUM_CLASSES
    )

    class_weights = {
        index: float(
            len(train_y) / (NUM_CLASSES * count)
        )
        for index, count in enumerate(counts)
    }

    print("\nClass weights:", class_weights)

    initial_epoch = 0
    best_loss = float("inf")

    if STATE_FILE.exists():

        with open(
            STATE_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            state = json.load(file)

        initial_epoch = int(state["completed_epochs"])
        best_loss = float(state["best_val_loss"])

        checkpoint = MODEL_DIR / (
            f"classifier_epoch_{initial_epoch}.keras"
        )

        classifier = keras.models.load_model(checkpoint)

        print(
            f"\nResuming after epoch {initial_epoch}"
        )

    else:

        classifier = build_classifier()

        print("\nStarting new validation model training.")

    if initial_epoch < EPOCHS:

        checkpoint_callback = ValidationCheckpoint(
            best_loss
        )

        early_stopping = keras.callbacks.EarlyStopping(
            monitor="val_loss",
            patience=5,
            verbose=1
        )

        reduce_lr = keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss",
            factor=0.2,
            patience=2,
            min_lr=0.000001,
            verbose=1
        )

        logger = keras.callbacks.CSVLogger(
            str(LOG_DIR / "training_history.csv"),
            append=True
        )

        classifier.fit(
            train_x,
            train_y,
            validation_data=(val_x, val_y),
            epochs=EPOCHS,
            initial_epoch=initial_epoch,
            batch_size=BATCH_SIZE,
            class_weight=class_weights,
            callbacks=[
                reduce_lr,
                checkpoint_callback,
                early_stopping,
                logger
            ],
            verbose=1
        )

    export_model(extractor)

    print("\n" + "=" * 60)
    print("VALIDATION MODEL TRAINING COMPLETED")
    print("=" * 60)

    print("Original disease model preserved.")
    print("Next step: Independent test evaluation.")


if __name__ == "__main__":
    main()