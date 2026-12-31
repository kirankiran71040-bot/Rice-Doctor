import os
import requests
from urllib.parse import urlparse

from api.whatsapp_reply import (
    send_whatsapp_message,
    get_user_language
)


# ============================================================
# CONFIGURATION
# ============================================================

ACCESS_TOKEN = os.environ["WHATSAPP_ACCESS_TOKEN"]

PREDICTION_URL = "http://127.0.0.1:8000/predict"

MAX_IMAGE_SIZE = 10 * 1024 * 1024


# ============================================================
# KANNADA DISEASE TRANSLATIONS
# ============================================================

KANNADA_DISEASES = {
    "Healthy": "ಆರೋಗ್ಯಕರ ಭತ್ತದ ಎಲೆ",
    "bacterial_leaf_blight": "ಬ್ಯಾಕ್ಟೀರಿಯಲ್ ಎಲೆ ಅಂಗಮಾರಿ",
    "brown_spot": "ಕಂದು ಚುಕ್ಕೆ ರೋಗ",
    "leaf_blast": "ಎಲೆ ಅಂಗಮಾರಿ",
    "leaf_scald": "ಎಲೆ ಸುಡು ರೋಗ",
    "narrow_brown_spot": "ಕಿರಿದಾದ ಕಂದು ಚುಕ್ಕೆ ರೋಗ",
    "neck_blast": "ಕುತ್ತಿಗೆ ಅಂಗಮಾರಿ",
    "rice_hispa": "ಅಕ್ಕಿ ಹಿಸ್ಪಾ ಕೀಟ",
    "sheath_blight": "ಕವಚ ಅಂಗಮಾರಿ",
    "tungro": "ತುಂಗ್ರೋ ರೋಗ"
}


# ============================================================
# DOWNLOAD WHATSAPP IMAGE
# ============================================================

def download_image(media_id):

    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}"
    }

    media_url = (
        f"https://graph.facebook.com/v27.0/{media_id}"
    )

    response = requests.get(
        media_url,
        headers=headers,
        timeout=20
    )

    response.raise_for_status()

    media_info = response.json()

    image_url = media_info["url"]
    mime_type = media_info["mime_type"]

    parsed = urlparse(image_url)
    hostname = parsed.hostname or ""

    if parsed.scheme != "https" or not hostname.endswith(
        (".fbsbx.com", ".facebook.com", ".fbcdn.net")
    ):
        raise ValueError("Invalid media URL")

    if mime_type not in [
        "image/jpeg",
        "image/png",
        "image/webp"
    ]:
        raise ValueError("Unsupported image format")

    with requests.get(
        image_url,
        headers=headers,
        stream=True,
        allow_redirects=False,
        timeout=30
    ) as image_response:

        if image_response.status_code != 200:
            raise ValueError("Image download failed")

        image_data = bytearray()

        for chunk in image_response.iter_content(65536):

            image_data.extend(chunk)

            if len(image_data) > MAX_IMAGE_SIZE:
                raise ValueError("Image too large")

    return bytes(image_data), mime_type


# ============================================================
# CONNECT TO EXISTING AI PREDICTION API
# ============================================================

def predict_image(image_data, mime_type):

    files = {
        "file": (
            "rice_leaf.jpg",
            image_data,
            mime_type
        )
    }

    response = requests.post(
        PREDICTION_URL,
        files=files,
        timeout=90
    )

    response.raise_for_status()

    return response.json()


# ============================================================
# TRANSLATE DISEASE NAME
# ============================================================

def translate_disease(disease, language):

    english_name = disease.replace("_", " ").title()

    if language == "kn":
        return KANNADA_DISEASES.get(
            disease,
            english_name
        )

    return english_name


# ============================================================
# INVALID IMAGE RESPONSE
# ============================================================

