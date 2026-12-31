import os
import time
import hmac
import hashlib
import json
import sqlite3

from pathlib import Path
from contextlib import closing

from fastapi import (
    FastAPI,
    Request,
    HTTPException,
    BackgroundTasks
)

from fastapi.responses import PlainTextResponse
from fastapi.concurrency import run_in_threadpool

from api.whatsapp_image import handle_image_message
from api.whatsapp_reply import handle_text_message


app = FastAPI(
    title="Rice Doctor WhatsApp",
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)


VERIFY_TOKEN = os.environ["WHATSAPP_VERIFY_TOKEN"]
APP_SECRET = os.environ["WHATSAPP_APP_SECRET"]


# ============================================================
# DUPLICATE MESSAGE PROTECTION
# ============================================================

PROJECT_DIR = Path(__file__).resolve().parent.parent

DATABASE_PATH = PROJECT_DIR / "data" / "whatsapp_messages.db"


def initialize_database():

    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS processed_messages (
                    message_id TEXT PRIMARY KEY,
                    received_at INTEGER NOT NULL
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_received_at
                ON processed_messages(received_at)
            """)


initialize_database()


def is_new_message(message_id):

    current_time = int(time.time())
    expiry_time = current_time - (7 * 24 * 60 * 60)

    with closing(
        sqlite3.connect(DATABASE_PATH, timeout=5)
    ) as connection:

        with connection:

            connection.execute(
                "DELETE FROM processed_messages "
                "WHERE received_at < ?",
                (expiry_time,)
            )

            cursor = connection.execute(
                "INSERT OR IGNORE INTO processed_messages "
                "(message_id, received_at) VALUES (?, ?)",
                (message_id, current_time)
            )

            return cursor.rowcount == 1


# ============================================================
# WEBHOOK VERIFICATION
# ============================================================

@app.get("/webhook")
async def verify_webhook(request: Request):

    mode = request.query_params.get("hub.mode")

    token = request.query_params.get(
        "hub.verify_token", ""
    )

    challenge = request.query_params.get("hub.challenge")

    if (
        mode == "subscribe"
        and VERIFY_TOKEN
        and hmac.compare_digest(
            token.encode(),
            VERIFY_TOKEN.encode()
        )
        and challenge is not None
    ):
        return PlainTextResponse(challenge)

    raise HTTPException(
        status_code=403,
        detail="Verification failed"
    )


# ============================================================
# RECEIVE WHATSAPP MESSAGES
# ============================================================

@app.post("/webhook")
async def receive_webhook(
    request: Request,
    background_tasks: BackgroundTasks
):

    body = await request.body()

    signature = request.headers.get(
        "X-Hub-Signature-256", ""
    )

    expected_signature = "sha256=" + hmac.new(
        APP_SECRET.encode(),
        body,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(
        signature.encode(),
        expected_signature.encode()
    ):
        raise HTTPException(
            status_code=403,
            detail="Invalid signature"
        )

    data = json.loads(body)

    for entry in data.get("entry", []):

        for change in entry.get("changes", []):

            value = change.get("value", {})

            phone_number_id = value.get(
                "metadata", {}
            ).get("phone_number_id")

            for message in value.get("messages", []):

                message_id = message.get("id")
                message_type = message.get("type")
                sender = message.get("from")

                if not message_id or not sender or not phone_number_id:
                    continue

                if message_type == "text":

                    content = message.get(
                        "text", {}
                    ).get("body", "")

                    handler = handle_text_message

                elif message_type == "image":

                    content = message.get(
                        "image", {}
                    ).get("id")

                    handler = handle_image_message

                else:
                    continue

                if not content:
                    continue

                # Check whether this message was already received.

                new_message = await run_in_threadpool(
                    is_new_message,
                    message_id
                )

                if not new_message:

                    print(
                        "Duplicate WhatsApp message ignored!"
                    )

                    continue

                print(
                    f"New WhatsApp {message_type} "
                    "message received!"
                )

                background_tasks.add_task(
                    handler,
                    phone_number_id,
                    sender,
                    content
                )

    return {"status": "received"}