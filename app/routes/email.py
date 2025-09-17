import base64
import json
import logging
from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from app.services.email.config import load_settings
from app.services.email.gmail_client import GmailClient
from app.services.email.state_store import StateStore
from app.services.agent_orchestration.classify import classify_email

router = APIRouter(prefix="/email", tags=["email"])
logger = logging.getLogger("gmail-push")


class PubSubPushMessage(BaseModel):
    message: Dict[str, Any]
    subscription: Optional[str] = None


settings = load_settings()
state_store = StateStore(settings.state_file_path)
_gmail_client: Optional[GmailClient] = None


def _get_gmail_client() -> GmailClient:
    global _gmail_client
    if _gmail_client is None:
        try:
            _gmail_client = GmailClient(
                credentials_path=settings.google_credentials_path,
                delegated_subject=settings.gmail_impersonate_email,
                oauth_token_file=settings.oauth_token_file,
            )
        except FileNotFoundError as e:
            # More explicit message for missing credentials
            raise HTTPException(
                status_code=500,
                detail="Credentials file not found. Ensure GOOGLE_APPLICATION_CREDENTIALS points to your service account key JSON (e.g., confidential.json).",
            )
        except Exception as exc:  # noqa: BLE001
            # Surface configuration errors clearly (e.g., malformed JSON or wrong file type)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to initialize Gmail client: {exc}",
            )
    return _gmail_client


def _decode_pubsub_message(envelope: PubSubPushMessage) -> Dict[str, Any]:
    data_b64 = envelope.message.get("data")
    if not data_b64:
        raise HTTPException(status_code=400, detail="Missing data in Pub/Sub message")

    try:
        payload_json = base64.b64decode(data_b64).decode("utf-8")
        return json.loads(payload_json)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Failed to decode Pub/Sub data: {exc}")


@router.get("/auth/init")
async def auth_init():
    """
    Trigger OAuth flow (for OAuth client credentials).
    Creates/refreshes token.json.
    - If using a Service Account, this will just initialize successfully.
    - If using OAuth client JSON and no token exists, a browser should open;
      if not, check server logs for a URL.
    """
    client = _get_gmail_client()

    # Optional quick call to ensure token works
    try:
        labels = client.service.users().labels().list(userId="me").execute()
        label_names = [l.get("name") for l in labels.get("labels", [])]
    except Exception:
        label_names = []

    return {"status": "ok", "labels_found": len(label_names)}