def invalid_image_message(category, language):

    if category == "other_plant":

        if language == "kn":
            return (
                "🌿 *ಬೆಂಬಲಿಸದ ಸಸ್ಯ*\n\n"
                "ಈ ಚಿತ್ರವು ಬೇರೆ ಸಸ್ಯದಂತೆ ಕಾಣುತ್ತದೆ.\n\n"
                "ರೈಸ್ ಡಾಕ್ಟರ್ ಭತ್ತದ ಎಲೆಗಳ ರೋಗಗಳನ್ನು "
                "ಮಾತ್ರ ಗುರುತಿಸುತ್ತದೆ.\n\n"
                "📷 ದಯವಿಟ್ಟು ಭತ್ತದ ಎಲೆಯ ಸ್ಪಷ್ಟವಾದ "
                "ಚಿತ್ರವನ್ನು ಕಳುಹಿಸಿ."
            )

        return (
            "🌿 *Unsupported Plant*\n\n"
            "This appears to be a different plant.\n\n"
            "Rice Doctor is trained exclusively to "
            "identify rice leaf diseases.\n\n"
            "📷 Please send a clear photograph "
            "of a rice leaf."
        )

    if category == "non_plant":

        if language == "kn":
            return (
                "⚠️ *ಅಮಾನ್ಯ ಚಿತ್ರ*\n\n"
                "ಈ ಚಿತ್ರದಲ್ಲಿ ಸಸ್ಯ ಕಂಡುಬಂದಿಲ್ಲ.\n\n"
                "📷 ದಯವಿಟ್ಟು ಭತ್ತದ ಎಲೆಯ ಸ್ಪಷ್ಟವಾದ "
                "ಚಿತ್ರವನ್ನು ಕಳುಹಿಸಿ."
            )

        return (
            "⚠️ *Invalid Image*\n\n"
            "This image does not appear to "
            "contain a plant.\n\n"
            "Rice Doctor can only analyze rice leaves.\n\n"
            "📷 Please send a clear photograph "
            "of a rice leaf."
        )

    if language == "kn":
        return (
            "⚠️ *ಚಿತ್ರವನ್ನು ಪರಿಶೀಲಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ*\n\n"
            "ಈ ಚಿತ್ರವು ಭತ್ತದ ಎಲೆಯೇ ಎಂದು "
            "ಖಚಿತಪಡಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ.\n\n"
            "📷 ದಯವಿಟ್ಟು ಮತ್ತೊಂದು ಸ್ಪಷ್ಟವಾದ "
            "ಚಿತ್ರವನ್ನು ಕಳುಹಿಸಿ."
        )

    return (
        "⚠️ *Unable to Verify Image*\n\n"
        "Rice Doctor could not confirm "
        "that this is a rice leaf.\n\n"
        "📷 Please send a clearer photograph."
    )


# ============================================================
# FORMAT DISEASE PREDICTION
# ============================================================

def format_prediction(result, language):

    disease_key = result["predicted_disease"]

    disease = translate_disease(
        disease_key,
        language
    )

    confidence = float(result["confidence"])

    predictions = result["top_3_predictions"]

    advisory = result["advisory"]

    if language == "kn":

        message = (
            "🌱 *ರೈಸ್ ಡಾಕ್ಟರ್*\n"
            "🌾 *ರೋಗ ಪತ್ತೆ ಫಲಿತಾಂಶ*\n\n"
            f"🔍 *ಮುನ್ಸೂಚನೆ:* {disease}\n"
            f"📊 *ವಿಶ್ವಾಸಾರ್ಹತೆ:* {confidence:.2f}%\n\n"
            "🏆 *ಅಗ್ರ 3 ಮುನ್ಸೂಚನೆಗಳು*\n"
        )

    else:

        message = (
            "🌱 *RICE DOCTOR*\n"
            "🌾 *AI Disease Detection Result*\n\n"
            f"🔍 *Prediction:* {disease}\n"
            f"📊 *Confidence:* {confidence:.2f}%\n\n"
            "🏆 *Top 3 Predictions*\n"
        )

    for index, prediction in enumerate(predictions, 1):

        name = translate_disease(
            prediction["disease"],
            language
        )

        score = float(prediction["confidence"])

        message += (
            f"{index}. {name} — {score:.2f}%\n"
        )

    if language == "kn":

        message += (
            "\n📍 *ಪ್ರದೇಶ:* ಉಡುಪಿ, ಕರ್ನಾಟಕ\n\n"
            "🌿 *ರೈತರಿಗೆ ಸಲಹೆ*\n"
        )

        if advisory.get("status") == "healthy":

            steps = [
                "ಬೆಳೆಯನ್ನು ನಿಯಮಿತವಾಗಿ ಪರಿಶೀಲಿಸುತ್ತಿರಿ.",
                "ಮಣ್ಣಿನ ಪರೀಕ್ಷೆಯ ಆಧಾರದ ಮೇಲೆ "
                "ಸಮತೋಲಿತ ಗೊಬ್ಬರ ಬಳಸಿ.",
                "ಹೊಸ ರೋಗ ಲಕ್ಷಣಗಳಿಗಾಗಿ "
                "ಹೊಲವನ್ನು ನಿಯಮಿತವಾಗಿ ಪರಿಶೀಲಿಸಿ."
            ]

        else:

            steps = [
                "ಹೊಲದಲ್ಲಿರುವ ಹೆಚ್ಚಿನ ಎಲೆಗಳು ಮತ್ತು "
                "ಗಿಡಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
                "ಪೀಡಿತ ಭಾಗದ ಸ್ಪಷ್ಟ ಚಿತ್ರಗಳನ್ನು ತೆಗೆದುಕೊಳ್ಳಿ.",
                "ಬೆಳೆಯ ಬೆಳವಣಿಗೆಯ ಹಂತ ಮತ್ತು ಪೀಡಿತ "
                "ಪ್ರದೇಶವನ್ನು ದಾಖಲಿಸಿ.",
                "ಕೀಟನಾಶಕ ಅಥವಾ ಗೊಬ್ಬರ ಬಳಸುವ ಮೊದಲು "
                "ಸ್ಥಳೀಯ ರೈತ ಸಂಪರ್ಕ ಕೇಂದ್ರವನ್ನು ಸಂಪರ್ಕಿಸಿ."
            ]

        for step in steps:
            message += f"• {step}\n"

        message += (
            "\n⚠️ ಇದು ಚಿತ್ರದ ಆಧಾರಿತ AI ಮುನ್ಸೂಚನೆ ಮಾತ್ರ. "
            "ಹೊಲದಲ್ಲಿ ಪರಿಶೀಲನೆ ಅಗತ್ಯ.\n\n"
            "📷 ಮತ್ತೊಮ್ಮೆ ಪರೀಕ್ಷಿಸಲು ಮತ್ತೊಂದು "
            "ಭತ್ತದ ಎಲೆಯ ಚಿತ್ರವನ್ನು ಕಳುಹಿಸಿ."
        )

    else:

        message += (
            "\n📍 *Region:* Udupi, Karnataka\n\n"
            "🌿 *Farmer Advisory*\n"
        )

        for step in advisory.get("next_steps", []):
            message += f"• {step}\n"

        message += (
            "\n⚠️ This is an image-based AI prediction, "
            "not a confirmed field diagnosis.\n\n"
            "📷 Send another rice leaf image "
            "to analyze again."
        )

    return message


