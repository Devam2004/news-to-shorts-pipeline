"""
Merged pipeline -- Steps 1 through 4:

  1. Fetch live headlines from TechCrunch and CNET
  2. Use Gemini to find matched story pairs (same event, both sources)
     and flag any factual discrepancies
  3. Check Hacker News corroboration for ALL matches in one batched call
  4. Score every match, filter to >=0.7, sort by score, keep top 3

Output: a ranked list printed to the terminal.
"""

import os
import json
import time
import requests
import feedparser
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted

from datetime import datetime, timezone

# ---------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------

API_KEY = os.environ.get("GEMINI_API_KEY")
if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY not found in environment variables.")

genai.configure(api_key=API_KEY)
model = genai.GenerativeModel("gemini-2.5-flash")

FEEDS = {
    "TechCrunch": "https://techcrunch.com/feed/",
    "CNET": "https://www.cnet.com/rss/news/",
}
NUM_ENTRIES = 20

HN_TOP_STORIES_URL = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM_URL = "https://hacker-news.firebaseio.com/v0/item/{}.json"
NUM_HN_STORIES = 25

SCORE_THRESHOLD = 0.7
MAX_STORIES_PER_DAY = 3

MAX_GEMINI_RETRIES = 3
GEMINI_RETRY_FALLBACK_DELAY = 30  # used if the API doesn't tell us its own suggested delay


# ---------------------------------------------------------------------
# Step 1: Fetch RSS stories
# ---------------------------------------------------------------------

def fetch_stories(source_name, feed_url, limit=NUM_ENTRIES):
    parsed = feedparser.parse(feed_url)

    if parsed.bozo:
        print(f"[warning] {source_name} feed had a parsing issue: {parsed.bozo_exception}")

    stories = []
    for entry in parsed.entries[:limit]:
        stories.append({
            "source": source_name,
            "title": entry.get("title", "No title"),
            "link": entry.get("link", "No link"),
            "published": entry.get("published", "No date"),
            "published_parsed": entry.get("published_parsed", None),
            "summary": entry.get("summary", ""),
        })
    return stories


# ---------------------------------------------------------------------
# Step 2: Gemini matching + discrepancy detection
# ---------------------------------------------------------------------

def build_match_prompt(tc_stories, cnet_stories):
    tc_lines = "\n".join(f"{i+1}. {s['title']}" for i, s in enumerate(tc_stories))
    cnet_lines = "\n".join(f"{i+1}. {s['title']}" for i, s in enumerate(cnet_stories))

    return f"""You are comparing headlines from two news sources to find
stories that describe the SAME real-world event or announcement.

TechCrunch headlines:
{tc_lines}

CNET headlines:
{cnet_lines}

Task: Identify any pairs where one TechCrunch headline and one CNET
headline describe the same underlying event (not just the same general
topic -- the same specific event/announcement/story).

For each match, also check whether the two headlines report any
conflicting specific facts about that event -- for example different
numbers (layoff counts, dollar amounts, dates), different scope, or
different claims about what happened. Judge this from the headline
text alone; do not invent facts you can't see in the headlines.

Respond with ONLY valid JSON, no markdown formatting, no explanation,
in exactly this structure:

{{
  "matches": [
    {{
      "techcrunch_index": <number>,
      "cnet_index": <number>,
      "confidence": <"high" | "medium" | "low">,
      "reason": "<short explanation of why these match>",
      "has_discrepancy": <true | false>,
      "discrepancy_note": "<if has_discrepancy is true, describe exactly what conflicts between the two headlines; otherwise empty string>"
    }}
  ]
}}

If there are no matches, return {{"matches": []}}.
"""


