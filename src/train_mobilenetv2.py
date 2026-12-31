
import argparse
import json
import os
import random
from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers


# ============================================================
# RICE DOCTOR - MOBILENETV2 TRAINING
# ============================================================

PROJECT_DIR = Path(__file__).resolve().parent.parent

SPLIT_DIR = PROJECT_DIR / "data" / "splits"
MODEL_DIR = PROJECT_DIR / "models" / "mobilenetv2"
REPORT_DIR = PROJECT_DIR / "reports"
LOG_DIR = PROJECT_DIR / "logs"

IMAGE_SIZE = (160, 160)
BATCH_SIZE = 8
DEFAULT_EPOCHS = 15
RANDOM_SEED = 42
CPU_THREADS = 2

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

NUM_CLASSES = len(CLASS_NAMES)

LATEST_MODEL = MODEL_DIR / "latest_model.keras"
BEST_MODEL = MODEL_DIR / "best_model.keras"
STATE_FILE = MODEL_DIR / "training_state.json"


# ============================================================
# REPRODUCIBILITY AND CPU CONFIGURATION
# ============================================================

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)
tf.random.set_seed(RANDOM_SEED)

try:
    tf.config.threading.set_intra_op_parallelism_threads(CPU_THREADS)
    tf.config.threading.set_inter_op_parallelism_threads(CPU_THREADS)
except RuntimeError:
    pass


# ============================================================
# DIRECTORY SETUP
# ============================================================

for directory in [MODEL_DIR, REPORT_DIR, LOG_DIR]:
    directory.mkdir(parents=True, exist_ok=True)


# ============================================================
# DATASET LOADING
# ============================================================

def load_split(filename):

    csv_path = SPLIT_DIR / filename

    if not csv_path.exists():
        raise FileNotFoundError(f"Missing file: {csv_path}")

    df = pd.read_csv(csv_path)

    if not {"filepath", "label"}.issubset(df.columns):
        raise ValueError(f"Invalid CSV format: {filename}")

    if df.empty:
        raise ValueError(f"Empty CSV: {filename}")

    if set(df["label"].unique()) != set(CLASS_NAMES):
        raise ValueError(f"Class mismatch in {filename}")

    for path in df["filepath"]:
        if not Path(path).is_file():
            raise FileNotFoundError(f"Missing image: {path}")

    return df


# ============================================================
# IMAGE PREPROCESSING
# ============================================================

def load_image(filepath, label):

    image = tf.io.read_file(filepath)

    image = tf.io.decode_image(
        image,
        channels=3,
        expand_animations=False
    )

    image.set_shape([None, None, 3])

    image = tf.image.resize(
        image,
        IMAGE_SIZE,
        antialias=True
    )

    image = tf.cast(image, tf.float32)

    image = keras.applications.mobilenet_v2.preprocess_input(
        image
    )

    return image, tf.cast(label, tf.int32)


def create_dataset(df, training=False):

    class_to_index = {
        name: index
        for index, name in enumerate(CLASS_NAMES)
    }

    filepaths = df["filepath"].astype(str).to_numpy()

    labels = np.array(
        [class_to_index[name] for name in df["label"]],
        dtype=np.int32
    )

    dataset = tf.data.Dataset.from_tensor_slices(
        (filepaths, labels)
    )

    if training:
        dataset = dataset.shuffle(
            buffer_size=len(df),
            seed=RANDOM_SEED,
            reshuffle_each_iteration=True
        )

    dataset = dataset.map(
        load_image,
        num_parallel_calls=CPU_THREADS
    )

    dataset = dataset.batch(BATCH_SIZE)

    return dataset.prefetch(1)


# ============================================================
# BUILD MODEL
# ============================================================

