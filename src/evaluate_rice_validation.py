import numpy as np
from tensorflow import keras
from sklearn.metrics import classification_report, confusion_matrix

from train_rice_validation import (
    load_split, preprocess_image, CLASS_NAMES,
    CLASS_TO_INDEX, BEST_MODEL
)

model = keras.models.load_model(BEST_MODEL, compile=False)
df = load_split("test")

actual = []
predicted = []

for start in range(0, len(df), 8):
    batch = df.iloc[start:start + 8]

    images = np.stack([
        preprocess_image(path)
        for path in batch["filepath"]
    ])

    results = model(images, training=False).numpy()

    predicted.extend(np.argmax(results, axis=1))
    actual.extend(CLASS_TO_INDEX[x] for x in batch["label"])

    if start % 200 == 0:
        print(f"Testing: {start}/{len(df)}")

accuracy = np.mean(np.array(actual) == np.array(predicted))

print(f"\nTest Accuracy: {accuracy * 100:.2f}%")
print(classification_report(
    actual, predicted, target_names=CLASS_NAMES, digits=4
))
print("Confusion Matrix:")
print(confusion_matrix(actual, predicted))