def call_gemini_json(prompt):
    """Shared helper: call Gemini and parse its response as JSON,
    stripping markdown fences if present.

    Retries with backoff on quota (ResourceExhausted) errors instead
    of crashing the whole pipeline immediately -- Gemini's error
    often includes its own suggested retry_delay, which we respect
    if present, otherwise we fall back to a fixed delay.
    """
    for attempt in range(1, MAX_GEMINI_RETRIES + 1):
        try:
            response = model.generate_content(prompt)
            break
        except ResourceExhausted as e:
            suggested_delay = None
            for detail in getattr(e, "details", []) or []:
                if hasattr(detail, "retry_delay"):
                    suggested_delay = detail.retry_delay.seconds

            delay = suggested_delay or GEMINI_RETRY_FALLBACK_DELAY

            if attempt < MAX_GEMINI_RETRIES:
                print(f"[warning] Gemini quota hit (attempt {attempt}/{MAX_GEMINI_RETRIES}). "
                      f"Waiting {delay}s before retrying...")
                time.sleep(delay)
            else:
                print(f"[error] Gemini quota exceeded after {MAX_GEMINI_RETRIES} attempts. Giving up on this call.")
                return None

    raw_text = response.text.strip()

    if raw_text.startswith("```"):
        raw_text = raw_text.strip("`")
        if raw_text.startswith("json"):
            raw_text = raw_text[4:].strip()

    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        print("[error] Could not parse Gemini's response as JSON. Raw response was:")
        print(raw_text)
        return None


def get_matches(tc_stories, cnet_stories):
    prompt = build_match_prompt(tc_stories, cnet_stories)
    parsed = call_gemini_json(prompt)
    if parsed is None:
        return []
    return parsed.get("matches", [])


# ---------------------------------------------------------------------
# Step 3: Hacker News corroboration (batched)
# ---------------------------------------------------------------------

def fetch_hn_top_posts(limit=NUM_HN_STORIES):
    response = requests.get(HN_TOP_STORIES_URL, timeout=10)
    if response.status_code != 200:
        print(f"[error] HN top stories request failed with status {response.status_code}")
        return []

    story_ids = response.json()[:limit]
    posts = []
    for story_id in story_ids:
        item_response = requests.get(HN_ITEM_URL.format(story_id), timeout=10)
        if item_response.status_code != 200:
            continue
        item = item_response.json()
        if not item or item.get("type") != "story":
            continue
        posts.append({
            "title": item.get("title", "No title"),
            "score": item.get("score", 0),
            "num_comments": item.get("descendants", 0),
        })
    return posts


def build_batch_hn_prompt(story_titles, hn_posts):
    """
    Build one prompt that checks ALL matched stories against the HN
    list in a single call, instead of one call per story.
    """
    story_lines = "\n".join(f"{i+1}. {title}" for i, title in enumerate(story_titles))
    hn_lines = "\n".join(
        f"{i+1}. {p['title']} (points: {p['score']}, comments: {p['num_comments']})"
        for i, p in enumerate(hn_posts)
    )

    return f"""Here are several news story headlines:
{story_lines}

Here are today's top posts on Hacker News:
{hn_lines}

For EACH numbered news story above, determine whether that same
story/event is being discussed in any of the Hacker News posts.

Respond with ONLY valid JSON, no markdown, in exactly this structure:

{{
  "results": [
    {{
      "story_index": <number, matching the news story's number above>,
      "is_trending": <true | false>,
      "matched_post_index": <number or null>,
      "reason": "<short explanation>"
    }}
  ]
}}

Include exactly one result entry per news story, in any order.
"""


def get_batch_hn_corroboration(story_titles, hn_posts):
    """
    Returns a dict mapping story_index (1-based) -> result dict.
    Falls back to "not trending" for any story missing from the response.
    """
    if not hn_posts or not story_titles:
        return {
            i + 1: {"is_trending": False, "matched_post_index": None, "reason": "no HN posts available"}
            for i in range(len(story_titles))
        }

    prompt = build_batch_hn_prompt(story_titles, hn_posts)
    parsed = call_gemini_json(prompt)

    results_by_index = {}
    if parsed:
        for r in parsed.get("results", []):
            results_by_index[r["story_index"]] = r

    for i in range(1, len(story_titles) + 1):
        if i not in results_by_index:
            results_by_index[i] = {
                "is_trending": False,
                "matched_post_index": None,
                "reason": "not included in Gemini's response",
            }

    return results_by_index


# ---------------------------------------------------------------------
# Step 4: Scoring
# ---------------------------------------------------------------------

def confidence_to_score(confidence):
    return {"high": 1.0, "medium": 0.6, "low": 0.3}.get(confidence, 0.0)


def hn_to_score(is_trending):
    return 1.0 if is_trending else 0.0


def recency_to_score(published_struct_time):
    if published_struct_time is None:
        return 0.0
    published_dt = datetime.fromtimestamp(time.mktime(published_struct_time), tz=timezone.utc)
    now = datetime.now(timezone.utc)
    age_hours = (now - published_dt).total_seconds() / 3600
    if age_hours < 24:
        return 1.0
    elif age_hours < 48:
        return 0.5
    else:
        return 0.0


