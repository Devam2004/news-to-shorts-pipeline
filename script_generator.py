"""
Content Agent, Part 1 (rebuilt): Segmented script generation.

Instead of one long script string, this generates the script as a
sequence of segments. Each segment has its own short narration chunk
AND its own suggested visual search term, generated together so the
visual is inherently tied to what's being said at that moment --
not reverse-engineered from the whole script afterward.

This is what enables proper narration/visual sync at the assembly
stage: each segment's audio duration determines how long its paired
visual clip gets trimmed to.
"""

import os
import json
import google.generativeai as genai

API_KEY = os.environ.get("GEMINI_API_KEY")
if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY not found in environment variables.")

genai.configure(api_key=API_KEY)
model = genai.GenerativeModel("gemini-2.5-flash")

TARGET_SECONDS = 30
NUM_SEGMENTS = 5
TARGET_WORD_COUNT = TARGET_SECONDS * 2.5


def build_segmented_script_prompt(story):
    discrepancy_instruction = ""
    if story.get("has_discrepancy"):
        discrepancy_instruction = f"""
IMPORTANT: The two sources disagree on a specific fact:
{story['discrepancy_note']}
Do NOT state either disputed number/detail as fact in any segment.
Describe the event in a way that remains true regardless of which
source's specific figure is correct.
"""

    prompt = f"""Write a spoken narration script for a {TARGET_SECONDS}-second
vertical video short about this tech news story, aimed at a general
tech-interested audience.

TechCrunch's coverage:
Title: {story['techcrunch_title']}
Summary: {story['techcrunch_summary']}

CNET's coverage:
Title: {story['cnet_title']}
Summary: {story['cnet_summary']}
{discrepancy_instruction}
Structure the script as exactly {NUM_SEGMENTS} segments, each a short
chunk of narration (roughly {int(TARGET_WORD_COUNT / NUM_SEGMENTS)} words each,
so the full script totals around {int(TARGET_WORD_COUNT)} words).

For EACH segment, also suggest a short stock-footage search term
(2-4 words) describing a generic, filmable visual that matches what
that specific segment is narrating -- e.g. "person using smartphone",
"office meeting", "city skyline at night". Not abstract ideas, not
brand names, not specific people (stock footage won't have those).

Requirements:
- Segment 1 must open with a strong hook -- something that makes someone stop scrolling
- Write in a punchy, conversational tone suitable for narration, not formal written prose
- Do not use hashtags, emojis, or markdown formatting of any kind (no asterisks, underscores, bold/italic markers) -- this is spoken narration read by text-to-speech
- The final segment should end with a clear, natural closing line (not "subscribe" or a call to action)
- Do not fabricate any facts not present in the summaries above
- Segments should read naturally as one continuous script when strung together in order

Respond with ONLY valid JSON, no markdown formatting, in this exact structure:

{{
  "segments": [
    {{
      "segment_number": 1,
      "narration": "<this segment's narration text>",
      "visual_search_term": "<short stock-footage search term for this segment>"
    }}
  ]
}}
"""
    return prompt


def call_gemini_json(prompt):
    response = model.generate_content(prompt)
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


def generate_segmented_script(story):
    """Returns a list of segment dicts, or None if generation failed."""
    prompt = build_segmented_script_prompt(story)
    parsed = call_gemini_json(prompt)
    if parsed is None:
        return None
    return parsed.get("segments", [])


if __name__ == "__main__":
    test_story = {
        "techcrunch_title": "Meta just launched a new AI generator, Muse Image, and users are already pushing back over use of their photos",
        "techcrunch_summary": (
            "Meta has rolled out a new AI image generation tool called Muse Image. "
            "The tool allows users to generate and remix images, but some users have "
            "raised concerns about their personal photos being used to train or "
            "power the underlying model without clear consent."
        ),
        "cnet_title": "Meta Has a New AI Image Tool, and I Already Used It to Deepfake My Friend's Instagram",
        "cnet_summary": (
            "CNET tested Meta's new Muse Image tool and found it capable of generating "
            "convincing manipulated images based on existing social media photos, "
            "raising questions about consent and misuse."
        ),
        "has_discrepancy": False,
        "discrepancy_note": "",
    }

    segments = generate_segmented_script(test_story)

    if segments:
        print(f"--- Generated {len(segments)} segments ---\n")
        for seg in segments:
            print(f"Segment {seg['segment_number']}:")
            print(f"  Narration: {seg['narration']}")
            print(f"  Visual term: {seg['visual_search_term']}")
            print()

        full_script = " ".join(seg["narration"] for seg in segments)
        print(f"Full script word count: {len(full_script.split())}")