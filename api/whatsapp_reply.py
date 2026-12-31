import os
import requests

ACCESS_TOKEN = os.environ["WHATSAPP_ACCESS_TOKEN"]

user_languages = {}


def get_user_language(sender):
    return user_languages.get(sender, "en")


def send_whatsapp_message(phone_number_id, recipient, message):

    url = (
        f"https://graph.facebook.com/v27.0/"
        f"{phone_number_id}/messages"
    )

    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    payload = {
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "text",
        "text": {
            "body": message
        }
    }

    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=15
        )

        if response.ok:
            print("WhatsApp reply accepted by Meta!")
        else:
            print("Reply failed:", response.status_code)

    except requests.RequestException:
        print("WhatsApp connection failed.")


def handle_text_message(phone_number_id, sender, text):

    text = text.strip().lower()

    if text in ["hi", "hello", "hey", "start", "namaste", "ನಮಸ್ಕಾರ"]:

        reply = (
            "🌱 *Welcome to Rice Doctor!*\n"
            "ರೈಸ್ ಡಾಕ್ಟರ್‌ಗೆ ಸ್ವಾಗತ!\n\n"
            "Please select your language:\n"
            "ನಿಮ್ಮ ಭಾಷೆಯನ್ನು ಆಯ್ಕೆಮಾಡಿ:\n\n"
            "1️⃣ English\n"
            "2️⃣ ಕನ್ನಡ\n\n"
            "Reply with 1 or 2."
        )

    elif text == "1":

        user_languages[sender] = "en"

        reply = (
            "🌾 *Rice Doctor*\n\n"
            "English selected successfully.\n\n"
            "📷 Please send a clear photograph "
            "of your rice leaf for disease detection."
        )

    elif text == "2":

        user_languages[sender] = "kn"

        reply = (
            "🌾 *ರೈಸ್ ಡಾಕ್ಟರ್*\n\n"
            "ಕನ್ನಡ ಭಾಷೆಯನ್ನು ಆಯ್ಕೆ ಮಾಡಲಾಗಿದೆ.\n\n"
            "📷 ರೋಗ ಪತ್ತೆಗಾಗಿ ನಿಮ್ಮ ಭತ್ತದ ಎಲೆಯ "
            "ಸ್ಪಷ್ಟವಾದ ಫೋಟೋವನ್ನು ಕಳುಹಿಸಿ."
        )

    else:

        if get_user_language(sender) == "kn":
            reply = (
                "🌱 ರೈಸ್ ಡಾಕ್ಟರ್ ಪ್ರಾರಂಭಿಸಲು "
                "*Hi* ಎಂದು ಕಳುಹಿಸಿ."
            )
        else:
            reply = "🌱 Send *Hi* to start Rice Doctor."

    send_whatsapp_message(
        phone_number_id,
        sender,
        reply
    )