def build_model():

    print("\nLoading MobileNetV2 ImageNet weights...")

    base_model = keras.applications.MobileNetV2(
        input_shape=(160, 160, 3),
        include_top=False,
        weights="imagenet"
    )

    base_model.trainable = False

    inputs = keras.Input(
        shape=(160, 160, 3),
        name="rice_leaf_image"
    )

    x = base_model(inputs, training=False)

    x = layers.GlobalAveragePooling2D()(x)

    x = layers.Dropout(0.30)(x)

    outputs = layers.Dense(
        NUM_CLASSES,
        activation="softmax",
        name="disease_prediction"
    )(x)

    model = keras.Model(
        inputs,
        outputs,
        name="RiceDoctor_MobileNetV2"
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
# TRAINING STATE
# ============================================================

def load_training_state():

    if not STATE_FILE.exists():
        return {
            "completed_epochs": 0,
            "best_val_accuracy": 0.0
        }

    with open(STATE_FILE, "r", encoding="utf-8") as file:
        state = json.load(file)

    return state


def save_training_state(completed_epochs, best_val_accuracy):

    state = {
        "completed_epochs": int(completed_epochs),
        "best_val_accuracy": float(best_val_accuracy)
    }

    temporary_file = STATE_FILE.with_suffix(".tmp")

    with open(temporary_file, "w", encoding="utf-8") as file:
        json.dump(state, file, indent=4)

    os.replace(temporary_file, STATE_FILE)


# ============================================================
# CUSTOM CHECKPOINT CALLBACK
# ============================================================

class ResumeCheckpoint(keras.callbacks.Callback):

    def __init__(self, initial_epoch, best_val_accuracy):

        super().__init__()

        self.initial_epoch = initial_epoch
        self.best_val_accuracy = best_val_accuracy

    def on_epoch_end(self, epoch, logs=None):

        logs = logs or {}

        completed_epochs = epoch + 1

        val_accuracy = float(
            logs.get("val_accuracy", 0.0)
        )

        # Save latest complete model after every epoch.
        temporary_model = MODEL_DIR / "latest_model.tmp.keras"

        self.model.save(temporary_model)

        os.replace(temporary_model, LATEST_MODEL)

        # Save best model only when validation accuracy improves.
        if val_accuracy > self.best_val_accuracy:

            temporary_best = MODEL_DIR / "best_model.tmp.keras"

            self.model.save(temporary_best)

            os.replace(temporary_best, BEST_MODEL)

            self.best_val_accuracy = val_accuracy

            print(
                f"\nNew best validation accuracy: "
                f"{val_accuracy:.4f}"
            )

        # Update recovery state after model checkpoint saves.
        save_training_state(
            completed_epochs,
            self.best_val_accuracy
        )

        print(
            f"\nCheckpoint saved. "
            f"Completed epoch: {completed_epochs}"
        )


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="Rice Doctor MobileNetV2 training"
    )

    parser.add_argument(
        "--epochs",
        type=int,
        default=DEFAULT_EPOCHS
    )

    parser.add_argument(
        "--restart",
        action="store_true",
        help="Start fresh and overwrite previous checkpoints."
    )

    args = parser.parse_args()

    if args.epochs < 1:
        raise ValueError("--epochs must be at least 1.")

    print("=" * 60)
    print("RICE DOCTOR - MOBILENETV2")
    print("=" * 60)

    print("TensorFlow:", tf.__version__)
    print("Training device: CPU")
    print("Image size:", IMAGE_SIZE)
    print("Batch size:", BATCH_SIZE)

    # Load dataset.
    train_df = load_split("train.csv")
    validation_df = load_split("validation.csv")

    print("\nTraining images:", len(train_df))
    print("Validation images:", len(validation_df))

    train_ds = create_dataset(
        train_df,
        training=True
    )

    validation_ds = create_dataset(validation_df)

    # Handle restart or resume.
    if args.restart:

        print("\nFresh training requested.")

        for path in [
            LATEST_MODEL,
            BEST_MODEL,
            STATE_FILE
        ]:
            if path.exists():
                path.unlink()

        history_csv = LOG_DIR / "training_history.csv"

        if history_csv.exists():
            history_csv.unlink()

        initial_epoch = 0
        best_val_accuracy = 0.0

        model = build_model()

    else:

        state = load_training_state()

        initial_epoch = int(
            state["completed_epochs"]
        )

        best_val_accuracy = float(
            state["best_val_accuracy"]
        )

        if LATEST_MODEL.exists():

            print("\nResuming from latest checkpoint...")

            model = keras.models.load_model(LATEST_MODEL)

        else:

            print("\nNo checkpoint found. Starting fresh.")

            initial_epoch = 0
            best_val_accuracy = 0.0

            model = build_model()

    if initial_epoch >= args.epochs:

        print(
            f"\nTraining already completed "
            f"{initial_epoch} epochs."
        )

        print("Increase --epochs to continue training.")

        return

    print("\nStarting epoch:", initial_epoch + 1)
    print("Target epochs:", args.epochs)

    # Callbacks.
    resume_callback = ResumeCheckpoint(
        initial_epoch,
        best_val_accuracy
    )

    early_stopping = keras.callbacks.EarlyStopping(
        monitor="val_loss",
        patience=5,
        restore_best_weights=True,
        verbose=1
    )

    reduce_lr = keras.callbacks.ReduceLROnPlateau(
        monitor="val_loss",
        factor=0.2,
        patience=2,
        min_lr=1e-6,
        verbose=1
    )

    csv_logger = keras.callbacks.CSVLogger(
        str(LOG_DIR / "training_history.csv"),
        append=not args.restart
    )

    callbacks = [
        resume_callback,
        early_stopping,
        reduce_lr,
        csv_logger
    ]

    # Train.
    print("\nTraining started...\n")

    history = model.fit(
        train_ds,
        validation_data=validation_ds,
        initial_epoch=initial_epoch,
        epochs=args.epochs,
        callbacks=callbacks,
        verbose=1
    )

    # Save history for reporting.
    history_path = REPORT_DIR / "latest_training_history.json"

    with open(history_path, "w", encoding="utf-8") as file:

        json.dump(
            {
                key: [float(value) for value in values]
                for key, values in history.history.items()
            },
            file,
            indent=4
        )

    print("\nTraining session finished.")

    print("Latest checkpoint:", LATEST_MODEL)
    print("Best model:", BEST_MODEL)
    print("Training state:", STATE_FILE)

    print("\nRice Doctor training completed.")


if __name__ == "__main__":
    main()