def calculate_score(match_confidence, is_trending_on_hn, published_struct_time):
    agreement_score = confidence_to_score(match_confidence)
    hn_score = hn_to_score(is_trending_on_hn)
    recency_score = recency_to_score(published_struct_time)
    composite = (0.4 * agreement_score) + (0.4 * hn_score) + (0.2 * recency_score)
    return {
        "composite_score": round(composite, 3),
        "agreement_score": agreement_score,
        "hn_score": hn_score,
        "recency_score": recency_score,
        "passes_threshold": composite >= SCORE_THRESHOLD,
    }


# ---------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------

def run_pipeline():
    print("=== Step 1: Fetching RSS feeds ===")
    tc_stories = fetch_stories("TechCrunch", FEEDS["TechCrunch"])
    cnet_stories = fetch_stories("CNET", FEEDS["CNET"])
    print(f"Fetched {len(tc_stories)} TechCrunch stories, {len(cnet_stories)} CNET stories.\n")

    print("=== Step 2: Matching stories via Gemini ===")
    matches = get_matches(tc_stories, cnet_stories)
    print(f"Found {len(matches)} matched pair(s).\n")

    if not matches:
        return [], []

    print("=== Step 3: Checking Hacker News corroboration (batched) ===")
    hn_posts = fetch_hn_top_posts()
    print(f"Fetched {len(hn_posts)} HN posts to check against.\n")

    match_titles = [tc_stories[m["techcrunch_index"] - 1]["title"] for m in matches]
    hn_results_by_index = get_batch_hn_corroboration(match_titles, hn_posts)

    print("=== Step 4: Scoring each matched story ===")
    scored_stories = []

    for idx, m in enumerate(matches, start=1):
        tc_story = tc_stories[m["techcrunch_index"] - 1]
        cnet_story = cnet_stories[m["cnet_index"] - 1]

        hn_result = hn_results_by_index[idx]

        score_result = calculate_score(
            match_confidence=m["confidence"],
            is_trending_on_hn=hn_result["is_trending"],
            published_struct_time=tc_story["published_parsed"],
        )

        scored_stories.append({
            "techcrunch_title": tc_story["title"],
            "techcrunch_link": tc_story["link"],
            "techcrunch_summary": tc_story["summary"],
            "cnet_title": cnet_story["title"],
            "cnet_link": cnet_story["link"],
            "cnet_summary": cnet_story["summary"],
            "match_reason": m["reason"],
            "has_discrepancy": m["has_discrepancy"],
            "discrepancy_note": m.get("discrepancy_note", ""),
            "hn_reason": hn_result["reason"],
            **score_result,
        })

    qualifying = [s for s in scored_stories if s["passes_threshold"]]
    qualifying.sort(key=lambda s: s["composite_score"], reverse=True)

    if qualifying:
        return qualifying[:MAX_STORIES_PER_DAY], []

    non_qualifying = [s for s in scored_stories if not s["passes_threshold"]]
    non_qualifying.sort(key=lambda s: s["composite_score"], reverse=True)
    return [], non_qualifying[:MAX_STORIES_PER_DAY]


def main():
    qualifying_top, fallback_top = run_pipeline()

    if qualifying_top:
        print(f"Showing top {len(qualifying_top)} qualifying stories:\n")
        stories_to_show = qualifying_top
        below_threshold = False
    elif fallback_top:
        print(f"No stories qualified. Showing top {len(fallback_top)} near-misses instead:\n")
        stories_to_show = fallback_top
        below_threshold = True
    else:
        print("No matched stories today -- nothing to show.")
        return

    for rank, s in enumerate(stories_to_show, start=1):
        print(f"--- #{rank}: Score {s['composite_score']} ---")
        print(f"TechCrunch: {s['techcrunch_title']}")
        print(f"  {s['techcrunch_link']}")
        print(f"CNET:       {s['cnet_title']}")
        print(f"  {s['cnet_link']}")
        print(f"Match reason: {s['match_reason']}")
        if s["has_discrepancy"]:
            print(f"⚠ Discrepancy: {s['discrepancy_note']}")
        print(f"HN corroboration reason: {s['hn_reason']}")
        print(f"Score breakdown: agreement={s['agreement_score']}, "
              f"hn={s['hn_score']}, recency={s['recency_score']}")
        print()


if __name__ == "__main__":
    main()