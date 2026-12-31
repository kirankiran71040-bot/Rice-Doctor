
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from PIL import Image
import tensorflow as tf
import numpy as np
import io
from pathlib import Path
from fastapi.middleware.cors import CORSMiddleware
from api.advisory import get_advisory

app = FastAPI(title="Rice Doctor API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MODEL_PATH = Path("models/mobilenetv2/best_model.keras")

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
    "tungro"
]

model = None
validation_model = None

VALIDATION_MODEL_PATH = Path(
    "models/rice_validation/best_validation_model.keras"
)

VALIDATION_CLASSES = [
    "rice_leaf",
    "other_plant",
    "non_plant"
]


@app.on_event("startup")
def load_model():
    global model, validation_model

    if not MODEL_PATH.exists():
        raise RuntimeError(f"Model file not found: {MODEL_PATH}")

    if not VALIDATION_MODEL_PATH.exists():
        raise RuntimeError(
            f"Validation model not found: {VALIDATION_MODEL_PATH}"
        )

    model = tf.keras.models.load_model(
        MODEL_PATH,
        compile=False
    )

    validation_model = tf.keras.models.load_model(
        VALIDATION_MODEL_PATH,
        compile=False
    )

    print("Rice disease detection model loaded successfully!")
    print("Rice image validation model loaded successfully!")
@app.get("/")
def home():
    return {
        "message": "Welcome to Rice Doctor API",
        "status": "running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "model_loaded": model is not None
    }



@app.post("/predict")
async def predict(file: UploadFile = File(...)):
    if file.content_type not in ["image/jpeg", "image/png", "image/webp"]:
        raise HTTPException(
            status_code=400,
            detail="Please upload a JPG, PNG or WEBP image."
        )

    contents = await file.read()

    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail="Image must be smaller than 10 MB."
        )

    try:
        image = Image.open(io.BytesIO(contents)).convert("RGB")

        # Step 1: Validate the uploaded image
        validation_image = image.resize(
            (160, 160),
            Image.Resampling.BILINEAR
        )

        validation_array = np.array(
            validation_image,
            dtype=np.float32
        )

        validation_array = (
            tf.keras.applications.mobilenet_v2.preprocess_input(
                validation_array
            )
        )

        validation_array = np.expand_dims(
            validation_array,
            axis=0
        )

        validation_scores = validation_model.predict(
            validation_array,
            verbose=0
        )[0]

        category_index = int(np.argmax(validation_scores))
        category = VALIDATION_CLASSES[category_index]
        score = float(validation_scores[category_index])

        # Step 2: Reject unsupported or uncertain images
        if score < 0.90:
            category = "uncertain"

        if category != "rice_leaf":
            return {
                "status": "invalid_image",
                "category": category,
                "validation_confidence": round(score * 100, 2)
            }

        # Step 3: Continue existing rice disease prediction
        image = image.resize((160, 160))

        image_array = np.array(image, dtype=np.float32)
        image_array = tf.keras.applications.mobilenet_v2.preprocess_input(image_array)
        image_array = np.expand_dims(image_array, axis=0)

        predictions = model.predict(image_array, verbose=0)[0]
        top_indices = np.argsort(predictions)[::-1][:3]

        top_predictions = [
            {
                "disease": CLASS_NAMES[int(i)],
                "confidence": round(float(predictions[i]) * 100, 2)
            }
            for i in top_indices
        ]

        return {
            "predicted_disease": top_predictions[0]["disease"],
            "confidence": top_predictions[0]["confidence"],
            "top_3_predictions": top_predictions,
            "advisory": get_advisory(top_predictions[0]["disease"])
        }

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Could not process image: {str(error)}"
        )


    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Could not process image: {str(error)}"
        )
