"""
Telegram integration, Step B: poll for button taps (approve/reject)
and resolve which decision was made for a given story.

Standalone test for now -- sends one test story, then polls until
you tap a button, and prints what was decided. Once this works,
this logic gets wired into the main pipeline to wait for real
approvals after sending real scored stories.
"""

import os
import time
import requests

from telegram_notify import send_story_message  # reuse Step A's sending logic
from telegram_notify import send_plain_message 
REMINDER_AFTER_SECONDS = 2 * 60 * 60  # 2 hours

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

if not BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN not found in environment variables.")
if not CHAT_ID:
    raise RuntimeError("TELEGRAM_CHAT_ID not found in environment variables.")

GET_UPDATES_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
ANSWER_CALLBACK_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery"

POLL_INTERVAL_SECONDS = 5


def get_updates(offset=None):
    """Fetch new updates from Telegram. `offset` tells Telegram we've
    already seen everything before this update_id, so it doesn't
    resend old updates we've already processed."""
    params = {"timeout": 10}
    if offset is not None:
        params["offset"] = offset

    response = requests.get(GET_UPDATES_URL, params=params, timeout=15)
    if response.status_code != 200:
        print(f"[error] getUpdates failed: {response.status_code} {response.text}")
        return []
    return response.json().get("result", [])


def acknowledge_callback(callback_query_id):
    """Tell Telegram we've handled the button tap -- this removes the
    little loading spinner on the button in the user's chat."""
    requests.post(ANSWER_CALLBACK_URL, json={"callback_query_id": callback_query_id}, timeout=10)


def wait_for_decision(story_id, timeout_seconds=None):
    """
    Poll Telegram until a button tap is received for the given story_id.
    Returns "approve" or "reject" once found.

    If 2 hours pass with no decision, sends one reminder ping and
    keeps waiting (doesn't stop, doesn't spam repeatedly).

    timeout_seconds=None means wait indefinitely otherwise.
    """
    last_update_id = None
    elapsed = 0
    reminder_sent = False

    print(f"Waiting for your decision on story_id={story_id}...")

    while True:
        updates = get_updates(offset=last_update_id)

        for update in updates:
            last_update_id = update["update_id"] + 1  # mark as seen

            callback_query = update.get("callback_query")
            if not callback_query:
                continue  # not a button tap, ignore (e.g. a plain text message)

            data = callback_query.get("data", "")
            acknowledge_callback(callback_query["id"])

            if ":" not in data:
                continue

            action, tapped_story_id = data.split(":", 1)

            if tapped_story_id == story_id and action in ("approve", "reject"):
                return action

        time.sleep(POLL_INTERVAL_SECONDS)
        elapsed += POLL_INTERVAL_SECONDS

        if not reminder_sent and elapsed >= REMINDER_AFTER_SECONDS:
            send_plain_message(
                "Reminder: a story is still waiting on your approve/reject decision. "
                "Scroll up to find it and tap a button."
            )
            reminder_sent = True

        if timeout_seconds and elapsed >= timeout_seconds:
            return None  # no decision within timeout

if __name__ == "__main__":
    test_story = {
        "composite_score": 0.85,
        "techcrunch_title": "Test story headline from TechCrunch",
        "techcrunch_link": "https://example.com/tc",
        "cnet_title": "Test story headline from CNET",
        "cnet_link": "https://example.com/cnet",
        "match_reason": "This is a test match reason.",
        "has_discrepancy": False,
        "discrepancy_note": "",
        "hn_reason": "This is a test HN reason.",
        "agreement_score": 1.0,
        "hn_score": 1.0,
        "recency_score": 1.0,
    }

    test_story_id = "test-002"
    send_story_message(test_story, rank=1, story_id=test_story_id, below_threshold=False)

    decision = wait_for_decision(test_story_id)
    print(f"\nDecision received: {decision.upper()}")