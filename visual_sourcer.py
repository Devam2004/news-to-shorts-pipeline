"""
Content Agent, Part 3: Visual sourcing, step 1 of 2.

Takes the generated script text, asks Gemini to suggest a few
relevant visual search terms, then searches Pexels for matching
stock video clips for each term.

This step only SEARCHES and prints results (titles, durations, URLs)
to confirm the concept works. Actual downloading of clips is the
next step, built once this part is confirmed working.
"""
MIN_WIDTH = 1080  # reject anything below HD width for a clean vertical short
CANDIDATES_TO_CHECK = 5  # how many Pexels results to look through per term, to find one HD match


import os
import json
import requests
import google.generativeai as genai

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY")

if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY not found in environment variables.")
if not PEXELS_API_KEY:
    raise RuntimeError("PEXELS_API_KEY not found in environment variables.")

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel("gemini-2.5-flash")

PEXELS_VIDEO_SEARCH_URL = "https://api.pexels.com/videos/search"

NUM_SEARCH_TERMS = 5
CLIPS_PER_TERM = 1


def get_search_terms(script_text):
    prompt = f"""Here is a narration script for a short news video:

"{script_text}"

Suggest {NUM_SEARCH_TERMS} short stock-footage search terms (2-4 words
each) that would find relevant, generic B-roll video clips to
visually accompany this narration. Terms should describe visual
concepts (e.g. "person using smartphone", "office meeting", "city
skyline at night") -- NOT abstract ideas that can't be filmed, and
not brand names or specific people (stock footage won't have those).

Respond with ONLY valid JSON, no markdown, in this exact structure:

{{
  "search_terms": ["term 1", "term 2", "term 3", "term 4", "term 5"]
}}
"""
    response = model.generate_content(prompt)
    raw_text = response.text.strip()

    if raw_text.startswith("```"):
        raw_text = raw_text.strip("`")
        if raw_text.startswith("json"):
            raw_text = raw_text[4:].strip()

    try:
        parsed = json.loads(raw_text)
        return parsed.get("search_terms", [])
    except json.JSONDecodeError:
        print("[error] Could not parse Gemini's response as JSON. Raw response was:")
        print(raw_text)
        return []

def pick_best_video_file(video_files):
    """
    From a video's available files, pick the best one that meets our
    minimum resolution. Returns None if nothing qualifies -- this is
    a deliberate reject, not a silent fallback to a blurry file.
    """
    hd_files = [f for f in video_files if f.get("width", 0) >= MIN_WIDTH]
    if not hd_files:
        return None
    hd_files.sort(key=lambda f: abs(f.get("width", 0) - MIN_WIDTH))
    return hd_files[0]


def search_pexels_videos(query, per_page=CANDIDATES_TO_CHECK):
    """Search Pexels for a video clip matching the query that meets
    our minimum resolution requirement. Returns at most one result --
    the first candidate (in relevance order) that has an HD file."""
    headers = {"Authorization": PEXELS_API_KEY}
    params = {"query": query, "per_page": per_page, "orientation": "portrait"}

    response = requests.get(PEXELS_VIDEO_SEARCH_URL, headers=headers, params=params, timeout=10)

    if response.status_code != 200:
        print(f"[error] Pexels search failed for '{query}': {response.status_code} {response.text}")
        return []

    data = response.json()
    for video in data.get("videos", []):
        video_files = video.get("video_files", [])
        best_file = pick_best_video_file(video_files)

        if best_file is None:
            continue

        return [{
            "id": video.get("id"),
            "duration": video.get("duration"),
            "url": best_file["link"],
            "width": best_file.get("width"),
            "height": best_file.get("height"),
            "preview_url": video.get("url"),
        }]

    print(f"[warning] No HD (width>={MIN_WIDTH}) result found for '{query}' among {len(data.get('videos', []))} candidates.")
    return []


if __name__ == "__main__":
    test_script = (
        "Imagine an AI that can remix your social media photos without clear "
        "permission. That's the controversy swirling around Meta's new Muse "
        "Image tool. This AI generator lets users create and manipulate images, "
        "but many are pushing back. Concerns are mounting that personal photos "
        "are being used to train the underlying model without consent. One "
        "test even saw it deepfake a friend's Instagram! It's raising serious "
        "questions about privacy and how our digital content fuels powerful AI."
    )

    print("Getting search terms from Gemini...\n")
    search_terms = get_search_terms(test_script)
    print(f"Search terms: {search_terms}\n")

    for term in search_terms:
        print(f"--- Searching Pexels for: '{term}' ---")
        results = search_pexels_videos(term)
        if not results:
            print("  No results found.")
        for r in results:
            print(f"  Video ID: {r['id']}, Duration: {r['duration']}s")
            print(f"  URL: {r['url']}")
        print()