@router.post("/pubsub/push")
async def pubsub_push(envelope: PubSubPushMessage, request: Request):
    payload = _decode_pubsub_message(envelope)
    logger.info(f"PubSub push received for email: {payload.get('emailAddress')}, historyId: {payload.get('historyId')}")

    # Gmail push payload has emailAddress and historyId
    email_address = payload.get("emailAddress")
    history_id = payload.get("historyId")
    print(f"email_address: {email_address}, history_id: {history_id}")

    if not email_address or not history_id:
        print("Invalid Gmail payload: missing emailAddress or historyId")
        raise HTTPException(status_code=400, detail="Invalid Gmail payload: missing emailAddress or historyId")

    # Optional: verify Google-signed JWT audience for Pub/Sub Push
    if settings.pubsub_verify_audience and settings.pubsub_audience:
        try:
            from google.oauth2 import id_token
            from google.auth.transport import requests as grequests

            auth_header = request.headers.get("Authorization", "")
            token = auth_header.replace("Bearer ", "").strip()
            if not token:
                raise HTTPException(status_code=401, detail="Missing Authorization header for Pub/Sub verification")

            id_token.verify_oauth2_token(token, grequests.Request(), audience=settings.pubsub_audience)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=401, detail=f"Pub/Sub JWT verification failed: {exc}")

    # High-watermark
    last_id = state_store.get_last_history_id(email_address)

    try:
        client = _get_gmail_client()
        new_messages = client.fetch_new_messages_since(start_history_id=last_id)
        logger.info(f"new_messages: {new_messages}")
    except Exception as exc:  # noqa: BLE001
        # Return 200 so Pub/Sub does not endlessly retry. The error will be logged by server.
        logger.error(f"Failed to fetch new messages: {exc}")
        return {"status": "error", "detail": str(exc)}

    # Persist new high-watermark
    state_store.set_last_history_id(email_address, str(history_id))
    logger.info(f"Processing {len(new_messages)} new messages")

    # Process each message and call classify_email
    processed_count = 0
    logger.info(f"new_messages: {new_messages}")

    for message in new_messages:
        logger.info(f"Processing message {message.get('id')}")
        try:
            # Extract required fields
            email_id = message.get("id")
            thread_id = message.get("threadId")
            headers = message.get("headers", {})
            from_email = headers.get("From", "")
            subject = headers.get("Subject", "")

            # DETAILED LOGGING: Raw message data
            logger.info(f"PROCESSING EMAIL {processed_count + 1}/{len(new_messages)}")
            logger.info(f"Email ID: {email_id}")
            logger.info(f"Thread ID: {thread_id}")
            logger.info(f"From: {from_email}")
            logger.info(f"Subject: {subject}")
            logger.info(f"Headers: {headers}")
            logger.info(f"Label IDs: {message.get('labelIds', [])}")
            logger.info(f"Internal Date: {message.get('internalDate', 'N/A')}")

            # Get body from thread's latest message
            thread = message.get("thread", {})
            latest_message = thread.get("latest", {})
            body = latest_message.get("bodyText", "") or latest_message.get("snippet", "")

            # DETAILED LOGGING: Body content
            logger.info(f"EMAIL BODY ({len(body)} chars):")
            logger.info(f"{'-' * 50}")
            logger.info(f"{body[:500]}{'...' if len(body) > 500 else ''}")
            logger.info(f"{'-' * 50}")
            logger.info(f"Thread data: {thread.keys() if thread else 'No thread'}")
            logger.info(f"Latest message keys: {latest_message.keys() if latest_message else 'No latest message'}")

            # Extract thread context for outbound emails with chronological ordering
            thread_context = None
            if thread and thread.get("messages"):
                # Sort messages chronologically using internalDate
                messages = thread.get("messages", [])

                # Sort by internalDate (timestamp) to ensure chronological order
                try:
                    sorted_messages = sorted(messages, key=lambda m: int(m.get("internalDate", "0")))
                except (ValueError, TypeError):
                    # Fallback to original order if internalDate parsing fails
                    sorted_messages = messages

                # Build thread context from chronologically sorted messages
                thread_messages = []
                for i, msg in enumerate(sorted_messages):
                    msg_headers = msg.get("headers", {})
                    msg_from = msg_headers.get("From", "")
                    msg_subject = msg_headers.get("Subject", "")
                    msg_body = msg.get("bodyText", "") or msg.get("snippet", "")
                    msg_date = msg_headers.get("Date", "")
                    msg_internal_date = msg.get("internalDate", "")

                    # Format message with chronological information
                    thread_messages.append(
                        f"From: {msg_from}\n"
                        f"Date: {msg_date}\n"
                        f"InternalDate: {msg_internal_date}\n"
                        f"Subject: {msg_subject}\n"
                        f"MessageOrder: {i+1}\n\n"
                        f"{msg_body}\n\n---\n"
                    )

                thread_context = "\n".join(thread_messages)
                logger.info(f"Built thread context with {len(sorted_messages)} chronologically sorted messages")

            # Determine if it's sent or received based on from_email address
            # If from_email contains the support account email, it's outbound (sent by support)
            # Otherwise, it's inbound (received from customer)
            support_email = "alhassan069@gmail.com"
            is_inbound = support_email not in from_email.lower()

            # Also check labels as backup method
            label_ids = message.get("labelIds", [])
            has_sent_label = "SENT" in label_ids

            # DETAILED LOGGING: Direction determination
            logger.info(f"EMAIL DIRECTION ANALYSIS:")
            logger.info(f"From email: '{from_email}'")
            logger.info(f"Support email: '{support_email}'")
            logger.info(f"Contains support email: {support_email in from_email.lower()}")
            logger.info(f"Has SENT label: {has_sent_label}")
            logger.info(f"Final is_inbound: {is_inbound}")
            logger.info(f"Direction: {'INBOUND (Customer → Support)' if is_inbound else 'OUTBOUND (Support → Customer)'}")

            # DETAILED LOGGING: Thread context
            if thread_context:
                logger.info(f"THREAD CONTEXT ({len(thread_context)} chars):")
                logger.info(f"{thread_context[:300]}{'...' if len(thread_context) > 300 else ''}")
            else:
                logger.info(f"NO THREAD CONTEXT")

            logger.info(f"Starting CALLING classify_email() for {email_id}")

            # Call classify_email function with thread context (now async)
            await classify_email(
                email_id=email_id,
                from_email=from_email,
                thread_id=thread_id,
                subject=subject,
                body=body,
                is_inbound=is_inbound,
                thread_context=thread_context
            )

            logger.info(f"SUCCESS: classify_email() completed for {email_id}")
            processed_count += 1
            logger.info(f"Successfully processed email {email_id} (inbound: {is_inbound}, subject: {subject[:50]}...)")

        except Exception as e:
            logger.error(f"Error processing email {message.get('id', 'unknown')}: {str(e)}")
            continue

    logger.info(f"Processed {processed_count} out of {len(new_messages)} messages")

    return {
        "received_for": email_address,
        "historyId": history_id,
        "count": len(new_messages),
        "processed": processed_count,
    }