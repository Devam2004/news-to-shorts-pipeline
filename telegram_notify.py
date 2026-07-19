"""
Telegram integration, Step A: send each qualifying (or near-miss)
story as its own message with Approve/Reject inline buttons.

This step only SENDS messages -- it doesn't yet listen for your
button presses. That's the next piece (Step B), built separately
once we confirm messages are landing correctly.
"""

import os
import requests

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

if not BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN not found in environment variables.")
if not CHAT_ID:
    raise RuntimeError("TELEGRAM_CHAT_ID not found in environment variables.")

TELEGRAM_API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"


def format_story_message(story, rank, below_threshold=False):
    """Build the message text for one story."""
    header = f"⚠ #{rank} (below 0.7 threshold)" if below_threshold else f"#{rank} qualifying story"

    lines = [
        header,
        f"Score: {story['composite_score']}",
        "",
        f"TechCrunch: {story['techcrunch_title']}",
        f"{story['techcrunch_link']}",
        "",
        f"CNET: {story['cnet_title']}",
        f"{story['cnet_link']}",
        "",
        f"Match reason: {story['match_reason']}",
    ]

    if story.get("has_discrepancy"):
        lines.append(f"⚠ Discrepancy: {story['discrepancy_note']}")

    lines.append(f"HN corroboration: {story['hn_reason']}")
    lines.append(
        f"Breakdown -- agreement: {story['agreement_score']}, "
        f"hn: {story['hn_score']}, recency: {story['recency_score']}"
    )

    return "\n".join(lines)


def build_inline_keyboard(story_id, below_threshold=False):
    """
    Build Telegram's inline keyboard structure. callback_data is what
    comes back to us when the user taps a button -- we encode the
    story id and the action into it so Step B can identify which
    story and which decision this was.
    """
    approve_label = "Approve anyway" if below_threshold else "Approve"

    return {
        "inline_keyboard": [[
            {"text": approve_label, "callback_data": f"approve:{story_id}"},
            {"text": "Reject", "callback_data": f"reject:{story_id}"},
        ]]
    }


def send_story_message(story, rank, story_id, below_threshold=False):
    """Send one story as a Telegram message with inline buttons."""
    text = format_story_message(story, rank, below_threshold)
    keyboard = build_inline_keyboard(story_id, below_threshold)

    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "reply_markup": keyboard,
    }

    response = requests.post(TELEGRAM_API_URL, json=payload, timeout=10)

    if response.status_code != 200:
        print(f"[error] Telegram send failed: {response.status_code} {response.text}")
    else:
        print(f"Sent story #{rank} to Telegram.")


def send_plain_message(text):
    """Send a simple message with no buttons -- used for 'nothing found today'."""
    payload = {"chat_id": CHAT_ID, "text": text}
    response = requests.post(TELEGRAM_API_URL, json=payload, timeout=10)
    if response.status_code != 200:
        print(f"[error] Telegram send failed: {response.status_code} {response.text}")
    else:
        print("Sent plain message to Telegram.")


if __name__ == "__main__":
    # Quick manual test with a fake story, to confirm the bot/chat setup works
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

    send_story_message(test_story, rank=1, story_id="test-001", below_threshold=False)