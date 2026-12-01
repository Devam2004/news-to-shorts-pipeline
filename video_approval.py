"""
Checkpoint 2: Video approval via Telegram.

Sends the finished video file itself (not just a text description)
to Telegram with Approve/Reject buttons, then waits for the decision.

Uses curl.exe directly (via subprocess) instead of Python's requests
library for the actual upload -- requests' multipart upload was
reliably stalling on this machine (a known requests/urllib3 quirk
on some Windows setups), while curl uploads the same file instantly.
"""

import os
import json
import subprocess
import time as time_module

from telegram_wait import wait_for_decision, get_updates, acknowledge_callback

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

if not BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN not found in environment variables.")
if not CHAT_ID:
    raise RuntimeError("TELEGRAM_CHAT_ID not found in environment variables.")

SEND_VIDEO_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo"

# curl ships as curl.exe on Windows and as curl on macOS/Linux.
CURL_BINARY = "curl.exe" if os.name == "nt" else "curl"

MAX_SEND_RETRIES = 3
RETRY_DELAY_SECONDS = 10


def send_video_for_approval(video_path, story_title, video_id):
    """
    Send the finished video file to Telegram with Approve/Reject
    buttons, using curl.exe. Returns True if the send succeeded,
    False otherwise.
    """
    caption = f"Video ready for: {story_title}\n\nApprove to publish as a YouTube Short."

    keyboard = {
        "inline_keyboard": [[
            {"text": "Approve & Publish", "callback_data": f"approve:{video_id}"},
            {"text": "Reject", "callback_data": f"reject:{video_id}"},
        ]]
    }

    for attempt in range(1, MAX_SEND_RETRIES + 1):
        try:
            result = subprocess.run(
                [
                    CURL_BINARY,
                    "-s",  # silent, don't print progress meter
                    "--form-string", f"chat_id={CHAT_ID}",
                    "-F", f"video=@{video_path}",
                    "--form-string", f"caption={caption}",
                    "--form-string", f"reply_markup={json.dumps(keyboard)}",
                    SEND_VIDEO_URL,
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )

            response_data = json.loads(result.stdout)

            if response_data.get("ok"):
                print("Video sent to Telegram for approval.")
                return True
            else:
                print(f"[error] Telegram video send failed: {result.stdout}")
                return False

        except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError) as e:
            print(f"[warning] Send attempt {attempt}/{MAX_SEND_RETRIES} failed: {e}")
            if attempt < MAX_SEND_RETRIES:
                print(f"Retrying in {RETRY_DELAY_SECONDS} seconds...")
                time_module.sleep(RETRY_DELAY_SECONDS)
            else:
                print("[error] All retry attempts failed. Could not send video to Telegram.")
                return False


def get_video_approval(video_path, story_title, video_id):
    """
    Full Checkpoint 2 flow: send the video, wait for approve/reject.
    Returns "approve", "reject", or None if sending failed.
    """
    sent = send_video_for_approval(video_path, story_title, video_id)
    if not sent:
        return None

    decision = wait_for_decision(video_id)
    return decision


if __name__ == "__main__":
    decision = get_video_approval(
        video_path="final_short_1.mp4",
        story_title="12 states sue to block Paramount's $110B Warner Bros. deal",
        video_id="video_test_002",
    )

    print(f"\nDecision: {decision}")