# ============================================================
# PROCESS WHATSAPP IMAGE
# ============================================================

def handle_image_message(phone_number_id, sender, media_id):

    language = get_user_language(sender)

    try:

        if language == "kn":

            processing_message = (
                "🌱 ನಿಮ್ಮ ಚಿತ್ರವನ್ನು ಸ್ವೀಕರಿಸಲಾಗಿದೆ.\n\n"
                "🔍 ಚಿತ್ರವನ್ನು ವಿಶ್ಲೇಷಿಸಲಾಗುತ್ತಿದೆ. "
                "ದಯವಿಟ್ಟು ಕಾಯಿರಿ..."
            )

        else:

            processing_message = (
                "🌱 Rice Doctor received your image.\n\n"
                "🔍 Analyzing your image. Please wait..."
            )

        send_whatsapp_message(
            phone_number_id,
            sender,
            processing_message
        )

        print("Downloading WhatsApp image...")

        image_data, mime_type = download_image(media_id)

        print("Image downloaded successfully!")

        result = predict_image(
            image_data,
            mime_type
        )

        if result.get("status") == "invalid_image":

            category = result.get("category")

            print("Image rejected:", category)

            reply = invalid_image_message(
                category,
                language
            )

        else:

            print("Rice leaf accepted!")
            print("AI prediction completed!")

            reply = format_prediction(
                result,
                language
            )

        send_whatsapp_message(
            phone_number_id,
            sender,
            reply
        )

        print("Image processing finished.")

    except Exception as error:

        print(
            "Image processing failed:",
            type(error).__name__
        )

        if language == "kn":

            error_message = (
                "⚠️ ಚಿತ್ರವನ್ನು ವಿಶ್ಲೇಷಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ.\n\n"
                "ದಯವಿಟ್ಟು 10 MB ಗಿಂತ ಕಡಿಮೆ ಗಾತ್ರದ "
                "ಸ್ಪಷ್ಟವಾದ ಚಿತ್ರವನ್ನು ಕಳುಹಿಸಿ."
            )

        else:

            error_message = (
                "⚠️ Unable to analyze the image.\n\n"
                "Please send a clear rice leaf photograph "
                "smaller than 10 MB and try again."
            )

        send_whatsapp_message(
            phone_number_id,
            sender,
            error_message
        )